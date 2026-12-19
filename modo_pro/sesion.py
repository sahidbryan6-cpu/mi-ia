"""Datos de la sesión que el modelo debe saber en cada conversación: fecha, hora, sistema y carpeta.

Un modelo no sabe qué día es: si no se le dice, responde con la fecha de su entrenamiento. Tampoco sabe en qué
PC está ni cuánta memoria hay. Este bloque corto (unas 80 palabras) va en el mensaje de sistema de cada turno.
"""
from __future__ import annotations

import datetime as dt
import platform
import shutil
from pathlib import Path
from typing import Callable

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def ahora_local(zona: str = "America/Mexico_City", reloj: Callable[[], dt.datetime] | None = None) -> dt.datetime:
    if reloj:
        return reloj()
    try:
        from zoneinfo import ZoneInfo   # en Windows necesita el paquete 'tzdata' (pip install tzdata)
        return dt.datetime.now(ZoneInfo(zona))
    except Exception:
        return dt.datetime.now().astimezone()


def fecha_en_palabras(momento: dt.datetime) -> str:
    return f"{DIAS[momento.weekday()]} {momento.day} de {MESES[momento.month - 1]} de {momento.year}, {momento:%H:%M}"


def sistema_operativo() -> str:
    s = platform.system()
    if s == "Windows":
        return f"Windows {platform.release()}"
    return f"{s} {platform.release()}"


def datos_de_sesion(zona: str = "America/Mexico_City", carpeta: str | Path = "", modelo: str = "",
                    leer_ram: Callable[[], float | None] | None = None, reloj: Callable[[], dt.datetime] | None = None,
                    remoto: bool = False) -> str:
    momento = ahora_local(zona, reloj)
    lineas = [f"Fecha y hora: {fecha_en_palabras(momento)} (zona {zona})."]
    partes = [sistema_operativo()]
    ram = leer_ram() if leer_ram else None
    if ram is not None:
        partes.append(f"{ram:.1f} GB de RAM libre")
    if carpeta:
        try:
            libre = shutil.disk_usage(str(carpeta)).free / 1024 ** 3
            partes.append(f"{libre:.0f} GB libres en disco")
        except OSError:
            pass
    lineas.append("Equipo: " + ", ".join(partes) + ".")
    if carpeta:
        lineas.append(f"Carpeta de trabajo: {carpeta}")
    if modelo:
        lineas.append(f"Modelo que responde: {modelo}.")
    if remoto:
        lineas.append("El usuario está conectado desde fuera de casa: las acciones peligrosas necesitan su PIN.")
    return "\n".join(lineas)
