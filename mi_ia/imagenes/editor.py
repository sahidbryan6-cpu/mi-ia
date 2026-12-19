"""Editor de imágenes propio: cada filtro es matemática sobre los píxeles (numpy).
PIL solo se usa para abrir y guardar archivos."""
from __future__ import annotations

import re

import numpy as np

from ..texto import sin_acentos

Imagen = np.ndarray  # float32, alto×ancho×3, valores 0..1

COLORES = {"rojo": (1, .15, .15), "verde": (.2, .85, .3), "azul": (.2, .4, 1), "amarillo": (1, .9, .2),
           "naranja": (1, .55, .1), "morado": (.6, .25, .9), "violeta": (.55, .3, .95), "rosa": (1, .45, .75),
           "cian": (.1, .9, 1), "turquesa": (.1, .8, .75), "dorado": (1, .8, .3), "marron": (.55, .35, .2),
           "blanco": (1, 1, 1), "negro": (0, 0, 0), "gris": (.5, .5, .5)}


# ---------------------------------------------------------------- utilidades
def _lum(img: Imagen) -> np.ndarray:
    return img @ np.array([0.299, 0.587, 0.114], np.float32)


def _convolucion_1d(img: Imagen, nucleo: np.ndarray, eje: int) -> Imagen:
    r = len(nucleo) // 2
    pad = [(0, 0)] * img.ndim
    pad[eje] = (r, r)
    p = np.pad(img, pad, mode="edge")
    salida = np.zeros_like(img)
    for i, w in enumerate(nucleo):
        salida += w * np.take(p, range(i, i + img.shape[eje]), axis=eje)
    return salida


def _gaussiano(sigma: float) -> np.ndarray:
    r = max(1, int(3 * sigma))
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-(x**2) / (2 * sigma**2))
    return k / k.sum()


# ---------------------------------------------------------------- filtros
def brillo(img, cantidad=0.15):
    return np.clip(img + cantidad, 0, 1)


def contraste(img, factor=1.3):
    return np.clip((img - 0.5) * factor + 0.5, 0, 1)


def saturacion(img, factor=1.4):
    gris = _lum(img)[..., None]
    return np.clip(gris + (img - gris) * factor, 0, 1)


def blanco_y_negro(img):
    return np.repeat(_lum(img)[..., None], 3, axis=2)


def sepia(img):
    m = np.array([[0.393, 0.769, 0.189], [0.349, 0.686, 0.168], [0.272, 0.534, 0.131]], np.float32)
    return np.clip(img @ m.T, 0, 1)


def invertir(img):
    return 1.0 - img


def desenfocar(img, sigma=2.5):
    k = _gaussiano(sigma)
    return _convolucion_1d(_convolucion_1d(img, k, 0), k, 1)


def enfocar(img, cantidad=1.2):
    return np.clip(img + cantidad * (img - desenfocar(img, 1.2)), 0, 1)


def bordes(img):
    """Detector de bordes de Sobel."""
    g = _lum(img)
    p = np.pad(g, 1, mode="edge")
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    mag = np.sqrt(gx**2 + gy**2)
    mag /= mag.max() or 1
    return np.repeat(mag[..., None], 3, axis=2)


def pixelar(img, bloque=12):
    h, w, _ = img.shape
    hh, ww = max(1, h // bloque), max(1, w // bloque)
    peque = redimensionar(img, ww, hh)
    return np.repeat(np.repeat(peque, bloque, 0), bloque, 1)[:h, :w] if hh * bloque >= h else redimensionar(peque, w, h)


def posterizar(img, niveles=5):
    return np.round(img * (niveles - 1)) / (niveles - 1)


def umbral(img, corte=0.5):
    return np.repeat((_lum(img) > corte)[..., None].astype(np.float32), 3, axis=2)


def vineta(img, fuerza=0.6):
    h, w, _ = img.shape
    y, x = np.ogrid[:h, :w]
    d = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2)
    return img * np.clip(1 - fuerza * (d / np.sqrt(2)) ** 2, 0, 1)[..., None]


def tinte(img, color=(1, .5, .2), fuerza=0.35):
    return np.clip(img * (1 - fuerza) + _lum(img)[..., None] * np.array(color, np.float32) * fuerza * 1.6, 0, 1)


def voltear_horizontal(img):
    return img[:, ::-1]


def voltear_vertical(img):
    return img[::-1]


def rotar(img, grados=90):
    vueltas = (int(round(grados / 90)) % 4)
    return np.rot90(img, k=-vueltas)  # positivo = horario


def recortar(img, porcentaje=0.8):
    h, w, _ = img.shape
    nh, nw = int(h * porcentaje), int(w * porcentaje)
    y, x = (h - nh) // 2, (w - nw) // 2
    return img[y : y + nh, x : x + nw]


def redimensionar(img, ancho: int, alto: int) -> Imagen:
    """Interpolación bilineal propia."""
    h, w, _ = img.shape
    ys = np.linspace(0, h - 1, alto)
    xs = np.linspace(0, w - 1, ancho)
    y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    fy, fx = (ys - y0)[:, None, None], (xs - x0)[None, :, None]
    arriba = img[y0][:, x0] * (1 - fx) + img[y0][:, x1] * fx
    abajo = img[y1][:, x0] * (1 - fx) + img[y1][:, x1] * fx
    return (arriba * (1 - fy) + abajo * fy).astype(np.float32)


def caricatura(img):
    suave = posterizar(desenfocar(img, 1.5), 6)
    linea = bordes(img)[..., :1] > 0.25
    return np.where(linea, 0.05, suave)


def dibujo_lapiz(img):
    g = _lum(img)
    inv = 1 - desenfocar(np.repeat((1 - g)[..., None], 3, 2), 4)[..., 0]
    boceto = np.clip(g / np.maximum(inv, 1e-3), 0, 1)
    return np.repeat(boceto[..., None], 3, axis=2)


def acuarela(img):
    """Manchas suaves de color + bordes de pigmento + textura de papel."""
    suave = posterizar(desenfocar(img, 1.6), 9)
    borde = bordes(suave)[..., :1]
    rng = np.random.default_rng(1)
    papel = 0.92 + 0.08 * rng.random(img.shape[:2] + (1,)).astype(np.float32)
    return np.clip((suave * 0.85 + 0.15) * papel * (1 - borde * 0.25), 0, 1)


def oleo(img):
    return saturacion(posterizar(desenfocar(img, 1.2), 12), 1.25)


def neon(img):
    """Bordes brillantes de colores sobre fondo oscuro."""
    b = bordes(img)
    color = saturacion(img, 2.0)
    return np.clip(img * 0.25 + color * b * 1.6 + desenfocar(color * b, 4) * 1.2, 0, 1)


# ---------------------------------------------------------------- instrucciones en español
REGLAS: list[tuple[str, callable, str]] = [
    (r"blanco y negro|escala de grises|grises|monocrom", blanco_y_negro, "Blanco y negro (luminancia ponderada)"),
    (r"sepia|antigu|vieja|retro", sepia, "Tono sepia"),
    (r"invert|inviert|negativ", invertir, "Colores invertidos"),
    (r"mas (?:brillante|clara|luz)|aclara|ilumina|sube el brillo", brillo, "Más brillo"),
    (r"mas oscura|oscurec|baja el brillo|menos brillo", lambda i: brillo(i, -0.15), "Menos brillo"),
    (r"mas contraste|contrasta", contraste, "Más contraste"),
    (r"menos contraste|suaviza los tonos", lambda i: contraste(i, 0.75), "Menos contraste"),
    (r"mas color|mas saturad|colores mas vivos|vivos|satura", saturacion, "Colores más vivos"),
    (r"menos color|desatura|apagad", lambda i: saturacion(i, 0.5), "Colores más apagados"),
    (r"desenfoc|borros|difumin", desenfocar, "Desenfoque gaussiano"),
    (r"(?<!des)enfoc|nitidez|mas nitida|afila", enfocar, "Más nitidez"),
    (r"\bbordes(?! oscuros)|contornos|lineas", bordes, "Detección de bordes (Sobel)"),
    (r"pixel", pixelar, "Efecto pixelado"),
    (r"posteriz|poster", posterizar, "Posterizado"),
    (r"caricatura|dibujo animado|comic|cartoon", caricatura, "Estilo caricatura"),
    (r"acuarela", acuarela, "Estilo acuarela (manchas, pigmento y papel)"),
    (r"oleo|pintura|impresionis", oleo, "Estilo óleo"),
    (r"neon|cyberpunk", neon, "Estilo neón (bordes brillantes)"),
    (r"lapiz|boceto|dibujo(?! animado)", dibujo_lapiz, "Dibujo a lápiz"),
    (r"vineta|bordes oscuros", vineta, "Viñeta"),
    (r"espejo|volte\w* horizontal|refleja", voltear_horizontal, "Espejo horizontal"),
    (r"volte\w* vertical|boca abajo|de cabeza", voltear_vertical, "Volteada en vertical"),
    (r"recort", recortar, "Recorte al 80 % central"),
    (r"blanco puro|umbral|dos colores", umbral, "Umbral blanco/negro"),
]


def interpretar(instruccion: str) -> list[tuple[callable, str]]:
    """Convierte "hazla blanco y negro y gírala 90 grados" en una lista de operaciones."""
    t = sin_acentos(instruccion.lower()).replace("ñ", "n")
    ops: list[tuple[int, callable, str]] = []
    for patron, funcion, nombre in REGLAS:
        m = re.search(patron, t)
        if m:
            ops.append((m.start(), funcion, nombre))
    giro = re.search(r"(?:gira|rota)\w*(?:\s+\w+)?\s+(\d+)\s*(?:grados|°)?", t)
    if giro or re.search(r"\b(gira|rota)", t):
        grados = int(giro.group(1)) if giro else 90
        if "izquierda" in t or "antihorario" in t:
            grados = -grados
        ops.append(((giro or re.search(r"gira|rota", t)).start(), lambda i, g=grados: rotar(i, g), f"Giro de {grados}°"))
    for nombre_color, rgb in COLORES.items():
        if nombre_color in {"blanco", "negro"} and "blanco y negro" in t:
            continue
        m = re.search(rf"(?:tono|tinte|filtro|color|mas|hazla|ponla)\s+\w*\s*{nombre_color}", t)
        if m:
            ops.append((m.start(), lambda i, c=rgb: tinte(i, c), f"Tinte {nombre_color}"))
            break
    tam = re.search(r"(\d{2,4})\s*[x×]\s*(\d{2,4})", t)
    if tam:
        w, h = int(tam.group(1)), int(tam.group(2))
        ops.append((tam.start(), lambda i, w=w, h=h: redimensionar(i, w, h), f"Tamaño {w}×{h}"))
    return [(f, n) for _, f, n in sorted(ops, key=lambda o: o[0])]


def aplicar(img: Imagen, instruccion: str) -> tuple[Imagen, list[str]]:
    ops = interpretar(instruccion)
    pasos = []
    for funcion, nombre in ops:
        img = funcion(img)
        pasos.append(nombre)
    return img.astype(np.float32), pasos
