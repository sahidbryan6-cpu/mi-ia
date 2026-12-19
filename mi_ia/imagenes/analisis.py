"""Ver una imagen: medidas propias (luz, color, nitidez, composición) + los ojos (red convolucional).

Devuelve un informe con datos, colores dominantes (k-medias hecho a mano) y una descripción en español.
"""
from __future__ import annotations

import colorsys
from dataclasses import dataclass, field

import numpy as np

NOMBRES_TONO = [(15, "rojo"), (40, "naranja"), (65, "amarillo"), (95, "verde lima"), (160, "verde"),
                (195, "turquesa"), (250, "azul"), (285, "violeta"), (330, "rosa"), (360, "rojo")]


def nombre_color(rgb) -> str:
    r, g, b = (float(c) for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if l < 0.12:
        return "negro"
    if l > 0.9 and s < 0.35:
        return "blanco"
    if s < 0.15:
        return "gris oscuro" if l < 0.4 else "gris claro" if l > 0.65 else "gris"
    grados = h * 360
    tono = next(n for limite, n in NOMBRES_TONO if grados <= limite)
    if tono in {"naranja", "rojo"} and l < 0.35 and s < 0.7:
        tono = "marrón"
    if tono == "naranja" and 0.6 < l and s < 0.6:
        tono = "beige"
    if s < 0.3 and tono not in {"marrón", "beige"}:
        tono = f"{tono} grisáceo"
    if l < 0.3:
        return f"{tono} oscuro"
    if l > 0.72:
        return f"{tono} claro"
    return tono


def kmedias(pixeles: np.ndarray, k: int = 5, iteraciones: int = 12, semilla: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Agrupa los colores en k grupos: devuelve centros y proporción de cada uno (k-means++ para empezar)."""
    rng = np.random.default_rng(semilla)
    centros = [pixeles[rng.integers(len(pixeles))]]
    for _ in range(k - 1):
        d = np.min([((pixeles - c) ** 2).sum(1) for c in centros], axis=0)
        centros.append(pixeles[rng.choice(len(pixeles), p=d / d.sum())] if d.sum() > 0 else pixeles[0])
    centros = np.array(centros)
    for _ in range(iteraciones):
        etiquetas = ((pixeles[:, None, :] - centros[None]) ** 2).sum(2).argmin(1)
        nuevos = np.array([pixeles[etiquetas == j].mean(0) if (etiquetas == j).any() else centros[j] for j in range(k)])
        if np.allclose(nuevos, centros, atol=1e-4):
            break
        centros = nuevos
    proporcion = np.bincount(etiquetas, minlength=k) / len(etiquetas)
    orden = np.argsort(-proporcion)
    return centros[orden], proporcion[orden]


@dataclass
class Informe:
    ancho: int
    alto: int
    datos: dict = field(default_factory=dict)
    colores: list[dict] = field(default_factory=list)
    objetos: list[tuple[str, float]] = field(default_factory=list)
    descripcion: str = ""
    pasos: list[str] = field(default_factory=list)


def _lum(img):
    return img @ np.array([0.299, 0.587, 0.114], np.float32)


def _nitidez(lum: np.ndarray) -> float:
    lap = -4 * lum[1:-1, 1:-1] + lum[:-2, 1:-1] + lum[2:, 1:-1] + lum[1:-1, :-2] + lum[1:-1, 2:]
    return float(lap.var())


def _composicion(lum: np.ndarray) -> dict:
    h, w = lum.shape
    tercios = np.array([[lum[i * h // 3:(i + 1) * h // 3, j * w // 3:(j + 1) * w // 3].mean() for j in range(3)] for i in range(3)])
    i, j = np.unravel_index(tercios.argmax(), tercios.shape)
    zonas = [["arriba a la izquierda", "arriba al centro", "arriba a la derecha"],
             ["a la izquierda", "en el centro", "a la derecha"],
             ["abajo a la izquierda", "abajo al centro", "abajo a la derecha"]]
    filas = lum.mean(1)
    cambio = np.abs(np.diff(np.convolve(filas, np.ones(5) / 5, mode="same")))
    horizonte = int(cambio[h // 8: -h // 8].argmax() + h // 8) if h > 16 else None
    simetria = 1 - float(np.abs(lum - lum[:, ::-1]).mean()) * 2
    return {"zona_luminosa": zonas[i][j], "horizonte": horizonte, "fuerza_horizonte": float(cambio.max()),
            "simetria": max(0.0, simetria)}


def _escena(img: np.ndarray, lum: np.ndarray) -> list[str]:
    """Pistas de qué hay en la imagen a partir de dónde están los colores."""
    h = img.shape[0]
    arriba, abajo = img[: h // 3], img[2 * h // 3:]
    pistas = []
    r, g, b = arriba.reshape(-1, 3).mean(0)
    if b > r and b > g * 0.95 and arriba.mean() > 0.35:
        pistas.append("parece haber cielo en la parte de arriba")
    elif arriba.mean() < 0.12:
        pistas.append("la parte de arriba es muy oscura (¿noche o espacio?)")
    elif r > b * 1.25 and arriba.mean() > 0.35:
        pistas.append("la parte de arriba tiene tonos cálidos, como un atardecer")
    rb, gb, bb = abajo.reshape(-1, 3).mean(0)
    if gb > rb * 1.1 and gb > bb * 1.1:
        pistas.append("abajo predomina el verde: vegetación o césped")
    elif bb > rb * 1.15 and bb > 0.25:
        pistas.append("abajo hay tonos azules: posiblemente agua")
    elif rb > 0.55 and gb > 0.45 and bb < 0.45:
        pistas.append("abajo hay tonos arena")
    if (lum > 0.92).mean() > 0.25:
        pistas.append("muchas zonas casi blancas (nieve, papel o sobreexposición)")
    return pistas


def analizar(img: np.ndarray, ojos=None) -> Informe:
    alto, ancho = img.shape[:2]
    inf = Informe(ancho, alto)
    lum = _lum(img)
    croma = img.max(2) - img.min(2)  # cuánto color hay de verdad en cada píxel (0 = gris)
    brillo, contraste, saturacion = float(lum.mean()), float(lum.std()), float(croma.mean())
    nitidez = _nitidez(lum)
    comp = _composicion(lum)
    inf.datos = {"brillo": round(brillo, 3), "contraste": round(contraste, 3), "saturación": round(saturacion, 3),
                 "nitidez": round(nitidez * 1000, 2), "proporción": f"{ancho / alto:.2f}:1", **{
                     k: (round(v, 3) if isinstance(v, float) else v) for k, v in comp.items()}}
    inf.pasos.append(f"Medí {ancho}×{alto} píxeles: brillo {brillo:.0%}, contraste {contraste:.0%}, saturación {saturacion:.0%}.")

    muestra = img.reshape(-1, 3)
    muestra = muestra[np.random.default_rng(0).choice(len(muestra), min(6000, len(muestra)), replace=False)]
    centros, prop = kmedias(muestra, k=6)
    vistos = {}
    for c, p in zip(centros, prop):
        nombre = nombre_color(c)
        hexa = "#{:02x}{:02x}{:02x}".format(*(np.clip(c, 0, 1) * 255).astype(int))
        if nombre in vistos:
            vistos[nombre]["porcentaje"] += float(p) * 100
        else:
            vistos[nombre] = {"nombre": nombre, "hex": hexa, "porcentaje": float(p) * 100}
    inf.colores = [{**v, "porcentaje": round(v["porcentaje"], 1)} for v in vistos.values() if v["porcentaje"] >= 3]
    inf.pasos.append("Agrupé los colores con k-medias (6 grupos) y les puse nombre según su tono, luz y saturación.")

    if ojos is not None:
        inf.objetos = ojos.ver(img)
        inf.pasos.append("Pasé la imagen por mi red convolucional (entrenada desde cero con 50 000 fotos).")

    inf.descripcion = _describir(inf, brillo, contraste, saturacion, nitidez, comp, _escena(img, lum))
    return inf


def _describir(inf, brillo, contraste, saturacion, nitidez, comp, pistas) -> str:
    luz = "muy oscura" if brillo < 0.2 else "oscura" if brillo < 0.38 else "muy luminosa" if brillo > 0.72 else "de luz equilibrada"
    color = "casi sin color" if saturacion < 0.06 else "de colores suaves" if saturacion < 0.2 else "de colores vivos"
    forma = "horizontal" if inf.ancho > inf.alto * 1.1 else "vertical" if inf.alto > inf.ancho * 1.1 else "cuadrada"
    partes = [f"Es una imagen {forma} de {inf.ancho}×{inf.alto} píxeles, {luz} y {color}."]
    if inf.colores:
        principales = ", ".join(f"{c['nombre']} ({c['porcentaje']:.0f} %)" for c in inf.colores[:3])
        partes.append(f"Los colores que más ocupan son {principales}.")
    partes.append(f"La zona más luminosa está {comp['zona_luminosa']}.")
    if contraste > 0.28:
        partes.append("Tiene mucho contraste entre luces y sombras.")
    elif contraste < 0.1:
        partes.append("Tiene poco contraste: se ve plana o con niebla.")
    partes.append("Se ve nítida y con detalle." if nitidez > 0.004 else "Se ve suave o algo desenfocada." if nitidez < 0.0006 else "")
    if comp["horizonte"] and comp["fuerza_horizonte"] > 0.02:
        pos = comp["horizonte"] / inf.alto
        donde = "en el tercio superior" if pos < 0.4 else "en el tercio inferior" if pos > 0.6 else "cerca de la mitad"
        partes.append(f"Hay una línea horizontal marcada (tipo horizonte) {donde}.")
    if comp["simetria"] > 0.85:
        partes.append("Es bastante simétrica de izquierda a derecha.")
    if pistas:
        partes.append("Pistas de la escena: " + "; ".join(pistas) + ".")
    if inf.objetos:
        nombre, prob = inf.objetos[0]
        if prob >= 0.55:
            partes.append(f"Mis ojos creen que el objeto principal es un/a **{nombre}** ({prob:.0%} de seguridad).")
        else:
            otros = ", ".join(f"{n} ({p:.0%})" for n, p in inf.objetos)
            partes.append(f"No reconozco con seguridad el objeto (solo conozco 10 tipos); mis mejores apuestas: {otros}.")
    return " ".join(p for p in partes if p)
