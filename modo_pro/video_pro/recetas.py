"""Recetas de edición: los pasos de un editor profesional, en orden, terminando siempre con la revisión.

- `video_hablado_vertical`: (transcribir) → quitar silencios y muletillas → vertical siguiendo la cara → subtítulos palabra
  por palabra en la zona segura → color opcional → volumen −14 LUFS → revisión.
- `clips_de_video_largo`: transcribir → proponer los mejores clips → para cada uno: cortar, vertical, subtítulos, volumen y
  revisión.
Cada paso deja su archivo intermedio en una carpeta de trabajo (se puede revisar o rehacer desde ahí) y un registro.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import clips as C
from . import color as K
from . import reencuadre as R
from . import silencios as S
from . import subtitulos as T
from .medios import audio_mono, info
from .revision import RevisionVideo, normalizar_volumen, revisar
from .transcribir import Transcripcion, desde_srt, transcribir


@dataclass
class ResultadoEdicion:
    salidas: list[str] = field(default_factory=list)
    pasos: list[str] = field(default_factory=list)
    revisiones: list[RevisionVideo] = field(default_factory=list)

    def texto(self) -> str:
        partes = ["Pasos:"] + [f"{i}. {p}" for i, p in enumerate(self.pasos, 1)]
        for s, r in zip(self.salidas, self.revisiones):
            partes.append(f"\n{Path(s).name}: {r.texto()}")
        return "\n".join(partes)


def _transcripcion(video: str | Path, srt: str | Path | None, transcriptor, pasos: list[str]) -> Transcripcion | None:
    if srt:
        pasos.append(f"subtítulos tomados de {Path(srt).name}")
        return desde_srt(srt)
    try:
        t = transcribir(video, motor=transcriptor)
        pasos.append(f"transcribí {len(t.palabras)} palabras")
        return t
    except RuntimeError as e:
        pasos.append(f"sin transcripción: {e}")
        return None


def video_hablado_vertical(video: str | Path, salida: str | Path, srt: str | Path | None = None, transcriptor=None,
                           detector: Callable | None = None, look: str = "", color_marca: str = "#facc15",
                           destino: str = "tiktok", al_evento=None) -> ResultadoEdicion:
    ev = al_evento or (lambda t, d: None)
    salida = Path(salida)
    trabajo = salida.with_name(salida.stem + "_trabajo")
    trabajo.mkdir(parents=True, exist_ok=True)
    res = ResultadoEdicion()
    ev("estado", {"texto": "Transcribiendo…"})
    t = _transcripcion(video, srt, transcriptor, res.pasos)
    ev("estado", {"texto": "Quitando silencios y muletillas…"})
    plan = S.planear(video, t)
    cortado = S.aplicar(video, plan, trabajo / "1_cortado.mp4")
    res.pasos.append(plan.texto())
    t2 = t.recortada(plan.mapa()) if t else None
    ev("estado", {"texto": "Reencuadrando a vertical…"})
    d = info(cortado)
    if d["alto"] > d["ancho"]:
        vertical, modo = cortado, {"modo": "ya era vertical"}
    else:
        try:
            tr = R.seguir(cortado, detector=detector)
        except Exception as e:
            tr = None
            res.pasos.append(f"no se pudo seguir la cara ({type(e).__name__}); recorte centrado")
        vertical = trabajo / "2_vertical.mp4"
        modo = R.a_vertical(cortado, vertical, tr)
    res.pasos.append(f"vertical: {modo['modo']}")
    actual = Path(vertical)
    if t2 and t2.palabras:
        ev("estado", {"texto": "Poniendo subtítulos palabra por palabra…"})
        di = info(actual)
        archivo_ass = trabajo / "subtitulos.ass"
        archivo_ass.write_text(T.ass(t2, di["ancho"], di["alto"], "tiktok", color_marca), encoding="utf-8")
        (salida.with_suffix(".srt")).write_text(T.srt(t2), encoding="utf-8")
        actual = T.quemar(actual, archivo_ass, trabajo / "3_subtitulos.mp4")
        res.pasos.append(f"subtítulos palabra por palabra ({len(t2.palabras)} palabras) y archivo .srt")
    if look:
        cube = K.crear_cube(look, trabajo / f"{look}.cube")
        actual = K.aplicar(actual, cube, trabajo / "4_color.mp4")
        res.pasos.append(f"color: {look}")
    ev("estado", {"texto": "Ajustando volumen a −14 LUFS…"})
    if info(actual)["audio"]:
        actual = normalizar_volumen(actual, trabajo / "5_volumen.mp4", -14.0)
        res.pasos.append("volumen normalizado a −14 LUFS")
    shutil.copy2(actual, salida)
    res.salidas.append(str(salida))
    res.revisiones.append(revisar(salida, destino))
    res.pasos.append("revisión con rúbrica de editor")
    return res


def clips_de_video_largo(video: str | Path, carpeta: str | Path, cuantos: int = 3, srt: str | Path | None = None,
                         transcriptor=None, detector: Callable | None = None, minimo: float = 15.0, maximo: float = 60.0,
                         al_evento=None) -> ResultadoEdicion:
    ev = al_evento or (lambda t, d: None)
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    res = ResultadoEdicion()
    t = _transcripcion(video, srt, transcriptor, res.pasos)
    if not t or not t.palabras:
        res.pasos.append("sin transcripción no puedo elegir los mejores momentos")
        return res
    audio = audio_mono(video)
    propuestos = C.proponer(t, audio, 16000, minimo, maximo, cuantos)
    res.pasos.append("clips propuestos:\n" + "\n".join("   - " + c.linea() for c in propuestos))
    for i, clip in enumerate(propuestos, 1):
        ev("estado", {"texto": f"Clip {i} de {len(propuestos)}…"})
        crudo = carpeta / f"clip{i}_crudo.mp4"
        C.cortar(video, clip, crudo)
        palabras = [p for p in t.palabras if clip.inicio <= p.inicio and p.fin <= clip.fin]
        sub = Transcripcion([type(p)(p.texto, round(p.inicio - clip.inicio, 3), round(p.fin - clip.inicio, 3)) for p in palabras])
        srt_clip = carpeta / f"clip{i}.srt"
        srt_clip.write_text(T.srt(sub), encoding="utf-8")
        r = video_hablado_vertical(crudo, carpeta / f"clip{i}.mp4", srt=srt_clip, detector=detector)
        res.salidas += r.salidas
        res.revisiones += r.revisiones
    res.pasos.append(f"{len(res.salidas)} clips terminados y revisados")
    return res
