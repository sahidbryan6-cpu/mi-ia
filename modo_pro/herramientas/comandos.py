"""Ejecutar programas con límite de tiempo, sin shell por defecto y con una lista negra.

Cada comando se clasifica antes de correr:
    PROHIBIDO     formatear, borrar el disco, tocar el registro o el arranque, desactivar el antivirus
    IRREVERSIBLE  borrar archivos, git reset --hard, git push --force, DROP TABLE
    EXTERNO       instalar, publicar, git push, enviar
    RED           descargar
    LECTURA       ver versión, listar, git status/diff/log, tasklist…
    EJECUCION     todo lo demás (correr pruebas, scripts, compilar)
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess

from .prioridad import opciones_ligeras
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ..nucleo.permisos import Politica, Riesgo, Solicitud

PROHIBIDOS = [
    r"\bformat(\.com)?\s+[a-z]:", r"\bdiskpart\b", r"\bbcdedit\b", r"\bmkfs(\.\w+)?\b", r"\bdd\s+if=", r"\bshutdown\b",
    r"\breg(\.exe)?\s+delete\b", r"\bcipher\s+/w", r"rm\s+-[a-z]*r[a-z]*f?\s+(/|~|\*|[a-z]:\\)\s*$",
    r"\bdel\s+/[sq].*\b[a-z]:\\\s*$", r"Remove-Item\s+.*-Recurse.*\b[A-Za-z]:\\\s*$", r"Set-MpPreference\s+-Disable",
    r"\bvssadmin\s+delete\b", r"\bwmic\s+shadowcopy\s+delete\b", r"(curl|wget|iwr|Invoke-WebRequest)[^|]*\|\s*(sh|bash|iex|powershell)",
    r":\(\)\s*\{\s*:\|:&\s*\};:", r"\bchmod\s+-R\s+777\s+/\s*$", r"\btakeown\b.*\\windows", r"\bnet\s+user\s+\w+\s+/add",
]
IRREVERSIBLES = [r"^(rm|del|erase|rmdir|rd|unlink)\b", r"\bRemove-Item\b", r"\bgit\s+reset\s+--hard\b", r"\bgit\s+clean\s+-[a-z]*f",
                 r"\bgit\s+push\b.*(--force|-f\b)", r"\bdrop\s+(table|database)\b", r"\btruncate\s+table\b", r"\bgit\s+checkout\s+--\s"]
EXTERNOS = [r"\bgit\s+push\b", r"\bnpm\s+publish\b", r"\btwine\s+upload\b", r"\bgh\s+(repo\s+create|release|pr\s+create|issue\s+create)\b",
            r"\bwinget\s+(install|upgrade|uninstall)\b", r"\bchoco\s+install\b", r"\bpip3?\s+install\b", r"-m\s+pip\s+install\b",
            r"\bnpm\s+(install|i)\s+(-g|--global)\b", r"\bollama\s+(pull|rm)\b", r"\bapt(-get)?\s+install\b", r"\bscoop\s+install\b",
            r"\bvercel\b", r"\bnetlify\s+deploy\b", r"\bfirebase\s+deploy\b"]
RED = [r"^(curl|wget)\b", r"\bInvoke-WebRequest\b", r"\bgit\s+(clone|fetch|pull)\b", r"\bpip3?\s+download\b", r"\bnpm\s+(install|ci|i)\b"]
LECTURA = [r"^(dir|ls|type|cat|more|head|tail|where|which|whoami|hostname|systeminfo|tasklist|ver|echo|pwd|tree)\b",
           r"^git\s+(status|diff|log|show|branch|remote\s+-v)\b", r"--version$", r"^(python3?|py|node|npm|pip3?|ffmpeg|ffprobe|tesseract|ollama|gh)\s+(-V|--version|version|list|ls|-h|--help)\b",
           r"^Get-(Process|ChildItem|Content|Item|PSDrive|CimInstance|ComputerInfo)\b", r"^ollama\s+(list|ps)\b", r"^nvidia-smi\b"]


def _texto(cmd: list[str] | str) -> str:
    return cmd if isinstance(cmd, str) else " ".join(cmd)


def clasificar(cmd: list[str] | str) -> tuple[Riesgo, str]:
    t = _texto(cmd).strip()
    tl = t.lower()
    for p in PROHIBIDOS:
        if re.search(p, t, re.IGNORECASE):
            return Riesgo.PROHIBIDO, f"coincide con una regla de seguridad ({p})"
    for p in IRREVERSIBLES:
        if re.search(p, tl, re.IGNORECASE):
            return Riesgo.IRREVERSIBLE, "borra o deshace cambios"
    for p in EXTERNOS:
        if re.search(p, tl, re.IGNORECASE):
            return Riesgo.EXTERNO, "instala, publica o envía algo fuera"
    for p in RED:
        if re.search(p, tl, re.IGNORECASE):
            return Riesgo.RED, "descarga de internet"
    for p in LECTURA:
        if re.search(p, t, re.IGNORECASE):
            return Riesgo.LECTURA, "solo lee información"
    return Riesgo.EJECUCION, "ejecuta un programa"


@dataclass
class ResultadoComando:
    ok: bool
    codigo: int | None
    salida: str
    error: str
    segundos: float
    cortado_por_tiempo: bool = False
    permitido: bool = True
    motivo: str = ""

    def resumen(self, maximo: int = 3000) -> str:
        def recorta(s: str) -> str:
            if len(s) <= maximo:
                return s
            mitad = maximo // 2
            return s[:mitad] + f"\n… [{len(s) - maximo} caracteres omitidos] …\n" + s[-mitad:]
        partes = [f"código {self.codigo} en {self.segundos:.1f} s" + (" (cortado por tiempo)" if self.cortado_por_tiempo else "")]
        if self.salida.strip():
            partes.append("salida:\n" + recorta(self.salida))
        if self.error.strip():
            partes.append("errores:\n" + recorta(self.error))
        if not self.permitido:
            partes.append("no se ejecutó: " + self.motivo)
        return "\n".join(partes)


def _matar_arbol(proc: subprocess.Popen) -> None:
    try:
        import psutil
        padre = psutil.Process(proc.pid)
        for hijo in padre.children(recursive=True):
            hijo.kill()
        padre.kill()
    except Exception:
        proc.kill()


def partir(cmd: str) -> list[str]:
    return shlex.split(cmd, posix=os.name != "nt")


class Comandos:
    def __init__(self, politica: Politica):
        self.politica = politica
        self.historial: list[dict] = []

    def ejecutar(self, cmd: list[str] | str, cwd: str | Path, segundos: float = 120, entrada: str | None = None,
                 powershell: bool = False) -> ResultadoComando:
        riesgo, motivo = clasificar(cmd)
        texto = _texto(cmd)
        d = self.politica.decidir(Solicitud("ejecutar comando", texto, riesgo, str(cwd) if riesgo >= Riesgo.ESCRITURA else ""))
        if not d.permitido:
            r = ResultadoComando(False, None, "", "", 0.0, permitido=False, motivo=f"{motivo}; {d.motivo}")
            self.historial.append({"comando": texto, "permitido": False, "motivo": r.motivo})
            return r
        if powershell:
            args = ["powershell", "-NoProfile", "-NonInteractive", "-Command", texto]
        else:
            args = list(cmd) if isinstance(cmd, list) else partir(cmd)
            if args and args[0] in ("python", "python3", "py") and sys.executable:
                args = [sys.executable] + args[1:]
            elif args and os.name == "nt":
                # En Windows, npm, npx y otros son archivos .cmd: shutil.which los encuentra con PATHEXT.
                encontrado = shutil.which(args[0])
                if encontrado:
                    args[0] = encontrado
        inicio = time.monotonic()
        # PYTHONDONTWRITEBYTECODE: Python invalida __pycache__ por fecha (en segundos) y tamaño; si el modelo edita
        # un archivo dos veces en el mismo segundo con el mismo tamaño ("a * b" → "a + b"), se probaría el código
        # viejo y saldría un fallo falso. Sin bytecode escrito por nuestras corridas, eso no pasa.
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        try:
            proc = subprocess.Popen(args, cwd=str(cwd), stdin=subprocess.PIPE if entrada else subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                    **opciones_ligeras())
        except FileNotFoundError:
            return ResultadoComando(False, None, "", f"No encontré el programa '{args[0]}'. ¿Está instalado y en el PATH?",
                                    0.0, motivo="programa inexistente")
        try:
            out, err = proc.communicate(input=entrada.encode("utf-8") if entrada else None, timeout=segundos)
            cortado = False
        except subprocess.TimeoutExpired:
            _matar_arbol(proc)
            out, err = proc.communicate()
            cortado = True
        seg = time.monotonic() - inicio
        r = ResultadoComando(proc.returncode == 0 and not cortado, proc.returncode,
                             out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), seg, cortado)
        self.historial.append({"comando": texto, "codigo": r.codigo, "segundos": round(seg, 2), "cortado": cortado})
        return r
