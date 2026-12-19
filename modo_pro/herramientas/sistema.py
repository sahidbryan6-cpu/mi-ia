"""Diagnóstico de la PC, solo lectura: RAM, disco, CPU, procesos pesados, OneDrive, Ollama y GPU.

No cambia nada: mide y recomienda. Si una recomendación requiere actuar (cerrar un programa,
pausar OneDrive), se le dice al usuario cómo hacerlo o se pide permiso para el comando.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path


def _psutil():
    try:
        import psutil
        return psutil
    except ImportError:
        return None


def memoria() -> dict:
    ps = _psutil()
    if ps:
        v, s = ps.virtual_memory(), ps.swap_memory()
        return {"total_gb": round(v.total / 1e9, 1), "libre_gb": round(v.available / 1e9, 2), "uso_pct": v.percent,
                "swap_total_gb": round(s.total / 1e9, 1), "swap_uso_pct": s.percent}
    from ..nucleo.vigilante import ram_libre_gb
    libre = ram_libre_gb()
    return {"total_gb": None, "libre_gb": None if libre is None else round(libre, 2), "uso_pct": None}


def discos() -> list[dict]:
    ps = _psutil()
    puntos = []
    if ps:
        for p in ps.disk_partitions(all=False):
            if "cdrom" in p.opts or not p.fstype:
                continue
            puntos.append(p.mountpoint)
    else:
        puntos = [Path.home().anchor or "/"]
    salida, vistos = [], set()
    for punto in dict.fromkeys(puntos):
        try:
            u = shutil.disk_usage(punto)
        except OSError:
            continue
        # Se ignoran volúmenes virtuales diminutos y el mismo disco montado en varias rutas.
        if u.total < 2e9 or (u.total, u.free // 10**8) in vistos:
            continue
        vistos.add((u.total, u.free // 10**8))
        salida.append({"unidad": punto, "total_gb": round(u.total / 1e9, 1), "libre_gb": round(u.free / 1e9, 1),
                       "libre_pct": round(100 * u.free / u.total, 1) if u.total else 0})
    return salida


def procesos_pesados(n: int = 10) -> list[dict]:
    ps = _psutil()
    if not ps:
        return []
    lista = []
    for p in ps.process_iter(["pid", "name", "memory_info"]):
        try:
            mi = p.info["memory_info"]
            if mi:
                lista.append({"pid": p.info["pid"], "nombre": p.info["name"] or "?", "mb": round(mi.rss / 1e6)})
        except (ps.NoSuchProcess, ps.AccessDenied):
            continue
    # Agrupa por nombre (los navegadores abren decenas de procesos).
    grupos: dict[str, dict] = {}
    for x in lista:
        g = grupos.setdefault(x["nombre"].lower(), {"nombre": x["nombre"], "mb": 0, "procesos": 0})
        g["mb"] += x["mb"]
        g["procesos"] += 1
    return sorted(grupos.values(), key=lambda g: -g["mb"])[:n]


def ollama_estado(url: str = "http://127.0.0.1:11434") -> dict:
    try:
        with urllib.request.urlopen(url + "/api/ps", timeout=3) as r:
            cargados = json.loads(r.read()).get("models", [])
        return {"activo": True, "cargados": [{"nombre": m.get("name"), "gb": round(m.get("size", 0) / 1e9, 1)} for m in cargados]}
    except Exception:
        return {"activo": False, "cargados": []}


def gpu_nvidia() -> dict:
    if not shutil.which("nvidia-smi"):
        return {"hay": False}
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=10)
        return {"hay": r.returncode == 0, "detalle": r.stdout.strip()}
    except Exception:
        return {"hay": False}


def diagnostico(url_ollama: str = "http://127.0.0.1:11434") -> dict:
    ps = _psutil()
    return {
        "sistema": f"{platform.system()} {platform.release()}",
        "python": sys.version.split()[0],
        "cpu_nucleos": os.cpu_count(),
        "cpu_uso_pct": ps.cpu_percent(interval=0.5) if ps else None,
        "memoria": memoria(),
        "discos": discos(),
        "procesos_pesados": procesos_pesados(),
        "ollama": ollama_estado(url_ollama),
        "gpu_nvidia": gpu_nvidia(),
        "psutil": ps is not None,
    }


NAVEGADORES = ("chrome", "msedge", "firefox", "opera", "brave")


def recomendaciones(d: dict) -> list[str]:
    r: list[str] = []
    m = d.get("memoria", {})
    libre = m.get("libre_gb")
    if libre is not None and libre < 1.5:
        r.append(f"Queda muy poca RAM libre ({libre} GB): no cargues modelos de 7B ni entrenes; cierra programas primero.")
    elif libre is not None and libre < 6:
        r.append(f"RAM libre {libre} GB: un modelo de 7B (~5.5 GB) apenas cabe; usa el modelo rápido (3B) para tareas simples.")
    if m.get("swap_uso_pct") and m["swap_uso_pct"] > 60:
        r.append("La memoria virtual (swap) está muy usada: la PC irá lenta. Reinicia si llevas días sin hacerlo.")
    for disco in d.get("discos", []):
        if disco["libre_pct"] < 10:
            r.append(f"El disco {disco['unidad']} tiene solo {disco['libre_gb']} GB libres ({disco['libre_pct']}%): "
                     "libera espacio (Descargas, Papelera, %TEMP%, modelos de Ollama que no uses con 'ollama rm').")
    for p in d.get("procesos_pesados", []):
        nombre = p["nombre"].lower()
        if "onedrive" in nombre and p["mb"] > 300:
            r.append(f"OneDrive usa {p['mb']} MB: pausa la sincronización mientras trabajas (icono de la nube → Pausar).")
        if any(n in nombre for n in NAVEGADORES) and p["mb"] > 1500:
            r.append(f"{p['nombre']} usa {p['mb']} MB en {p['procesos']} procesos: cierra pestañas que no uses.")
    o = d.get("ollama", {})
    if o.get("cargados") and libre is not None and libre < 3:
        nombres = ", ".join(c["nombre"] for c in o["cargados"])
        r.append(f"Ollama tiene cargado {nombres}; si no lo usas, libéralo con: ollama stop <modelo>.")
    if not d.get("gpu_nvidia", {}).get("hay"):
        r.append("No hay GPU NVIDIA: entrena modelos y genera imágenes realistas en Google Colab, no en esta laptop.")
    if not d.get("psutil"):
        r.append("Instala psutil (pip install psutil) para un diagnóstico más completo.")
    return r


def informe_texto(d: dict) -> str:
    m = d["memoria"]
    lineas = [f"Sistema: {d['sistema']} · Python {d['python']} · {d['cpu_nucleos']} núcleos",
              f"RAM: {m.get('libre_gb')} GB libres de {m.get('total_gb')} GB ({m.get('uso_pct')}% en uso)"]
    for disco in d["discos"]:
        lineas.append(f"Disco {disco['unidad']}: {disco['libre_gb']} GB libres de {disco['total_gb']} GB")
    if d["procesos_pesados"]:
        lineas.append("Lo que más memoria usa: " + ", ".join(f"{p['nombre']} {p['mb']} MB" for p in d["procesos_pesados"][:5]))
    lineas.append("Ollama: " + ("activo" if d["ollama"]["activo"] else "apagado") +
                  (" · cargado: " + ", ".join(c["nombre"] for c in d["ollama"]["cargados"]) if d["ollama"]["cargados"] else ""))
    rec = recomendaciones(d)
    if rec:
        lineas.append("Recomendaciones:\n" + "\n".join(f"  - {x}" for x in rec))
    return "\n".join(lineas)
