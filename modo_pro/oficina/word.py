"""Crear documentos de Word (.docx) desde una descripción en JSON.

Ejemplo de descripción (lo que el modelo produce):

    {"titulo": "Práctica 3: Subredes", "autor": "Ana López", "fecha": "auto", "portada": true, "indice": true,
     "encabezado": "Redes de computadoras", "numerar_paginas": true,
     "bloques": [
       {"tipo": "titulo", "texto": "Introducción", "nivel": 1},
       {"tipo": "parrafo", "texto": "En esta práctica…", "alineacion": "justificado"},
       {"tipo": "lista", "elementos": ["Paso uno", "Paso dos"], "numerada": true},
       {"tipo": "tabla", "titulo": "Tabla 1. Direcciones", "encabezados": ["Red", "Máscara"], "filas": [["10.0.0.0", "/24"]]},
       {"tipo": "imagen", "ruta": "topologia.png", "ancho_cm": 14, "pie": "Figura 1. Topología"},
       {"tipo": "codigo", "texto": "ping 10.0.0.1"},
       {"tipo": "cita", "texto": "Texto citado…"},
       {"tipo": "salto_pagina"},
       {"tipo": "referencias", "elementos": ["Tanenbaum, A. (2011). Redes de computadoras. Pearson."]}]}

Reglas de buen documento que se aplican solas: márgenes de 2.5 cm, letra de 11 o 12 pt, interlineado 1.15,
títulos con estilos reales de Word (así el índice funciona), tablas con encabezado repetido, pies de figura.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ALINEACION = {"izquierda": WD_ALIGN_PARAGRAPH.LEFT, "centro": WD_ALIGN_PARAGRAPH.CENTER,
              "derecha": WD_ALIGN_PARAGRAPH.RIGHT, "justificado": WD_ALIGN_PARAGRAPH.JUSTIFY}
TIPOS = {"titulo", "parrafo", "lista", "tabla", "imagen", "codigo", "cita", "salto_pagina", "referencias"}


class ErrorDocumento(ValueError):
    pass


def validar(desc: dict, base: Path | None = None) -> list[str]:
    """Revisa la descripción antes de construir: mejor un error claro que un .docx roto."""
    problemas = []
    if not isinstance(desc, dict):
        return ["La descripción debe ser un objeto JSON"]
    bloques = desc.get("bloques", [])
    if not isinstance(bloques, list) or not bloques:
        problemas.append("Falta 'bloques' con el contenido del documento")
    for i, b in enumerate(bloques if isinstance(bloques, list) else []):
        t = b.get("tipo") if isinstance(b, dict) else None
        if t not in TIPOS:
            problemas.append(f"Bloque {i + 1}: tipo '{t}' no existe (usa: {', '.join(sorted(TIPOS))})")
            continue
        if t in ("titulo", "parrafo", "codigo", "cita") and not str(b.get("texto", "")).strip():
            problemas.append(f"Bloque {i + 1} ({t}): falta 'texto'")
        if t in ("lista", "referencias") and not b.get("elementos"):
            problemas.append(f"Bloque {i + 1} ({t}): falta 'elementos'")
        if t == "tabla":
            enc, filas = b.get("encabezados") or [], b.get("filas") or []
            if not enc:
                problemas.append(f"Bloque {i + 1} (tabla): falta 'encabezados'")
            for j, f in enumerate(filas):
                if len(f) != len(enc):
                    problemas.append(f"Bloque {i + 1} (tabla): la fila {j + 1} tiene {len(f)} celdas y hay {len(enc)} encabezados")
                    break
        if t == "imagen":
            ruta = Path(str(b.get("ruta", "")))
            if base and not ruta.is_absolute():
                ruta = base / ruta
            if not ruta.is_file():
                problemas.append(f"Bloque {i + 1} (imagen): no existe {b.get('ruta')}")
    return problemas


def _campo(parrafo, instruccion: str) -> None:
    """Inserta un campo de Word (número de página, índice) que Word actualiza solo."""
    r = parrafo.add_run()
    for tipo, texto in (("begin", None), (None, instruccion), ("separate", None), (None, "…"), ("end", None)):
        if tipo:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tipo)
        elif texto == instruccion:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = instruccion
        else:
            el = OxmlElement("w:t")
            el.text = texto
        r._r.append(el)


def _repetir_encabezado(fila) -> None:
    trPr = fila._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def crear_word(desc: dict, salida: str | Path, base: str | Path | None = None) -> Path:
    salida = Path(salida)
    base = Path(base) if base else salida.parent
    problemas = validar(desc, base)
    if problemas:
        raise ErrorDocumento("No construí el documento: " + "; ".join(problemas))
    doc = Document()
    sec = doc.sections[0]
    if desc.get("horizontal"):
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
    margen = Cm(float(desc.get("margenes_cm", 2.5)))
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = margen
    estilo = doc.styles["Normal"]
    estilo.font.name = desc.get("fuente", "Calibri")
    estilo.font.size = Pt(float(desc.get("tamano", 11)))
    estilo.paragraph_format.line_spacing = float(desc.get("interlineado", 1.15))
    estilo.paragraph_format.space_after = Pt(6)

    if desc.get("encabezado"):
        p = sec.header.paragraphs[0]
        p.text = str(desc["encabezado"])
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if desc.get("numerar_paginas", True):
        p = sec.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run("Página ")
        _campo(p, "PAGE")

    titulo = str(desc.get("titulo", "")).strip()
    fecha = desc.get("fecha", "auto")
    fecha = dt.date.today().strftime("%d/%m/%Y") if fecha == "auto" else str(fecha or "")
    if desc.get("portada") and titulo:
        for _ in range(6):
            doc.add_paragraph()
        t = doc.add_paragraph(titulo, style="Title")
        t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for linea in [desc.get("subtitulo"), desc.get("autor"), desc.get("institucion"), fecha]:
            if linea:
                q = doc.add_paragraph(str(linea))
                q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    elif titulo:
        doc.add_paragraph(titulo, style="Title")
    if desc.get("indice"):
        doc.add_paragraph("Índice", style="Heading 1")
        _campo(doc.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u')
        doc.add_paragraph("(Si el índice no aparece, en Word: clic derecho sobre él → Actualizar campos.)").runs[0].italic = True
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    for b in desc["bloques"]:
        t = b["tipo"]
        if t == "titulo":
            doc.add_heading(str(b["texto"]), level=max(1, min(4, int(b.get("nivel", 1)))))
        elif t == "parrafo":
            p = doc.add_paragraph(str(b["texto"]))
            p.alignment = ALINEACION.get(b.get("alineacion", "justificado"), WD_ALIGN_PARAGRAPH.JUSTIFY)
        elif t == "lista":
            estilo_lista = "List Number" if b.get("numerada") else "List Bullet"
            for e in b["elementos"]:
                doc.add_paragraph(str(e), style=estilo_lista)
        elif t == "tabla":
            if b.get("titulo"):
                doc.add_paragraph(str(b["titulo"]), style="Caption")
            enc, filas = b["encabezados"], b.get("filas", [])
            tabla = doc.add_table(rows=1 + len(filas), cols=len(enc))
            tabla.style = "Table Grid"
            tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
            for j, h in enumerate(enc):
                celda = tabla.rows[0].cells[j]
                celda.text = str(h)
                for r in celda.paragraphs[0].runs:
                    r.bold = True
            _repetir_encabezado(tabla.rows[0])
            for i, fila in enumerate(filas, start=1):
                for j, v in enumerate(fila):
                    tabla.rows[i].cells[j].text = "" if v is None else str(v)
            if b.get("fuente"):
                doc.add_paragraph(f"Fuente: {b['fuente']}").runs[0].italic = True
        elif t == "imagen":
            ruta = Path(str(b["ruta"]))
            ruta = ruta if ruta.is_absolute() else base / ruta
            doc.add_picture(str(ruta), width=Cm(float(b.get("ancho_cm", 14))))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            if b.get("pie"):
                doc.add_paragraph(str(b["pie"]), style="Caption").alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif t == "codigo":
            for linea in str(b["texto"]).splitlines() or [""]:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                r = p.add_run(linea)
                r.font.name = "Consolas"
                r.font.size = Pt(9.5)
                r.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)
        elif t == "cita":
            p = doc.add_paragraph(str(b["texto"]), style="Quote")
            p.paragraph_format.left_indent = Cm(1.27)
        elif t == "salto_pagina":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif t == "referencias":
            doc.add_heading(str(b.get("titulo", "Referencias")), level=1)
            for e in b["elementos"]:
                p = doc.add_paragraph(str(e))
                p.paragraph_format.left_indent = Cm(1.27)
                p.paragraph_format.first_line_indent = Cm(-1.27)   # sangría francesa (APA)

    doc.core_properties.title = titulo
    doc.core_properties.author = str(desc.get("autor", ""))
    salida.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(salida))
    return salida
