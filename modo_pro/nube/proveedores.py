"""Los proveedores de la nube donde puede pensar Mi IA, y de dónde sale la llave de cada uno.

`config.motor` elige el proveedor:
- "ollama"      todo en tu PC (no hay proveedor de nube).
- "openrouter"  OpenRouter, solo con sus modelos gratis (los que terminan en ":free"). La llave vive en la variable
                MI_IA_OPENROUTER_KEY. Es el proveedor recomendado desde diciembre de 2026.
- "github"      GitHub Models. GitHub lo retiró el 30 de julio de 2026: se conserva para no romper configuraciones
                viejas y para las pruebas, pero ya no contesta.

Las llaves nunca se escriben en archivos de Mi IA ni se piden en el chat: solo se leen de variables de entorno (o del
registro de Windows, donde las deja `setx`, para no tener que cerrar la sesión).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Proveedor:
    clave: str                       # el valor de config.motor
    titulo: str                      # cómo se le nombra al usuario
    variable: str                    # la variable de entorno con la llave
    base: str                        # la URL base de la API (compatible con chat completions de OpenAI)
    ruta_chat: str
    url_catalogo: str
    como_obtener_llave: str
    cabeceras: tuple[tuple[str, str], ...] = ()
    ruta_embeddings: str = ""        # vacío: el proveedor no da embeddings gratis (se usan los de tu PC)
    solo_gratis: bool = False        # si es True, del catálogo solo se usan los modelos gratis
    defecto: dict = field(default_factory=dict, hash=False, compare=False)
    retirado: str = ""               # si tiene texto, el servicio ya no existe

    @property
    def tiene_embeddings(self) -> bool:
        return bool(self.ruta_embeddings)

    def acepta(self, modelo: str) -> bool:
        """¿Este nombre de modelo es uno que el proveedor puede usar gratis?"""
        if not self.solo_gratis:
            return bool(modelo)
        return modelo.endswith(":free") or modelo == "openrouter/free"


GITHUB = Proveedor(
    clave="github", titulo="GitHub Models", variable="MI_IA_GITHUB_TOKEN", base="https://models.github.ai",
    ruta_chat="/inference/chat/completions", url_catalogo="https://models.github.ai/catalog/models",
    como_obtener_llave=("crea un token con permiso 'models: read' en github.com → Settings → Developer settings → "
                        "Personal access tokens, y guárdalo con: setx MI_IA_GITHUB_TOKEN \"tu_token\" (luego abre una "
                        "terminal nueva). Nunca lo pegues en el chat."),
    cabeceras=(("Accept", "application/vnd.github+json"), ("X-GitHub-Api-Version", "2022-11-28")),
    ruta_embeddings="/inference/embeddings",
    defecto={"general": "openai/gpt-4.1", "rapido": "openai/gpt-4.1-mini", "codigo": "openai/gpt-4.1",
             "vision": "openai/gpt-4.1", "razonar": "openai/o4-mini", "embeddings": "openai/text-embedding-3-small"},
    retirado="GitHub retiró GitHub Models el 30 de julio de 2026. Cambia a OpenRouter: \"motor\": \"openrouter\".")

OPENROUTER = Proveedor(
    clave="openrouter", titulo="OpenRouter (modelos gratis)", variable="MI_IA_OPENROUTER_KEY",
    base="https://openrouter.ai/api/v1", ruta_chat="/chat/completions", url_catalogo="https://openrouter.ai/api/v1/models",
    como_obtener_llave=("crea una cuenta gratis en openrouter.ai, luego una llave en openrouter.ai/settings/keys, y "
                        "guárdala con: setx MI_IA_OPENROUTER_KEY \"tu_llave\" (luego reinicia Mi IA). "
                        "Nunca la pegues en el chat."),
    cabeceras=(("HTTP-Referer", "http://localhost:8765"), ("X-Title", "Mi IA")),
    solo_gratis=True,
    defecto={"general": "nvidia/nemotron-3-ultra-550b-a55b:free", "rapido": "nvidia/nemotron-3.5-lightning:free",
             "codigo": "z-ai/glm-5.3:free", "vision": "nvidia/nemotron-3.5-super-vl:free",
             "razonar": "nvidia/nemotron-3-ultra-550b-a55b:free", "embeddings": ""})

PROVEEDORES = {p.clave: p for p in (OPENROUTER, GITHUB)}
PAPELES = ("general", "rapido", "codigo", "vision", "razonar", "embeddings")


def de_config(config) -> Proveedor | None:
    """El proveedor que eligió el usuario, o None si todo va en su PC."""
    return PROVEEDORES.get(str(getattr(config, "motor", "ollama") or "ollama").lower())


def llave(proveedor: Proveedor) -> str:
    """La llave del proveedor, solo de la variable de entorno de este proceso."""
    return os.environ.get(proveedor.variable, "").strip()


def cargar_de_windows(variable: str) -> bool:
    """Si `setx` guardó la variable pero este proceso nació antes, la toma del registro del usuario."""
    if os.environ.get(variable) or sys.platform != "win32":
        return bool(os.environ.get(variable))
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as clave:
            valor, _ = winreg.QueryValueEx(clave, variable)
    except OSError:
        return False
    if isinstance(valor, str) and valor.strip():
        os.environ[variable] = valor.strip()
        return True
    return False


def modelo_para(config, papel: str, proveedor: Proveedor) -> str:
    """El modelo de un papel: el de la configuración si el proveedor lo acepta; si no, el que trae por defecto."""
    valor = str(getattr(config, f"nube_{papel}", "") or "")
    if valor and proveedor.acepta(valor):
        return valor
    return proveedor.defecto.get(papel, valor)
