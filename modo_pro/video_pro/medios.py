"""Utilidades comunes: correr ffmpeg/ffprobe, leer el audio como números y medir lo que dice ffmpeg en sus filtros."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from ..herramientas.prioridad import opciones_ligeras
from pathlib import Path

import numpy as np


class ErrorVideo(RuntimeError):
    pass


def ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise ErrorVideo("No encontré ffmpeg. Instálalo gratis (winget install Gyan.FFmpeg) y vuelve a abrir la terminal.")
    return exe


def correr(args: list[str], segundos: int = 1800) -> subprocess.CompletedProcess:
    r = subprocess.run([ffmpeg(), "-hide_banner", "-y"] + args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=segundos, **opciones_ligeras())
    return r


def correr_ok(args: list[str], segundos: int = 1800) -> str:
    r = correr(args, segundos)
    if r.returncode != 0:
        raise ErrorVideo("ffmpeg falló: " + r.stderr.strip().splitlines()[-1][:300] if r.stderr.strip() else "ffmpeg falló")
    return r.stderr


def info(ruta: str | Path) -> dict:
    exe = shutil.which("ffprobe")
    if not exe:
        raise ErrorVideo("No encontré ffprobe (viene con ffmpeg).")
    r = subprocess.run([exe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(ruta)],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise ErrorVideo(f"No pude leer {Path(ruta).name}: {r.stderr.strip()[-200:]}")
    d = json.loads(r.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    fps = 0.0
    if v:
        num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate", "0/1")).split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    return {"duracion": float(d["format"].get("duration", 0) or 0), "ancho": v.get("width", 0) if v else 0,
            "alto": v.get("height", 0) if v else 0, "fps": round(fps, 3), "video": v is not None, "audio": a is not None,
            "frecuencia": int(a.get("sample_rate", 0)) if a else 0}


def audio_mono(ruta: str | Path, frecuencia: int = 16000) -> np.ndarray:
    """El audio como números (float32, mono) para medir energía, silencios y ritmo."""
    r = subprocess.run([ffmpeg(), "-v", "error", "-i", str(ruta), "-vn", "-ac", "1", "-ar", str(frecuencia), "-f", "f32le", "-"],
                       capture_output=True, timeout=1800)
    if r.returncode != 0:
        raise ErrorVideo(f"No pude leer el audio de {Path(ruta).name}.")
    return np.frombuffer(r.stdout, dtype=np.float32)


def silencios(ruta: str | Path, umbral_db: float = -35.0, minimo: float = 0.4) -> list[tuple[float, float]]:
    """Intervalos de silencio según el filtro silencedetect de ffmpeg."""
    texto = correr(["-i", str(ruta), "-af", f"silencedetect=noise={umbral_db}dB:d={minimo}", "-f", "null", "-"]).stderr
    inicios = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", texto)]
    fines = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", texto)]
    if len(fines) < len(inicios):          # silencio hasta el final
        fines.append(info(ruta)["duracion"])
    return [(max(0.0, a), b) for a, b in zip(inicios, fines)]


def volumen_ebu(ruta: str | Path) -> dict:
    """Volumen integrado (LUFS), rango (LU) y pico real (dBTP) con el filtro ebur128."""
    texto = correr(["-i", str(ruta), "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    resumen = texto[texto.rfind("Summary:"):] if "Summary:" in texto else texto
    def num(patron):
        m = re.search(patron, resumen)
        return float(m.group(1)) if m else None
    return {"lufs": num(r"I:\s+(-?[\d.]+) LUFS"), "rango": num(r"LRA:\s+(-?[\d.]+) LU"), "pico": num(r"Peak:\s+(-?[\d.]+) dBFS")}


def detectar(ruta: str | Path, filtro: str, patron: str) -> list[str]:
    return re.findall(patron, correr(["-i", str(ruta), "-vf", filtro, "-an", "-f", "null", "-"]).stderr)
