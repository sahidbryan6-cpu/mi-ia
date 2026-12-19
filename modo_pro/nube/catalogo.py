"""El catálogo de la nube: qué modelos hay, su nivel de límite y sus capacidades.

Entiende dos formatos:
- OpenRouter (https://openrouter.ai/api/v1/models): {"data": [{id, context_length, pricing, architecture,
  supported_parameters, top_provider}]}. Solo se quedan los modelos gratis (terminan en ":free").
- GitHub Models (retirado el 30 de julio de 2026): lista con id, rate_limit_tier, capabilities,
  supported_input_modalities y limits.
Mi IA lo descarga una vez al día y lo guarda; si no hay internet usa la última copia y, si nunca lo descargó, una
lista de respaldo.

Los límites gratis van **por cuenta y por modelo**, no por repositorio: cada modelo tiene su propio tope diario. Por
eso Mi IA arma *cadenas* de modelos equivalentes por papel (general, rápido, código, visión, razonar) y, cuando a uno
se le acaba el tope del día, sigue con el siguiente de la cadena.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .proveedores import GITHUB, Proveedor

URL_CATALOGO = GITHUB.url_catalogo

# Topes gratis por nivel según la documentación de GitHub (cuenta sin Copilot o Copilot Free). Se usan para no
# gastar peticiones que GitHub va a rechazar y se ajustan solos si GitHub responde 429 antes.
TOPES_GRATIS = {
    "low": {"por_minuto": 15, "por_dia": 150, "entrada": 8000, "salida": 4000},
    "high": {"por_minuto": 10, "por_dia": 50, "entrada": 8000, "salida": 4000},
    "embeddings": {"por_minuto": 15, "por_dia": 150, "entrada": 64000, "salida": 0},
    "custom": {"por_minuto": 2, "por_dia": 8, "entrada": 4000, "salida": 4000},
    # OpenRouter gratis: 20 por minuto y 50 al día por cuenta (1000 al día si la cuenta tiene 10 dólares de crédito).
    "gratis": {"por_minuto": 20, "por_dia": 50, "entrada": 32000, "salida": 8000},
}

PREFERENCIAS_OPENROUTER = {
    "general": ["nvidia/nemotron-3-ultra-550b-a55b:free", "z-ai/glm-5.3:free", "google/gemma-4-31b-it:free",
                "nvidia/nemotron-3.5-super-vl:free", "openrouter/free"],
    "rapido": ["nvidia/nemotron-3.5-lightning:free", "google/gemma-4-26b-a4b-it:free", "z-ai/glm-5.3:free",
               "openrouter/free"],
    "codigo": ["z-ai/glm-5.3:free", "nvidia/nemotron-3-ultra-550b-a55b:free", "google/gemma-4-31b-it:free", "openrouter/free"],
    "vision": ["nvidia/nemotron-3.5-super-vl:free", "google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free",
               "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "openrouter/free"],
    "razonar": ["nvidia/nemotron-3-ultra-550b-a55b:free", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
                "z-ai/glm-5.3:free", "openrouter/free"],
    "embeddings": [],
}

RESPALDO_OPENROUTER = [
    {"id": i, "context_length": c, "pricing": {"prompt": "0", "completion": "0"},
     "architecture": {"input_modalities": m, "output_modalities": ["text"]}, "supported_parameters": ["tools", "tool_choice"]}
    for i, c, m in (("nvidia/nemotron-3-ultra-550b-a55b:free", 1000000, ["text"]),
                    ("nvidia/nemotron-3.5-lightning:free", 1000000, ["text"]),
                    ("nvidia/nemotron-3.5-super-vl:free", 1000000, ["text", "image"]),
                    ("z-ai/glm-5.3:free", 1048576, ["text"]),
                    ("google/gemma-4-31b-it:free", 262144, ["text", "image"]),
                    ("openrouter/free", 200000, ["text", "image"]))]

# Preferencias por papel (de mejor a aceptable). Solo se usan los que existan en el catálogo descargado.
PREFERENCIAS = {
    "general": ["openai/gpt-4.1", "openai/gpt-4o", "deepseek/deepseek-v3-0324", "meta/llama-4-maverick-17b-128e-instruct-fp8",
                "mistral-ai/mistral-medium-2505", "xai/grok-3", "cohere/cohere-command-a", "meta/llama-3.3-70b-instruct",
                "openai/gpt-4.1-mini", "openai/gpt-4o-mini"],
    "rapido": ["openai/gpt-4.1-mini", "openai/gpt-4o-mini", "openai/gpt-4.1-nano", "meta/llama-3.3-70b-instruct",
               "mistral-ai/mistral-small-2503", "microsoft/phi-4", "ai21-labs/ai21-jamba-1.5-mini"],
    "codigo": ["openai/gpt-4.1", "deepseek/deepseek-v3-0324", "mistral-ai/codestral-2501", "openai/gpt-4o",
               "openai/gpt-4.1-mini", "meta/llama-3.3-70b-instruct"],
    "vision": ["openai/gpt-4.1", "openai/gpt-4o", "meta/llama-4-maverick-17b-128e-instruct-fp8", "openai/gpt-4.1-mini",
               "openai/gpt-4o-mini", "microsoft/phi-4-multimodal-instruct"],
    "razonar": ["openai/o4-mini", "openai/o3-mini", "deepseek/deepseek-r1-0528", "deepseek/deepseek-r1", "microsoft/mai-ds-r1",
                "openai/gpt-4.1"],
    "embeddings": ["openai/text-embedding-3-small", "openai/text-embedding-3-large", "cohere/cohere-embed-v3-multilingual"],
}

RESPALDO = [
    {"id": "openai/gpt-4.1", "rate_limit_tier": "high", "capabilities": ["tool-calling", "streaming"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 1048576, "max_output_tokens": 32768}},
    {"id": "openai/gpt-4o", "rate_limit_tier": "high", "capabilities": ["tool-calling", "streaming"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 131072, "max_output_tokens": 16384}},
    {"id": "openai/gpt-4.1-mini", "rate_limit_tier": "low", "capabilities": ["tool-calling", "streaming"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 1048576, "max_output_tokens": 32768}},
    {"id": "openai/gpt-4o-mini", "rate_limit_tier": "low", "capabilities": ["tool-calling", "streaming"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 131072, "max_output_tokens": 4096}},
    {"id": "meta/llama-3.3-70b-instruct", "rate_limit_tier": "high", "capabilities": ["streaming"],
     "supported_input_modalities": ["text"], "limits": {"max_input_tokens": 128000, "max_output_tokens": 4096}},
    {"id": "openai/text-embedding-3-small", "rate_limit_tier": "embeddings", "capabilities": [],
     "supported_input_modalities": ["text"], "supported_output_modalities": ["embeddings"], "limits": {"max_input_tokens": 8191}},
]


@dataclass
class Modelo:
    id: str
    nivel: str = "low"
    herramientas: bool = False
    vision: bool = False
    razona: bool = False
    embeddings: bool = False
    entrada_max: int = 8000
    salida_max: int = 4000

    @classmethod
    def desde(cls, d: dict) -> "Modelo":
        if "pricing" in d or "architecture" in d:
            return cls._desde_openrouter(d)
        caps = {str(c).lower() for c in (d.get("capabilities") or [])}
        entrada = {str(m).lower() for m in (d.get("supported_input_modalities") or [])}
        salida = {str(m).lower() for m in (d.get("supported_output_modalities") or [])}
        tags = {str(t).lower() for t in (d.get("tags") or [])}
        limites = d.get("limits") or {}
        nivel = str(d.get("rate_limit_tier") or "low").lower()
        mid = str(d.get("id") or d.get("name") or "")
        return cls(id=mid, nivel=nivel, herramientas="tool-calling" in caps or "tools" in caps,
                   vision="image" in entrada, razona="reasoning" in caps or "reasoning" in tags or nivel == "custom",
                   embeddings="embeddings" in salida or "embedding" in mid or nivel == "embeddings",
                   entrada_max=int(limites.get("max_input_tokens") or 8000), salida_max=int(limites.get("max_output_tokens") or 4000))

    @classmethod
    def _desde_openrouter(cls, d: dict) -> "Modelo":
        arq = d.get("architecture") or {}
        entrada = {str(m).lower() for m in (arq.get("input_modalities") or [])}
        salida = {str(m).lower() for m in (arq.get("output_modalities") or ["text"])}
        params = {str(p).lower() for p in (d.get("supported_parameters") or [])}
        tope = (d.get("top_provider") or {}).get("max_completion_tokens")
        return cls(id=str(d.get("id") or ""), nivel="gratis", herramientas="tools" in params, vision="image" in entrada,
                   razona="reasoning" in params or "include_reasoning" in params, embeddings="embeddings" in salida,
                   entrada_max=int(d.get("context_length") or 8000), salida_max=int(tope or 8000))

    def tope(self) -> dict:
        """El tope gratis que aplica (el menor entre el del modelo y el de la cuenta gratis)."""
        t = dict(TOPES_GRATIS.get(self.nivel, TOPES_GRATIS["low"]))
        t["entrada"] = min(t["entrada"], self.entrada_max) if t["entrada"] else self.entrada_max
        t["salida"] = min(t["salida"], self.salida_max) if t["salida"] else 0
        return t


@dataclass
class Catalogo:
    archivo: Path | None = None
    url: str = URL_CATALOGO
    abrir: Callable[..., Any] = urllib.request.urlopen
    hoy: Callable[[], str] = lambda: dt.date.today().isoformat()
    modelos: dict[str, Modelo] = field(default_factory=dict)
    origen: str = ""
    proveedor: Proveedor = GITHUB

    def __post_init__(self) -> None:
        if self.url == URL_CATALOGO and self.proveedor is not GITHUB:
            self.url = self.proveedor.url_catalogo

    def _preferencias(self) -> dict[str, list[str]]:
        return PREFERENCIAS_OPENROUTER if self.proveedor.solo_gratis else PREFERENCIAS

    def _filtrar(self, lista: list[dict]) -> list[dict]:
        """De un catálogo con modelos de pago, solo los gratis que escriben texto."""
        if not self.proveedor.solo_gratis:
            return lista
        def sirve(d: dict) -> bool:
            salida = (d.get("architecture") or {}).get("output_modalities") or ["text"]
            return self.proveedor.acepta(str(d.get("id") or "")) and "text" in salida
        return [d for d in lista if isinstance(d, dict) and sirve(d)]

    def cargar(self, token: str = "", forzar: bool = False) -> "Catalogo":
        guardado = self._leer_guardado()
        if guardado and guardado.get("fecha") == self.hoy() and not forzar:
            return self._usar(guardado["modelos"], "copia de hoy")
        try:
            cab = dict(self.proveedor.cabeceras)
            if token:
                cab["Authorization"] = f"Bearer {token}"
            cab = {"User-Agent": "MiIA/2.0 (asistente personal; uso personal)", **cab}   # Cloudflare rechaza "Python-urllib"
            with self.abrir(urllib.request.Request(self.url, headers=cab), timeout=20) as r:
                datos = json.loads(r.read().decode("utf-8"))
            lista = datos if isinstance(datos, list) else datos.get("models", datos.get("data", []))
            lista = self._filtrar(lista)
            if not lista:
                raise ValueError("catálogo vacío")
            if self.archivo:
                Path(self.archivo).parent.mkdir(parents=True, exist_ok=True)
                Path(self.archivo).write_text(json.dumps({"fecha": self.hoy(), "modelos": lista}, ensure_ascii=False), encoding="utf-8")
            return self._usar(lista, "GitHub" if self.proveedor is GITHUB else self.proveedor.titulo)
        except Exception:
            if guardado:
                return self._usar(guardado["modelos"], f"copia del {guardado.get('fecha')}")
            return self._usar(RESPALDO_OPENROUTER if self.proveedor.solo_gratis else RESPALDO, "lista de respaldo")

    def _leer_guardado(self) -> dict | None:
        if not self.archivo or not Path(self.archivo).exists():
            return None
        try:
            return json.loads(Path(self.archivo).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _usar(self, lista: list[dict], origen: str) -> "Catalogo":
        self.modelos = {}
        for d in lista:
            m = Modelo.desde(d)
            if m.id:
                self.modelos[m.id] = m
        self.origen = origen
        return self

    def get(self, modelo: str) -> Modelo:
        return self.modelos.get(modelo) or Modelo(id=modelo)

    def cadena(self, papel: str, primero: str = "") -> list[str]:
        """Modelos para un papel, en orden de preferencia, que existen y sirven (herramientas para chatear)."""
        def sirve(m: Modelo) -> bool:
            if papel == "embeddings":
                return m.embeddings
            if m.embeddings:
                return False
            if papel == "vision":
                return m.vision
            if papel == "razonar":
                return m.razona or m.herramientas
            return m.herramientas
        ids = ([primero] if primero else []) + self._preferencias().get(papel, [])
        cadena = [i for i in dict.fromkeys(ids) if i in self.modelos and sirve(self.modelos[i])]
        if papel != "embeddings":   # al final, cualquier otro con herramientas, primero los de nivel bajo (más peticiones)
            extra = sorted((m for m in self.modelos.values() if sirve(m) and m.id not in cadena),
                           key=lambda m: (m.nivel != "low", m.id))
            cadena += [m.id for m in extra]
        if primero and primero not in cadena and primero in self.modelos:
            cadena.insert(0, primero)
        return cadena

    def capacidad_diaria(self, papel: str) -> int:
        """Cuántas peticiones gratis al día suma la cadena de un papel (orientativo)."""
        return sum(self.get(i).tope()["por_dia"] for i in self.cadena(papel))
