"""Conexión con los modelos locales de Ollama (o con un cliente falso para las pruebas).

Puntos clave para modelos pequeños (7B) en CPU:
- Pedir JSON con un esquema (`format`), validarlo aquí y, si falla, reintentar diciendo el error.
- Mensajes cortos: cada llamada en CPU tarda decenas de segundos.
- Un solo modelo cargado a la vez cuando la RAM es poca (keep_alive corto).
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable


class ErrorLLM(RuntimeError):
    pass


def _post(url: str, cuerpo: dict, tiempo: float) -> dict:
    datos = json.dumps(cuerpo).encode("utf-8")
    req = urllib.request.Request(url, data=datos, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=tiempo) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", "replace")[:300]
        raise ErrorLLM(f"Ollama respondió {e.code}: {detalle}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ErrorLLM(f"No pude hablar con Ollama ({e}). ¿Está abierto? Prueba: ollama serve") from e


@dataclass
class ClienteOllama:
    url: str = "http://127.0.0.1:11434"
    segundos: float = 600.0
    keep_alive: str = "5m"
    llamadas: int = 0

    def disponible(self) -> bool:
        try:
            with urllib.request.urlopen(self.url + "/api/tags", timeout=5) as r:
                return r.status == 200
        except Exception:
            return False

    def modelos(self) -> list[str]:
        try:
            with urllib.request.urlopen(self.url + "/api/tags", timeout=10) as r:
                return [m["name"] for m in json.loads(r.read()).get("models", [])]
        except Exception:
            return []

    def chat(self, modelo: str, mensajes: list[dict], formato: Any = None, temperatura: float = 0.2,
             num_ctx: int = 8192, imagenes: list[bytes] | None = None) -> str:
        mensajes = [dict(m) for m in mensajes]
        if imagenes:
            mensajes[-1]["images"] = [base64.b64encode(b).decode("ascii") for b in imagenes]
        cuerpo = {"model": modelo, "messages": mensajes, "stream": False, "keep_alive": self.keep_alive,
                  "options": {"temperature": temperatura, "num_ctx": num_ctx}}
        if formato is not None:
            cuerpo["format"] = formato
        self.llamadas += 1
        r = _post(self.url + "/api/chat", cuerpo, self.segundos)
        return r.get("message", {}).get("content", "")


@dataclass
class ClienteFalso:
    """Devuelve respuestas preparadas, en orden, o las calcula con una función (para pruebas)."""
    respuestas: list[Any] | Callable[[str, list[dict]], Any] = field(default_factory=list)
    registro: list[dict] = field(default_factory=list)
    llamadas: int = 0
    modelos_instalados: list[str] = field(default_factory=lambda: ["qwen2.5:7b"])

    def disponible(self) -> bool:
        return True

    def modelos(self) -> list[str]:
        return list(self.modelos_instalados)

    def chat(self, modelo: str, mensajes: list[dict], formato: Any = None, temperatura: float = 0.2,
             num_ctx: int = 8192, imagenes: list[bytes] | None = None) -> str:
        self.llamadas += 1
        self.registro.append({"modelo": modelo, "mensajes": mensajes, "formato": formato, "imagenes": bool(imagenes)})
        if callable(self.respuestas):
            r = self.respuestas(modelo, mensajes)
        else:
            if not self.respuestas:
                raise ErrorLLM("ClienteFalso: no quedan respuestas preparadas")
            r = self.respuestas.pop(0)
        return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)


def extraer_json(texto: str) -> Any:
    """Saca el primer objeto o lista JSON de un texto (tolera ```json y texto alrededor)."""
    t = texto.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    for abre, cierra in (("{", "}"), ("[", "]")):
        inicio = t.find(abre)
        while inicio != -1:
            nivel, en_cadena, escape = 0, False, False
            for i in range(inicio, len(t)):
                c = t[i]
                if en_cadena:
                    if escape:
                        escape = False
                    elif c == "\\":
                        escape = True
                    elif c == '"':
                        en_cadena = False
                elif c == '"':
                    en_cadena = True
                elif c == abre:
                    nivel += 1
                elif c == cierra:
                    nivel -= 1
                    if nivel == 0:
                        try:
                            return json.loads(t[inicio:i + 1])
                        except json.JSONDecodeError:
                            break
            inicio = t.find(abre, inicio + 1)
    raise ValueError("No encontré JSON válido en la respuesta del modelo")


_TIPOS = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool}


def validar_esquema(dato: Any, esquema: dict, ruta: str = "$") -> list[str]:
    """Validador mínimo de JSON Schema (type, properties, required, items, enum, minItems, maxItems,
    minLength, maxLength). Suficiente para los formatos de este paquete, sin dependencias."""
    errores: list[str] = []
    tipo = esquema.get("type")
    if tipo:
        tipos = tipo if isinstance(tipo, list) else [tipo]
        esperado = tuple(t for n in tipos for t in (_TIPOS[n] if isinstance(_TIPOS[n], tuple) else (_TIPOS[n],)))
        if isinstance(dato, bool) and "boolean" not in tipos:
            return [f"{ruta}: se esperaba {tipo}, llegó booleano"]
        if not isinstance(dato, esperado):
            return [f"{ruta}: se esperaba {tipo}, llegó {type(dato).__name__}"]
    if "enum" in esquema and dato not in esquema["enum"]:
        errores.append(f"{ruta}: '{dato}' no es uno de {esquema['enum']}")
    if isinstance(dato, str):
        if len(dato) < esquema.get("minLength", 0):
            errores.append(f"{ruta}: texto vacío o muy corto")
        if "maxLength" in esquema and len(dato) > esquema["maxLength"]:
            errores.append(f"{ruta}: texto demasiado largo")
    if isinstance(dato, dict):
        for req in esquema.get("required", []):
            if req not in dato:
                errores.append(f"{ruta}: falta '{req}'")
        for k, sub in esquema.get("properties", {}).items():
            if k in dato:
                errores += validar_esquema(dato[k], sub, f"{ruta}.{k}")
    if isinstance(dato, list):
        if len(dato) < esquema.get("minItems", 0):
            errores.append(f"{ruta}: se necesitan al menos {esquema['minItems']} elementos")
        if "maxItems" in esquema and len(dato) > esquema["maxItems"]:
            errores.append(f"{ruta}: más de {esquema['maxItems']} elementos")
        if "items" in esquema:
            for i, x in enumerate(dato):
                errores += validar_esquema(x, esquema["items"], f"{ruta}[{i}]")
    return errores


def pedir_json(cliente, modelo: str, mensajes: list[dict], esquema: dict, intentos: int = 3,
               validar: Callable[[Any], list[str]] | None = None, temperatura: float = 0.2,
               num_ctx: int = 8192) -> Any:
    """Pide una respuesta JSON que cumpla `esquema`; si no cumple, reintenta explicando el error."""
    historial = list(mensajes)
    ultimo_error = ""
    for intento in range(intentos):
        texto = cliente.chat(modelo, historial, formato=esquema, temperatura=temperatura, num_ctx=num_ctx)
        try:
            dato = extraer_json(texto)
            errores = validar_esquema(dato, esquema) + (validar(dato) if validar else [])
        except ValueError as e:
            dato, errores = None, [str(e)]
        if not errores:
            return dato
        ultimo_error = "; ".join(errores[:6])
        historial = list(mensajes) + [
            {"role": "assistant", "content": texto[:2000]},
            {"role": "user", "content": f"Tu respuesta no es válida: {ultimo_error}. Responde SOLO con el JSON corregido."},
        ]
    raise ErrorLLM(f"El modelo no devolvió un JSON válido tras {intentos} intentos: {ultimo_error}")


@dataclass
class Modelos:
    """Elige el modelo de cada papel según lo que esté instalado."""
    cliente: Any
    general: str
    codigo: str = ""
    rapido: str = ""
    vision: str = ""
    _instalados: list[str] | None = None
    # Si se da, se revisa que el modelo quepa en la RAM libre; si no cabe se usa uno más chico de `respaldos`.
    # (En la PC del usuario, el 9B pide ~7.2 GB y con sus programas abiertos quedan ~5.5: cargarlo congela la laptop.)
    leer_ram: Callable[[], float | None] | None = None
    respaldos: tuple[str, ...] = ("qwen3.5:4b", "qwen3.5:2b", "qwen2.5:3b")

    def instalados(self) -> list[str]:
        if self._instalados is None:
            self._instalados = self.cliente.modelos()
        return self._instalados

    def _hay(self, nombre: str) -> bool:
        if not nombre:
            return False
        inst = self.instalados()
        return nombre in inst or (":" not in nombre and any(m.split(":")[0] == nombre for m in inst))

    def _cabe(self, nombre: str) -> bool:
        ram = self.leer_ram() if self.leer_ram else None
        if ram is None:
            return True
        from ..motor.enrutador import MARGEN_RAM_GB, RAM_MODELO
        m = re.search(r":(\d+(?:\.\d+)?b)", nombre.lower())
        return ram >= (RAM_MODELO.get(m.group(1), 6.0) if m else 6.0) + MARGEN_RAM_GB

    def para(self, papel: str) -> str:
        candidato = {"codigo": self.codigo, "rapido": self.rapido, "vision": self.vision}.get(papel, self.general)
        if papel == "vision":
            return candidato if self._hay(candidato) else ""
        elegido = candidato if self._hay(candidato) else self.general
        if self._cabe(elegido):
            return elegido
        for alterno in (*self.respaldos, self.rapido):
            if alterno and alterno != elegido and self._hay(alterno) and self._cabe(alterno):
                return alterno
        from ..motor.enrutador import RAM_MODELO
        def tamano(n: str) -> float:
            m = re.search(r":(\d+(?:\.\d+)?b)", n.lower())
            return RAM_MODELO.get(m.group(1), 6.0) if m else 6.0
        hay = [n for n in (elegido, *self.respaldos, self.rapido) if n and self._hay(n)]
        return min(hay, key=tamano) if hay else elegido   # nada cabe holgado: el más chico, para no congelar la PC


def medir(fn: Callable[[], Any]) -> tuple[Any, float]:
    inicio = time.monotonic()
    r = fn()
    return r, time.monotonic() - inicio
