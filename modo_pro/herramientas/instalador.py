"""Instalar y configurar con permiso: primero revisa si ya está, propone el comando, pregunta,
instala y vuelve a comprobar. Nunca instala nada sin que el usuario diga que sí.

Los identificadores de winget se pueden confirmar con:  winget search <nombre>
"""
from __future__ import annotations

import platform
import shutil
from dataclasses import dataclass, field

from .comandos import Comandos

CATALOGO: dict[str, dict] = {
    "node": {"comprobar": ["node", "--version"], "windows": "winget install -e --id OpenJS.NodeJS.LTS",
             "otro": "Descárgalo de https://nodejs.org (versión LTS)", "para": "verificar páginas y motores JavaScript"},
    "git": {"comprobar": ["git", "--version"], "windows": "winget install -e --id Git.Git",
            "otro": "https://git-scm.com/downloads", "para": "historial de cambios y GitHub"},
    "gh": {"comprobar": ["gh", "--version"], "windows": "winget install -e --id GitHub.cli",
           "otro": "https://cli.github.com", "para": "usar GitHub desde Mi IA"},
    "ffmpeg": {"comprobar": ["ffmpeg", "-version"], "windows": "winget install -e --id Gyan.FFmpeg",
               "otro": "https://ffmpeg.org/download.html", "para": "crear y editar video y audio"},
    "tesseract": {"comprobar": ["tesseract", "--version"], "windows": "winget install -e --id UB-Mannheim.TesseractOCR",
                  "otro": "https://github.com/UB-Mannheim/tesseract/wiki (marca el idioma Spanish al instalar)",
                  "para": "leer PDF escaneados (OCR)"},
    "ollama": {"comprobar": ["ollama", "--version"], "windows": "winget install -e --id Ollama.Ollama",
               "otro": "https://ollama.com/download", "para": "correr los modelos locales"},
}
PAQUETES_PIP = {
    "psutil": "diagnóstico de la PC", "pypdf": "leer PDF con texto", "pypdfium2": "convertir PDF a imágenes para OCR",
    "pytesseract": "conectar Python con Tesseract", "Pillow": "imágenes y video", "pandas": "análisis de datos",
    "matplotlib": "gráficas", "playwright": "abrir páginas en un navegador real para revisarlas",
    "google-api-python-client": "Gmail y Drive", "google-auth-oauthlib": "inicio de sesión de Google",
}
MODULO_PIP = {"Pillow": "PIL", "google-api-python-client": "googleapiclient", "google-auth-oauthlib": "google_auth_oauthlib"}


@dataclass
class PasoInstalacion:
    nombre: str
    ya_instalado: bool
    comando: str = ""
    nota: str = ""
    resultado: str = ""
    ok: bool | None = None
    extra: dict = field(default_factory=dict)


def esta_programa(nombre: str) -> bool:
    datos = CATALOGO.get(nombre)
    return bool(shutil.which(datos["comprobar"][0] if datos else nombre))


def esta_paquete(paquete: str) -> bool:
    import importlib
    import importlib.util
    importlib.invalidate_caches()
    return importlib.util.find_spec(MODULO_PIP.get(paquete, paquete)) is not None


def planear(programas: list[str] = (), paquetes: list[str] = (), modelos_ollama: list[str] = (),
            instalados_ollama: list[str] = ()) -> list[PasoInstalacion]:
    windows = platform.system() == "Windows"
    plan: list[PasoInstalacion] = []
    for p in programas:
        datos = CATALOGO.get(p)
        if not datos:
            plan.append(PasoInstalacion(p, False, nota="No está en el catálogo: búscalo con 'winget search'"))
            continue
        hay = esta_programa(p)
        plan.append(PasoInstalacion(p, hay, "" if hay else (datos["windows"] if windows else ""),
                                    f"para {datos['para']}" + ("" if hay or windows else f"; instálalo desde {datos['otro']}")))
    for pq in paquetes:
        hay = esta_paquete(pq)
        plan.append(PasoInstalacion(pq, hay, "" if hay else f"python -m pip install {pq}",
                                    f"para {PAQUETES_PIP.get(pq, 'el modo profesional')}"))
    for m in modelos_ollama:
        hay = m in instalados_ollama
        plan.append(PasoInstalacion(m, hay, "" if hay else f"ollama pull {m}", "modelo local de Ollama"))
    return plan


def ejecutar_plan(plan: list[PasoInstalacion], comandos: Comandos, cwd: str = ".") -> list[PasoInstalacion]:
    for paso in plan:
        if paso.ya_instalado:
            paso.ok, paso.resultado = True, "ya estaba instalado"
            continue
        if not paso.comando:
            paso.ok, paso.resultado = False, "requiere instalación manual: " + paso.nota
            continue
        r = comandos.ejecutar(paso.comando, cwd=cwd, segundos=1800)
        if not r.permitido:
            paso.ok, paso.resultado = False, "no autorizado: " + r.motivo
            continue
        # Comprobar de verdad después de instalar.
        if paso.nombre in CATALOGO:
            paso.ok = esta_programa(paso.nombre)
        elif paso.nombre in PAQUETES_PIP or paso.comando.startswith("python -m pip"):
            paso.ok = esta_paquete(paso.nombre)
        else:
            paso.ok = r.ok
        paso.resultado = "instalado y comprobado" if paso.ok else "el instalador terminó pero no lo encuentro: " + r.resumen(600)
    return plan


def texto_plan(plan: list[PasoInstalacion]) -> str:
    return "\n".join(f"  {'✓' if p.ya_instalado else '·'} {p.nombre}: " +
                     ("ya instalado" if p.ya_instalado else (p.comando or "manual")) + (f" ({p.nota})" if p.nota else "")
                     for p in plan)
