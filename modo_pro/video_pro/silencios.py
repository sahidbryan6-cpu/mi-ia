"""Quitar silencios y muletillas: el corte rápido que usan los creadores de contenido.

1. Silencios: ffmpeg silencedetect (umbral -35 dB, mínimo 0.4 s). Se deja un respiro de 0.08 s a cada lado para que el
   corte no se sienta brusco.
2. Muletillas: con la transcripción por palabra, se quitan "eh", "em", "mmm", "este…", "o sea" cuando van solas
   (cortas y separadas), nunca dentro de una palabra con sentido ("este video" no es muletilla).
3. Se arma la lista de tramos que se conservan y se corta en una sola pasada con los filtros select/aselect.
4. Se devuelve el mapa de tiempos para re-cronometrar los subtítulos.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .medios import correr_ok, info, silencios as detectar_silencios
from .transcribir import Transcripcion

MULETILLAS = {"eh", "ehh", "ehhh", "em", "emm", "mm", "mmm", "este", "esteee", "o sea", "osea", "ajá", "aja", "pues", "bueno"}
SOLO_SI_AISLADA = {"este", "pues", "bueno", "o sea", "osea"}


def _normal(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return re.sub(r"[^\w ]", "", "".join(c for c in t if not unicodedata.combining(c))).strip()


@dataclass
class PlanCortes:
    duracion: float
    quitar: list[tuple[float, float, str]] = field(default_factory=list)    # (inicio, fin, motivo)
    conservar: list[tuple[float, float]] = field(default_factory=list)

    @property
    def segundos_quitados(self) -> float:
        return round(self.duracion - sum(b - a for a, b in self.conservar), 2)

    def mapa(self) -> list[tuple[float, float, float]]:
        salida, t = [], 0.0
        for a, b in self.conservar:
            salida.append((a, b, round(t, 3)))
            t += b - a
        return salida

    def texto(self) -> str:
        silencios = sum(1 for *_, m in self.quitar if m == "silencio")
        muletillas = sum(1 for *_, m in self.quitar if m.startswith("muletilla"))
        return (f"Quité {self.segundos_quitados} s de {round(self.duracion, 1)} s: {silencios} silencios y {muletillas} muletillas. "
                f"Quedan {len(self.conservar)} tramos.")


def muletillas(t: Transcripcion) -> list[tuple[float, float, str]]:
    salida = []
    palabras = t.palabras
    for i, p in enumerate(palabras):
        n = _normal(p.texto)
        dos = _normal(p.texto + " " + palabras[i + 1].texto) if i + 1 < len(palabras) else ""
        if dos in MULETILLAS and dos in SOLO_SI_AISLADA:
            antes = p.inicio - (palabras[i - 1].fin if i else 0)
            despues = (palabras[i + 2].inicio if i + 2 < len(palabras) else t.duracion) - palabras[i + 1].fin
            if antes > 0.15 and despues > 0.15:
                salida.append((p.inicio, palabras[i + 1].fin, f"muletilla: {dos}"))
            continue
        if n not in MULETILLAS:
            continue
        antes = p.inicio - (palabras[i - 1].fin if i else 0)
        despues = (palabras[i + 1].inicio if i + 1 < len(palabras) else t.duracion) - p.fin
        aislada = antes > 0.15 and despues > 0.15
        if n in SOLO_SI_AISLADA and not aislada:
            continue
        if p.fin - p.inicio > 1.2:
            continue
        salida.append((p.inicio, p.fin, f"muletilla: {n}"))
    return salida


def planear(video: str | Path, transcripcion: Transcripcion | None = None, umbral_db: float = -35.0,
            silencio_minimo: float = 0.4, respiro: float = 0.08, tramo_minimo: float = 0.25,
            quitar_muletillas: bool = True) -> PlanCortes:
    duracion = info(video)["duracion"]
    plan = PlanCortes(duracion)
    for a, b in detectar_silencios(video, umbral_db, silencio_minimo):
        a2, b2 = a + respiro, b - respiro
        if b2 - a2 > 0.1:
            plan.quitar.append((round(a2, 3), round(b2, 3), "silencio"))
    if quitar_muletillas and transcripcion:
        plan.quitar += [(round(a, 3), round(b, 3), m) for a, b, m in muletillas(transcripcion)]
    plan.quitar.sort()
    # unir cortes que se enciman y calcular lo que se conserva
    unidos: list[list] = []
    for a, b, m in plan.quitar:
        if unidos and a <= unidos[-1][1] + 0.02:
            unidos[-1][1] = max(unidos[-1][1], b)
        else:
            unidos.append([a, b, m])
    t = 0.0
    for a, b, _ in unidos:
        if a - t >= tramo_minimo:
            plan.conservar.append((round(t, 3), round(a, 3)))
        t = b
    if duracion - t >= tramo_minimo:
        plan.conservar.append((round(t, 3), round(duracion, 3)))
    return plan


def aplicar(video: str | Path, plan: PlanCortes, salida: str | Path) -> Path:
    """Un solo paso de ffmpeg con select/aselect (no hay cortes de audio desfasados)."""
    if not plan.conservar:
        raise ValueError("No quedó nada que conservar: revisa el umbral de silencio.")
    condicion = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in plan.conservar)
    vf = f"select='{condicion}',setpts=N/FRAME_RATE/TB"
    af = f"aselect='{condicion}',asetpts=N/SR/TB"
    tiene_audio = info(video)["audio"]
    args = ["-i", str(video), "-vf", vf] + (["-af", af] if tiene_audio else []) + \
           ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"] + (["-c:a", "aac", "-b:a", "160k"] if tiene_audio else []) + [str(salida)]
    correr_ok(args)
    return Path(salida)
