"""Quién decide qué: el usuario autoriza lo que tiene efectos fuera o no se puede deshacer.

Niveles de riesgo:
    LECTURA       leer archivos o el estado de la PC            → automático dentro de carpetas permitidas
    ESCRITURA     crear o editar archivos (con respaldo)        → automático dentro de carpetas permitidas
    EJECUCION     correr un programa o comando                  → automático si es de solo lectura; si no, pregunta
    RED           leer internet (Wikipedia, noticias)           → automático si la configuración lo permite
    EXTERNO       publicar, enviar, instalar, git push          → SIEMPRE pregunta, mostrando qué saldrá
    IRREVERSIBLE  borrar, sobrescribir sin respaldo, reset      → SIEMPRE pregunta y pide escribir "SI"
    PROHIBIDO     formatear, tocar el sistema, desactivar el antivirus → nunca
"""
from __future__ import annotations

import enum
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


class Riesgo(enum.IntEnum):
    LECTURA = 0
    ESCRITURA = 1
    EJECUCION = 2
    RED = 3
    EXTERNO = 4
    IRREVERSIBLE = 5
    PROHIBIDO = 6


@dataclass
class Solicitud:
    accion: str          # "editar", "comando", "enviar correo"...
    detalle: str         # lo que verá el usuario: archivo, comando o vista previa
    riesgo: Riesgo
    objetivo: str = ""   # ruta o destino, para revisar carpetas permitidas


@dataclass
class Decision:
    permitido: bool
    motivo: str
    preguntado: bool = False


CARPETAS_DEL_SISTEMA = [p for p in (
    os.environ.get("SystemRoot", r"C:\Windows"), os.environ.get("ProgramFiles", r"C:\Program Files"),
    os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "/bin", "/sbin", "/usr", "/etc", "/boot",
    "/System", "/Library") if p]


def dentro_de(ruta: str | Path, carpetas: list[str | Path]) -> bool:
    try:
        r = Path(ruta).expanduser().resolve()
    except (OSError, RuntimeError):
        return False
    for c in carpetas:
        try:
            base = Path(c).expanduser().resolve()
        except (OSError, RuntimeError):
            continue
        if r == base or base in r.parents:
            return True
    return False


def preguntar_consola(s: Solicitud) -> bool:
    print(f"\n¿Autorizas esta acción? [{s.riesgo.name}] {s.accion}\n{s.detalle}")
    if s.riesgo == Riesgo.IRREVERSIBLE:
        return input('No se puede deshacer. Escribe SI para confirmar: ').strip() == "SI"
    return input("Responde s/n: ").strip().lower() in ("s", "si", "sí", "y", "yes")


@dataclass
class Politica:
    carpetas_permitidas: list[str] = field(default_factory=list)
    preguntar: Callable[[Solicitud], bool] = preguntar_consola
    permitir_red: bool = True
    registro: list[dict] = field(default_factory=list)
    _recordadas: dict[str, bool] = field(default_factory=dict)

    def decidir(self, s: Solicitud) -> Decision:
        d = self._decidir(s)
        self.registro.append({"accion": s.accion, "riesgo": s.riesgo.name, "objetivo": s.objetivo,
                              "permitido": d.permitido, "motivo": d.motivo, "preguntado": d.preguntado})
        return d

    def _decidir(self, s: Solicitud) -> Decision:
        if s.riesgo == Riesgo.PROHIBIDO:
            return Decision(False, "Acción prohibida por seguridad: no se hace aunque se pida.")
        if s.objetivo and dentro_de(s.objetivo, CARPETAS_DEL_SISTEMA) and s.riesgo >= Riesgo.ESCRITURA:
            return Decision(False, "Es una carpeta del sistema: no la modifico.")
        dentro = bool(s.objetivo) and dentro_de(s.objetivo, self.carpetas_permitidas)
        if s.riesgo == Riesgo.LECTURA:
            if not s.objetivo or dentro:
                return Decision(True, "lectura permitida")
            return self._preguntar(s, "lectura fuera de las carpetas permitidas")
        if s.riesgo == Riesgo.ESCRITURA:
            if dentro:
                return Decision(True, "escritura dentro de la carpeta del proyecto (con respaldo)")
            return self._preguntar(s, "escritura fuera de las carpetas permitidas")
        if s.riesgo == Riesgo.RED:
            return Decision(True, "lectura de internet permitida") if self.permitir_red else \
                Decision(False, "La lectura de internet está desactivada en la configuración.")
        if s.riesgo == Riesgo.EJECUCION:
            clave = f"comando:{s.detalle.split()[0] if s.detalle else ''}"
            if clave in self._recordadas:
                ok = self._recordadas[clave]
                return Decision(ok, "decisión recordada en esta sesión: " + ("autorizado" if ok else "no autorizado") + " por el usuario")
            d = self._preguntar(s, "ejecutar un programa")
            self._recordadas[clave] = d.permitido
            return d
        return self._preguntar(s, "tiene efectos fuera de la PC o no se puede deshacer")

    def _preguntar(self, s: Solicitud, motivo: str) -> Decision:
        try:
            ok = bool(self.preguntar(s))
        except (EOFError, KeyboardInterrupt):
            ok = False
        return Decision(ok, f"{motivo}: {'autorizado' if ok else 'no autorizado'} por el usuario", preguntado=True)


def siempre_si(_: Solicitud) -> bool:
    return True


def siempre_no(_: Solicitud) -> bool:
    return False
