"""Ver imágenes de verdad: fotos, capturas, gráficas y páginas de PDF, con un modelo con visión (Qwen3.5).

- Se reduce la imagen (lado mayor de 1280 px) para que quepa y se procese rápido en CPU.
- Se manda en el campo `images` del mensaje (base64), como pide Ollama.
- Si no hay un modelo con visión, se dice y se ofrece el OCR (solo texto).
- Para PDF, se convierte la página a imagen con pdftoppm (si está instalado).
- Para páginas web, se captura con Playwright (si está instalado) y se mira la captura.
"""
from __future__ import annotations

import base64
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

LADO_MAXIMO = 1280


def preparar_imagen(ruta: str | Path, lado_maximo: int = LADO_MAXIMO) -> bytes:
    from PIL import Image
    with Image.open(ruta) as im:
        im = im.convert("RGB")
        if max(im.size) > lado_maximo:
            im.thumbnail((lado_maximo, lado_maximo))
        salida = io.BytesIO()
        im.save(salida, "JPEG", quality=88)
        return salida.getvalue()


def pagina_pdf_a_imagen(pdf: str | Path, pagina: int = 1, dpi: int = 110) -> Path | None:
    if not shutil.which("pdftoppm"):
        return None
    base = Path(tempfile.mkdtemp(prefix="pdfimg_")) / "p"
    subprocess.run(["pdftoppm", "-png", "-r", str(dpi), "-f", str(pagina), "-l", str(pagina), str(pdf), str(base)],
                   capture_output=True, timeout=120, check=False)
    hechas = sorted(base.parent.glob("p*.png"))
    return hechas[0] if hechas else None


def capturar_pagina(url: str, salida: str | Path, ancho: int = 1280, alto: int = 800) -> Path | None:
    """Captura una página con Chromium (Playwright). Devuelve None si Playwright no está instalado."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    with sync_playwright() as p:
        nav = p.chromium.launch()
        try:
            pag = nav.new_page(viewport={"width": ancho, "height": alto})
            pag.goto(url, wait_until="networkidle", timeout=30000)
            pag.screenshot(path=str(salida), full_page=False)
        finally:
            nav.close()
    return Path(salida)


def ver(motor, modelo: str, ruta: str | Path, pregunta: str = "Describe con detalle lo que ves.") -> str:
    """Pregunta algo sobre una imagen. `modelo` debe tener la capacidad 'vision'."""
    ruta = Path(ruta)
    if not ruta.is_file():
        return f"No existe la imagen {ruta}."
    if ruta.suffix.lower() == ".pdf":
        convertida = pagina_pdf_a_imagen(ruta)
        if not convertida:
            return "Para ver una página de PDF necesito pdftoppm (Poppler). Puedo leer su texto con leer_pdf."
        ruta = convertida
    if not modelo:
        return ("No hay un modelo con visión instalado. Instala uno con: ollama pull qwen3.5:4b (o 9b). "
                "Mientras tanto puedo leer el texto de la imagen con OCR (leer_texto_de_imagen).")
    datos = preparar_imagen(ruta)
    mensajes = [{"role": "system", "content": "Describe solo lo que se ve en la imagen. Si algo no se distingue, dilo. "
                                             "No identifiques a personas reales por su cara."},
                {"role": "user", "content": pregunta, "images": [base64.b64encode(datos).decode("ascii")]}]
    r = motor.conversar(modelo, mensajes, pensar=False if motor.capacidades(modelo).pensar else None, opciones={"temperature": 0.2})
    return r.texto
