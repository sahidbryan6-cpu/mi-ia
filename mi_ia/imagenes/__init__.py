"""Imágenes de Mi IA: generar (escenas procedurales), editar (filtros propios) y analizar (ver).
PIL solo se usa para leer y escribir archivos PNG/JPG; todo el dibujo y los filtros son numpy."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

MAX_LADO = 2048


def abrir(ruta: Path) -> np.ndarray:
    with Image.open(ruta) as im:
        im = im.convert("RGB")
        if max(im.size) > MAX_LADO:
            escala = MAX_LADO / max(im.size)
            im = im.resize((round(im.width * escala), round(im.height * escala)))
        return np.asarray(im, dtype=np.float32) / 255


def guardar(img: np.ndarray, ruta: Path) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(ruta)
    return ruta
