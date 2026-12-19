"""Investigación a fondo por pasos pequeños, pensada para el límite de 8,000 tokens por petición.

Un modelo de la cuenta gratis no puede leer diez páginas de una vez. Este módulo hace lo que haría un investigador:

1. **Consultas:** de la pregunta salen 2 a 4 búsquedas distintas (el modelo rápido las propone; si falla, se usan
   variantes de la pregunta).
2. **Buscar:** cada consulta con el buscador de Mi IA; se juntan los resultados sin repetir dominio de más.
3. **Leer y resumir:** cada página se lee (texto limpio, recortado) y el modelo rápido extrae solo los datos que
   responden la pregunta, con la fecha si la hay. Cada resumen cabe holgado en una petición.
4. **Sintetizar:** el modelo general escribe la respuesta con los resúmenes, citando [1], [2]… y avisando si las
   fuentes no coinciden o son viejas.

Las páginas se leen desde tu PC (es solo descargar texto, casi no usa memoria); el pensamiento ocurre en la nube.
Todo es inyectable (buscar, leer, modelo) para probarlo sin internet.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlparse

ESQUEMA_CONSULTAS = {"type": "object", "properties": {"consultas": {"type": "array", "items": {"type": "string"}}},
                     "required": ["consultas"]}


@dataclass
class Fuente:
    numero: int
    titulo: str
    url: str
    resumen: str


@dataclass
class Investigacion:
    pregunta: str
    respuesta: str = ""
    consultas: list[str] = field(default_factory=list)
    fuentes: list[Fuente] = field(default_factory=list)
    fallidas: list[str] = field(default_factory=list)

    def texto(self) -> str:
        lineas = [self.respuesta.strip(), "", "Fuentes:"] + [f"[{f.numero}] {f.titulo} — {f.url}" for f in self.fuentes]
        if self.fallidas:
            lineas.append(f"(No pude leer {len(self.fallidas)} página(s): {', '.join(self.fallidas[:3])})")
        return "\n".join(lineas)


def _consultas(pregunta: str, chat: Callable, modelo: str, n: int) -> list[str]:
    try:
        r = chat(modelo, [{"role": "system", "content": "Propón búsquedas web cortas (2 a 6 palabras), distintas entre sí, en el "
                                                          "idioma más útil para el tema. Responde solo JSON."},
                          {"role": "user", "content": f"Pregunta: {pregunta}\nDame {n} búsquedas."}], formato=ESQUEMA_CONSULTAS)
        lista = [c.strip() for c in json.loads(r).get("consultas", []) if isinstance(c, str) and c.strip()]
        if lista:
            return lista[:n]
    except Exception:
        pass
    base = re.sub(r"[¿?¡!.,]", "", pregunta).strip()
    return [base, base + " 2026", base + " explicación"][:n]


def investigar(pregunta: str, buscar: Callable[[str, int], list], leer: Callable[[str], str], chat: Callable,
               modelo_rapido: str, modelo_general: str, consultas: int = 3, paginas: int = 6, caracteres_por_pagina: int = 9000,
               al_evento: Callable[[str, dict], None] | None = None) -> Investigacion:
    ev = al_evento or (lambda tipo, datos: None)
    inv = Investigacion(pregunta)
    inv.consultas = _consultas(pregunta, chat, modelo_rapido, consultas)
    vistos, por_dominio, candidatos = set(), {}, []
    for c in inv.consultas:
        ev("estado", {"texto": f"Buscando: {c}"})
        for r in buscar(c, 6) or []:
            url = getattr(r, "url", None) or (r.get("url") if isinstance(r, dict) else "")
            titulo = getattr(r, "titulo", None) or (r.get("titulo") or r.get("title") if isinstance(r, dict) else "") or url
            if not url or url in vistos:
                continue
            dominio = urlparse(url).netloc
            if por_dominio.get(dominio, 0) >= 2:
                continue
            vistos.add(url)
            por_dominio[dominio] = por_dominio.get(dominio, 0) + 1
            candidatos.append((titulo, url))
    for titulo, url in candidatos:
        if len(inv.fuentes) >= paginas:
            break
        ev("estado", {"texto": f"Leyendo: {titulo[:60]}"})
        try:
            texto = leer(url)[:caracteres_por_pagina]
        except Exception:
            inv.fallidas.append(url)
            continue
        if len(texto.strip()) < 200:
            inv.fallidas.append(url)
            continue
        try:
            resumen = chat(modelo_rapido, [
                {"role": "system", "content": "Extrae SOLO los datos de la página que ayudan a responder la pregunta: cifras, "
                                              "fechas, nombres, condiciones. Máximo 8 viñetas. Si no hay nada útil, responde: NADA."},
                {"role": "user", "content": f"Pregunta: {pregunta}\n\nPágina «{titulo}» ({url}):\n{texto}"}])
        except Exception:
            inv.fallidas.append(url)
            continue
        if resumen.strip().upper().startswith("NADA"):
            continue
        inv.fuentes.append(Fuente(len(inv.fuentes) + 1, titulo, url, resumen.strip()[:2500]))
    if not inv.fuentes:
        inv.respuesta = ("No encontré fuentes útiles para responder con seguridad. Prueba con una pregunta más concreta "
                         "o dime un sitio donde buscar.")
        return inv
    material = "\n\n".join(f"[{f.numero}] {f.titulo} ({f.url})\n{f.resumen}" for f in inv.fuentes)
    ev("estado", {"texto": f"Escribiendo la respuesta con {len(inv.fuentes)} fuentes"})
    inv.respuesta = chat(modelo_general, [
        {"role": "system", "content": "Responde en español, claro y directo, SOLO con lo que dicen los resúmenes. Cita cada dato "
                                      "con su número [n]. Si las fuentes no coinciden o pueden estar desactualizadas, dilo. "
                                      "Empieza por la respuesta corta."},
        {"role": "user", "content": f"Pregunta: {pregunta}\n\nResúmenes de fuentes:\n{material}"}])
    return inv
