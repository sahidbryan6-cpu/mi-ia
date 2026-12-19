"""La mente: cuatro memorias con reglas claras de qué se guarda, cuándo y cómo se recuerda.

| Memoria | Qué guarda | Cuándo se escribe | Cuándo se usa |
|---|---|---|---|
| de trabajo (`trabajo.json`) | por conversación: objetivo, lo hecho, lo que falta, decisiones | después de cada turno con trabajo | en cada turno de esa conversación |
| episódica (`episodios.jsonl`) | una línea por turno con trabajo: tema, pedido, resultado, archivos | después de cada turno con trabajo | cuando el pedido nuevo se parece a uno anterior |
| lecciones (`lecciones.json`) | lo que el usuario corrigió o pidió que siempre/nunca se haga | cuando el usuario corrige o fija una regla | si el pedido toca el mismo tema; las de "siempre/de ahora en adelante", siempre |
| pendientes (`pendientes.json`) | lo que quedó sin hacer ("No pude: …") o se prometió | al cerrar un turno con algo pendiente | al empezar una conversación y cuando el tema coincide |

Reglas que nunca se rompen:
1. **Nada secreto**: cada texto pasa por `puede_guardarse` (contraseñas, claves, tarjetas, CURP, RFC no entran).
2. **Lo que se guarda lo dijo el usuario o lo midió una herramienta**: las lecciones salen de las palabras del usuario
   o de un criterio medido que falló; la mente no inventa rasgos ni opiniones sobre la persona.
3. **Corto**: el bloque que entra al modelo tiene presupuesto de tokens (por defecto 450) y se recorta por prioridad.
4. **Borrable**: el usuario puede ver y borrar todo.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Callable

from ..nucleo.privacidad import puede_guardarse

VACIAS = set("""a al algo ante antes asi aun bien cada como con contra cual cuando de del desde donde el ella ellas ellos
en entre era eres es esa ese eso esta este esto estoy fue hay haz hazme la las le les lo los mas me mi mis muy nada ni no
nos o otra otro para pero poco por porque que quien se sea ser si sin sobre su sus tambien te tengo ti tu tus un una uno
unos y ya yo dame dime quiero puedes ayudame ayuda favor porfa oye hola gracias""".split())

CORRECCION = re.compile(r"^(no[, ]|as[ií] no|eso no|est[aá] mal|te dije|otra vez|de nuevo|no me gust[oó]|no era|mejor |"
                        r"prefiero |siempre |nunca |la pr[oó]xima|cuando (te pida|hagas|me hagas)|recuerda que cuando)", re.I)
REGLA = re.compile(r"\b(siempre|nunca|la pr[oó]xima( vez)?|de ahora en adelante|cada vez que|cuando (te pida|hagas|me hagas))\b", re.I)
_PREFIJO_CORRECCION = re.compile(r"^\s*(?:(?:no|as[ií] no|eso no|est[aá] mal|mal|te equivocaste|te dije(?: que)?|otra vez|de nuevo|"
                                 r"no me gust[oó](?: as[ií])?|no era eso|ojo)\s*[,:;.!-]*\s*)+", re.I)


def limpiar_leccion(texto: str) -> str:
    """'no, así no: los documentos siempre en Arial' → 'Los documentos siempre en Arial' (la regla, sin el regaño)."""
    t = _PREFIJO_CORRECCION.sub("", texto.strip())
    if len(t) < 8:
        return texto.strip()
    return t[0].upper() + t[1:]


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


NO_PUDE = re.compile(r"\*\*No pude:\*\*\s*(.+)|No pude:\s*(.+)", re.I)


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def claves(texto: str) -> set[str]:
    """Palabras con contenido (sin acentos, sin palabras vacías, con raíz simple)."""
    palabras = re.findall(r"[a-z0-9ñ/.\-]{3,}", normalizar(texto))
    salida = set()
    for p in palabras:
        if p in VACIAS:
            continue
        p = p.strip(".-")
        if len(p) > 5 and p.endswith("es"):
            p = p[:-2]
        elif len(p) > 4 and p.endswith("s"):
            p = p[:-1]
        salida.add(p)
    return salida


def _tokens(texto: str) -> int:
    return int(len(texto) / 3.3) + 1


def _corto(texto: str, n: int = 160) -> str:
    texto = re.sub(r"\s+", " ", texto or "").strip()
    return texto if len(texto) <= n else texto[: n - 1].rstrip() + "…"


def _seguro(texto: str) -> bool:
    return puede_guardarse(texto)[0]


def _desde(cls, d):
    """Crea el registro con los campos que conoce: un archivo de otra versión (con campos de más o de menos) se lee igual."""
    if not isinstance(d, dict):
        return None
    conocidos = {f.name for f in fields(cls)}
    try:
        return cls(**{k: v for k, v in d.items() if k in conocidos})
    except TypeError:                      # falta un campo obligatorio: ese registro no se puede usar
        return None


@dataclass
class Episodio:
    fecha: str
    conversacion: str
    pedido: str
    resultado: str
    claves: list[str]
    archivos: list[str] = field(default_factory=list)
    carril: str = "normal"


@dataclass
class Leccion:
    texto: str
    claves: list[str]
    origen: str = "usuario"          # usuario (lo dijo) | criterio (una medición falló) | herramienta
    veces: int = 1
    fecha: str = ""
    general: bool = False            # "siempre/nunca": aplica aunque el tema no coincida mucho


@dataclass
class Pendiente:
    texto: str
    claves: list[str]
    fecha: str
    conversacion: str = ""
    estado: str = "abierto"          # abierto | hecho


@dataclass
class Trabajo:
    objetivo: str = ""
    hecho: list[str] = field(default_factory=list)
    falta: list[str] = field(default_factory=list)
    decisiones: list[str] = field(default_factory=list)
    actualizado: str = ""


@dataclass
class Recuerdo:
    trabajo: Trabajo | None = None
    episodios: list[Episodio] = field(default_factory=list)
    lecciones: list[Leccion] = field(default_factory=list)
    pendientes: list[Pendiente] = field(default_factory=list)

    @property
    def vacio(self) -> bool:
        return not (self.trabajo and (self.trabajo.objetivo or self.trabajo.falta)) and not (self.episodios or self.lecciones or self.pendientes)


ESQUEMA_TURNO = {"type": "object", "properties": {
    "objetivo": {"type": "string"}, "hecho": {"type": "array", "items": {"type": "string"}},
    "falta": {"type": "array", "items": {"type": "string"}}, "decisiones": {"type": "array", "items": {"type": "string"}},
    "resumen_pedido": {"type": "string"}, "resumen_resultado": {"type": "string"}},
    "required": ["objetivo", "hecho", "falta", "resumen_pedido", "resumen_resultado"]}


class Mente:
    def __init__(self, carpeta: str | Path, ahora: Callable[[], dt.datetime] = dt.datetime.now,
                 max_episodios: int = 2000, max_lecciones: int = 200):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.ahora = ahora
        self.max_episodios = max_episodios
        self.max_lecciones = max_lecciones

    # ------------------------------------------------------------------ archivos
    def _leer(self, nombre: str, defecto):
        try:
            return json.loads((self.carpeta / nombre).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return defecto

    def _escribir(self, nombre: str, datos) -> None:
        ruta = self.carpeta / nombre
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(ruta)

    def episodios(self) -> list[Episodio]:
        ruta = self.carpeta / "episodios.jsonl"
        if not ruta.exists():
            return []
        salida = []
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            try:
                e = _desde(Episodio, json.loads(linea))
            except ValueError:
                continue
            if e:
                salida.append(e)
        return salida

    def lecciones(self) -> list[Leccion]:
        return [x for x in (_desde(Leccion, d) for d in self._leer("lecciones.json", [])) if x]

    def pendientes(self, todos: bool = False) -> list[Pendiente]:
        lista = [x for x in (_desde(Pendiente, d) for d in self._leer("pendientes.json", [])) if x]
        return lista if todos else [p for p in lista if p.estado == "abierto"]

    def trabajo(self, conversacion: str) -> Trabajo:
        d = self._leer("trabajo.json", {}).get(conversacion)
        return (_desde(Trabajo, d) if d else None) or Trabajo()

    def _guardar_trabajo(self, conversacion: str, t: Trabajo) -> None:
        todo = self._leer("trabajo.json", {})
        todo[conversacion] = asdict(t)
        self._escribir("trabajo.json", todo)

    # ------------------------------------------------------------------ recordar
    def recordar(self, pedido: str, conversacion: str = "principal", n_episodios: int = 3) -> Recuerdo:
        c = claves(pedido)
        r = Recuerdo(trabajo=self.trabajo(conversacion))
        hoy = self.ahora()

        def parecido(otras: list[str]) -> float:
            o = set(otras)
            return len(c & o) / max(1, min(len(c), len(o))) if c and o else 0.0

        candidatos = []
        for i, e in enumerate(self.episodios()):
            p = parecido(e.claves)
            if p >= 0.34 and len(c & set(e.claves)) >= 1:
                try:
                    dias = (hoy - dt.datetime.fromisoformat(e.fecha)).days
                except ValueError:
                    dias = 999
                candidatos.append((p - min(dias, 365) / 3650 + i / 1e6, e))
        r.episodios = [e for _, e in sorted(candidatos, key=lambda x: -x[0])[:n_episodios]]
        les = []
        for l in self.lecciones():
            p = parecido(l.claves)
            if p >= 0.34 or l.general:
                les.append((p + l.veces * 0.05 + (0.1 if l.general else 0), l))
        r.lecciones = [l for _, l in sorted(les, key=lambda x: -x[0])[:4]]
        abiertos = self.pendientes()
        relacionados = [p for p in abiertos if parecido(p.claves) >= 0.34]
        r.pendientes = (relacionados or abiertos[-2:])[:3] if abiertos else []
        return r

    def para_el_modelo(self, r: Recuerdo, presupuesto: int = 450) -> str:
        """El bloque 'Lo que recuerdo', por prioridad: trabajo en curso, lecciones, pendientes, episodios."""
        if r.vacio:
            return ""
        partes: list[str] = []
        t = r.trabajo
        if t and (t.objetivo or t.falta):
            linea = f"- Estoy trabajando en: {t.objetivo}" if t.objetivo else "- Trabajo en curso:"
            if t.hecho:
                linea += f". Ya hice: {'; '.join(t.hecho[-4:])}"
            if t.falta:
                linea += f". Falta: {'; '.join(t.falta[:4])}"
            if t.decisiones:
                linea += f". Decidido: {'; '.join(t.decisiones[-3:])}"
            partes.append(linea + ".")
        for l in r.lecciones:
            partes.append(f"- Lección ({'me lo pidió el usuario' if l.origen == 'usuario' else 'medido'}): {l.texto}")
        for p in r.pendientes:
            partes.append(f"- Pendiente desde {p.fecha[:10]}: {p.texto}")
        for e in r.episodios:
            partes.append(f"- El {e.fecha[:10]}: pidió «{e.pedido}» → {e.resultado}" + (f" ({', '.join(e.archivos[:3])})" if e.archivos else ""))
        encabezado = ("## Lo que recuerdo (úsalo si ayuda; no lo repitas si no viene al caso; si el usuario lo contradice, "
                      "manda lo que diga ahora)\n")
        salida, usados = [], _tokens(encabezado)
        for p in partes:
            t_p = _tokens(p)
            if usados + t_p > presupuesto:
                break
            salida.append(p)
            usados += t_p
        return encabezado + "\n".join(salida) if salida else ""

    def buscar(self, tema: str, n: int = 8) -> list[Episodio]:
        c = claves(tema)
        puntuados = [(len(c & set(e.claves)), i, e) for i, e in enumerate(self.episodios())]
        return [e for p, _, e in sorted(puntuados, key=lambda x: (-x[0], -x[1])) if p > 0][:n]

    # ------------------------------------------------------------------ aprender del turno
    def despues_del_turno(self, pedido: str, respuesta: str, conversacion: str = "principal", carril: str = "normal",
                          archivos: list[str] | None = None, criterios_fallidos: list[str] | None = None,
                          resumir: Callable[[str, str, Trabajo], dict | None] | None = None) -> list[str]:
        """Actualiza las cuatro memorias. Devuelve qué aprendió (para avisarlo si hace falta)."""
        aprendido: list[str] = []
        ahora = self.ahora().isoformat(timespec="seconds")
        archivos = [Path(a).name for a in (archivos or [])]
        # 1. lecciones: el usuario corrigió o fijó una regla (sus palabras, tal cual)
        leccion = ""
        if CORRECCION.search(pedido.strip()) or REGLA.search(pedido):
            leccion = limpiar_leccion(pedido)
            if self.aprender(leccion, origen="usuario", general=bool(REGLA.search(pedido))):
                aprendido.append("lección")
        for c in criterios_fallidos or []:
            if self.aprender(f"Antes de entregar, comprueba: {c}", origen="criterio"):
                aprendido.append("lección medida")
        if carril == "rapido" and not archivos:
            return aprendido                       # un saludo no es un episodio
        if "lección" in aprendido and not archivos:
            # una corrección no cambia el tema: queda como decisión del trabajo en curso (si lo hay) y en /lecciones
            anterior = self.trabajo(conversacion)
            if anterior.objetivo and _seguro(leccion):
                anterior.decisiones = list(dict.fromkeys(anterior.decisiones + [_corto(leccion, 100)]))[-6:]
                anterior.actualizado = ahora
                self._guardar_trabajo(conversacion, anterior)
            return aprendido
        # 2. memoria de trabajo y resumen (con el modelo rápido si hay; si no, reglas simples)
        anterior = self.trabajo(conversacion)
        datos = None
        if resumir:
            try:
                datos = resumir(pedido, respuesta, anterior)
            except Exception:
                datos = None
        if not datos:
            datos = self._resumen_simple(pedido, respuesta, anterior, archivos)
        t = Trabajo(objetivo=_corto(datos.get("objetivo") or anterior.objetivo or pedido, 140),
                    hecho=[_corto(x, 100) for x in (anterior.hecho + list(datos.get("hecho") or []))][-8:],
                    falta=[_corto(x, 100) for x in (datos.get("falta") or [])][:6],
                    decisiones=[_corto(x, 100) for x in (anterior.decisiones + list(datos.get("decisiones") or []))][-6:],
                    actualizado=ahora)
        t.hecho = [x for x in dict.fromkeys(t.hecho) if _seguro(x)]
        t.falta = [x for x in t.falta if _seguro(x)]
        t.decisiones = [x for x in dict.fromkeys(t.decisiones) if _seguro(x)]
        if not _seguro(t.objetivo):
            t.objetivo = "(tema con datos privados)"
        self._guardar_trabajo(conversacion, t)
        # 3. episodio
        ped, res = _corto(datos.get("resumen_pedido") or pedido, 150), _corto(datos.get("resumen_resultado") or respuesta, 180)
        if _seguro(ped) and _seguro(res):
            e = Episodio(ahora, conversacion, ped, res, sorted(claves(pedido + " " + " ".join(archivos))), archivos, carril)
            ruta = self.carpeta / "episodios.jsonl"
            with ruta.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(e), ensure_ascii=False) + "\n")
            self._recortar_episodios()
            aprendido.append("episodio")
        # 4. pendientes: lo que la propia entrega dice que no se pudo
        for m in NO_PUDE.finditer(respuesta):
            texto = _corto((m.group(1) or m.group(2) or "").strip(" .;"), 160)
            if texto and texto.lower() not in ("nada", "nada.", "—", "-") and _seguro(texto):
                if self.agregar_pendiente(f"{texto} (de: {ped})", conversacion):
                    aprendido.append("pendiente")
        return aprendido

    def _resumen_simple(self, pedido: str, respuesta: str, anterior: Trabajo, archivos: list[str]) -> dict:
        primera = next((x.strip(" *#-") for x in respuesta.strip().splitlines() if x.strip(" *#-")), "")
        termino = re.match(r"(?i)(listo|hecho|terminé|ya quedó|te dejé|entregué)\b", primera)
        hecho = [f"entregué {', '.join(archivos)}"] if archivos else ([_corto(primera, 100)] if termino else [])
        return {"objetivo": anterior.objetivo or pedido, "hecho": hecho, "falta": anterior.falta,
                "resumen_pedido": pedido, "resumen_resultado": primera or "respondí"}

    def _recortar_episodios(self) -> None:
        ruta = self.carpeta / "episodios.jsonl"
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        if len(lineas) > self.max_episodios:
            ruta.write_text("\n".join(lineas[-self.max_episodios:]) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------ operaciones
    def aprender(self, texto: str, origen: str = "usuario", general: bool = False) -> bool:
        texto = _corto(texto, 220)
        if not texto or not _seguro(texto):
            return False
        lista = self.lecciones()
        c = claves(texto)
        for l in lista:                            # la misma lección otra vez: se refuerza, no se duplica
            o = set(l.claves)
            if c and o and len(c & o) / max(1, min(len(c), len(o))) >= 0.7:
                l.veces += 1
                l.fecha = self.ahora().isoformat(timespec="seconds")
                l.texto = texto if origen == "usuario" else l.texto
                self._escribir("lecciones.json", [asdict(x) for x in lista])
                return True
        lista.append(Leccion(texto, sorted(c), origen, 1, self.ahora().isoformat(timespec="seconds"), general))
        self._escribir("lecciones.json", [asdict(x) for x in lista[-self.max_lecciones:]])
        return True

    def agregar_pendiente(self, texto: str, conversacion: str = "") -> bool:
        if not _seguro(texto):
            return False
        lista = self.pendientes(todos=True)
        c = claves(texto)
        if any(p.estado == "abierto" and len(c & set(p.claves)) / max(1, min(len(c), len(p.claves) or 1)) >= 0.8 for p in lista):
            return False
        lista.append(Pendiente(_corto(texto, 200), sorted(c), self.ahora().isoformat(timespec="seconds"), conversacion))
        self._escribir("pendientes.json", [asdict(p) for p in lista])
        return True

    def marcar_hecho(self, numero: int) -> str:
        lista = self.pendientes(todos=True)
        abiertos = [p for p in lista if p.estado == "abierto"]
        if not 1 <= numero <= len(abiertos):
            return f"No hay un pendiente {numero}. Usa /pendientes para ver la lista."
        abiertos[numero - 1].estado = "hecho"
        self._escribir("pendientes.json", [asdict(p) for p in lista])
        return f"Marqué como hecho: {abiertos[numero - 1].texto}"

    def olvidar(self, texto: str) -> str:
        """Borra de las cuatro memorias lo que contenga ese texto."""
        n = normalizar(texto.strip())
        if len(n) < 3:
            return "Dime qué olvidar (al menos 3 letras)."
        quitados = 0
        lista = self.lecciones()
        nuevas = [l for l in lista if n not in normalizar(l.texto)]
        quitados += len(lista) - len(nuevas)
        self._escribir("lecciones.json", [asdict(l) for l in nuevas])
        pend = self.pendientes(todos=True)
        nuevos = [p for p in pend if n not in normalizar(p.texto)]
        quitados += len(pend) - len(nuevos)
        self._escribir("pendientes.json", [asdict(p) for p in nuevos])
        eps = self.episodios()
        quedan = [e for e in eps if n not in normalizar(e.pedido + " " + e.resultado)]
        quitados += len(eps) - len(quedan)
        (self.carpeta / "episodios.jsonl").write_text("".join(json.dumps(asdict(e), ensure_ascii=False) + "\n" for e in quedan), encoding="utf-8")
        trabajo = self._leer("trabajo.json", {})
        for k, t in list(trabajo.items()):
            if n in normalizar(json.dumps(t, ensure_ascii=False)):
                del trabajo[k]
                quitados += 1
        self._escribir("trabajo.json", trabajo)
        return f"Olvidé {quitados} recuerdo(s) con «{texto.strip()}»." if quitados else f"No tenía nada con «{texto.strip()}»."

    def nueva_conversacion(self, conversacion: str) -> None:
        todo = self._leer("trabajo.json", {})
        if conversacion in todo:
            del todo[conversacion]
            self._escribir("trabajo.json", todo)

    def resumen(self, conversacion: str = "principal") -> str:
        t = self.trabajo(conversacion)
        eps, les, pen = self.episodios(), self.lecciones(), self.pendientes()
        lineas = ["Mi mente (lo que recuerdo para trabajar mejor):"]
        if t.objetivo:
            lineas.append(f"- Trabajo en curso: {t.objetivo}" + (f" · falta: {'; '.join(t.falta[:3])}" if t.falta else ""))
        lineas.append(f"- {_plural(len(eps), 'recuerdo', 'recuerdos')} de conversaciones" + (f"; el último: «{eps[-1].pedido}» ({eps[-1].fecha[:10]})" if eps else ""))
        lineas.append(f"- {_plural(len(les), 'lección', 'lecciones')}" + (": " + " | ".join(l.texto for l in les[-3:]) if les else ""))
        lineas.append(f"- {_plural(len(pen), 'pendiente abierto', 'pendientes abiertos')}" + (": " + " | ".join(p.texto for p in pen[:3]) if pen else ""))
        lineas.append("Comandos: /recuerdas <tema> · /lecciones · /pendientes · /pendiente hecho <n> · /mente olvida <texto>")
        return "\n".join(lineas)

    def texto_lecciones(self) -> str:
        les = self.lecciones()
        if not les:
            return "Todavía no tengo lecciones. Se guardan cuando me corriges («no, así no…») o me pides algo para siempre."
        return "Lecciones:\n" + "\n".join(f"{i}. {l.texto} ({'me lo pediste' if l.origen == 'usuario' else 'lo medí al revisar'}, {_plural(l.veces, 'vez', 'veces')})"
                                         for i, l in enumerate(les, 1))

    def texto_pendientes(self) -> str:
        pen = self.pendientes()
        if not pen:
            return "No hay pendientes abiertos."
        return "Pendientes:\n" + "\n".join(f"{i}. {p.texto} (desde {p.fecha[:10]})" for i, p in enumerate(pen, 1)) + \
               "\nCuando termines uno: /pendiente hecho <número>"


def resumidor(motor, modelo: str) -> Callable[[str, str, Trabajo], dict | None]:
    """Resumen del turno con el modelo rápido (JSON validado). Si falla, la mente usa sus reglas simples."""
    def resumir(pedido: str, respuesta: str, anterior: Trabajo) -> dict | None:
        texto = motor.chat(modelo, [
            {"role": "system", "content": "Actualiza la memoria de trabajo de un asistente. Responde SOLO JSON. Usa frases muy "
                                          "cortas (máx. 12 palabras). 'objetivo': la meta de la conversación (mantén la anterior "
                                          "si sigue igual). 'hecho': lo que se hizo en ESTE turno. 'falta': lo que queda por hacer "
                                          "(vacío si nada). 'decisiones': decisiones tomadas en este turno. No inventes."},
            {"role": "user", "content": f"Memoria anterior: {json.dumps(asdict(anterior), ensure_ascii=False)[:1200]}\n\n"
                                        f"Pedido: {pedido[:1500]}\n\nRespuesta: {respuesta[:2500]}"}],
            formato=ESQUEMA_TURNO, temperatura=0.1)
        d = json.loads(texto)
        return d if isinstance(d, dict) and d.get("resumen_pedido") else None
    return resumir
