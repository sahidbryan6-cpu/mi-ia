"""Más IAs gratis en el equipo: Groq, NVIDIA, Google Gemini, Mistral y Cohere, además de OpenRouter.

OpenRouter gratis da 50 consultas al día por cuenta y un proyecto largo gasta muchas más. Groq y Gemini tienen nivel
gratis sin tarjeta y hablan el mismo idioma (API compatible con la de OpenAI), así que Mi IA los usa cuando OpenRouter ya
no tiene consultas o sus modelos están ocupados. Orden: OpenRouter → Groq → NVIDIA → Gemini → Mistral (y el modelo de
tu PC solo si activaste el respaldo local).

- Solo se activan si el usuario guardó su llave (MI_IA_GROQ_KEY, MI_IA_NVIDIA_KEY, MI_IA_GEMINI_KEY, MI_IA_MISTRAL_KEY; con
  `herramientas/guardar_llave.ps1`, que la pide sin mostrarla). Mi IA nunca pide llaves en el chat.
- Los nombres de los modelos cambian seguido: se leen de la lista que publica cada proveedor (/models) una vez al día y
  se elige por preferencia (Groq: gpt-oss-120b; Gemini: el Flash más nuevo). Si la lista no se puede leer y no hay copia
  de otro día, ese proveedor no se usa (nada de nombres inventados).
- Los topes diarios del nivel gratis cambian sin aviso: se cuenta un tope orientativo y, si el proveedor responde que se
  acabó el día (429), se deja de usar hasta mañana.
- El filtro de privacidad aplica igual: contraseñas, tarjetas o CURP nunca salen a ningún proveedor.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from . import proveedores as P

GROQ = P.Proveedor(
    clave="groq", titulo="Groq (gratis)", variable="MI_IA_GROQ_KEY", base="https://api.groq.com/openai/v1",
    ruta_chat="/chat/completions", url_catalogo="https://api.groq.com/openai/v1/models",
    como_obtener_llave=("crea una cuenta gratis en console.groq.com (sin tarjeta), luego una llave en API Keys, y guárdala "
                        "con herramientas\\guardar_llave.ps1 groq (la pide sin mostrarla). Nunca la pegues en el chat."))
GEMINI = P.Proveedor(
    clave="gemini", titulo="Google Gemini (gratis)", variable="MI_IA_GEMINI_KEY",
    base="https://generativelanguage.googleapis.com/v1beta/openai", ruta_chat="/chat/completions",
    url_catalogo="https://generativelanguage.googleapis.com/v1beta/openai/models",
    como_obtener_llave=("entra a aistudio.google.com con tu cuenta de Google, crea una llave en 'Get API key' y guárdala con "
                        "herramientas\\guardar_llave.ps1 gemini. Ojo: en el nivel gratis Google puede usar lo que envíes "
                        "para mejorar sus productos. Nunca la pegues en el chat."))
NVIDIA = P.Proveedor(
    clave="nvidia", titulo="NVIDIA NIM (gratis)", variable="MI_IA_NVIDIA_KEY", base="https://integrate.api.nvidia.com/v1",
    ruta_chat="/chat/completions", url_catalogo="https://integrate.api.nvidia.com/v1/models",
    como_obtener_llave=("entra a build.nvidia.com, crea tu cuenta gratis (sin tarjeta; a veces pide verificar tu celular), "
                        "luego 'Get API Key', y guárdala con herramientas\\guardar_llave.ps1 nvidia. Nunca la pegues en el chat."))
MISTRAL = P.Proveedor(
    clave="mistral", titulo="Mistral (gratis)", variable="MI_IA_MISTRAL_KEY", base="https://api.mistral.ai/v1",
    ruta_chat="/chat/completions", url_catalogo="https://api.mistral.ai/v1/models",
    como_obtener_llave=("entra a console.mistral.ai, elige el plan gratis y crea una llave en API Keys; guárdala con "
                        "herramientas\\guardar_llave.ps1 mistral. En el plan gratis Mistral puede usar tus mensajes para "
                        "entrenar (se puede desactivar). Nunca la pegues en el chat."))
COHERE = P.Proveedor(
    clave="cohere", titulo="Cohere (prueba gratis)", variable="MI_IA_COHERE_KEY",
    base="https://api.cohere.ai/compatibility/v1", ruta_chat="/chat/completions",
    url_catalogo="https://api.cohere.com/v1/models?endpoint=chat",
    como_obtener_llave=("entra a dashboard.cohere.com, crea tu cuenta gratis y copia la llave de prueba (Trial key) en "
                        "API Keys; guárdala con herramientas\\guardar_llave.ps1 cohere. Es solo para uso personal, no comercial. "
                        "Nunca la pegues en el chat."))
EXTRAS = (GROQ, NVIDIA, GEMINI, MISTRAL, COHERE)
# Nombres estándar con que otras herramientas guardan la llave del propio usuario (p. ej. GEMINI_API_KEY de Google AI
# Studio): si existe con ese nombre, Mi IA la usa sin pedir que la guarde otra vez. Solo se lee; nunca se muestra.
ALIAS = {"groq": ("GROQ_API_KEY",), "nvidia": ("NVIDIA_API_KEY", "NGC_API_KEY"), "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
         "mistral": ("MISTRAL_API_KEY",), "cohere": ("COHERE_API_KEY", "CO_API_KEY")}
TOPE_ORIENTATIVO = {"groq": 900, "nvidia": 1500, "gemini": 200, "mistral": 1000, "cohere": 30}   # Cohere: ~1000 al mes   # al día; el real se aprende con el 429
PREFERENCIAS = {   # patrones en orden: el primero que exista en la lista del proveedor gana
    "groq": ([r"gpt-oss-120b", r"qwen3.*(32b|235b)", r"llama-4", r"llama-3\.3-70b", r"kimi", r"70b"],
             [r"gpt-oss-20b", r"llama-3\.1-8b", r"8b", r"instant"]),
    # NVIDIA cambia mucho su catálogo: patrones de lo que había el 2026-12-19 y de antes (el primero que exista gana)
    "nvidia": ([r"nemotron-3-ultra", r"kimi-k3", r"z-ai/glm-5\.3$", r"qwen4-(235|122|80)", r"minimax-m3(?!.*flash)",
                r"nemotron-3\.5-super(?!-vl)", r"openai/gpt-oss-120b", r"qwen3.*235b", r"kimi-k2", r"deepseek-v3",
                r"llama-3\.3-nemotron-super", r"llama-3\.3-70b", r"70b"],
               [r"nemotron-3\.5-lightning", r"glm-5\.3-flash", r"minimax-m3\.1-flash", r"qwen4-35b", r"openai/gpt-oss-20b",
                r"nemotron-nano", r"llama-3\.1-8b", r"8b"]),
    "cohere": ([r"^command-a-03", r"^command-a-reasoning", r"^command-a(?!.*(vision|translate))", r"^command-r-plus",
                r"^command-r"],
               [r"^command-r7b", r"^command-r-08", r"^command-r"]),
    "mistral": ([r"^mistral-medium-latest$", r"^mistral-large-latest$", r"^mistral-small-latest$", r"mistral-medium",
                 r"mistral-large", r"mistral-small"],
                [r"^ministral-8b-latest$", r"^mistral-small-latest$", r"ministral", r"mistral-small"]),
}
GEMINI_RAPIDOS = ("gemini-3-flash-preview",)   # contesta en segundos en el nivel gratis; si desaparece, sigue el resto
SEGUNDOS_EXTRA = 75.0                          # si un proveedor extra tarda más, se pasa al siguiente modelo
NO_SIRVEN = re.compile(r"(embed|whisper|tts|audio|image|imagen|veo|guard|aqa|live|vision-only|transcri|moderation|"
                       r"orpheus|playai|compound|learnlm|robotics|computer-use|native-audio|rerank|reward|safety|"
                       r"parakeet|riva|ocr|voxtral|pixtral|clip|nv-embed|deplot|paligemma|kosmos|fuyu|vila|cosmos|detector|pii|"
                       r"gliner|calibration|decider|decision|starcoder|fim|vibe-cli)", re.I)


def elegir_modelos(proveedor: P.Proveedor, ids: list[str]) -> dict[str, str]:
    """Los modelos para pensar ("general") y para lo rápido ("rapido"), de la lista que publica el proveedor."""
    utiles = [i for i in ids if i and not NO_SIRVEN.search(i)]
    if not utiles:
        return {}
    if proveedor.clave in PREFERENCIAS:
        def primero(patrones: list[str]) -> str:
            for patron in patrones:
                for i in utiles:
                    if re.search(patron, i, re.I):
                        return i
            return ""
        para_general, para_rapido = PREFERENCIAS[proveedor.clave]
        general = primero(para_general)
        if not general:
            return {}                      # ningún modelo conocido que sirva para trabajar: mejor no usarlo que adivinar
        return {"general": general, "rapido": primero(para_rapido) or general}
    # Gemini: los Flash más nuevos suelen estar saturados en el nivel gratis (medido el 2026-12-19: 3.8 tardó más de
    # 2 minutos y 3.7 dio 503, mientras 3-flash-preview contestó en 6 s y los Flash-Lite en 1 s). Se prueban en orden:
    # los que contestan rápido primero; si uno falla o tarda, el rotativo sigue con el siguiente.
    def version(i: str) -> tuple:
        return tuple(int(x) for x in re.findall(r"\d+", i.split("gemini-")[-1])[:3]) or (0,)
    gem = [i for i in utiles if i.startswith("gemini-") and "flash" in i and "omni" not in i]
    flash = sorted((i for i in gem if "lite" not in i), key=version, reverse=True)
    lite = sorted((i for i in gem if "flash-lite" in i and "preview" not in i), key=version, reverse=True)
    if not flash and not lite:
        return {}
    resto = [i for i in flash if i not in GEMINI_RAPIDOS and "latest" not in i]
    rapidos = ([i for i in GEMINI_RAPIDOS if i in flash] + [i for i in resto if "preview" not in i]
               + [i for i in resto if "preview" in i])      # conocidos rápidos, luego estables, luego vistas previas
    general = (rapidos or lite)[0]
    salida = {"general": general, "rapido": (lite or [general])[0]}
    otros = [i for i in rapidos[1:3] + lite[1:2] if i not in salida.values()]
    salida.update({f"otro{n}": i for n, i in enumerate(otros, 1)})   # alternos, para cuando los primeros están saturados
    return salida


def leer_modelos(proveedor: P.Proveedor, llave: str, archivo, abrir: Callable[..., Any] = urllib.request.urlopen,
                 hoy: Callable[[], str] = lambda: dt.date.today().isoformat()) -> list[str]:
    """La lista de modelos del proveedor (copia de hoy si ya se leyó; si falla, la última copia guardada)."""
    guardado = {}
    try:
        guardado = json.loads(archivo.read_text(encoding="utf-8")) if archivo and archivo.exists() else {}
    except (OSError, ValueError):
        guardado = {}
    if guardado.get("fecha") == hoy() and guardado.get("ids"):
        return list(guardado["ids"])
    try:
        req = urllib.request.Request(proveedor.url_catalogo, headers={"Authorization": f"Bearer {llave}",
                                                                      "User-Agent": "MiIA/2.0 (asistente personal; uso personal)"})
        with abrir(req, timeout=15) as r:
            datos = json.loads(r.read().decode("utf-8", "replace"))
        lista = datos.get("data") or datos.get("models") or []          # Cohere publica {"models": [{"name": …}]}
        ids = [str(d.get("id") or d.get("name") or "").removeprefix("models/") for d in lista if isinstance(d, dict)]
        ids = [i for i in ids if i]
        if ids and archivo:
            archivo.parent.mkdir(parents=True, exist_ok=True)
            archivo.write_text(json.dumps({"fecha": hoy(), "ids": ids}), encoding="utf-8")
        return ids or list(guardado.get("ids") or [])
    except Exception:
        return list(guardado.get("ids") or [])


@dataclass
class ExtraNube:
    """Un proveedor de respaldo listo para usar: su motor rotativo y qué modelo hace cada papel."""
    proveedor: P.Proveedor
    motor: Any                              # MotorRotativo sin respaldo local (si se acaba, sigue el siguiente)
    modelos: dict[str, str] = field(default_factory=dict)

    @property
    def titulo(self) -> str:
        return self.proveedor.titulo

    def modelo_para(self, papel: str) -> str:
        return self.modelos.get(papel) or self.modelos.get("general", "")

    def restantes(self) -> int:
        # basta con que a un modelo le queden consultas (los alternos cubren a los que se bloquearon hoy)
        return max(self.motor.base.cuota.restantes(m) for m in set(self.modelos.values()) if m) if self.modelos else 0

    def conversar(self, papel: str, mensajes: list[dict], herramientas: list[dict] | None = None, **kw):
        return self.motor.conversar(self.modelo_para(papel), mensajes, herramientas, **kw)


def tomar_llave(prov: P.Proveedor) -> str:
    """La llave del proveedor: su variable de Mi IA o, si no existe, la de nombre estándar (entorno o registro)."""
    P.cargar_de_windows(prov.variable)
    if not P.llave(prov):
        for otra in ALIAS.get(prov.clave, ()):
            if P.cargar_de_windows(otra) and os.environ.get(otra, "").strip():
                os.environ[prov.variable] = os.environ[otra].strip()
                break
    return P.llave(prov)


def crear_extras(config, abrir: Callable[..., Any] = urllib.request.urlopen) -> list[ExtraNube]:
    """Los proveedores extra que tienen llave guardada, en orden. Nunca lanza error: si algo falla, ese no se usa."""
    if not getattr(config, "nube_extras", True):
        return []
    from ..motor.nube import CuotaDiaria
    from .catalogo import Catalogo, Modelo
    from .motor import MotorNube, MotorRotativo, hoy_utc
    salida: list[ExtraNube] = []
    for prov in EXTRAS:
        try:
            llave = tomar_llave(prov)
            if not llave:
                continue
            ids = leer_modelos(prov, llave, config.ruta("nube", f"modelos-{prov.clave}.json"), abrir)
            modelos = elegir_modelos(prov, ids)
            if not modelos:
                continue
            catalogo = Catalogo(abrir=abrir, proveedor=prov)
            catalogo.modelos = {m: Modelo(id=m, nivel="gratis", herramientas=True, vision=prov is GEMINI,
                                          entrada_max=32000, salida_max=8000) for m in set(modelos.values())}
            catalogo.origen = f"lista de {prov.titulo}"
            cuota = CuotaDiaria(config.ruta("nube", f"cuota-{prov.clave}.json"), limite_por_defecto=TOPE_ORIENTATIVO[prov.clave],
                                hoy=hoy_utc)
            base = MotorNube(cuota, catalogo, token=llave, abrir=abrir, temperatura=config.temperatura, proveedor=prov,
                             segundos=SEGUNDOS_EXTRA)
            rot = MotorRotativo(base, {modelos["general"]: "general", modelos["rapido"]: "rapido"})
            salida.append(ExtraNube(prov, rot, modelos))
        except Exception:
            continue
    return salida
