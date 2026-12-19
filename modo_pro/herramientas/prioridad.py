"""Programas pesados (ffmpeg, Blender, scripts) con prioridad baja para que la PC no se congele.

El modelo piensa en la nube, pero los archivos (videos, audios, imágenes, documentos) se hacen en la PC: eso sí
usa procesador. Con prioridad «por debajo de lo normal», Windows atiende primero lo que el usuario está usando
(navegador, música, ventanas) y el trabajo de Mi IA usa lo que sobra. Si la PC está libre, tarda lo mismo.
"""
from __future__ import annotations

import os
import subprocess

BAJA = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def opciones_ligeras() -> dict:
    """Argumentos extra para subprocess.run/Popen: prioridad baja (Windows) o nice (Linux/Mac)."""
    if os.name == "nt":
        return {"creationflags": BAJA | SIN_VENTANA}
    if hasattr(os, "nice"):
        return {"preexec_fn": lambda: os.nice(10)}
    return {}
