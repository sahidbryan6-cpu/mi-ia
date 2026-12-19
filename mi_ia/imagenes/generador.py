"""Generador de imágenes propio: lee la descripción en español y pinta la escena capa por capa.

No es un modelo de difusión: es un pintor procedural. Entiende
  · momento del día: día, amanecer, atardecer, noche
  · elementos: montañas, mar/lago, río, playa, desierto, nieve, bosque/árboles, ciudad, casa, flores,
               sol, luna, estrellas, nubes, aurora, arcoíris, lluvia, espacio/planeta/galaxia
  · estilos: realista (por defecto), acuarela, pixel, neón/synthwave, minimalista, boceto, antiguo, caricatura
  · colores del cielo ("cielo morado"), tamaño ("cuadrada", "vertical", "1024x768") y semilla ("semilla 7")
y devuelve la imagen y la lista de decisiones que tomó para pintarla.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from ..texto import sin_acentos
from . import editor

Img = np.ndarray

ELEMENTOS = {
    "montanas": r"montan|cordillera|cerro|monte|volcan|sierra|picos",
    "mar": r"\bmar\b|oceano|olas|costa|marino",
    "lago": r"lago|laguna|estanque",
    "rio": r"\brio\b|arroyo",
    "playa": r"playa|arena|costa",
    "desierto": r"desierto|dunas|arido",
    "nieve": r"nieve|nevad|invierno|hielo|glaciar",
    "bosque": r"bosque|selva|arbol|pino|jungla",
    "ciudad": r"ciudad|edificio|rascacielo|urbano|metropoli",
    "casa": r"\bcasa|cabana|hogar|choza",
    "flores": r"flor|jardin|pradera|primavera",
    "sol": r"\bsol\b|soleado",
    "luna": r"\bluna\b|lunar",
    "estrellas": r"estrell|constelac",
    "nubes": r"nube|nublad",
    "aurora": r"aurora|boreal",
    "arcoiris": r"arco ?iris",
    "lluvia": r"lluvi|llovien|tormenta",
    "espacio": r"espacio|galaxia|nebulosa|planeta|cosmos|universo|saturno",
}
MOMENTOS = {"noche": r"noche|nocturn|medianoche|oscur", "atardecer": r"atardecer|ocaso|puesta de sol|tarde",
            "amanecer": r"amanecer|alba|madrugada|salida del sol", "dia": r"\bdia\b|mediodia|soleado|manana"}
ESTILOS = {"acuarela": r"acuarela", "pixel": r"pixel|8 ?bits|retro juego", "neon": r"neon|synthwave|cyberpunk|futurist",
           "minimalista": r"minimal|plano|simple", "boceto": r"boceto|lapiz|dibujo a mano",
           "antiguo": r"antigu|vieja|sepia|vintage", "caricatura": r"caricatura|caricatur|dibujo animado|cartoon",
           "oleo": r"oleo|pintura al oleo|impresionis"}

CIELOS = {  # arriba, medio, horizonte
    "dia": ((.20, .45, .90), (.45, .68, .97), (.78, .88, 1.0)),
    "amanecer": ((.25, .32, .65), (.85, .55, .60), (1.0, .78, .55)),
    "atardecer": ((.16, .10, .38), (.85, .32, .38), (1.0, .68, .30)),
    "noche": ((.01, .01, .06), (.03, .05, .16), (.09, .12, .28)),
    "espacio": ((0, 0, .01), (.01, .0, .03), (.02, .01, .05)),
}


@dataclass
class Plan:
    momento: str = "dia"
    elementos: set[str] = field(default_factory=set)
    estilo: str = "realista"
    ancho: int = 768
    alto: int = 512
    semilla: int = 0
    color_cielo: tuple | None = None

    def describir(self) -> list[str]:
        nombres = {"montanas": "montañas", "rio": "río", "arcoiris": "arcoíris", "dia": "día"}
        elems = ", ".join(nombres.get(e, e) for e in sorted(self.elementos)) or "paisaje sencillo"
        return [f"Momento del día: {nombres.get(self.momento, self.momento)}", f"Elementos: {elems}",
                f"Estilo: {self.estilo}", f"Tamaño: {self.ancho}×{self.alto} px",
                f"Semilla: {self.semilla} (pide «otra versión» para variar)"]


def entender(descripcion: str, semilla: int | None = None) -> Plan:
    t = sin_acentos(descripcion.lower()).replace("ñ", "n")
    plan = Plan()
    plan.elementos = {e for e, p in ELEMENTOS.items() if re.search(p, t)}
    plan.momento = next((m for m, p in MOMENTOS.items() if re.search(p, t)), None) or (
        "noche" if plan.elementos & {"luna", "estrellas", "aurora"} else "dia")
    if "espacio" in plan.elementos:
        plan.momento = "espacio"
    plan.estilo = next((e for e, p in ESTILOS.items() if re.search(p, t)), "realista")
    if "cuadrad" in t:
        plan.ancho = plan.alto = 640
    elif "vertical" in t or "retrato" in t:
        plan.ancho, plan.alto = 512, 768
    tam = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", t)
    if tam:
        plan.ancho, plan.alto = (min(1600, max(128, int(v))) for v in tam.groups())
    cielo = re.search(r"cielo\s+(\w+)", t)
    if cielo and cielo.group(1) in editor.COLORES:
        plan.color_cielo = editor.COLORES[cielo.group(1)]
    s = re.search(r"semilla\s+(\d+)", t)
    plan.semilla = int(s.group(1)) if s else (semilla if semilla is not None else int(np.random.default_rng().integers(1e6)))
    # sin nada reconocible: un paisaje con montañas y lago
    if not plan.elementos - {"sol", "luna", "estrellas", "nubes"}:
        plan.elementos |= {"montanas", "lago"} if plan.momento != "espacio" else set()
    if plan.momento in {"dia", "amanecer", "atardecer"} and "luna" not in plan.elementos:
        plan.elementos.add("sol")
    if plan.momento == "noche" and "sol" in plan.elementos:
        plan.elementos.discard("sol")
        plan.elementos.add("luna")
    if plan.momento == "noche":
        plan.elementos.add("estrellas")
    return plan


# ---------------------------------------------------------------- ruido
def _interp(rejilla: np.ndarray, alto: int, ancho: int) -> np.ndarray:
    gy, gx = rejilla.shape
    y = np.linspace(0, gy - 1.001, alto, dtype=np.float32)
    x = np.linspace(0, gx - 1.001, ancho, dtype=np.float32)
    y0, x0 = y.astype(int), x.astype(int)
    ty, tx = y - y0, x - x0
    ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
    a, b = rejilla[y0][:, x0], rejilla[y0][:, x0 + 1]
    c, d = rejilla[y0 + 1][:, x0], rejilla[y0 + 1][:, x0 + 1]
    arriba = a + (b - a) * tx
    abajo = c + (d - c) * tx
    return arriba + (abajo - arriba) * ty[:, None]


def fbm(alto: int, ancho: int, rng, escala: int = 4, octavas: int = 5) -> np.ndarray:
    """Ruido fractal: suma de ruidos cada vez más finos (nubes, texturas, terreno)."""
    total = np.zeros((alto, ancho), np.float32)
    amp, suma = 1.0, 0.0
    for o in range(octavas):
        n = escala * 2 ** o
        total += amp * _interp(rng.random((n + 1, int(n * ancho / alto) + 2)).astype(np.float32), alto, ancho)
        suma += amp
        amp *= 0.5
    return total / suma


def perfil(ancho: int, rng, escala: int = 3, octavas: int = 6) -> np.ndarray:
    """Ruido fractal de una dimensión (siluetas de montañas, orillas)."""
    total = np.zeros(ancho, np.float32)
    amp, suma = 1.0, 0.0
    x = np.linspace(0, 1, ancho, dtype=np.float32)
    for o in range(octavas):
        n = escala * 2 ** o
        puntos = rng.random(n + 1).astype(np.float32)
        pos = x * n
        i = np.minimum(pos.astype(int), n - 1)
        t = pos - i
        t = t * t * (3 - 2 * t)
        total += amp * (puntos[i] + (puntos[i + 1] - puntos[i]) * t)
        suma += amp
        amp *= 0.5
    total -= total.min()
    return total / (total.max() + 1e-6)  # de 0 a 1: picos y valles bien marcados


def _suave(x, a, b):
    t = np.clip((x - a) / (b - a + 1e-6), 0, 1)
    return t * t * (3 - 2 * t)


def _mezclar(img: Img, color, alfa: np.ndarray) -> None:
    alfa = np.clip(alfa, 0, 1)[..., None]
    img *= 1 - alfa
    img += alfa * np.asarray(color, np.float32)


# ---------------------------------------------------------------- capas
class Lienzo:
    def __init__(self, plan: Plan):
        self.p = plan
        self.h, self.w = plan.alto, plan.ancho
        self.rng = np.random.default_rng(plan.semilla)
        self.img = np.zeros((self.h, self.w, 3), np.float32)
        self.yy, self.xx = np.mgrid[0:self.h, 0:self.w].astype(np.float32)
        hay_agua = plan.elementos & {"mar", "lago", "playa"}
        self.horizonte = int(self.h * (0.58 if hay_agua else 0.66))
        self.sol = (self.w * self.rng.uniform(0.6, 0.78), self._altura_sol())
        self.suelo = np.full(self.w, float(self.horizonte))  # dónde empieza el suelo en cada columna

    def _altura_sol(self) -> float:
        return {"dia": 0.18, "amanecer": 0.5, "atardecer": 0.48}.get(self.p.momento, 0.2) * self.h

    def colores_cielo(self):
        arriba, medio, abajo = (np.array(c, np.float32) for c in CIELOS[self.p.momento])
        if self.p.estilo == "neon":
            arriba, medio, abajo = np.array([.05, .0, .15]), np.array([.45, .05, .5]), np.array([1, .35, .55])
        if self.p.color_cielo:
            c = np.array(self.p.color_cielo, np.float32)
            arriba, medio, abajo = arriba * .4 + c * .4, medio * .4 + c * .6, abajo * .5 + c * .5
        return arriba, medio, abajo

    def cielo(self):
        arriba, medio, abajo = self.colores_cielo()
        t = (self.yy / self.horizonte)[..., None].clip(0, 1)
        self.img[:] = np.where(t < 0.55, arriba + (medio - arriba) * (t / 0.55), medio + (abajo - medio) * ((t - 0.55) / 0.45))
        if self.p.momento in {"atardecer", "amanecer"} or self.p.estilo == "neon":
            d = np.hypot(self.xx - self.sol[0], (self.yy - self.sol[1]) * 1.6)
            self.img += np.array([1, .55, .25]) * (np.exp(-d / (self.w * 0.35)) * 0.35)[..., None]

    def estrellas(self):
        n = int(self.w * self.h * (0.0025 if self.p.momento == "espacio" else 0.0012))
        ys = self.rng.integers(0, self.horizonte if self.p.momento != "espacio" else self.h, n)
        xs = self.rng.integers(0, self.w, n)
        brillo = self.rng.random(n) ** 3
        tono = np.stack([np.ones(n), 0.9 + 0.1 * self.rng.random(n), 0.8 + 0.2 * self.rng.random(n)], 1)
        self.img[ys, xs] = np.maximum(self.img[ys, xs], tono * (0.4 + 0.6 * brillo)[:, None])
        for y, x in zip(ys[brillo > 0.85], xs[brillo > 0.85]):  # las más brillantes con destello
            d = np.hypot(self.xx[max(0, y - 6):y + 7, max(0, x - 6):x + 7] - x, self.yy[max(0, y - 6):y + 7, max(0, x - 6):x + 7] - y)
            self.img[max(0, y - 6):y + 7, max(0, x - 6):x + 7] += (np.exp(-d / 1.6) * 0.5)[..., None]

    def nebulosa(self):
        n1, n2 = fbm(self.h, self.w, self.rng, 2, 6), fbm(self.h, self.w, self.rng, 3, 6)
        self.img += np.array([.55, .15, .75]) * (_suave(n1, .5, .85) * .55)[..., None]
        self.img += np.array([.1, .45, .85]) * (_suave(n2, .55, .9) * .45)[..., None]

    def planeta(self):
        cx, cy, r = self.w * self.rng.uniform(.3, .7), self.h * self.rng.uniform(.35, .6), self.h * self.rng.uniform(.18, .28)
        d = np.hypot(self.xx - cx, self.yy - cy)
        dentro = d < r
        luz = np.clip(((self.xx - cx) * -0.6 + (self.yy - cy) * -0.5) / r * 0.6 + 0.55, 0.05, 1)
        bandas = 0.5 + 0.5 * np.sin((self.yy - cy) / r * 9 + fbm(self.h, self.w, self.rng, 3, 3) * 6)
        base = np.array(self.rng.choice([[.85, .6, .35], [.35, .55, .9], [.8, .4, .3], [.5, .75, .6]]), np.float32)
        color = base * (0.7 + 0.3 * bandas[..., None]) * luz[..., None]
        borde = _suave(r - d, 0, 2.5)
        self.img[:] = self.img * (1 - borde[..., None]) + color * borde[..., None]
        self.img += np.array([.4, .6, 1]) * (np.exp(-np.abs(d - r) / 6) * 0.35 * ~dentro)[..., None]
        if self.rng.random() < 0.6:  # anillo
            ry = (self.yy - cy) / 0.28
            da = np.hypot(self.xx - cx, ry)
            anillo = _suave(da, r * 1.3, r * 1.35) * (1 - _suave(da, r * 1.9, r * 2.0))
            delante = (self.yy > cy) | ~dentro
            _mezclar(self.img, base * 1.1, anillo * 0.75 * delante)

    def sol_(self):
        x, y = self.sol
        r = self.h * (0.07 if self.p.momento == "dia" else 0.09)
        d = np.hypot(self.xx - x, self.yy - y)
        color = np.array([1, .97, .85] if self.p.momento == "dia" else [1, .75, .4], np.float32)
        if self.p.estilo == "neon":
            r = self.h * 0.2
            franjas = (np.sin(self.yy / 6) > (self.yy - y) / r * 1.5 - 0.2) | (self.yy < y)
            grad = np.array([1, .85, .2]) + (np.array([1, .2, .6]) - np.array([1, .85, .2])) * ((self.yy - (y - r)) / (2 * r)).clip(0, 1)[..., None]
            alfa = _suave(r - d, 0, 2) * franjas
            self.img[:] = self.img * (1 - alfa[..., None]) + grad * alfa[..., None]
        else:
            _mezclar(self.img, color, _suave(r - d, 0, 2))
        self.img += color * (np.exp(-d / (r * 2.2)) * 0.45)[..., None]

    def luna(self):
        x, y, r = self.w * self.rng.uniform(.15, .35), self.h * self.rng.uniform(.15, .3), self.h * 0.06
        d = np.hypot(self.xx - x, self.yy - y)
        crateres = 0.85 + 0.15 * fbm(self.h, self.w, self.rng, 12, 3)
        _mezclar(self.img, np.array([.95, .95, .88]) * crateres[..., None], _suave(r - d, 0, 1.5)[..., None][..., 0])
        self.img += np.array([.6, .7, .9]) * (np.exp(-d / (r * 2.5)) * 0.3)[..., None]

    def nubes(self):
        n = fbm(self.h, self.w, self.rng, 3, 6)
        estirada = n * (1 - 0.4 * np.abs(self.yy / self.horizonte - 0.35))
        alfa = _suave(estirada, 0.52, 0.72) * (self.yy < self.horizonte) * 0.85
        luz = {"atardecer": (1, .7, .6), "amanecer": (1, .85, .75), "noche": (.25, .27, .35)}.get(self.p.momento, (1, 1, 1))
        sombra = np.array(luz, np.float32) * (0.75 + 0.25 * (1 - n))[..., None]
        _mezclar(self.img, sombra, alfa)

    def aurora(self):
        x = self.xx / self.w
        centro = self.h * (0.22 + 0.08 * np.sin(x * 7 + self.rng.random() * 6) + 0.05 * perfil(self.w, self.rng, 4, 4))
        cortina = np.exp(-np.clip(self.yy - centro, 0, None) / (self.h * 0.12)) * (self.yy > centro - self.h * 0.02)
        rayos = 0.6 + 0.4 * np.sin(x * 140 + fbm(self.h, self.w, self.rng, 6, 3) * 8)
        fuerza = cortina * rayos * (self.yy < self.horizonte) * 0.7
        self.img += np.array([.15, 1, .55]) * fuerza[..., None]
        self.img += np.array([.6, .2, .8]) * (fuerza * _suave(centro - self.yy + self.h * .05, 0, self.h * .06))[..., None]

    def montanas(self):
        capas = 3
        _, _, horizonte_c = self.colores_cielo()
        for i in range(capas):
            lejania = 1 - i / capas
            amp = self.h * (0.30 - 0.06 * i)
            base = self.horizonte + (8 if i == capas - 1 else 0)
            alturas = base - amp * (0.25 + 0.75 * perfil(self.w, self.rng, 2 + i, 7) ** 1.3)
            mascara = self.yy >= alturas[None, :]
            roca = np.array([.30, .32, .36] if self.p.momento != "atardecer" else [.35, .25, .32], np.float32)
            if "desierto" in self.p.elementos:
                roca = np.array([.62, .42, .28], np.float32)
            textura = 0.85 + 0.3 * fbm(self.h, self.w, self.rng, 8, 4)
            color = roca * textura[..., None]
            # niebla atmosférica: lo lejano se parece al cielo
            color = color * (1 - lejania * 0.6) + horizonte_c * lejania * 0.6
            if self.p.momento == "noche":
                color *= 0.35
            if "nieve" in self.p.elementos or amp > self.h * 0.2:
                cota = alturas.min() + amp * (0.35 + 0.25 * fbm(self.h, self.w, self.rng, 6, 4))
                vetas = 0.6 + 0.4 * fbm(self.h, self.w, self.rng, 24, 3)  # la nieve se queda en las grietas
                nieve = _suave(cota - self.yy, -4, 10) * _suave(vetas, 0.55, 0.75)
                nieve = np.maximum(nieve, _suave(cota - amp * 0.15 - self.yy, 0, 8))
                color = color * (1 - nieve[..., None]) + np.array([.95, .96, 1]) * (0.4 if self.p.momento == "noche" else 1) * nieve[..., None]
            if self.p.estilo == "neon":
                color = np.array([.12, .02, .2]) * np.ones_like(color)
                borde = np.exp(-np.abs(self.yy - alturas[None, :]) / 1.5) * 0.9
                self.img += np.array([.1, .9, 1]) * borde[..., None] * (self.yy <= alturas[None, :] + 3)[..., None]
            self.img[mascara] = color[mascara]
            self.suelo = np.minimum(self.suelo, alturas)

    def terreno(self):
        """Suelo bajo el horizonte según los elementos: hierba, arena, nieve o rejilla neón."""
        abajo = self.yy >= self.horizonte
        t = ((self.yy - self.horizonte) / (self.h - self.horizonte)).clip(0, 1)
        ruido = fbm(self.h, self.w, self.rng, 10, 5)
        if self.p.estilo == "neon":
            color = np.array([.06, .0, .12]) * np.ones_like(self.img)
            z = 1 / (t + 0.02)  # profundidad: las líneas se juntan hacia el horizonte
            lineas_h = np.abs(np.sin(z * 3)) < 0.08 * (1 + t * 3)
            lineas_v = np.abs(np.sin((self.xx - self.w / 2) / (t * self.w * 0.08 + 1))) < 0.06 + t * 0.1
            rej = (lineas_h | lineas_v) * abajo
            color = color + np.array([1, .2, .8]) * rej[..., None] * (0.4 + 0.6 * t)[..., None]
        elif "desierto" in self.p.elementos:
            dunas = 0.5 + 0.5 * np.sin(self.xx / 60 + self.yy / 9 + ruido * 6)
            color = np.array([.93, .74, .48]) * (0.75 + 0.25 * dunas)[..., None]
        elif "nieve" in self.p.elementos:
            color = np.array([.9, .93, 1.0]) * (0.85 + 0.15 * ruido)[..., None]
        elif "ciudad" in self.p.elementos:  # calles y parques oscuros
            color = np.array([.16, .16, .19]) * (0.8 + 0.4 * ruido)[..., None]
            farolas = (np.abs(np.sin(self.xx / 23)) > 0.995) & (np.abs(self.yy - self.horizonte - 12) < 2)
            color[farolas] = (1, .8, .4)
        else:
            color = (np.array([.25, .55, .2]) * (1 - t)[..., None] + np.array([.12, .38, .12]) * t[..., None]) * (0.8 + 0.4 * ruido)[..., None]
        if self.p.momento == "noche" and "ciudad" not in self.p.elementos:
            color = color * (0.45 if "nieve" in self.p.elementos else 0.3)
        elif self.p.momento in {"atardecer", "amanecer"}:
            color = color * np.array([1, .8, .7])
        self.img[abajo] = color[abajo]

    def agua(self, lago: bool):
        inicio = self.horizonte
        abajo = self.yy >= inicio
        if lago:  # orilla de hierba en primer plano
            orilla = self.h - (self.h - inicio) * (0.12 + 0.18 * perfil(self.w, self.rng, 2, 5))
            abajo &= self.yy < orilla[None, :]
        t = ((self.yy - inicio) / (self.h - inicio)).clip(0, 1)
        olas = fbm(self.h, self.w, self.rng, 3, 4)
        detalle = fbm(self.h, self.w, self.rng, 20, 3)
        ondas = np.sin(self.yy * (1.2 - t * 0.7) + olas * 6 + detalle * 3) * 0.5 + 0.5
        # reflejo invertido, desplazado un poco por las olas (el agua no es un espejo perfecto)
        espejo = np.clip(2 * inicio - self.yy + (ondas - 0.5) * (2 + t * 6), 0, self.h - 1).astype(int)
        reflejo = self.img[espejo, self.xx.astype(int)]
        profundo = np.array([.02, .12, .25]) if self.p.momento != "noche" else np.array([.0, .02, .06])
        color = reflejo * (0.55 - 0.25 * t)[..., None] + profundo * (0.45 + 0.25 * t)[..., None]
        color += 0.035 * (ondas[..., None] - 0.5)
        if "sol" in self.p.elementos or "luna" in self.p.elementos:  # estela brillante del astro
            x = self.sol[0] if "sol" in self.p.elementos else self.w * 0.25
            estela = np.exp(-np.abs(self.xx - x) / (8 + t * 60)) * (ondas > 0.6) * 0.6
            color += np.array([1, .85, .6] if "sol" in self.p.elementos else [.8, .85, 1]) * estela[..., None]
        self.img[abajo] = color[abajo]

    def playa(self):
        orilla = self.horizonte + (self.h - self.horizonte) * (0.6 + 0.08 * perfil(self.w, self.rng, 3, 4))
        arena = self.yy >= orilla[None, :]
        color = np.array([.94, .84, .64]) * (0.85 + 0.15 * fbm(self.h, self.w, self.rng, 16, 3))[..., None]
        espuma = np.exp(-np.abs(self.yy - orilla[None, :]) / 2.5) * 0.8
        self.img[arena] = color[arena] * (0.4 if self.p.momento == "noche" else 1)
        _mezclar(self.img, (1, 1, 1), espuma)

    def rio(self):
        t = ((self.yy - self.horizonte) / (self.h - self.horizonte)).clip(0, 1)
        centro = self.w * (0.5 + 0.18 * np.sin(t * 5 + self.rng.random() * 6))
        ancho = 3 + t * self.w * 0.14
        rio = (np.abs(self.xx - centro) < ancho) & (self.yy >= self.horizonte)
        color = np.array([.25, .5, .75]) * (0.8 + 0.2 * np.sin(self.yy * 0.8 + self.xx * 0.05))[..., None]
        if self.p.momento == "noche":
            color *= 0.35
        self.img[rio] = color[rio]

    def arbol(self, x: float, base: float, alto: float, color):
        ancho = alto * 0.42
        caja = (slice(max(0, int(base - alto)), min(self.h, int(base) + 1)), slice(max(0, int(x - ancho)), min(self.w, int(x + ancho) + 1)))
        yy, xx = self.yy[caja], self.xx[caja]
        rel = (base - yy) / alto
        pino = np.zeros_like(yy, bool)
        for k in range(3):  # tres pisos de ramas
            piso = (rel > 0.12 + k * 0.22) & (rel < 0.55 + k * 0.22)
            mitad = ancho * (1 - (rel - 0.12 - k * 0.22) / 0.43) * (1 - k * 0.2)
            pino |= piso & (np.abs(xx - x) < mitad)
        tronco = (rel >= 0) & (rel <= 0.15) & (np.abs(xx - x) < alto * 0.05)
        region = self.img[caja]
        region[tronco] = np.array([.25, .15, .08]) * (0.4 if self.p.momento == "noche" else 1)
        sombra = (0.75 + 0.25 * ((xx - x) < 0))[..., None]
        region[pino] = (np.asarray(color) * sombra * np.ones_like(region))[pino]

    def bosque(self):
        n = int(self.w / 22)
        piso = self.horizonte
        verde = np.array([.08, .3, .12]) if self.p.momento != "noche" else np.array([.02, .06, .04])
        if "nieve" in self.p.elementos:
            verde = verde * 0.8 + np.array([.1, .12, .14])
        posiciones = sorted(self.rng.uniform(piso, self.h * 0.98, n))
        for y in posiciones:
            x = self.rng.uniform(0, self.w)
            if self.p.elementos & {"lago", "mar", "rio"} and abs(x - self.w / 2) < self.w * 0.25 and y < self.h * 0.85:
                continue  # no plantar árboles sobre el agua
            prof = (y - piso) / (self.h - piso)
            self.arbol(x, y, self.h * (0.06 + 0.22 * prof), verde * (0.7 + 0.5 * prof))

    def ciudad(self):
        x = 0.0
        noche = self.p.momento in {"noche", "atardecer"} or self.p.estilo == "neon"
        while x < self.w:
            ancho = self.rng.uniform(25, 70)
            alto = self.h * self.rng.uniform(0.08, 0.38)
            y0 = int(self.horizonte - alto)
            x0, x1 = int(x), int(min(self.w, x + ancho))
            tono = self.rng.uniform(0.12, 0.25)
            self.img[y0:self.horizonte, x0:x1] = (np.array([.12, .1, .2]) if noche else np.array([tono + .25, tono + .27, tono + .32]))
            if noche:  # ventanas encendidas
                ventanas = (((self.yy[y0:self.horizonte, x0:x1] - y0) % 9) < 4) & (((self.xx[y0:self.horizonte, x0:x1] - x0) % 8) < 4)
                encendidas = ventanas & (self.rng.random(ventanas.shape) < 0.35)
                color = np.array([1, .85, .45]) if self.p.estilo != "neon" else np.array([.2, .9, 1])
                self.img[y0:self.horizonte, x0:x1][encendidas] = color
            x += ancho + self.rng.uniform(0, 6)
        self.img[self.horizonte:self.horizonte + 3] *= 0.5

    def casa(self):
        cx, base = self.w * self.rng.uniform(.25, .4), self.horizonte + (self.h - self.horizonte) * 0.55
        an, al = self.w * 0.14, self.h * 0.13
        cuerpo = (np.abs(self.xx - cx) < an / 2) & (self.yy > base - al) & (self.yy <= base)
        techo = (self.yy <= base - al) & (self.yy > base - al * 1.75) & (np.abs(self.xx - cx) < (self.yy - (base - al * 1.75)) / (al * 0.75) * an * 0.62)
        noche = self.p.momento == "noche"
        self.img[cuerpo] = np.array([.85, .78, .62]) * (0.35 if noche else 1)
        self.img[techo] = np.array([.6, .18, .12]) * (0.4 if noche else 1)
        puerta = (np.abs(self.xx - cx) < an * 0.09) & (self.yy > base - al * 0.55) & (self.yy <= base)
        self.img[puerta] = np.array([.35, .2, .1])
        for dx in (-0.28, 0.28):
            ventana = (np.abs(self.xx - (cx + dx * an)) < an * 0.09) & (np.abs(self.yy - (base - al * 0.6)) < al * 0.13)
            self.img[ventana] = np.array([1, .85, .4]) if noche else np.array([.6, .8, .95])
        if noche:  # luz que sale de las ventanas
            d = np.hypot(self.xx - cx, self.yy - (base - al * 0.6))
            self.img += np.array([1, .7, .3]) * (np.exp(-d / (an * 0.6)) * 0.25)[..., None]

    def flores(self):
        n = int(self.w * 0.35)
        ys = self.rng.uniform(self.horizonte + (self.h - self.horizonte) * 0.3, self.h - 2, n).astype(int)
        xs = self.rng.uniform(0, self.w, n).astype(int)
        colores = np.array([[1, .3, .4], [1, .85, .2], [.9, .5, 1], [1, 1, 1], [1, .55, .2]])
        for y, x, c in zip(ys, xs, self.rng.integers(0, len(colores), n)):
            r = 1 + int(3 * (y - self.horizonte) / (self.h - self.horizonte))
            self.img[max(0, y - r):y + r, max(0, x - r):x + r] = colores[c] * (0.4 if self.p.momento == "noche" else 1)

    def arcoiris(self):
        cx, cy, r = self.w * 0.45, self.horizonte * 1.05, self.w * 0.42
        d = np.hypot(self.xx - cx, self.yy - cy)
        bandas = [(1, .1, .1), (1, .55, 0), (1, 1, 0), (.1, .9, .2), (.1, .5, 1), (.35, .2, .8), (.6, .2, .8)]
        grosor = r * 0.022
        for i, c in enumerate(bandas):
            anillo = _suave(d, r - (i + 1) * grosor, r - (i + 1) * grosor + 2) * (1 - _suave(d, r - i * grosor, r - i * grosor + 2))
            _mezclar(self.img, c, anillo * 0.35 * (self.yy < self.horizonte))

    def lluvia(self):
        self.img *= 0.75
        n = int(self.w * self.h * 0.004)
        ys, xs = self.rng.integers(0, self.h, n), self.rng.integers(0, self.w, n)
        for k in range(10):
            self.img[np.clip(ys + k, 0, self.h - 1), np.clip(xs + k // 3, 0, self.w - 1)] += 0.06

    def copos(self):
        n = int(self.w * self.h * 0.0015)
        ys, xs = self.rng.integers(0, self.h, n), self.rng.integers(0, self.w, n)
        self.img[ys, xs] = 1
        self.img[np.clip(ys + 1, 0, self.h - 1), xs] = 0.9


def generar(descripcion: str, semilla: int | None = None) -> tuple[Img, list[str]]:
    plan = entender(descripcion, semilla)
    L = Lienzo(plan)
    e = plan.elementos
    L.cielo()
    pasos = plan.describir()
    orden = []
    if plan.momento == "espacio":
        L.nebulosa(); L.estrellas(); L.planeta()
        orden.append("nebulosa → estrellas → planeta")
    else:
        if "estrellas" in e: L.estrellas()
        if "aurora" in e: L.aurora()
        if "sol" in e: L.sol_()
        if "luna" in e: L.luna()
        if "nubes" in e or plan.momento in {"atardecer", "amanecer"}: L.nubes()
        if "arcoiris" in e: L.arcoiris()
        if "montanas" in e: L.montanas()
        if "ciudad" in e: L.ciudad()
        L.terreno()
        if e & {"mar", "lago"} or ("playa" in e): L.agua(lago="lago" in e and "mar" not in e)
        if "playa" in e: L.playa()
        if "rio" in e: L.rio()
        if "flores" in e: L.flores()
        if "casa" in e: L.casa()
        if "bosque" in e: L.bosque()
        if "lluvia" in e: L.lluvia()
        if "nieve" in e: L.copos()
        orden.append("cielo → astros → nubes → montañas (con niebla de distancia) → suelo → agua con reflejos → detalles")
    img = _estilo(L.img, plan)
    pasos.append("Orden de pintado: " + orden[0])
    return np.clip(img, 0, 1).astype(np.float32), pasos


def _estilo(img: Img, plan: Plan) -> Img:
    rng = np.random.default_rng(plan.semilla + 1)
    img = np.clip(img, 0, 1)
    if plan.estilo == "acuarela":
        img = editor.desenfocar(img, 1.6)
        img = editor.posterizar(img, 9)
        bordes = editor.bordes(img)[..., :1]
        papel = 0.92 + 0.08 * fbm(img.shape[0], img.shape[1], rng, 30, 3)[..., None]
        img = (img * 0.85 + 0.15) * papel * (1 - bordes * 0.25)
    elif plan.estilo == "pixel":
        img = editor.posterizar(editor.pixelar(img, 6), 7)
    elif plan.estilo == "minimalista":
        img = editor.posterizar(editor.desenfocar(img, 2.5), 4)
    elif plan.estilo == "boceto":
        img = editor.dibujo_lapiz(img)
    elif plan.estilo == "antiguo":
        img = editor.vineta(editor.sepia(img), 0.7)
    elif plan.estilo == "caricatura":
        img = editor.caricatura(img)
    elif plan.estilo == "oleo":
        img = editor.saturacion(editor.posterizar(editor.desenfocar(img, 1.2), 12), 1.25)
    elif plan.estilo == "neon":
        img = img + editor.desenfocar(np.clip(img - 0.6, 0, 1), 6) * 1.2  # resplandor
    if plan.estilo in {"realista", "neon"}:
        img = editor.vineta(img, 0.35)
        img = img + rng.normal(0, 0.012, img.shape).astype(np.float32)  # grano de película
    return img
