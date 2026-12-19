"""Red neuronal propia (numpy puro) que reconoce la intención de un mensaje.

Entrada: bolsa de palabras y pares de palabras (con hash) → capa oculta ReLU → softmax.
Se entrena con descenso de gradiente (Adam) programado a mano.
"""
from __future__ import annotations

import json
import random
import zlib
from pathlib import Path

import numpy as np

from .texto import palabras

DIM_ENTRADA = 4096
OCULTA = 64


def rasgos(texto: str) -> np.ndarray:
    """Vector de entrada: palabras, pares de palabras y trozos de 3 letras (tolera faltas)."""
    v = np.zeros(DIM_ENTRADA, np.float32)
    ws = palabras(texto)
    piezas = ws + [f"{a}_{b}" for a, b in zip(ws, ws[1:])]
    for w in ws:
        marcada = f"<{w}>"
        piezas += [marcada[i:i + 3] for i in range(len(marcada) - 2)]
    for p in piezas:
        v[zlib.crc32(p.encode()) % DIM_ENTRADA] += 1.0
    norma = np.linalg.norm(v)
    return v / norma if norma else v


class RedIntenciones:
    def __init__(self, etiquetas: list[str], semilla: int = 0):
        rng = np.random.default_rng(semilla)
        self.etiquetas = etiquetas
        self.W1 = (rng.standard_normal((DIM_ENTRADA, OCULTA)) * np.sqrt(2 / DIM_ENTRADA)).astype(np.float32)
        self.b1 = np.zeros(OCULTA, np.float32)
        self.W2 = (rng.standard_normal((OCULTA, len(etiquetas))) * np.sqrt(2 / OCULTA)).astype(np.float32)
        self.b2 = np.zeros(len(etiquetas), np.float32)

    # ---------- propagación ----------
    def _adelante(self, X):
        h_pre = X @ self.W1 + self.b1
        h = np.maximum(h_pre, 0)
        logits = h @ self.W2 + self.b2
        logits -= logits.max(axis=1, keepdims=True)
        p = np.exp(logits)
        p /= p.sum(axis=1, keepdims=True)
        return h_pre, h, p

    def predecir(self, texto: str) -> tuple[str, float]:
        _, _, p = self._adelante(rasgos(texto)[None, :])
        i = int(p[0].argmax())
        return self.etiquetas[i], float(p[0, i])

    # ---------- entrenamiento ----------
    def entrenar(self, X, y, epocas=300, lr=0.01, l2=1e-4, dropout=0.2, semilla=0):
        rng = np.random.default_rng(semilla)
        params = [self.W1, self.b1, self.W2, self.b2]
        m = [np.zeros_like(p) for p in params]
        v = [np.zeros_like(p) for p in params]
        Y = np.eye(len(self.etiquetas), dtype=np.float32)[y]
        perdida = 0.0
        for t in range(1, epocas + 1):
            h_pre, h, p = self._adelante(X)
            mascara = (rng.random(h.shape) > dropout).astype(np.float32) / (1 - dropout)
            h_d = h * mascara
            logits = h_d @ self.W2 + self.b2
            logits -= logits.max(axis=1, keepdims=True)
            p = np.exp(logits)
            p /= p.sum(axis=1, keepdims=True)
            perdida = float(-np.mean(np.sum(Y * np.log(p + 1e-9), axis=1)))

            d_logits = (p - Y) / len(X)
            gW2 = h_d.T @ d_logits + l2 * self.W2
            gb2 = d_logits.sum(axis=0)
            d_h = (d_logits @ self.W2.T) * mascara * (h_pre > 0)
            gW1 = X.T @ d_h + l2 * self.W1
            gb1 = d_h.sum(axis=0)
            for i, (param, g) in enumerate(zip(params, [gW1, gb1, gW2, gb2])):
                m[i] = 0.9 * m[i] + 0.1 * g
                v[i] = 0.999 * v[i] + 0.001 * g * g
                param -= lr * (m[i] / (1 - 0.9**t)) / (np.sqrt(v[i] / (1 - 0.999**t)) + 1e-8)
        return perdida

    def precision(self, X, y) -> float:
        _, _, p = self._adelante(X)
        return float((p.argmax(axis=1) == y).mean())

    # ---------- guardar / cargar ----------
    def guardar(self, ruta: Path):
        np.savez(ruta, W1=self.W1, b1=self.b1, W2=self.W2, b2=self.b2, etiquetas=np.array(self.etiquetas))

    @classmethod
    def cargar(cls, ruta: Path) -> "RedIntenciones":
        d = np.load(ruta)
        red = cls(list(d["etiquetas"]))
        red.W1, red.b1, red.W2, red.b2 = d["W1"], d["b1"], d["W2"], d["b2"]
        return red


def cargar_datos(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def dataset(datos: dict, semilla: int = 0):
    """(textos, etiquetas) separados en entrenamiento y prueba (80/20)."""
    ejemplos = [(t, i) for i, (nombre, info) in enumerate(datos.items()) for t in info["ejemplos"]]
    random.Random(semilla).shuffle(ejemplos)
    corte = int(len(ejemplos) * 0.8)
    return ejemplos[:corte], ejemplos[corte:], list(datos.keys())


def matriz(ejemplos):
    X = np.stack([rasgos(t) for t, _ in ejemplos])
    y = np.array([i for _, i in ejemplos])
    return X, y
