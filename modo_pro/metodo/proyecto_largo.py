"""Proyectos largos por fases, como los hace un profesional: diseñar, construir paso a paso, comprobar y cerrar.

El agente normal trabaja en una sola corrida de 8 a 16 vueltas: alcanza para un programa o un documento, no para un
sistema con varios módulos, pruebas y documentación. Aquí el trabajo se divide así:

1. Diseño (una consulta): objetivo, entregables, estructura de archivos, decisiones, riesgos y de 4 a 14 pasos con
   dependencias y cómo se comprueba cada uno. Se guarda en disco (`~/.mi_ia/proyectos/<id>.json`) y como
   `PLAN_MIIA.md` en la carpeta del proyecto, que el usuario puede leer.
2. Construcción: un paso a la vez, cada uno en una conversación limpia que recibe el objetivo, la estructura y el resumen
   de lo ya hecho (así el contexto no se llena). El paso lo hace el agente normal, con todas sus herramientas.
3. Comprobación automática de cada paso (no basta con que el modelo diga "listo"): los archivos existen y no están
   vacíos, el Python compila, el JSON es válido y las pruebas del proyecto pasan. Si falla, se corrige con el error
   real (máximo 2 veces) y, si sigue fallando, el paso queda marcado y se sigue con lo que no depende de él.
4. Pausa: si quedan pocas consultas gratis en la nube, se guarda todo y se sigue después con /proyecto continuar.
5. Cierre: comprobación de todo el proyecto e informe honesto (`INFORME_PROYECTO.md`): qué quedó, qué falló, cómo usarlo.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
import unicodedata
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

MIN_PASOS, MAX_PASOS = 4, 14
CONSULTAS_POR_PASO = 6          # con menos consultas gratis que esto, se pausa en vez de empezar un paso a medias
MAX_CORRECCIONES = 2
SEGUNDOS_PRUEBAS = 300
IGNORAR = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "dist", "build"}
ESTADOS = {"pendiente": "☐", "en_curso": "▶", "hecho": "☑", "fallo": "✗", "omitido": "–"}

ESQUEMA_DISENO = {
    "type": "object",
    "properties": {
        "nombre": {"type": "string"},
        "objetivo": {"type": "string"},
        "entregables": {"type": "array", "items": {"type": "string"}},
        "estructura": {"type": "array", "items": {"type": "object", "properties": {
            "archivo": {"type": "string"}, "para_que": {"type": "string"}}, "required": ["archivo", "para_que"]}},
        "decisiones": {"type": "array", "items": {"type": "string"}},
        "riesgos": {"type": "array", "items": {"type": "string"}},
        "pasos": {"type": "array", "items": {"type": "object", "properties": {
            "titulo": {"type": "string"}, "hacer": {"type": "string"},
            "archivos": {"type": "array", "items": {"type": "string"}},
            "comprobacion": {"type": "string"},
            "depende_de": {"type": "array", "items": {"type": "integer"}}},
            "required": ["titulo", "hacer", "archivos", "comprobacion", "depende_de"]}},
    },
    "required": ["nombre", "objetivo", "entregables", "estructura", "decisiones", "riesgos", "pasos"],
}

PROMPT_DISENO = f"""Eres el líder técnico de un proyecto. Diseña CÓMO se va a construir lo que pide el usuario, antes de
escribir nada. Piensa como ingeniero profesional:
- objetivo: una o dos frases medibles de qué debe quedar funcionando.
- entregables: lo que el usuario recibe (programa, documento, página, presentación, datos...).
- estructura: cada archivo del proyecto (ruta relativa a la carpeta del proyecto) y para qué sirve. Separa
  responsabilidades: datos/modelo, lógica, interfaz, pruebas, documentación. Nada de un solo archivo gigante.
- decisiones: tecnología y formato elegidos y POR QUÉ (simple, gratis, que corra en Windows con Python o un navegador).
- riesgos: qué puede salir mal y cómo se evita.
- pasos: entre {MIN_PASOS} y {MAX_PASOS}, en orden lógico de construcción. Cada paso es pequeño (lo hace una persona en
  menos de una hora), dice qué hacer en concreto, qué archivos crea o cambia y cómo se COMPRUEBA (algo verificable:
  "python main.py --demo imprime 3 productos", "las pruebas de test_inventario.py pasan", "el Word abre y tiene 4
  secciones"). `depende_de` lista los números (desde 1) de los pasos que deben estar hechos antes.
  Orden recomendado: (1) investigar o reunir lo necesario si hace falta información, (2) base y modelo de datos,
  (3) lógica principal por módulos, cada módulo con sus pruebas, (4) interfaz, (5) integración y prueba de punta a
  punta, (6) README.md con cómo instalar y usar, (7) revisión final contra lo pedido.
Si el pedido no es de programación (informe, investigación, presentación), los pasos son: investigar fuentes, esquema,
redactar cada sección, figuras/tablas, revisión y formato final. No inventes datos: los datos salen de investigar."""

PROMPT_PASO = """Estás construyendo un proyecto por fases. Haz SOLO el paso que se indica, completo y bien hecho.
Reglas:
- Todos los archivos van en la carpeta del proyecto (rutas relativas a ella). Respeta la estructura acordada.
- Antes de cambiar un archivo que ya existe, léelo. Escribe siempre el contenido COMPLETO (nada de "...", "TODO" ni
  "resto del código igual").
- Si escribes código, ejecútalo o corre sus pruebas antes de terminar. Si algo falla, lee el error completo y corrige
  la causa.
- Si te falta un dato o no sabes cómo se hace algo, búscalo (buscar_web: fuente "codigo" para programación,
  "academico" para estudios) y lee la fuente; no inventes.
- Al terminar responde en 2 o 3 líneas: qué hiciste, qué archivos quedaron y cómo lo comprobaste."""


# ---------------------------------------------------------------------------- datos
@dataclass
class PasoLargo:
    titulo: str
    hacer: str
    archivos: list[str] = field(default_factory=list)
    comprobacion: str = ""
    depende_de: list[int] = field(default_factory=list)
    estado: str = "pendiente"
    resumen: str = ""
    cambiados: list[str] = field(default_factory=list)
    intentos: int = 0
    errores: str = ""


@dataclass
class ProyectoLargo:
    id: str
    pedido: str
    carpeta: str
    nombre: str = ""
    objetivo: str = ""
    entregables: list[str] = field(default_factory=list)
    estructura: list[dict] = field(default_factory=list)
    decisiones: list[str] = field(default_factory=list)
    riesgos: list[str] = field(default_factory=list)
    pasos: list[PasoLargo] = field(default_factory=list)
    estado: str = "diseñando"       # diseñando | en curso | pausado | terminado | con fallos
    creado: str = ""
    actualizado: str = ""
    nota: str = ""

    # --------------------------------------------------- guardar y cargar
    @classmethod
    def cargar(cls, archivo: str | Path) -> "ProyectoLargo":
        d = json.loads(Path(archivo).read_text(encoding="utf-8"))
        d["pasos"] = [PasoLargo(**p) for p in d.get("pasos", [])]
        return cls(**d)

    def guardar(self, carpeta_estado: str | Path) -> Path:
        self.actualizado = _ahora()
        destino = Path(carpeta_estado) / f"{self.id}.json"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            Path(self.carpeta).mkdir(parents=True, exist_ok=True)
            (Path(self.carpeta) / "PLAN_MIIA.md").write_text(self.plan_md(), encoding="utf-8")
        except OSError:
            pass                      # el plan legible es un extra: el estado ya quedó guardado
        return destino

    # --------------------------------------------------- avance
    def siguiente(self) -> tuple[int, PasoLargo] | None:
        """El primer paso pendiente cuyas dependencias están hechas. Los que dependen de un paso fallido se omiten."""
        for i, p in enumerate(self.pasos, 1):
            if p.estado not in ("pendiente", "en_curso"):
                continue
            previos = [self.pasos[d - 1] for d in p.depende_de if 1 <= d < i]
            if any(q.estado in ("fallo", "omitido") for q in previos):
                p.estado, p.errores = "omitido", "depende de un paso que falló"
                continue
            if all(q.estado == "hecho" for q in previos):
                return i, p
        return None

    def hechos(self) -> int:
        return sum(p.estado == "hecho" for p in self.pasos)

    def lista(self) -> str:
        return "\n".join(f"{ESTADOS.get(p.estado, '?')} {i}. {p.titulo}" + (f" — {p.errores[:90]}" if p.errores and p.estado != "hecho" else "")
                         for i, p in enumerate(self.pasos, 1))

    def evento_plan(self) -> dict:
        return {"pasos": [{"texto": p.titulo, "estado": p.estado, "nota": (p.errores or p.resumen)[:120]} for p in self.pasos],
                "texto": self.lista()}

    def contexto(self) -> str:
        """Lo que cada paso necesita saber del proyecto (sin la conversación de los pasos anteriores)."""
        estructura = "\n".join(f"- {e.get('archivo')}: {e.get('para_que')}" for e in self.estructura)
        hecho = "\n".join(f"{i}. {p.titulo} — {p.resumen[:220]}" + (f" (archivos: {', '.join(p.cambiados[:8])})" if p.cambiados else "")
                          for i, p in enumerate(self.pasos, 1) if p.estado == "hecho") or "(nada todavía)"
        return (f"Proyecto: {self.nombre}\nObjetivo: {self.objetivo}\nCarpeta del proyecto: {self.carpeta}\n"
                f"Entregables: {'; '.join(self.entregables)}\nEstructura acordada:\n{estructura}\n"
                f"Decisiones: {'; '.join(self.decisiones)}\nYa está hecho:\n{hecho}")

    def plan_md(self) -> str:
        filas = "\n".join(f"| {i} | {ESTADOS.get(p.estado, '?')} {p.estado} | {p.titulo} | {p.comprobacion} |"
                          for i, p in enumerate(self.pasos, 1))
        estructura = "\n".join(f"- `{e.get('archivo')}`: {e.get('para_que')}" for e in self.estructura)
        return (f"# {self.nombre or 'Proyecto'}\n\n> Plan de Mi IA (se actualiza solo). Estado: **{self.estado}** · "
                f"{self.hechos()} de {len(self.pasos)} pasos hechos · id `{self.id}`\n\n"
                f"## Objetivo\n{self.objetivo}\n\n## Entregables\n" + "\n".join(f"- {x}" for x in self.entregables) +
                f"\n\n## Estructura\n{estructura}\n\n## Decisiones\n" + "\n".join(f"- {x}" for x in self.decisiones) +
                "\n\n## Riesgos\n" + "\n".join(f"- {x}" for x in self.riesgos) +
                f"\n\n## Pasos\n| # | Estado | Paso | Cómo se comprueba |\n|---|---|---|---|\n{filas}\n")


# ---------------------------------------------------------------------------- diseño
def validar_diseno(d: dict) -> list[str]:
    errores = []
    pasos = d.get("pasos") or []
    if not MIN_PASOS <= len(pasos) <= MAX_PASOS:
        errores.append(f"El plan debe tener entre {MIN_PASOS} y {MAX_PASOS} pasos; tiene {len(pasos)}.")
    for i, p in enumerate(pasos, 1):
        malas = [x for x in p.get("depende_de") or [] if not isinstance(x, int) or not 1 <= x < i]
        if malas:
            errores.append(f"El paso {i} depende de {malas}: solo puede depender de pasos anteriores (1 a {i - 1}).")
        if not str(p.get("comprobacion", "")).strip():
            errores.append(f"El paso {i} no dice cómo se comprueba.")
    if not d.get("estructura"):
        errores.append("Falta la estructura de archivos.")
    return errores


def disenar(motor, modelo: str, pedido: str, carpeta: str | Path, herramientas: list[str] | None = None,
            id_: str = "") -> ProyectoLargo:
    from ..nucleo.llm import pedir_json
    contenido = f"Pedido del usuario:\n{pedido[:4000]}\n\nCarpeta del proyecto: {carpeta}"
    if herramientas:
        contenido += "\nHerramientas que tendrá cada paso: " + ", ".join(herramientas)
    d = pedir_json(motor, modelo, [{"role": "system", "content": PROMPT_DISENO}, {"role": "user", "content": contenido}],
                   ESQUEMA_DISENO, intentos=2, validar=validar_diseno, temperatura=0.2)
    pasos = [PasoLargo(str(p["titulo"]).strip(), str(p["hacer"]).strip(), [_ruta_limpia(a, carpeta) for a in p.get("archivos") or [] if a],
                       str(p["comprobacion"]).strip(), [int(x) for x in p.get("depende_de") or []])
             for p in d["pasos"][:MAX_PASOS]]
    return ProyectoLargo(id=id_ or uuid.uuid4().hex[:8], pedido=pedido, carpeta=str(carpeta), nombre=str(d["nombre"]).strip()[:80],
                         objetivo=str(d["objetivo"]).strip(), entregables=[str(x) for x in d["entregables"]][:12],
                         estructura=[{"archivo": _ruta_limpia(e["archivo"], carpeta), "para_que": str(e["para_que"])} for e in d["estructura"]][:40],
                         decisiones=[str(x) for x in d["decisiones"]][:12], riesgos=[str(x) for x in d["riesgos"]][:10],
                         pasos=pasos, estado="en curso", creado=_ahora())


# ---------------------------------------------------------------------------- comprobación automática
def hay_pruebas(carpeta: Path) -> bool:
    return any(_archivos(carpeta, lambda p: p.suffix == ".py" and (p.name.startswith("test_") or p.name.endswith("_test.py"))))


def comprobar(carpeta: str | Path, archivos: list[str], correr_pruebas: bool = True,
              ejecutar: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> tuple[bool, list[str]]:
    """Comprueba lo que se puede comprobar sin el modelo. Devuelve (todo bien, problemas encontrados)."""
    carpeta = Path(carpeta)
    problemas: list[str] = []
    for nombre in archivos:
        ruta = carpeta / _ruta_limpia(nombre, carpeta)
        if any(c in nombre for c in "*?"):
            continue
        if not ruta.exists():
            problemas.append(f"No existe {nombre}.")
            continue
        if ruta.is_dir():
            continue
        if ruta.stat().st_size == 0:
            problemas.append(f"{nombre} está vacío.")
            continue
        problemas += _revisar_archivo(ruta, nombre)
    if correr_pruebas and hay_pruebas(carpeta):
        try:
            r = ejecutar([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], cwd=str(carpeta),
                         capture_output=True, text=True, timeout=SEGUNDOS_PRUEBAS, encoding="utf-8", errors="replace")
            if r.returncode not in (0, 5):        # 5 = pytest no encontró pruebas
                salida = (r.stdout or "") + (r.stderr or "")
                problemas.append("Las pruebas del proyecto fallan:\n" + "\n".join(salida.strip().splitlines()[-25:]))
        except subprocess.TimeoutExpired:
            problemas.append(f"Las pruebas tardaron más de {SEGUNDOS_PRUEBAS} s (¿un bucle infinito o esperan teclado?).")
        except OSError as e:
            problemas.append(f"No pude correr las pruebas: {e}")
    return not problemas, problemas


def _revisar_archivo(ruta: Path, nombre: str) -> list[str]:
    texto = ruta.read_text(encoding="utf-8", errors="replace") if ruta.suffix in (".py", ".json", ".md", ".html", ".js", ".css", ".txt") else ""
    problemas = []
    if ruta.suffix == ".py":
        try:
            compile(texto, nombre, "exec")
        except SyntaxError as e:
            problemas.append(f"{nombre} tiene un error de sintaxis en la línea {e.lineno}: {e.msg}.")
    elif ruta.suffix == ".json":
        try:
            json.loads(texto)
        except ValueError as e:
            problemas.append(f"{nombre} no es JSON válido: {e}.")
    if texto and re.search(r"^\s*(#|//)?\s*\.\.\.\s*(resto|el resto|igual|sin cambios)", texto, re.I | re.M):
        problemas.append(f"{nombre} quedó incompleto (tiene un '... resto igual').")
    return problemas


def _archivos(carpeta: Path, filtro=lambda p: True):
    if not carpeta.exists():
        return
    for p in carpeta.rglob("*"):
        if p.is_file() and not (set(p.relative_to(carpeta).parts) & IGNORAR) and filtro(p):
            yield p


def foto(carpeta: str | Path) -> dict[str, float]:
    """Qué archivos hay y cuándo cambiaron, para saber qué tocó un paso."""
    c = Path(carpeta)
    return {str(p.relative_to(c)).replace("\\", "/"): p.stat().st_mtime for p in _archivos(c)}


def cambiados(antes: dict[str, float], despues: dict[str, float]) -> list[str]:
    return sorted(k for k, v in despues.items() if antes.get(k) != v)


# ---------------------------------------------------------------------------- el que lo lleva a cabo
class EjecutorProyecto:
    """Lleva un proyecto largo de principio a fin. Lo que depende del asistente llega como funciones (fácil de probar)."""

    def __init__(self, carpeta_estado: str | Path, correr_paso: Callable[[str, str], str],
                 restantes: Callable[[], int | None] = lambda: None, al_evento: Callable[[str, dict], None] | None = None,
                 cancelar: Callable[[], bool] | None = None, ejecutar=subprocess.run):
        self.carpeta_estado = Path(carpeta_estado)
        self.correr_paso = correr_paso            # (instrucciones, nombre de conversación) → texto final del agente
        self.restantes = restantes
        self.ev = al_evento or (lambda t, d: None)
        self.cancelar = cancelar or (lambda: False)
        self.ejecutar = ejecutar

    # --------------------------------------------------- consultar
    def lista(self) -> list[ProyectoLargo]:
        salida = []
        for a in sorted(self.carpeta_estado.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                salida.append(ProyectoLargo.cargar(a))
            except Exception:
                continue
        return salida

    def buscar(self, id_: str = "") -> ProyectoLargo | None:
        for p in self.lista():
            if (id_ and p.id == id_) or (not id_ and p.estado in ("en curso", "pausado")):
                return p
        return None

    # --------------------------------------------------- trabajar
    def construir(self, proyecto: ProyectoLargo) -> str:
        proyecto.estado, proyecto.nota = "en curso", ""
        proyecto.guardar(self.carpeta_estado)
        self.ev("plan", proyecto.evento_plan())
        while (sig := proyecto.siguiente()) is not None:
            n, paso = sig
            if self.cancelar():
                return self._pausar(proyecto, "Lo detuviste.")
            quedan = self._quedan()
            if quedan is not None and quedan < CONSULTAS_POR_PASO:
                return self._pausar(proyecto, f"Quedan {quedan} consultas gratis hoy en la nube y un paso necesita unas "
                                              f"{CONSULTAS_POR_PASO}.")
            try:
                self._hacer_paso(proyecto, n, paso)
            except Exception as e:                # sin nube, sin cuota u otro error: se guarda y se puede seguir después
                paso.estado = "pendiente"
                return self._pausar(proyecto, f"El paso {n} se interrumpió: {e}")
        return self._cerrar(proyecto)

    def _hacer_paso(self, proyecto: ProyectoLargo, n: int, paso: PasoLargo) -> None:
        total = len(proyecto.pasos)
        paso.estado = "en_curso"
        self.ev("estado", {"texto": f"Paso {n} de {total}: {paso.titulo}"})
        self.ev("paso", proyecto.evento_plan())
        antes = foto(proyecto.carpeta)
        instrucciones = (f"{PROMPT_PASO}\n\n{proyecto.contexto()}\n\nAHORA EL PASO {n} DE {total}: {paso.titulo}\n"
                         f"Qué hacer: {paso.hacer}\nArchivos de este paso: {', '.join(paso.archivos) or '(los que hagan falta)'}\n"
                         f"Cómo se comprueba: {paso.comprobacion}")
        texto = self.correr_paso(instrucciones, f"proyecto-{proyecto.id}-p{n}")
        ok, problemas = comprobar(proyecto.carpeta, paso.archivos, ejecutar=self.ejecutar)
        while not ok and paso.intentos < MAX_CORRECCIONES and not self.cancelar():
            paso.intentos += 1
            self.ev("estado", {"texto": f"Paso {n}: la comprobación encontró problemas; corrijo (intento {paso.intentos})."})
            texto = self.correr_paso(f"{PROMPT_PASO}\n\n{proyecto.contexto()}\n\nEl PASO {n} ({paso.titulo}) NO pasó la "
                                     "comprobación automática. Problemas:\n" + "\n".join(problemas) +
                                     f"\n\nCorrige la causa real. Recuerda: {paso.hacer}\nCómo se comprueba: {paso.comprobacion}",
                                     f"proyecto-{proyecto.id}-p{n}-c{paso.intentos}")
            ok, problemas = comprobar(proyecto.carpeta, paso.archivos, ejecutar=self.ejecutar)
        paso.cambiados = cambiados(antes, foto(proyecto.carpeta))
        paso.resumen = " ".join(str(texto).split())[:400]
        paso.estado = "hecho" if ok else "fallo"
        paso.errores = "" if ok else " ".join(problemas)[:600]
        proyecto.guardar(self.carpeta_estado)
        self.ev("paso", proyecto.evento_plan())

    def _quedan(self) -> int | None:
        try:
            return self.restantes()
        except Exception:
            return None

    def _pausar(self, proyecto: ProyectoLargo, motivo: str) -> str:
        proyecto.estado, proyecto.nota = "pausado", motivo
        proyecto.guardar(self.carpeta_estado)
        self.ev("paso", proyecto.evento_plan())
        return (f"Proyecto «{proyecto.nombre}» en pausa: {motivo}\nVan {proyecto.hechos()} de {len(proyecto.pasos)} pasos. "
                f"Todo quedó guardado en {proyecto.carpeta}. Para seguir: /proyecto continuar {proyecto.id}\n\n{proyecto.lista()}")

    def _cerrar(self, proyecto: ProyectoLargo) -> str:
        archivos = [e["archivo"] for e in proyecto.estructura if e.get("archivo")]
        ok, problemas = comprobar(proyecto.carpeta, archivos, ejecutar=self.ejecutar)
        fallidos = [p for p in proyecto.pasos if p.estado in ("fallo", "omitido")]
        proyecto.estado = "terminado" if ok and not fallidos else "con fallos"
        proyecto.nota = " ".join(problemas)[:600]
        informe = self._informe(proyecto, problemas)
        try:
            (Path(proyecto.carpeta) / "INFORME_PROYECTO.md").write_text(informe, encoding="utf-8")
        except OSError:
            pass
        proyecto.guardar(self.carpeta_estado)
        self.ev("paso", proyecto.evento_plan())
        return informe

    @staticmethod
    def _informe(proyecto: ProyectoLargo, problemas: list[str]) -> str:
        bien = "Todo quedó comprobado." if proyecto.estado == "terminado" else "Quedaron cosas por resolver (abajo)."
        con_pruebas = hay_pruebas(Path(proyecto.carpeta))
        fallan = any("pruebas" in x.lower() for x in problemas)
        pruebas = ("Las pruebas del proyecto pasan." if con_pruebas and not fallan else
                   "El proyecto no tiene pruebas automáticas." if not con_pruebas else "")
        lineas = [f"# Informe: {proyecto.nombre}", "", f"**Estado:** {proyecto.estado}. {bien} {pruebas}".strip(), "",
                  f"**Objetivo:** {proyecto.objetivo}", "", f"**Carpeta:** {proyecto.carpeta}", "", "## Pasos",
                  proyecto.lista(), "", "## Qué hizo cada paso"]
        lineas += [f"{i}. **{p.titulo}** — {p.resumen or p.errores or p.estado}" for i, p in enumerate(proyecto.pasos, 1)]
        if problemas:
            lineas += ["", "## Problemas que encontró la comprobación final"] + [f"- {x}" for x in problemas]
        readme = Path(proyecto.carpeta) / "README.md"
        lineas += ["", "## Cómo usarlo", "Lee README.md en la carpeta del proyecto." if readme.exists()
                   else "No se generó README.md: pídele a Mi IA «escribe el README del proyecto»."]
        return "\n".join(lineas)


# ---------------------------------------------------------------------------- utilidades
_GRANDE = re.compile(r"\b(sistemas?|plataforma|aplicaci[oó]n (completa|web|de escritorio)|app completa|proyecto completo|"
                     r"varios m[oó]dulos|m[oó]dulos|base de datos|login|inicio de sesi[oó]n|tienda en l[ií]nea|videojuego|"
                     r"juego completo|sitio web completo|p[aá]gina web completa|informe completo|tesis|investigaci[oó]n "
                     r"completa|api rest|backend|frontend|panel de administraci[oó]n|dashboard)\b", re.I)
_UN_ARCHIVO = re.compile(r"[\w-]+\.(py|js|ts|html|css|txt|md|docx|xlsx|pptx|csv|json)\b", re.I)


def merece_proyecto_largo(texto: str) -> bool:
    """¿Conviene hacerlo por fases? Solo lo grande: varios módulos, sistema, base de datos, informe completo…
    Un programa de un archivo («hazme un programa que calcule promedios y guárdalo en promedio.py») no."""
    pasos = len(re.findall(r"(^|\n)\s*(\d+[.)]|-|\*)\s", texto))
    if _UN_ARCHIVO.search(texto) and len(_UN_ARCHIVO.findall(texto)) == 1 and not _GRANDE.search(texto):
        return False
    return bool(_GRANDE.search(texto)) or pasos >= 4 or len(texto) > 500


def ruta_pedida(texto: str) -> Path | None:
    """La carpeta que el usuario nombró en el pedido (C:\\...\\x.py → su carpeta), si hay una."""
    m = re.search(r"([A-Za-z]:[\\/][^\s\"'«»,;]+)", texto)
    if not m:
        return None
    ruta = Path(m.group(1).rstrip(".)"))
    return ruta.parent if ruta.suffix else ruta


def nombre_carpeta(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    palabras = [w for w in re.findall(r"[a-z0-9]+", t) if w not in {"de", "del", "la", "el", "los", "las", "un", "una", "y",
                                                                     "en", "con", "para", "por", "hazme", "haz", "crea",
                                                                     "creame", "quiero", "me", "mi", "que", "a"}]
    return "_".join(palabras[:5])[:48] or "proyecto"


def _ruta_limpia(ruta: str, carpeta: str | Path = "") -> str:
    """Ruta relativa a la carpeta del proyecto ("./src/a.py" → "src/a.py"; una absoluta dentro de la carpeta → relativa)."""
    r = str(ruta).strip().strip("`'\"").replace("\\", "/")
    while r.startswith("./"):
        r = r[2:]
    if re.match(r"^([A-Za-z]:)?/", r):
        try:
            return Path(r).resolve().relative_to(Path(carpeta).resolve()).as_posix() if carpeta else Path(r).name
        except ValueError:
            return Path(r).name
    return r


def _ahora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")
