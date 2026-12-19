"""Meter cada petición en el tope de la cuenta gratis de GitHub Models.

Con la cuenta gratis, casi todos los modelos aceptan 8,000 tokens de entrada por petición (aunque el modelo sepa leer
un millón). Eso incluye el mensaje de sistema, el historial, los resultados de herramientas **y los esquemas de las
herramientas**. `ajustar` hace caber todo sin romper la conversación:

1. Esquemas: si ocupan más del 30 % del tope, se compactan (descripción de una línea, sin descripción de parámetros).
2. Resultados viejos de herramientas: se recortan a 600 caracteres (cabeza y cola).
3. Turnos viejos: se quitan completos (un mensaje del asistente con llamadas siempre sale junto con sus resultados).
4. Resultados del turno actual: se recortan cada vez más (cabeza y cola, con aviso de cuánto se quitó).
5. Mensaje de sistema: al final se recorta conservando el principio (identidad y reglas) y el final (criterios y plan).

El último mensaje del usuario nunca se quita. El informe dice qué se recortó, para que Mi IA lo pueda explicar.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field

CARACTERES_POR_TOKEN = 3.3   # español con algo de código y JSON


def tokens(texto: str) -> int:
    return int(len(texto) / CARACTERES_POR_TOKEN) + 1


def tokens_mensaje(m: dict) -> int:
    contenido = m.get("content")
    if isinstance(contenido, list):
        t = sum(tokens(p.get("text", "")) if p.get("type") == "text" else 85 for p in contenido)
    else:
        t = tokens(str(contenido or ""))
    if m.get("tool_calls"):
        t += tokens(json.dumps(m["tool_calls"], ensure_ascii=False))
    return t + 4


def tokens_herramientas(herramientas: list[dict] | None) -> int:
    return tokens(json.dumps(herramientas or [], ensure_ascii=False))


def compactar_esquema(h: dict) -> dict:
    h = copy.deepcopy(h)
    f = h.get("function", h)
    f["description"] = (f.get("description") or "").split("\n")[0].split(". ")[0][:160]
    for p in (f.get("parameters") or {}).get("properties", {}).values():
        p.pop("description", None)
    return h


def recortar(texto: str, maximo: int) -> str:
    if len(texto) <= maximo:
        return texto
    cabeza = int(maximo * 0.7)
    cola = max(0, maximo - cabeza - 60)
    return texto[:cabeza] + f"\n[… se quitaron {len(texto) - cabeza - cola} caracteres para caber en el límite …]\n" + (texto[-cola:] if cola else "")


@dataclass
class Ajuste:
    mensajes: list[dict]
    herramientas: list[dict] | None
    tokens: int
    acciones: list[str] = field(default_factory=list)

    def aviso(self) -> str:
        return ("Para caber en el límite de la nube: " + "; ".join(self.acciones) + ".") if self.acciones else ""


def _bloques(mensajes: list[dict]) -> list[list[int]]:
    """Agrupa índices: cada asistente con llamadas va junto con los resultados que le siguen."""
    bloques: list[list[int]] = []
    i = 0
    while i < len(mensajes):
        m = mensajes[i]
        if m.get("role") == "assistant" and m.get("tool_calls"):
            grupo = [i]
            j = i + 1
            while j < len(mensajes) and mensajes[j].get("role") == "tool":
                grupo.append(j)
                j += 1
            bloques.append(grupo)
            i = j
        else:
            bloques.append([i])
            i += 1
    return bloques


def ajustar(mensajes: list[dict], herramientas: list[dict] | None, limite: int, reserva_salida: int = 0) -> Ajuste:
    limite = max(1000, limite - reserva_salida - 64)
    msgs = copy.deepcopy(mensajes)
    hs = copy.deepcopy(herramientas) if herramientas else None
    acciones: list[str] = []

    def total() -> int:
        return sum(tokens_mensaje(m) for m in msgs) + tokens_herramientas(hs)

    if total() <= limite:
        return Ajuste(msgs, hs, total())
    # 1. esquemas compactos
    if hs and tokens_herramientas(hs) > limite * 0.30:
        hs = [compactar_esquema(h) for h in hs]
        acciones.append(f"descripciones cortas en {len(hs)} herramientas")
    # índice del último mensaje del usuario (no se toca)
    ultimo_usuario = max((i for i, m in enumerate(msgs) if m.get("role") == "user"), default=len(msgs) - 1)
    # 2. resultados viejos recortados
    if total() > limite:
        n = 0
        for i, m in enumerate(msgs):
            if i < ultimo_usuario and m.get("role") == "tool" and len(str(m.get("content", ""))) > 600:
                m["content"] = recortar(str(m["content"]), 600)
                n += 1
        if n:
            acciones.append(f"{n} resultados viejos de herramientas recortados")
    # 3. turnos viejos fuera
    if total() > limite:
        quitados = 0
        while total() > limite:
            bloques = [b for b in _bloques(msgs) if msgs[b[0]].get("role") != "system" and b[-1] < ultimo_usuario]
            if not bloques:
                break
            for i in reversed(bloques[0]):
                del msgs[i]
            quitados += len(bloques[0])
            ultimo_usuario -= len(bloques[0])
        if quitados:
            acciones.append(f"{quitados} mensajes viejos de la conversación fuera")
    # 4. resultados del turno actual cada vez más cortos
    tope = 4000
    while total() > limite and tope >= 300:
        cambio = False
        for m in msgs[ultimo_usuario:]:
            if m.get("role") == "tool" and len(str(m.get("content", ""))) > tope:
                m["content"] = recortar(str(m["content"]), tope)
                cambio = True
        if cambio and f"resultados de este turno recortados" not in " ".join(acciones):
            acciones.append("resultados de este turno recortados")
        tope = int(tope * 0.6)
    # 5. sistema recortado
    if total() > limite and msgs and msgs[0].get("role") == "system":
        sobra = total() - limite
        texto = str(msgs[0]["content"])
        nuevo_largo = max(800, len(texto) - int(sobra * CARACTERES_POR_TOKEN) - 200)
        if nuevo_largo < len(texto):
            cabeza = int(nuevo_largo * 0.55)
            msgs[0]["content"] = texto[:cabeza] + "\n[… parte del manual omitida por el límite de la nube …]\n" + texto[-(nuevo_largo - cabeza):]
            acciones.append("manual del sistema recortado")
    # 6. último recurso: el mensaje del usuario por el principio
    if total() > limite:
        m = msgs[ultimo_usuario]
        if isinstance(m.get("content"), str):
            exceso = int((total() - limite) * CARACTERES_POR_TOKEN) + 100
            m["content"] = "[…] " + m["content"][exceso:]
            acciones.append("tu mensaje era muy largo: usé su parte final")
    return Ajuste(msgs, hs, total(), acciones)
