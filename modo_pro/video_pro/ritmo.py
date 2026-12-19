"""Ritmo de la música: encontrar los golpes (beats) para cortar a tiempo, como lo hace un editor.

Método clásico, sin bibliotecas extra: fuerza de inicio por flujo espectral (cuánto "aparece" de nuevo en el espectro de
un cuadro al siguiente), tempo por autocorrelación entre 70 y 180 BPM, y fase de la rejilla de golpes que mejor coincide
con los picos de inicio. Con eso, `cortes_a_ritmo` ajusta una lista de cortes al golpe más cercano.
"""
from __future__ import annotations

import numpy as np


def fuerza_de_inicio(audio: np.ndarray, frecuencia: int, ventana: int = 1024, salto: int = 512) -> tuple[np.ndarray, float]:
    if audio.size < ventana:
        return np.zeros(1), salto / frecuencia
    n = 1 + (audio.size - ventana) // salto
    marcos = np.lib.stride_tricks.as_strided(audio, shape=(n, ventana), strides=(audio.strides[0] * salto, audio.strides[0]))
    espectro = np.abs(np.fft.rfft(marcos * np.hanning(ventana), axis=1))
    espectro = np.log1p(espectro)
    flujo = np.maximum(0.0, np.diff(espectro, axis=0)).sum(axis=1)
    flujo = np.concatenate([[0.0], flujo])
    flujo -= np.convolve(flujo, np.ones(16) / 16, mode="same")     # quita la tendencia
    return np.maximum(flujo, 0.0), salto / frecuencia


def tempo_y_golpes(audio: np.ndarray, frecuencia: int, bpm_min: float = 70, bpm_max: float = 180) -> tuple[float, list[float]]:
    fuerza, dt = fuerza_de_inicio(audio, frecuencia)
    if fuerza.max() <= 0:
        return 0.0, []
    f = fuerza - fuerza.mean()
    auto = np.correlate(f, f, mode="full")[len(f) - 1:]
    lag_min, lag_max = int(round(60 / bpm_max / dt)), int(round(60 / bpm_min / dt))
    lags = np.arange(lag_min, min(lag_max, len(auto) - 1) + 1)
    if not len(lags):
        return 0.0, []
    mejor = lags[np.argmax(auto[lags])]
    # afinar periodo y fase juntos: la rejilla (periodo ±3 %, cualquier fase) que más energía de inicio acumula
    duracion = audio.size / frecuencia
    mejor_puntaje, periodo, inicio = -1.0, mejor * dt, 0.0
    for p in np.linspace(mejor * dt * 0.97, mejor * dt * 1.03, 31):
        for fase in np.arange(0.0, p, dt):
            idx = np.round((fase + np.arange(0.0, duracion - fase, p)) / dt).astype(int)
            idx = idx[idx < len(fuerza)]
            puntaje = float(fuerza[idx].sum())
            if puntaje > mejor_puntaje:
                mejor_puntaje, periodo, inicio = puntaje, float(p), float(fase)
    bpm = 60.0 / periodo
    golpes = list(np.round(np.arange(inicio, duracion, periodo), 3))
    return round(float(bpm), 1), [float(g) for g in golpes]


def cortes_a_ritmo(cortes: list[float], golpes: list[float], tolerancia: float = 0.25) -> list[float]:
    """Mueve cada corte al golpe más cercano si está a menos de `tolerancia` segundos."""
    if not golpes:
        return cortes
    g = np.array(golpes)
    salida = []
    for c in cortes:
        i = int(np.argmin(np.abs(g - c)))
        salida.append(float(g[i]) if abs(g[i] - c) <= tolerancia else c)
    return salida
