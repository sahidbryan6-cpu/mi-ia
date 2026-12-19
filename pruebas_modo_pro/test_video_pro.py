"""Editor de video experto (versión 7) con videos y audio reales generados por ffmpeg: silencios, muletillas, subtítulos
palabra por palabra, clips, reencuadre siguiendo la cara, ritmo, LUT de color, voz y la rúbrica de editor."""
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")

from modo_pro.video_pro import clips as C  # noqa: E402
from modo_pro.video_pro import color as K  # noqa: E402
from modo_pro.video_pro import reencuadre as R  # noqa: E402
from modo_pro.video_pro import ritmo  # noqa: E402
from modo_pro.video_pro import silencios as S  # noqa: E402
from modo_pro.video_pro import subtitulos as T  # noqa: E402
from modo_pro.video_pro.medios import audio_mono, info, volumen_ebu  # noqa: E402
from modo_pro.video_pro.recetas import clips_de_video_largo, video_hablado_vertical  # noqa: E402
from modo_pro.video_pro.revision import normalizar_volumen, revisar  # noqa: E402
from modo_pro.video_pro.transcribir import Palabra, Transcripcion, desde_srt, transcribir  # noqa: E402
from modo_pro.video_pro.voz import script_sapi  # noqa: E402

# "Habla": 12 palabras (tonos) con huecos; una pausa larga de 1.5 s a la mitad y una muletilla aislada
PALABRAS = [("¿Sabías", 0.3, 0.8), ("cómo", 0.9, 1.2), ("calcular", 1.3, 1.8), ("subredes?", 1.9, 2.5),
            ("eh", 4.0, 4.3),
            ("Con", 4.6, 4.8), ("una", 4.9, 5.1), ("máscara", 5.2, 5.7), ("/26", 5.8, 6.3), ("tienes", 6.4, 6.8),
            ("62", 6.9, 7.3), ("equipos.", 7.4, 8.0)]


def _wav(ruta: Path, duracion: float, tramos: list[tuple[float, float]], frecuencia: int = 16000) -> None:
    t = np.arange(int(duracion * frecuencia)) / frecuencia
    senal = np.zeros_like(t)
    for a, b in tramos:
        m = (t >= a) & (t < b)
        senal[m] = 0.4 * np.sin(2 * np.pi * 220 * t[m]) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t[m]))
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frecuencia)
        w.writeframes((senal * 32767).astype("<i2").tobytes())


@pytest.fixture(scope="module")
def hablado(tmp_path_factory):
    d = tmp_path_factory.mktemp("video")
    audio = d / "voz.wav"
    _wav(audio, 9.0, [(a, b) for _, a, b in PALABRAS])
    video = d / "hablado.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25", "-i", str(audio),
                    "-t", "9", "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-shortest", str(video)], check=True)
    t = Transcripcion([Palabra(p, a, b) for p, a, b in PALABRAS], "es", 9.0)
    return video, t, d


class _WhisperFalso:
    def __init__(self, t):
        self.t = t

    def transcribe(self, ruta, **kw):
        class W:  # palabra de faster-whisper
            def __init__(s, p):
                s.word, s.start, s.end, s.probability = " " + p.texto, p.inicio, p.fin, 0.9

        class Seg:
            def __init__(s, ps):
                s.words = [W(p) for p in ps]

        class Info:
            language, duration = "es", 9.0
        return iter([Seg(self.t.palabras[:6]), Seg(self.t.palabras[6:])]), Info()


def test_transcribir_con_faster_whisper_inyectado_y_desde_srt(hablado, tmp_path):
    video, t, _ = hablado
    r = transcribir(video, motor=_WhisperFalso(t))
    assert [p.texto for p in r.palabras] == [p for p, _, _ in PALABRAS] and r.palabras[0].prob == 0.9
    r.guardar(tmp_path / "t.json")
    assert Transcripcion.cargar(tmp_path / "t.json").texto == r.texto
    srt = tmp_path / "a.srt"
    srt.write_text(T.srt(t), encoding="utf-8")
    d = desde_srt(srt)
    assert d.texto.replace(" ", "") == t.texto.replace(" ", "") and abs(d.palabras[0].inicio - 0.3) < 0.01
    assert [len(o) for o in t.oraciones()] == [4, 8]


def test_transcribir_sin_faster_whisper_lo_dice(hablado, monkeypatch):
    import builtins
    real = builtins.__import__
    monkeypatch.setattr(builtins, "__import__", lambda n, *a, **k: (_ for _ in ()).throw(ImportError()) if n == "faster_whisper" else real(n, *a, **k))
    with pytest.raises(RuntimeError, match="pip install faster-whisper"):
        transcribir(hablado[0])


def test_silencios_y_muletillas(hablado, tmp_path):
    video, t, _ = hablado
    assert [m for *_, m in S.muletillas(t)] == ["muletilla: eh"]
    assert S.muletillas(Transcripcion([Palabra("este", 0, 0.2), Palabra("video", 0.25, 0.6)])) == []   # "este video" no es muletilla
    plan = S.planear(video, t)
    assert 2.0 < plan.segundos_quitados < 4.5 and any("muletilla" in m for *_, m in plan.quitar)
    salida = S.aplicar(video, plan, tmp_path / "cortado.mp4")
    d = info(salida)
    assert abs(d["duracion"] - (9.0 - plan.segundos_quitados)) < 0.25 and d["audio"]
    t2 = t.recortada(plan.mapa())
    assert "eh" not in [p.texto for p in t2.palabras] and t2.palabras[-1].fin <= d["duracion"] + 0.05
    assert "Quité" in plan.texto()


def test_subtitulos_palabra_por_palabra_en_zona_segura(hablado, tmp_path):
    _, t, _ = hablado
    texto = T.ass(t, 1080, 1920, "tiktok", "#22c55e")
    assert "PlayResY: 1920" in texto and texto.count("Dialogue:") == len(t.palabras)
    assert "{\\c&H005EC522&}¿SABÍAS{\\c&H00FFFFFF&}" in texto          # palabra actual resaltada con el color de marca
    assert T.revisar_zona_segura(texto, 1920) == []
    abajo = texto.replace(",1,6,0,2,86,86,730,1", ",1,6,0,2,86,86,100,1")
    assert any("20 % de abajo" in p for p in T.revisar_zona_segura(abajo, 1920))
    grupos = T.agrupar(t)
    assert all(len(g.palabras) <= 3 for g in grupos) and grupos[0].palabras[-1].texto == "calcular"
    assert T.srt(t).startswith("1\n00:00:00,300 --> ")


def test_quemar_subtitulos(hablado, tmp_path):
    video, t, _ = hablado
    ass = tmp_path / "s.ass"
    ass.write_text(T.ass(t, 1280, 720, "limpio"), encoding="utf-8")
    salida = T.quemar(video, ass, tmp_path / "con_subs.mp4")
    assert info(salida)["duracion"] > 8.5


def test_reencuadre_sigue_la_cara(hablado, tmp_path):
    video, _, _ = hablado
    # la cara se mueve de la izquierda (x=200) a la derecha (x=900) a los 4 s
    detector = lambda cuadro: [(200, 300, 120, 120)] if cuadro[0, 0] < 4 else [(900, 300, 120, 120)]
    lector = lambda t: np.full((720, 1280), t, dtype=np.float32)
    tr = R.seguir(video, detector=detector, lector=lector)
    assert tr.caras == len(tr.tiempos) and tr.centros[0] < 0.3 and tr.centros[-1] > 0.7
    suave = R.suavizar(tr.centros)
    assert suave[0] == pytest.approx(tr.centros[0], abs=0.01) and suave[-1] > 0.65
    expr = R.expresion_x(tr.tiempos, suave, 1280, 404)
    assert expr.startswith("if(lt(t,") and "min(1,(t-" in expr
    salida = tmp_path / "vertical.mp4"
    modo = R.a_vertical(video, salida, tr)
    d = info(salida)
    assert (d["ancho"], d["alto"]) == (1080, 1920) and modo["modo"] == "sigue la cara"
    sin_caras = R.a_vertical(video, tmp_path / "v2.mp4", R.Trayectoria())
    assert sin_caras["modo"].startswith("centro")


def test_detector_de_caras_de_opencv_carga_o_explica(tmp_path):
    try:
        detectar = R.detector_opencv(tmp_path / "no-existe.onnx")
    except RuntimeError as e:          # OpenCV 5 sin Haar y sin YuNet descargado: lo dice con la dirección de descarga
        assert "YuNet" in str(e) and R.URL_YUNET in str(e)
        return
    assert detectar(np.zeros((360, 640), dtype=np.uint8)) == []


def test_clips_elige_el_gancho(hablado):
    video, t, _ = hablado
    audio = audio_mono(video)
    elegidos = C.proponer(t, audio, 16000, minimo=1.5, maximo=8.5, cuantos=2)
    assert elegidos and elegidos[0].inicio < 0.5 and "empieza con pregunta" in elegidos[0].razones
    assert all(a.fin <= b.inicio for a, b in zip(elegidos, elegidos[1:]))
    assert "pts" in elegidos[0].linea()


def test_ritmo_encuentra_120_bpm(tmp_path):
    f = 22050
    t = np.arange(int(8 * f)) / f
    clic = np.zeros_like(t)
    for g in np.arange(0.25, 8, 0.5):        # 120 BPM
        i = int(g * f)
        clic[i:i + 400] = np.hanning(400) * np.sin(2 * np.pi * 1000 * t[i:i + 400])
    bpm, golpes = ritmo.tempo_y_golpes(clic.astype(np.float32), f)
    assert 115 <= bpm <= 125 and abs(golpes[0] % 0.5 - 0.25) < 0.05
    assert ritmo.cortes_a_ritmo([1.1, 3.0], golpes) == pytest.approx([1.25, 2.75], abs=0.05) or \
        ritmo.cortes_a_ritmo([1.1], golpes)[0] == pytest.approx(1.25, abs=0.05)


def test_lut_de_color_valida_y_aplicada(hablado, tmp_path):
    video, _, _ = hablado
    for look in K.LOOKS:
        tamano, datos = K.leer_cube(K.crear_cube(look, tmp_path / f"{look}.cube"))
        assert tamano == 17 and datos.min() >= 0 and datos.max() <= 1
    gris = np.array([[0.5, 0.5, 0.5]])
    assert K.transformar(gris, "calido")[0, 0] > K.transformar(gris, "calido")[0, 2]
    assert np.allclose(K.transformar(np.array([[0.2, 0.6, 0.9]]), "blanco_negro", 1.0)[0].std(), 0, atol=1e-6)
    eje = np.linspace(0, 1, 11)
    assert np.all(np.diff(K._curva_s(eje, 0.9)) >= 0)          # la curva en S nunca invierte tonos
    salida = K.aplicar(video, tmp_path / "cine.cube", tmp_path / "cine.mp4")
    assert info(salida)["duracion"] > 8.5
    with pytest.raises(ValueError):
        K.transformar(gris, "psicodelico")


def test_volumen_y_rubrica_de_editor(hablado, tmp_path):
    video, _, _ = hablado
    r = revisar(video, "tiktok")
    assert not r.aprobado and any("vertical" in p for p in r.problemas)
    normal = normalizar_volumen(video, tmp_path / "normal.mp4", -14)
    assert abs(volumen_ebu(normal)["lufs"] - (-14)) < 2.5
    mudo = tmp_path / "mudo.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:size=1080x1920:rate=25", "-t", "3",
                    "-c:v", "libx264", "-preset", "veryfast", str(mudo)], check=True)
    r = revisar(mudo, "tiktok", duracion_pedida=15)
    assert any("no tiene audio" in p for p in r.problemas) and any("se pidieron 15" in p for p in r.problemas)
    assert "Revisión de video" in r.texto()


def test_receta_video_hablado_vertical_completa(hablado, tmp_path):
    video, t, _ = hablado
    detector = lambda cuadro: [(500, 250, 150, 150)]
    eventos = []
    res = video_hablado_vertical(video, tmp_path / "final.mp4", transcriptor=_WhisperFalso(t), detector=detector, look="calido",
                                 al_evento=lambda a, b: eventos.append(b["texto"]))
    d = info(tmp_path / "final.mp4")
    assert (d["ancho"], d["alto"]) == (1080, 1920) and d["duracion"] < 8.0
    assert (tmp_path / "final.srt").exists() and (tmp_path / "final_trabajo" / "subtitulos.ass").exists()
    texto = res.texto()
    assert "transcribí 12 palabras" in texto and "Quité" in texto and "sigue la cara" in texto and "color: calido" in texto
    assert "−14 LUFS" in texto and res.revisiones[0].medidas["lufs"] is not None
    assert any("Transcribiendo" in e for e in eventos)


def test_receta_clips(hablado, tmp_path):
    video, t, _ = hablado
    res = clips_de_video_largo(video, tmp_path / "clips", cuantos=1, transcriptor=_WhisperFalso(t),
                               detector=lambda c: [], minimo=1.5, maximo=8.5)
    assert len(res.salidas) == 1 and info(res.salidas[0])["alto"] == 1920
    assert "clips propuestos" in res.texto()


def test_voz_de_windows_sin_comillas_rotas(tmp_path):
    s = script_sapi("Hola, soy 'Mi IA'", tmp_path / "v.wav")
    assert "System.Speech" in s and "Hola, soy ''Mi IA''" in s and "es-*" in s
