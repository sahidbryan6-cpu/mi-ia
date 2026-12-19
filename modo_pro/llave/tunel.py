"""El túnel: cómo llegar a Mi IA desde fuera de casa sin abrir puertos ni exponer Ollama.

Opciones gratuitas:
- Tailscale (plan Personal, gratis para uso no comercial): red privada entre tus dispositivos. Nadie más ve la
  página. Es la opción recomendada para empezar. El servidor de Mi IA escucha solo en 127.0.0.1, así que se
  publica DENTRO de la red privada con `tailscale serve --bg 8765`, que da https://<pc>.<red>.ts.net con
  certificado y reenvía a 127.0.0.1:8765 (sigue activo después de reiniciar). NUNCA `tailscale funnel`: eso lo
  abre a todo internet.
- Cloudflare Tunnel: la PC abre una conexión de salida hacia Cloudflare. Los "túneles rápidos" no piden cuenta
  pero dan una dirección al azar que cambia; con una cuenta gratuita se puede tener una fija y con inicio de sesión.

Este módulo detecta cuál está instalado, lee su estado y revisa lo más importante: que Ollama NO esté expuesto.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass


@dataclass
class EstadoTunel:
    herramienta: str
    activo: bool
    direccion: str = ""
    detalle: str = ""


def detectar() -> dict[str, str]:
    return {"tailscale": shutil.which("tailscale") or "", "cloudflared": shutil.which("cloudflared") or ""}


def estado_tailscale(salida_json: str, puerto: int = 8765) -> EstadoTunel:
    """Lee la salida de `tailscale status --json`."""
    try:
        d = json.loads(salida_json)
    except json.JSONDecodeError:
        return EstadoTunel("tailscale", False, detalle="No pude leer el estado de Tailscale.")
    yo = d.get("Self") or {}
    activo = d.get("BackendState") == "Running" and bool(yo.get("Online", True))
    nombre = (yo.get("DNSName") or "").rstrip(".")
    # con `tailscale serve --bg <puerto>` la página queda en https://<nombre>.ts.net (puerto 443, con certificado)
    direccion = f"https://{nombre}" if nombre.endswith(".ts.net") else ""
    detalle = "Conectado a tu red de Tailscale." if activo else f"Tailscale está en estado {d.get('BackendState', 'desconocido')}."
    return EstadoTunel("tailscale", activo, direccion if activo else "", detalle)


def comando_tailscale_serve(puerto: int = 8765) -> list[str]:
    """Publica el servidor de Mi IA solo dentro de tu red de Tailscale (en Windows, en una terminal de administrador)."""
    return ["tailscale", "serve", "--bg", str(puerto)]


def comando_cloudflared(puerto: int = 8765) -> list[str]:
    """Túnel rápido (sin cuenta): imprime una dirección https://….trycloudflare.com."""
    return ["cloudflared", "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{puerto}"]


def direccion_cloudflared(salida: str) -> str:
    m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", salida)
    return m.group(0) if m else ""


def revisar_ollama_expuesto(entorno: dict[str, str] | None = None) -> tuple[bool, str]:
    """True si Ollama está seguro (solo escucha en la PC)."""
    host = (entorno if entorno is not None else os.environ).get("OLLAMA_HOST", "").strip()
    if not host or host.startswith(("127.0.0.1", "localhost", "http://127.0.0.1", "http://localhost")):
        return True, "Ollama solo escucha en esta PC (bien)."
    return False, (f"PELIGRO: OLLAMA_HOST={host} hace que Ollama acepte conexiones de fuera, y Ollama no pide contraseña. "
                   "Borra esa variable (o ponla en 127.0.0.1) y reinicia Ollama. A Mi IA se entra por el túnel, no por Ollama.")


def instrucciones(herramientas: dict[str, str], puerto: int = 8765) -> str:
    if herramientas.get("tailscale"):
        return (f"Tailscale está instalado. Una sola vez, en una terminal de administrador: "
                f"{' '.join(comando_tailscale_serve(puerto))} (si es la primera vez, abre el enlace que muestra para activar "
                f"HTTPS en tu red). En el celular instala Tailscale con la misma cuenta y abre la dirección "
                f"https://<tu-pc>.<tu-red>.ts.net que imprimió el comando. Pega el token remoto en Ajustes. "
                f"Nunca uses 'tailscale funnel': eso abre la página a todo internet.")
    if herramientas.get("cloudflared"):
        return ("cloudflared está instalado. Para una dirección rápida (cambia cada vez): "
                f"{' '.join(comando_cloudflared(puerto))}. Para una fija con inicio de sesión, usa una cuenta gratuita de Cloudflare.")
    return ("No hay túnel instalado. Recomendado: Tailscale (gratis para uso personal) en la PC y en el celular. "
            "Sin túnel, la página solo funciona en esta PC.")
