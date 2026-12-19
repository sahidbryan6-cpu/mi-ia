"""La plática de la página piensa en la nube cuando hay llave.

- Se activa sola si la configuración de Mi IA dice "motor": "openrouter" y existe la variable MI_IA_OPENROUTER_KEY
  (o "motor": "github" con MI_IA_GITHUB_TOKEN, aunque GitHub Models se retiró el 30 de julio de 2026).
  Sin llave, todo sigue en Ollama como antes.
- La llave nunca se escribe en archivos ni se muestra: solo se lee de la variable de entorno (o del registro de
  Windows, donde la deja `setx`, para que no haga falta reiniciar la sesión).
- Lo que trae contraseñas, claves, tarjetas, CURP o RFC no sale a la nube: lo contesta el modelo de la PC.
"""
from __future__ import annotations

import os
import threading

from modo_pro.motor.nube import VARIABLE_TOKEN, ErrorPrivacidad
from modo_pro.nube import proveedores as P

__all__ = ["NubeWeb", "ErrorPrivacidad", "cargar_token_de_windows"]


def cargar_token_de_windows() -> bool:
    """Si `setx` guardó alguna llave de la nube pero este proceso nació antes, la toma del registro del usuario."""
    hay = False
    for proveedor in P.PROVEEDORES.values():
        hay = P.cargar_de_windows(proveedor.variable) or hay
    return hay or bool(os.environ.get(VARIABLE_TOKEN))


class NubeWeb:
    """El motor de la nube para la página, creado la primera vez que se usa."""

    def __init__(self, cargar_config=None, crear_motor=None):
        self._cargar_config = cargar_config
        self._crear_motor = crear_motor
        self._motor = None
        self._config = None
        self._candado = threading.Lock()

    def _configuracion(self):
        if self._config is None:
            if self._cargar_config is None:
                from modo_pro.nucleo.config import Config
                self._cargar_config = Config.cargar
            self._config = self._cargar_config()
        return self._config

    def activa(self) -> bool:
        try:
            proveedor = P.de_config(self._configuracion())
        except Exception:  # noqa: BLE001 (configuración ilegible: se queda en local)
            return False
        return proveedor is not None and bool(P.llave(proveedor))

    def permite_local(self) -> bool:
        """¿Puede contestar el modelo de la PC cuando la nube no puede? Solo si el usuario lo activó (/nube respaldo si):
        en modo nube Mi IA no debe gastar la RAM ni el CPU de la laptop sin permiso."""
        try:
            return bool(getattr(self._configuracion(), "respaldo_local", True))
        except Exception:  # noqa: BLE001
            return True

    def _motor_nube(self):
        with self._candado:
            if self._motor is None:
                if self._crear_motor is None:
                    from modo_pro.nube.motor import crear_motor_nube
                    self._crear_motor = crear_motor_nube
                self._motor = self._crear_motor(self._configuracion())
            return self._motor

    def nombre_modelo(self, rapido: bool) -> str:
        c = self._configuracion()
        papel = "rapido" if rapido else "general"
        proveedor = P.de_config(c)
        return P.modelo_para(c, papel, proveedor) if proveedor else getattr(c, f"nube_{papel}", "")

    def conversar(self, mensajes: list[dict], rapido: bool = False) -> tuple[str, str, list[str]]:
        """(texto, modelo que contestó, avisos). Lanza ErrorPrivacidad o el error de la nube para que se use la PC."""
        motor = self._motor_nube()
        antes = len(getattr(motor, "avisos", []))
        res = motor.conversar(self.nombre_modelo(rapido), mensajes)
        avisos = list(getattr(motor, "avisos", [])[antes:])
        return res.texto, res.modelo, avisos
