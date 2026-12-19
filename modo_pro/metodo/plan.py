"""Plan visible con avance, para los trabajos del carril "proyecto".

Antes de empezar, Mi IA escribe un plan corto (3 a 8 pasos, cada uno con cómo se comprueba). El usuario lo ve como una
lista que se va marcando: puede corregir el rumbo temprano en vez de descubrir al final que se entendió otra cosa. El
modelo marca su avance con la herramienta `marcar_paso`; cada cambio se manda como evento "paso" a la terminal y a la
página.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

ESTADOS = {"pendiente": "☐", "en_curso": "▶", "hecho": "☑", "fallo": "✗", "omitido": "–"}
ESQUEMA_PLAN = {
    "type": "object",
    "properties": {"pasos": {"type": "array", "items": {
        "type": "object",
        "properties": {"paso": {"type": "string"}, "comprobacion": {"type": "string"}},
        "required": ["paso", "comprobacion"]}}},
    "required": ["pasos"],
}
PROMPT_PLAN = (
    "Escribe un plan de trabajo profesional para el pedido. Entre 3 y 8 pasos, en orden, cada uno una acción concreta "
    "(verbo al inicio) y cómo se comprueba que quedó bien (por ejemplo: 'el Word abre y tiene 3 secciones'). El primer paso "
    "casi siempre es reunir lo necesario (leer archivos, buscar datos). El último paso es comprobar contra lo pedido. "
    "No incluyas pasos que no se puedan hacer con las herramientas disponibles.")


@dataclass
class Paso:
    texto: str
    comprobacion: str = ""
    estado: str = "pendiente"
    nota: str = ""


@dataclass
class Plan:
    pasos: list[Paso] = field(default_factory=list)
    al_evento: Callable[[str, dict], None] | None = None

    def emitir(self, tipo: str = "plan") -> None:
        if self.al_evento:
            self.al_evento(tipo, {"pasos": [{"texto": p.texto, "estado": p.estado, "nota": p.nota} for p in self.pasos],
                                  "texto": self.lista()})

    def lista(self) -> str:
        return "\n".join(f"{ESTADOS.get(p.estado, '?')} {i}. {p.texto}" + (f" — {p.nota}" if p.nota else "")
                         for i, p in enumerate(self.pasos, 1))

    def para_el_modelo(self) -> str:
        if not self.pasos:
            return ""
        return ("Plan de trabajo (síguelo en orden; usa marcar_paso al empezar y al terminar cada paso):\n" +
                "\n".join(f"{i}. {p.texto} (se comprueba: {p.comprobacion})" for i, p in enumerate(self.pasos, 1)))

    def marcar(self, numero: int, estado: str, nota: str = "") -> str:
        if not 1 <= numero <= len(self.pasos):
            return f"ERROR: el plan tiene {len(self.pasos)} pasos; no existe el paso {numero}."
        if estado not in ESTADOS:
            return f"ERROR: estado '{estado}' no válido. Usa: {', '.join(ESTADOS)}."
        p = self.pasos[numero - 1]
        p.estado, p.nota = estado, nota[:120]
        self.emitir("paso")
        return f"Paso {numero} → {estado}."

    def completo(self) -> bool:
        return bool(self.pasos) and all(p.estado in ("hecho", "omitido") for p in self.pasos)

    def pendientes(self) -> list[Paso]:
        return [p for p in self.pasos if p.estado not in ("hecho", "omitido")]


def crear_plan(motor, modelo: str, pedido: str, criterios: str = "", herramientas: list[str] | None = None,
               al_evento=None) -> Plan:
    from ..nucleo.llm import pedir_json

    def validar(d):
        n = len(d.get("pasos", []))
        return [] if 3 <= n <= 8 else [f"El plan debe tener entre 3 y 8 pasos, tiene {n}."]

    contenido = f"Pedido:\n{pedido[:3000]}"
    if criterios:
        contenido += f"\n\n{criterios}"
    if herramientas:
        contenido += "\n\nHerramientas disponibles: " + ", ".join(herramientas)
    try:
        d = pedir_json(motor, modelo, [{"role": "system", "content": PROMPT_PLAN}, {"role": "user", "content": contenido}],
                       ESQUEMA_PLAN, intentos=2, validar=validar)
        pasos = [Paso(p["paso"].strip(), p["comprobacion"].strip()) for p in d["pasos"]][:8]
    except Exception:
        pasos = [Paso("Reunir lo necesario (leer archivos, buscar datos)", "tengo los datos que pide el trabajo"),
                 Paso("Hacer la entrega", "existe el archivo o la respuesta completa"),
                 Paso("Comprobar contra lo pedido", "cada criterio de terminado se cumple")]
    plan = Plan(pasos, al_evento)
    plan.emitir("plan")
    return plan
