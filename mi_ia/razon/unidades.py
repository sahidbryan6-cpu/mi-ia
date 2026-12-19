"""Conversión de unidades con explicación (tablas propias)."""
from __future__ import annotations

import re

from ..texto import sin_acentos
from .aritmetica import fmt

# magnitud → {nombre: (factor a la unidad base, nombres alternativos)}
UNIDADES = {
    "longitud": {"metro": (1, "m,metros"), "kilometro": (1000, "km,kilometros"), "centimetro": (0.01, "cm,centimetros"),
                 "milimetro": (0.001, "mm,milimetros"), "milla": (1609.344, "millas,mi"), "pie": (0.3048, "pies,ft"),
                 "pulgada": (0.0254, "pulgadas,in"), "yarda": (0.9144, "yardas,yd")},
    "masa": {"kilogramo": (1, "kg,kilos,kilo,kilogramos"), "gramo": (0.001, "g,gramos,gr"),
             "miligramo": (1e-6, "mg,miligramos"), "libra": (0.45359237, "libras,lb,lbs"),
             "onza": (0.028349523, "onzas,oz"), "tonelada": (1000, "toneladas,t")},
    "tiempo": {"segundo": (1, "s,seg,segundos"), "minuto": (60, "min,minutos"), "hora": (3600, "h,horas"),
               "dia": (86400, "dias"), "semana": (604800, "semanas"), "año": (31557600, "años,anos,ano")},
    "volumen": {"litro": (1, "l,litros"), "mililitro": (0.001, "ml,mililitros"), "galon": (3.785411784, "galones,gal"),
                "metro cubico": (1000, "m3,metros cubicos"), "taza": (0.24, "tazas")},
    "velocidad": {"km/h": (1 / 3.6, "kmh,kilometros por hora"), "m/s": (1, "metros por segundo"),
                  "mph": (0.44704, "millas por hora"), "nudo": (0.514444, "nudos")},
    "datos": {"byte": (1, "bytes,b"), "kilobyte": (1024, "kb,kilobytes"), "megabyte": (1024**2, "mb,megas,megabytes"),
              "gigabyte": (1024**3, "gb,gigas,gigabytes"), "terabyte": (1024**4, "tb,teras,terabytes")},
    "area": {"metro cuadrado": (1, "m2,metros cuadrados"), "hectarea": (10000, "hectareas,ha"),
             "kilometro cuadrado": (1e6, "km2,kilometros cuadrados"), "acre": (4046.8564, "acres")},
}
TEMPERATURA = {"celsius": "c,celsius,centigrados,°c", "fahrenheit": "f,fahrenheit,°f", "kelvin": "k,kelvin"}

_ALIAS: dict[str, tuple[str, str]] = {}
for _mag, _tabla in UNIDADES.items():
    for _nombre, (_f, _otros) in _tabla.items():
        for _a in [_nombre, *_otros.split(",")]:
            _ALIAS[_a] = (_mag, _nombre)
for _nombre, _otros in TEMPERATURA.items():
    for _a in [_nombre, *_otros.split(",")]:
        _ALIAS[_a] = ("temperatura", _nombre)

PATRON = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*(.+?)\s+(?:a|en|para|to)\s+(.+?)\s*[?.!]*$")


ACENTOS = {"kilometro": "kilómetro", "centimetro": "centímetro", "milimetro": "milímetro", "metro cubico": "metro cúbico",
           "galon": "galón", "dia": "día", "hectarea": "hectárea", "kilometro cuadrado": "kilómetro cuadrado"}
SIN_PLURAL = {"km/h", "m/s", "mph", "celsius", "fahrenheit", "kelvin"}


def nombre(unidad: str, valor: float) -> str:
    """Nombre bonito con tilde y plural: 5 kilómetros, 1 milla, 2 metros cúbicos."""
    n = ACENTOS.get(unidad, unidad)
    if abs(valor) == 1 or unidad in SIN_PLURAL:
        return n
    primera, _, resto = n.partition(" ")
    plural = primera + ("es" if primera.endswith(("n", "l", "r")) else "s")
    plural = plural.replace("galónes", "galones")
    return f"{plural} {resto + 's' if resto else ''}".strip()


def _unidad(texto: str):
    t = texto.strip().removeprefix("grados ").strip()
    for candidato in (t, t.rstrip("s"), t.replace(" ", "")):
        if candidato in _ALIAS:
            return _ALIAS[candidato]
    return None


def _temperatura(v: float, de: str, a: str) -> tuple[float, list[str]]:
    a_c = {"celsius": lambda x: x, "fahrenheit": lambda x: (x - 32) * 5 / 9, "kelvin": lambda x: x - 273.15}
    desde_c = {"celsius": lambda x: x, "fahrenheit": lambda x: x * 9 / 5 + 32, "kelvin": lambda x: x + 273.15}
    formulas = {"fahrenheit": "°C = (°F − 32) × 5/9", "kelvin": "°C = K − 273.15"}
    pasos = []
    c = a_c[de](v)
    if de != "celsius":
        pasos.append(f"{formulas[de]} → {fmt(round(c, 4))} °C")
    r = desde_c[a](c)
    if a != "celsius":
        inversa = {"fahrenheit": "°F = °C × 9/5 + 32", "kelvin": "K = °C + 273.15"}[a]
        pasos.append(f"{inversa} → {fmt(round(r, 4))}")
    return r, pasos


def convertir(texto: str) -> tuple[str, list[str]] | None:
    t = sin_acentos(texto.lower())
    t = re.sub(r"^(convierte|convertir|pasa|pasar|cuanto(?:s)? (?:son|es|hay en))\s+", "", t)
    m = PATRON.search(t)
    if not m:
        return None
    valor = float(m.group(1).replace(",", "."))
    u1, u2 = _unidad(m.group(2)), _unidad(m.group(3))
    if not u1 or not u2:
        return None
    if u1[0] != u2[0]:
        return f"No se puede convertir {u1[1]} ({u1[0]}) a {u2[1]} ({u2[0]}): miden cosas distintas.", []
    if u1[0] == "temperatura":
        r, pasos = _temperatura(valor, u1[1], u2[1])
    else:
        f1, f2 = UNIDADES[u1[0]][u1[1]][0], UNIDADES[u2[0]][u2[1]][0]
        factor = f1 / f2
        r = valor * factor
        pasos = [f"1 {nombre(u1[1], 1)} = {fmt(round(factor, 8))} {nombre(u2[1], factor)}",
                 f"{fmt(valor)} × {fmt(round(factor, 8))} = {fmt(round(r, 6))}"]
    r = round(r, 4)
    return f"{fmt(valor)} {nombre(u1[1], valor)} = **{fmt(r)} {nombre(u2[1], r)}**", pasos
