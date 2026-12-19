"""Puente entre el chat de Mi IA (servidor.py, eventos SSE) y el asistente de la versión 7 (modo_pro.asistente).

Qué hace:
- Corre `Asistente.responder` en un hilo y traduce sus eventos (texto, avisos, plan, archivos, permisos, revisión)
  al formato de eventos de la página de Mi IA.
- Los permisos se preguntan en la página con un diálogo: el hilo del asistente espera la respuesta
  (`responder_permiso`, ruta POST /asistente/permiso). Sin respuesta en 10 minutos cuenta como NO, y lo
  irreversible exige escribir «SI».
- Si la página se cierra o el usuario pulsa «Detener», el trabajo se cancela y los permisos pendientes se niegan.
- Un pedido a la vez: el asistente y un solo modelo en la RAM no se comparten bien.
- Los archivos que crea el asistente se registran en el almacén de Mi IA para que la página los muestre con enlace.
"""
from __future__ import annotations

import queue
import re
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

from . import archivos

SEGUNDOS_PERMISO = 600            # sin respuesta en 10 minutos = NO (regla de la entrega)
AVISOS = {"estado", "habilidad", "herramienta", "carril", "estrategia"}
TITULO_AVISOS = "Cómo lo trabajé"
TITULO_PLAN = "Plan de trabajo"
NOMBRE_CONVERSACION = re.compile(r"[^\w-]")


@dataclass
class _Permiso:
    id: str
    accion: str
    detalle: str
    riesgo: str
    listo: threading.Event = field(default_factory=threading.Event)
    si: bool = False

    @property
    def irreversible(self) -> bool:
        return self.riesgo.upper() == "IRREVERSIBLE"


def _crear_asistente():
    from modo_pro.asistente import Asistente
    return Asistente.desde_config()


def nombre_conversacion(chat_id: str | None) -> str:
    """Cada chat de la página tiene su propia conversación en el asistente (se resume sola si crece)."""
    limpio = NOMBRE_CONVERSACION.sub("", chat_id or "")[:32]
    return f"web-{limpio}" if limpio else "web"


def _separar(texto: str) -> tuple[str, str]:
    """El asistente manda «acción: detalle»; la página los muestra por separado."""
    accion, _, detalle = (texto or "").partition(": ")
    return (accion.strip() or "una acción"), detalle.strip()


class PuenteAsistente:
    def __init__(self, fabrica: Callable[[], object] | None = None, segundos_permiso: float = SEGUNDOS_PERMISO):
        self._fabrica = fabrica or _crear_asistente
        self._segundos = segundos_permiso
        self._asistente = None
        self.error: str | None = None
        self._candado = threading.Lock()
        self._permisos: dict[str, _Permiso] = {}

    # ------------------------------------------------------------------ arranque perezoso
    def asistente(self):
        """Crea el asistente la primera vez (lee ~/.mi_ia/config.json y pregunta a Ollama qué modelos hay)."""
        with self._candado:
            if self._asistente is None and self.error is None:
                try:
                    self._asistente = self._fabrica()
                except Exception as e:  # noqa: BLE001 (Ollama cerrado, config rota): Mi IA sigue sin la versión 7
                    self.error = f"{type(e).__name__}: {e}"
            return self._asistente

    def reintentar(self) -> None:
        """Permite volver a intentar después de abrir Ollama o arreglar la configuración."""
        with self._candado:
            if self._asistente is None:
                self.error = None

    def disponible(self) -> bool:
        return self.asistente() is not None

    def ya_creado(self):
        """El asistente si ya se creó; no lo crea (para usar su mente sin arrancarlo de más)."""
        return self._asistente

    def estado(self) -> str:
        a = self.asistente()
        if a is None:
            return f"apagado ({self.error})" if self.error else "apagado"
        e = a.enrutador
        return f"listo (general {e.general}, rápido {e.rapido or '—'})"

    # ------------------------------------------------------------------ permisos
    def responder_permiso(self, id_permiso: str, si: bool, confirmacion: str = "") -> dict:
        with self._candado:
            p = self._permisos.get(id_permiso)
        if p is None:
            return {"ok": False, "error": "Esa pregunta ya no está pendiente (se contestó o se venció)."}
        if si and p.irreversible and confirmacion.strip() != "SI":
            return {"ok": False, "error": "Para algo que no se puede deshacer hay que escribir SI."}
        p.si = bool(si)
        p.listo.set()
        return {"ok": True}

    def _negar_pendientes(self, ids: set[str]) -> None:
        with self._candado:
            pendientes = [self._permisos.pop(i) for i in list(ids) if i in self._permisos]
        for p in pendientes:
            p.si = False
            p.listo.set()

    # ------------------------------------------------------------------ conversación
    def conversar(self, mensaje: str, conversacion: str = "web") -> Iterator[dict]:
        a = self.asistente()
        if a is None:
            yield {"tipo": "error", "mensaje": f"El asistente de la versión 7 no está disponible ({self.error})."}
            return
        cola: queue.Queue = queue.Queue()
        cancelado = threading.Event()
        mios: set[str] = set()

        def al_evento(tipo: str, datos: dict) -> None:
            cola.put(("ev", tipo, datos))

        def permitir(solicitud: dict) -> bool:
            if cancelado.is_set():
                return False
            accion, detalle = _separar(str(solicitud.get("texto", "")))
            p = _Permiso(uuid.uuid4().hex[:12], accion, detalle, str(solicitud.get("riesgo", "")))
            with self._candado:
                self._permisos[p.id] = p
            mios.add(p.id)
            cola.put(("permiso", p))
            contestado = p.listo.wait(self._segundos)
            with self._candado:
                self._permisos.pop(p.id, None)
            return contestado and p.si and not cancelado.is_set()

        def trabajar() -> None:
            try:
                if not a.turno.acquire(blocking=False):
                    cola.put(("ev", "estado", {"texto": "Mi IA está terminando otro pedido; espero mi turno…"}))
                    a.turno.acquire()
                try:
                    final = a.responder(mensaje, conversacion=conversacion, al_evento=al_evento, permitir=permitir,
                                        cancelar=cancelado.is_set)
                finally:
                    a.turno.release()
                cola.put(("fin", final))
            except Exception as e:  # noqa: BLE001 (se muestra en la página en lugar de perderse en el hilo)
                cola.put(("error", f"{type(e).__name__}: {e}"))

        threading.Thread(target=trabajar, daemon=True, name="asistente-v7").start()
        yield {"tipo": "modo", "modo": "asistente"}
        try:
            while True:
                item = cola.get()
                if item[0] == "fin":
                    if item[1]:
                        yield {"tipo": "reemplazar", "texto": item[1]}
                    return
                if item[0] == "error":
                    yield {"tipo": "error", "mensaje": f"El asistente falló: {item[1]}"}
                    return
                if item[0] == "permiso":
                    p = item[1]
                    yield {"tipo": "permiso", "id": p.id, "accion": p.accion, "detalle": p.detalle, "riesgo": p.riesgo,
                           "confirmar_con_si": p.irreversible, "segundos": int(self._segundos)}
                    continue
                yield from traducir(item[1], item[2])
        finally:  # página cerrada o «Detener»: cancelar el trabajo y negar lo pendiente
            cancelado.set()
            self._negar_pendientes(mios)


def traducir(tipo: str, datos: dict) -> Iterator[dict]:
    """Un evento del asistente → cero o más eventos de la página de Mi IA."""
    if tipo == "texto":
        if datos.get("t"):
            yield {"tipo": "texto", "delta": datos["t"]}
    elif tipo in AVISOS:
        texto = datos.get("texto") or datos.get("nombre")
        if texto:
            yield {"tipo": "aviso", "titulo": TITULO_AVISOS, "texto": str(texto)}
    elif tipo == "revision":
        estado = "aprobó la entrega" if datos.get("aprobado") else "pidió correcciones"
        yield {"tipo": "aviso", "titulo": TITULO_AVISOS, "texto": f"Revisión independiente: {estado}. {datos.get('texto', '')}".strip()}
    elif tipo in ("plan", "paso"):
        lineas = [ln for ln in str(datos.get("texto", "")).splitlines() if ln.strip()]
        if lineas:
            yield {"tipo": "plan", "titulo": TITULO_PLAN, "pasos": lineas}
    elif tipo == "reemplazar":
        yield {"tipo": "reemplazar", "texto": str(datos.get("texto", ""))}
    elif tipo == "archivo":
        yield from _archivo(datos)
    elif tipo == "error":
        yield {"tipo": "error", "mensaje": str(datos.get("error", "error"))}
    # "resultado" e "informe" no se muestran aparte: el informe ya va al final del texto


def _archivo(datos: dict) -> Iterator[dict]:
    ruta = Path(str(datos.get("ruta", "")))
    if datos.get("ok") is False or not ruta.is_file():
        if datos.get("texto"):
            yield {"tipo": "aviso", "titulo": TITULO_AVISOS, "texto": str(datos["texto"])}
        return
    yield {"tipo": "aviso", "titulo": TITULO_AVISOS, "texto": f"Creé {ruta}"}
    try:
        meta = archivos.guardar_creado(ruta)
    except (OSError, ValueError):
        return  # el archivo queda en su carpeta; el aviso ya dice dónde
    yield {**meta, "tipo": "archivo", "clase": meta["tipo"]}
