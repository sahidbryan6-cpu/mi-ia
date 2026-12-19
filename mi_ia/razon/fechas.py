"""Razonamiento con fechas: días entre fechas, cuánto falta, día de la semana, edades."""
from __future__ import annotations

import re
from datetime import date

from ..texto import sin_acentos

MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                      "septiembre", "octubre", "noviembre", "diciembre"], 1)}
MESES["setiembre"] = 9
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
FECHA = re.compile(r"(\d{1,2})\s+de\s+(" + "|".join(MESES) + r")(?:\s+(?:de|del)\s+(\d{4}))?|(\d{1,2})/(\d{1,2})/(\d{4})")


def _fechas(t: str, hoy: date) -> list[date]:
    salida = []
    for m in FECHA.finditer(t):
        try:
            if m.group(1):
                salida.append(date(int(m.group(3) or hoy.year), MESES[m.group(2)], int(m.group(1))))
            else:
                salida.append(date(int(m.group(6)), int(m.group(5)), int(m.group(4))))
        except ValueError:
            continue
    if "hoy" in t:
        salida.append(hoy)
    return salida


def _bonita(d: date) -> str:
    nombre_mes = [k for k, v in MESES.items() if v == d.month and k != "setiembre"][0]
    return f"{DIAS[d.weekday()]} {d.day} de {nombre_mes} de {d.year}"


def razonar(texto: str, hoy: date | None = None) -> tuple[str, list[str]] | None:
    hoy = hoy or date.today()
    t = sin_acentos(texto.lower())
    fechas = _fechas(t, hoy)

    edad = re.search(r"(?:naci|nacio|nacido|nacida)\s+(?:en|el)\s+(?:el\s+)?(\d{4})\b", t)
    if edad and not fechas:
        año = int(edad.group(1))
        return (f"Tienes **{hoy.year - año - 1} o {hoy.year - año} años** (según si ya pasó tu cumpleaños este año).",
                [f"Año actual {hoy.year} − año de nacimiento {año} = {hoy.year - año}",
                 "Si tu cumpleaños aún no llega este año, resto 1."])

    if "que dia" in t and fechas:
        d = fechas[0]
        return f"El {d.day}/{d.month}/{d.year} fue (o será) **{DIAS[d.weekday()]}**.", [f"Fecha completa: {_bonita(d)}"]

    if ("falta" in t or "quedan" in t) and fechas:
        d = fechas[0]
        if d < hoy and not re.search(r"\d{4}", t):
            d = d.replace(year=hoy.year + 1)
        dias = (d - hoy).days
        pasos = [f"Hoy es {_bonita(hoy)}", f"Fecha objetivo: {_bonita(d)}", f"Diferencia: {dias} días"]
        if dias >= 7:
            sem, resto = divmod(dias, 7)
            pasos.append(f"= {sem} semana{'s' * (sem != 1)} y {resto} día{'s' * (resto != 1)}")
        return (f"Faltan **{dias} días**." if dias >= 0 else f"Esa fecha ya pasó hace {-dias} días."), pasos

    if len(fechas) >= 2 and ("dias" in t or "entre" in t or "cuanto tiempo" in t):
        a, b = sorted(fechas[:2])
        dias = (b - a).days
        años = b.year - a.year - ((b.month, b.day) < (a.month, a.day))
        return (f"Entre esas fechas hay **{dias} días** (unos {años} año{'s' * (años != 1)}, {dias // 7} semanas).",
                [f"Desde: {_bonita(a)}", f"Hasta: {_bonita(b)}", f"Resto las fechas: {dias} días"])
    return None
