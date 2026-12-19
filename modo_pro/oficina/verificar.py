"""Comprobar que un archivo de Office está bien: abre, tiene lo que debe y se ve bien.

Un archivo "terminado" no es el que se guardó, es el que se comprobó:
1. Abre sin error con su biblioteca (python-docx, openpyxl, python-pptx).
2. Se extrae su texto y se cuentan sus partes (títulos, tablas, imágenes, hojas, fórmulas, diapositivas).
3. Si hay LibreOffice: se convierte a PDF (y la primera página a PNG con pdftoppm) para revisarlo a la vista,
   y en Excel se recalculan las fórmulas para detectar #REF!, #DIV/0!, #NAME? y demás errores.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

ERRORES_EXCEL = ("#REF!", "#DIV/0!", "#NAME?", "#VALUE!", "#N/A", "#NUM!", "#NULL!")


@dataclass
class Revision:
    ruta: str
    ok: bool
    tipo: str
    conteo: dict = field(default_factory=dict)
    problemas: list[str] = field(default_factory=list)
    pdf: str = ""
    imagen: str = ""
    texto: str = ""

    def resumen(self) -> str:
        partes = ", ".join(f"{v} {k}" for k, v in self.conteo.items())
        estado = "bien" if self.ok else "con problemas: " + "; ".join(self.problemas)
        extra = f" Vista previa: {self.imagen}." if self.imagen else ""
        return f"{Path(self.ruta).name}: {estado}. Contiene {partes}.{extra}"


def texto_docx(ruta: str | Path) -> str:
    """Texto de un .docx sin dependencias (sirve también para indexar en la memoria)."""
    with zipfile.ZipFile(ruta) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    return re.sub(r"<[^>]+>", "", xml).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").strip()


RUTAS_WINDOWS = [r"C:\Program Files\LibreOffice\program\soffice.exe", r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"]


def soffice(rutas_extra: list[str] | None = None) -> str:
    """LibreOffice. En Windows el instalador NO lo pone en el PATH: se busca también en Archivos de programa."""
    encontrado = shutil.which("soffice") or shutil.which("libreoffice")
    if encontrado:
        return encontrado
    for r in (rutas_extra if rutas_extra is not None else RUTAS_WINDOWS):
        if Path(r).is_file():
            return r
    return ""


def convertir(ruta: Path, formato: str, carpeta: Path, segundos: int = 180) -> Path | None:
    exe = soffice()
    if not exe:
        return None
    perfil = Path(tempfile.mkdtemp(prefix="lo_perfil_"))
    try:
        subprocess.run([exe, f"-env:UserInstallation=file:///{perfil.as_posix().lstrip('/')}", "--headless",
                        "--convert-to", formato, "--outdir", str(carpeta), str(ruta)],
                       capture_output=True, timeout=segundos, check=False)
    except (subprocess.TimeoutExpired, OSError):
        return None
    finally:
        shutil.rmtree(perfil, ignore_errors=True)
    destino = carpeta / (ruta.stem + "." + formato.split(":")[0])
    return destino if destino.exists() else None


def vista_previa(pdf: Path, salida_base: Path) -> Path | None:
    if not shutil.which("pdftoppm"):
        return None
    subprocess.run(["pdftoppm", "-png", "-r", "60", "-f", "1", "-l", "1", str(pdf), str(salida_base)],
                   capture_output=True, timeout=60, check=False)
    candidatos = sorted(salida_base.parent.glob(salida_base.name + "*.png"))
    return candidatos[0] if candidatos else None


def revisar(ruta: str | Path, esperado: dict | None = None, visual: bool = True, carpeta_previas: str | Path | None = None) -> Revision:
    """`esperado`: por ejemplo {"texto": ["Introducción"], "tablas": 1, "diapositivas": 5, "hojas": ["Ventas"]}."""
    ruta = Path(ruta)
    esperado = esperado or {}
    ext = ruta.suffix.lower()
    rev = Revision(str(ruta), True, ext.lstrip("."))
    if not ruta.is_file() or ruta.stat().st_size == 0:
        rev.ok, rev.problemas = False, ["el archivo no existe o está vacío"]
        return rev
    try:
        if ext == ".docx":
            from docx import Document
            d = Document(str(ruta))
            rev.texto = "\n".join(p.text for p in d.paragraphs)
            rev.conteo = {"párrafos": sum(1 for p in d.paragraphs if p.text.strip()),
                          "títulos": sum(1 for p in d.paragraphs if p.style.name.startswith("Heading")),
                          "tablas": len(d.tables), "imágenes": len(d.inline_shapes)}
        elif ext == ".xlsx":
            from openpyxl import load_workbook
            lb = load_workbook(str(ruta))
            formulas = sum(1 for ws in lb for fila in ws.iter_rows() for c in fila if isinstance(c.value, str) and c.value.startswith("="))
            rev.conteo = {"hojas": len(lb.sheetnames), "fórmulas": formulas,
                          "celdas con datos": sum(1 for ws in lb for fila in ws.iter_rows() for c in fila if c.value is not None),
                          "gráficas": sum(len(ws._charts) for ws in lb)}
            rev.texto = " ".join(lb.sheetnames)
            for nombre in esperado.get("hojas", []):
                if nombre not in lb.sheetnames:
                    rev.problemas.append(f"falta la hoja '{nombre}'")
            rev.problemas.extend(problemas_de_calculo(lb))
        elif ext == ".pptx":
            from pptx import Presentation
            p = Presentation(str(ruta))
            textos = [sh.text_frame.text for s in p.slides for sh in s.shapes if sh.has_text_frame]
            rev.texto = "\n".join(textos)
            rev.conteo = {"diapositivas": len(p.slides),
                          "imágenes": sum(1 for s in p.slides for sh in s.shapes if sh.shape_type == 13),
                          "con notas": sum(1 for s in p.slides if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip())}
            fuera = [i + 1 for i, s in enumerate(p.slides) for sh in s.shapes
                     if sh.left is not None and (sh.left + sh.width > p.slide_width + 10 or sh.top + sh.height > p.slide_height + 10)]
            if fuera:
                rev.problemas.append(f"hay elementos que se salen de la diapositiva {sorted(set(fuera))}")
        else:
            rev.problemas.append(f"no sé revisar archivos {ext}")
    except Exception as e:
        rev.ok, rev.problemas = False, [f"no abre: {type(e).__name__}: {e}"]
        return rev

    for t in esperado.get("texto", []):
        if t.lower() not in rev.texto.lower():
            rev.problemas.append(f"no aparece el texto '{t}'")
    for clave in ("tablas", "diapositivas", "imágenes", "títulos"):
        if clave in esperado and rev.conteo.get(clave, 0) < esperado[clave]:
            rev.problemas.append(f"se esperaban al menos {esperado[clave]} {clave} y hay {rev.conteo.get(clave, 0)}")

    if visual and soffice():
        carpeta = Path(carpeta_previas) if carpeta_previas else Path(tempfile.mkdtemp(prefix="previa_"))
        carpeta.mkdir(parents=True, exist_ok=True)
        if ext == ".xlsx":
            recalculado = _recalcular(ruta, carpeta)
            if recalculado:
                for err in _errores_formulas(recalculado):
                    rev.problemas.append(err)
        pdf = convertir(ruta, "pdf", carpeta)
        if pdf:
            rev.pdf = str(pdf)
            try:   # páginas reales, como las vería el profesor al imprimir
                from pypdf import PdfReader
                rev.conteo["páginas"] = len(PdfReader(str(pdf)).pages)
            except Exception:
                pass
            img = vista_previa(pdf, carpeta / f"{ruta.stem}_{ext[1:]}_previa")   # informe.docx e informe.pptx no se pisan
            rev.imagen = str(img) if img else ""
        else:
            rev.problemas.append("LibreOffice no pudo convertirlo a PDF (puede estar dañado)")
    rev.ok = not rev.problemas
    return rev


ETIQUETA_CALCULO = re.compile(r"^\s*(sub)?total(es)?\b|^\s*(suma|promedio|media|saldo|balance|gran total)\b", re.I)
REFERENCIA = re.compile(r"\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?")


def problemas_de_calculo(libro) -> list[str]:
    """Errores que LibreOffice no marca porque no son errores de fórmula:
    un total escrito a mano (se queda viejo y suele estar mal) y una fórmula que se cuenta a sí misma."""
    from openpyxl.utils import column_index_from_string
    problemas = []
    for ws in libro:
        for fila in ws.iter_rows():
            for c in fila:
                v = c.value
                if isinstance(v, str) and ETIQUETA_CALCULO.match(v):
                    vecina = ws.cell(row=c.row, column=c.column + 1)
                    if isinstance(vecina.value, (int, float)) and not isinstance(vecina.value, bool):
                        problemas.append(f"'{ws.title}'!{vecina.coordinate}: «{v.strip()}» es un número escrito a mano "
                                         f"({vecina.value}); debe ser una fórmula o una referencia al cálculo")
                if isinstance(v, str) and v.startswith("="):
                    for m in REFERENCIA.finditer(v.split("!")[-1]):
                        c1, f1, c2, f2 = m.group(1), int(m.group(2)), m.group(3) or m.group(1), int(m.group(4) or m.group(2))
                        try:
                            dentro = (column_index_from_string(c1) <= c.column <= column_index_from_string(c2)) and f1 <= c.row <= f2
                        except ValueError:
                            continue
                        if dentro and "!" not in v:
                            problemas.append(f"'{ws.title}'!{c.coordinate}: la fórmula {v} se incluye a sí misma (referencia circular)")
                            break
        formulas = {}
        for fila in ws.iter_rows():
            for c in fila:
                if isinstance(c.value, str) and c.value.startswith("=") and len(c.value) > 6:
                    formulas.setdefault(c.value.replace(" ", "").upper(), []).append(c.coordinate)
        for f, celdas in formulas.items():
            if len(celdas) > 1:
                problemas.append(f"'{ws.title}': la misma fórmula {f} está repetida en {', '.join(celdas)} (sobra una)")
    return problemas


def _recalcular(ruta: Path, carpeta: Path) -> Path | None:
    """LibreOffice abre el libro, calcula todas las fórmulas y lo guarda con los valores."""
    copia_dir = carpeta / "recalculado"
    copia_dir.mkdir(parents=True, exist_ok=True)
    return convertir(ruta, "xlsx:Calc MS Excel 2007 XML", copia_dir)


def _errores_formulas(ruta: Path) -> list[str]:
    from openpyxl import load_workbook
    lb = load_workbook(str(ruta), data_only=True)
    errores = []
    for ws in lb:
        for fila in ws.iter_rows():
            for c in fila:
                if isinstance(c.value, str) and c.value in ERRORES_EXCEL:
                    errores.append(f"la celda {ws.title}!{c.coordinate} da {c.value}")
    return errores[:10]


def valores_calculados(ruta: str | Path, carpeta: str | Path | None = None) -> dict:
    """Valores de las celdas con fórmula después de recalcular con LibreOffice (para comprobar resultados)."""
    ruta = Path(ruta)
    carpeta = Path(carpeta) if carpeta else Path(tempfile.mkdtemp(prefix="recalc_"))
    rec = _recalcular(ruta, carpeta)
    if not rec:
        return {}
    from openpyxl import load_workbook
    con_formulas = load_workbook(str(ruta))
    valores = load_workbook(str(rec), data_only=True)
    salida = {}
    for ws in con_formulas:
        for fila in ws.iter_rows():
            for c in fila:
                if isinstance(c.value, str) and c.value.startswith("="):
                    salida[f"{ws.title}!{c.coordinate}"] = valores[ws.title][c.coordinate].value
    return salida
