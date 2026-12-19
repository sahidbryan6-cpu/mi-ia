"""Subtítulos de nivel profesional.

- Estilo "palabra por palabra" (el de TikTok, Reels y Shorts): grupos cortos de 2 a 4 palabras, letra grande con contorno,
  la palabra que se está diciendo resaltada en el color de la marca.
- Reglas de editor: máximo 2 líneas, máximo ~18 caracteres por línea en vertical (32 en horizontal), cada grupo dura al
  menos 0.35 s, y la posición queda **dentro de la zona segura** (arriba de los botones de la app, debajo de la barra
  superior).
- Formatos: ASS (con estilos y resaltado) para quemar en el video, y SRT simple para subir a YouTube.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .transcribir import Palabra, Transcripcion

ESTILOS = {
    "tiktok": {"fuente": "Arial Black", "tam_rel": 0.075, "contorno": 6, "sombra": 0, "color": "#ffffff", "resalte": "#facc15",
               "mayusculas": True, "max_palabras": 3, "altura": 0.62},
    "limpio": {"fuente": "Arial", "tam_rel": 0.05, "contorno": 3, "sombra": 1, "color": "#ffffff", "resalte": "#ffffff",
               "mayusculas": False, "max_palabras": 7, "altura": 0.86},
    "clase": {"fuente": "Arial", "tam_rel": 0.045, "contorno": 2, "sombra": 0, "color": "#ffffff", "resalte": "#93c5fd",
              "mayusculas": False, "max_palabras": 8, "altura": 0.88},
}


def _ass_color(h: str) -> str:
    h = h.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def _t(s: float) -> str:
    s = max(0.0, s)
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def _t_srt(s: float) -> str:
    s = max(0.0, s)
    return f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(round((s % 1) * 1000)) % 1000:03d}"


@dataclass
class Grupo:
    palabras: list[Palabra]

    @property
    def inicio(self) -> float:
        return self.palabras[0].inicio

    @property
    def fin(self) -> float:
        return self.palabras[-1].fin


def agrupar(t: Transcripcion, max_palabras: int = 3, max_caracteres: int = 18, pausa: float = 0.45) -> list[Grupo]:
    grupos, actual = [], []
    for i, p in enumerate(t.palabras):
        largo = sum(len(x.texto) + 1 for x in actual) + len(p.texto)
        corta = actual and (len(actual) >= max_palabras or largo > max_caracteres * 2 or p.inicio - actual[-1].fin > pausa)
        if corta:
            grupos.append(Grupo(actual))
            actual = []
        actual.append(p)
        if p.texto.endswith((".", "?", "!", ",")) and len(actual) >= 2:
            grupos.append(Grupo(actual))
            actual = []
    if actual:
        grupos.append(Grupo(actual))
    return grupos


def ass(t: Transcripcion, ancho: int, alto: int, estilo: str = "tiktok", color_marca: str | None = None) -> str:
    e = dict(ESTILOS[estilo])
    if color_marca:
        e["resalte"] = color_marca
    vertical = alto > ancho
    tam = round(min(ancho, alto) * e["tam_rel"] * (1.0 if vertical else 0.8))
    margen_v = round(alto * (1 - e["altura"]))
    max_car = 18 if vertical else 32
    cabeza = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {ancho}
PlayResY: {alto}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: MiIA,{e['fuente']},{tam},{_ass_color(e['color'])},{_ass_color(e['resalte'])},&H00000000&,&H64000000&,-1,0,0,0,100,100,0,0,1,{e['contorno']},{e['sombra']},2,{round(ancho * 0.08)},{round(ancho * 0.08)},{margen_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lineas = []
    for g in agrupar(t, e["max_palabras"], max_car):
        textos = [p.texto.upper() if e["mayusculas"] else p.texto for p in g.palabras]
        for i, p in enumerate(g.palabras):
            inicio = p.inicio
            fin = g.palabras[i + 1].inicio if i + 1 < len(g.palabras) else max(g.fin, inicio + 0.35)
            partes = [("{\\c" + _ass_color(e["resalte"]) + "}" + x + "{\\c" + _ass_color(e["color"]) + "}") if j == i and estilo != "limpio" else x
                      for j, x in enumerate(textos)]
            lineas.append(f"Dialogue: 0,{_t(inicio)},{_t(fin)},MiIA,,0,0,0,,{' '.join(partes)}")
    return cabeza + "\n".join(lineas) + "\n"


def srt(t: Transcripcion, max_palabras: int = 7) -> str:
    bloques = []
    for n, g in enumerate(agrupar(t, max_palabras, 32, pausa=0.8), 1):
        bloques.append(f"{n}\n{_t_srt(g.inicio)} --> {_t_srt(max(g.fin, g.inicio + 0.8))}\n{' '.join(p.texto for p in g.palabras)}\n")
    return "\n".join(bloques)


def quemar(video: str | Path, archivo_ass: str | Path, salida: str | Path) -> Path:
    from .medios import correr_ok
    ruta_ass = str(Path(archivo_ass).resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    correr_ok(["-i", str(video), "-vf", f"ass='{ruta_ass}'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-c:a", "copy", str(salida)])
    return Path(salida)


def revisar_zona_segura(ass_texto: str, alto: int, vertical: bool = True) -> list[str]:
    """Comprueba que la posición vertical de los subtítulos no caiga en la zona de botones (vertical: 20 % de abajo)."""
    linea = next((l for l in ass_texto.splitlines() if l.startswith("Style: MiIA,")), "")
    campos = linea[len("Style: "):].split(",")
    if len(campos) < 23:
        return ["no pude leer el estilo de los subtítulos"]
    tam, margen_v = int(float(campos[2])), int(float(campos[21]))   # Fontsize y MarginV
    problemas = []
    if vertical and alto > 0 and margen_v < alto * 0.2:
        problemas.append(f"los subtítulos quedan en el 20 % de abajo (margen {margen_v}px): ahí van los botones de la app")
    if tam < alto * 0.025:
        problemas.append(f"letra de subtítulos muy chica ({tam}px)")
    return problemas
