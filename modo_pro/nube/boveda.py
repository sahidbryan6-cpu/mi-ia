"""La bóveda: tus datos de Mi IA, cifrados, en un repositorio PRIVADO de GitHub.

Usa la misma caja de la versión 6 (cifrado autenticado, nombres de archivo al azar, guardado incremental) con una
carpeta local de paso, y sincroniza esa carpeta con el repositorio privado por la API de contenidos:

- Antes de subir comprueba que el repositorio **sea privado**; si es público, no sube nada.
- Solo viajan los archivos de la caja (caja.json, manifiesto.caja, objetos/*.caja): todo cifrado con tu llave, que
  **nunca** sale de la PC (respáldala con /llave respaldo <frase>).
- Restaurar baja la caja del repositorio y la abre con tu llave; no pisa cambios locales más nuevos.

Así tu memoria, conversaciones, habilidades propias, proyectos y métricas quedan en GitHub sin que nadie (ni GitHub)
pueda leerlos, y puedes abrirlos desde otra PC que tenga tu llave.
"""
from __future__ import annotations

from pathlib import Path

from ..llave.caja import Caja
from .github import ErrorGitHub, GitHub


class Boveda:
    def __init__(self, gh: GitHub, repo: str, datos: str | Path, paso: str | Path, clave: bytes, carpeta_repo: str = "caja"):
        self.gh = gh
        self.repo = repo
        self.paso = Path(paso)
        self.caja = Caja(datos, self.paso, clave)
        self.carpeta_repo = carpeta_repo.strip("/")

    def _asegurar_privado(self) -> None:
        self.gh.asegurar_repo(self.repo, privado=True, descripcion="Datos cifrados de Mi IA (no contiene nada legible)")

    def _remotos(self) -> dict[str, str]:
        """ruta dentro de la caja → sha del blob en el repositorio."""
        pref = self.carpeta_repo + "/"
        return {r[len(pref):]: sha for r, sha in self.gh.arbol(self.repo).items() if r.startswith(pref)}

    def guardar(self) -> str:
        self._asegurar_privado()
        resultado = self.caja.guardar()
        archivos = {}
        for p in sorted(self.paso.rglob("*")):
            rel = p.relative_to(self.paso).as_posix() if p.is_file() else ""
            if rel and (rel == "caja.json" or rel.endswith(".caja")):      # solo archivos de la caja (cifrados)
                archivos[f"{self.carpeta_repo}/{rel}"] = p.read_bytes()
        remotos = {f"{self.carpeta_repo}/{r}" for r in self._remotos()}
        sobran = sorted(remotos - set(archivos))                          # objetos que la caja ya no usa
        r = self.gh.subir_arbol(self.repo, archivos, "Actualizar caja cifrada de Mi IA", borrar=sobran)
        return resultado.a_texto() + f"\nSubí {r['cambiados']} archivo(s) cifrado(s) a {self.repo} (privado) en un commit."

    def restaurar(self, sobrescribir: bool = False) -> str:
        self._asegurar_privado()
        remotos = self._remotos()
        if "caja.json" not in remotos:
            raise ErrorGitHub(f"{self.repo} todavía no tiene una caja. Guárdala primero con /nube guardar.")
        for rel, sha in remotos.items():
            destino = self.paso / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(self.gh.leer_blob(self.repo, sha))
        return self.caja.restaurar(sobrescribir=sobrescribir).a_texto()

    def estado(self) -> str:
        r = self.gh.repo(self.repo)
        if r is None:
            return f"{self.repo} no existe todavía (se crea privado al guardar por primera vez)."
        return (f"{self.repo}: {'privado' if r.get('private') else 'PÚBLICO (¡no se usa para datos!)'}, "
                f"{len(self._remotos())} archivos cifrados.")
