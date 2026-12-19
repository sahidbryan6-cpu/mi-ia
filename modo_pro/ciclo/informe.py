"""Fase 5: el informe honesto.

Siempre con las mismas secciones, aunque alguna quede vacía:
    Hecho · Probado (con su evidencia) · No probado · Pendiente · Te toca a ti
Una afirmación va en "Probado" solo si trae evidencia (salida de un comando, comparación,
captura). Si no, va en "Hecho" o en "No probado".
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Prueba:
    que: str
    evidencia: str


@dataclass
class Informe:
    pedido: str = ""
    hecho: list[str] = field(default_factory=list)
    probado: list[Prueba] = field(default_factory=list)
    no_probado: list[str] = field(default_factory=list)
    pendiente: list[str] = field(default_factory=list)
    te_toca: list[str] = field(default_factory=list)
    archivos: list[str] = field(default_factory=list)
    errores_corregidos: list[str] = field(default_factory=list)
    minutos: float = 0.0
    llamadas_llm: int = 0
    exito: bool = False

    def agregar_probado(self, que: str, evidencia: str) -> None:
        if not evidencia.strip():
            self.no_probado.append(que + " (sin evidencia registrada)")
        else:
            self.probado.append(Prueba(que, evidencia.strip()[:400]))

    def a_dict(self) -> dict:
        return asdict(self)

    def texto(self) -> str:
        def sec(titulo: str, items: list[str]) -> str:
            return f"{titulo}:\n" + ("\n".join(f"  - {x}" for x in items) if items else "  (nada)")
        partes = [("✓ Terminado" if self.exito else "⚠ Terminado con pendientes") +
                  f" en {self.minutos:.1f} min · {self.llamadas_llm} llamadas al modelo",
                  sec("Hecho", self.hecho),
                  sec("Probado (con evidencia)", [f"{p.que} — {p.evidencia}" for p in self.probado]),
                  sec("No probado", self.no_probado),
                  sec("Pendiente", self.pendiente),
                  sec("Te toca a ti", self.te_toca)]
        if self.errores_corregidos:
            partes.append(sec("Errores encontrados y corregidos", self.errores_corregidos))
        if self.archivos:
            partes.append(sec("Archivos cambiados", self.archivos))
        return "\n\n".join(partes)
