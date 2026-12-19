"""Definir qué significa "terminado" ANTES de empezar, y comprobarlo con evidencia al final.

Es la diferencia entre entregar "un informe" y entregar el informe que se pidió: 3 secciones, con tabla, 2 páginas, en
inglés. Los criterios se sacan del pedido con reglas explícitas (números, formatos, cosas que debe incluir), se le dan al
modelo como lista de comprobación y, al terminar, se comprueban **midiendo los archivos** (secciones de Word, diapositivas,
duración del video, palabras, idioma). Lo que no se puede medir con un programa (tono, claridad) queda marcado para el
revisor independiente.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
           "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40,
           "cincuenta": 50, "sesenta": 60, "cien": 100, "media": 0.5}
NUM = r"(\d+(?:[.,]\d+)?|" + "|".join(sorted(NUMEROS, key=len, reverse=True)) + r")"
FORMATOS = {"docx": r"\b(word|docx)\b", "xlsx": r"\b(excel|xlsx)\b", "pptx": r"\b(powerpoint|pptx|diapositivas|presentaci[oó]n)\b",
            "pdf": r"\b(en pdf|un pdf|formato pdf)\b", "mp4": r"\b(video|clip|reel|tiktok)\b", "png": r"\b(imagen|png|render)\b",
            "stl": r"\b(stl|imprimir en 3d|impresi[oó]n 3d)\b", "html": r"\b(p[aá]gina web|html|landing)\b",
            "svg": r"\b(svg|vectorial|logo)\b"}
INCLUYE = {"tabla": r"\bcon (una |la |sus? )?tablas?\b", "gráfica": r"\bcon (una |la |sus? )?gr[aá]ficas?\b",
           "portada": r"\bcon portada\b", "índice": r"\bcon [ií]ndice\b",
           "conclusiones": r"\b(con|y|incluye) conclusi[oó]n(es)?\b", "referencias": r"\b(con |y )?(referencias|bibliograf[ií]a|fuentes)\b",
           "subtítulos": r"\b(con |y )?subt[ií]tulos\b", "imágenes": r"\bcon (im[aá]genes|fotos)\b",
           "notas del orador": r"\bnotas del orador\b", "música": r"\bcon m[uú]sica\b", "voz en off": r"\bvoz en off|narraci[oó]n\b"}
IDIOMAS = {"en": r"\ben ingl[eé]s\b", "es": r"\ben espa[nñ]ol\b", "fr": r"\ben franc[eé]s\b", "pt": r"\ben portugu[eé]s\b"}


def _num(t: str) -> float:
    t = t.lower().replace(",", ".")
    return NUMEROS[t] if t in NUMEROS else float(t)


def _normal(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


@dataclass
class Criterio:
    tipo: str          # formato | secciones | secciones_nombradas | paginas | diapositivas | palabras | duracion | incluye | idioma | orientacion | revisor
    texto: str         # cómo se lee: "3 secciones"
    valor: object = None
    modo: str = "exacto"   # exacto | maximo | minimo | aprox

    def para_modelo(self) -> str:
        return f"- {self.texto}"


@dataclass
class Resultado:
    criterio: Criterio
    cumple: bool | None    # None = no se puede medir con un programa: lo juzga el revisor
    detalle: str

    def linea(self) -> str:
        marca = {True: "✓", False: "✗", None: "·"}[self.cumple]
        return f"{marca} {self.criterio.texto}: {self.detalle}"


def _modo(previo: str) -> str:
    p = _normal(previo)
    if re.search(r"(maximo|maxima|no mas de|a lo mucho|hasta)\s*$", p):
        return "maximo"
    if re.search(r"(minimo|minima|al menos|por lo menos|mas de)\s*$", p):
        return "minimo"
    if re.search(r"(unos|unas|aproximadamente|alrededor de|como)\s*$", p):
        return "aprox"
    return "exacto"


def extraer_criterios(pedido: str) -> list[Criterio]:
    """Criterios que se pueden leer del pedido. Nunca inventa: si el pedido no dice cuántas páginas, no hay criterio de páginas."""
    t = pedido.lower()
    n = _normal(pedido)
    crit: list[Criterio] = []
    for formato, patron in FORMATOS.items():
        if re.search(patron, t):
            crit.append(Criterio("formato", f"entregar un archivo .{formato}", formato))
    for m in re.finditer(NUM + r"\s+(secciones|apartados|partes|cap[ií]tulos)", t):
        crit.append(Criterio("secciones", f"{m.group(1)} {m.group(2)}", _num(m.group(1)), _modo(t[:m.start()])))
    nombradas = re.search(r"\b(?:con|que tenga|secciones?:?)\s+((?:introducci[oó]n|objetivos?|marco te[oó]rico|desarrollo|metodolog[ií]a|"
                          r"resultados|an[aá]lisis|discusi[oó]n|conclusi[oó]n(?:es)?)(?:\s*,\s*|\s+y\s+)(?:[a-záéíóúñ ]+?))(?:[.;]|$| en | con )", t)
    if nombradas:
        nombres = [x.strip() for x in re.split(r"\s*,\s*|\s+y\s+", nombradas.group(1)) if x.strip()]
        if len(nombres) >= 2:
            crit.append(Criterio("secciones_nombradas", "secciones: " + ", ".join(nombres), nombres))
    for m in re.finditer(NUM + r"\s+(p[aá]ginas|cuartillas|hojas)\b", t):
        crit.append(Criterio("paginas", f"{m.group(1)} páginas", _num(m.group(1)), _modo(t[:m.start()]) if _modo(t[:m.start()]) != "exacto" else "aprox"))
    for m in re.finditer(NUM + r"\s+(diapositivas|l[aá]minas|slides)\b", t):
        crit.append(Criterio("diapositivas", f"{m.group(1)} diapositivas", _num(m.group(1)), _modo(t[:m.start()])))
    for m in re.finditer(NUM + r"\s+palabras\b", t):
        crit.append(Criterio("palabras", f"{m.group(1)} palabras", _num(m.group(1)), _modo(t[:m.start()]) if _modo(t[:m.start()]) != "exacto" else "aprox"))
    for m in re.finditer(NUM + r"\s*(segundos|seg|s|minutos|min)\b", t):
        segundos = _num(m.group(1)) * (60 if m.group(2).startswith("min") else 1)
        if re.search(FORMATOS["mp4"], t) or "audio" in t:
            crit.append(Criterio("duracion", f"durar {m.group(1)} {m.group(2)}", segundos, _modo(t[:m.start()]) if _modo(t[:m.start()]) != "exacto" else "aprox"))
    for nombre, patron in INCLUYE.items():
        if re.search(patron, t):
            crit.append(Criterio("incluye", f"incluir {nombre}", nombre))
    for codigo, patron in IDIOMAS.items():
        if re.search(patron, t):
            crit.append(Criterio("idioma", f"escrito en {'inglés' if codigo == 'en' else {'es': 'español', 'fr': 'francés', 'pt': 'portugués'}[codigo]}", codigo))
    if re.search(r"\b(vertical|tiktok|reels?|shorts?|historia de instagram|9:16)\b", n):
        crit.append(Criterio("orientacion", "formato vertical (9:16)", "vertical"))
    elif re.search(r"\b(horizontal|youtube|16:9)\b", n):
        crit.append(Criterio("orientacion", "formato horizontal (16:9)", "horizontal"))
    for m in re.finditer(r"\b(formal|informal|para ni[nñ]os|para mi profesor|profesional|divertido|persuasivo)\b", n):
        crit.append(Criterio("revisor", f"tono {m.group(1)}", m.group(1)))
    # sin duplicados (mismo tipo y valor)
    vistos, unicos = set(), []
    for c in crit:
        clave = (c.tipo, str(c.valor))
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(c)
    return unicos


def para_el_modelo(criterios: list[Criterio]) -> str:
    if not criterios:
        return ""
    return ("Terminado significa cumplir TODO esto (compruébalo antes de decir que terminaste):\n" +
            "\n".join(c.para_modelo() for c in criterios))


# ---------------------------------------------------------------------------- comprobar
def _cumple_numero(real: float, criterio: Criterio, tolerancia: float = 0.15) -> bool:
    v = float(criterio.valor)
    if criterio.modo == "maximo":
        return real <= v
    if criterio.modo == "minimo":
        return real >= v
    if criterio.modo == "aprox":
        return abs(real - v) <= max(1, v * tolerancia)
    return real == v


def _texto_de(archivo: Path) -> str:
    s = archivo.suffix.lower()
    try:
        if s == ".docx":
            from ..oficina.verificar import texto_docx
            return texto_docx(archivo)
        if s == ".pptx":
            from pptx import Presentation
            return "\n".join(sh.text_frame.text for sl in Presentation(str(archivo)).slides for sh in sl.shapes if sh.has_text_frame)
        if s in (".md", ".txt", ".html", ".srt", ".py", ".csv", ".json"):
            return archivo.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""
    return ""


def _titulos_docx(archivo: Path) -> list[str]:
    from docx import Document
    d = Document(str(archivo))
    return [p.text.strip() for p in d.paragraphs if p.style is not None and p.style.name.lower().startswith(("heading 1", "título 1"))
            and p.text.strip()]


NO_SON_SECCION = re.compile(r"^(?:\d+[.)]?\s*)?(?:referencias|bibliografia|fuentes|indice|contenido|tabla de contenido|anexos?|"
                            r"apendices?|glosario|portada|agradecimientos)\b")


def _titulos_texto(texto: str) -> list[str]:
    return [l.lstrip("#").strip() for l in texto.splitlines() if re.match(r"^#{1,2}\s+\S", l)]


def comprobar(criterios: list[Criterio], archivos: list[str | Path], texto: str = "") -> list[Resultado]:
    """Mide cada criterio contra lo entregado. Lo que no se puede medir queda con cumple=None."""
    rutas = [Path(a) for a in dict.fromkeys(str(a) for a in archivos) if Path(a).exists()]
    por_ext = {r.suffix.lower().lstrip("."): r for r in rutas}
    principal = rutas[-1] if rutas else None
    contenido = (_texto_de(principal) if principal else "") or texto
    salida: list[Resultado] = []
    for c in criterios:
        try:
            salida.append(_comprobar_uno(c, por_ext, principal, contenido, texto))
        except Exception as e:   # un criterio que no se pudo medir no tumba la entrega
            salida.append(Resultado(c, None, f"no se pudo medir ({type(e).__name__}): lo revisa el revisor"))
    return salida


def _comprobar_uno(c: Criterio, por_ext: dict, principal: Path | None, contenido: str, texto: str) -> Resultado:
    if c.tipo == "formato":
        r = por_ext.get(c.valor)
        return Resultado(c, r is not None, f"se creó {r.name}" if r else f"no hay ningún archivo .{c.valor}")
    if c.tipo in ("secciones", "secciones_nombradas"):
        docx = por_ext.get("docx")
        titulos = _titulos_docx(docx) if docx else _titulos_texto(contenido)
        if c.tipo == "secciones":
            # «3 secciones» son de desarrollo: Referencias, Índice, Anexos y la portada no cuentan
            titulos = [x for x in titulos if not NO_SON_SECCION.search(_normal(x))]
            return Resultado(c, _cumple_numero(len(titulos), c), f"tiene {len(titulos)}: {', '.join(titulos[:8]) or 'ninguna'}")
        faltan = [n for n in c.valor if not any(_normal(n)[:8] in _normal(t) for t in titulos)]
        return Resultado(c, not faltan, "están todas" if not faltan else "faltan: " + ", ".join(faltan))
    if c.tipo == "diapositivas":
        pptx = por_ext.get("pptx")
        if not pptx:
            return Resultado(c, False, "no hay presentación")
        from pptx import Presentation
        n = len(Presentation(str(pptx)).slides)
        return Resultado(c, _cumple_numero(n, c), f"tiene {n}")
    if c.tipo == "palabras":
        n = len(re.findall(r"\b\w+\b", contenido))
        return Resultado(c, _cumple_numero(n, c), f"tiene {n}")
    if c.tipo == "paginas":
        docx = por_ext.get("docx")
        if docx:
            from ..oficina.verificar import revisar
            rev = revisar(docx, visual=True)
            paginas = rev.conteo.get("páginas")
            if paginas:
                return Resultado(c, _cumple_numero(paginas, c, 0.25), f"tiene {paginas} (contadas con LibreOffice)")
        estimado = round(len(contenido.split()) / 450, 1)
        return Resultado(c, None if not contenido else _cumple_numero(round(estimado), c, 0.35),
                         f"aprox. {estimado} (estimado por palabras; sin LibreOffice no se cuentan exactas)")
    if c.tipo == "duracion":
        video = next((por_ext.get(e) for e in ("mp4", "mov", "webm", "mp3", "wav", "m4a") if por_ext.get(e)), None)
        if not video:
            return Resultado(c, False, "no hay video ni audio")
        from ..areas.video import ffprobe
        d = ffprobe(video)["duracion"]
        return Resultado(c, _cumple_numero(d, c, 0.10), f"dura {d} s")
    if c.tipo == "orientacion":
        medio = next((por_ext.get(e) for e in ("mp4", "mov", "webm", "png", "jpg") if por_ext.get(e)), None)
        if not medio:
            return Resultado(c, None, "no hay video ni imagen que medir")
        if medio.suffix.lower() in (".png", ".jpg"):
            from PIL import Image
            ancho, alto = Image.open(medio).size
        else:
            from ..areas.video import ffprobe
            i = ffprobe(medio)
            ancho, alto = i["ancho"], i["alto"]
        es = "vertical" if alto > ancho else "horizontal"
        return Resultado(c, es == c.valor, f"{ancho}x{alto} ({es})")
    if c.tipo == "idioma":
        from ..areas.idiomas import detectar_idioma
        codigo, confianza = detectar_idioma(contenido or texto)
        return Resultado(c, codigo == c.valor, f"detectado: {codigo} ({confianza:.0%})")
    if c.tipo == "incluye":
        return _incluye(c, por_ext, contenido)
    return Resultado(c, None, "lo juzga el revisor")


def _incluye(c: Criterio, por_ext: dict, contenido: str) -> Resultado:
    nombre = c.valor
    docx, xlsx, pptx = por_ext.get("docx"), por_ext.get("xlsx"), por_ext.get("pptx")
    if nombre == "tabla":
        if docx:
            from docx import Document
            n = len(Document(str(docx)).tables)
            return Resultado(c, n > 0, f"{n} tabla(s) en el Word")
        if pptx:
            from pptx import Presentation
            n = sum(1 for s in Presentation(str(pptx)).slides for sh in s.shapes if sh.has_table)
            return Resultado(c, n > 0, f"{n} tabla(s) en la presentación")
        n = sum(1 for l in contenido.splitlines() if l.strip().startswith("|"))
        return Resultado(c, n > 1, "hay una tabla en el texto" if n > 1 else "no hay tabla")
    if nombre == "gráfica":
        if xlsx:
            from openpyxl import load_workbook
            n = sum(len(ws._charts) for ws in load_workbook(str(xlsx)).worksheets)
            return Resultado(c, n > 0, f"{n} gráfica(s) en el Excel")
        if pptx:
            from pptx import Presentation
            n = sum(1 for s in Presentation(str(pptx)).slides for sh in s.shapes if getattr(sh, "has_chart", False) and sh.has_chart)
            imgs = sum(1 for s in Presentation(str(pptx)).slides for sh in s.shapes if sh.shape_type == 13)
            return Resultado(c, n + imgs > 0, f"{n} gráfica(s) y {imgs} imagen(es)")
        return Resultado(c, None, "lo juzga el revisor")
    if nombre == "índice" and docx:
        import zipfile
        xml = zipfile.ZipFile(docx).read("word/document.xml").decode("utf-8", "replace")
        return Resultado(c, "TOC" in xml, "tiene campo de índice" if "TOC" in xml else "no tiene índice")
    if nombre in ("conclusiones", "referencias"):
        claves = {"conclusiones": ("conclusi",), "referencias": ("referencia", "bibliograf", "fuentes")}[nombre]
        hay = any(k in _normal(contenido) for k in claves)
        return Resultado(c, hay, "aparece" if hay else "no aparece en el contenido")
    if nombre == "notas del orador" and pptx:
        from pptx import Presentation
        p = Presentation(str(pptx))
        con = sum(1 for s in p.slides if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip())
        return Resultado(c, con >= max(1, len(p.slides) // 2), f"{con} de {len(p.slides)} diapositivas con notas")
    if nombre == "imágenes":
        if docx:
            from docx import Document
            n = len(Document(str(docx)).inline_shapes)
            return Resultado(c, n > 0, f"{n} imagen(es)")
    if nombre in ("subtítulos", "música", "voz en off"):
        video = por_ext.get("mp4")
        if nombre == "subtítulos" and (por_ext.get("srt") or por_ext.get("ass")):
            return Resultado(c, True, "hay archivo de subtítulos")
        if video and nombre in ("música", "voz en off"):
            from ..areas.video import ffprobe
            return Resultado(c, ffprobe(video)["audio"], "el video tiene audio" if ffprobe(video)["audio"] else "el video no tiene audio")
    return Resultado(c, None, "lo juzga el revisor")


def resumen(resultados: list[Resultado]) -> str:
    if not resultados:
        return ""
    malos = [r for r in resultados if r.cumple is False]
    cabeza = "Criterios de terminado: todos se cumplen." if not malos else f"Criterios de terminado: {len(malos)} sin cumplir."
    return cabeza + "\n" + "\n".join(r.linea() for r in resultados)


def para_corregir(resultados: list[Resultado]) -> str:
    malos = [r for r in resultados if r.cumple is False]
    if not malos:
        return ""
    return ("La entrega todavía no cumple lo pedido. Corrige esto y vuelve a comprobar:\n" +
            "\n".join(f"- {r.criterio.texto}: {r.detalle}" for r in malos))
