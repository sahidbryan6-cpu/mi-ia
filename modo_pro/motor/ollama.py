"""Conexión completa con Ollama: la forma correcta de "entrelazar" Mi IA con Qwen.

Lo que este módulo hace y el cliente sencillo de nucleo/llm.py no:
- Streaming: el texto llega palabra por palabra (`al_texto`), así la página lo muestra mientras se escribe.
- Herramientas nativas: el modelo pide funciones (`tool_calls`) y el programa le regresa el resultado
  con un mensaje de rol "tool" y el campo "tool_name".
- Razonamiento (`think`): se enciende solo para tareas difíciles; en la plática normal se apaga para ir rápido.
- Capacidades (`/api/show`): antes de pedir visión o herramientas se pregunta si el modelo las tiene.
- Embeddings (`/api/embed`): vectores para la memoria personal y para elegir habilidades.
- Métricas: tokens por segundo, tokens reutilizados del caché y si la respuesta se cortó por longitud.

Todo con la biblioteca estándar (urllib), sin dependencias.
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from ..nucleo.llm import ErrorLLM


class ErrorMotor(ErrorLLM):
    """Ollama no respondió, respondió con error o la respuesta no se pudo leer."""


@dataclass
class Metricas:
    tokens_entrada: int = 0
    tokens_cacheados: int = 0
    tokens_salida: int = 0
    segundos_total: float = 0.0
    segundos_carga: float = 0.0
    segundos_generando: float = 0.0
    motivo_fin: str = ""

    @property
    def tokens_por_segundo(self) -> float:
        return round(self.tokens_salida / self.segundos_generando, 1) if self.segundos_generando > 0 else 0.0

    def a_texto(self) -> str:
        cache = f", {self.tokens_cacheados} del caché" if self.tokens_cacheados else ""
        return (f"{self.tokens_entrada} tokens de entrada{cache}, {self.tokens_salida} de salida, "
                f"{self.tokens_por_segundo} tokens/s, {self.segundos_total:.1f} s")


@dataclass
class LlamadaHerramienta:
    nombre: str
    argumentos: dict
    indice: int = 0
    id: str = ""                 # el que dio el proveedor de la nube (se le devuelve igual)
    extra: dict | None = None    # p. ej. la firma de pensamiento de Gemini 3: sin ella rechaza la siguiente vuelta

    def a_mensaje(self) -> dict:
        m = {"type": "function", "function": {"index": self.indice, "name": self.nombre, "arguments": self.argumentos}}
        if self.id:
            m["id"] = self.id
        if self.extra:
            m["extra_content"] = self.extra
        return m


@dataclass
class Respuesta:
    texto: str = ""
    pensamiento: str = ""
    llamadas: list[LlamadaHerramienta] = field(default_factory=list)
    metricas: Metricas = field(default_factory=Metricas)
    modelo: str = ""
    cancelada: bool = False

    @property
    def cortada(self) -> bool:
        """El modelo llegó al límite de longitud: la respuesta quedó incompleta."""
        return self.metricas.motivo_fin == "length"

    def mensaje_asistente(self) -> dict:
        """El mensaje que se agrega al historial. Ollama pide regresar juntos pensamiento, texto y llamadas."""
        m: dict[str, Any] = {"role": "assistant", "content": self.texto}
        if self.pensamiento:
            m["thinking"] = self.pensamiento
        if self.llamadas:
            m["tool_calls"] = [c.a_mensaje() for c in self.llamadas]
        return m


@dataclass
class Capacidades:
    herramientas: bool = False
    pensar: bool = False
    vision: bool = False
    embeddings: bool = False
    contexto_max: int = 0
    familia: str = ""
    parametros: str = ""
    cuantizacion: str = ""
    conocidas: bool = False  # False: Ollama no dijo nada y se supone lo mínimo

    @classmethod
    def desde_show(cls, d: dict) -> "Capacidades":
        caps = set(d.get("capabilities") or [])
        info = d.get("model_info") or {}
        contexto = 0
        for k, v in info.items():
            if k.endswith(".context_length") and isinstance(v, (int, float)):
                contexto = int(v)
                break
        det = d.get("details") or {}
        return cls(herramientas="tools" in caps, pensar="thinking" in caps, vision="vision" in caps,
                   embeddings="embedding" in caps, contexto_max=contexto, familia=str(det.get("family", "")),
                   parametros=str(det.get("parameter_size", "")), cuantizacion=str(det.get("quantization_level", "")),
                   conocidas=bool(caps))


def _a_dict_argumentos(a: Any) -> dict:
    if isinstance(a, dict):
        return a
    if isinstance(a, str):
        try:
            v = json.loads(a)
            return v if isinstance(v, dict) else {"valor": v}
        except json.JSONDecodeError:
            return {"_crudo": a}
    return {}


class MotorOllama:
    """Cliente completo de Ollama. También sirve donde el modo profesional espera un ClienteOllama
    (tiene `llamadas`, `disponible()`, `modelos()` y `chat()` con la misma firma)."""

    def __init__(self, url: str = "http://127.0.0.1:11434", keep_alive: str | int = "10m", segundos: float = 900.0,
                 num_ctx: int = 8192, temperatura: float = 0.3,
                 abrir: Callable[..., Any] = urllib.request.urlopen):
        self.url = url.rstrip("/")
        self.keep_alive = keep_alive
        self.segundos = segundos
        self.num_ctx = num_ctx
        self.temperatura = temperatura
        self._abrir = abrir
        self.llamadas = 0
        self._caps: dict[str, Capacidades] = {}
        self.ultima: Respuesta | None = None

    # ------------------------------------------------------------------ HTTP
    def _pedir(self, ruta: str, cuerpo: dict | None = None, segundos: float | None = None):
        datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
        req = urllib.request.Request(self.url + ruta, data=datos, headers={"Content-Type": "application/json"},
                                     method="POST" if cuerpo is not None else "GET")
        try:
            return self._abrir(req, timeout=segundos or self.segundos)
        except urllib.error.HTTPError as e:
            detalle = e.read().decode("utf-8", "replace")[:400]
            if e.code == 404 and "not found" in detalle.lower():
                encontrado = re.search(r"model '([^']+)' not found", detalle)
                nombre = encontrado.group(1) if encontrado else (cuerpo or {}).get("model", "<modelo>")
                raise ErrorMotor(f"El modelo {nombre} no está instalado en Ollama. Descárgalo con: ollama pull {nombre}") from e
            raise ErrorMotor(f"Ollama respondió {e.code}: {detalle}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise ErrorMotor(f"No pude hablar con Ollama en {self.url} ({e}). ¿Está abierto? Prueba: ollama serve") from e

    def _json(self, ruta: str, cuerpo: dict | None = None, segundos: float | None = None) -> dict:
        with self._pedir(ruta, cuerpo, segundos) as r:
            texto = r.read().decode("utf-8")
        try:
            return json.loads(texto) if texto.strip() else {}
        except json.JSONDecodeError as e:
            raise ErrorMotor(f"Ollama devolvió algo que no es JSON en {ruta}: {texto[:200]}") from e

    # ------------------------------------------------------------------ estado
    def disponible(self) -> bool:
        try:
            self._json("/api/version", segundos=5)
            return True
        except Exception:
            return False

    def version(self) -> str:
        return str(self._json("/api/version", segundos=5).get("version", ""))

    def modelos(self) -> list[str]:
        try:
            return [m["name"] for m in self._json("/api/tags", segundos=10).get("models", [])]
        except Exception:
            return []

    def cargados(self) -> list[dict]:
        """Modelos que están en memoria ahora (para no cargar dos de 7B a la vez con poca RAM)."""
        try:
            return self._json("/api/ps", segundos=10).get("models", [])
        except Exception:
            return []

    def capacidades(self, modelo: str) -> Capacidades:
        if modelo not in self._caps:
            try:
                self._caps[modelo] = Capacidades.desde_show(self._json("/api/show", {"model": modelo}, segundos=30))
            except ErrorMotor:
                self._caps[modelo] = Capacidades()
        return self._caps[modelo]

    # ------------------------------------------------------------------ conversación
    def conversar(self, modelo: str, mensajes: list[dict], herramientas: list[dict] | None = None,
                  pensar: bool | str | None = None, formato: Any = None, opciones: dict | None = None,
                  al_texto: Callable[[str], None] | None = None, al_pensar: Callable[[str], None] | None = None,
                  cancelar: Callable[[], bool] | None = None) -> Respuesta:
        """Una vuelta de conversación en streaming. Devuelve el texto completo, el razonamiento,
        las herramientas que el modelo pidió y las métricas."""
        cuerpo: dict[str, Any] = {"model": modelo, "messages": mensajes, "stream": True, "keep_alive": self.keep_alive,
                                  "options": {"num_ctx": self.num_ctx, "temperature": self.temperatura, **(opciones or {})}}
        if herramientas:
            cuerpo["tools"] = herramientas
        if pensar is not None:
            cuerpo["think"] = pensar
        if formato is not None:
            cuerpo["format"] = formato
        self.llamadas += 1
        res = Respuesta(modelo=modelo)
        inicio = time.monotonic()
        with self._pedir("/api/chat", cuerpo) as r:
            for linea in r:
                if cancelar and cancelar():
                    res.cancelada = True
                    res.metricas.motivo_fin = "cancelado"
                    break
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    d = json.loads(linea)
                except json.JSONDecodeError:
                    continue  # una línea rota no tumba la respuesta completa
                if d.get("error"):
                    raise ErrorMotor(f"Ollama: {d['error']}")
                m = d.get("message") or {}
                if m.get("thinking"):
                    res.pensamiento += m["thinking"]
                    if al_pensar:
                        al_pensar(m["thinking"])
                if m.get("content"):
                    res.texto += m["content"]
                    if al_texto:
                        al_texto(m["content"])
                for i, tc in enumerate(m.get("tool_calls") or []):
                    f = tc.get("function") or {}
                    if f.get("name"):
                        res.llamadas.append(LlamadaHerramienta(f["name"], _a_dict_argumentos(f.get("arguments")),
                                                               int(f.get("index", len(res.llamadas)))))
                if d.get("done"):
                    met = res.metricas
                    met.tokens_entrada = int(d.get("prompt_eval_count") or 0)
                    met.tokens_cacheados = int(d.get("prompt_eval_cached_count") or 0)
                    met.tokens_salida = int(d.get("eval_count") or 0)
                    met.segundos_total = (d.get("total_duration") or 0) / 1e9
                    met.segundos_carga = (d.get("load_duration") or 0) / 1e9
                    met.segundos_generando = (d.get("eval_duration") or 0) / 1e9
                    met.motivo_fin = str(d.get("done_reason") or "stop")
        if not res.metricas.segundos_total:
            res.metricas.segundos_total = time.monotonic() - inicio
        self.ultima = res
        return res

    def chat(self, modelo: str, mensajes: list[dict], formato: Any = None, temperatura: float = 0.2,
             num_ctx: int = 8192, imagenes: list[bytes] | None = None) -> str:
        """Compatibilidad con el modo profesional: devuelve solo el texto."""
        mensajes = [dict(m) for m in mensajes]
        if imagenes:
            for m in reversed(mensajes):
                if m.get("role") == "user":
                    m["images"] = [base64.b64encode(b).decode("ascii") for b in imagenes]
                    break
        return self.conversar(modelo, mensajes, formato=formato, pensar=False if self.capacidades(modelo).pensar else None,
                              opciones={"temperature": temperatura, "num_ctx": num_ctx}).texto

    # ------------------------------------------------------------------ embeddings y memoria
    def embeber(self, modelo: str, textos: Iterable[str], lote: int = 32, dimensiones: int | None = None) -> list[list[float]]:
        textos = list(textos)
        vectores: list[list[float]] = []
        for i in range(0, len(textos), lote):
            cuerpo: dict[str, Any] = {"model": modelo, "input": textos[i:i + lote], "keep_alive": self.keep_alive}
            if dimensiones:
                cuerpo["dimensions"] = dimensiones
            d = self._json("/api/embed", cuerpo, segundos=300)
            emb = d.get("embeddings")
            if not isinstance(emb, list) or len(emb) != len(textos[i:i + lote]):
                raise ErrorMotor(f"/api/embed devolvió {0 if not isinstance(emb, list) else len(emb)} vectores para "
                                 f"{len(textos[i:i + lote])} textos")
            vectores.extend(emb)
        return vectores

    def precalentar(self, modelo: str) -> bool:
        """Carga el modelo en memoria antes de que el usuario escriba (la primera respuesta sale más rápido)."""
        try:
            self._json("/api/chat", {"model": modelo, "messages": [], "keep_alive": self.keep_alive, "stream": False}, segundos=600)
            return True
        except ErrorMotor:
            return False

    def descargar(self, modelo: str) -> bool:
        """Saca el modelo de la memoria (keep_alive 0) para liberar RAM antes de otra tarea pesada."""
        try:
            self._json("/api/chat", {"model": modelo, "messages": [], "keep_alive": 0, "stream": False}, segundos=60)
            return True
        except ErrorMotor:
            return False
