"""Calculadora propia: convierte español a expresión, la analiza (descenso recursivo) y la
resuelve paso a paso, mostrando cada operación como lo haría una persona."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from ..texto import sin_acentos

# ---------------------------------------------------------------- español → símbolos
REEMPLAZOS = [
    (r"(\d+(?:[.,]\d+)?)\s*%\s*de\s+", r"(\1/100)*"),
    (r"(\d+(?:[.,]\d+)?)\s*por\s*ciento\s*de\s+", r"(\1/100)*"),
    (r"raiz\s+cuadrada\s+de\s+", "raiz "),
    (r"raiz\s+cubica\s+de\s+", "cbrt "),
    (r"al\s+cuadrado", "^2"),
    (r"al\s+cubo", "^3"),
    (r"elevado\s+a(?:\s+la)?", "^"),
    (r"dividido\s+(?:entre|por|para)", "/"),
    (r"multiplicado\s+por", "*"),
    (r"\bmas\b", "+"),
    (r"\bmenos\b", "-"),
    (r"\bpor\b", "*"),
    (r"\bentre\b", "/"),
    (r"(?<=\d)\s+x\s+(?=\d)", "*"),  # "3 x 4" = 3 por 4 (pero "3x" es incógnita)
    (r"×", "*"),
    (r"÷", "/"),
    (r"\bpi\b", "π"),
]
NUMEROS = {"cero": 0, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
           "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "veinte": 20, "treinta": 30, "cien": 100,
           "mil": 1000, "millon": 1_000_000}
FUNCIONES = {"raiz": math.sqrt, "sqrt": math.sqrt, "cbrt": lambda v: math.copysign(abs(v) ** (1 / 3), v),
             "sen": lambda v: math.sin(math.radians(v)), "sin": lambda v: math.sin(math.radians(v)),
             "cos": lambda v: math.cos(math.radians(v)), "tan": lambda v: math.tan(math.radians(v)),
             "log": math.log10, "ln": math.log, "abs": abs, "redondear": round, "factorial": math.factorial}
CONSTANTES = {"π": math.pi, "e": math.e}
NOMBRE_OP = {"+": "suma", "-": "resta", "*": "multiplicación", "/": "división", "^": "potencia"}


def a_expresion(texto: str) -> str:
    t = sin_acentos(texto.lower())
    t = re.sub(r"^(cuanto es|cuanto da|calcula|calcular|resuelve|resultado de|cual es el resultado de)\s*", "", t)
    t = t.strip(" ¿?=.")
    for patron, cambio in REEMPLAZOS:
        t = re.sub(patron, cambio, t)
    t = re.sub(r"\b(" + "|".join(NUMEROS) + r")\b", lambda m: str(NUMEROS[m.group(1)]), t)
    t = re.sub(r"(\d),(\d{3})\b", r"\1\2", t)  # 1,000 → 1000
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)       # 3,5 → 3.5
    return t


# ---------------------------------------------------------------- análisis (árbol)
@dataclass
class Nodo:
    tipo: str          # num | op | fun | neg
    valor: object = None
    izq: "Nodo | None" = None
    der: "Nodo | None" = None


TOKEN = re.compile(r"\s*(?:(\d+\.?\d*|\.\d+)|([a-zπ]+)|(.))")


class ErrorCalculo(ValueError):
    pass


class Analizador:
    def __init__(self, expr: str):
        self.tokens = [m for m in TOKEN.findall(expr.strip()) if any(m) and not m[2].isspace()]
        self.pos = 0

    def _ver(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ("", "", "")

    def _tomar(self):
        tok = self._ver()
        self.pos += 1
        return tok

    def analizar(self) -> Nodo:
        nodo = self._suma()
        if self.pos != len(self.tokens):
            raise ErrorCalculo(f"No entiendo «{''.join(self._ver())}»")
        return nodo

    def _suma(self):
        nodo = self._producto()
        while self._ver()[2] in ("+", "-"):
            op = self._tomar()[2]
            nodo = Nodo("op", op, nodo, self._producto())
        return nodo

    def _producto(self):
        nodo = self._potencia()
        while True:
            op = self._ver()[2]
            if op in ("*", "/"):
                self._tomar()
                nodo = Nodo("op", op, nodo, self._potencia())
            elif self._ver()[0] or self._ver()[1] or op == "(":  # multiplicación implícita: 2(3+1), 2π
                nodo = Nodo("op", "*", nodo, self._potencia())
            else:
                return nodo

    def _potencia(self):
        base = self._unario()
        if self._ver()[2] == "^":
            self._tomar()
            return Nodo("op", "^", base, self._potencia())  # asociativa a la derecha
        return base

    def _unario(self):
        if self._ver()[2] == "-":
            self._tomar()
            return Nodo("neg", izq=self._unario())
        if self._ver()[2] == "+":
            self._tomar()
        return self._factorial(self._atomo())

    def _factorial(self, nodo):
        while self._ver()[2] == "!":
            self._tomar()
            nodo = Nodo("fun", "factorial", nodo)
        return nodo

    def _atomo(self):
        num, nombre, simbolo = self._tomar()
        if num:
            return Nodo("num", float(num))
        if nombre == "x":
            return Nodo("var", "x")
        if nombre in CONSTANTES or simbolo in CONSTANTES:
            return Nodo("num", CONSTANTES[nombre or simbolo], izq=Nodo("const", nombre or simbolo))
        if nombre in FUNCIONES:
            return Nodo("fun", nombre, self._unario() if self._ver()[2] != "(" else self._atomo())
        if simbolo == "(":
            nodo = self._suma()
            if self._tomar()[2] != ")":
                raise ErrorCalculo("Falta cerrar un paréntesis")
            return nodo
        raise ErrorCalculo(f"No entiendo «{num or nombre or simbolo or 'el final'}»")


# ---------------------------------------------------------------- evaluación con pasos
def fmt(v: float) -> str:
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return f"{int(v):,}".replace(",", " ")
    return f"{v:,.6g}".replace(",", " ")


def texto_de(n: Nodo) -> str:
    if n.tipo == "num":
        return n.izq.valor if n.izq is not None and n.izq.tipo == "const" else fmt(n.valor)
    if n.tipo == "var":
        return "x"
    if n.tipo == "neg":
        return f"-{texto_de(n.izq)}"
    if n.tipo == "fun":
        return f"{n.valor}({texto_de(n.izq)})"
    return f"({texto_de(n.izq)} {n.valor} {texto_de(n.der)})"


def evaluar(n: Nodo, pasos: list[str]) -> float:
    if n.tipo == "num":
        return n.valor
    if n.tipo == "var":
        raise ErrorCalculo("Hay una incógnita: escribe una ecuación con «=»")
    if n.tipo == "neg":
        return -evaluar(n.izq, pasos)
    if n.tipo == "fun":
        arg = evaluar(n.izq, pasos)
        try:
            r = FUNCIONES[n.valor](int(arg) if n.valor == "factorial" else arg)
        except (ValueError, OverflowError) as e:
            raise ErrorCalculo(f"{n.valor}({fmt(arg)}) no tiene resultado real") from e
        pasos.append(f"{n.valor}({fmt(arg)}) = {fmt(r)}")
        return float(r)
    a, b = evaluar(n.izq, pasos), evaluar(n.der, pasos)
    if n.valor == "/" and b == 0:
        raise ErrorCalculo("No se puede dividir entre cero")
    operaciones = {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "/": lambda: a / b, "^": lambda: a**b}
    r = operaciones[n.valor]()  # solo se calcula la operación pedida
    if isinstance(r, complex):
        raise ErrorCalculo("El resultado no es un número real")
    pasos.append(f"{NOMBRE_OP[n.valor].capitalize()}: {fmt(a)} {n.valor} {fmt(b)} = {fmt(r)}")
    return float(r)


def calcular(texto: str) -> tuple[float, list[str], str]:
    """Devuelve (resultado, pasos, expresión entendida)."""
    expr = a_expresion(texto)
    arbol = Analizador(expr).analizar()
    pasos: list[str] = []
    resultado = evaluar(arbol, pasos)
    return resultado, pasos, texto_de(arbol)


def parece_calculo(texto: str) -> bool:
    expr = a_expresion(texto)
    if not re.search(r"\d", expr):
        return False
    try:
        Analizador(expr).analizar()
        return bool(re.search(r"[-+*/^!]|raiz|cbrt|sen|cos|tan|log|ln", expr))
    except ErrorCalculo:
        return False
