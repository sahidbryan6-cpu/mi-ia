"""Rúbrica de editor: revisar un video terminado con números antes de entregarlo.

| Aspecto | Cómo se mide | Regla |
|---|---|---|
| Volumen | ebur128 (LUFS integrados) | redes: −14 LUFS ±2; pico real ≤ −1 dBTP |
| Duración | ffprobe | la pedida ±10 % (o el máximo de la red) |
| Formato | ancho × alto | vertical 9:16 para TikTok/Reels/Shorts |
| Negros | blackdetect | sin tramos negros de más de 0.5 s (salvo al final) |
| Congelado | freezedetect | sin imagen congelada de más de 2 s |
| Gancho | silencio al inicio | debe haber voz o sonido en los primeros 1.5 s |
| Ritmo de cortes | scdet (cambios de escena) | para redes, al menos un cambio cada 6 s en promedio (aviso, no error) |
| Audio | ffprobe | si se pidió voz o música, debe haber pista de audio |
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .medios import correr, info, silencios, volumen_ebu

OBJETIVOS = {"tiktok": {"lufs": -14.0, "vertical": True, "max": 180}, "reels": {"lufs": -14.0, "vertical": True, "max": 90},
             "shorts": {"lufs": -14.0, "vertical": True, "max": 60}, "youtube": {"lufs": -14.0, "vertical": False, "max": None},
             "clase": {"lufs": -16.0, "vertical": False, "max": None}}


@dataclass
class RevisionVideo:
    puntaje: int
    problemas: list[str] = field(default_factory=list)
    medidas: dict = field(default_factory=dict)

    @property
    def aprobado(self) -> bool:
        return self.puntaje >= 80 and not any(p.startswith("[alta]") for p in self.problemas)

    def texto(self) -> str:
        m = self.medidas
        cabeza = (f"Revisión de video: {self.puntaje}/100 ({'aprobado' if self.aprobado else 'no aprobado'}) · "
                  f"{m.get('ancho')}x{m.get('alto')} · {m.get('duracion', 0):.1f} s · {m.get('lufs')} LUFS · "
                  f"{m.get('cortes_por_minuto', 0)} cortes/min")
        return cabeza + "".join(f"\n- {p}" for p in self.problemas)


def revisar(video: str | Path, destino: str = "tiktok", duracion_pedida: float | None = None,
            espera_audio: bool = True, medir_cortes: bool = True) -> RevisionVideo:
    obj = OBJETIVOS.get(destino, OBJETIVOS["youtube"])
    d = info(video)
    m = dict(d)
    problemas = []
    if not d["video"]:
        return RevisionVideo(0, ["[alta] el archivo no tiene video"], m)
    # formato
    vertical = d["alto"] > d["ancho"]
    if obj["vertical"] and not vertical:
        problemas.append(f"[alta] para {destino} debe ser vertical (9:16) y es {d['ancho']}x{d['alto']}")
    if min(d["ancho"], d["alto"]) < 720:
        problemas.append(f"[media] resolución baja ({d['ancho']}x{d['alto']}): usa al menos 720 en el lado corto")
    # duración
    if duracion_pedida and abs(d["duracion"] - duracion_pedida) > max(1.0, duracion_pedida * 0.1):
        problemas.append(f"[alta] dura {d['duracion']:.1f} s y se pidieron {duracion_pedida:.0f} s")
    if obj["max"] and d["duracion"] > obj["max"]:
        problemas.append(f"[media] {destino} recomienda máximo {obj['max']} s y dura {d['duracion']:.0f} s")
    # audio
    if espera_audio and not d["audio"]:
        problemas.append("[alta] no tiene audio")
    if d["audio"]:
        v = volumen_ebu(video)
        m.update(v)
        if v["lufs"] is not None and abs(v["lufs"] - obj["lufs"]) > 2:
            problemas.append(f"[media] volumen {v['lufs']} LUFS; para {destino} usa {obj['lufs']} LUFS (normaliza con loudnorm)")
        if v["pico"] is not None and v["pico"] > -1.0:
            problemas.append(f"[media] el pico llega a {v['pico']} dBFS: puede saturar en algunos celulares (máximo −1)")
        inicio_mudo = next((b for a, b in silencios(video, -40, 0.3) if a <= 0.05), 0.0)
        m["silencio_inicial"] = round(inicio_mudo, 2)
        if inicio_mudo > 1.5:
            problemas.append(f"[media] los primeros {inicio_mudo:.1f} s no tienen sonido: el gancho debe empezar de inmediato")
    # negros y congelados
    texto = correr(["-i", str(video), "-vf", "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=-60dB:d=2", "-an", "-f", "null", "-"]).stderr
    negros = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", texto)]
    negros = [(a, b) for a, b in negros if b < d["duracion"] - 0.3]
    if negros:
        problemas.append(f"[media] {len(negros)} tramo(s) en negro (por ejemplo {negros[0][0]:.1f}–{negros[0][1]:.1f} s)")
    congelados = re.findall(r"freeze_duration: ([\d.]+)", texto)
    if congelados:
        problemas.append(f"[baja] imagen congelada {len(congelados)} vez/veces (la más larga {max(map(float, congelados)):.1f} s)")
    # ritmo de cortes
    if medir_cortes and d["duracion"] > 0:
        escenas = re.findall(r"lavfi\.scd\.time: ([\d.]+)|scd\.time=([\d.]+)|pts_time:([\d.]+)",
                             correr(["-i", str(video), "-vf", "scdet=threshold=12", "-an", "-f", "null", "-"]).stderr)
        n = len(escenas)
        m["cortes_por_minuto"] = round(n / (d["duracion"] / 60), 1)
        if destino in ("tiktok", "reels", "shorts") and d["duracion"] > 12 and m["cortes_por_minuto"] < 10:
            problemas.append(f"[baja] pocos cambios visuales ({m['cortes_por_minuto']} por minuto): en redes conviene uno cada 3–6 s "
                             "(cortes, zoom, texto en pantalla)")
    puntaje = max(0, 100 - sum(25 if p.startswith("[alta]") else 10 if p.startswith("[media]") else 3 for p in problemas))
    return RevisionVideo(puntaje, problemas, m)


def normalizar_volumen(video: str | Path, salida: str | Path, lufs: float = -14.0) -> Path:
    from .medios import correr_ok
    correr_ok(["-i", str(video), "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
               "-ar", "48000", str(salida)])
    return Path(salida)
