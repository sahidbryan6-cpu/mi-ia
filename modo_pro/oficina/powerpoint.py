"""Crear presentaciones de PowerPoint (.pptx) desde una descripción en JSON.

Ejemplo:

    {"titulo": "Fraternidad Tierra", "tema": {"fondo": "#FFFFFF", "texto": "#1F2937", "acento": "#15803D", "fuente": "Calibri"},
     "diapositivas": [
       {"tipo": "titulo", "titulo": "Fraternidad Tierra", "subtitulo": "Cuidado de áreas verdes"},
       {"tipo": "vinetas", "titulo": "Objetivos", "vinetas": ["Limpiar canchas", "Reforestar"], "notas": "Explicar cada objetivo"},
       {"tipo": "dos_columnas", "titulo": "Antes y después", "izquierda": ["…"], "derecha": ["…"]},
       {"tipo": "imagen", "titulo": "Evidencia", "ruta": "foto.jpg", "pie": "Jornada del 5 de mayo"},
       {"tipo": "tabla", "titulo": "Calendario", "encabezados": ["Fecha", "Actividad"], "filas": [["5/5", "Limpieza"]]},
       {"tipo": "cierre", "titulo": "¡Gracias!", "subtitulo": "Preguntas"}]}

Reglas de diseño que se aplican solas: 16:9, máximo 6 viñetas por diapositiva (si hay más, se parte en dos),
letra de al menos 18 pt, título de 36 pt, contraste entre texto y fondo, una barra de color de acento.
"""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

TIPOS = {"titulo", "vinetas", "dos_columnas", "imagen", "tabla", "cierre"}
MAX_VINETAS = 6


class ErrorPresentacion(ValueError):
    pass


def _rgb(hexa: str) -> RGBColor:
    h = hexa.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _luminancia(hexa: str) -> float:
    def canal(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    h = hexa.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a: str, b: str) -> float:
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


def normalizar(desc: dict) -> dict:
    """Acepta 'viñetas' con ñ y parte las diapositivas con demasiadas viñetas."""
    nuevas = []
    for d in desc.get("diapositivas", []):
        d = dict(d)
        if "viñetas" in d and "vinetas" not in d:
            d["vinetas"] = d.pop("viñetas")
        if d.get("tipo") == "viñetas":
            d["tipo"] = "vinetas"
        v = d.get("vinetas") or []
        if d.get("tipo") == "vinetas" and len(v) > MAX_VINETAS:
            for i in range(0, len(v), MAX_VINETAS):
                parte = dict(d, vinetas=v[i:i + MAX_VINETAS])
                if i:
                    parte["titulo"] = f"{d.get('titulo', '')} (cont.)"
                nuevas.append(parte)
        else:
            nuevas.append(d)
    return dict(desc, diapositivas=nuevas)


def validar(desc: dict, base: Path | None = None) -> list[str]:
    problemas = []
    dias = desc.get("diapositivas") if isinstance(desc, dict) else None
    if not dias:
        return ["Falta 'diapositivas'"]
    tema = desc.get("tema") or {}
    if tema.get("fondo") and tema.get("texto") and contraste(tema["fondo"], tema["texto"]) < 4.5:
        problemas.append(f"El texto casi no se lee sobre el fondo (contraste {contraste(tema['fondo'], tema['texto'])}; mínimo 4.5)")
    for i, d in enumerate(dias):
        if d.get("tipo") not in TIPOS:
            problemas.append(f"Diapositiva {i + 1}: tipo '{d.get('tipo')}' no existe (usa: {', '.join(sorted(TIPOS))})")
        if d.get("tipo") == "imagen":
            ruta = Path(str(d.get("ruta", "")))
            if base and not ruta.is_absolute():
                ruta = base / ruta
            if not ruta.is_file():
                problemas.append(f"Diapositiva {i + 1}: no existe la imagen {d.get('ruta')}")
        if d.get("tipo") == "tabla" and not d.get("encabezados"):
            problemas.append(f"Diapositiva {i + 1}: la tabla no tiene encabezados")
    return problemas


def crear_presentacion(desc: dict, salida: str | Path, base: str | Path | None = None) -> Path:
    salida = Path(salida)
    base = Path(base) if base else salida.parent
    desc = normalizar(desc)
    problemas = validar(desc, base)
    if problemas:
        raise ErrorPresentacion("No construí la presentación: " + "; ".join(problemas))
    tema = {"fondo": "#FFFFFF", "texto": "#1F2937", "acento": "#2563EB", "fuente": "Calibri", **(desc.get("tema") or {})}
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    vacia = prs.slide_layouts[6]
    ancho, alto = prs.slide_width, prs.slide_height

    def nueva():
        s = prs.slides.add_slide(vacia)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = _rgb(tema["fondo"])
        barra = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, ancho, Inches(0.18))
        barra.fill.solid()
        barra.fill.fore_color.rgb = _rgb(tema["acento"])
        barra.line.fill.background()
        return s

    def texto(s, x, y, w, h, contenido, tam, negrita=False, centro=False, color=None):
        caja = s.shapes.add_textbox(x, y, w, h)
        tf = caja.text_frame
        tf.word_wrap = True
        lineas = contenido if isinstance(contenido, list) else [contenido]
        for i, linea in enumerate(lineas):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = ("• " if isinstance(contenido, list) else "") + str(linea)
            p.alignment = PP_ALIGN.CENTER if centro else PP_ALIGN.LEFT
            p.space_after = Pt(10)
            for r in p.runs:
                r.font.size, r.font.bold, r.font.name = Pt(tam), negrita, tema["fuente"]
                r.font.color.rgb = _rgb(color or tema["texto"])
        return caja

    margen = Inches(0.7)
    for d in desc["diapositivas"]:
        s = nueva()
        t = d["tipo"]
        if t in ("titulo", "cierre"):
            texto(s, margen, Inches(2.4), ancho - 2 * margen, Inches(1.5), d.get("titulo", desc.get("titulo", "")), 44, True, True)
            if d.get("subtitulo"):
                texto(s, margen, Inches(4.0), ancho - 2 * margen, Inches(1), d["subtitulo"], 24, centro=True, color=tema["acento"])
        else:
            texto(s, margen, Inches(0.45), ancho - 2 * margen, Inches(1), d.get("titulo", ""), 36, True)
            arriba, alto_cuerpo = Inches(1.6), alto - Inches(2.2)
            if t == "vinetas":
                texto(s, margen, arriba, ancho - 2 * margen, alto_cuerpo, d.get("vinetas", []), 24)
            elif t == "dos_columnas":
                mitad = (ancho - 2 * margen - Inches(0.4)) / 2
                texto(s, margen, arriba, mitad, alto_cuerpo, d.get("izquierda", []), 22)
                texto(s, margen + mitad + Inches(0.4), arriba, mitad, alto_cuerpo, d.get("derecha", []), 22)
            elif t == "imagen":
                ruta = Path(str(d["ruta"]))
                ruta = ruta if ruta.is_absolute() else base / ruta
                pic = s.shapes.add_picture(str(ruta), margen, arriba, height=alto_cuerpo - Inches(0.6))
                if pic.width > ancho - 2 * margen:   # que no se salga de la diapositiva
                    proporcion = (ancho - 2 * margen) / pic.width
                    pic.width, pic.height = int(pic.width * proporcion), int(pic.height * proporcion)
                pic.left = int((ancho - pic.width) / 2)
                if d.get("pie"):
                    texto(s, margen, alto - Inches(0.9), ancho - 2 * margen, Inches(0.5), d["pie"], 16, centro=True)
            elif t == "tabla":
                enc, filas = d["encabezados"], d.get("filas", [])
                forma = s.shapes.add_table(1 + len(filas), len(enc), margen, arriba, ancho - 2 * margen,
                                           Emu(min(int(alto_cuerpo), int(Inches(0.5)) * (1 + len(filas)))))
                for j, h in enumerate(enc):
                    forma.table.cell(0, j).text = str(h)
                for i, fila in enumerate(filas, 1):
                    for j, v in enumerate(fila):
                        forma.table.cell(i, j).text = "" if v is None else str(v)
                for i, fila in enumerate(forma.table.rows):
                    for celda in fila.cells:
                        if i == 0:   # encabezado con el color de acento del tema
                            celda.fill.solid()
                            celda.fill.fore_color.rgb = _rgb(tema["acento"])
                        for p in celda.text_frame.paragraphs:
                            for r in p.runs:
                                r.font.size, r.font.name, r.font.bold = Pt(18), tema["fuente"], i == 0
                                if i == 0:
                                    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        if d.get("notas"):
            s.notes_slide.notes_text_frame.text = str(d["notas"])
    prs.core_properties.title = desc.get("titulo", "")
    salida.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(salida))
    return salida
