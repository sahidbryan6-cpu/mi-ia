"""Ejecutar Blender sin ventana y leer su informe.

En la PC del usuario se usa `blender.exe -b --factory-startup --python escena.py` (Blender instalado normalmente). Si en
vez de eso está instalado el módulo de Python `bpy` (pip install bpy, el mismo Blender como biblioteca), también sirve:
así se probó este código. Siempre en un proceso aparte, con tiempo límite: si Blender se cae, Mi IA no se cae.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess

from ..herramientas.prioridad import opciones_ligeras
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import escena as E

RUTAS_WINDOWS = [r"C:\Program Files\Blender Foundation\Blender *\blender.exe",
                 r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe"]


def buscar_blender(preferida: str = "") -> list[str]:
    """Comando para correr Blender: el ejecutable (el más nuevo) o, si no hay, Python con el módulo bpy."""
    if preferida and Path(preferida).is_file():
        return [preferida]
    encontrado = shutil.which("blender")
    if encontrado:
        return [encontrado]
    candidatos = sorted((p for patron in RUTAS_WINDOWS for p in glob.glob(patron)), reverse=True)
    if candidatos:
        return [candidatos[0]]
    try:
        import importlib.util
        if importlib.util.find_spec("bpy") is not None:
            return [sys.executable, "-m", "bpy_modulo"]   # marcador: se corre con exec (ver correr)
    except Exception:
        pass
    return []


@dataclass
class ResultadoRender:
    ok: bool
    png: str = ""
    blend: str = ""
    informe: dict = field(default_factory=dict)
    error: str = ""
    salida: str = ""

    def resumen(self) -> str:
        if not self.ok:
            return f"El render falló: {self.error}"
        r = self.informe.get("render", {})
        c = self.informe.get("en_cuadro", {})
        return (f"{Path(self.png).name}: {r.get('ancho')}x{r.get('alto')}, {r.get('muestras')} muestras, "
                f"{r.get('segundos_render')} s de render · el objeto ocupa {round(100 * c.get('ocupacion', 0))} % del cuadro"
                + ("" if c.get("dentro", True) else " · ¡se sale del cuadro!"))


def correr(script: str, comando: list[str] | None = None, segundos: int = 900, carpeta: str | Path | None = None) -> tuple[int, str]:
    comando = comando if comando is not None else buscar_blender()
    if not comando:
        raise RuntimeError("No encontré Blender. Instálalo gratis desde https://www.blender.org/download/ "
                           "(o con: winget install BlenderFoundation.Blender) y vuelve a intentar.")
    carpeta = Path(carpeta or tempfile.mkdtemp(prefix="mi_ia_blender_"))
    archivo = carpeta / "escena_blender.py"
    archivo.write_text(script, encoding="utf-8")
    if comando[-1] == "bpy_modulo":
        cmd = [comando[0], "-c", f"import bpy; exec(compile(open({str(archivo)!r}, encoding='utf-8').read(), 'escena', 'exec'))"]
    else:
        cmd = comando + ["-b", "--factory-startup", "--python", str(archivo)]
    entorno = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=segundos, env=entorno,
                       **opciones_ligeras())
    return r.returncode, (r.stdout + r.stderr)[-4000:]


def renderizar(spec: dict, salida_png: str | Path, guardar_blend: bool = True, comando: list[str] | None = None,
               segundos: int = 900) -> ResultadoRender:
    try:
        resuelto = E.resolver(spec)
    except E.ErrorEscena as e:
        return ResultadoRender(False, error=str(e))
    salida_png = Path(salida_png).resolve()
    salida_png.parent.mkdir(parents=True, exist_ok=True)
    informe = salida_png.with_suffix(".json")
    blend = salida_png.with_suffix(".blend") if guardar_blend else None
    if informe.exists():
        informe.unlink()
    try:
        codigo, texto = correr(E.script(resuelto, salida_png, informe, blend), comando, segundos, salida_png.parent)
    except subprocess.TimeoutExpired:
        return ResultadoRender(False, error=f"Blender tardó más de {segundos} s; baja la calidad o el tamaño.")
    except RuntimeError as e:
        return ResultadoRender(False, error=str(e))
    if not informe.exists():
        return ResultadoRender(False, error=f"Blender no escribió su informe (código {codigo}).", salida=texto)
    datos = json.loads(informe.read_text(encoding="utf-8"))
    if not datos.get("ok"):
        return ResultadoRender(False, informe=datos, error=datos.get("error", "error desconocido"), salida=texto)
    if not resuelto.get("solo_medir") and not salida_png.exists():
        return ResultadoRender(False, informe=datos, error="Blender terminó pero no hay imagen.", salida=texto)
    return ResultadoRender(True, str(salida_png), str(blend) if blend and blend.exists() else "", datos, salida=texto)
