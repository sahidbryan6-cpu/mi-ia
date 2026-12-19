"""Voz en off local, sin internet ni pagos.

Orden de preferencia:
1. Piper (voces neuronales libres, muy naturales; `pip install piper-tts` y un modelo de voz en español, por ejemplo
   es_MX-claude-high o es_ES-davefx-medium, archivo .onnx). Es la opción de calidad profesional.
2. Las voces de Windows (System.Speech, ya instaladas: "Microsoft Sabina" de México o "Helena" de España). Siempre están.
3. espeak-ng (Linux), solo como último recurso: suena robótico.
Después se normaliza a -16 LUFS (volumen de voz estándar) para mezclarla con música.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from .medios import correr_ok


def script_sapi(texto: str, salida: str | Path, voz: str = "", velocidad: int = 0) -> str:
    t = texto.replace("'", "''")
    elegir = (f"$v.SelectVoice('{voz}');" if voz else
              "$es = $v.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es-*' } | Select-Object -First 1; "
              "if ($es) { $v.SelectVoice($es.VoiceInfo.Name) };")
    return ("Add-Type -AssemblyName System.Speech; $v = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"{elegir} $v.Rate = {int(velocidad)}; $v.SetOutputToWaveFile('{str(salida)}'); $v.Speak('{t}'); $v.Dispose()")


def hablar(texto: str, salida: str | Path, modelo_piper: str = "", voz_windows: str = "", velocidad: int = 0,
           ejecutar=subprocess.run) -> dict:
    """Genera un WAV. Devuelve qué motor se usó."""
    salida = Path(salida)
    crudo = salida.with_name(salida.stem + "_crudo.wav")
    if modelo_piper and Path(modelo_piper).exists() and shutil.which("piper"):
        r = ejecutar(["piper", "--model", modelo_piper, "--output_file", str(crudo)], input=texto, text=True, capture_output=True)
        motor = "piper"
    elif sys.platform == "win32":
        r = ejecutar(["powershell", "-NoProfile", "-Command", script_sapi(texto, crudo, voz_windows, velocidad)],
                     capture_output=True, text=True)
        motor = "voces de Windows"
    elif shutil.which("espeak-ng"):
        r = ejecutar(["espeak-ng", "-v", "es-419", "-s", str(160 + 10 * velocidad), "-w", str(crudo), texto],
                     capture_output=True, text=True)
        motor = "espeak-ng"
    else:
        raise RuntimeError("No hay motor de voz: instala Piper (pip install piper-tts y una voz .onnx en español).")
    if getattr(r, "returncode", 0) != 0 or not crudo.exists():
        raise RuntimeError(f"El motor de voz ({motor}) falló: {getattr(r, 'stderr', '')[-300:]}")
    correr_ok(["-i", str(crudo), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", str(salida)])
    crudo.unlink(missing_ok=True)
    return {"motor": motor, "archivo": str(salida)}


def mezclar_con_musica(voz: str | Path, musica: str | Path, salida: str | Path, volumen_musica: float = 0.25) -> Path:
    """La música baja sola cuando hay voz (ducking con sidechaincompress), como en un video profesional."""
    correr_ok(["-i", str(voz), "-i", str(musica), "-filter_complex",
               f"[1:a]volume={volumen_musica}[m];[m][0:a]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[md];"
               f"[0:a][md]amix=inputs=2:duration=first:dropout_transition=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
               "-map", "[a]", "-ar", "48000", str(salida)])
    return Path(salida)
