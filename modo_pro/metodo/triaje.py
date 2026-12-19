"""Clasificar cada pedido antes de trabajar: rápido, normal o proyecto.

Un profesional no trata igual "¿qué hora es?" que "hazme la página del gimnasio con tienda y pagos". El carril decide
cuánto método se usa: si se cargan habilidades, si se escribe un plan visible, si se revisa la entrega, cuántas vueltas
de herramientas se permiten y si el modelo piensa antes de responder. Esto hace a Mi IA más rápida en lo simple y más
cuidadosa en lo grande, sin cambiar el modelo.

Las reglas son explícitas (no dependen de que el modelo "adivine") y cada decisión trae su motivo, que se muestra al
usuario como aviso: "Carril proyecto: pide varias entregas (página, tienda, pagos)".
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


def _normal(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


@dataclass
class Carril:
    nombre: str                 # rapido | normal | proyecto
    motivo: str
    habilidades: bool = True
    plan: bool = False
    revisar: str = "no"         # no | breve | completa
    max_vueltas: int = 8
    pensar: bool = False
    criterios: bool = False     # definir "terminado" antes de empezar
    segundo_plano: bool = False # ofrecer mandarlo a la cola
    senales: list[str] = field(default_factory=list)

    def aviso(self) -> str:
        return f"Carril {self.nombre}: {self.motivo}"


SALUDO = re.compile(r"^(hola|buen[oa]s?( d[ií]as| tardes| noches)?|hey|qu[eé] onda|gracias|ok|va|sale|perfecto|adi[oó]s)\b[\s!.,¡¿?]*$")
PREGUNTA_CORTA = re.compile(r"^(qu[eé]|cu[aá]l|cu[aá]nto|cu[aá]ndo|d[oó]nde|qui[eé]n|c[oó]mo se dice|es verdad)\b")
VERBOS_ENTREGA = re.compile(r"\b(haz|hazme|crea|cr[eé]ame|genera|escribe|redacta|arma|prepara|dise[nñ]a|programa|"
                            r"desarrolla|construye|edita|traduce|resume|analiza|investiga|calcula|convierte|corrige|arregla)\b")
ENTREGABLES = {
    "word": r"\b(word|docx|informe|reporte|ensayo|carta|documento)\b",
    "excel": r"\b(excel|xlsx|hoja de c[aá]lculo|tabla de gastos|presupuesto)\b",
    "presentacion": r"\b(presentaci[oó]n|diapositivas|powerpoint|pptx|exposici[oó]n)\b",
    "pagina": r"\b(p[aá]gina|sitio|landing|web)\b",
    "app": r"\b(app|aplicaci[oó]n|sistema|programa completo|backend|base de datos|api)\b",
    "video": r"\b(video|clip|reel|tiktok|short)s?\b",
    "render": r"\b(render|3d|blender|modelo 3d|escena)\b",
    "cartel": r"\b(cartel|p[oó]ster|flyer|logo|marca|post para)\b",
    "pieza": r"\b(pieza|stl|impresi[oó]n 3d|imprimir en 3d|soporte)\b",
    "investigacion": r"\b(investiga|investigaci[oó]n|compara fuentes|estado del arte)\b",
    "datos": r"\b(csv|datos|gr[aá]fica|estad[ií]stica)\b",
}
PROYECTO = re.compile(r"\b(completo|completa|todo el|toda la|desde cero|con (tienda|pagos|login|base de datos|panel)|"
                      r"varias? (p[aá]ginas|pantallas|secciones)|sistema de|proyecto|m[oó]dulos|y adem[aá]s|paso a paso)\b")
DIFICIL = re.compile(r"\b(demuestra|optimiza|arquitectura|a fondo|profund[oa]|compara|eval[uú]a|por qu[eé]|depura|"
                     r"complej[oa]|dif[ií]cil|estrategia|diagn[oó]stica)\b")
LARGO_PALABRAS = 60


def clasificar(pedido: str, hay_contexto: bool = False, area: str = "", habilidades: list[str] | None = None) -> Carril:
    """Devuelve el carril y por qué. `hay_contexto` = la conversación ya tiene mensajes (un "sí, hazlo" no es plática)."""
    texto = pedido.strip()
    t = _normal(texto)
    palabras = len(texto.split())
    entregables = [n for n, p in ENTREGABLES.items() if re.search(p, t)]
    senales = []
    if entregables:
        senales.append("entregables: " + ", ".join(entregables))
    hab = list(habilidades or [])
    verbo = bool(VERBOS_ENTREGA.search(t))
    dificil = bool(DIFICIL.search(t))

    # Proyecto: varias entregas, palabras de proyecto, o un pedido largo con verbo de entrega
    razones = []
    if len(entregables) >= 3 or (len(entregables) >= 2 and verbo and PROYECTO.search(t)):
        razones.append(f"pide varias entregas ({', '.join(entregables)})")
    if PROYECTO.search(t) and verbo and (entregables or area in ("programacion", "diseno")):
        razones.append("tiene alcance de proyecto")
    if verbo and palabras >= LARGO_PALABRAS:
        razones.append(f"es un pedido largo ({palabras} palabras)")
    if razones:
        return Carril("proyecto", "; ".join(dict.fromkeys(razones)), habilidades=True, plan=True, revisar="completa",
                      max_vueltas=16, pensar=True, criterios=True, segundo_plano=palabras >= LARGO_PALABRAS or len(entregables) >= 3,
                      senales=senales)

    # Rápido: saludo, pregunta corta sin entregable, o confirmación con contexto
    if SALUDO.match(t) or (palabras <= 12 and not entregables and not verbo and not hab and not dificil
                           and (PREGUNTA_CORTA.match(t) or palabras <= 4 or t.endswith("?"))):
        return Carril("rapido", "plática o pregunta corta: respondo directo", habilidades=False, revisar="no",
                      max_vueltas=3, senales=senales)

    # Normal: una entrega o una pregunta que pide trabajo
    revisar = "breve" if (entregables or verbo) else "no"
    return Carril("normal", ("una entrega: " + ", ".join(entregables)) if entregables else
                  ("trabajo de una sola parte" if verbo else "pregunta que necesita herramientas o una habilidad"),
                  habilidades=True, plan=False, revisar=revisar, max_vueltas=8, pensar=dificil,
                  criterios=bool(entregables), senales=senales)
