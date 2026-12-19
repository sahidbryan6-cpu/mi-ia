"""El repositorio PÚBLICO: el código de Mi IA, sus habilidades y su forma de trabajar.

Por qué público: así las pruebas automáticas (GitHub Actions con runners estándar) son gratis y sin límite, y el
código queda respaldado y versionado. Lo que se ve ahí lo puede ver cualquier persona, así que **nada personal
entra**: antes de subir cada archivo pasa por una guardia que lo rechaza si

- su ruta es de datos (memoria, conversaciones, caja, llave, config, métricas, .env, credenciales…),
- su contenido trae contraseñas, claves de API, tokens, tarjetas, CURP o RFC,
- su contenido trae los nombres, correos o teléfonos que el usuario declaró privados,
- es demasiado grande (más de 1 MB) o es binario sin estar en la lista de permitidos.

La guardia no tiene excepciones: si un archivo no pasa, no se sube y se dice cuál y por qué.

Los archivos que vienen tal cual en la entrega de Mi IA (su huella coincide con MANIFIESTO.json) se conocen y se
suben sin revisar su contenido (el código de Mi IA habla de contraseñas en sus reglas y sus pruebas usan datos
falsos). **Todo archivo nuevo o modificado** se revisa completo, porque ahí es donde podría colarse algo tuyo.
Todo se sube en un solo commit.

Además, `actualizar_habilidades` descarga del repositorio las habilidades: así "la forma de trabajar" vive en GitHub
y cualquier PC con el cascarón la recibe igual.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..nucleo.privacidad import detectar
from .github import ErrorGitHub, GitHub

RUTAS_PROHIBIDAS = [".datos/*", "*/.datos/*", "datos_usuario/*", "conversaciones/*", "*/conversaciones/*",
                    "personal.json", "*/personal.json", "memoria*.sqlite", "*.caja", "caja.json", "llave.bin", "*.llave", "llave_*.bin",
                    "config.json", "*/config.json", "metricas.jsonl", "cuota*.json", "aprobados.jsonl", "*.env", ".env*",
                    "*credencial*", "*secret*", "CLAUDE.local.md", "*/CLAUDE.local.md", ".claude/settings.local.json",
                    "*/.claude/settings.local.json", "episodios.jsonl", "*/episodios.jsonl", "lecciones.json", "*/lecciones.json",
                    "pendientes.json", "*/pendientes.json", "trabajo.json", "*/trabajo.json", "*.pem", "*.key", "*.p12", "id_rsa*", "*.sqlite", "*.db",
                    "*.log", "*.log.*", "*/servidor.log"]     # registros: traen rutas, nombres y a veces pedidos del usuario
BINARIOS_PERMITIDOS = {".png", ".jpg", ".jpeg", ".ico", ".woff2", ".ttf", ".otf", ".gz", ".zip"}
TIPOS_GRAVES = {"contrasena", "clave_api", "tarjeta", "curp", "rfc", "token"}
MAXIMO_BYTES = 1_000_000


@dataclass
class Revision:
    subibles: list[str] = field(default_factory=list)
    rechazados: dict[str, str] = field(default_factory=dict)
    resumen: dict = field(default_factory=dict)

    def texto(self) -> str:
        t = f"{len(self.subibles)} archivos pasan la guardia."
        if self.resumen:
            t += f" Subí {self.resumen.get('cambiados', 0)} que cambiaron en un solo commit ({self.resumen.get('sin_cambios', 0)} ya estaban iguales)."
        if self.resumen.get("omitidos"):
            t += (f" No pude subir {', '.join(self.resumen['omitidos'])}: tu sesión de GitHub no tiene el permiso «workflow»"
                  " (para darlo: gh auth refresh -s workflow).")
        if self.rechazados:
            t += f" {len(self.rechazados)} NO se suben:\n" + "\n".join(f"- {r}: {m}" for r, m in sorted(self.rechazados.items())[:30])
        return t


def motivo_rechazo(ruta: str, datos: bytes, privados: list[str]) -> str:
    rel = ruta.replace("\\", "/")
    if any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(Path(rel).name, p) for p in RUTAS_PROHIBIDAS):
        return "es un archivo de datos personales o de configuración"
    if len(datos) > MAXIMO_BYTES:
        return f"pesa {len(datos) / 1e6:.1f} MB (máximo 1 MB por archivo)"
    try:
        texto = datos.decode("utf-8")
    except UnicodeDecodeError:
        return "" if Path(rel).suffix.lower() in BINARIOS_PERMITIDOS else "es binario y no está en la lista de permitidos"
    if re.search(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,})", texto):
        return "trae un token de GitHub"
    graves = sorted({h.tipo for h in detectar(texto)} & TIPOS_GRAVES)
    if graves:
        return "trae " + ", ".join(graves).replace("contrasena", "una contraseña").replace("clave_api", "una clave de API")
    bajo = texto.lower()
    for p in privados:
        if p and len(p) >= 4 and p.lower() in bajo:
            return "trae un dato que marcaste como privado"
    return ""


def conocidos_de(carpeta: Path) -> dict[str, str]:
    """ruta → sha256 de los archivos de la entrega oficial (MANIFIESTO.json), si existe."""
    import json
    m = carpeta / "MANIFIESTO.json"
    try:
        archivos = dict(json.loads(m.read_text(encoding="utf-8")).get("archivos", {}))
    except (OSError, ValueError):
        return {}
    for rel, h in list(archivos.items()):          # la plantilla del repositorio va en la raíz al publicar
        if rel.startswith("plantilla_repo/"):
            archivos[rel[len("plantilla_repo/"):]] = h
    return archivos


def revisar_carpeta(carpeta: str | Path, privados: list[str], excluir: list[str] | None = None,
                    conocidos: dict[str, str] | None = None) -> tuple[Revision, dict[str, bytes]]:
    import hashlib
    carpeta = Path(carpeta)
    conocidos = conocidos if conocidos is not None else conocidos_de(carpeta)
    rev, contenido = Revision(), {}
    excluir = (excluir or []) + ["__pycache__/*", "*/__pycache__/*", "*.pyc", ".git/*", ".pytest_cache/*", "*/.pytest_cache/*",
                                 "MANIFIESTO.json"]   # solo huellas; publicar() lo agrega aparte
    for p in sorted(carpeta.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(carpeta).as_posix()
        if any(fnmatch.fnmatch(rel, e) for e in excluir):
            continue
        datos = p.read_bytes()
        # en Windows git puede dejar los archivos con CRLF; la huella conocida es la del archivo con LF
        if conocidos.get(rel) in (hashlib.sha256(datos).hexdigest(), hashlib.sha256(datos.replace(b"\r\n", b"\n")).hexdigest()) and not motivo_rechazo(rel, b"", []).startswith("es un archivo de datos"):
            rev.subibles.append(rel)           # archivo de la entrega oficial, sin cambios
            contenido[rel] = datos
            continue
        motivo = motivo_rechazo(rel, datos, privados)
        if motivo:
            rev.rechazados[rel] = motivo
        else:
            rev.subibles.append(rel)
            contenido[rel] = datos
    return rev, contenido


class RepoPublico:
    def __init__(self, gh: GitHub, repo: str, privados: list[str] | None = None):
        self.gh = gh
        self.repo = repo
        self.privados = [p for p in (privados or []) if p]

    def publicar(self, carpeta: str | Path, mensaje: str = "Actualizar Mi IA", excluir: list[str] | None = None,
                 al_avance=None) -> Revision:
        info = self.gh.asegurar_repo(self.repo, privado=False, descripcion="Mi IA: asistente personal (código, habilidades y forma de trabajar)")
        if info.get("private"):
            raise ErrorGitHub("El repositorio no es público.")
        carpeta = Path(carpeta)
        rev, contenido = revisar_carpeta(carpeta, self.privados, (excluir or []) + ["plantilla_repo/*"])
        plantilla = carpeta / "plantilla_repo"
        if plantilla.is_dir():                      # README, .gitignore, acciones y devcontainer van en la raíz
            conocidos = conocidos_de(carpeta)
            rev_p, cont_p = revisar_carpeta(plantilla, self.privados, conocidos={k[len("plantilla_repo/"):]: v for k, v in conocidos.items()
                                                                                if k.startswith("plantilla_repo/")})
            rev.subibles += rev_p.subibles
            rev.rechazados.update({f"plantilla_repo/{k}": v for k, v in rev_p.rechazados.items()})
            contenido.update(cont_p)
        if (carpeta / "MANIFIESTO.json").exists():
            contenido["MANIFIESTO.json"] = (carpeta / "MANIFIESTO.json").read_bytes()
        if contenido:
            # lo que la guardia rechaza no debe quedar público aunque se haya subido antes (p. ej. con reglas viejas)
            rev.resumen = self.gh.subir_arbol(self.repo, contenido, mensaje, borrar=sorted(rev.rechazados))
        return rev

    def actualizar_habilidades(self, destino: str | Path, carpeta_repo: str = "habilidades_es") -> list[str]:
        """Baja las habilidades del repositorio público a la PC (solo archivos de texto de cada habilidad)."""
        destino = Path(destino)
        bajadas = []
        for d in self.gh.listar(self.repo, carpeta_repo):
            if d.get("type") != "dir":
                continue
            for f in self.gh.listar(self.repo, f"{carpeta_repo}/{d['name']}"):
                if f.get("type") == "file" and f["name"].endswith((".md", ".txt", ".json")):
                    a = self.gh.leer(self.repo, f"{carpeta_repo}/{d['name']}/{f['name']}")
                    if a:
                        ruta = destino / d["name"] / f["name"]
                        ruta.parent.mkdir(parents=True, exist_ok=True)
                        ruta.write_bytes(a.contenido)
                        bajadas.append(f"{d['name']}/{f['name']}")
        return bajadas


def main(argv: list[str] | None = None) -> int:
    """Para la acción de GitHub que revisa cada push: python -m modo_pro.nube.repositorio <carpeta>."""
    import sys
    carpeta = Path((argv or sys.argv[1:] or ["."])[0])
    rev, _ = revisar_carpeta(carpeta, [], excluir=["plantilla_repo/*"])
    print(rev.texto())
    return 1 if rev.rechazados else 0


if __name__ == "__main__":
    raise SystemExit(main())
