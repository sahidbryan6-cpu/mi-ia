"""Resuelve ecuaciones con una incógnita x, paso a paso (álgebra propia, sin librerías simbólicas)."""
from __future__ import annotations

import cmath
import math

from .aritmetica import Analizador, ErrorCalculo, Nodo, a_expresion, fmt

Poly = dict  # grado → coeficiente


def _limpiar(p: Poly) -> Poly:
    return {g: c for g, c in p.items() if abs(c) > 1e-12}


def _sumar(a: Poly, b: Poly, signo: float = 1) -> Poly:
    r = dict(a)
    for g, c in b.items():
        r[g] = r.get(g, 0) + signo * c
    return _limpiar(r)


def _multiplicar(a: Poly, b: Poly) -> Poly:
    r: Poly = {}
    for g1, c1 in a.items():
        for g2, c2 in b.items():
            r[g1 + g2] = r.get(g1 + g2, 0) + c1 * c2
    return _limpiar(r)


def a_polinomio(n: Nodo) -> Poly:
    if n.tipo == "num":
        return {0: n.valor}
    if n.tipo == "var":
        return {1: 1.0}
    if n.tipo == "neg":
        return {g: -c for g, c in a_polinomio(n.izq).items()}
    if n.tipo == "fun":
        arg = a_polinomio(n.izq)
        if set(arg) - {0}:
            raise ErrorCalculo("Solo resuelvo ecuaciones polinómicas (sin funciones de x)")
        from .aritmetica import FUNCIONES
        return {0: float(FUNCIONES[n.valor](arg.get(0, 0)))}
    a, b = a_polinomio(n.izq), a_polinomio(n.der)
    if n.valor == "+":
        return _sumar(a, b)
    if n.valor == "-":
        return _sumar(a, b, -1)
    if n.valor == "*":
        return _multiplicar(a, b)
    if n.valor == "/":
        if set(b) - {0} or not b.get(0):
            raise ErrorCalculo("Solo puedo dividir entre números distintos de cero")
        return {g: c / b[0] for g, c in a.items()}
    if n.valor == "^":
        if set(b) - {0} or b.get(0, 0) != int(b.get(0, 0)) or b.get(0, 0) < 0:
            raise ErrorCalculo("Los exponentes deben ser enteros positivos")
        r: Poly = {0: 1.0}
        for _ in range(int(b.get(0, 0))):
            r = _multiplicar(r, a)
        return r
    raise ErrorCalculo("Operación no soportada")


def mostrar(p: Poly) -> str:
    if not p:
        return "0"
    partes = []
    for g in sorted(p, reverse=True):
        c = p[g]
        signo = "-" if c < 0 else "+"
        c = abs(c)
        coef = "" if (c == 1 and g > 0) else fmt(c)
        var = "" if g == 0 else ("x" if g == 1 else f"x^{g}")
        partes.append(f"{signo} {coef}{var}")
    s = " ".join(partes)
    return s[2:] if s.startswith("+ ") else "-" + s[2:]


def _newton(p: Poly, x0: float) -> float | None:
    d = {g - 1: g * c for g, c in p.items() if g > 0}
    x = x0
    for _ in range(100):
        fx = sum(c * x**g for g, c in p.items())
        dfx = sum(c * x**g for g, c in d.items())
        if abs(dfx) < 1e-14:
            return None
        nx = x - fx / dfx
        if abs(nx - x) < 1e-12:
            return nx
        x = nx
    return None


def resolver(texto: str) -> tuple[list[str], list[str]]:
    """Devuelve (pasos, soluciones como texto)."""
    expr = a_expresion(texto.replace("resuelve", "").replace("despeja x", ""))
    if expr.count("=") != 1:
        raise ErrorCalculo("Una ecuación necesita exactamente un «=»")
    izq, der = expr.split("=")
    pi, pd = a_polinomio(Analizador(izq).analizar()), a_polinomio(Analizador(der).analizar())
    pasos = [f"Ecuación: {mostrar(pi)} = {mostrar(pd)}"]
    p = _sumar(pi, pd, -1)
    pasos.append(f"Paso todo a la izquierda: {mostrar(p)} = 0")
    grado = max(p) if p else 0

    if grado == 0:
        return pasos, (["Cualquier número es solución (identidad)."] if not p else ["No tiene solución."])
    if grado == 1:
        a, b = p.get(1, 0), p.get(0, 0)
        pasos.append(f"Despejo x: {fmt(a)}x = {fmt(-b)}")
        pasos.append(f"Divido entre {fmt(a)}: x = {fmt(-b)} / {fmt(a)}")
        return pasos, [f"x = {fmt(-b / a)}"]
    if grado == 2:
        a, b, c = p.get(2, 0), p.get(1, 0), p.get(0, 0)
        disc = b * b - 4 * a * c
        pasos.append(f"Es de segundo grado: a = {fmt(a)}, b = {fmt(b)}, c = {fmt(c)}")
        pasos.append(f"Discriminante: b² - 4ac = {fmt(b * b)} - {fmt(4 * a * c)} = {fmt(disc)}")
        pasos.append("Fórmula general: x = (-b ± √discriminante) / 2a")
        if disc < 0:
            r = cmath.sqrt(disc)
            x1, x2 = (-b + r) / (2 * a), (-b - r) / (2 * a)
            pasos.append("El discriminante es negativo: no hay soluciones reales.")
            return pasos, [f"x = {fmt(x1.real)} ± {fmt(abs(x1.imag))}i (complejas)"]
        raiz_d = math.sqrt(disc)
        pasos.append(f"√{fmt(disc)} = {fmt(raiz_d)}")
        x1, x2 = (-b + raiz_d) / (2 * a), (-b - raiz_d) / (2 * a)
        pasos.append(f"x₁ = ({fmt(-b)} + {fmt(raiz_d)}) / {fmt(2 * a)} = {fmt(x1)}")
        pasos.append(f"x₂ = ({fmt(-b)} - {fmt(raiz_d)}) / {fmt(2 * a)} = {fmt(x2)}")
        if disc == 0:
            return pasos, [f"x = {fmt(x1)} (solución doble)"]
        return pasos, [f"x₁ = {fmt(x1)}", f"x₂ = {fmt(x2)}"]

    pasos.append(f"Es de grado {grado}: busco las raíces reales con el método de Newton.")
    raices: list[float] = []
    for x0 in [i / 2 for i in range(-40, 41)]:
        r = _newton(p, x0)
        if r is not None and abs(sum(c * r**g for g, c in p.items())) < 1e-6:
            if all(abs(r - x) > 1e-6 for x in raices):
                raices.append(r)
    if not raices:
        return pasos, ["No encontré raíces reales."]
    return pasos, [f"x = {fmt(round(r, 10))}" for r in sorted(raices)]


def parece_ecuacion(texto: str) -> bool:
    expr = a_expresion(texto)
    return expr.count("=") == 1 and "x" in expr
