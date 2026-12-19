"""Bitácora de cada tarea: notas cortas para el usuario y eventos detallados en JSONL.

Las notas siguen la regla "te digo qué hago en una frase y sigo trabajando". Todo lo que se
escribe pasa por privacidad.censurar, para no dejar datos personales en disco.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Callable

from .privacidad import censurar


def corto(texto: str, maximo: int) -> str:
    """Acorta un texto sin partir palabras: 'decisión recordada en esta s' se ve descuidado."""
    t = " ".join(str(texto).split())
    if len(t) <= maximo:
        return t
    recorte = t[:maximo - 1]
    espacio = recorte.rfind(" ")
    if espacio > maximo // 2:
        recorte = recorte[:espacio]
    return recorte.rstrip(" ,;:.") + "…"


class Bitacora:
    def __init__(self, ruta: str | Path | None = None, mostrar: Callable[[str], None] = print):
        self.ruta = Path(ruta) if ruta else None
        if self.ruta:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.mostrar = mostrar
        self.notas: list[str] = []

    def _escribir(self, registro: dict) -> None:
        if not self.ruta:
            return
        with open(self.ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")

    def nota(self, texto: str) -> None:
        texto = censurar(texto)
        self.notas.append(texto)
        self.mostrar(texto)
        self._escribir({"t": dt.datetime.now().isoformat(timespec="seconds"), "tipo": "nota", "texto": texto})

    def evento(self, tipo: str, **datos) -> None:
        limpio = json.loads(censurar(json.dumps(datos, ensure_ascii=False, default=str)))
        self._escribir({"t": dt.datetime.now().isoformat(timespec="seconds"), "tipo": tipo, **limpio})

    def leer(self) -> list[dict]:
        if not self.ruta or not self.ruta.exists():
            return []
        return [json.loads(l) for l in self.ruta.read_text(encoding="utf-8").splitlines() if l.strip()]
