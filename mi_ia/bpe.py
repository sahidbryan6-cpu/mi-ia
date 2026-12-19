"""Tokenizador BPE a nivel de bytes, programado desde cero.

Empieza con los 256 bytes posibles y aprende a unir los pares más frecuentes ("q"+"u" → "qu",
"qu"+"e" → "que"…) hasta tener VOCAB tokens. Funciona con cualquier texto (tildes, ñ, emojis).
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

# Separa palabras, números, signos y espacios (el espacio va pegado al inicio de la palabra).
PRETOKEN = re.compile(r" ?[^\W\d_]+| ?\d{1,3}| ?[^\s\w]+|\s+(?!\S)|\s+")


def _pares(simbolos: tuple) -> Counter:
    return Counter(zip(simbolos, simbolos[1:]))


def _unir(simbolos: tuple, par: tuple, nuevo: int) -> tuple:
    salida, i = [], 0
    while i < len(simbolos):
        if i < len(simbolos) - 1 and simbolos[i] == par[0] and simbolos[i + 1] == par[1]:
            salida.append(nuevo)
            i += 2
        else:
            salida.append(simbolos[i])
            i += 1
    return tuple(salida)


class BPE:
    def __init__(self, uniones: list[tuple[int, int]] | None = None):
        self.uniones = uniones or []
        self.rango = {par: i for i, par in enumerate(self.uniones)}
        self.vocab = {i: bytes([i]) for i in range(256)}
        for i, (a, b) in enumerate(self.uniones):
            self.vocab[256 + i] = self.vocab[a] + self.vocab[b]
        self._cache: dict[str, list[int]] = {}

    @property
    def tamaño(self) -> int:
        return 256 + len(self.uniones)

    # ---------- entrenamiento ----------
    @classmethod
    def entrenar(cls, texto: str, vocab: int, informar=None) -> "BPE":
        palabras = Counter(tuple(p.encode()) for p in PRETOKEN.findall(texto))
        palabras = {p: n for p, n in palabras.items() if len(p) > 1}
        cuentas: Counter = Counter()
        donde: dict[tuple, set] = defaultdict(set)  # par → palabras que lo contienen
        for p, n in palabras.items():
            for par in zip(p, p[1:]):
                cuentas[par] += n
                donde[par].add(p)

        uniones = []
        for paso in range(vocab - 256):
            if not cuentas:
                break
            par = max(cuentas, key=cuentas.get)
            if cuentas[par] < 2:
                break
            nuevo = 256 + len(uniones)
            uniones.append(par)
            for p in list(donde.pop(par, ())):
                n = palabras.pop(p)
                for viejo, c in _pares(p).items():
                    cuentas[viejo] -= c * n
                    if cuentas[viejo] <= 0:
                        del cuentas[viejo]
                    donde[viejo].discard(p)
                q = _unir(p, par, nuevo)
                palabras[q] = palabras.get(q, 0) + n
                for nuevo_par, c in _pares(q).items():
                    cuentas[nuevo_par] += c * n
                    donde[nuevo_par].add(q)
            cuentas.pop(par, None)
            if informar and paso % 500 == 0:
                informar(paso, vocab - 256)
        return cls(uniones)

    # ---------- codificar / decodificar ----------
    def _codificar_palabra(self, palabra: str) -> list[int]:
        if palabra in self._cache:
            return self._cache[palabra]
        simbolos = list(palabra.encode())
        while len(simbolos) > 1:
            candidatos = [(self.rango.get(par, 1 << 30), i) for i, par in enumerate(zip(simbolos, simbolos[1:]))]
            rango, i = min(candidatos)
            if rango == 1 << 30:
                break
            simbolos[i : i + 2] = [256 + rango]
        if len(self._cache) < 500_000:
            self._cache[palabra] = simbolos
        return simbolos

    def codificar(self, texto: str) -> list[int]:
        ids: list[int] = []
        for palabra in PRETOKEN.findall(texto):
            ids.extend(self._codificar_palabra(palabra))
        return ids

    def decodificar(self, ids) -> str:
        return b"".join(self.vocab.get(int(i), b"") for i in ids).decode("utf-8", errors="replace")

    # ---------- guardar / cargar ----------
    def guardar(self, ruta: Path):
        ruta.write_text(json.dumps({"uniones": self.uniones}), encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: Path) -> "BPE":
        return cls([tuple(u) for u in json.loads(ruta.read_text(encoding="utf-8"))["uniones"]])
