"""Servicios externos (GitHub, Gmail, Google Drive, Canva) con la regla: lo que sale de la PC,
primero se muestra y se pregunta.

- GitHub: con la herramienta oficial `gh` (el usuario inicia sesión una vez con `gh auth login`
  en su terminal; Mi IA nunca ve contraseñas ni tokens).
- Gmail: primero BORRADOR; enviar solo con confirmación explícita mostrando destinatario, asunto
  y cuerpo. Permiso mínimo: gmail.compose.
- Drive: solo archivos que Mi IA sube (permiso drive.file, no ve el resto de tu Drive).
- Canva: no hay conexión directa gratuita desde un script local; se exporta PNG/PDF listo para
  subir a Canva (o se usa la integración oficial de Canva si el usuario registra una).
Requisitos Google: crear un proyecto en Google Cloud Console, activar Gmail API y Drive API,
crear credenciales "App de escritorio" y guardar credentials.json en la carpeta de datos de Mi IA.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable

from ..nucleo.permisos import Politica, Riesgo, Solicitud
from ..nucleo.privacidad import detectar

ALCANCES = ["https://www.googleapis.com/auth/gmail.compose", "https://www.googleapis.com/auth/drive.file"]


def revisar_envio(texto: str) -> list[str]:
    """Datos que nunca deberían salir en un correo o publicación sin que el usuario lo sepa."""
    tipos = sorted({h.tipo for h in detectar(texto) if h.tipo in ("tarjeta", "curp", "rfc", "contrasena", "clave_api")})
    return [f"El contenido incluye {t}" for t in tipos]


class GitHub:
    def __init__(self, politica: Politica, comandos):
        self.politica = politica
        self.comandos = comandos

    def disponible(self) -> bool:
        return shutil.which("gh") is not None

    def sesion(self, cwd: str | Path = ".") -> tuple[bool, str]:
        if not self.disponible():
            return False, "Falta GitHub CLI: winget install -e --id GitHub.cli"
        r = self.comandos.ejecutar("gh auth status", cwd=cwd, segundos=30)
        texto = (r.salida + r.error).strip()
        if r.ok:
            return True, "Sesión de GitHub activa."
        return False, "No has iniciado sesión. Abre una terminal y escribe: gh auth login (tú escribes tus datos, no yo)."

    def crear_repo(self, carpeta: str | Path, nombre: str, privado: bool = True, descripcion: str = "") -> dict:
        vista = (f"Crear el repositorio {'PRIVADO' if privado else 'PÚBLICO'} '{nombre}' en tu cuenta de GitHub "
                 f"con el contenido de {carpeta} y subirlo.")
        d = self.politica.decidir(Solicitud("crear repositorio en GitHub", vista, Riesgo.EXTERNO, str(carpeta)))
        if not d.permitido:
            return {"ok": False, "motivo": d.motivo}
        visibilidad = "--private" if privado else "--public"
        cmd = ["gh", "repo", "create", nombre, visibilidad, "--source", str(carpeta), "--push"]
        if descripcion:
            cmd += ["--description", descripcion]
        r = self.comandos.ejecutar(cmd, cwd=carpeta, segundos=300)
        return {"ok": r.ok, "salida": r.resumen(800)}

    def subir_cambios(self, carpeta: str | Path, mensaje: str) -> dict:
        estado = self.comandos.ejecutar("git status --short", cwd=carpeta, segundos=30)
        if not estado.salida.strip():
            return {"ok": True, "motivo": "No hay cambios que subir."}
        secretos = revisar_envio(self.comandos.ejecutar("git diff", cwd=carpeta, segundos=60).salida)
        if secretos:
            return {"ok": False, "motivo": "No subo: " + "; ".join(secretos) + ". Quita esos datos primero."}
        vista = f"Subir a GitHub estos cambios con el mensaje «{mensaje}»:\n{estado.salida[:1500]}"
        d = self.politica.decidir(Solicitud("git push", vista, Riesgo.EXTERNO, str(carpeta)))
        if not d.permitido:
            return {"ok": False, "motivo": d.motivo}
        for cmd in (["git", "add", "-A"], ["git", "commit", "-m", mensaje], ["git", "push"]):
            r = self.comandos.ejecutar(cmd, cwd=carpeta, segundos=300)
            if not r.ok:
                return {"ok": False, "motivo": f"Falló {' '.join(cmd)}: {r.resumen(600)}"}
        return {"ok": True, "motivo": "Cambios subidos."}


def credenciales_google(carpeta_datos: str | Path, abrir_navegador: bool = True):
    """Inicio de sesión de Google en el navegador del usuario; el token queda solo en su PC."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    carpeta = Path(carpeta_datos)
    secreto, token = carpeta / "credentials.json", carpeta / "google_token.json"
    creds = Credentials.from_authorized_user_file(str(token), ALCANCES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not secreto.exists():
            raise FileNotFoundError(f"Falta {secreto}. Créalo en Google Cloud Console (credenciales de App de escritorio).")
        creds = InstalledAppFlow.from_client_secrets_file(str(secreto), ALCANCES).run_local_server(port=0, open_browser=abrir_navegador)
    token.write_text(creds.to_json(), encoding="utf-8")
    try:
        os.chmod(token, 0o600)
    except OSError:
        pass
    return creds


class Gmail:
    def __init__(self, politica: Politica, servicio_fabrica: Callable[[], Any]):
        self.politica = politica
        self._fabrica = servicio_fabrica
        self._servicio = None

    @property
    def servicio(self):
        if self._servicio is None:
            self._servicio = self._fabrica()
        return self._servicio

    @staticmethod
    def mensaje(para: str, asunto: str, cuerpo: str, adjuntos: list[str | Path] = ()) -> dict:
        m = EmailMessage()
        m["To"], m["Subject"] = para, asunto
        m.set_content(cuerpo)
        for a in adjuntos:
            p = Path(a)
            m.add_attachment(p.read_bytes(), maintype="application", subtype="octet-stream", filename=p.name)
        return {"raw": base64.urlsafe_b64encode(m.as_bytes()).decode("ascii")}

    def borrador(self, para: str, asunto: str, cuerpo: str, adjuntos: list[str | Path] = ()) -> dict:
        problemas = revisar_envio(asunto + "\n" + cuerpo)
        vista = f"Crear BORRADOR en tu Gmail (no se envía):\nPara: {para}\nAsunto: {asunto}\n\n{cuerpo[:1500]}"
        if problemas:
            vista += "\n⚠ " + "; ".join(problemas)
        d = self.politica.decidir(Solicitud("crear borrador de correo", vista, Riesgo.EXTERNO))
        if not d.permitido:
            return {"ok": False, "motivo": d.motivo}
        r = self.servicio.users().drafts().create(userId="me", body={"message": self.mensaje(para, asunto, cuerpo, adjuntos)}).execute()
        return {"ok": True, "id": r["id"], "motivo": "Borrador creado. Revísalo en Gmail o pídeme enviarlo."}

    def enviar_borrador(self, id_borrador: str, resumen: str) -> dict:
        d = self.politica.decidir(Solicitud("ENVIAR correo", f"Enviar ahora el borrador {id_borrador}:\n{resumen}", Riesgo.IRREVERSIBLE))
        if not d.permitido:
            return {"ok": False, "motivo": d.motivo}
        r = self.servicio.users().drafts().send(userId="me", body={"id": id_borrador}).execute()
        return {"ok": True, "id": r.get("id"), "motivo": "Correo enviado."}


class Drive:
    def __init__(self, politica: Politica, servicio_fabrica: Callable[[], Any]):
        self.politica = politica
        self._fabrica = servicio_fabrica

    def subir(self, ruta: str | Path, carpeta_id: str = "") -> dict:
        p = Path(ruta)
        d = self.politica.decidir(Solicitud("subir a Google Drive", f"Subir {p.name} ({p.stat().st_size / 1e6:.1f} MB) a tu Drive",
                                            Riesgo.EXTERNO, str(p)))
        if not d.permitido:
            return {"ok": False, "motivo": d.motivo}
        from googleapiclient.http import MediaFileUpload
        meta = {"name": p.name} | ({"parents": [carpeta_id]} if carpeta_id else {})
        r = self._fabrica().files().create(body=meta, media_body=MediaFileUpload(str(p), resumable=True),
                                           fields="id,webViewLink").execute()
        return {"ok": True, "id": r["id"], "enlace": r.get("webViewLink", "")}


def para_canva(archivo: str | Path) -> str:
    p = Path(archivo)
    return (f"Listo para Canva: {p}\n1. Abre canva.com → Crear un diseño → Subidos → Subir archivos.\n"
            f"2. Elige {p.name}. Los PDF se importan como diseño editable; los PNG como imagen.\n"
            "Mi IA no inicia sesión en Canva por ti.")


def servicio_google(nombre: str, version: str, carpeta_datos: str | Path):
    from googleapiclient.discovery import build
    return build(nombre, version, credentials=credenciales_google(carpeta_datos), cache_discovery=False)
