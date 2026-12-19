"""Documentación y textos largos de calidad.

Problema: un modelo de 7B escribe textos largos "planos" y con errores si se le pide todo de una
vez. Solución: escribir por etapas y revisar con medidas objetivas.
    1. Esquema: lector, propósito, secciones con su idea principal (lo más importante primero).
    2. Redactar sección por sección, con las fuentes de esa sección a la vista.
    3. Revisar cada sección con medidas: legibilidad (Fernández-Huerta para español), frases
       largas, relleno, afirmaciones sin fuente, repeticiones.
    4. Corregir solo lo que la revisión señaló y ensamblar con referencias.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

from ..nucleo.llm import pedir_json

RELLENO = ["cabe mencionar", "es importante destacar", "cabe destacar", "en la actualidad", "hoy en día", "sin lugar a dudas",
           "a lo largo de la historia", "en conclusión podemos decir", "es por ello que", "de alguna manera", "básicamente",
           "realmente", "literalmente", "en el presente trabajo", "vale la pena mencionar", "como todos sabemos"]


def _sin_acentos(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def silabas(palabra: str) -> int:
    """Cuenta sílabas en español de forma aproximada (grupos vocálicos con hiato básico)."""
    p = palabra.lower()
    p = re.sub(r"[^a-záéíóúüñ]", "", p)
    if not p:
        return 0
    grupos = re.findall(r"[aeiouáéíóúü]+", p)
    total = 0
    for g in grupos:
        # Hiato: dos vocales fuertes juntas o una débil acentuada.
        fuertes = re.findall(r"[aeoáéó]", g)
        n = 1 + max(0, len(fuertes) - 1) + len(re.findall(r"[íú]", g)) * (1 if len(g) > 1 else 0)
        total += min(n, len(g))
    return max(1, total)


def frases(texto: str) -> list[str]:
    limpio = re.sub(r"```.*?```", " ", texto, flags=re.S)
    limpio = re.sub(r"^#+\s.*$", " ", limpio, flags=re.M)
    partes = re.split(r"(?<=[.!?¿¡…])\s+|\n{2,}", limpio)
    return [p.strip() for p in partes if len(re.findall(r"\w+", p)) >= 3]


def legibilidad(texto: str) -> float:
    """Índice de Fernández-Huerta: 206.84 − 0.60·(sílabas por 100 palabras) − 1.02·(frases por 100 palabras)."""
    fr = frases(texto)
    palabras = [w for f in fr for w in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", f)]
    if not palabras:
        return 0.0
    p = (sum(silabas(w) for w in palabras) / len(palabras)) * 100
    f = (len(fr) / len(palabras)) * 100
    return round(206.84 - 0.60 * p - 1.02 * f, 1)


def nivel(indice: float) -> str:
    for limite, nombre in ((90, "muy fácil"), (80, "fácil"), (70, "algo fácil"), (60, "normal"), (50, "algo difícil"), (30, "difícil")):
        if indice >= limite:
            return nombre
    return "muy difícil"


def revisar_texto(texto: str, max_palabras_frase: int = 30) -> dict:
    fr = frases(texto)
    avisos = []
    largas = [f for f in fr if len(f.split()) > max_palabras_frase]
    if largas:
        avisos.append(f"{len(largas)} frase(s) de más de {max_palabras_frase} palabras; ejemplo: «{largas[0][:80]}…»")
    bajo = _sin_acentos(texto.lower())
    rellenos = [r for r in RELLENO if _sin_acentos(r) in bajo]
    if rellenos:
        avisos.append("Frases de relleno: " + ", ".join(rellenos[:6]))
    sin_fuente = [f for f in fr if re.search(r"\b(19|20)\d{2}\b|\d+([.,]\d+)?\s?%|\b\d{3,}\b", f)
                  and not re.search(r"\[\d+\]|\(\w[^)]*\d{4}\)|https?://|según|fuente", f, re.I)]
    if sin_fuente:
        avisos.append(f"{len(sin_fuente)} afirmación(es) con números o fechas sin fuente; ejemplo: «{sin_fuente[0][:80]}»")
    palabras = [w.lower() for w in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{6,}", texto)]
    repetidas = [w for w, n in Counter(palabras).most_common(5) if n >= max(4, len(palabras) // 60)]
    if repetidas:
        avisos.append("Palabras muy repetidas: " + ", ".join(repetidas))
    indice = legibilidad(texto)
    return {"legibilidad": indice, "nivel": nivel(indice), "frases": len(fr), "palabras": len(re.findall(r"\w+", texto)),
            "frases_largas": len(largas), "relleno": rellenos, "sin_fuente": sin_fuente[:10], "avisos": avisos}


ESQUEMA_ESQUEMA = {"type": "object", "required": ["titulo", "lector", "secciones"],
                   "properties": {"titulo": {"type": "string"}, "lector": {"type": "string"}, "proposito": {"type": "string"},
                                  "secciones": {"type": "array", "minItems": 1, "items": {
                                      "type": "object", "required": ["titulo", "idea"],
                                      "properties": {"titulo": {"type": "string"}, "idea": {"type": "string"},
                                                     "palabras": {"type": "integer"}}}}}}


def escribir_largo(cliente, modelo: str, tema: str, lector: str, palabras: int = 1500, fuentes: list[dict] | None = None,
                   nota=lambda _: None) -> dict:
    """Escribe un documento largo por etapas. `fuentes` = [{"id": 1, "titulo": ..., "url": ..., "texto": ...}]."""
    fuentes = fuentes or []
    lista_fuentes = "\n".join(f"[{f['id']}] {f['titulo']} — {f.get('url', '')}\n{f.get('texto', '')[:800]}" for f in fuentes)
    esquema = pedir_json(cliente, modelo, [
        {"role": "system", "content": "Planeas documentos claros: lo más importante primero, secciones con una idea cada una."},
        {"role": "user", "content": f"Tema: {tema}\nLector: {lector}\nExtensión total: {palabras} palabras.\n"
                                    f"Fuentes disponibles:\n{lista_fuentes or '(ninguna)'}\nDevuelve el esquema en JSON."}],
        ESQUEMA_ESQUEMA)
    nota(f"Esquema: {len(esquema['secciones'])} secciones para {esquema['lector']}")
    partes, revisiones = [f"# {esquema['titulo']}\n"], []
    por_seccion = max(120, palabras // max(1, len(esquema["secciones"])))
    for i, s in enumerate(esquema["secciones"], 1):
        pedido = (f"Escribe la sección «{s['titulo']}» (idea principal: {s['idea']}) para {lector}, en unas "
                  f"{s.get('palabras') or por_seccion} palabras. Frases cortas, sin relleno. Cita las fuentes con [n] "
                  f"cuando uses un dato. No inventes datos que no estén en las fuentes.\nFuentes:\n{lista_fuentes or '(ninguna: no des cifras)'}")
        texto = cliente.chat(modelo, [{"role": "user", "content": pedido}])
        r = revisar_texto(texto)
        if r["avisos"]:
            texto = cliente.chat(modelo, [{"role": "user", "content": pedido},
                                          {"role": "assistant", "content": texto},
                                          {"role": "user", "content": "Corrige solo esto y devuelve la sección completa:\n- " + "\n- ".join(r["avisos"])}])
            r = revisar_texto(texto)
        revisiones.append({"seccion": s["titulo"], **{k: r[k] for k in ("legibilidad", "nivel", "avisos")}})
        partes.append(f"## {s['titulo']}\n\n{texto.strip()}\n")
        nota(f"Sección {i}/{len(esquema['secciones'])}: legibilidad {r['legibilidad']} ({r['nivel']})")
    if fuentes:
        partes.append("## Referencias\n\n" + "\n".join(f"[{f['id']}] {f['titulo']}. {f.get('url', '')}" +
                                                       (f" (consultado el {f['fecha']})" if f.get("fecha") else "") for f in fuentes))
    documento = "\n".join(partes)
    return {"documento": documento, "esquema": esquema, "revisiones": revisiones, "revision_final": revisar_texto(documento)}


def portada_escolar(datos: dict) -> str:
    """Portada en Markdown con los datos que el usuario dio (nunca se inventan)."""
    campos = [("institucion", ""), ("materia", "Materia"), ("titulo", ""), ("alumno", "Alumno"), ("grupo", "Grupo"),
              ("profesor", "Profesor"), ("fecha", "Fecha")]
    lineas = []
    for clave, etiqueta in campos:
        if datos.get(clave):
            lineas.append(f"**{etiqueta}:** {datos[clave]}" if etiqueta else f"# {datos[clave]}" if clave == "titulo" else f"**{datos[clave]}**")
    return "\n\n".join(lineas) + "\n\n---\n"
