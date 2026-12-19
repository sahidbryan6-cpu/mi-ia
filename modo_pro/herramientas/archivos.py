"""Leer, buscar y editar archivos del proyecto con cambios pequeños, exactos y respaldados.

Regla de oro (aprendida cuando un reemplazo mal hecho corrompió sw.js): para editar, el texto a
reemplazar debe aparecer UNA sola vez. Si aparece 0 o varias veces, el cambio falla sin tocar
nada y se explica cómo arreglarlo (copiar el texto exacto o agregar líneas de contexto).
"""
from __future__ import annotations

import datetime as dt
import difflib
import fnmatch
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from ..nucleo.permisos import Politica, Riesgo, Solicitud

IGNORAR = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", ".next", ".cache",
           ".pytest_cache", ".mypy_cache", ".idea", ".vscode", "_respaldo", ".mi_ia", ".previas", ".respaldos", ".datos", ".miia"}
MAX_BYTES_LECTURA = 400_000


@dataclass
class Resultado:
    ok: bool
    mensaje: str
    datos: dict = field(default_factory=dict)


def es_binario(ruta: Path, muestra: int = 4096) -> bool:
    try:
        with open(ruta, "rb") as f:
            trozo = f.read(muestra)
    except OSError:
        return True
    if b"\0" in trozo:
        return True
    try:
        trozo.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def leer_texto(ruta: Path) -> tuple[str, str, str]:
    """Devuelve (texto, codificación, salto de línea) para escribir de vuelta igual."""
    datos = ruta.read_bytes()
    if datos.startswith(b"\xef\xbb\xbf"):
        cod, texto = "utf-8-sig", datos.decode("utf-8-sig", "replace")
    else:
        for cod in ("utf-8", "cp1252", "latin-1"):
            try:
                texto = datos.decode(cod)
                break
            except UnicodeDecodeError:
                continue
    salto = "\r\n" if b"\r\n" in datos else "\n"
    return texto.replace("\r\n", "\n"), cod, salto


def escribir_texto(ruta: Path, texto: str, codificacion: str = "utf-8", salto: str = "\n") -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp-mi-ia")
    tmp.write_bytes(texto.replace("\n", salto).encode(codificacion))
    tmp.replace(ruta)


class Archivos:
    def __init__(self, politica: Politica, carpeta_respaldos: str | Path):
        self.politica = politica
        self.respaldos = Path(carpeta_respaldos)
        self.cambiados: list[str] = []

    def _permiso(self, accion: str, ruta: Path, riesgo: Riesgo, detalle: str = "") -> Resultado | None:
        d = self.politica.decidir(Solicitud(accion, detalle or str(ruta), riesgo, str(ruta)))
        return None if d.permitido else Resultado(False, f"Sin permiso para {accion} {ruta}: {d.motivo}")

    def respaldar(self, ruta: Path) -> Path | None:
        if not ruta.exists():
            return None
        sello = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        destino = self.respaldos / sello / ruta.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ruta, destino)
        return destino

    def leer(self, ruta: str | Path, desde: int = 1, hasta: int | None = None) -> Resultado:
        p = Path(ruta)
        if (r := self._permiso("leer", p, Riesgo.LECTURA)) is not None:
            return r
        if not p.is_file():
            return Resultado(False, f"No existe el archivo {p}")
        if es_binario(p):
            return Resultado(False, f"{p.name} es binario; no lo leo como texto")
        if p.stat().st_size > MAX_BYTES_LECTURA and hasta is None:
            hasta = desde + 400
        texto, _, _ = leer_texto(p)
        lineas = texto.split("\n")
        fin = len(lineas) if hasta is None else min(len(lineas), hasta)
        numeradas = "\n".join(f"{i:>5}  {lineas[i - 1]}" for i in range(max(1, desde), fin + 1))
        return Resultado(True, f"{p} líneas {desde}-{fin} de {len(lineas)}", {"texto": numeradas, "total": len(lineas)})

    def listar(self, carpeta: str | Path, patron: str = "*", maximo: int = 500) -> Resultado:
        base = Path(carpeta)
        if (r := self._permiso("listar", base, Riesgo.LECTURA)) is not None:
            return r
        salida = []
        for p in sorted(base.rglob("*")):
            if IGNORAR & set(p.relative_to(base).parts):
                continue
            if p.is_file() and fnmatch.fnmatch(p.name, patron):
                salida.append(p.relative_to(base).as_posix())
                if len(salida) >= maximo:
                    break
        return Resultado(True, f"{len(salida)} archivos", {"archivos": salida})

    def buscar(self, carpeta: str | Path, expresion: str, patron: str = "*", maximo: int = 200) -> Resultado:
        base = Path(carpeta)
        if (r := self._permiso("buscar", base, Riesgo.LECTURA)) is not None:
            return r
        try:
            rx = re.compile(expresion)
        except re.error as e:
            return Resultado(False, f"Expresión no válida: {e}")
        hallazgos = []
        for rel in self.listar(base, patron, maximo=5000).datos.get("archivos", []):
            p = base / rel
            if es_binario(p) or p.stat().st_size > MAX_BYTES_LECTURA:
                continue
            texto, _, _ = leer_texto(p)
            for n, linea in enumerate(texto.split("\n"), 1):
                if rx.search(linea):
                    hallazgos.append({"archivo": rel, "linea": n, "texto": linea.strip()[:200]})
                    if len(hallazgos) >= maximo:
                        return Resultado(True, f"{maximo}+ coincidencias (recortado)", {"coincidencias": hallazgos})
        return Resultado(True, f"{len(hallazgos)} coincidencias", {"coincidencias": hallazgos})

    def reemplazar_exacto(self, ruta: str | Path, viejo: str, nuevo: str) -> Resultado:
        p = Path(ruta)
        if not p.is_file():
            return Resultado(False, f"No existe {p}. Para un archivo nuevo usa crear.")
        if viejo == nuevo:
            return Resultado(False, "El texto nuevo es igual al viejo: no hay cambio que hacer.")
        if not viejo:
            return Resultado(False, "El texto a reemplazar está vacío.")
        texto, cod, salto = leer_texto(p)
        viejo_n = viejo.replace("\r\n", "\n")
        veces = texto.count(viejo_n)
        if veces == 0:
            parecido = difflib.get_close_matches(viejo_n.strip().split("\n")[0], texto.split("\n"), n=1, cutoff=0.6)
            pista = f" ¿Quisiste decir: {parecido[0].strip()!r}?" if parecido else ""
            return Resultado(False, f"No encontré el texto exacto en {p.name}. Léelo de nuevo y copia el texto tal cual.{pista}")
        if veces > 1:
            return Resultado(False, f"El texto aparece {veces} veces en {p.name}. Agrega líneas de contexto para que sea único.")
        if (r := self._permiso("editar", p, Riesgo.ESCRITURA, f"Editar {p}")) is not None:
            return r
        respaldo = self.respaldar(p)
        nuevo_texto = texto.replace(viejo_n, nuevo.replace("\r\n", "\n"), 1)
        escribir_texto(p, nuevo_texto, "utf-8" if cod == "utf-8-sig" else cod, salto)
        if cod == "utf-8-sig":
            p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
        self._anotar(p)
        return Resultado(True, f"Editado {p.name} (1 reemplazo)",
                         {"respaldo": str(respaldo) if respaldo else None, "diff": diff(texto, nuevo_texto, p.name)})

    def crear(self, ruta: str | Path, contenido: str, sobrescribir: bool = False) -> Resultado:
        p = Path(ruta)
        if p.exists() and not sobrescribir:
            return Resultado(False, f"{p.name} ya existe. Para cambiarlo usa reemplazar_exacto (no lo sobrescribo).")
        riesgo = Riesgo.ESCRITURA
        if (r := self._permiso("crear" if not p.exists() else "sobrescribir", p, riesgo)) is not None:
            return r
        respaldo = self.respaldar(p) if p.exists() else None
        escribir_texto(p, contenido)
        self._anotar(p)
        return Resultado(True, f"Creado {p.name} ({len(contenido.splitlines())} líneas)",
                         {"respaldo": str(respaldo) if respaldo else None})

    def borrar(self, ruta: str | Path) -> Resultado:
        """Borrar es irreversible para el usuario: se pide confirmación y se respalda antes."""
        p = Path(ruta)
        if not p.exists():
            return Resultado(False, f"No existe {p}")
        if (r := self._permiso("borrar", p, Riesgo.IRREVERSIBLE, f"Borrar {p}")) is not None:
            return r
        respaldo = self.respaldar(p) if p.is_file() else None
        if p.is_dir():
            return Resultado(False, "No borro carpetas completas desde aquí; hazlo tú después de revisarla.")
        p.unlink()
        self._anotar(p)
        return Resultado(True, f"Borrado {p.name}", {"respaldo": str(respaldo)})

    def _anotar(self, p: Path) -> None:
        s = str(p.resolve())
        if s not in self.cambiados:
            self.cambiados.append(s)


def diff(antes: str, despues: str, nombre: str = "archivo", contexto: int = 2) -> str:
    return "".join(difflib.unified_diff(antes.splitlines(keepends=True), despues.splitlines(keepends=True),
                                        fromfile=f"a/{nombre}", tofile=f"b/{nombre}", n=contexto))
