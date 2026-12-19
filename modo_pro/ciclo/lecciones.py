"""Guardar lo aprendido, sin datos personales, para no repetir errores.

Ejemplos de lecciones: "no entrenar en esta laptop, usar Colab", "en este proyecto las pruebas se
corren con node --test", "el reemplazo falló porque el archivo usa CRLF".
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from ..contexto.proyecto import fichas
from ..nucleo.privacidad import puede_guardarse


class Lecciones:
    def __init__(self, ruta: str | Path, maximo: int = 300):
        self.ruta = Path(ruta)
        self.maximo = maximo
        self.items: list[dict] = []
        if self.ruta.exists():
            self.items = json.loads(self.ruta.read_text(encoding="utf-8"))

    def _guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.ruta)

    def agregar(self, texto: str, area: str = "general", origen: str = "") -> tuple[bool, str]:
        texto = " ".join(texto.split())[:400]
        if len(texto) < 10:
            return False, "lección demasiado corta"
        ok, tipos = puede_guardarse(texto)
        if not ok:
            return False, f"no se guarda: contiene datos sensibles ({', '.join(tipos)})"
        nuevas = set(fichas(texto))
        for it in self.items:
            viejas = set(fichas(it["texto"]))
            if nuevas and len(nuevas & viejas) / len(nuevas | viejas) > 0.8:
                it["veces"] += 1
                it["ultima"] = dt.date.today().isoformat()
                self._guardar()
                return True, "ya existía: aumenté su peso"
        self.items.append({"texto": texto, "area": area, "veces": 1, "origen": origen,
                           "creada": dt.date.today().isoformat(), "ultima": dt.date.today().isoformat()})
        self.items = sorted(self.items, key=lambda x: (-x["veces"], x["ultima"]), reverse=False)[: self.maximo]
        self._guardar()
        return True, "guardada"

    def relevantes(self, pedido: str, area: str = "general", k: int = 5) -> list[str]:
        q = set(fichas(pedido))
        puntuadas = []
        for it in self.items:
            s = len(q & set(fichas(it["texto"]))) + (2 if it["area"] == area else 0) + min(3, it["veces"] - 1) * 0.5
            if s > 0:
                puntuadas.append((s, it["texto"]))
        return [t for _, t in sorted(puntuadas, key=lambda x: -x[0])[:k]]
