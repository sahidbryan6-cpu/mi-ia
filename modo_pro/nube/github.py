"""Cliente mínimo de la API REST de GitHub (sin dependencias): repositorios, archivos y flujos de trabajo.

Solo lo que Mi IA necesita: saber quién es el usuario, crear sus dos repositorios (el público con el código y el
privado con los datos cifrados), leer y escribir archivos con la API de contenidos y lanzar el flujo de pruebas.

El acceso sale de la variable MI_IA_GITHUB_TOKEN o, si no existe, de la sesión de GitHub CLI («gh auth login»).
Con un token fino necesita **Contents: read and write** y **Administration: write** (solo para crear los
repositorios) sobre los dos repositorios. Nunca se imprime, nunca se escribe en archivos y nunca viaja a otro sitio
que no sea api.github.com.
"""
from __future__ import annotations

import base64
import json
import time
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from ..motor.nube import VARIABLE_TOKEN

URL_API = "https://api.github.com"


def sha_git(datos: bytes) -> str:
    """El SHA-1 que Git usa para un archivo (blob): sirve para saber si cambió sin descargarlo."""
    import hashlib
    return hashlib.sha1(b"blob %d\x00" % len(datos) + datos).hexdigest()


INTENTOS_RED = 4
TANDA_ARBOL = 100   # entradas por petición al armar el árbol del commit
ESPERA_RED = 2.0   # segundos; se multiplica por el número de intento


class ErrorGitHub(Exception):
    def __init__(self, mensaje: str, codigo: int = 0):
        super().__init__(mensaje)
        self.codigo = codigo


@dataclass
class Archivo:
    ruta: str
    contenido: bytes
    sha: str


def token_de_gh() -> str:
    """El token de la sesión de GitHub CLI («gh auth login»), si está instalada y con sesión. Solo se guarda en memoria.
    MI_IA_SIN_GH=1 lo apaga (las pruebas lo usan para no tocar la cuenta real)."""
    if os.environ.get("MI_IA_SIN_GH"):
        return ""
    import shutil
    import subprocess
    gh = shutil.which("gh")
    if not gh:
        return ""
    try:
        r = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


class GitHub:
    def __init__(self, token: str | None = None, url: str = URL_API, abrir: Callable[..., Any] = urllib.request.urlopen):
        # primero la variable MI_IA_GITHUB_TOKEN; si no hay, la sesión de «gh auth login»
        self._token = token if token is not None else (os.environ.get(VARIABLE_TOKEN, "") or token_de_gh())
        self.url = url.rstrip("/")
        self._abrir = abrir

    def configurado(self) -> bool:
        return bool(self._token)

    def _pedir(self, metodo: str, ruta: str, cuerpo: dict | None = None, aceptar_404: bool = False) -> Any:
        if not self._token:
            raise ErrorGitHub(f"No hay token de GitHub en la variable {VARIABLE_TOKEN}.")
        datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
        req = urllib.request.Request(self.url + ruta, data=datos, method=metodo, headers={
            "Accept": "application/vnd.github+json", "Authorization": f"Bearer {self._token}",
            "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json", "User-Agent": "mi-ia"})
        try:
            for intento in range(INTENTOS_RED):
                try:
                    with self._abrir(req, timeout=60) as r:
                        texto = r.read().decode("utf-8")
                        return json.loads(texto) if texto.strip() else {}
                except urllib.error.HTTPError:
                    raise
                except (urllib.error.URLError, TimeoutError, OSError):
                    # cortes de red sueltos (VPN, wifi): al subir cientos de archivos alguno falla; se reintenta
                    if intento == INTENTOS_RED - 1:
                        raise
                    time.sleep(ESPERA_RED * (intento + 1))
        except urllib.error.HTTPError as e:
            if e.code == 404 and aceptar_404:
                return None
            detalle = e.read().decode("utf-8", "replace")[:300]
            mensajes = {401: "GitHub rechazó el token (¿venció?).",
                        403: "Al token le falta un permiso para esto (revisa Contents y Administration).",
                        404: "No existe (o el token no tiene acceso a ese repositorio).",
                        409: "Conflicto: el archivo cambió en GitHub mientras tanto; vuelve a intentarlo.",
                        422: "GitHub no aceptó los datos"}
            raise ErrorGitHub(f"{mensajes.get(e.code, 'GitHub respondió ' + str(e.code))} ({detalle[:120]})", e.code) from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErrorGitHub(f"No hay conexión con GitHub ({e}).") from e

    # ------------------------------------------------------------------ cuenta y repositorios
    def usuario(self) -> str:
        return str(self._pedir("GET", "/user").get("login", ""))

    def repo(self, nombre_completo: str) -> dict | None:
        return self._pedir("GET", f"/repos/{nombre_completo}", aceptar_404=True)

    def crear_repo(self, nombre: str, privado: bool, descripcion: str = "") -> dict:
        return self._pedir("POST", "/user/repos", {"name": nombre, "private": privado, "description": descripcion,
                                                   "auto_init": True, "has_issues": not privado, "has_wiki": False})

    def asegurar_repo(self, nombre_completo: str, privado: bool, descripcion: str = "") -> dict:
        """Crea el repositorio si no existe y comprueba que su visibilidad sea la esperada."""
        r = self.repo(nombre_completo)
        if r is None:
            r = self.crear_repo(nombre_completo.split("/")[-1], privado, descripcion)
        if bool(r.get("private")) != privado:
            raise ErrorGitHub(f"{nombre_completo} es {'privado' if r.get('private') else 'PÚBLICO'} y se esperaba "
                              f"{'privado' if privado else 'público'}. No guardo nada ahí hasta que lo corrijas.")
        return r

    # ------------------------------------------------------------------ archivos
    def leer(self, repo: str, ruta: str, rama: str = "") -> Archivo | None:
        q = f"?ref={urllib.parse.quote(rama)}" if rama else ""
        d = self._pedir("GET", f"/repos/{repo}/contents/{urllib.parse.quote(ruta)}{q}", aceptar_404=True)
        if d is None or isinstance(d, list):
            return None
        return Archivo(ruta, base64.b64decode(d.get("content", "")), d.get("sha", ""))

    def listar(self, repo: str, ruta: str = "") -> list[dict]:
        d = self._pedir("GET", f"/repos/{repo}/contents/{urllib.parse.quote(ruta)}", aceptar_404=True)
        return d if isinstance(d, list) else []

    def escribir(self, repo: str, ruta: str, contenido: bytes, mensaje: str, sha: str | None = None) -> str:
        if sha is None:
            actual = self.leer(repo, ruta)
            if actual is not None and actual.contenido == contenido:
                return actual.sha            # sin cambios: no se hace commit
            sha = actual.sha if actual else None
        cuerpo: dict[str, Any] = {"message": mensaje, "content": base64.b64encode(contenido).decode("ascii")}
        if sha:
            cuerpo["sha"] = sha
        d = self._pedir("PUT", f"/repos/{repo}/contents/{urllib.parse.quote(ruta)}", cuerpo)
        return str((d.get("content") or {}).get("sha", ""))

    def borrar(self, repo: str, ruta: str, mensaje: str) -> bool:
        actual = self.leer(repo, ruta)
        if actual is None:
            return False
        self._pedir("DELETE", f"/repos/{repo}/contents/{urllib.parse.quote(ruta)}", {"message": mensaje, "sha": actual.sha})
        return True

    # ------------------------------------------------------------------ árbol completo en un solo commit
    def rama_principal(self, repo: str) -> str:
        r = self.repo(repo) or {}
        return str(r.get("default_branch") or "main")

    def arbol(self, repo: str, rama: str = "") -> dict[str, str]:
        """ruta → sha del blob, de todo el repositorio (rama principal)."""
        rama = rama or self.rama_principal(repo)
        ref = self._pedir("GET", f"/repos/{repo}/git/ref/heads/{rama}", aceptar_404=True)
        if not ref:
            return {}
        commit = self._pedir("GET", f"/repos/{repo}/git/commits/{ref['object']['sha']}")
        t = self._pedir("GET", f"/repos/{repo}/git/trees/{commit['tree']['sha']}?recursive=1")
        return {e["path"]: e["sha"] for e in t.get("tree", []) if e.get("type") == "blob"}

    def leer_blob(self, repo: str, sha: str) -> bytes:
        d = self._pedir("GET", f"/repos/{repo}/git/blobs/{sha}")
        return base64.b64decode(d.get("content", "")) if d.get("encoding", "base64") == "base64" else str(d.get("content", "")).encode()

    def subir_arbol(self, repo: str, archivos: dict[str, bytes], mensaje: str, borrar: list[str] | None = None,
                    rama: str = "") -> dict:
        """Sube muchos archivos en UN commit (API de Git Data). Solo manda los que cambiaron. Devuelve un resumen."""
        rama = rama or self.rama_principal(repo)
        try:
            ref = self._pedir("GET", f"/repos/{repo}/git/ref/heads/{rama}")
        except ErrorGitHub as e:
            if e.codigo != 409 or "empty" not in str(e).lower():
                raise
            # repositorio recién creado y vacío: la API de Git Data no funciona hasta que exista un primer commit
            primero = archivos.get("README.md") or "# Mi IA\n".encode("utf-8")
            self._pedir("PUT", f"/repos/{repo}/contents/README.md",
                        {"message": "Primer commit", "content": base64.b64encode(primero).decode("ascii"), "branch": rama})
            ref = self._pedir("GET", f"/repos/{repo}/git/ref/heads/{rama}")
        padre = ref["object"]["sha"]
        base = self._pedir("GET", f"/repos/{repo}/git/commits/{padre}")["tree"]["sha"]
        actuales = {e["path"]: e["sha"] for e in self._pedir("GET", f"/repos/{repo}/git/trees/{base}?recursive=1").get("tree", [])
                    if e.get("type") == "blob"}
        entradas = []
        for ruta, datos in sorted(archivos.items()):
            if actuales.get(ruta) == sha_git(datos):
                continue
            blob = self._pedir("POST", f"/repos/{repo}/git/blobs", {"content": base64.b64encode(datos).decode("ascii"), "encoding": "base64"})
            entradas.append({"path": ruta, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        for ruta in borrar or []:
            if ruta in actuales:
                entradas.append({"path": ruta, "mode": "100644", "type": "blob", "sha": None})
        if not entradas:
            return {"commit": padre, "cambiados": 0, "sin_cambios": len(archivos)}
        try:
            arbol = self._armar_arbol(repo, base, entradas)
            omitidos: list[str] = []
        except ErrorGitHub as e:
            # un token sin el permiso «workflow» no puede tocar .github/workflows (GitHub responde 404): se sube lo demás
            omitidos = [x["path"] for x in entradas if x["path"].startswith(".github/workflows/")]
            if e.codigo != 404 or not omitidos:
                raise
            entradas = [x for x in entradas if x["path"] not in omitidos]
            if not entradas:
                return {"commit": padre, "cambiados": 0, "sin_cambios": len(archivos), "omitidos": omitidos}
            arbol = self._armar_arbol(repo, base, entradas)
        commit = self._pedir("POST", f"/repos/{repo}/git/commits", {"message": mensaje, "tree": arbol["sha"], "parents": [padre]})
        self._pedir("PATCH", f"/repos/{repo}/git/refs/heads/{rama}", {"sha": commit["sha"]})
        r = {"commit": commit["sha"], "cambiados": len(entradas), "sin_cambios": len(archivos) - len(entradas) - len(omitidos)}
        if omitidos:
            r["omitidos"] = omitidos
        return r

    def _armar_arbol(self, repo: str, base: str, entradas: list[dict]) -> dict:
        """Por tandas: así un fallo no obliga a mandar todo de nuevo y la petición no crece sin límite."""
        arbol = {"sha": base}
        for i in range(0, len(entradas), TANDA_ARBOL):
            arbol = self._pedir("POST", f"/repos/{repo}/git/trees", {"base_tree": arbol["sha"], "tree": entradas[i:i + TANDA_ARBOL]})
        return arbol

    # ------------------------------------------------------------------ flujos de trabajo
    def lanzar_flujo(self, repo: str, archivo: str, rama: str = "main", entradas: dict | None = None) -> None:
        self._pedir("POST", f"/repos/{repo}/actions/workflows/{archivo}/dispatches", {"ref": rama, "inputs": entradas or {}})

    def ultimas_ejecuciones(self, repo: str, archivo: str, n: int = 5) -> list[dict]:
        d = self._pedir("GET", f"/repos/{repo}/actions/workflows/{archivo}/runs?per_page={n}", aceptar_404=True) or {}
        return [{"estado": r.get("status"), "resultado": r.get("conclusion"), "fecha": r.get("created_at"), "url": r.get("html_url")}
                for r in d.get("workflow_runs", [])]
