"""Lecturas reales de la PC para los instrumentos de la interfaz: memoria, procesador y modelo cargado en Ollama."""
from __future__ import annotations

import json
import time
import urllib.request

import config

_CACHE: dict = {"t": 0.0, "datos": None}
SEGUNDOS_CACHE = 2.0


def _modelo_cargado(get=None) -> tuple[bool, dict | None]:
    """(Ollama responde, modelo en RAM o None)."""
    try:
        if get is None:
            with urllib.request.urlopen(f"{config.OLLAMA_URL}/api/ps", timeout=1.5) as r:
                datos = json.load(r)
        else:
            datos = get()
    except (OSError, ValueError):
        return False, None
    modelos = datos.get("models") or []
    if not modelos:
        return True, None
    m = modelos[0]
    return True, {"nombre": m.get("name", "?"), "gb": round((m.get("size") or 0) / 2**30, 1)}


def leer(memoria=None, cpu=None, get=None, nube=None) -> dict:
    if memoria is None or cpu is None:
        import psutil
        memoria = memoria or psutil.virtual_memory()
        cpu = psutil.cpu_percent(interval=None) if cpu is None else cpu
    ollama, modelo = _modelo_cargado(get)
    total = memoria.total / 2**30
    libre = memoria.available / 2**30
    return {"ram_total_gb": round(total, 1), "ram_libre_gb": round(libre, 1),
            "ram_uso": round(100 * (1 - libre / total)) if total else 0,
            "cpu": round(float(cpu)), "ollama": ollama, "modelo": modelo,
            "nube": nube_activa() if nube is None else nube}


def nube_activa() -> str:
    """Nombre del modelo de GitHub Models si la plática piensa en la nube; '' si es local."""
    try:
        from .nube_web import NubeWeb
        n = NubeWeb()
        return n.nombre_modelo(rapido=False) if n.activa() else ""
    except Exception:  # noqa: BLE001
        return ""


def actual() -> dict:
    """Con caché corta: varias pestañas o un sondeo rápido no cargan la PC."""
    ahora = time.monotonic()
    if _CACHE["datos"] is None or ahora - _CACHE["t"] > SEGUNDOS_CACHE:
        _CACHE["datos"], _CACHE["t"] = leer(), ahora
    return _CACHE["datos"]
