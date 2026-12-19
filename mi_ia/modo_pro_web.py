"""Conexión entre Mi IA (servidor web en localhost) y el modo profesional (paquete modo_pro).

- Los comandos rápidos que no preguntan nada (/ayuda, /diagnostico, /investiga…) se contestan
  directo en el chat.
- Los que necesitan permisos (/pro, /reanudar, /instalar) corren en un hilo del PuenteWeb; la página
  muestra el avance y los permisos como diálogos (E4.3 y E5 del prompt de la entrega).
- Seguridad: solo la propia página de Mi IA puede usar el puente (origen y Host revisados) y el
  proyecto siempre está dentro de las carpetas permitidas de ~/.mi_ia/config.json.
"""
from __future__ import annotations

import re
import threading
import uuid
from pathlib import Path

from modo_pro.integracion import atender
from modo_pro.nucleo.config import Config
from modo_pro.nucleo.permisos import Solicitud, dentro_de
from modo_pro.nucleo.privacidad import censurar
from modo_pro.web import PuenteWeb, _Tarea

# Comandos que piden permisos: van por el puente para que la página muestre los diálogos.
COMANDOS_CON_PERMISOS = {"/pro", "/trabajo", "/reanudar", "/instalar"}
COMANDOS_RAPIDOS = {"/ayuda", "/help", "/tareas", "/diagnostico", "/investiga", "/ocr", "/video", "/traduce", "/lecciones"}


def comando_de(mensaje: str) -> str | None:
    texto = mensaje.strip()
    if not texto.startswith("/"):
        return None
    return texto.split(maxsplit=1)[0].lower()


def _negar(_: Solicitud) -> bool:
    """En el chat directo no hay a quién preguntar: lo que necesita permiso se niega."""
    return False


def atender_rapido(mensaje: str, config: Config | None = None, cliente=None) -> dict | None:
    """Devuelve un evento para el chat, o None si el mensaje no es un comando del modo profesional."""
    comando = comando_de(mensaje)
    if comando in COMANDOS_CON_PERMISOS:
        return {"tipo": "modo_pro", "comando": mensaje.strip()}
    if comando not in COMANDOS_RAPIDOS:
        return None
    try:
        texto = atender(mensaje, proyecto=carpeta_proyecto(None, config), config=config, cliente=cliente,
                        preguntar=_negar, mostrar=lambda _: None, ofrecer_modo_pro=False)
    except Exception as e:  # noqa: BLE001 (archivo inexistente, ffmpeg ausente, sin red…)
        return {"tipo": "texto", "delta": f"No pude completar {comando}: {e}"}
    return {"tipo": "texto", "delta": texto or "Sin resultado."}


def carpeta_proyecto(proyecto: str | None, config: Config | None = None) -> Path:
    """La carpeta de trabajo: la pedida si está dentro de las permitidas; si no, la primera permitida."""
    config = config or Config.cargar()
    permitidas = config.carpetas_permitidas
    if not permitidas:
        raise ValueError("No hay carpetas permitidas. Agrégalas en ~/.mi_ia/config.json (carpetas_permitidas).")
    if not proyecto:
        return Path(permitidas[0]).expanduser().resolve()
    ruta = Path(proyecto).expanduser().resolve()
    if not dentro_de(ruta, permitidas):
        raise ValueError(f"La carpeta {ruta} no está entre las permitidas: {', '.join(permitidas)}")
    return ruta


def validar_comando(texto: str, config: Config | None = None) -> None:
    """«/pro en <carpeta> …» haría escribible esa carpeta: desde la página solo se aceptan carpetas permitidas."""
    m = re.match(r"\s*/(?:pro|trabajo)\s+en\s+(\"[^\"]+\"|\S+)\s", texto, re.I)
    if m:
        carpeta_proyecto(m.group(1).strip('"'), config)


def origen_permitido(origen: str | None, host: str | None, puerto: int) -> bool:
    """Bloquea peticiones de otras páginas (CSRF) y de nombres de dominio ajenos (DNS rebinding)."""
    locales = {f"localhost:{puerto}", f"127.0.0.1:{puerto}"}
    if (host or "").lower() not in locales:
        return False
    if origen is None:  # navegación directa o herramientas locales: el navegador manda Origin en fetch POST
        return True
    return origen.lower() in {f"http://{h}" for h in locales}


class PuenteMiIA(PuenteWeb):
    """PuenteWeb que además corre comandos (/reanudar, /instalar) con los permisos en la página."""

    def iniciar_comando(self, texto: str, proyecto: str | Path) -> dict:
        t = _Tarea(uuid.uuid4().hex[:10], censurar(texto))

        def correr() -> None:
            try:
                t.informe = atender(texto, proyecto=proyecto, config=self.config, cliente=self.cliente,
                                    preguntar=self._preguntar(t), mostrar=t.notas.append, ofrecer_modo_pro=False) \
                    or "Ese comando no existe. Escribe /ayuda."
            except Exception as e:  # noqa: BLE001 (se muestra en la página en lugar de perderse en el hilo)
                t.error = f"{type(e).__name__}: {e}"
            finally:
                t.terminado = True

        t.hilo = threading.Thread(target=correr, daemon=True, name=f"modo-pro-{t.id}")
        with self._candado:
            self.tareas[t.id] = t
        t.hilo.start()
        return {"id_tarea": t.id}
