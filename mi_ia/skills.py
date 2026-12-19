"""Skills: instrucciones por tipo de tarea, compartidas con ÓMNIA web (omnia-web/skills/).

Cada skill es un .md con pasos concretos. El índice (indice.json) dice con qué frases se activa.
Se cargan bajo demanda y se añaden al prompt de sistema del cerebro conversacional.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import config

CARPETA = config.RAIZ / "omnia-web" / "skills"
MAX_SKILLS = 2


def _normalizar(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_acentos if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=1)
def indice() -> list[dict]:
    ruta = CARPETA / "indice.json"
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))["skills"]
    except (OSError, ValueError, KeyError):
        return []


def elegir(mensaje: str, limite: int = MAX_SKILLS) -> list[dict]:
    """Skills cuyo disparador aparece en el mensaje como palabra o frase completa."""
    texto = f" {_normalizar(mensaje)} "
    elegidas = []
    for skill in indice():
        for disparador in skill.get("disparadores", []):
            patron = r"(?<![a-z0-9])" + re.escape(_normalizar(disparador)) + r"(?![a-z0-9])"
            if re.search(patron, texto):
                elegidas.append(skill)
                break
        if len(elegidas) >= limite:
            break
    return elegidas


def _cuerpo(archivo: str) -> str:
    ruta = (CARPETA / archivo).resolve()
    if not ruta.is_relative_to(CARPETA.resolve()) or not ruta.is_file():
        return ""
    texto = ruta.read_text(encoding="utf-8")
    return re.sub(r"\A---.*?---\s*", "", texto, flags=re.S).strip()  # quita el encabezado


def texto_para(mensaje: str) -> tuple[str, list[str]]:
    """Texto listo para el prompt de sistema y los nombres de las skills usadas."""
    elegidas = elegir(mensaje)
    bloques = [f"[SKILL {s['nombre']}]\n{_cuerpo(s['archivo'])}" for s in elegidas]
    bloques = [b for b in bloques if b.strip().count("\n")]
    if not bloques:
        return "", []
    return "SKILLS ACTIVAS (sigue estos pasos para esta tarea):\n\n" + "\n\n".join(bloques), [s["nombre"] for s in elegidas]
