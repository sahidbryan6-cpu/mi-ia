"""Limpieza de artículos de Wikipedia y corte en pasajes."""
from __future__ import annotations

import re

from .texto import oraciones

FIN_DE_CONTENIDO = re.compile(
    r"^(Referencias|Véase también|Enlaces externos|Bibliografía|Notas|Fuentes|Notas y referencias|"
    r"Lecturas adicionales|Galería)\s*$",
    re.M,
)
MIN_LINEA = 40          # líneas más cortas suelen ser títulos o listas
MIN_PALABRAS_ARTICULO = 30


def es_desambiguacion(texto: str) -> bool:
    inicio = texto[:300].lower()
    return "puede referirse a" in inicio or "puede hacer referencia a" in inicio


def parrafos(texto: str) -> list[str]:
    """Párrafos útiles de un artículo: sin secciones finales, títulos ni listas cortas."""
    corte = FIN_DE_CONTENIDO.search(texto)
    if corte:
        texto = texto[: corte.start()]
    salida = []
    for linea in texto.split("\n"):
        linea = re.sub(r"\s+", " ", linea).strip()
        if len(linea) >= MIN_LINEA and not linea.startswith(("|", "{", "*", "#")):
            salida.append(linea)
    return salida


def pasajes(parrafos_: list[str], palabras_por_pasaje: int, maximo: int) -> list[str]:
    """Agrupa oraciones completas hasta llegar a ~palabras_por_pasaje palabras."""
    salida: list[str] = []
    actual: list[str] = []
    n = 0
    for parrafo in parrafos_:
        for oracion in oraciones(parrafo):
            actual.append(oracion)
            n += len(oracion.split())
            if n >= palabras_por_pasaje:
                salida.append(" ".join(actual))
                actual, n = [], 0
                if len(salida) >= maximo:
                    return salida
        # un párrafo nuevo es buen punto de corte si ya hay bastante texto
        if n >= palabras_por_pasaje // 2:
            salida.append(" ".join(actual))
            actual, n = [], 0
            if len(salida) >= maximo:
                return salida
    if actual:
        salida.append(" ".join(actual))
    return salida[:maximo]
