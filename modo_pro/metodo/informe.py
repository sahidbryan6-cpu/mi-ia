"""Cerrar cada entrega como un profesional: qué se comprobó, qué se supuso y qué no se pudo.

El usuario no debería tener que revisar todo para saber en qué confiar. Al final de cada entrega (carriles normal y
proyecto), Mi IA agrega un bloque corto que separa:
- Comprobado: lo que se midió (criterios que se cumplen, herramientas que funcionaron, archivos que abren).
- Supuse: decisiones tomadas sin preguntar (formato, alcance) y criterios que solo juzga el revisor.
- No pude: criterios que no se cumplen, herramientas que fallaron o se negaron, pasos del plan sin terminar.
Si todo está comprobado y no hubo supuestos, el bloque es una sola línea.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class InformeEntrega:
    comprobado: list[str] = field(default_factory=list)
    supuse: list[str] = field(default_factory=list)
    no_pude: list[str] = field(default_factory=list)

    def texto(self) -> str:
        if not (self.comprobado or self.supuse or self.no_pude):
            return ""
        if not self.supuse and not self.no_pude:
            return "✓ Comprobado: " + "; ".join(self.comprobado[:6]) + "."
        partes = []
        if self.comprobado:
            partes.append("**Comprobado:** " + "; ".join(self.comprobado[:8]) + ".")
        if self.supuse:
            partes.append("**Supuse:** " + "; ".join(self.supuse[:6]) + ".")
        if self.no_pude:
            partes.append("**No pude:** " + "; ".join(self.no_pude[:6]) + ".")
        return "\n".join(partes)


def armar(resultados_criterios=None, usadas=None, supuesto: str = "", revision=None, plan=None,
          se_detuvo: str = "") -> InformeEntrega:
    inf = InformeEntrega()
    for r in resultados_criterios or []:
        if r.cumple is True:
            inf.comprobado.append(f"{r.criterio.texto} ({r.detalle})")
        elif r.cumple is False:
            inf.no_pude.append(f"{r.criterio.texto} ({r.detalle})")
        else:
            inf.supuse.append(f"{r.criterio.texto}: no se puede medir, lo valoró el revisor")
    usadas = list(usadas or [])
    for i, u in enumerate(usadas):
        if not u.ok and any(v.nombre == u.nombre and v.ok for v in usadas[i + 1:]):
            continue        # falló y después la misma herramienta funcionó: se corrigió en el camino, no es un «No pude»
        if not u.ok:
            if "no autorizado" in u.texto:
                inf.no_pude.append(f"{u.nombre}: no diste permiso")
            elif u.nombre not in " ".join(inf.no_pude):
                inf.no_pude.append(f"{u.nombre} falló ({u.texto.removeprefix('ERROR: ')[:80]})")
        elif u.nombre in ("crear_word", "crear_excel", "crear_presentacion", "revisar_archivo") and ": bien" in u.texto:
            inf.comprobado.append(u.texto.split("\n")[0][:100])
        elif u.nombre in ("ejecutar_comando", "ejecutar_python") and "código de salida 0" in u.texto:
            inf.comprobado.append(f"{u.nombre} terminó sin errores")
    if supuesto:
        inf.supuse.append(supuesto.rstrip("."))
    if revision is not None and not getattr(revision, "error", ""):
        if revision.aprobado:
            inf.comprobado.append("revisión independiente aprobada")
        elif getattr(revision, "corregido", False):
            # ya se corrigió lo que dijo el revisor: no es un «No pude», pero tampoco se volvió a revisar
            inf.supuse.append("corregí lo que señaló el revisor; esa corrección no se volvió a revisar")
        else:
            inf.no_pude.extend(f"revisor: {p.que}" for p in revision.graves()[:3])
    if plan is not None:
        for p in plan.pendientes():
            inf.no_pude.append(f"paso del plan sin terminar: {p.texto}")
    entrega_comprobada = bool(inf.comprobado) and not any(r.cumple is False for r in resultados_criterios or []) and \
        (revision is None or getattr(revision, "error", "") or revision.aprobado)
    if se_detuvo in ("vueltas", "errores", "repetido") and not entrega_comprobada:
        inf.no_pude.append({"vueltas": "se acabaron las vueltas de herramientas",
                            "errores": "hubo varios errores seguidos",
                            "repetido": "la misma herramienta se repetía sin avanzar"}[se_detuvo])
    inf.comprobado = list(dict.fromkeys(inf.comprobado))
    inf.no_pude = list(dict.fromkeys(inf.no_pude))
    return inf
