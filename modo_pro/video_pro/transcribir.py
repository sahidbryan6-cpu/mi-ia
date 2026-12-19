"""Transcripción con tiempos por palabra (faster-whisper, gratis y local) e importación de subtítulos existentes.

faster-whisper corre en CPU con modelos cuantizados a 8 bits: en una laptop, el modelo "small" transcribe más o menos al
ritmo del audio (1 minuto de audio ≈ 1 a 2 minutos), con tiempos por palabra, que es lo que necesitan los subtítulos
estilo TikTok y quitar muletillas. Instalación: `pip install faster-whisper` (la primera vez descarga el modelo).
Si no está instalado, Mi IA lo dice y puede trabajar con un .srt que ya exista.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Palabra:
    texto: str
    inicio: float
    fin: float
    prob: float = 1.0


@dataclass
class Transcripcion:
    palabras: list[Palabra] = field(default_factory=list)
    idioma: str = "es"
    duracion: float = 0.0

    @property
    def texto(self) -> str:
        return " ".join(p.texto for p in self.palabras)

    def guardar(self, ruta: str | Path) -> None:
        Path(ruta).write_text(json.dumps({"idioma": self.idioma, "duracion": self.duracion,
                                          "palabras": [asdict(p) for p in self.palabras]}, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: str | Path) -> "Transcripcion":
        d = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return cls([Palabra(**p) for p in d["palabras"]], d.get("idioma", "es"), d.get("duracion", 0.0))

    def oraciones(self, pausa: float = 0.7) -> list[list[Palabra]]:
        """Corta en oraciones por puntuación o por pausas largas."""
        salida, actual = [], []
        for i, p in enumerate(self.palabras):
            actual.append(p)
            siguiente = self.palabras[i + 1] if i + 1 < len(self.palabras) else None
            if re.search(r"[.!?¡¿…]$", p.texto) or (siguiente and siguiente.inicio - p.fin >= pausa) or not siguiente:
                salida.append(actual)
                actual = []
        return salida

    def recortada(self, mapa: list[tuple[float, float, float]]) -> "Transcripcion":
        """Re-cronometra las palabras después de quitar tramos (mapa: [(inicio_original, fin_original, inicio_nuevo)])."""
        nuevas = []
        for p in self.palabras:
            for a, b, nuevo in mapa:
                if a - 1e-3 <= p.inicio and p.fin <= b + 1e-3:
                    nuevas.append(Palabra(p.texto, round(nuevo + p.inicio - a, 3), round(nuevo + p.fin - a, 3), p.prob))
                    break
        duracion = sum(b - a for a, b, _ in mapa)
        return Transcripcion(nuevas, self.idioma, round(duracion, 3))


def transcribir(ruta: str | Path, modelo: str = "small", idioma: str | None = "es", motor=None) -> Transcripcion:
    """`motor`: un objeto con el método transcribe() de faster-whisper (se inyecta en pruebas)."""
    if motor is None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise RuntimeError("Para transcribir instala faster-whisper (gratis, corre en tu PC): "
                               "pip install faster-whisper. O dame un archivo .srt con los subtítulos.") from e
        motor = WhisperModel(modelo, device="cpu", compute_type="int8")
    segmentos, datos = motor.transcribe(str(ruta), language=idioma, word_timestamps=True, vad_filter=True)
    palabras = []
    for s in segmentos:
        for w in (s.words or []):
            t = w.word.strip()
            if t:
                palabras.append(Palabra(t, round(float(w.start), 3), round(float(w.end), 3), round(float(getattr(w, "probability", 1.0)), 3)))
    return Transcripcion(palabras, getattr(datos, "language", idioma or "es"), float(getattr(datos, "duration", 0.0) or 0.0))


def _tiempo(t: str) -> float:
    h, m, s = t.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def desde_srt(ruta: str | Path) -> Transcripcion:
    """Subtítulos existentes → palabras con tiempos repartidos dentro de cada bloque (según el largo de cada palabra)."""
    texto = Path(ruta).read_text(encoding="utf-8-sig", errors="replace")
    palabras = []
    for bloque in re.split(r"\n\s*\n", texto.strip()):
        m = re.search(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)", bloque)
        if not m:
            continue
        a, b = _tiempo(m.group(1)), _tiempo(m.group(2))
        contenido = " ".join(l for l in bloque.splitlines()[bloque.splitlines().index(next(l for l in bloque.splitlines() if "-->" in l)) + 1:])
        contenido = re.sub(r"<[^>]+>|\{[^}]+\}", "", contenido).split()
        total = sum(len(w) + 1 for w in contenido) or 1
        t = a
        for w in contenido:
            dur = (b - a) * (len(w) + 1) / total
            palabras.append(Palabra(w, round(t, 3), round(t + dur, 3)))
            t += dur
    return Transcripcion(palabras, "es", palabras[-1].fin if palabras else 0.0)
