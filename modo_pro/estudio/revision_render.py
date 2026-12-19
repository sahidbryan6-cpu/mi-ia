"""Rúbrica profesional de renders y el ciclo "renderizar → medir → corregir" de un estudio.

Cada problema trae su gravedad y una corrección con números (subir la luz 40 %, acercar la cámara, duplicar muestras).
`producir` hace rondas rápidas en calidad borrador hasta que la rúbrica aprueba (o se acaban las rondas) y solo entonces
gasta tiempo en la calidad final. Así trabaja un estudio: se aprueba la composición y la luz en baja, y se renderiza en
alta una sola vez.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path

from . import presets as P
from .blender import ResultadoRender, renderizar
from .medir import Medidas, caja_sujeto, medir


@dataclass
class ProblemaRender:
    aspecto: str
    gravedad: str        # alta | media | baja
    detalle: str
    correccion: dict = field(default_factory=dict)

    def linea(self) -> str:
        return f"[{self.gravedad}] {self.aspecto}: {self.detalle}"


@dataclass
class Calificacion:
    puntaje: int
    problemas: list[ProblemaRender]
    medidas: dict

    @property
    def aprobado(self) -> bool:
        return self.puntaje >= 80 and not any(p.gravedad == "alta" for p in self.problemas)

    def texto(self) -> str:
        cabeza = f"Rúbrica de render: {self.puntaje}/100 ({'aprobado' if self.aprobado else 'no aprobado'})"
        return cabeza + ("\n" + "\n".join(p.linea() for p in self.problemas) if self.problemas else " — sin problemas.")


def calificar(m: Medidas, informe: dict, spec: dict) -> Calificacion:
    problemas: list[ProblemaRender] = []
    c = informe.get("en_cuadro", {})
    fondo_tipo = spec.get("fondo", {}).get("tipo", "ciclorama")
    llenado = float(spec.get("camara", {}).get("llenado", 0.75))
    # --- encuadre
    if c and not c.get("dentro", True):
        problemas.append(ProblemaRender("encuadre", "alta", "el objeto se sale del cuadro", {"llenado": round(llenado * 0.8, 3)}))
    elif c and min(c["izquierda"], c["derecha"], c["arriba"], c["abajo"]) < 0.03:
        problemas.append(ProblemaRender("encuadre", "media", "el objeto queda pegado a un borde (margen menor al 3 %)",
                                        {"llenado": round(llenado * 0.9, 3)}))
    if c and c.get("ocupacion", 1) < 0.12:
        problemas.append(ProblemaRender("encuadre", "media", f"el objeto se ve chico ({round(100 * c['ocupacion'])} % del cuadro)",
                                        {"llenado": round(min(0.95, llenado * 1.3), 3)}))
    # --- exposición del objeto
    if m.sujeto_quemado > 0.06 or m.sujeto_media > 0.88:
        factor = 0.35 if m.sujeto_quemado > 0.6 else (0.55 if m.sujeto_quemado > 0.2 else 0.72)   # muy quemado = varios pasos de más
        problemas.append(ProblemaRender("exposición", "alta", f"el objeto está quemado ({round(100 * m.sujeto_quemado)} % de píxeles blancos)",
                                        {"intensidad": factor}))
    elif m.sujeto_media < 0.18:
        problemas.append(ProblemaRender("exposición", "alta", f"el objeto está oscuro (luminancia {m.sujeto_media:.2f})",
                                        {"intensidad": 1.8}))
    elif m.sujeto_media < 0.28:
        problemas.append(ProblemaRender("exposición", "media", f"el objeto está algo oscuro (luminancia {m.sujeto_media:.2f})",
                                        {"intensidad": 1.35}))
    # --- quemado general (el fondo blanco de producto puede estar casi blanco, pero no plano y sin detalle en todo)
    if m.quemado > 0.35 and fondo_tipo != "transparente":
        problemas.append(ProblemaRender("exposición", "media", f"{round(100 * m.quemado)} % de la imagen está quemada",
                                        {"intensidad": 0.8}))
    # --- separación objeto/fondo
    if m.separacion < 0.06 and fondo_tipo in ("ciclorama", "color", "piso_reflejante"):
        problemas.append(ProblemaRender("separación", "media", f"el objeto casi no se distingue del fondo (diferencia {m.separacion:.2f})",
                                        {"fondo_mas_oscuro": True}))
    # --- ruido
    if m.ruido > 0.012:
        problemas.append(ProblemaRender("ruido", "media" if m.ruido < 0.03 else "alta", f"hay grano visible ({m.ruido:.3f})",
                                        {"muestras": 2.0}))
    # --- contraste
    if m.contraste < 0.05 and fondo_tipo != "transparente":
        problemas.append(ProblemaRender("contraste", "baja", f"imagen plana (contraste {m.contraste:.2f})", {"look": "alto_contraste"}))
    # --- dominante de color en fondo neutro
    if fondo_tipo == "ciclorama" and _es_neutro(spec.get("fondo", {}).get("color", "#f2f2f2")) and max(abs(m.dominante[0]), abs(m.dominante[1])) > 0.04:
        problemas.append(ProblemaRender("color", "baja", f"el fondo neutro tira a color ({m.dominante[0]:+.2f}, {m.dominante[1]:+.2f})",
                                        {"temperatura": 5600}))
    # --- geometría
    abiertas = sum(o.get("aristas_abiertas", 0) for o in informe.get("objetos", []))
    if abiertas and any(o.get("tipo") == "importar" for o in spec.get("objetos", [])):
        problemas.append(ProblemaRender("geometría", "baja", f"{abiertas} aristas abiertas en modelos importados (puede verse raro de cerca)"))
    puntaje = max(0, 100 - sum({"alta": 25, "media": 10, "baja": 3}[p.gravedad] for p in problemas))
    return Calificacion(puntaje, problemas, m.como_dict())


def _es_neutro(h: str) -> bool:
    r, g, b = (int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return max(r, g, b) - min(r, g, b) < 18


def corregir(spec: dict, cal: Calificacion) -> dict:
    """Aplica las correcciones con números a una copia de la escena."""
    s = copy.deepcopy(spec)
    for p in cal.problemas:
        c = p.correccion
        if "llenado" in c:
            s.setdefault("camara", {})["llenado"] = c["llenado"]
        if "intensidad" in c:
            s["intensidad"] = round(float(s.get("intensidad", 1.0)) * c["intensidad"], 3)
        if "muestras" in c:
            r = s.setdefault("render", {})
            base = r.get("muestras") or P.CALIDADES[r.get("calidad", "borrador")]["muestras"]
            r["muestras"] = int(min(4096, base * c["muestras"]))
        if c.get("fondo_mas_oscuro"):
            f = s.setdefault("fondo", {"tipo": "ciclorama"})
            h = f.get("color", "#f2f2f2").lstrip("#")
            r_, g_, b_ = (int(h[i:i + 2], 16) for i in (0, 2, 4))
            f["color"] = "#{:02x}{:02x}{:02x}".format(*(int(x * 0.78) for x in (r_, g_, b_)))
        if "look" in c:
            s.setdefault("render", {})["look"] = c["look"]
        if "temperatura" in c:
            s["temperatura"] = c["temperatura"]
    return s


@dataclass
class Ronda:
    numero: int
    png: str
    calificacion: Calificacion | None
    error: str = ""


@dataclass
class ResultadoEstudio:
    ok: bool
    final: ResultadoRender | None
    rondas: list[Ronda]
    spec_final: dict
    calificacion_final: Calificacion | None = None

    def texto(self) -> str:
        lineas = []
        for r in self.rondas:
            if r.error:
                lineas.append(f"Ronda {r.numero}: falló ({r.error})")
            else:
                lineas.append(f"Ronda {r.numero}: {r.calificacion.puntaje}/100" +
                              (f" — corregí: {'; '.join(p.aspecto + ' (' + p.detalle + ')' for p in r.calificacion.problemas)}"
                               if r.calificacion.problemas else " — aprobada"))
        if self.final and self.final.ok:
            lineas.append("Final: " + self.final.resumen())
            if self.final.blend:
                lineas.append(f"Archivo de Blender para retocar: {Path(self.final.blend).name}")
        if self.calificacion_final:
            lineas.append(self.calificacion_final.texto())
        return "\n".join(lineas)


def evaluar(res: ResultadoRender, spec: dict) -> Calificacion:
    m = medir(res.png, caja_sujeto(res.informe.get("en_cuadro"), res.informe["render"]["ancho"], res.informe["render"]["alto"]))
    return calificar(m, res.informe, spec)


def producir(spec: dict, salida: str | Path, rondas: int = 3, calidad_prueba: str = "borrador",
             calidad_final: str | None = None, comando: list[str] | None = None, al_evento=None) -> ResultadoEstudio:
    """Rondas de borrador con corrección automática; luego el render final (si la calidad final es distinta)."""
    ev = al_evento or (lambda t, d: None)
    salida = Path(salida)
    actual = copy.deepcopy(spec)
    calidad_final = calidad_final or spec.get("render", {}).get("calidad", "final")
    historial: list[Ronda] = []
    for n in range(1, rondas + 1):
        borrador = copy.deepcopy(actual)
        borrador.setdefault("render", {})["calidad"] = calidad_prueba
        if "muestras" in actual.get("render", {}) and calidad_prueba != calidad_final:
            borrador["render"].pop("muestras", None)
        png = salida.with_name(f"{salida.stem}_ronda{n}.png")
        ev("estado", {"texto": f"Render de prueba, ronda {n}…"})
        r = renderizar(borrador, png, guardar_blend=False, comando=comando)
        if not r.ok:
            historial.append(Ronda(n, "", None, r.error))
            return ResultadoEstudio(False, r, historial, actual)
        cal = evaluar(r, borrador)
        historial.append(Ronda(n, str(png), cal))
        ev("render", {"png": str(png), "texto": f"Ronda {n}: {cal.puntaje}/100"})
        if cal.aprobado:
            break
        actual = corregir(actual, cal)
    final_spec = copy.deepcopy(actual)
    final_spec.setdefault("render", {})["calidad"] = calidad_final
    ev("estado", {"texto": f"Render final en calidad {calidad_final}…"})
    r = renderizar(final_spec, salida, guardar_blend=True, comando=comando)
    cal_final = evaluar(r, final_spec) if r.ok else None
    return ResultadoEstudio(r.ok, r, historial, final_spec, cal_final)
