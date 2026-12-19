"""Archivos de Mi IA: guardar lo que sube el usuario, abrirlo para verlo y crear archivos nuevos.

Formatos que abre: imágenes (png, jpg, webp, gif, bmp), texto (txt, md, py, js, html, css, json, log),
CSV/TSV (con estadísticas y gráfica), PDF (texto) y Word (.docx).
Formatos que crea: .md, .txt, .html, .docx, .csv y .png (gráficas).
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import config

IMAGENES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
TEXTOS = {".txt", ".md", ".py", ".js", ".ts", ".html", ".css", ".json", ".log", ".xml", ".yml", ".yaml", ".ini", ".java", ".c", ".cpp"}
TABLAS = {".csv", ".tsv"}
PERMITIDOS = IMAGENES | TEXTOS | TABLAS | {".pdf", ".docx"}
MAX_TEXTO = 1_000_000_000  # sin límite práctico
NOMBRE_SEGURO = re.compile(r"[^\w.\- ]+")
ID_VALIDO = re.compile(r"^[0-9a-f]{32}\.[a-z0-9]{1,5}$")


def carpeta() -> Path:
    config.ARCHIVOS.mkdir(parents=True, exist_ok=True)
    return config.ARCHIVOS


def ruta_de(id_: str) -> Path | None:
    """Solo acepta ids generados aquí (evita leer archivos fuera de la carpeta)."""
    if not ID_VALIDO.match(id_ or ""):
        return None
    ruta = carpeta() / id_
    return ruta if ruta.is_file() else None


def meta(id_: str) -> dict:
    m = carpeta() / f"{id_}.json"
    return json.loads(m.read_text(encoding="utf-8")) if m.exists() else {"nombre": id_}


def guardar(nombre: str, datos: bytes, origen: str = "subido") -> dict:
    nombre = NOMBRE_SEGURO.sub("_", Path(nombre).name)[:120] or "archivo"
    ext = Path(nombre).suffix.lower()
    if ext not in PERMITIDOS:
        raise ValueError(f"No sé abrir archivos {ext or 'sin extensión'}. Acepto: {', '.join(sorted(PERMITIDOS))}")
    if len(datos) > config.MAX_SUBIDA_MB * 1024 * 1024:
        raise ValueError(f"El archivo pasa de {config.MAX_SUBIDA_MB} MB.")
    id_ = f"{uuid.uuid4().hex}{ext}"
    (carpeta() / id_).write_bytes(datos)
    info = {"id": id_, "nombre": nombre, "bytes": len(datos), "origen": origen, "fecha": datetime.now().isoformat(timespec="seconds")}
    (carpeta() / f"{id_}.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return {**info, "url": f"/archivos/{id_}", "tipo": tipo_de(ext)}


# Lo que el asistente de la versión 7 puede crear y la página ofrece para descargar (no se abren en el visor).
CREADOS = PERMITIDOS | {".xlsx", ".pptx", ".svg", ".mp4", ".webm", ".mp3", ".wav", ".srt", ".vtt", ".stl", ".scad",
                        ".blend", ".zip", ".glb"}


def guardar_creado(ruta: Path) -> dict:
    """Registra una copia de un archivo creado por el asistente para mostrarlo en el chat con enlace."""
    ruta = Path(ruta)
    ext = ruta.suffix.lower()
    if ext not in CREADOS:
        raise ValueError(f"No ofrezco archivos {ext or 'sin extensión'} para descargar.")
    if ruta.stat().st_size > config.MAX_SUBIDA_MB * 1024 * 1024:
        raise ValueError(f"El archivo pasa de {config.MAX_SUBIDA_MB} MB.")
    nombre = NOMBRE_SEGURO.sub("_", ruta.name)[:120] or f"archivo{ext}"
    id_ = f"{uuid.uuid4().hex}{ext}"
    datos = ruta.read_bytes()
    (carpeta() / id_).write_bytes(datos)
    info = {"id": id_, "nombre": nombre, "bytes": len(datos), "origen": "asistente", "ruta_original": str(ruta),
            "fecha": datetime.now().isoformat(timespec="seconds")}
    (carpeta() / f"{id_}.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return {**info, "url": f"/archivos/{id_}", "tipo": tipo_de(ext)}


def tipo_de(ext: str) -> str:
    ext = ext.lower()
    if ext in IMAGENES:
        return "imagen"
    if ext in TABLAS:
        return "tabla"
    if ext == ".pdf":
        return "pdf"
    if ext == ".docx":
        return "word"
    return "texto"


# ---------------------------------------------------------------- abrir
@dataclass
class Contenido:
    id: str
    nombre: str
    tipo: str
    texto: str = ""
    vista: dict = field(default_factory=dict)       # lo que la página muestra
    datos: dict = field(default_factory=dict)       # medidas (páginas, filas, palabras…)


def _decodificar(b: bytes) -> str:
    for cod in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return b.decode(cod)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


def abrir(id_: str) -> Contenido:
    ruta = ruta_de(id_)
    if ruta is None:
        raise FileNotFoundError("Ese archivo ya no existe.")
    tipo = tipo_de(ruta.suffix)
    c = Contenido(id_, meta(id_).get("nombre", id_), tipo)
    if tipo == "imagen":
        c.vista = {"tipo": "imagen", "url": f"/archivos/{id_}"}
    elif tipo == "tabla":
        _abrir_tabla(ruta, c)
    elif tipo == "pdf":
        _abrir_pdf(ruta, c)
    elif tipo == "word":
        _abrir_docx(ruta, c)
    else:
        c.texto = _decodificar(ruta.read_bytes())[:MAX_TEXTO]
        lenguaje = ruta.suffix.lstrip(".")
        c.vista = {"tipo": "codigo" if lenguaje not in {"txt", "md", "log"} else "texto", "lenguaje": lenguaje,
                   "contenido": c.texto[:60_000]}
    if c.texto and tipo != "tabla":
        c.datos.setdefault("palabras", len(c.texto.split()))
        c.datos.setdefault("lineas", c.texto.count("\n") + 1)
    return c


def _abrir_pdf(ruta: Path, c: Contenido) -> None:
    from pypdf import PdfReader
    lector = PdfReader(str(ruta))
    paginas = []
    for i, p in enumerate(lector.pages):
        paginas.append(f"[Página {i + 1}]\n{(p.extract_text() or '').strip()}")
    c.texto = "\n\n".join(paginas)[:MAX_TEXTO]
    c.datos["paginas"] = len(lector.pages)
    c.vista = {"tipo": "pdf", "url": f"/archivos/{c.id}", "contenido": c.texto[:60_000]}
    if not c.texto.replace("[Página", "").strip(" \n]0123456789"):
        c.datos["aviso"] = "El PDF parece escaneado (solo imágenes): no tiene texto que pueda leer."


def _abrir_docx(ruta: Path, c: Contenido) -> None:
    import docx
    doc = docx.Document(str(ruta))
    partes = []
    for p in doc.paragraphs:
        if p.text.strip():
            nivel = p.style.name.replace("Heading ", "") if p.style.name.startswith("Heading") else None
            partes.append(("#" * int(nivel) + " " if nivel and nivel.isdigit() else "") + p.text)
    for t in doc.tables:
        for fila in t.rows:
            partes.append(" | ".join(celda.text for celda in fila.cells))
    c.texto = "\n\n".join(partes)[:MAX_TEXTO]
    c.datos["parrafos"] = len(doc.paragraphs)
    c.datos["tablas"] = len(doc.tables)
    c.vista = {"tipo": "documento", "contenido": c.texto[:60_000]}


def _abrir_tabla(ruta: Path, c: Contenido) -> None:
    import pandas as pd
    texto = _decodificar(ruta.read_bytes())
    try:
        dialecto = csv.Sniffer().sniff(texto[:5000], delimiters=",;\t|")
        sep = dialecto.delimiter
    except csv.Error:
        sep = "\t" if ruta.suffix == ".tsv" else ","
    df = pd.read_csv(io.StringIO(texto), sep=sep)
    numericas = df.select_dtypes("number")
    resumen = []
    for col in numericas.columns[:12]:
        s = numericas[col].dropna()
        if len(s):
            resumen.append({"columna": str(col), "media": round(float(s.mean()), 3), "mínimo": round(float(s.min()), 3),
                            "máximo": round(float(s.max()), 3), "suma": round(float(s.sum()), 3)})
    c.datos.update({"filas": int(len(df)), "columnas": [str(x) for x in df.columns], "vacios": int(df.isna().sum().sum())})
    c.texto = df.head(200).to_csv(index=False)
    c.vista = {"tipo": "tabla", "columnas": [str(x) for x in df.columns],
               "filas": json.loads(df.head(100).to_json(orient="values", force_ascii=False)), "resumen": resumen}
    if len(numericas.columns):
        grafica = grafica_tabla(df, Path(c.nombre).stem)
        if grafica:
            c.vista["grafica"] = grafica["url"]


def grafica_tabla(df, titulo: str) -> dict | None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    numericas = df.select_dtypes("number").iloc[:, :4]
    if numericas.empty:
        return None
    etiquetas = df.select_dtypes(exclude="number")
    eje = etiquetas.iloc[:, 0].astype(str).tolist() if not etiquetas.empty else list(range(1, len(df) + 1))
    plt.style.use("dark_background")
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=110)
    colores = ["#22d3ee", "#f472b6", "#a78bfa", "#facc15"]
    if len(df) <= 25:
        ancho = 0.8 / len(numericas.columns)
        for i, col in enumerate(numericas.columns):
            ax.bar([x + i * ancho for x in range(len(df))], numericas[col], ancho, label=str(col), color=colores[i])
        ax.set_xticks([x + 0.4 - ancho / 2 for x in range(len(df))], [str(e)[:12] for e in eje], rotation=35, ha="right")
    else:
        for i, col in enumerate(numericas.columns):
            ax.plot(numericas[col].values, label=str(col), color=colores[i], linewidth=1.6)
    ax.set_title(titulo)
    ax.grid(alpha=0.2)
    ax.legend()
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return guardar(f"grafica-{titulo}.png", buf.getvalue(), "creado")


# ---------------------------------------------------------------- crear
def _md_a_html(md: str, titulo: str) -> str:
    cuerpo = []
    for bloque in md.split("\n\n"):
        b = html.escape(bloque.strip())
        if not b:
            continue
        b = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", b)
        b = re.sub(r"\[(.+?)\]\((https://[^\s)]+)\)", r'<a href="\2">\1</a>', b)
        if b.startswith("# "):
            cuerpo.append(f"<h1>{b[2:]}</h1>")
        elif b.startswith("## "):
            cuerpo.append(f"<h2>{b[3:]}</h2>")
        elif b.startswith("- "):
            cuerpo.append("<ul>" + "".join(f"<li>{x[2:]}</li>" for x in b.split("\n")) + "</ul>")
        else:
            cuerpo.append(f"<p>{b.replace(chr(10), '<br>')}</p>")
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>{html.escape(titulo)}</title>
<style>body{{font-family:Georgia,serif;max-width:760px;margin:40px auto;padding:0 20px;line-height:1.7;color:#1f2430}}
h1{{font-family:system-ui;border-bottom:3px solid #22d3ee;padding-bottom:8px}}h2{{font-family:system-ui;color:#0e7490;margin-top:32px}}
a{{color:#be185d}}.pie{{margin-top:40px;font-size:.85em;color:#667}}</style></head><body>{''.join(cuerpo)}
<p class="pie">Creado por Mi IA · {datetime.now():%d/%m/%Y %H:%M}</p></body></html>"""


def _md_a_docx(md: str) -> bytes:
    import docx
    from docx.shared import Pt, RGBColor
    doc = docx.Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(11)
    for bloque in md.split("\n\n"):
        b = bloque.strip()
        if not b:
            continue
        if b.startswith("# "):
            doc.add_heading(b[2:], 0)
        elif b.startswith("## "):
            doc.add_heading(b[3:], 1)
        elif b.startswith("- "):
            for linea in b.split("\n"):
                doc.add_paragraph(re.sub(r"\*\*|\[|\]\(.*?\)", "", linea[2:]), style="List Bullet")
        else:
            p = doc.add_paragraph()
            for i, trozo in enumerate(re.split(r"\*\*(.+?)\*\*", re.sub(r"\[(.+?)\]\((.+?)\)", r"\1 (\2)", b))):
                run = p.add_run(trozo)
                run.bold = i % 2 == 1
    pie = doc.add_paragraph(f"Creado por Mi IA · {datetime.now():%d/%m/%Y %H:%M}")
    pie.runs[0].font.size = Pt(8)
    pie.runs[0].font.color.rgb = RGBColor(0x66, 0x66, 0x77)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _md_a_pdf(md: str, titulo: str) -> bytes:
    """PDF de texto con páginas A4, escrito con matplotlib (sin librerías de PDF extra)."""
    import textwrap

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    lineas: list[tuple[str, float, str]] = []  # texto, tamaño, peso
    for bloque in md.split("\n\n"):
        b = re.sub(r"\*\*(.+?)\*\*", r"\1", re.sub(r"\[(.+?)\]\((.+?)\)", r"\1 (\2)", bloque.strip()))
        if not b:
            continue
        if b.startswith("# "):
            lineas += [(t, 17, "bold") for t in textwrap.wrap(b[2:], 55)] + [("", 8, "normal")]
        elif b.startswith("## "):
            lineas += [("", 6, "normal")] + [(t, 13, "bold") for t in textwrap.wrap(b[3:], 70)]
        else:
            for parrafo in b.split("\n"):
                prefijo = "•  " if parrafo.startswith("- ") else ""
                lineas += [(t, 10.5, "normal") for t in textwrap.wrap(prefijo + parrafo.lstrip("- "), 92,
                                                                     subsequent_indent="   " if prefijo else "")]
            lineas.append(("", 5, "normal"))
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        y, fig = 0.0, None
        for texto, tam, peso in lineas:
            if fig is None or y < 0.07:
                if fig is not None:
                    pdf.savefig(fig)
                    plt.close(fig)
                fig = plt.figure(figsize=(8.27, 11.69))
                fig.text(0.5, 0.03, f"{titulo} · Mi IA", ha="center", fontsize=7, color="#778")
                y = 0.94
            fig.text(0.08, y, texto, fontsize=tam, fontweight=peso, va="top", family="DejaVu Sans")
            y -= tam * 1.55 / 842
        if fig is not None:
            pdf.savefig(fig)
            plt.close(fig)
    return buf.getvalue()


def crear(titulo: str, markdown: str, formato: str = "md", filas: list[list] | None = None) -> dict:
    """Guarda el contenido en el formato pedido y devuelve sus datos (con la url para descargar)."""
    base = re.sub(r"[^\w\- ]+", "", titulo).strip().replace(" ", "-")[:60] or "documento"
    formato = formato.lower().lstrip(".")
    if formato == "html":
        datos = _md_a_html(markdown, titulo).encode()
    elif formato == "docx":
        datos = _md_a_docx(markdown)
    elif formato == "pdf":
        datos = _md_a_pdf(markdown, titulo)
    elif formato == "csv":
        buf = io.StringIO()
        csv.writer(buf).writerows(filas or [[linea] for linea in markdown.splitlines() if linea.strip()])
        datos = buf.getvalue().encode("utf-8-sig")
    elif formato == "txt":
        datos = re.sub(r"\*\*|^#+ ", "", markdown, flags=re.M).encode()
    else:
        formato = "md"
        datos = markdown.encode()
    return guardar(f"{base}.{formato}", datos, "creado")
