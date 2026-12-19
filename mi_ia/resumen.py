"""Resumen extractivo propio (TextRank): las oraciones más «votadas» por las demás forman el resumen.

1. Cada oración se convierte en un vector de palabras con peso (tf-idf dentro del texto).
2. Se mide cuánto se parece cada oración a las demás (coseno) → un grafo.
3. Se reparte importancia por el grafo (como PageRank) hasta que se estabiliza.
4. Se eligen las mejores, sin repetir ideas, y se devuelven en su orden original.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

from .texto import oraciones, terminos

AMORTIGUACION = 0.85
MAX_ORACIONES = 4000  # la matriz de parecidos crece al cuadrado: 4000 oraciones ≈ 64 MB de RAM


def _vectores(frases: list[str]) -> np.ndarray:
    bolsas = [Counter(terminos(f)) for f in frases]
    vocab = {t: i for i, t in enumerate({t for b in bolsas for t in b})}
    df = Counter(t for b in bolsas for t in b)
    n = len(frases)
    m = np.zeros((n, max(1, len(vocab))), np.float32)
    for i, b in enumerate(bolsas):
        for t, c in b.items():
            m[i, vocab[t]] = (1 + math.log(c)) * math.log(1 + n / df[t])
    normas = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.maximum(normas, 1e-9)


def puntuar(frases: list[str], iteraciones: int = 50) -> np.ndarray:
    v = _vectores(frases)
    sim = v @ v.T
    np.fill_diagonal(sim, 0)
    sumas = sim.sum(1, keepdims=True)
    transicion = np.divide(sim, sumas, out=np.zeros_like(sim), where=sumas > 0)
    puntos = np.full(len(frases), 1 / len(frases), np.float32)
    for _ in range(iteraciones):
        nuevos = (1 - AMORTIGUACION) / len(frases) + AMORTIGUACION * transicion.T @ puntos
        if np.abs(nuevos - puntos).sum() < 1e-6:
            break
        puntos = nuevos
    # pequeño premio a las primeras oraciones (suelen presentar el tema)
    return puntos * (1 + 0.15 / (1 + np.arange(len(frases)) / 5))


def resumir(texto: str, n: int | None = None) -> tuple[list[str], dict]:
    frases = [f for f in oraciones(" ".join(texto.split())) if 4 <= len(f.split()) <= 80][:MAX_ORACIONES]
    if not frases:
        return [], {"oraciones": 0}
    n = n or max(2, min(7, round(len(frases) ** 0.5)))
    if len(frases) <= n:
        return frases, {"oraciones": len(frases), "elegidas": len(frases)}
    puntos = puntuar(frases)
    v = _vectores(frases)
    elegidas: list[int] = []
    for i in np.argsort(-puntos):
        if all(float(v[i] @ v[j]) < 0.6 for j in elegidas):  # no repetir la misma idea
            elegidas.append(int(i))
        if len(elegidas) == n:
            break
    palabras = Counter(t for f in frases for t in terminos(f))
    return [frases[i] for i in sorted(elegidas)], {
        "oraciones": len(frases), "elegidas": len(elegidas),
        "palabras_clave": [p for p, _ in palabras.most_common(8)],
    }
