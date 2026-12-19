"""Crear hojas de Excel (.xlsx) desde una descripción en JSON, con fórmulas reales y verificación.

Ejemplo:

    {"hojas": [{"nombre": "Ventas", "encabezados": ["Mes", "Importe"],
                "filas": [["Enero", 449.5], ["Febrero", 539.4]],
                "formatos": {"B": "moneda"}, "anchos": {"A": 14},
                "totales": {"columnas": ["B"], "funcion": "SUM", "etiqueta": "Total"},
                "formulas": {"D2": "=B2*0.16"},
                "grafica": {"tipo": "barras", "titulo": "Ventas por mes", "categorias": "A2:A3", "valores": "B1:B3", "celda": "E2"}}]}

Reglas que se aplican solas: encabezado en negritas con fondo, primera fila congelada, filtro, anchos
calculados, números como números (no como texto). Las fórmulas se escriben como fórmulas de Excel (en
inglés: SUM, AVERAGE, IF…), así funcionan en cualquier Excel; LibreOffice las recalcula para comprobarlas.
"""
from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import column_index_from_string, get_column_letter

FORMATOS = {"moneda": '"$"#,##0.00', "porcentaje": "0.0%", "entero": "#,##0", "decimal": "#,##0.00", "fecha": "dd/mm/yyyy", "texto": "@"}
FUNCIONES_ES = {"SUMA": "SUM", "PROMEDIO": "AVERAGE", "SI": "IF", "CONTAR": "COUNT", "CONTARA": "COUNTA", "MAX": "MAX", "MIN": "MIN",
                "REDONDEAR": "ROUND", "BUSCARV": "VLOOKUP", "SUMAR.SI": "SUMIF", "CONTAR.SI": "COUNTIF", "HOY": "TODAY", "Y": "AND", "O": "OR"}


class ErrorHoja(ValueError):
    pass


def a_ingles(formula: str) -> str:
    """El modelo a veces escribe fórmulas en español (=SUMA(B2:B5;…)). Excel guarda los nombres en inglés y con comas."""
    def cambiar(m):
        return FUNCIONES_ES.get(m.group(1).upper(), m.group(1)) + "("
    f = re.sub(r"([A-Za-zÁÉÍÓÚáéíóú.]+)\(", cambiar, formula)
    return f.replace(";", ",") if f.startswith("=") else f


def _numero(v):
    """'1,234.50' o '$450' escritos como texto se guardan como número."""
    if isinstance(v, str):
        s = v.strip().replace("$", "").replace(",", "")
        if re.fullmatch(r"-?\d+(\.\d+)?", s):
            return float(s) if "." in s else int(s)
        if re.fullmatch(r"-?\d+(\.\d+)?%", s):
            return float(s[:-1]) / 100
    return v


FUNCIONES_TOTAL = {"suma": "SUM", "sum": "SUM", "total": "SUM", "promedio": "AVERAGE", "average": "AVERAGE", "media": "AVERAGE",
                   "max": "MAX", "maximo": "MAX", "máximo": "MAX", "min": "MIN", "minimo": "MIN", "mínimo": "MIN",
                   "contar": "COUNT", "count": "COUNT"}


def _columna(ref, encabezados: list) -> str | None:
    """Acepta la letra de la columna ("B") o el nombre del encabezado ("Monto"), como lo escriba el modelo."""
    texto = str(ref).strip()
    if re.fullmatch(r"[A-Za-z]{1,3}", texto) and texto.lower() not in {str(e).strip().lower() for e in encabezados}:
        return texto.upper()
    for j, e in enumerate(encabezados, start=1):
        if str(e).strip().lower() == texto.lower():
            return get_column_letter(j)
    return None


def normalizar(desc: dict) -> tuple[dict, list[str]]:
    """Corrige lo que un modelo pequeño suele escribir distinto: columnas por nombre de encabezado y
    totales como {"Monto": "suma"}. Devuelve la descripción corregida y los problemas que no se pueden corregir."""
    problemas = []
    if not isinstance(desc, dict) or not isinstance(desc.get("hojas"), list):
        return desc, problemas
    salida = {**desc, "hojas": []}
    for i, h in enumerate(desc["hojas"]):
        if not isinstance(h, dict):
            problemas.append(f"Hoja {i + 1}: debe ser un objeto")
            continue
        h = dict(h)
        n = h.get("nombre", f"Hoja{i + 1}")
        enc = h.get("encabezados") or []
        for campo in ("formatos", "anchos"):
            if isinstance(h.get(campo), dict):
                nuevo = {}
                for ref, valor in h[campo].items():
                    letra = _columna(ref, enc)
                    if letra:
                        nuevo[letra] = valor
                    else:
                        problemas.append(f"Hoja '{n}': en '{campo}', '{ref}' no es una columna (usa la letra, como B, o el encabezado exacto)")
                h[campo] = nuevo
        tot = h.get("totales")
        if isinstance(tot, dict):
            if "columnas" not in tot:   # {"Monto": "suma", "Cantidad": "promedio"}
                columnas, funcion = [], "SUM"
                for ref, f in tot.items():
                    if ref in ("etiqueta", "funcion"):
                        continue
                    columnas.append(ref)
                    funcion = FUNCIONES_TOTAL.get(str(f).lower(), str(f).upper())
                tot = {"columnas": columnas, "funcion": tot.get("funcion", funcion), "etiqueta": tot.get("etiqueta", "Total")}
            letras = []
            for ref in tot.get("columnas", []):
                letra = _columna(ref, enc)
                if letra:
                    letras.append(letra)
                else:
                    problemas.append(f"Hoja '{n}': en 'totales', '{ref}' no es una columna")
            funcion = FUNCIONES_TOTAL.get(str(tot.get("funcion", "SUM")).lower(), str(tot.get("funcion", "SUM")).upper())
            h["totales"] = {**tot, "columnas": letras, "funcion": funcion}
        salida["hojas"].append(h)
    return salida, problemas


def validar(desc: dict) -> list[str]:
    desc, problemas = normalizar(desc)
    hojas = desc.get("hojas") if isinstance(desc, dict) else None
    if not hojas:
        return ["Falta 'hojas'"]
    nombres = set()
    for i, h in enumerate(hojas):
        n = str(h.get("nombre", f"Hoja{i + 1}"))
        if len(n) > 31 or re.search(r"[\\/*?:\[\]]", n):
            problemas.append(f"Hoja {i + 1}: el nombre '{n}' no es válido en Excel (máximo 31 caracteres, sin \\ / * ? : [ ])")
        if n in nombres:
            problemas.append(f"Hoja {i + 1}: nombre repetido '{n}'")
        nombres.add(n)
        enc = h.get("encabezados") or []
        for j, f in enumerate(h.get("filas") or []):
            if enc and len(f) > len(enc):
                problemas.append(f"Hoja '{n}': la fila {j + 1} tiene más celdas que encabezados")
                break
        for celda in (h.get("formulas") or {}):
            if not re.fullmatch(r"[A-Z]{1,3}[1-9]\d*", celda):
                problemas.append(f"Hoja '{n}': '{celda}' no es una celda válida")
    return problemas


def crear_excel(desc: dict, salida: str | Path) -> Path:
    problemas = validar(desc)
    if problemas:
        raise ErrorHoja("No construí la hoja: " + "; ".join(problemas))
    desc, _ = normalizar(desc)
    libro = Workbook()
    libro.remove(libro.active)
    for i, h in enumerate(desc["hojas"]):
        ws = libro.create_sheet(str(h.get("nombre", f"Hoja{i + 1}")))
        enc = h.get("encabezados") or []
        filas = h.get("filas") or []
        if enc:
            ws.append(enc)
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", start_color="1F4E78")
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for f in filas:
            ws.append([a_ingles(v) if isinstance(v, str) and v.startswith("=") else _numero(v) for v in f])
        ultima = ws.max_row
        tot = h.get("totales")
        if tot and filas:
            fila_tot = ultima + 1
            ws.cell(fila_tot, 1, tot.get("etiqueta", "Total")).font = Font(bold=True)
            for col in tot.get("columnas", []):
                c = ws[f"{col}{fila_tot}"]
                c.value = f"={tot.get('funcion', 'SUM')}({col}2:{col}{ultima})"
                c.font = Font(bold=True)
        for celda, formula in (h.get("formulas") or {}).items():
            ws[celda] = a_ingles(str(formula))
        for col, fmt in (h.get("formatos") or {}).items():
            numero = FORMATOS.get(fmt, fmt)
            for c in ws[col][1:]:
                c.number_format = numero
        anchos = h.get("anchos") or {}
        for j in range(1, ws.max_column + 1):
            letra = get_column_letter(j)
            if letra in anchos:
                ws.column_dimensions[letra].width = float(anchos[letra])
            else:
                largo = max((len(str(c.value)) for c in ws[letra] if c.value is not None and not str(c.value).startswith("=")), default=8)
                ws.column_dimensions[letra].width = min(50, max(10, largo + 2))
        if enc:
            ws.freeze_panes = h.get("congelar", "A2")
            if h.get("filtro", True) and filas:
                ws.auto_filter.ref = f"A1:{get_column_letter(len(enc))}{ultima}"
        g = h.get("grafica")
        if g:
            _grafica(ws, g)
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    libro.save(str(salida))
    return salida


def _rango(ws, texto: str) -> Reference:
    m = re.fullmatch(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", texto.replace("$", ""))
    if not m:
        raise ErrorHoja(f"Rango inválido para la gráfica: {texto}")
    return Reference(ws, min_col=column_index_from_string(m.group(1)), min_row=int(m.group(2)),
                     max_col=column_index_from_string(m.group(3)), max_row=int(m.group(4)))


def _grafica(ws, g: dict) -> None:
    tipo = g.get("tipo", "barras")
    graf = {"barras": BarChart, "lineas": LineChart, "pastel": PieChart}.get(tipo, BarChart)()
    graf.title = g.get("titulo", "")
    graf.add_data(_rango(ws, g["valores"]), titles_from_data=True)
    graf.set_categories(_rango(ws, g["categorias"]))
    if tipo != "pastel":
        graf.y_axis.title = g.get("eje_y", "")
        graf.x_axis.title = g.get("eje_x", "")
    graf.width, graf.height = 16, 8
    ws.add_chart(graf, g.get("celda", "E2"))
