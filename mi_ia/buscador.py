"""Buscador propio con BM25 (la fórmula clásica de los motores de búsqueda), hecho desde cero.

Cada pasaje es una fila y cada término una columna de una matriz dispersa con el peso BM25 ya
calculado. Buscar es sumar unas pocas columnas: milisegundos aunque haya millones de pasajes.
Los términos se convierten en columnas con un hash estable (no hace falta guardar un vocabulario).
"""
from __future__ import annotations

import json
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import sparse

from .texto import normalizar, terminos

COLUMNAS = 1 << 23  # ~8 millones de "cajones" para los términos
K1 = 1.2
B = 0.75
BONO_TITULO = 2.5
BONO_TITULO_EXACTO = 12.0


def columna(termino: str) -> int:
    return zlib.crc32(termino.encode()) & (COLUMNAS - 1)


def hash_titulo(titulo: str) -> int:
    return zlib.crc32(normalizar(titulo).strip().encode())


def columnas_y_frecuencias(texto: str) -> tuple[np.ndarray, np.ndarray]:
    """Columnas únicas de un texto y cuántas veces aparece cada una."""
    cols = np.fromiter((columna(t) for t in terminos(texto)), dtype=np.int64)
    if cols.size == 0:
        return cols.astype(np.int32), np.zeros(0, np.float32)
    unicas, cuentas = np.unique(cols, return_counts=True)
    return unicas.astype(np.int32), cuentas.astype(np.float32)


def pesos_bm25(filas, cols, tf, largos, n_docs) -> tuple[sparse.csc_matrix, np.ndarray]:
    """Construye la matriz pasaje×término con los pesos BM25."""
    df = np.bincount(cols, minlength=COLUMNAS).astype(np.float32)
    idf = np.log(1 + (n_docs - df + 0.5) / (df + 0.5)).astype(np.float32)
    promedio = max(float(largos.mean()), 1.0)
    norma = K1 * (1 - B + B * largos[filas] / promedio)
    datos = idf[cols] * tf * (K1 + 1) / (tf + norma)
    matriz = sparse.csc_matrix((datos.astype(np.float32), (filas, cols)), shape=(n_docs, COLUMNAS))
    return matriz, idf


@dataclass
class Resultado:
    id: int
    puntos: float
    titulo: str
    texto: str
    url: str


class Buscador:
    """Carga un índice ya construido (ver scripts/indexar.py) y busca en él."""

    def __init__(self, carpeta: Path, pasajes: Path):
        self.matriz = sparse.load_npz(carpeta / "bm25.npz").tocsc()
        self.titulos = sparse.load_npz(carpeta / "titulos.npz").tocsc()
        self.idf = np.load(carpeta / "idf.npy")
        self.offsets = np.load(carpeta / "offsets.npy")
        self.hash_tit = np.load(carpeta / "hash_titulos.npy")
        self.id_tit = np.load(carpeta / "id_titulos.npy")
        self.n_terms_titulo = np.load(carpeta / "n_terms_titulo.npy")
        self._archivo = open(pasajes, "rb")  # noqa: SIM115 (se mantiene abierto para leer rápido)
        self.total = self.matriz.shape[0]

    def pasaje(self, i: int) -> dict:
        self._archivo.seek(int(self.offsets[i]))
        return json.loads(self._archivo.readline())

    def peso_termino(self, termino: str) -> float:
        return float(self.idf[columna(termino)])

    def titulo_exacto(self, texto: str) -> int | None:
        h = np.uint32(hash_titulo(texto))
        pos = np.searchsorted(self.hash_tit, h)
        if pos < len(self.hash_tit) and self.hash_tit[pos] == h:
            return int(self.id_tit[pos])
        return None

    def buscar(self, consulta: str, k: int = 8, tema: str | None = None) -> list[Resultado]:
        terms = terminos(consulta)
        if not terms:
            return []
        cols = np.unique([columna(t) for t in terms])
        puntos = np.asarray(self.matriz[:, cols].sum(axis=1)).ravel()

        # Bono si los términos están en el título del artículo (pondera por cuánto del título cubre).
        en_titulo = np.asarray((self.titulos[:, cols] > 0).sum(axis=1)).ravel().astype(np.float32)
        cobertura = en_titulo / np.maximum(self.n_terms_titulo, 1)
        puntos += BONO_TITULO * en_titulo * cobertura

        for candidato in filter(None, (tema, consulta)):
            exacto = self.titulo_exacto(candidato)
            if exacto is not None:
                puntos[exacto] += BONO_TITULO_EXACTO

        k = min(k, self.total)
        mejores = np.argpartition(-puntos, k - 1)[:k]
        mejores = mejores[np.argsort(-puntos[mejores])]
        salida = []
        for i in mejores:
            if puntos[i] <= 0:
                break
            p = self.pasaje(int(i))
            salida.append(Resultado(int(i), float(puntos[i]), p["t"], p["x"], p["u"]))
        return salida
