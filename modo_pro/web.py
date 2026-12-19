"""Puente para usar el modo profesional desde una página web (por ejemplo, Mi IA en localhost:8765).

Problema: en la terminal los permisos se preguntan con input(); en una página no hay terminal.
Solución: la tarea corre en un hilo; cuando necesita permiso, deja una pregunta pendiente y espera
la respuesta que la página manda. La página consulta el avance con estado() cada 1–2 segundos.

No depende de ningún framework: cada método devuelve un dict listo para convertir en JSON.
Ejemplo con Flask:

    puente = PuenteWeb(config)
    @app.post("/modo_pro/iniciar")      → puente.iniciar(request.json["pedido"], request.json["proyecto"])
    @app.get("/modo_pro/estado/<id>")   → puente.estado(id)
    @app.post("/modo_pro/responder")    → puente.responder(request.json["id_tarea"], request.json["id_pregunta"], request.json["si"])
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .nucleo.config import Config
from .nucleo.permisos import Riesgo, Solicitud
from .nucleo.privacidad import censurar


@dataclass
class _Tarea:
    id: str
    pedido: str
    notas: list[str] = field(default_factory=list)
    preguntas: dict[str, dict] = field(default_factory=dict)
    eventos: dict[str, threading.Event] = field(default_factory=dict)
    respuestas: dict[str, bool] = field(default_factory=dict)
    terminado: bool = False
    informe: str = ""
    error: str = ""
    hilo: threading.Thread | None = None


class PuenteWeb:
    def __init__(self, config: Config | None = None, cliente=None, segundos_para_responder: float = 600.0):
        self.config = config or Config.cargar()
        self.cliente = cliente
        self.segundos = segundos_para_responder
        self.tareas: dict[str, _Tarea] = {}
        self._candado = threading.Lock()

    def _preguntar(self, t: _Tarea):
        def preguntar(s: Solicitud) -> bool:
            pid = uuid.uuid4().hex[:8]
            evento = threading.Event()
            with self._candado:
                t.preguntas[pid] = {"id": pid, "accion": s.accion, "detalle": censurar(s.detalle)[:3000], "riesgo": s.riesgo.name,
                                    "confirmar_con_si": s.riesgo == Riesgo.IRREVERSIBLE}
                t.eventos[pid] = evento
            respondida = evento.wait(self.segundos)
            with self._candado:
                t.preguntas.pop(pid, None)
                ok = t.respuestas.pop(pid, False) if respondida else False
            if not respondida:
                t.notas.append("Nadie respondió a tiempo: tomé la respuesta como NO.")
            return ok
        return preguntar

    def iniciar(self, pedido: str, proyecto: str | Path) -> dict:
        from .ciclo.ciclo import ModoPro
        from .areas import detectar_area
        t = _Tarea(uuid.uuid4().hex[:10], censurar(pedido))

        def correr() -> None:
            try:
                modo = ModoPro(self.config, self.cliente, self._preguntar(t), mostrar=t.notas.append)
                informe, estado = modo.trabajar(pedido, proyecto, detectar_area(pedido))
                t.informe = informe.texto() + f"\n\n(id de la tarea: {estado.id})"
            except Exception as e:  # el error se muestra en la página en lugar de perderse en un hilo
                t.error = f"{type(e).__name__}: {e}"
            finally:
                t.terminado = True

        t.hilo = threading.Thread(target=correr, daemon=True, name=f"modo-pro-{t.id}")
        with self._candado:
            self.tareas[t.id] = t
        t.hilo.start()
        return {"id_tarea": t.id}

    def estado(self, id_tarea: str, desde: int = 0) -> dict:
        t = self.tareas.get(id_tarea)
        if not t:
            return {"error": "No existe esa tarea"}
        with self._candado:
            return {"id_tarea": t.id, "notas": t.notas[desde:], "total_notas": len(t.notas),
                    "preguntas": list(t.preguntas.values()), "terminado": t.terminado, "informe": t.informe, "error": t.error}

    def responder(self, id_tarea: str, id_pregunta: str, si: bool, texto_confirmacion: str = "") -> dict:
        t = self.tareas.get(id_tarea)
        if not t or id_pregunta not in t.preguntas:
            return {"ok": False, "error": "Esa pregunta ya no está pendiente"}
        pregunta = t.preguntas[id_pregunta]
        if si and pregunta["confirmar_con_si"] and texto_confirmacion.strip() != "SI":
            return {"ok": False, "error": 'Esta acción no se puede deshacer: escribe SI para confirmar'}
        with self._candado:
            t.respuestas[id_pregunta] = bool(si)
            t.eventos[id_pregunta].set()
        return {"ok": True}

    def esperar(self, id_tarea: str, segundos: float = 60) -> bool:
        t = self.tareas.get(id_tarea)
        if t and t.hilo:
            t.hilo.join(segundos)
        return bool(t and t.terminado)
