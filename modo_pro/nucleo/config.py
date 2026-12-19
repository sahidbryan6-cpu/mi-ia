"""Configuración del modo profesional: modelos, límites, carpetas permitidas y rutas de datos.

Se guarda en <datos>/config.json (por defecto ~/.mi_ia/config.json). Todo tiene un valor por
defecto pensado para una laptop sin GPU NVIDIA y con RAM justa.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


def carpeta_datos_por_defecto() -> Path:
    return Path(os.environ.get("MI_IA_DATOS", Path.home() / ".mi_ia"))


@dataclass
class Config:
    # Modelos de Ollama por papel. Si alguno no está instalado se usa `modelo_general`.
    ollama_url: str = "http://127.0.0.1:11434"
    modelo_general: str = "qwen3.5:9b"
    modelo_codigo: str = "qwen2.5-coder:7b"
    modelo_rapido: str = "qwen3.5:2b"
    modelo_vision: str = "qwen3.5:9b"
    contexto_tokens: int = 8192
    temperatura: float = 0.2
    segundos_por_llamada: int = 600
    # Límites del ciclo de trabajo.
    max_pasos: int = 25
    max_minutos: float = 90.0
    max_intentos_por_paso: int = 3
    max_acciones_por_paso: int = 8
    max_llamadas_llm: int = 120
    # Seguridad.
    carpetas_permitidas: list[str] = field(default_factory=list)
    permitir_internet_lectura: bool = True
    ram_minima_gb: float = 1.0
    # Investigación.
    searxng_url: str = ""
    feeds_noticias: list[str] = field(default_factory=list)
    # Asistente (versión 6): embeddings, nube, sesión, llave y caja.
    modelo_embeddings: str = "qwen3-embedding:0.6b"
    keep_alive: str = "10m"
    nube_modelo: str = "openai/gpt-4.1"
    nube_modo: str = "preguntar"          # "nunca" | "preguntar" | "automatico"
    zona: str = "America/Mexico_City"
    nombre_ia: str = "Mi IA"
    nombre_usuario: str = ""
    revisar_entregas: bool = True
    carpeta_caja: str = ""                # carpeta sincronizada donde vive la caja cifrada (Drive, OneDrive, repo privado)
    origenes_web: list[str] = field(default_factory=list)   # páginas que pueden hablar con la llave (p. ej. GitHub Pages)
    # Versión 8: Mi IA en la nube. Con un motor de nube ningún modelo se carga en tu RAM. Los nube_* de abajo son los
    # nombres de GitHub; con "openrouter" se cambian solos por sus modelos gratis (nube/proveedores.py).
    motor: str = "ollama"                 # "ollama" (tu PC) | "openrouter" (modelos gratis) | "github" (retirado en 2026)
    nube_general: str = "openai/gpt-4.1"
    nube_rapido: str = "openai/gpt-4.1-mini"
    nube_codigo: str = "openai/gpt-4.1"
    nube_vision: str = "openai/gpt-4.1"
    nube_razonar: str = "openai/o4-mini"
    nube_embeddings: str = "openai/text-embedding-3-small"
    respaldo_local: bool = False          # si se acaban las consultas del día, usar Ollama (se descarga de la RAM al terminar)
    repo_publico: str = ""                # "usuario/mi-ia": código, habilidades y forma de trabajar (público)
    repo_datos: str = ""                  # "usuario/mi-ia-datos": la caja cifrada (PRIVADO)
    nombres_privados: list[str] = field(default_factory=list)   # nombres, correos o teléfonos que nunca van al repositorio público
    # Versión 9: la mente (memoria de trabajo, recuerdos, lecciones y pendientes).
    mente_resumir: bool = True            # en proyectos, resumir el turno con el modelo rápido (False: solo reglas simples, sin gastar consultas)
    # Rutas.
    datos: str = ""

    def __post_init__(self) -> None:
        if not self.datos:
            self.datos = str(carpeta_datos_por_defecto())

    @property
    def ruta_datos(self) -> Path:
        return Path(self.datos)

    def ruta(self, *partes: str) -> Path:
        p = self.ruta_datos.joinpath(*partes)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def guardar(self) -> Path:
        destino = self.ruta("config.json")
        tmp = destino.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, destino)
        return destino

    @classmethod
    def cargar(cls, datos: str | Path | None = None) -> "Config":
        base = Path(datos) if datos else carpeta_datos_por_defecto()
        ruta = base / "config.json"
        if not ruta.exists():
            return cls(datos=str(base))
        valores = json.loads(ruta.read_text(encoding="utf-8"))
        conocidos = {k: v for k, v in valores.items() if k in cls.__dataclass_fields__}
        conocidos["datos"] = str(base)
        return cls(**conocidos)
