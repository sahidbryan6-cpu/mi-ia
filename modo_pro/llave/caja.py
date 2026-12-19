"""La caja: los datos de Mi IA, cifrados, en una carpeta que puede estar en la nube.

Qué se guarda: memoria personal, búsqueda de apuntes, conversaciones, tareas, tareas programadas, lecciones,
informes y habilidades propias. Qué NO: la llave (nunca), respaldos de archivos, cachés y el banco de pruebas.

Cómo queda la carpeta de la caja:
    caja.json          sin cifrar, sin datos personales: formato, versión, fecha y la huella de la llave
    manifiesto.caja    cifrado: lista de archivos (ruta, tamaño, huella, nombre del blob)
    objetos/<id>.caja  cada archivo cifrado; el nombre es un número al azar (ni el nombre del archivo se ve)

Guardar es incremental (solo lo que cambió) y se comprueba: cada blob escrito se vuelve a descifrar y se compara.
Restaurar no pisa cambios locales más nuevos: los conserva con otro nombre y lo avisa.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import hashlib
import json
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from .cifrado import ErrorCaja, cifrar, descifrar, huella

INCLUIR = ["personal.json", "memoria*.sqlite", "conversaciones/*", "tareas/*", "programadas.json", "lecciones.json",
           "informes/*", "habilidades/*", "config.json", "mente/*"]
EXCLUIR = ["llave/*", "respaldos/*", "banco/*", "cache/*", "*.tmp", "*.lock"]


@dataclass
class ResultadoCaja:
    accion: str
    copiados: int = 0
    sin_cambio: int = 0
    borrados: int = 0
    conflictos: list[str] = field(default_factory=list)
    version: int = 0

    def a_texto(self) -> str:
        t = f"Caja {self.accion}: {self.copiados} archivos copiados, {self.sin_cambio} sin cambios"
        if self.borrados:
            t += f", {self.borrados} quitados"
        t += f" (versión {self.version})."
        if self.conflictos:
            t += " Conservé tus versiones locales más nuevas como: " + ", ".join(self.conflictos)
        return t


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _incluido(rel: str, incluir: list[str], excluir: list[str]) -> bool:
    return any(fnmatch.fnmatch(rel, p) for p in incluir) and not any(fnmatch.fnmatch(rel, p) for p in excluir)


class Caja:
    def __init__(self, datos: str | Path, carpeta_caja: str | Path, clave: bytes,
                 incluir: list[str] | None = None, excluir: list[str] | None = None):
        self.datos = Path(datos)
        self.caja = Path(carpeta_caja)
        self.clave = clave
        self.incluir = incluir or INCLUIR
        self.excluir = excluir or EXCLUIR

    # ------------------------------------------------------------------ manifiesto
    def _info(self) -> dict:
        try:
            return json.loads((self.caja / "caja.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _manifiesto(self) -> dict:
        ruta = self.caja / "manifiesto.caja"
        if not ruta.exists():
            return {"archivos": {}}
        info = self._info()
        if info.get("llave") and info["llave"] != huella(self.clave):
            raise ErrorCaja("Esta caja se cifró con otra llave. Usa la llave original (o su respaldo con frase).")
        return json.loads(descifrar(self.clave, ruta.read_bytes(), b"manifiesto"))

    def _escribir(self, ruta: Path, datos: bytes) -> None:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = ruta.with_name(ruta.name + ".tmp")
        tmp.write_bytes(datos)
        tmp.replace(ruta)

    def archivos_locales(self) -> dict[str, Path]:
        salida = {}
        for p in sorted(self.datos.rglob("*")):
            if p.is_file():
                rel = p.relative_to(self.datos).as_posix()
                if _incluido(rel, self.incluir, self.excluir):
                    salida[rel] = p
        return salida

    # ------------------------------------------------------------------ guardar
    def guardar(self) -> ResultadoCaja:
        info = self._info()
        man = self._manifiesto()
        archivos = man.setdefault("archivos", {})
        res = ResultadoCaja("guardada")
        locales = self.archivos_locales()
        viejos: list[str] = []   # blobs que se borran solo después de guardar el manifiesto nuevo
        for rel, ruta in locales.items():
            datos = ruta.read_bytes()
            sha = _sha(datos)
            previo = archivos.get(rel)
            if previo and previo["sha"] == sha and (self.caja / "objetos" / previo["blob"]).exists():
                res.sin_cambio += 1
                continue
            blob = secrets.token_hex(12) + ".caja"   # siempre un blob nuevo: la versión anterior queda intacta si algo falla
            destino = self.caja / "objetos" / blob
            self._escribir(destino, cifrar(self.clave, datos, blob.encode()))
            if _sha(descifrar(self.clave, destino.read_bytes(), blob.encode())) != sha:   # comprobación
                raise ErrorCaja(f"La copia cifrada de {rel} no coincide al leerla de vuelta. No se actualizó el manifiesto.")
            if previo:
                viejos.append(previo["blob"])
            archivos[rel] = {"blob": blob, "sha": sha, "tamano": len(datos), "mtime": ruta.stat().st_mtime}
            res.copiados += 1
        for rel in [r for r in archivos if r not in locales]:
            viejos.append(archivos[rel]["blob"])
            del archivos[rel]
            res.borrados += 1
        version = int(info.get("version", 0)) + (1 if (res.copiados or res.borrados or not info) else 0)
        man["version"] = version
        self._escribir(self.caja / "manifiesto.caja", cifrar(self.clave, json.dumps(man, ensure_ascii=False).encode(), b"manifiesto"))
        self._escribir(self.caja / "caja.json", json.dumps({
            "formato": 1, "version": version, "fecha": dt.datetime.now().isoformat(timespec="seconds"),
            "llave": huella(self.clave), "archivos": len(archivos),
            "aviso": "Datos de Mi IA cifrados con AES-256-GCM. Sin la llave no se pueden leer."}, indent=1).encode())
        for blob in viejos:
            (self.caja / "objetos" / blob).unlink(missing_ok=True)
        res.version = version
        return res

    # ------------------------------------------------------------------ restaurar
    def restaurar(self, sobrescribir: bool = False) -> ResultadoCaja:
        man = self._manifiesto()
        res = ResultadoCaja("restaurada", version=int(man.get("version", 0)))
        marca = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        for rel, d in man.get("archivos", {}).items():
            if ".." in Path(rel).parts or Path(rel).is_absolute():
                raise ErrorCaja(f"Ruta peligrosa en la caja: {rel}")
            datos = descifrar(self.clave, (self.caja / "objetos" / d["blob"]).read_bytes(), d["blob"].encode())
            if _sha(datos) != d["sha"]:
                raise ErrorCaja(f"{rel} no coincide con su huella: la caja está dañada.")
            destino = self.datos / rel
            if destino.exists():
                local = destino.read_bytes()
                if _sha(local) == d["sha"]:
                    res.sin_cambio += 1
                    continue
                if not sobrescribir and destino.stat().st_mtime > d.get("mtime", 0):
                    conservado = destino.with_name(f"{destino.stem}.local-{marca}{destino.suffix}")
                    destino.rename(conservado)
                    res.conflictos.append(conservado.name)
            self._escribir(destino, datos)
            res.copiados += 1
        return res

    def estado(self) -> str:
        info = self._info()
        if not info:
            return "La caja está vacía (todavía no se guarda nada)."
        coincide = "sí" if info.get("llave") == huella(self.clave) else "NO (otra llave)"
        return (f"Caja versión {info.get('version')}, {info.get('archivos')} archivos, guardada el {info.get('fecha')}. "
                f"¿Se abre con esta llave? {coincide}.")
