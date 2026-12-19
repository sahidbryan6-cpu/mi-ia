"""Trabajos en segundo plano con aviso al terminar.

Un trabajo largo (un proyecto, un video de 10 minutos, un render final) no tiene por qué tener al usuario esperando
frente a la pantalla. Se manda a la cola: se atiende uno a la vez (el modelo y la RAM no se comparten bien), su avance se
guarda en disco (si se cierra Mi IA, al abrirla se ve qué quedó pendiente), el resultado se guarda como informe y, al
terminar, se avisa: en Windows con una notificación del sistema y, si la página está abierta, con un evento.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import threading
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable


@dataclass
class Trabajo:
    id: str
    pedido: str
    estado: str = "en espera"          # en espera | trabajando | terminado | falló | cancelado
    creado: str = ""
    inicio: str = ""
    fin: str = ""
    informe: str = ""                  # ruta del informe con el resultado
    resumen: str = ""
    conversacion: str = "cola"

    def linea(self) -> str:
        extra = f" → {self.resumen}" if self.resumen else ""
        return f"[{self.id}] {self.estado}: {self.pedido[:70]}{extra}"


def script_notificacion(titulo: str, texto: str) -> str:
    """PowerShell que muestra un aviso en la bandeja de Windows (funciona en Home y Pro, sin módulos extra)."""
    def ps(x: str) -> str:
        return x.replace("'", "''")[:240]
    return ("Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
            "$n = New-Object System.Windows.Forms.NotifyIcon; $n.Icon = [System.Drawing.SystemIcons]::Information; "
            f"$n.BalloonTipTitle = '{ps(titulo)}'; $n.BalloonTipText = '{ps(texto)}'; $n.Visible = $true; "
            "$n.ShowBalloonTip(10000); Start-Sleep -Seconds 11; $n.Dispose()")


def notificar_windows(titulo: str, texto: str, ejecutar=subprocess.Popen) -> bool:
    if sys.platform != "win32":
        return False
    try:
        ejecutar(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script_notificacion(titulo, texto)])
        return True
    except Exception:
        return False


class ColaTrabajos:
    def __init__(self, archivo: str | Path, carpeta_informes: str | Path, trabajar: Callable[[Trabajo], str],
                 notificar: Callable[[str, str], bool] = notificar_windows, al_evento: Callable[[str, dict], None] | None = None,
                 turno: threading.Lock | None = None):
        self.archivo = Path(archivo)
        self.carpeta = Path(carpeta_informes)
        self.trabajar = trabajar           # función que hace el trabajo y devuelve el texto final
        self.notificar = notificar
        self.al_evento = al_evento or (lambda t, d: None)
        self.turno = turno or threading.Lock()
        self._candado = threading.Lock()
        self._hilo: threading.Thread | None = None
        self.trabajos: list[Trabajo] = self._cargar()
        for t in self.trabajos:            # si Mi IA se cerró a la mitad, ese trabajo vuelve a la espera
            if t.estado == "trabajando":
                t.estado = "en espera"
        self._guardar()

    def _cargar(self) -> list[Trabajo]:
        try:
            return [Trabajo(**d) for d in json.loads(self.archivo.read_text(encoding="utf-8"))]
        except Exception:
            return []

    def _guardar(self) -> None:
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.archivo.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(t) for t in self.trabajos], ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.archivo)

    def agregar(self, pedido: str, conversacion: str = "cola") -> Trabajo:
        with self._candado:
            t = Trabajo(uuid.uuid4().hex[:6], pedido.strip(), creado=dt.datetime.now().isoformat(timespec="seconds"),
                        conversacion=conversacion)
            self.trabajos.append(t)
            self._guardar()
        self.al_evento("cola", {"texto": f"En cola: {t.linea()}"})
        return t

    def cancelar(self, id_: str) -> str:
        with self._candado:
            t = next((x for x in self.trabajos if x.id == id_), None)
            if not t:
                return f"No existe el trabajo {id_}."
            if t.estado != "en espera":
                return f"El trabajo {id_} ya está {t.estado}; solo se cancelan los que esperan."
            t.estado = "cancelado"
            self._guardar()
        return f"Cancelé el trabajo {id_}."

    def listar(self) -> str:
        return "\n".join(t.linea() for t in self.trabajos[-20:]) or "La cola está vacía."

    def siguiente(self) -> Trabajo | None:
        with self._candado:
            return next((t for t in self.trabajos if t.estado == "en espera"), None)

    def procesar_uno(self) -> Trabajo | None:
        t = self.siguiente()
        if not t:
            return None
        with self.turno:
            with self._candado:
                t.estado, t.inicio = "trabajando", dt.datetime.now().isoformat(timespec="seconds")
                self._guardar()
            self.al_evento("cola", {"texto": f"Empiezo: {t.linea()}"})
            try:
                texto = self.trabajar(t)
                t.estado = "terminado"
            except Exception as e:      # el error queda escrito, no truena en silencio
                texto = f"El trabajo falló: {type(e).__name__}: {e}"
                t.estado = "falló"
        t.fin = dt.datetime.now().isoformat(timespec="seconds")
        self.carpeta.mkdir(parents=True, exist_ok=True)
        informe = self.carpeta / f"cola-{t.id}.md"
        informe.write_text(f"# Trabajo {t.id}\n\n- Pedido: {t.pedido}\n- Estado: {t.estado}\n- Inicio: {t.inicio}\n"
                           f"- Fin: {t.fin}\n\n## Resultado\n\n{texto}\n", encoding="utf-8")
        t.informe, t.resumen = str(informe), (texto.strip().splitlines() or [""])[0][:100]
        with self._candado:
            self._guardar()
        titulo = "Mi IA terminó un trabajo" if t.estado == "terminado" else "Un trabajo de Mi IA falló"
        self.notificar(titulo, f"{t.pedido[:80]} — informe: {informe.name}")
        self.al_evento("cola", {"texto": f"{titulo}: {t.linea()}", "informe": str(informe)})
        return t

    def procesar_todo(self) -> int:
        n = 0
        while self.procesar_uno():
            n += 1
        return n

    def arrancar(self) -> None:
        """Atiende la cola en un hilo aparte (no detiene la conversación)."""
        if self._hilo and self._hilo.is_alive():
            return
        self._hilo = threading.Thread(target=self.procesar_todo, daemon=True, name="cola-mi-ia")
        self._hilo.start()

    def esperar(self, segundos: float | None = None) -> None:
        if self._hilo:
            self._hilo.join(segundos)
