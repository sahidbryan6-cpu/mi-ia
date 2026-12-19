"""Arranque automático: al prender la PC con internet, la llave queda lista sola.

Al iniciar sesión en Windows (tarea programada "al iniciar sesión", ver programador.py) se ejecuta un script que:
1. Espera a que haya internet (hasta 5 minutos), sin bloquear la PC.
2. Abre Ollama si no está corriendo (la app de Ollama para Windows ya suele abrirse sola).
3. Arranca el servidor de Mi IA (pythonw: sin ventana) en 127.0.0.1:8765.
4. Tailscale corre como servicio de Windows; cloudflared, si se usa, se arranca aquí.
Nada de esto abre puertos en el módem ni expone Ollama.
"""
from __future__ import annotations

import socket
import time
from pathlib import Path
from typing import Callable


def hay_internet(conectar: Callable[[tuple, float], object] | None = None, segundos: float = 3.0) -> bool:
    conectar = conectar or (lambda dir_, t: socket.create_connection(dir_, timeout=t))
    for destino in (("1.1.1.1", 443), ("8.8.8.8", 443)):
        try:
            s = conectar(destino, segundos)
            if hasattr(s, "close"):
                s.close()
            return True
        except OSError:
            continue
    return False


def esperar_internet(maximo_segundos: float = 300, cada: float = 10, conectar=None, dormir: Callable[[float], None] = time.sleep) -> bool:
    inicio = time.monotonic()
    while True:
        if hay_internet(conectar):
            return True
        if time.monotonic() - inicio + cada > maximo_segundos:
            return False
        dormir(cada)


def script_inicio(python: str, carpeta_mi_ia: str, puerto: int = 8765, origenes: list[str] | None = None,
                  usar_cloudflared: bool = False) -> str:
    """Script de PowerShell que la tarea 'al iniciar sesión' ejecuta."""
    pythonw = python[: -len("python.exe")] + "pythonw.exe" if python.lower().endswith("python.exe") else python   # sin ventana
    argumentos = f"-m modo_pro.llave.servidor --puerto {puerto}" + "".join(f" --origen {o}" for o in (origenes or []))
    lineas = [
        "# Mi IA — arranque de la llave (lo crea modo_pro.llave.arranque)",
        "$limite = (Get-Date).AddMinutes(5)",
        "while (-not (Test-Connection 1.1.1.1 -Count 1 -Quiet) -and (Get-Date) -lt $limite) { Start-Sleep -Seconds 10 }",
        "if (-not (Get-Process ollama -ErrorAction SilentlyContinue)) {",
        "  Start-Process -FilePath 'ollama' -ArgumentList 'serve' -WindowStyle Hidden",
        "  Start-Sleep -Seconds 5",
        "}",
        f"Start-Process -FilePath '{pythonw}' -ArgumentList '{argumentos}' -WorkingDirectory '{carpeta_mi_ia}' -WindowStyle Hidden",
    ]
    if usar_cloudflared:
        lineas.append(f"Start-Process -FilePath 'cloudflared' -ArgumentList 'tunnel --no-autoupdate --url http://127.0.0.1:{puerto}' -WindowStyle Hidden")
    return "\r\n".join(lineas) + "\r\n"


def comando_no_suspender() -> list[str]:
    """Que la PC no se duerma mientras está conectada a la corriente (pide permiso: cambia la configuración)."""
    return ["powercfg", "/change", "standby-timeout-ac", "0"]


def registrar_ps(script: str | Path) -> str:
    """Comando de PowerShell que registra el script para que corra al iniciar sesión (sin administrador)."""
    script = str(script).replace("'", "''")
    return ("$accion = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "
            f"'-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"{script}\"'; "
            "$disparo = New-ScheduledTaskTrigger -AtLogOn; "
            "Register-ScheduledTask -TaskPath '\\MiIA\\' -TaskName 'arranque' -Action $accion -Trigger $disparo "
            "-Description 'Mi IA: Ollama + servidor de la llave' -Force")


def main(argv: list[str] | None = None) -> int:
    """python -m modo_pro.llave.arranque --crear   → escribe iniciar_mi_ia.ps1 y muestra cómo registrarlo."""
    import argparse
    import sys
    from ..nucleo.config import Config
    a = argparse.ArgumentParser(prog="python -m modo_pro.llave.arranque")
    a.add_argument("--crear", action="store_true", help="escribe iniciar_mi_ia.ps1 en la carpeta de Mi IA")
    a.add_argument("--carpeta", default=str(Path(__file__).resolve().parents[2]), help="carpeta donde está modo_pro")
    a.add_argument("--cloudflared", action="store_true", help="abrir también un túnel rápido de Cloudflare")
    args = a.parse_args(argv)
    if not args.crear:
        a.print_help()
        return 2
    config = Config.cargar()
    destino = Path(args.carpeta) / "iniciar_mi_ia.ps1"
    destino.write_text(script_inicio(sys.executable, args.carpeta, origenes=list(config.origenes_web),
                                     usar_cloudflared=args.cloudflared), encoding="utf-8-sig")
    print(f"Escribí {destino}.\nPara que corra al iniciar sesión, pega esto en PowerShell:\n\n{registrar_ps(destino)}\n\n"
          f"Para que la PC no se duerma con la corriente conectada: {' '.join(comando_no_suspender())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
