"""Reencuadre vertical (9:16) que sigue la cara de quien habla.

Un video horizontal pasado a vertical "a lo bruto" corta a la persona. Un editor mueve el recorte para que la cara quede
siempre adentro, sin brincos. Aquí:
1. Se toman cuadros cada 0.5 s y se detectan caras con OpenCV (Haar en OpenCV 4; YuNet en OpenCV 5, un archivo de 230 KB).
2. Se suaviza la posición (mediana de 5 y luego promedio móvil) y se ignoran movimientos pequeños (zona muerta del 6 %):
   la cámara virtual solo se mueve cuando hace falta.
3. Se arma una expresión de ffmpeg para el filtro crop (x cambia por tramos), con transiciones de 0.4 s.
Si no hay caras (pantalla, paisaje), se usa el recorte centrado o, si se pide, el fondo desenfocado.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from .medios import correr_ok, info


@dataclass
class Trayectoria:
    tiempos: list[float] = field(default_factory=list)
    centros: list[float] = field(default_factory=list)   # centro x de la cara, 0..1
    caras: int = 0


URL_YUNET = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/"
             "face_detection_yunet_2023mar.onnx")


def detector_opencv(modelo_yunet: str | Path | None = None) -> Callable[[np.ndarray], list[tuple[int, int, int, int]]]:
    """Detector de caras de OpenCV.
    - OpenCV 4.x trae el clasificador Haar dentro del paquete (sin descargas).
    - OpenCV 5 ya no lo trae: se usa YuNet (más preciso), un archivo .onnx de 230 KB que se descarga una vez de
      opencv_zoo (licencia MIT) a .mi_ia/modelos/ con permiso del usuario.
    """
    import cv2
    xml = Path(getattr(cv2.data, "haarcascades", "")) / "haarcascade_frontalface_default.xml" if hasattr(cv2, "data") else None
    if xml is not None and xml.exists():
        clasificador = cv2.CascadeClassifier(str(xml))

        def detectar(cuadro_gris: np.ndarray):
            h = cuadro_gris.shape[0]
            return [tuple(int(v) for v in c) for c in clasificador.detectMultiScale(cuadro_gris, 1.15, 5, minSize=(h // 12, h // 12))]
        return detectar
    modelo = Path(modelo_yunet) if modelo_yunet else Path.home() / ".mi_ia" / "modelos" / "face_detection_yunet_2023mar.onnx"
    if modelo.exists() and hasattr(cv2, "FaceDetectorYN"):
        yunet = cv2.FaceDetectorYN.create(str(modelo), "", (320, 320), 0.8, 0.3, 5000)

        def detectar(cuadro_gris: np.ndarray):
            bgr = cv2.cvtColor(cuadro_gris.astype(np.uint8), cv2.COLOR_GRAY2BGR)
            yunet.setInputSize((bgr.shape[1], bgr.shape[0]))
            _, caras = yunet.detect(bgr)
            return [tuple(int(v) for v in c[:4]) for c in (caras if caras is not None else [])]
        return detectar
    raise RuntimeError("Tu OpenCV no trae el detector de caras clásico. Descarga YuNet una vez (230 KB, licencia MIT) a "
                       f"{modelo} desde {URL_YUNET} y vuelve a intentar; mientras, uso el recorte centrado.")


def seguir(video: str | Path, cada: float = 0.5, detector: Callable | None = None, lector: Callable | None = None) -> Trayectoria:
    """`lector(t) -> cuadro en gris` y `detector(cuadro) -> [(x, y, w, h)]` se pueden inyectar (pruebas)."""
    datos = info(video)
    ancho, duracion = datos["ancho"], datos["duracion"]
    detector = detector or detector_opencv()
    if lector is None:
        import cv2
        cap = cv2.VideoCapture(str(video))

        def lector(t):
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, cuadro = cap.read()
            return cv2.cvtColor(cuadro, cv2.COLOR_BGR2GRAY) if ok else None
    tr = Trayectoria()
    t = 0.0
    ultimo = 0.5
    while t < duracion:
        cuadro = lector(t)
        if cuadro is not None:
            caras = detector(cuadro)
            if caras:
                x, y, w, h = max(caras, key=lambda c: c[2] * c[3])       # la cara más grande
                ultimo = (x + w / 2) / (cuadro.shape[1] or ancho)
                tr.caras += 1
            tr.tiempos.append(round(t, 2))
            tr.centros.append(ultimo)
        t += cada
    return tr


def suavizar(centros: list[float], zona_muerta: float = 0.06) -> list[float]:
    if not centros:
        return []
    c = np.array(centros, dtype=float)
    med = np.array([np.median(c[max(0, i - 2): i + 3]) for i in range(len(c))])
    salida = [med[0]]
    for v in med[1:]:
        objetivo = salida[-1] if abs(v - salida[-1]) < zona_muerta else v
        salida.append(salida[-1] * 0.6 + objetivo * 0.4)
    return [round(float(x), 4) for x in salida]


def expresion_x(tiempos: list[float], centros: list[float], ancho: int, ancho_recorte: int, max_tramos: int = 60) -> str:
    """Expresión de ffmpeg para la x del recorte: tramos constantes con rampas de 0.4 s entre ellos."""
    if not tiempos:
        return str((ancho - ancho_recorte) // 2)
    xs = [int(min(max(0, c * ancho - ancho_recorte / 2), ancho - ancho_recorte)) for c in centros]
    tramos = [(tiempos[0], xs[0])]
    for t, x in zip(tiempos[1:], xs[1:]):
        if abs(x - tramos[-1][1]) > ancho * 0.03:
            tramos.append((t, x))
    tramos = tramos[:max_tramos]
    expr = str(tramos[-1][1])
    for (t0, x0), (t1, x1) in reversed(list(zip(tramos, tramos[1:]))):
        rampa = f"{x0}+({x1}-{x0})*min(1,(t-{t1:.2f})/0.4)"
        expr = f"if(lt(t,{t1:.2f}),{x0},if(lt(t,{t1 + 0.4:.2f}),{rampa},{expr}))"
    return expr


def a_vertical(video: str | Path, salida: str | Path, trayectoria: Trayectoria | None = None, ancho_salida: int = 1080,
               alto_salida: int = 1920) -> dict:
    d = info(video)
    ancho, alto = d["ancho"], d["alto"]
    ancho_recorte = int(alto * 9 / 16) // 2 * 2
    if ancho_recorte >= ancho:      # ya es vertical o casi
        correr_ok(["-i", str(video), "-vf", f"scale={ancho_salida}:{alto_salida}:force_original_aspect_ratio=decrease,"
                   f"pad={ancho_salida}:{alto_salida}:(ow-iw)/2:(oh-ih)/2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                   "-c:a", "copy", str(salida)])
        return {"modo": "ajuste", "tramos": 0}
    if trayectoria and trayectoria.caras:
        expr = expresion_x(trayectoria.tiempos, suavizar(trayectoria.centros), ancho, ancho_recorte)
        modo = "sigue la cara"
    else:
        expr = str((ancho - ancho_recorte) // 2)
        modo = "centro (no se detectaron caras)"
    correr_ok(["-i", str(video), "-vf", f"crop={ancho_recorte}:{alto}:'{expr}':0,scale={ancho_salida}:{alto_salida}",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", str(salida)])
    return {"modo": modo, "tramos": expr.count("if(lt(t,") // 2 + 1 if "if(" in expr else 1}
