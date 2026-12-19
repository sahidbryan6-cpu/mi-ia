"""Modelos grandes en la nube, gratis con límite: GitHub Models.

Para qué: cuando una tarea es difícil (razonar mucho, revisar un texto importante, un error de código que
Qwen no resuelve), Mi IA puede consultar un modelo grande. Con una cuenta gratis hay un tope diario por
modelo y cada petición admite pocos tokens, así que se usa poco y bien.

Reglas que este módulo hace cumplir:
1. Nada personal sale de la PC: antes de enviar se pasa por el filtro de privacidad. Si el texto trae una
   contraseña, clave de API, tarjeta, CURP o RFC, NO se envía (no basta con taparlo: el resto del texto
   podría revelar de qué se trata).
2. El token lo crea el usuario en su cuenta (permiso "models: read") y lo guarda como variable de entorno
   MI_IA_GITHUB_TOKEN. Nunca se pide en el chat ni se escribe en archivos de Mi IA.
3. Se cuentan las peticiones del día por modelo; al llegar al tope (o si GitHub responde 429), Mi IA
   regresa a Qwen y lo dice.
4. Cada respuesta dice de dónde vino ("nube: openai/gpt-4.1").
"""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..nucleo.privacidad import PROHIBIDOS_EN_MEMORIA, detectar, para_enviar_fuera
from .ollama import ErrorMotor, Metricas, Respuesta

URL_GITHUB_MODELS = "https://models.github.ai/inference/chat/completions"
VARIABLE_TOKEN = "MI_IA_GITHUB_TOKEN"


class ErrorNube(ErrorMotor):
    pass


class ErrorPrivacidad(ErrorNube):
    """El texto trae datos que nunca deben salir de la PC."""


class ErrorCuota(ErrorNube):
    """Se acabó el tope del día (propio o el que GitHub avisó con 429)."""


@dataclass
class CuotaDiaria:
    """Cuenta cuántas peticiones se hicieron hoy a cada modelo de la nube. Se guarda en un JSON pequeño."""
    archivo: Path
    limites: dict[str, int] = field(default_factory=dict)
    limite_por_defecto: int = 40   # un poco menos que el tope real de los modelos grandes, para dejar margen
    hoy: Callable[[], str] = lambda: dt.date.today().isoformat()

    def _leer(self) -> dict:
        try:
            d = json.loads(Path(self.archivo).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            d = {}
        if d.get("fecha") != self.hoy():
            d = {"fecha": self.hoy(), "usadas": {}, "bloqueados": []}
        return d

    def _guardar(self, d: dict) -> None:
        Path(self.archivo).parent.mkdir(parents=True, exist_ok=True)
        Path(self.archivo).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def limite(self, modelo: str) -> int:
        return self.limites.get(modelo, self.limite_por_defecto)

    def restantes(self, modelo: str) -> int:
        d = self._leer()
        if modelo in d.get("bloqueados", []):
            return 0
        return max(0, self.limite(modelo) - int(d["usadas"].get(modelo, 0)))

    def registrar(self, modelo: str) -> None:
        d = self._leer()
        d["usadas"][modelo] = int(d["usadas"].get(modelo, 0)) + 1
        self._guardar(d)

    def bloquear_hoy(self, modelo: str) -> None:
        """GitHub respondió 429: no se insiste hasta mañana."""
        d = self._leer()
        d.setdefault("bloqueados", []).append(modelo)
        self._guardar(d)


def revisar_privacidad(texto: str) -> tuple[str, list[str]]:
    """Devuelve (texto que puede salir, tipos encontrados). Lanza ErrorPrivacidad si hay algo que nunca sale."""
    tipos = sorted({h.tipo for h in detectar(texto)})
    graves = [t for t in tipos if t in PROHIBIDOS_EN_MEMORIA]
    if graves:
        raise ErrorPrivacidad("No mando esto a la nube porque trae " + ", ".join(graves).replace("contrasena", "una contraseña")
                              + ".")
    return para_enviar_fuera(texto), tipos


def estimar_tokens(texto: str) -> int:
    """Aproximación para español: unos 3.5 caracteres por token. Suficiente para no pasarse del tope."""
    return int(len(texto) / 3.5) + 1


def recortar_para_nube(mensajes: list[dict], maximo: int) -> list[dict]:
    """Deja el mensaje de sistema y los mensajes más recientes que quepan en `maximo` tokens."""
    sistema = [m for m in mensajes if m.get("role") == "system"][:1]
    resto = [m for m in mensajes if m.get("role") != "system"]
    usados = sum(estimar_tokens(m.get("content", "")) for m in sistema)
    elegidos: list[dict] = []
    for m in reversed(resto):
        t = estimar_tokens(m.get("content", ""))
        if elegidos and usados + t > maximo:
            break
        if not elegidos and usados + t > maximo:   # el último mensaje solo, recortado por el principio
            m = dict(m, content="…" + m.get("content", "")[-int((maximo - usados) * 3.5):])
            t = maximo - usados
        elegidos.append(m)
        usados += t
    return sistema + list(reversed(elegidos))


class ClienteGitHubModels:
    """Consultas sueltas a la nube para lo difícil. Con `proveedor` (nube/proveedores.py) habla con ese proveedor;
    sin él, con GitHub Models (retirado el 30 de julio de 2026)."""

    def __init__(self, cuota: CuotaDiaria, token: str | None = None, url: str = "",
                 max_tokens_entrada: int = 7000, segundos: float = 120.0,
                 abrir: Callable[..., Any] = urllib.request.urlopen, proveedor=None):
        self.cuota = cuota
        self.proveedor = proveedor
        variable = proveedor.variable if proveedor else VARIABLE_TOKEN
        self._token = token if token is not None else os.environ.get(variable, "")
        self.url = url or (proveedor.base + proveedor.ruta_chat if proveedor else URL_GITHUB_MODELS)
        self.max_tokens_entrada = max_tokens_entrada
        self.segundos = segundos
        self._abrir = abrir
        self.llamadas = 0

    def configurado(self) -> bool:
        return bool(self._token)

    def preparar(self, mensajes: list[dict]) -> tuple[list[dict], list[str]]:
        limpios, avisos = [], set()
        for m in mensajes:
            texto, tipos = revisar_privacidad(str(m.get("content", "")))
            avisos.update(tipos)
            limpios.append({"role": m.get("role", "user"), "content": texto})
        return recortar_para_nube(limpios, self.max_tokens_entrada), sorted(avisos)

    def conversar(self, modelo: str, mensajes: list[dict], temperatura: float = 0.3, max_tokens: int = 1500,
                  imagenes: list[bytes] | None = None) -> Respuesta:
        """`imagenes` (JPEG o PNG) se agregan al último mensaje del usuario, en el formato de partes de OpenAI. Solo las
        imágenes que el usuario aceptó mandar (por ejemplo, el render que pidió criticar)."""
        p = self.proveedor
        if not self.configurado():
            if p:
                raise ErrorNube(f"No hay llave de {p.titulo}. Si quieres usar la nube: {p.como_obtener_llave}")
            raise ErrorNube(f"No hay token de GitHub Models. Si quieres usar la nube, crea un token con permiso "
                            f"'models: read' en tu cuenta de GitHub y guárdalo en la variable {VARIABLE_TOKEN}.")
        if self.cuota.restantes(modelo) <= 0:
            raise ErrorCuota(f"Ya usé hoy todas las consultas a {modelo}. Sigo con el modelo de tu PC.")
        limpios, _ = self.preparar(mensajes)
        if imagenes:
            import base64
            ultimo = max(i for i, m in enumerate(limpios) if m["role"] == "user")
            partes = [{"type": "text", "text": limpios[ultimo]["content"]}]
            for img in imagenes:
                tipo = "png" if img[:8] == b"\x89PNG\r\n\x1a\n" else "jpeg"
                partes.append({"type": "image_url", "image_url": {"url": f"data:image/{tipo};base64,{base64.b64encode(img).decode()}"}})
            limpios[ultimo] = {"role": "user", "content": partes}
        cuerpo = {"model": modelo, "messages": limpios, "temperature": temperatura, "max_tokens": max_tokens}
        titulo = p.titulo if p else "GitHub Models"
        cabeceras = dict(p.cabeceras) if p else {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        req = urllib.request.Request(self.url, data=json.dumps(cuerpo).encode("utf-8"), method="POST", headers={
            "Content-Type": "application/json", **cabeceras, "Authorization": f"Bearer {self._token}"})
        self.llamadas += 1
        try:
            with self._abrir(req, timeout=self.segundos) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code in (402, 429):
                self.cuota.bloquear_hoy(modelo)
                raise ErrorCuota(f"{titulo} dice que ya se alcanzó el límite de {modelo} por ahora. Sigo con el modelo de tu PC.") from e
            if e.code in (401, 403):
                raise ErrorNube("GitHub rechazó el token (¿venció o le falta el permiso 'models: read'?)." if not p
                                else f"{titulo} rechazó la llave (¿la borraste o venció?).") from e
            raise ErrorNube(f"{titulo} respondió {e.code}.") from e
        except ValueError as e:
            raise ErrorNube(f"{titulo} no devolvió una respuesta de modelo. Sigo con el modelo de tu PC.") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErrorNube(f"No hay conexión con {titulo} ({e}). Sigo con el modelo de tu PC.") from e
        self.cuota.registrar(modelo)
        try:
            texto = d["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise ErrorNube(f"{titulo} devolvió una respuesta que no entiendo.") from e
        uso = d.get("usage") or {}
        met = Metricas(tokens_entrada=int(uso.get("prompt_tokens") or 0), tokens_salida=int(uso.get("completion_tokens") or 0),
                       motivo_fin=str((d["choices"][0].get("finish_reason")) or "stop"))
        return Respuesta(texto=texto, metricas=met, modelo=f"nube: {modelo}")
