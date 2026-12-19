"""Instalar, validar y quitar habilidades.

Fuentes aceptadas: una carpeta con SKILL.md, un .zip o un .skill (que es un zip con la carpeta adentro).
Las habilidades del usuario se instalan en ~/.mi_ia/habilidades/<nombre>.

Validación antes de instalar:
- SKILL.md con encabezado `name` (minúsculas y guiones) y `description` (máximo 1024 caracteres).
- Sin rutas peligrosas en el zip (nada que se salga de la carpeta, nada absoluto).
- Tamaño razonable (20 MB) y número de archivos (800).
- Si trae scripts, se avisa: ejecutarlos siempre pedirá permiso.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from .cargador import leer_encabezado

MAX_BYTES = 20 * 1024 * 1024
MAX_ARCHIVOS = 800


class ErrorHabilidad(ValueError):
    pass


def validar(carpeta: str | Path) -> tuple[list[str], list[str]]:
    """Devuelve (problemas que impiden instalar, avisos)."""
    carpeta = Path(carpeta)
    problemas, avisos = [], []
    skill = carpeta / "SKILL.md"
    if not skill.is_file():
        return [f"No hay SKILL.md en {carpeta.name}"], []
    meta, cuerpo = leer_encabezado(skill.read_text(encoding="utf-8", errors="replace"))
    nombre = str(meta.get("name", ""))
    if not nombre:
        problemas.append("El SKILL.md no tiene 'name' en el encabezado")
    elif not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", nombre):
        problemas.append(f"El nombre '{nombre}' debe ir en minúsculas, con guiones y sin espacios")
    desc = str(meta.get("description", ""))
    if not desc:
        problemas.append("El SKILL.md no tiene 'description': sin ella Mi IA no sabe cuándo usarla")
    elif len(desc) > 1024:
        problemas.append("La descripción pasa de 1024 caracteres")
    if len(cuerpo.strip()) < 40:
        avisos.append("Las instrucciones son muy cortas")
    archivos = [p for p in carpeta.rglob("*") if p.is_file()]
    if len(archivos) > MAX_ARCHIVOS:
        problemas.append(f"Tiene {len(archivos)} archivos (máximo {MAX_ARCHIVOS})")
    total = sum(p.stat().st_size for p in archivos)
    if total > MAX_BYTES:
        problemas.append(f"Pesa {total // (1024 * 1024)} MB (máximo {MAX_BYTES // (1024 * 1024)})")
    if any(p.is_symlink() for p in carpeta.rglob("*")):
        problemas.append("Trae accesos directos (symlinks): no se instalan por seguridad")
    scripts = [p for p in archivos if p.suffix.lower() in (".py", ".js", ".mjs", ".sh", ".ps1", ".bat", ".cmd")]
    if scripts:
        avisos.append(f"Trae {len(scripts)} scripts: Mi IA pedirá permiso cada vez que quiera ejecutar uno")
    if not (carpeta / "LICENSE.txt").exists() and not meta.get("license"):
        avisos.append("No dice su licencia: úsala solo si es tuya o tienes permiso")
    return problemas, avisos


def _extraer_seguro(zipf: Path, destino: Path) -> None:
    with zipfile.ZipFile(zipf) as z:
        for info in z.infolist():
            nombre = info.filename.replace("\\", "/")
            if nombre.startswith("/") or ".." in Path(nombre).parts or re.match(r"^[A-Za-z]:", nombre):
                raise ErrorHabilidad(f"El zip trae una ruta peligrosa: {info.filename}")
        total = sum(i.file_size for i in z.infolist())
        if total > MAX_BYTES:
            raise ErrorHabilidad("El contenido del zip es demasiado grande")
        z.extractall(destino)


def _buscar_carpeta(raiz: Path) -> Path:
    if (raiz / "SKILL.md").exists():
        return raiz
    candidatas = [p.parent for p in raiz.glob("*/SKILL.md")]
    if len(candidatas) == 1:
        return candidatas[0]
    raise ErrorHabilidad("No encontré un SKILL.md (ni arriba ni dentro de una sola carpeta)")


def instalar(origen: str | Path, destino_base: str | Path, reemplazar: bool = False) -> tuple[str, list[str]]:
    """Instala una habilidad. Devuelve (nombre, avisos)."""
    origen, destino_base = Path(origen), Path(destino_base)
    with tempfile.TemporaryDirectory() as tmp:
        if origen.is_dir():
            carpeta = _buscar_carpeta(origen)
        elif origen.suffix.lower() in (".zip", ".skill"):
            _extraer_seguro(origen, Path(tmp))
            carpeta = _buscar_carpeta(Path(tmp))
        else:
            raise ErrorHabilidad("Solo instalo carpetas, .zip o .skill")
        problemas, avisos = validar(carpeta)
        if problemas:
            raise ErrorHabilidad("No la instalé: " + "; ".join(problemas))
        nombre = str(leer_encabezado((carpeta / "SKILL.md").read_text(encoding="utf-8"))[0]["name"])
        destino = destino_base / nombre
        if destino.exists():
            if not reemplazar:
                raise ErrorHabilidad(f"Ya existe la habilidad '{nombre}'. Usa reemplazar=True para actualizarla.")
            shutil.rmtree(destino)
        destino_base.mkdir(parents=True, exist_ok=True)
        shutil.copytree(carpeta, destino, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return nombre, avisos


def desinstalar(nombre: str, destino_base: str | Path) -> bool:
    destino = Path(destino_base) / nombre
    if destino.is_dir() and (destino / "SKILL.md").exists():
        shutil.rmtree(destino)
        return True
    return False


def empaquetar(carpeta: str | Path, salida: str | Path) -> Path:
    """Crea un .skill (zip) para compartir una habilidad propia."""
    carpeta, salida = Path(carpeta), Path(salida)
    problemas, _ = validar(carpeta)
    if problemas:
        raise ErrorHabilidad("; ".join(problemas))
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(carpeta.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, Path(carpeta.name) / p.relative_to(carpeta))
    return salida
