"""Diseño gráfico 2D con reglas de diseñador: retícula, márgenes, escala tipográfica, paleta de marca y contraste.

El modelo no "dibuja": llena una plantilla profesional (anuncio, evento, cita, producto, dato) con el contenido y la
marca. El programa:
- calcula márgenes (7 % del lado corto) y tamaños de letra con una escala modular (razón 1.333, "cuarta");
- ajusta el título para que quepa (reduce el tamaño hasta un mínimo; si no cabe, lo reporta en vez de cortarlo);
- respeta las zonas seguras de historias (Instagram/TikTok tapan arriba y abajo);
- exporta PNG, PDF y SVG del mismo diseño (el PDF y el SVG son vectoriales: se imprimen nítidos);
- revisa el resultado: contraste WCAG de cada texto contra lo que tiene detrás (medido en la imagen sin texto),
  elementos fuera de márgenes, jerarquía (título al menos el doble del cuerpo), cantidad de texto y número de fuentes.
"""
from __future__ import annotations

import math
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

FORMATOS_2D = {"post": (1080, 1080), "historia": (1080, 1920), "carta": (1275, 1650), "banner": (1500, 500),
               "presentacion": (1920, 1080), "tarjeta": (1050, 600), "portada_video": (1280, 720)}
ZONAS_SEGURAS = {"historia": (0.13, 0.18)}   # fracción tapada arriba y abajo por la interfaz de la app
PALABRAS_MAX = {"post": 45, "historia": 35, "banner": 20, "tarjeta": 30, "portada_video": 12, "carta": 160, "presentacion": 60}
PLANTILLAS_2D = {
    "anuncio": "Imagen arriba, título, texto corto y llamado a la acción.",
    "evento": "Banda de color, título grande, datos (fecha, hora, lugar) y llamado.",
    "cita": "Frase grande entre comillas y su autor.",
    "producto": "Producto al centro sobre un círculo de color, nombre, precio y llamado.",
    "dato": "Un número enorme y una línea que lo explica.",
}
RAZON = 1.333
FUENTE_POR_DEFECTO = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


@dataclass
class Marca:
    nombre: str = "Mi marca"
    primario: str = "#15803d"
    secundario: str = "#facc15"
    fondo: str = "#ffffff"
    texto: str = "#111827"
    fuente_titulos: str = FUENTE_POR_DEFECTO
    fuente_texto: str = FUENTE_POR_DEFECTO

    @classmethod
    def desde(cls, d: dict | None) -> "Marca":
        return cls(**{k: v for k, v in (d or {}).items() if k in cls.__dataclass_fields__})

    def problemas(self) -> list[str]:
        from .medir import contraste_wcag
        p = []
        for k in ("primario", "secundario", "fondo", "texto"):
            v = getattr(self, k)
            if not (isinstance(v, str) and v.startswith("#") and len(v.lstrip("#")) in (3, 6)):
                p.append(f"El color '{k}' debe ser hexadecimal, como #15803d.")
        if not p and contraste_wcag(_rgb(self.texto), _rgb(self.fondo)) < 4.5:
            p.append(f"El texto ({self.texto}) sobre el fondo ({self.fondo}) no se lee bien: contraste "
                     f"{contraste_wcag(_rgb(self.texto), _rgb(self.fondo))}:1, mínimo 4.5:1.")
        return p


@dataclass
class Elemento:
    tipo: str
    caja: tuple[float, float, float, float]   # x, y, ancho, alto en píxeles
    color: str = ""
    tam: float = 0.0
    fuente: str = ""
    texto: str = ""
    recortado: bool = False


@dataclass
class Diseno:
    ancho: int
    alto: int
    elementos: list[Elemento] = field(default_factory=list)
    margen: float = 0.0


class Lienzo:
    """Dibuja con cairo y anota cada elemento (para revisarlo después)."""

    def __init__(self, ctx, ancho: int, alto: int, con_texto: bool = True):
        self.c, self.ancho, self.alto, self.con_texto = ctx, ancho, alto, con_texto
        self.diseno = Diseno(ancho, alto)

    def color(self, h: str, alfa: float = 1.0):
        self.c.set_source_rgba(*_rgb(h), alfa)

    def rect(self, x, y, w, h, color, radio=0.0, tipo="forma"):
        self.color(color)
        if radio:
            r = min(radio, w / 2, h / 2)
            self.c.new_sub_path()
            self.c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
            self.c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            self.c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
            self.c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
            self.c.close_path()
        else:
            self.c.rectangle(x, y, w, h)
        self.c.fill()
        self.diseno.elementos.append(Elemento(tipo, (x, y, w, h), color))

    def circulo(self, cx, cy, r, color):
        self.color(color)
        self.c.arc(cx, cy, r, 0, 2 * math.pi)
        self.c.fill()
        self.diseno.elementos.append(Elemento("forma", (cx - r, cy - r, 2 * r, 2 * r), color))

    def imagen(self, ruta, x, y, w, h, radio=0.0):
        import cairocffi as cairo
        from PIL import Image
        img = Image.open(ruta).convert("RGBA")
        escala = max(w / img.width, h / img.height)          # "cover": llena el recuadro sin deformar
        nuevo = img.resize((max(1, int(img.width * escala)), max(1, int(img.height * escala))))
        izq, arr = (nuevo.width - int(w)) // 2, (nuevo.height - int(h)) // 2
        nuevo = nuevo.crop((izq, arr, izq + int(w), arr + int(h)))
        r, g, b, a = nuevo.split()
        datos = bytearray(Image.merge("RGBA", (b, g, r, a)).tobytes())
        sup = cairo.ImageSurface.create_for_data(datos, cairo.FORMAT_ARGB32, nuevo.width, nuevo.height)
        self.c.save()
        if radio:
            self.c.new_sub_path()
            self.c.arc(x + w - radio, y + radio, radio, -math.pi / 2, 0)
            self.c.arc(x + w - radio, y + h - radio, radio, 0, math.pi / 2)
            self.c.arc(x + radio, y + h - radio, radio, math.pi / 2, math.pi)
            self.c.arc(x + radio, y + radio, radio, math.pi, 1.5 * math.pi)
            self.c.close_path()
            self.c.clip()
        self.c.set_source_surface(sup, x, y)
        self.c.paint()
        self.c.restore()
        self.diseno.elementos.append(Elemento("imagen", (x, y, w, h)))

    def _lineas(self, texto, ancho_max, fuente, tam, negrita):
        import cairocffi as cairo
        self.c.select_font_face(fuente, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if negrita else cairo.FONT_WEIGHT_NORMAL)
        self.c.set_font_size(tam)
        lineas, actual = [], ""
        for palabra in texto.split():
            prueba = (actual + " " + palabra).strip()
            if self.c.text_extents(prueba)[4] <= ancho_max or not actual:
                actual = prueba
            else:
                lineas.append(actual)
                actual = palabra
        if actual:
            lineas.append(actual)
        return lineas

    def texto(self, texto, x, y, ancho_max, tam, color, fuente, negrita=False, max_lineas=3, tam_min=None,
              interlineado=1.18, alinear="izquierda", tipo="texto"):
        """Ajusta el tamaño hasta que quepa en `max_lineas`; devuelve la altura usada."""
        tam_min = tam_min or tam * 0.55
        recortado = False
        while True:
            lineas = self._lineas(texto, ancho_max, fuente, tam, negrita)
            mas_ancha = max((self.c.text_extents(l)[4] for l in lineas), default=0)
            if (len(lineas) <= max_lineas and mas_ancha <= ancho_max) or tam <= tam_min:
                break     # cabe a lo ancho (una palabra larga también cuenta) y en el número de líneas
            tam = max(tam_min, tam * 0.92)
        if len(lineas) > max_lineas:
            lineas, recortado = lineas[:max_lineas], True
        alto_linea = tam * interlineado
        if self.con_texto:
            self.color(color)
            for i, l in enumerate(lineas):
                w = self.c.text_extents(l)[4]
                lx = x + (ancho_max - w) / 2 if alinear == "centro" else (x + ancho_max - w if alinear == "derecha" else x)
                self.c.move_to(lx, y + tam * 0.95 + i * alto_linea)
                self.c.show_text(l)
        alto = alto_linea * len(lineas)
        ancho = max((self.c.text_extents(l)[4] for l in lineas), default=0)
        cx = x + (ancho_max - ancho) / 2 if alinear == "centro" else (x + ancho_max - ancho if alinear == "derecha" else x)
        self.diseno.elementos.append(Elemento(tipo, (cx, y, ancho, alto), color, tam, fuente, texto, recortado))
        return alto


def _dibujar(lz: Lienzo, plantilla: str, c: dict, m: Marca, formato: str, desplazamiento: float = 0.0) -> tuple[float, float]:
    """Dibuja y devuelve (dónde terminó el contenido, dónde empieza el pie) para poder equilibrar el espacio."""
    W, H = lz.ancho, lz.alto
    corto = min(W, H)
    mg = round(corto * 0.07)
    arriba_seguro, abajo_seguro = (ZONAS_SEGURAS.get(formato, (0, 0)))
    top, bottom = max(mg, H * arriba_seguro + mg * 0.5), H - max(mg, H * abajo_seguro + mg * 0.5)
    lz.diseno.margen = mg
    base = corto / 38
    cuerpo, sub, titulo, enorme = base, base * RAZON ** 2, base * RAZON ** 4, base * RAZON ** 7
    ancho_util = W - 2 * mg
    lz.rect(0, 0, W, H, m.fondo, tipo="fondo")
    acento = color_legible(m.primario, m.fondo)     # el color de marca, en versión legible para textos
    y = top + desplazamiento
    if plantilla == "anuncio":
        if c.get("imagen"):
            alto_img = (bottom - top) * 0.5
            lz.imagen(c["imagen"], mg, y, ancho_util, alto_img, radio=corto * 0.025)
            y += alto_img + mg * 0.6
        else:
            lz.rect(mg, y, corto * 0.12, corto * 0.018, m.primario, tipo="acento")
            y += corto * 0.05
        y += lz.texto(c.get("titulo", ""), mg, y, ancho_util, titulo, m.texto, m.fuente_titulos, True, 3, tipo="titulo") + mg * 0.35
        if c.get("texto"):
            y += lz.texto(c["texto"], mg, y, ancho_util, cuerpo, m.texto, m.fuente_texto, False, 4, tipo="cuerpo")
    elif plantilla == "evento":
        lz.rect(0, 0, corto * 0.035, H, m.primario, tipo="acento")
        if c.get("etiqueta"):
            y += lz.texto(c["etiqueta"].upper(), mg, y, ancho_util, cuerpo, acento, m.fuente_texto, True, 1, tipo="etiqueta") + mg * 0.3
        y += lz.texto(c.get("titulo", ""), mg, y, ancho_util, enorme * 0.62, m.texto, m.fuente_titulos, True, 3, tipo="titulo") + mg * 0.5
        for dato in c.get("datos", [])[:4]:
            lz.rect(mg, y + sub * 0.3, sub * 0.35, sub * 0.35, m.secundario, radio=sub * 0.18, tipo="vineta")
            y += lz.texto(dato, mg + sub * 0.7, y, ancho_util - sub * 0.7, sub, m.texto, m.fuente_texto, False, 2, tipo="dato") + sub * 0.25
    elif plantilla == "cita":
        lz.texto("“", mg, y - enorme * 0.25, ancho_util, enorme * 1.4, m.primario, m.fuente_titulos, True, 1, tipo="adorno")
        y += enorme * 0.9
        y += lz.texto(c.get("titulo", ""), mg, y, ancho_util, sub * 1.25, m.texto, m.fuente_titulos, True, 6, tipo="titulo") + mg * 0.4
        if c.get("autor"):
            y += lz.texto("— " + c["autor"], mg, y, ancho_util, cuerpo, acento, m.fuente_texto, False, 1, tipo="cuerpo")
    elif plantilla == "producto":
        r = min(ancho_util, (bottom - top) * 0.5) * 0.45
        cy = top + r * 1.1
        lz.circulo(W / 2, cy, r, m.primario)
        if c.get("imagen"):
            lado = r * 1.5
            lz.imagen(c["imagen"], W / 2 - lado / 2, cy - lado / 2, lado, lado)
        y = cy + r + mg * 0.5
        y += lz.texto(c.get("titulo", ""), mg, y, ancho_util, titulo * 0.85, m.texto, m.fuente_titulos, True, 2, alinear="centro", tipo="titulo")
        if c.get("precio"):
            y += lz.texto(c["precio"], mg, y + mg * 0.2, ancho_util, titulo, acento, m.fuente_titulos, True, 1, alinear="centro", tipo="precio")
    elif plantilla == "dato":
        y += lz.texto(c.get("numero", "0"), mg, y, ancho_util, enorme * 1.3, acento, m.fuente_titulos, True, 1, tipo="numero") + mg * 0.2
        y += lz.texto(c.get("titulo", ""), mg, y, ancho_util, sub * 1.2, m.texto, m.fuente_titulos, True, 3, tipo="titulo") + mg * 0.3
        if c.get("texto"):
            y += lz.texto(c["texto"], mg, y, ancho_util, cuerpo, m.texto, m.fuente_texto, False, 3, tipo="cuerpo")
    fin_contenido = y
    alto_boton = cuerpo * 2.4
    # el espacio que sobra no se deja vacío: la imagen que dieron o una composición con los colores de la marca
    if plantilla in ("evento", "dato", "cita", "anuncio") and c.get("decoracion", True) is not False:
        zona_y = fin_contenido + mg * 0.4
        zona_h = (bottom - alto_boton) - mg * 0.6 - zona_y
        if zona_h > H * 0.2:
            if c.get("imagen") and plantilla != "anuncio":
                lz.imagen(c["imagen"], mg, zona_y, ancho_util, zona_h, radio=corto * 0.025)
            elif not c.get("imagen"):
                _composicion(lz, mg, zona_y, ancho_util, zona_h, m, str(c.get("titulo", "")))
            fin_contenido = zona_y + zona_h
    # pie: llamado a la acción y marca
    if c.get("llamado"):
        import cairocffi as cairo
        lz.c.select_font_face(m.fuente_texto, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        lz.c.set_font_size(cuerpo)
        ancho_boton = min(ancho_util * 0.7, lz.c.text_extents(c["llamado"])[4] + cuerpo * 2.4)
        yb = bottom - alto_boton
        lz.rect(mg, yb, ancho_boton, alto_boton, m.primario, radio=alto_boton / 2, tipo="boton")
        texto_boton = "#ffffff" if _contraste_hex("#ffffff", m.primario) >= _contraste_hex("#111111", m.primario) else "#111111"
        lz.texto(c["llamado"], mg, yb + (alto_boton - cuerpo * 1.18) / 2, ancho_boton, cuerpo, texto_boton, m.fuente_texto, True, 1,
                 alinear="centro", tipo="llamado")
    if c.get("logo", m.nombre):
        lz.texto(c.get("logo", m.nombre), W / 2, bottom - alto_boton + (alto_boton - cuerpo * 1.18) / 2, W / 2 - mg, cuerpo,
                 acento if plantilla != "producto" else m.texto, m.fuente_titulos, True, 1, alinear="derecha", tipo="logo")
    return fin_contenido, bottom - alto_boton


def _composicion(lz: Lienzo, x: float, y: float, w: float, h: float, m: Marca, semilla: str) -> None:
    """Composición geométrica (círculo de marca, anillos, retícula de puntos) para llenar el espacio libre con intención.
    Es determinista (depende del título) para que PNG, PDF, SVG y la versión sin texto salgan iguales."""
    rnd = random.Random(sum(ord(ch) * (i + 1) for i, ch in enumerate(semilla)) or 7)
    r = min(w * 0.3, h / 3.1)          # el anillo exterior (1.5 r) cabe completo en el alto; solo puede salir por la derecha
    cx = x + w - r * rnd.uniform(0.85, 1.05)
    cy = y + h / 2
    lz.c.save()
    lz.c.rectangle(x, y, w + (lz.ancho - x - w), h)     # nada se sale de la zona libre (puede tocar el borde derecho)
    lz.c.clip()
    lz.color(m.primario, 0.9)
    lz.c.arc(cx, cy, r, 0, 2 * math.pi)
    lz.c.fill()
    lz.c.set_line_width(max(2.0, r * 0.035))
    for k, alfa in ((1.25, 0.55), (1.5, 0.3)):
        lz.color(m.secundario, alfa)
        lz.c.arc(cx, cy, r * k, 0, 2 * math.pi)
        lz.c.stroke()
    ang = rnd.uniform(0, 2 * math.pi)                   # una «luna» sobre el anillo: da dirección a la composición
    lz.color(m.secundario)
    lz.c.arc(cx + math.cos(ang) * r * 1.25, cy + math.sin(ang) * r * 1.25, r * 0.12, 0, 2 * math.pi)
    lz.c.fill()
    paso = max(14.0, min(w, h) * 0.075)                 # retícula de puntos a la izquierda, en el color del texto, tenue
    columnas = max(2, int((w - 2.6 * r) / paso))
    filas = max(2, int(h * 0.7 / paso))
    for i in range(columnas):
        for j in range(filas):
            lz.color(m.texto, 0.16)
            lz.c.arc(x + paso * 0.5 + i * paso, y + h * 0.15 + j * paso, paso * 0.09, 0, 2 * math.pi)
            lz.c.fill()
    lz.c.restore()
    lz.diseno.elementos.append(Elemento("forma", (x, y, w, h), m.primario))


def color_legible(color: str, fondo: str, minimo: float = 4.5) -> str:
    """El color de marca ajustado (aclarado u oscurecido lo mínimo) para que un texto se lea sobre el fondo.
    Es lo que hace un diseñador: el verde de la marca se queda en botones y formas; en texto chico se usa su versión legible."""
    if _contraste_hex(color, fondo) >= minimo:
        return color
    r, g, b = _rgb(color)
    oscuro = sum(_rgb(fondo)) / 3 < 0.5
    destino = (1.0, 1.0, 1.0) if oscuro else (0.0, 0.0, 0.0)
    for i in range(1, 21):
        t = i * 0.05
        mezcla = tuple(c + (d - c) * t for c, d in zip((r, g, b), destino))
        h = "#{:02x}{:02x}{:02x}".format(*(round(255 * c) for c in mezcla))
        if _contraste_hex(h, fondo) >= minimo:
            return h
    return "#ffffff" if oscuro else "#111111"


def _contraste_hex(a: str, b: str) -> float:
    from .medir import contraste_wcag
    return contraste_wcag(_rgb(a), _rgb(b))


def disenar(spec: dict, salida: str | Path, vectores: bool = True) -> tuple[Diseno, dict]:
    """Dibuja el diseño. Devuelve el registro de elementos y las rutas creadas (png, pdf, svg)."""
    import cairocffi as cairo
    formato = spec.get("formato", "post")
    if formato not in FORMATOS_2D:
        raise ValueError(f"Formato '{formato}' no existe. Hay: {', '.join(FORMATOS_2D)}.")
    plantilla = spec.get("plantilla", "anuncio")
    if plantilla not in PLANTILLAS_2D:
        raise ValueError(f"Plantilla '{plantilla}' no existe. Hay: {', '.join(PLANTILLAS_2D)}.")
    marca = Marca.desde(spec.get("marca"))
    problemas_marca = marca.problemas()
    if problemas_marca:
        raise ValueError(" | ".join(problemas_marca))
    contenido = spec.get("contenido", {})
    for clave in ("imagen",):
        if contenido.get(clave) and not Path(contenido[clave]).exists():
            raise ValueError(f"No existe la imagen {contenido[clave]}.")
    W, H = FORMATOS_2D[formato]
    # Equilibrio: en formatos altos el bloque de contenido se centra en el espacio libre (como lo acomodaría un diseñador)
    desplazamiento = 0.0
    if H / W > 1.2 and plantilla in ("evento", "dato", "cita"):
        prueba = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        fin, pie = _dibujar(Lienzo(cairo.Context(prueba), W, H, con_texto=False), plantilla, contenido, marca, formato)
        desplazamiento = max(0.0, (pie - fin) * 0.4)
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    rutas = {}
    sup = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    lz = Lienzo(cairo.Context(sup), W, H)
    _dibujar(lz, plantilla, contenido, marca, formato, desplazamiento)
    sup.write_to_png(str(salida.with_suffix(".png")))
    rutas["png"] = str(salida.with_suffix(".png"))
    fondo = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)       # el mismo diseño sin texto: para medir contraste
    _dibujar(Lienzo(cairo.Context(fondo), W, H, con_texto=False), plantilla, contenido, marca, formato, desplazamiento)
    fondo.write_to_png(str(salida.with_name(salida.stem + "_sin_texto.png")))
    rutas["sin_texto"] = str(salida.with_name(salida.stem + "_sin_texto.png"))
    if vectores:
        for ext, clase in (("pdf", cairo.PDFSurface), ("svg", cairo.SVGSurface)):
            ruta = salida.with_suffix("." + ext)
            s = clase(str(ruta), W, H)
            _dibujar(Lienzo(cairo.Context(s), W, H), plantilla, contenido, marca, formato, desplazamiento)
            s.finish()
            rutas[ext] = str(ruta)
    return lz.diseno, rutas


@dataclass
class Revision2D:
    puntaje: int
    problemas: list[str]

    @property
    def aprobado(self) -> bool:
        return self.puntaje >= 80 and not any(p.startswith("[alta]") for p in self.problemas)

    def texto(self) -> str:
        return (f"Rúbrica de diseño: {self.puntaje}/100 ({'aprobado' if self.aprobado else 'no aprobado'})" +
                ("".join(f"\n- {p}" for p in self.problemas) if self.problemas else " — sin problemas."))


def revisar(diseno: Diseno, rutas: dict, formato: str = "post") -> Revision2D:
    from PIL import Image
    from .medir import contraste_wcag
    problemas = []
    fondo = np.asarray(Image.open(rutas["sin_texto"]).convert("RGB"), dtype=np.float32) / 255
    textos = [e for e in diseno.elementos if e.tam]
    cuerpo = min((e.tam for e in textos if e.tipo in ("cuerpo", "dato", "llamado")), default=None)
    titulo = max((e.tam for e in textos if e.tipo == "titulo"), default=None)
    for e in textos:
        if e.tipo == "adorno":
            continue
        x, y, w, h = (int(round(v)) for v in e.caja)
        zona = fondo[max(0, y):max(y + 1, y + h), max(0, x):max(x + 1, x + w)]
        if zona.size:
            detras = tuple(float(v) for v in np.median(zona.reshape(-1, 3), axis=0))
            minimo = 3.0 if e.tam >= diseno.alto * 0.03 or e.tam >= 32 else 4.5
            cr = contraste_wcag(_rgb(e.color), detras)
            if cr < minimo:
                problemas.append(f"[alta] '{e.texto[:30]}' no se lee: contraste {cr}:1 (mínimo {minimo}:1)")
        if e.recortado:
            problemas.append(f"[alta] el texto '{e.texto[:30]}…' no cupo ni con la letra más chica: acórtalo")
        m = diseno.margen * 0.95
        if x < m - 1 or y < m * 0.3 or x + w > diseno.ancho - m + 1 or y + h > diseno.alto - m * 0.3:
            problemas.append(f"[media] '{e.texto[:30]}' se sale del margen")
        if formato in ZONAS_SEGURAS:
            arriba, abajo = ZONAS_SEGURAS[formato]
            if y < diseno.alto * arriba or y + h > diseno.alto * (1 - abajo):
                problemas.append(f"[alta] '{e.texto[:30]}' queda donde la app pone sus botones (zona segura)")
        if e.tam < min(diseno.ancho, diseno.alto) / 48:
            problemas.append(f"[media] '{e.texto[:30]}' tiene letra muy chica ({e.tam:.0f} px) para este formato")
    if titulo and cuerpo and titulo / cuerpo < 2:
        problemas.append(f"[media] poca jerarquía: el título ({titulo:.0f} px) no es al menos el doble del cuerpo ({cuerpo:.0f} px)")
    palabras = sum(len(e.texto.split()) for e in textos if e.tipo not in ("adorno", "logo"))
    if palabras > PALABRAS_MAX.get(formato, 60):
        problemas.append(f"[media] demasiado texto ({palabras} palabras; máximo {PALABRAS_MAX.get(formato)} para {formato})")
    cajas = sorted((e.caja for e in diseno.elementos if e.tipo not in ("fondo", "acento")), key=lambda c: c[1])
    hueco = max((b[1] - (a[1] + a[3]) for a, b in zip(cajas, cajas[1:])), default=0)
    if hueco > diseno.alto * 0.33:
        problemas.append(f"[baja] hay un hueco vacío de {round(100 * hueco / diseno.alto)} % del alto: reparte el espacio")
    fuentes = {e.fuente for e in textos}
    if len(fuentes) > 2:
        problemas.append(f"[baja] {len(fuentes)} tipografías: usa máximo dos")
    puntaje = max(0, 100 - sum(25 if p.startswith("[alta]") else 10 if p.startswith("[media]") else 3 for p in problemas))
    return Revision2D(puntaje, list(dict.fromkeys(problemas)))
