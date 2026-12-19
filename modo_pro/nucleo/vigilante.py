"""Medir antes de actuar: RAM y disco antes de tareas pesadas, y vigilancia durante ellas.

Lección de la sesión real: entrenar con poca RAM congeló la laptop. Ahora toda tarea pesada
(cargar un modelo de 7B, renderizar video, OCR de muchas páginas) pregunta primero aquí.
"""
from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Callable


def ram_libre_gb() -> float | None:
    try:
        import psutil
        return psutil.virtual_memory().available / 2**30   # GiB, la misma unidad que RAM_MODELO
    except ImportError:
        try:
            with open("/proc/meminfo", encoding="ascii") as f:
                for linea in f:
                    if linea.startswith("MemAvailable:"):
                        return int(linea.split()[1]) / 1e6
        except OSError:
            return None
    return None


def disco_libre_gb(ruta: str | Path = ".") -> float:
    return shutil.disk_usage(Path(ruta).resolve().anchor or ".").free / 1e9


# RAM aproximada que ocupa cada tarea (GB). Sirve para decidir antes de empezar.
COSTO_RAM_GB = {"modelo_3b": 2.5, "modelo_7b": 5.5, "modelo_vision_4b": 4.0, "video_1080p": 1.5,
                "ocr_pagina": 0.4, "navegador_captura": 0.6, "entrenar": 6.0}


def se_puede(tarea: str, leer_ram: Callable[[], float | None] = ram_libre_gb, margen_gb: float = 0.8) -> tuple[bool, str]:
    costo = COSTO_RAM_GB.get(tarea, 1.0)
    ram = leer_ram()
    if ram is None:
        return True, "No pude medir la RAM; sigo con cuidado."
    if ram >= costo + margen_gb:
        return True, f"RAM libre {ram:.1f} GB, suficiente para {tarea} (~{costo} GB)."
    return False, (f"RAM libre {ram:.1f} GB y {tarea} necesita ~{costo} GB más {margen_gb} de margen. "
                   "Cierra programas (navegador, OneDrive) o usa un modelo más pequeño.")


class Vigilante:
    """Hilo que revisa la RAM cada pocos segundos y levanta una alerta si baja del mínimo."""

    def __init__(self, ram_minima_gb: float = 1.0, intervalo_s: float = 3.0,
                 leer_ram: Callable[[], float | None] = ram_libre_gb, avisar: Callable[[str], None] = print):
        self.ram_minima_gb = ram_minima_gb
        self.intervalo_s = intervalo_s
        self.leer_ram = leer_ram
        self.avisar = avisar
        self._alerta = threading.Event()
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None
        self.minimo_visto: float | None = None
        self.motivo = ""

    def revisar(self) -> bool:
        ram = self.leer_ram()
        if ram is not None:
            self.minimo_visto = ram if self.minimo_visto is None else min(self.minimo_visto, ram)
            if ram < self.ram_minima_gb and not self._alerta.is_set():
                self.motivo = f"RAM libre {ram:.2f} GB, por debajo de {self.ram_minima_gb} GB"
                self._alerta.set()
                self.avisar(f"⚠ Vigilante: {self.motivo}. Detengo la tarea pesada de forma ordenada.")
        return self._alerta.is_set()

    def alerta(self) -> bool:
        return self._alerta.is_set()

    def __enter__(self) -> "Vigilante":
        self.revisar()
        self._hilo = threading.Thread(target=self._ciclo, daemon=True, name="vigilante-ram")
        self._hilo.start()
        return self

    def _ciclo(self) -> None:
        while not self._parar.wait(self.intervalo_s):
            self.revisar()

    def __exit__(self, *exc) -> None:
        self._parar.set()
        if self._hilo:
            self._hilo.join(timeout=self.intervalo_s + 1)
