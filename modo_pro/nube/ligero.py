"""El cascarón ligero: medir cuánta memoria usa Mi IA y no saturar la PC.

En modo nube no hay ningún modelo cargado en la RAM. Lo que queda en la PC es Python con la conversación, las
herramientas ligeras (leer archivos, Office, buscar en internet) y la página o la terminal. Este módulo:

- `memoria_del_proceso()`: cuántos MB usa Mi IA ahora (Windows y Linux, sin dependencias).
- `modulos_pesados()`: qué bibliotecas pesadas están cargadas (no deberían estarlo al arrancar).
- `puede_trabajo_pesado(gb)`: antes de un render o una edición de video locales, revisa la RAM libre; si no alcanza,
  la herramienta no arranca y explica qué hacer (cerrar programas, o usar el cuaderno de Colab).
"""
from __future__ import annotations

import os
import sys

PESADOS = ["numpy", "cv2", "bpy", "torch", "PIL", "cairocffi", "playwright", "faster_whisper", "pandas", "docx", "pptx", "openpyxl"]
RAM_TRABAJO_PESADO_GB = {"render_3d": 3.0, "pagina_3d": 1.5, "editar_video_hablado": 2.5, "clips_de_video": 2.5,
                         "subtitular": 1.5, "quitar_silencios": 1.0, "color_video": 1.0, "voz_en_off": 0.8}


def memoria_del_proceso() -> float:
    """MB de memoria física que usa este proceso (0 si no se puede saber)."""
    try:
        import psutil   # si está instalado, es lo más confiable en cualquier sistema
        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        pass
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            c = PMC()
            c.cb = ctypes.sizeof(PMC)
            # HANDLE es de 64 bits: sin restype/argtypes ctypes lo corta a 32 y la llamada falla (devolvía 0 en Windows)
            actual = ctypes.windll.kernel32.GetCurrentProcess
            actual.restype = wintypes.HANDLE
            info = ctypes.windll.psapi.GetProcessMemoryInfo
            info.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            info(actual(), ctypes.byref(c), c.cb)
            return c.WorkingSetSize / 1e6
        with open(f"/proc/{os.getpid()}/status") as f:
            for linea in f:
                if linea.startswith("VmRSS:"):
                    return int(linea.split()[1]) / 1000
    except Exception:
        pass
    return 0.0


def modulos_pesados() -> list[str]:
    return [m for m in PESADOS if m in sys.modules]


def puede_trabajo_pesado(herramienta: str, ram_libre_gb: float | None) -> str:
    """'' si se puede; si no, el mensaje para el usuario."""
    necesita = RAM_TRABAJO_PESADO_GB.get(herramienta)
    if not necesita or ram_libre_gb is None or ram_libre_gb >= necesita:
        return ""
    return (f"ERROR: tu PC tiene {ram_libre_gb:.1f} GB de RAM libre y {herramienta} necesita unos {necesita:.1f} GB. "
            "Cierra programas pesados (navegador con muchas pestañas, juegos, Ollama si quedó abierto) y vuelve a pedirlo, "
            "o usa el cuaderno de Colab (mi_ia_imagenes.ipynb) para hacerlo en la nube de Google sin gastar tu RAM.")
