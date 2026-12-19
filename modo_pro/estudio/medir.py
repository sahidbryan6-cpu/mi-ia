"""Medir una imagen con números, como lo haría un retocador con el histograma.

Un modelo pequeño "ve" mal sus propios renders; estos números no se equivocan:
- exposición: luminancia media, percentiles 2 y 98, porcentaje de píxeles quemados (casi blancos) y empastados (casi negros);
- contraste: desviación estándar de la luminancia;
- ruido: tamaño del grano en zonas planas (residuo de alta frecuencia);
- nitidez: varianza del laplaciano dentro del objeto;
- separación: diferencia de luminancia entre el objeto y el fondo (¿el objeto se despega del fondo?);
- dominante de color: si el fondo neutro tira a algún color.
Todo con numpy y Pillow, sin internet.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image


@dataclass
class Medidas:
    ancho: int
    alto: int
    media: float
    p2: float
    p98: float
    quemado: float           # fracción de píxeles con luminancia >= 0.985
    empastado: float         # fracción <= 0.015
    contraste: float
    ruido: float
    nitidez: float
    sujeto_media: float
    sujeto_quemado: float
    fondo_media: float
    separacion: float
    dominante: tuple[float, float]   # (rojo-verde, azul-verde) del fondo, en 0..1
    transparente: float      # fracción de píxeles transparentes (PNG con alfa)

    def como_dict(self) -> dict:
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in asdict(self).items()}


def _luminancia(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def _laplaciano(y: np.ndarray) -> np.ndarray:
    p = np.pad(y, 1, mode="edge")
    return (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] - 4 * p[1:-1, 1:-1])


def caja_sujeto(en_cuadro: dict | None, ancho: int, alto: int) -> tuple[int, int, int, int] | None:
    """De las coordenadas de cámara del informe de Blender (x de izquierda a derecha, y de abajo arriba, 0..1) a píxeles."""
    if not en_cuadro:
        return None
    x0, x1 = en_cuadro["izquierda"], 1 - en_cuadro["derecha"]
    y0, y1 = en_cuadro["abajo"], 1 - en_cuadro["arriba"]
    px0, px1 = int(round(max(0, x0) * ancho)), int(round(min(1, x1) * ancho))
    py0, py1 = int(round((1 - min(1, y1)) * alto)), int(round((1 - max(0, y0)) * alto))
    if px1 - px0 < 2 or py1 - py0 < 2:
        return None
    return px0, py0, px1, py1


def medir(ruta: str | Path, sujeto: tuple[int, int, int, int] | None = None) -> Medidas:
    img = Image.open(ruta)
    alfa = None
    if img.mode in ("RGBA", "LA"):
        alfa = np.asarray(img.getchannel("A"), dtype=np.float32) / 255.0
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    alto, ancho = rgb.shape[:2]
    y = _luminancia(rgb)
    visible = (alfa > 0.5) if alfa is not None else np.ones_like(y, dtype=bool)
    yv = y[visible] if visible.any() else y.ravel()
    lap = _laplaciano(y)
    grad = np.abs(np.gradient(y)[0]) + np.abs(np.gradient(y)[1])
    planas = (grad < np.percentile(grad, 40)) & visible
    ruido = float(np.median(np.abs(lap[planas])) * 1.4826 / 2.0) if planas.any() else 0.0
    mascara_sujeto = np.zeros_like(y, dtype=bool)
    if sujeto:
        x0, y0, x1, y1 = sujeto
        mascara_sujeto[y0:y1, x0:x1] = True
    else:   # sin informe: el centro (la mitad del cuadro)
        mascara_sujeto[alto // 4: 3 * alto // 4, ancho // 4: 3 * ancho // 4] = True
    mascara_sujeto &= visible
    fondo = ~mascara_sujeto & visible
    ys = y[mascara_sujeto] if mascara_sujeto.any() else yv
    yf = y[fondo] if fondo.any() else yv
    rf = rgb[fondo] if fondo.any() else rgb.reshape(-1, 3)
    return Medidas(
        ancho=ancho, alto=alto, media=float(yv.mean()), p2=float(np.percentile(yv, 2)), p98=float(np.percentile(yv, 98)),
        quemado=float((yv >= 0.985).mean()), empastado=float((yv <= 0.015).mean()), contraste=float(yv.std()),
        ruido=ruido, nitidez=float(lap[mascara_sujeto].var()) if mascara_sujeto.any() else float(lap.var()),
        sujeto_media=float(ys.mean()), sujeto_quemado=float((ys >= 0.985).mean()), fondo_media=float(yf.mean()),
        separacion=float(abs(ys.mean() - yf.mean())),
        dominante=(float((rf[:, 0] - rf[:, 1]).mean()), float((rf[:, 2] - rf[:, 1]).mean())),
        transparente=float(1 - visible.mean()))


def contraste_wcag(color1: tuple[float, float, float], color2: tuple[float, float, float]) -> float:
    """Relación de contraste WCAG entre dos colores sRGB (0..1)."""
    def lum(c):
        lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    a, b = sorted((lum(color1), lum(color2)), reverse=True)
    return round((a + 0.05) / (b + 0.05), 2)
