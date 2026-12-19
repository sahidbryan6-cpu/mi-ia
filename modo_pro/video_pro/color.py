"""Corrección de color con LUT 3D (.cube), el formato que usan DaVinci Resolve, Premiere y los coloristas.

Las LUT se generan con fórmulas (no se descargan) y se aplican con el filtro lut3d de ffmpeg. Hay looks comunes:
cálido, frío, contraste, cine (sombras azul-verdosas y pieles cálidas, el famoso "teal & orange"), blanco y negro,
desaturado y "verano". También se puede usar cualquier .cube que tenga el usuario.
La regla del colorista: primero balance y exposición, después el look, y siempre con moderación (intensidad 0.4–0.7).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .medios import correr_ok

LOOKS = {
    "calido": "Más cálido (piel, atardecer).",
    "frio": "Más frío (tecnología, invierno).",
    "contraste": "Curva en S: más contraste sin quemar.",
    "cine": "Sombras azul-verdosas y medios cálidos (teal & orange).",
    "blanco_negro": "Blanco y negro con buen contraste.",
    "desaturado": "Colores apagados, aspecto documental.",
    "verano": "Vivo y luminoso (vlogs, viajes).",
}


def _curva_s(x: np.ndarray, fuerza: float) -> np.ndarray:
    """Curva en S: mezcla entre la recta y smoothstep (x²(3−2x)); siempre creciente, no invierte tonos."""
    return np.clip(x + fuerza * (x * x * (3 - 2 * x) - x), 0, 1)


def transformar(rgb: np.ndarray, look: str, intensidad: float = 0.6) -> np.ndarray:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if look == "calido":
        out = np.stack([r * 1.06 + 0.02, g * 1.01, b * 0.90], -1)
    elif look == "frio":
        out = np.stack([r * 0.92, g * 1.0, b * 1.07 + 0.02], -1)
    elif look == "contraste":
        out = np.stack([_curva_s(c, 0.9) for c in (r, g, b)], -1)
    elif look == "cine":
        sombras = np.clip(1 - lum * 2, 0, 1)[..., None]
        medios = np.clip(1 - np.abs(lum - 0.6) * 2.5, 0, 1)[..., None]
        out = rgb + sombras * np.array([-0.05, 0.02, 0.06]) + medios * np.array([0.06, 0.02, -0.05])
        out = np.stack([_curva_s(out[..., i], 0.6) for i in range(3)], -1)
    elif look == "blanco_negro":
        y = _curva_s(lum, 0.8)
        out = np.stack([y, y, y], -1)
    elif look == "desaturado":
        out = lum[..., None] + (rgb - lum[..., None]) * 0.55
    elif look == "verano":
        out = lum[..., None] + (rgb - lum[..., None]) * 1.25
        out = out * 1.04 + np.array([0.02, 0.01, -0.01])
    else:
        raise ValueError(f"Look '{look}' no existe. Hay: {', '.join(LOOKS)}.")
    out = np.clip(out, 0, 1)
    return np.clip(rgb + (out - rgb) * float(intensidad), 0, 1)


def crear_cube(look: str, ruta: str | Path, intensidad: float = 0.6, tamano: int = 17) -> Path:
    eje = np.linspace(0, 1, tamano)
    # el orden del formato .cube: el rojo cambia más rápido, luego el verde, luego el azul
    b, g, r = np.meshgrid(eje, eje, eje, indexing="ij")
    rgb = np.stack([r, g, b], -1).reshape(-1, 3)
    salida = transformar(rgb, look, intensidad)
    lineas = [f'TITLE "Mi IA {look}"', f"LUT_3D_SIZE {tamano}", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]
    lineas += [f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in salida]
    Path(ruta).write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return Path(ruta)


def leer_cube(ruta: str | Path) -> tuple[int, np.ndarray]:
    tamano, datos = 0, []
    for linea in Path(ruta).read_text(encoding="utf-8").splitlines():
        p = linea.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] == "LUT_3D_SIZE":
            tamano = int(p[1])
        elif len(p) == 3 and p[0][0] in "0123456789.-":
            datos.append([float(x) for x in p])
    arr = np.array(datos)
    if tamano == 0 or len(arr) != tamano ** 3:
        raise ValueError(f"El archivo .cube no es válido ({len(arr)} valores para un tamaño {tamano}).")
    return tamano, arr


def aplicar(video: str | Path, cube: str | Path, salida: str | Path) -> Path:
    ruta = str(Path(cube).resolve()).replace("\\", "/").replace(":", "\\:")
    correr_ok(["-i", str(video), "-vf", f"lut3d=file='{ruta}'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
               "-c:a", "copy", str(salida)])
    return Path(salida)
