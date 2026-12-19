"""Leer PDF escaneados y fotos de documentos (OCR) con Tesseract, sin internet.

1. Si el PDF ya tiene texto, se usa ese texto (más exacto y rápido que el OCR).
2. Si no, cada página se convierte en imagen a 300 ppp (pypdfium2), se mejora (escala de
   grises, contraste, binarización de Otsu) y se lee con Tesseract en español + inglés.
3. Se mide la confianza de cada página y se marcan las dudosas para revisión humana.
Requisitos en Windows: Tesseract (winget install -e --id UB-Mannheim.TesseractOCR, con el idioma
Spanish) y pip install pytesseract pypdfium2 pypdf Pillow.
"""
from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

RUTAS_TESSERACT = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]


@dataclass
class Pagina:
    numero: int
    texto: str
    confianza: float | None
    metodo: str


@dataclass
class ResultadoOCR:
    archivo: str
    paginas: list[Pagina] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def texto(self) -> str:
        return "\n\n".join(f"--- Página {p.numero} ---\n{p.texto}" for p in self.paginas)

    def a_dict(self) -> dict:
        return asdict(self) | {"texto": self.texto}


def preparar_tesseract() -> str | None:
    import pytesseract
    exe = shutil.which("tesseract") or next((r for r in RUTAS_TESSERACT if Path(r).exists()), None)
    if exe:
        pytesseract.pytesseract.tesseract_cmd = exe
    return exe


def idiomas_disponibles() -> list[str]:
    import pytesseract
    try:
        return pytesseract.get_languages(config="")
    except Exception:
        return []


def texto_nativo(ruta: str | Path) -> list[str]:
    from pypdf import PdfReader
    return [(p.extract_text() or "").strip() for p in PdfReader(str(ruta)).pages]


def mejorar(imagen):
    """Escala de grises, autocontraste y binarización de Otsu (umbral automático)."""
    from PIL import ImageOps
    import numpy as np
    g = ImageOps.autocontrast(imagen.convert("L"))
    a = np.asarray(g)
    hist = np.bincount(a.ravel(), minlength=256).astype(float)
    total = a.size
    suma_total = (np.arange(256) * hist).sum()
    w_b = suma_b = 0.0
    mejor, umbral = -1.0, 128
    for t in range(256):
        w_b += hist[t]
        if w_b == 0 or w_b == total:
            continue
        suma_b += t * hist[t]
        m_b, m_f = suma_b / w_b, (suma_total - suma_b) / (total - w_b)
        var = w_b * (total - w_b) * (m_b - m_f) ** 2
        if var > mejor:
            mejor, umbral = var, t
    from PIL import Image
    return Image.fromarray(((a > umbral) * 255).astype("uint8"))


def leer_imagen(imagen, idiomas: str = "spa+eng", psm: int = 3) -> tuple[str, float | None]:
    import pytesseract
    datos = pytesseract.image_to_data(imagen, lang=idiomas, config=f"--psm {psm}", output_type=pytesseract.Output.DICT)
    confs = [float(c) for c, t in zip(datos["conf"], datos["text"]) if str(t).strip() and float(c) >= 0]
    texto = pytesseract.image_to_string(imagen, lang=idiomas, config=f"--psm {psm}")
    return texto.strip(), (round(sum(confs) / len(confs), 1) if confs else None)


def ocr_pdf(ruta: str | Path, idiomas: str = "spa+eng", ppp: int = 300, minimo_texto: int = 40,
            confianza_minima: float = 70.0, nota=lambda _: None) -> ResultadoOCR:
    ruta = Path(ruta)
    res = ResultadoOCR(ruta.name)
    nativos = texto_nativo(ruta)
    paginas_ocr = [i for i, t in enumerate(nativos) if len(t) < minimo_texto]
    for i, t in enumerate(nativos):
        if i not in paginas_ocr:
            res.paginas.append(Pagina(i + 1, t, None, "texto del PDF"))
    if paginas_ocr:
        if not preparar_tesseract():
            res.avisos.append("Hay páginas escaneadas pero no encontré Tesseract. Instálalo con el idioma Spanish.")
        else:
            faltan = [l for l in idiomas.split("+") if l not in idiomas_disponibles()]
            if faltan:
                res.avisos.append(f"Faltan idiomas de Tesseract: {', '.join(faltan)}; uso los disponibles.")
                idiomas = "+".join(l for l in idiomas.split("+") if l not in faltan) or "eng"
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(str(ruta))
            for i in paginas_ocr:
                imagen = pdf[i].render(scale=ppp / 72).to_pil()
                texto, conf = leer_imagen(mejorar(imagen), idiomas)
                res.paginas.append(Pagina(i + 1, texto, conf, "OCR"))
                nota(f"OCR página {i + 1}/{len(nativos)}: confianza {conf}")
                if conf is not None and conf < confianza_minima:
                    res.avisos.append(f"Página {i + 1}: confianza {conf}%; revísala a mano.")
            pdf.close()
    res.paginas.sort(key=lambda p: p.numero)
    return res


def ocr_imagen(ruta: str | Path, idiomas: str = "spa+eng", confianza_minima: float = 70.0) -> ResultadoOCR:
    from PIL import Image
    res = ResultadoOCR(Path(ruta).name)
    if not preparar_tesseract():
        res.avisos.append("No encontré Tesseract.")
        return res
    imagen = Image.open(ruta)
    if max(imagen.size) < 1500:  # Tesseract lee mejor letras de ~30 px de alto
        f = 1500 / max(imagen.size)
        imagen = imagen.resize((int(imagen.width * f), int(imagen.height * f)))
    texto, conf = leer_imagen(mejorar(imagen), idiomas)
    res.paginas.append(Pagina(1, texto, conf, "OCR"))
    if conf is not None and conf < confianza_minima:
        res.avisos.append(f"Confianza {conf}%; revisa el texto a mano.")
    return res
