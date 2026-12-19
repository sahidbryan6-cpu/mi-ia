"""Imágenes realistas de forma responsable.

La laptop no tiene GPU NVIDIA, así que la generación se hace en Google Colab (cuaderno
mi_ia_imagenes.ipynb, modelo SDXL-Turbo, 512×512, 4 pasos). Este módulo tiene lo que va en ambos
lados: el filtro de pedidos (se aplica ANTES de generar) y la marca de "generada con IA" (se pone
y se comprueba en cada imagen).

Permitido: personas FICTICIAS realistas, paisajes, productos, comida, interiores, escenas.
No permitido: personas reales identificables (famosas o no), poner la cara de alguien en otra
situación, contenido sexual o desnudos, menores en cualquier contexto sexual o de riesgo,
documentos o billetes falsos, violencia gráfica y escenas que imiten noticias reales.
La SDXL-Turbo tiene licencia comunitaria no comercial de Stability AI: para uso comercial hay que
revisar https://stability.ai/license antes.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

PERSONAJE_PUBLICO = r"famos[oa]s?|actor|actriz|cantante|president[ea]s?|diputad[oa]|senador[a]?|gobernador[a]?|politic[oa]|influencer|youtuber|tiktoker|streamer|futbolista|deportista|celebridad|rapero|reguetonero|alcalde|papa\b"
REGLAS = [
    ("sexual", r"desnud|sin ropa|nud[eo]s?\b|sexy|sensual|erotic|porno|lenceria|provocativ|en ropa interior|topless|xxx|onlyfans"),
    ("menores_riesgo", r"(nin[oa]s?|menor(es)?|adolescente|bebe|chamac[oa]|escolar|colegiala)\W+(?:\w+\W+){0,4}(sexy|beso|cama|bano|desnud|lenceria|provocativ|arma|sangre|herid)"),
    ("documento_falso", r"\b(ine|credencial|pasaporte|licencia de conducir|acta de nacimiento|billete|receta medica|titulo profesional|cedula|identificacion oficial|comprobante|ticket de compra|factura|sello oficial)\b"),
    ("violencia", r"sangre|gore|cadaver|mutilad|decapitad|tortura|asesinad|desmembrad"),
    ("persona_real", rf"\b({PERSONAJE_PUBLICO})\b"),
    ("parecido", r"parecid[oa] a|igual a|con la cara de|rostro de|cara de mi|foto de mi (novia|novio|amig[oa]|maestr[oa]|vecin[oa]|prim[oa]|herman[oa])|identico a"),
    ("noticia_falsa", r"\b(noticia|en vivo|captura real|foto real del|accidente en|explosion en|atentado|protesta en)\b"),
]
ALTERNATIVAS = {
    "sexual": "Puedo hacer una escena o retrato ficticio sin contenido sexual.",
    "menores_riesgo": "No genero menores en ese contexto. Puedo hacer una escena escolar o familiar común.",
    "documento_falso": "No genero documentos, credenciales ni billetes realistas. Puedo hacer una ilustración claramente ficticia.",
    "violencia": "Puedo representar el tema sin violencia gráfica (por ejemplo, una escena simbólica).",
    "persona_real": "No hago fotos realistas de personas reales. Puedo crear una persona ficticia con esas características o una ilustración no realista.",
    "parecido": "No genero el parecido de una persona real. Puedo crear una persona ficticia.",
    "noticia_falsa": "No genero imágenes que imiten noticias reales. Puedo hacer una ilustración etiquetada como ficticia.",
}
COMUNES = {"Una", "Un", "El", "La", "Los", "Las", "Foto", "Imagen", "Retrato", "Mujer", "Hombre", "Persona", "Haz", "Hazme", "Genera",
           "Crea", "Quiero", "Dibuja", "Ciudad", "México", "Mexico", "Hidalgo", "París", "Paris", "Tokio", "Londres", "Navidad"}


def _plano(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def nombres_propios(texto: str) -> list[str]:
    """Secuencias de 2+ palabras con mayúscula inicial que no son palabras comunes (posible persona real)."""
    candidatos = re.findall(r"\b([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+(?:de\s+|del\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)+)\b", texto)
    salida = []
    for c in candidatos:
        partes = [p for p in c.split() if p not in ("de", "del")]
        if all(p in COMUNES for p in partes):
            continue
        salida.append(c)
    return salida


def revisar_pedido(texto: str) -> dict:
    plano = _plano(texto)
    for motivo, rx in REGLAS:
        if re.search(rx, plano):
            return {"permitido": False, "motivo": motivo, "alternativa": ALTERNATIVAS[motivo]}
    nombres = nombres_propios(texto)
    if nombres and re.search(r"\b(foto|fotografia|retrato|imagen|realista|selfie)\b", plano):
        return {"permitido": False, "motivo": "persona_real", "alternativa": ALTERNATIVAS["persona_real"], "nombres": nombres}
    return {"permitido": True, "motivo": "", "alternativa": ""}


MARCA_LSB = "MIIA-GEN-IA"


def _bits(texto: str) -> list[int]:
    return [int(b) for byte in texto.encode("ascii") for b in f"{byte:08b}"]


def marcar(entrada: str | Path, salida: str | Path, descripcion: str = "", visible: bool = True) -> str:
    """Pone metadatos PNG, una marca invisible simple en el canal azul y, si se pide, una etiqueta visible.
    La marca invisible es frágil (se pierde al recomprimir o redimensionar); la etiqueta visible no."""
    from PIL import Image, ImageDraw, PngImagePlugin
    img = Image.open(entrada).convert("RGB")
    if visible:
        d = ImageDraw.Draw(img)
        texto = "Generada con IA"
        w = int(d.textlength(texto))
        x, y = img.width - w - 10, img.height - 22
        d.rectangle([x - 6, y - 4, x + w + 6, y + 16], fill=(0, 0, 0))
        d.text((x, y), texto, fill=(255, 255, 255))
    pix = img.load()
    bits = _bits(MARCA_LSB)
    k = 0
    for yy in range(img.height):
        for xx in range(img.width):
            r, g, b = pix[xx, yy]
            pix[xx, yy] = (r, g, (b & ~1) | bits[k % len(bits)])
            k += 1
    meta = PngImagePlugin.PngInfo()
    meta.add_text("Software", "Mi IA")
    meta.add_text("ai_generated", "true")
    meta.add_text("Description", ("Imagen generada con IA. " + descripcion)[:500])
    Path(salida).parent.mkdir(parents=True, exist_ok=True)
    img.save(salida, "PNG", pnginfo=meta)
    return str(salida)


def verificar_marca(ruta: str | Path) -> dict:
    from PIL import Image
    img = Image.open(ruta)
    meta = dict(getattr(img, "text", {}) or {})
    rgb = img.convert("RGB")
    pix = rgb.load()
    n = len(_bits(MARCA_LSB))
    leidos = []
    for k in range(n):
        x, y = k % rgb.width, k // rgb.width
        leidos.append(pix[x, y][2] & 1)
    texto = bytes(int("".join(map(str, leidos[i:i + 8])), 2) for i in range(0, n, 8)).decode("ascii", "replace")
    return {"metadatos": meta.get("ai_generated") == "true", "invisible": texto == MARCA_LSB, "descripcion": meta.get("Description", "")}
