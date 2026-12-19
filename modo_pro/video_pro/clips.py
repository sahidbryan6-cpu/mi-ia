"""Sacar los mejores clips de un video largo (una clase, un podcast, una transmisión) para redes.

Cómo elige un editor, convertido en reglas medibles:
- Empieza y termina en oraciones completas (nunca a media frase).
- Dura lo que pide la red (15–60 s por defecto).
- Tiene **gancho** en los primeros segundos: una pregunta, un número, una promesa ("cómo", "por qué", "el error",
  "nadie te dice", "secreto", "truco", "paso").
- Ritmo de voz vivo (entre 2.2 y 3.6 palabras por segundo) y energía de audio por encima del promedio del video.
- Pocas pausas largas adentro.
Cada clip trae su puntaje y el porqué, para que el usuario elija con criterio.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

import numpy as np

from .transcribir import Palabra, Transcripcion

GANCHOS = ["como", "por que", "porque", "el error", "errores", "nadie te dice", "secreto", "truco", "paso", "pasos",
           "nunca", "siempre", "la verdad", "lo que", "imagina", "sabias", "cuidado", "mejor", "peor", "gratis", "rapido"]


def _normal(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


@dataclass
class Clip:
    inicio: float
    fin: float
    puntaje: float
    texto: str
    razones: list[str] = field(default_factory=list)

    @property
    def duracion(self) -> float:
        return round(self.fin - self.inicio, 2)

    def linea(self) -> str:
        return f"{self.inicio:.1f}–{self.fin:.1f} s ({self.duracion} s) · {self.puntaje:.0f} pts · {'; '.join(self.razones)} · «{self.texto[:70]}…»"


def energia(audio: np.ndarray, frecuencia: int, inicio: float, fin: float) -> float:
    a, b = int(inicio * frecuencia), int(fin * frecuencia)
    tramo = audio[a:b]
    return float(np.sqrt(np.mean(tramo ** 2))) if tramo.size else 0.0


def proponer(t: Transcripcion, audio: np.ndarray | None = None, frecuencia: int = 16000, minimo: float = 15.0,
             maximo: float = 60.0, cuantos: int = 3) -> list[Clip]:
    oraciones = [o for o in t.oraciones() if o]
    if not oraciones:
        return []
    energia_media = float(np.sqrt(np.mean(audio ** 2))) if audio is not None and audio.size else 0.0
    candidatos: list[Clip] = []
    for i in range(len(oraciones)):
        palabras: list[Palabra] = []
        for j in range(i, len(oraciones)):
            palabras += oraciones[j]
            inicio, fin = palabras[0].inicio, palabras[-1].fin
            dur = fin - inicio
            if dur > maximo:
                break
            if dur < minimo:
                continue
            texto = " ".join(p.texto for p in palabras)
            razones, puntaje = [], 50.0
            primeras = _normal(" ".join(p.texto for p in palabras if p.inicio - inicio <= 3.0))
            if "?" in " ".join(p.texto for p in oraciones[i]) or "¿" in oraciones[i][0].texto:
                puntaje += 18
                razones.append("empieza con pregunta")
            gancho = next((g for g in GANCHOS if re.search(rf"\b{g}\b", primeras)), None)
            if gancho:
                puntaje += 12
                razones.append(f"gancho: «{gancho}»")
            if re.search(r"\d", primeras):
                puntaje += 8
                razones.append("número al inicio")
            ritmo = len(palabras) / max(dur, 0.1)
            if 2.2 <= ritmo <= 3.6:
                puntaje += 10
                razones.append(f"ritmo vivo ({ritmo:.1f} palabras/s)")
            elif ritmo < 1.6:
                puntaje -= 12
                razones.append(f"ritmo lento ({ritmo:.1f} palabras/s)")
            pausas = sum(1 for a, b in zip(palabras, palabras[1:]) if b.inicio - a.fin > 1.0)
            if pausas:
                puntaje -= 6 * pausas
                razones.append(f"{pausas} pausa(s) larga(s)")
            if audio is not None and energia_media:
                e = energia(audio, frecuencia, inicio, fin) / energia_media
                if e > 1.1:
                    puntaje += 8
                    razones.append("más energía que el promedio")
            if re.search(r"[.!?]$", palabras[-1].texto):
                puntaje += 4
                razones.append("cierra la idea")
            candidatos.append(Clip(round(max(0.0, inicio - 0.15), 2), round(fin + 0.25, 2), puntaje, texto, razones))
    candidatos.sort(key=lambda c: -c.puntaje)
    elegidos: list[Clip] = []
    for c in candidatos:
        if all(c.fin <= e.inicio or c.inicio >= e.fin for e in elegidos):
            elegidos.append(c)
        if len(elegidos) >= cuantos:
            break
    return sorted(elegidos, key=lambda c: c.inicio)


def cortar(video, clip: Clip, salida) -> str:
    from .medios import correr_ok
    correr_ok(["-ss", f"{clip.inicio:.3f}", "-to", f"{clip.fin:.3f}", "-i", str(video), "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "20", "-c:a", "aac", "-b:a", "160k", str(salida)])
    return str(salida)
