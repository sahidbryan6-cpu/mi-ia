"""Motor de razonamiento: reconoce el tipo de problema y lo resuelve mostrando los pasos."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import algebra, aritmetica, fechas, unidades


@dataclass
class Razonamiento:
    tipo: str
    resultado: str
    pasos: list[str] = field(default_factory=list)


def razonar(texto: str) -> Razonamiento | None:
    """Intenta resolver el mensaje como problema. Devuelve None si no es un problema."""
    try:
        r = fechas.razonar(texto)
        if r:
            return Razonamiento("fechas", r[0], r[1])
        r = unidades.convertir(texto)
        if r:
            return Razonamiento("unidades", r[0], r[1])
        if algebra.parece_ecuacion(texto):
            pasos, soluciones = algebra.resolver(texto)
            return Razonamiento("ecuación", "Solución: **" + "**, **".join(soluciones) + "**", pasos)
        if aritmetica.parece_calculo(texto):
            valor, pasos, entendida = aritmetica.calcular(texto)
            pasos.insert(0, f"Entendí la operación: {entendida}")
            return Razonamiento("cálculo", f"Resultado: **{aritmetica.fmt(round(valor, 10))}**", pasos)
    except aritmetica.ErrorCalculo as e:
        return Razonamiento("error", f"No pude resolverlo: {e}.", [])
    except (OverflowError, RecursionError):
        return Razonamiento("error", "El número es demasiado grande para calcularlo.", [])
    return None
