"""Diseño profesional: convierte contenido en piezas maquetadas (informe, póster, presentación, infografía).

Decide como un diseñador:
  · formato y retícula según la pieza (A4 vertical, póster, diapositivas 16:9, infografía larga)
  · paleta según el tema o lo que pidas (elegante, neón, naturaleza, corporativo, cálido, océano, minimalista)
  · jerarquía tipográfica (título grande, subtítulos, cuerpo legible, citas destacadas)
  · arte propio de portada (generado aquí con ruido fractal) y numeración, cifras destacadas e iconos
Exporta HTML autocontenido y lo convierte a PDF/PNG con el navegador Edge en modo invisible (no es una IA).
"""
from __future__ import annotations

import base64
import html
import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .imagenes.generador import fbm
from .texto import sin_acentos

EDGE = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                         r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
             if Path(p).exists()), None) or shutil.which("chromium") or shutil.which("google-chrome")

PALETAS = {  # fondo, superficie, texto, suave, acento 1, acento 2, fuente títulos
    "elegante": ("#f7f4ee", "#ffffff", "#1d1b22", "#6b6675", "#b08d57", "#2f3e46", "Georgia, 'Times New Roman', serif"),
    "neon": ("#0b0a18", "#16142b", "#eeeaff", "#9a94c4", "#00e5ff", "#ff4fd8", "'Segoe UI', system-ui, sans-serif"),
    "naturaleza": ("#f3f6ef", "#ffffff", "#1f2a1f", "#5d6b5a", "#2f7d4a", "#c58b2b", "Georgia, serif"),
    "corporativo": ("#f4f6fa", "#ffffff", "#111827", "#5b6475", "#2563eb", "#0f172a", "'Segoe UI', system-ui, sans-serif"),
    "calido": ("#fff7ef", "#ffffff", "#2b1d16", "#7a6254", "#e0592a", "#f2a541", "'Segoe UI', system-ui, sans-serif"),
    "oceano": ("#eef7fa", "#ffffff", "#0d2633", "#4b6b78", "#0e7490", "#14b8a6", "'Segoe UI', system-ui, sans-serif"),
    "minimalista": ("#ffffff", "#fafafa", "#111111", "#777777", "#111111", "#d4d4d4", "'Segoe UI', Helvetica, sans-serif"),
}
PISTAS_PALETA = {
    "neon": r"neon|futur|tecnolog|cyber|espacio|galax|computa|robot|program",
    "naturaleza": r"natur|bosque|planta|arbol|ecolog|selva|animal|fotosint|agricult|flor",
    "oceano": r"mar\b|oceano|agua|rio|lago|pez|ballena|playa|clima",
    "calido": r"volcan|fuego|sol\b|desierto|comida|cocina|verano|energia",
    "corporativo": r"empresa|negocio|econom|finanz|venta|marketing|proyecto|informe",
    "elegante": r"historia|arte|pintur|literat|musica|filosof|cultura|elegant|museo",
    "minimalista": r"minimal|simple|limpio|blanco y negro",
}
PIEZAS = {"poster": r"poster|cartel|afiche|flyer|volante", "presentacion": r"presentacion|diapositiva|slides|exposicion",
          "infografia": r"infografia", "informe": r"informe|reporte|documento|trabajo|monografia|ensayo"}
TAMANOS = {"informe": (794, 1123), "poster": (1080, 1527), "presentacion": (1280, 720), "infografia": (900, 2400)}


def elegir(texto: str, tema: str) -> tuple[str, str, list[str]]:
    t = sin_acentos(texto.lower()).replace("ñ", "n")
    pieza = next((p for p, r in PIEZAS.items() if re.search(r, t)), "informe")
    pedida = next((p for p in PALETAS if p in t or (p == "calido" and "calid" in t)), None)
    tema_n = sin_acentos(tema.lower())
    paleta = pedida or next((p for p, r in PISTAS_PALETA.items() if re.search(r, tema_n)), "corporativo")
    razones = [f"Pieza: {pieza} ({TAMANOS[pieza][0]}×{TAMANOS[pieza][1]} px).",
               f"Paleta «{paleta}» " + ("porque la pediste." if pedida else f"porque encaja con el tema «{tema}»."),
               "Tipografía: títulos " + PALETAS[paleta][6].split(",")[0].strip("'") + ", cuerpo Segoe UI para lectura."]
    return pieza, paleta, razones


# ---------------------------------------------------------------- arte propio
def _hex(c: str) -> np.ndarray:
    return np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255


def arte(paleta: str, ancho: int, alto: int, semilla: int) -> str:
    """Fondo abstracto propio (ondas de ruido fractal con los colores de la paleta) como PNG en base64."""
    from PIL import Image
    p = PALETAS[paleta]
    rng = np.random.default_rng(semilla)
    a1, a2, fondo = _hex(p[4]), _hex(p[5]), _hex(p[0] if paleta != "minimalista" else "#eeeeee")
    n1 = fbm(alto, ancho, rng, 2, 5)
    n2 = fbm(alto, ancho, rng, 3, 5)
    yy, xx = np.mgrid[0:alto, 0:ancho].astype(np.float32)
    ondas = 0.5 + 0.5 * np.sin(xx / ancho * 6 + n1 * 7 + yy / alto * 3)
    mezcla = np.clip((n2 - 0.35) * 2.2, 0, 1)[..., None]
    img = a1 * (1 - mezcla) + a2 * mezcla
    img = img * (0.55 + 0.45 * ondas[..., None]) + fondo * 0.15
    brillo = np.exp(-((xx - ancho * 0.75) ** 2 + (yy - alto * 0.3) ** 2) / (2 * (ancho * 0.35) ** 2))
    img = np.clip(img + brillo[..., None] * 0.25, 0, 1)
    buf = io.BytesIO()
    Image.fromarray((img * 255).astype(np.uint8)).save(buf, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- maquetas
def _css(paleta: str, ancho: int, alto: int) -> str:
    f, s, t, m, a1, a2, ft = PALETAS[paleta]
    return f"""
@page {{ size: {ancho}px {alto}px; margin: 0; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ background: {f}; color: {t}; font: 15px/1.65 'Segoe UI', system-ui, sans-serif; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
h1, h2, h3, .cifra {{ font-family: {ft}; }}
.pagina {{ width: {ancho}px; min-height: {alto}px; position: relative; overflow: hidden; page-break-after: always; }}
.portada {{ height: {alto}px; color: #fff; display: flex; flex-direction: column; justify-content: flex-end; padding: 70px 64px; }}
.portada .fondo, .poster .arriba .fondo {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
.portada .velo, .poster .arriba .velo {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0) 30%, rgba(0,0,0,.72) 100%); }}
.portada > *:not(.fondo):not(.velo), .poster .arriba > *:not(.fondo):not(.velo) {{ position: relative; }}
.etiqueta {{ display: inline-block; font-size: 12px; letter-spacing: .25em; text-transform: uppercase; border: 1px solid currentColor; padding: 4px 12px; border-radius: 99px; margin-bottom: 18px; width: fit-content; }}
.portada h1 {{ font-size: 64px; line-height: 1.05; margin-bottom: 18px; }}
.portada p {{ font-size: 18px; max-width: 560px; opacity: .92; }}
.contenido {{ padding: 64px; }}
h2 {{ font-size: 28px; color: {a1}; margin: 34px 0 14px; display: flex; align-items: center; gap: 12px; }}
h2::before {{ content: ""; width: 26px; height: 4px; background: {a2}; border-radius: 2px; }}
.intro {{ font-size: 18px; line-height: 1.7; border-left: 4px solid {a1}; padding: 6px 0 6px 20px; color: {t}; }}
.claves {{ display: grid; gap: 14px; }}
.clave {{ display: grid; grid-template-columns: 44px 1fr; gap: 14px; background: {s}; padding: 16px 18px; border-radius: 14px; box-shadow: 0 2px 14px rgba(0,0,0,.06); border: 1px solid rgba(127,127,127,.15); }}
.num {{ width: 44px; height: 44px; border-radius: 12px; background: {a1}; color: {f if paleta != "neon" else "#08101a"}; display: grid; place-items: center; font-weight: 700; font-size: 18px; }}
.cifras {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 10px 0 6px; }}
.cifra-caja {{ background: {s}; border-radius: 14px; padding: 18px; text-align: center; border-top: 4px solid {a2}; }}
.cifra {{ font-size: 34px; color: {a1}; font-weight: 700; line-height: 1.1; }}
.cifra-caja small {{ color: {m}; font-size: 12px; display: block; margin-top: 4px; }}
.secciones {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
.seccion {{ background: {s}; padding: 18px; border-radius: 14px; border: 1px solid rgba(127,127,127,.15); }}
.seccion h3 {{ font-size: 17px; margin-bottom: 6px; color: {a2 if paleta != "minimalista" else t}; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.chips span {{ background: {a1}1a; color: {a1}; border: 1px solid {a1}55; padding: 4px 12px; border-radius: 99px; font-size: 13px; }}
.cita {{ font-family: {ft}; font-size: 22px; line-height: 1.45; color: {a1}; text-align: center; padding: 26px 30px; margin: 28px 0; border-top: 1px solid {a1}44; border-bottom: 1px solid {a1}44; }}
.fuentes {{ font-size: 12px; color: {m}; }}
.fuentes li {{ margin-left: 18px; }}
.fuentes a {{ color: {m}; }}
.pie {{ position: absolute; bottom: 22px; left: 64px; right: 64px; display: flex; justify-content: space-between; font-size: 11px; color: {m}; letter-spacing: .08em; }}
/* póster */
.poster {{ height: {alto}px; display: grid; grid-template-rows: 46% 54%; grid-template-columns: minmax(0, 1fr); }}
.poster .arriba {{ position: relative; overflow: hidden; color: #fff; padding: 56px; display: flex; flex-direction: column; justify-content: flex-end; }}
.poster .arriba h1 {{ font-size: 76px; line-height: 1; }}
.poster .abajo {{ padding: 44px 56px 70px; display: grid; gap: 14px; align-content: start; }}
/* diapositivas */
.diapo {{ width: {ancho}px; height: {alto}px; padding: 70px 90px; display: flex; flex-direction: column; justify-content: center; position: relative; overflow: hidden; page-break-after: always; }}
.diapo h2 {{ font-size: 40px; margin-top: 0; }}
.diapo .grande {{ font-size: 26px; line-height: 1.5; }}
.diapo .claves {{ grid-template-columns: 1fr 1fr; }}
.diapo .barra {{ position: absolute; left: 0; top: 0; bottom: 0; width: 14px; background: linear-gradient({a1}, {a2}); }}
.diapo .n {{ position: absolute; right: 40px; bottom: 26px; color: {m}; font-size: 14px; }}
/* infografía */
.info .linea {{ position: relative; padding-left: 70px; }}
.info .linea::before {{ content: ""; position: absolute; left: 21px; top: 0; bottom: 0; width: 3px; background: linear-gradient({a1}, {a2}); }}
.info .clave {{ position: relative; background: {s}; }}
.info .clave .num {{ position: absolute; left: -70px; top: 12px; border-radius: 50%; }}
.info .clave {{ grid-template-columns: 1fr; }}
"""


def _cifras(c: dict) -> list[tuple[str, str]]:
    """Busca números llamativos (años, cantidades, porcentajes) para destacarlos como en una infografía."""
    salida = []
    for frase in [c["intro"], *c["clave"]]:
        for m in re.finditer(r"(\d[\d.,  ]*\d|\d)\s*(%|km|metros|millones|años|°C|habitantes|kg)?", frase):
            valor = m.group(0).strip()
            if len(valor) < 2 or any(valor == v for v, _ in salida):
                continue
            inicio = max(0, m.start() - 40)
            contexto = frase[inicio:m.start()].split(",")[-1].strip()
            salida.append((valor, (contexto or frase[:40])[-48:]))
            break
        if len(salida) == 3:
            break
    return salida


def _e(t: str) -> str:
    return html.escape(t or "")


def _bloques(c: dict) -> dict:
    claves = "".join(f'<div class="clave"><span class="num">{i:02d}</span><div>{_e(x)}</div></div>'
                     for i, x in enumerate(c["clave"], 1))
    secciones = "".join(f'<div class="seccion"><h3>{_e(s["titulo"])}</h3><p>{_e(s["texto"])}</p></div>' for s in c["secciones"])
    chips = "".join(f"<span>{_e(p)}</span>" for p in c["palabras"])
    cifras = "".join(f'<div class="cifra-caja"><div class="cifra">{_e(v)}</div><small>{_e(t)}</small></div>' for v, t in _cifras(c))
    fuentes = "".join(f'<li><a href="{_e(f["url"])}">{_e(f["titulo"])}</a></li>' for f in c["fuentes"])
    cita = c["clave"][0] if c["clave"] else c["intro"]
    return {"claves": claves, "secciones": secciones, "chips": chips, "cifras": cifras, "fuentes": fuentes, "cita": _e(cita)}


def maquetar(c: dict, pieza: str, paleta: str, semilla: int = 7) -> str:
    ancho, alto = TAMANOS[pieza]
    b = _bloques(c)
    titulo, intro = _e(c["titulo"]), _e(c["intro"])
    pie = f'<div class="pie"><span>{titulo.upper()}</span><span>MI IA</span></div>'
    if pieza == "poster":
        fondo = arte(paleta, ancho, int(alto * 0.46), semilla)
        cuerpo = f"""<div class="pagina poster"><div class="arriba"><img class="fondo" src="{fondo}" alt=""><div class="velo"></div>
<span class="etiqueta" style="position:relative">Descubre</span><h1 style="position:relative">{titulo}</h1></div>
<div class="abajo"><p class="intro">{intro}</p>{'<div class="cifras">' + b['cifras'] + '</div>' if b['cifras'] else ''}
<div class="claves">{b['claves']}</div></div>{pie}</div>"""
    elif pieza == "presentacion":
        fondo = arte(paleta, ancho, alto, semilla)
        diapos = [f"""<div class="diapo portada" style="padding:80px 90px"><img class="fondo" src="{fondo}" alt=""><div class="velo"></div>
<span class="etiqueta">Presentación</span><h1>{titulo}</h1><p>{_e(c['intro'][:180])}…</p></div>""",
                  f'<div class="diapo"><div class="barra"></div><h2>¿Qué es?</h2><p class="grande">{intro}</p><span class="n">2</span></div>']
        claves = c["clave"]
        for i in range(0, len(claves), 2):
            par = "".join(f'<div class="clave"><span class="num">{i + j + 1:02d}</span><div>{_e(x)}</div></div>'
                          for j, x in enumerate(claves[i:i + 2]))
            diapos.append(f'<div class="diapo"><div class="barra"></div><h2>Datos clave</h2><div class="claves">{par}</div>'
                          f'<span class="n">{len(diapos) + 1}</span></div>')
        if b["secciones"]:
            diapos.append(f'<div class="diapo"><div class="barra"></div><h2>Temas relacionados</h2><div class="secciones">{b["secciones"]}</div>'
                          f'<span class="n">{len(diapos) + 1}</span></div>')
        diapos.append(f'<div class="diapo"><div class="barra"></div><div class="cita">“{b["cita"]}”</div>'
                      f'<ul class="fuentes">{b["fuentes"]}</ul><span class="n">{len(diapos) + 1}</span></div>')
        cuerpo = "".join(diapos)
    elif pieza == "infografia":
        fondo = arte(paleta, ancho, 520, semilla)
        cuerpo = f"""<div class="pagina info"><div class="portada" style="height:520px"><img class="fondo" src="{fondo}" alt=""><div class="velo"></div>
<span class="etiqueta">Infografía</span><h1>{titulo}</h1></div><div class="contenido"><p class="intro">{intro}</p>
{'<div class="cifras" style="margin-top:28px">' + b['cifras'] + '</div>' if b['cifras'] else ''}
<h2>En {len(c['clave'])} puntos</h2><div class="linea"><div class="claves">{b['claves']}</div></div>
<div class="cita">“{b['cita']}”</div>{'<h2>Relacionado</h2><div class="secciones">' + b['secciones'] + '</div>' if b['secciones'] else ''}
<h2>Fuentes</h2><ul class="fuentes">{b['fuentes']}</ul></div></div>"""
    else:
        fondo = arte(paleta, ancho, alto, semilla)
        cuerpo = f"""<div class="pagina portada"><img class="fondo" src="{fondo}" alt=""><div class="velo"></div>
<span class="etiqueta">Informe</span><h1>{titulo}</h1><p>{_e(c['intro'][:200])}</p></div>
<div class="pagina"><div class="contenido"><h2>Introducción</h2><p class="intro">{intro}</p>
{'<div class="cifras" style="margin-top:24px">' + b['cifras'] + '</div>' if b['cifras'] else ''}
<h2>Datos clave</h2><div class="claves">{b['claves']}</div><div class="cita">“{b['cita']}”</div>
{'<h2>Palabras clave</h2><div class="chips">' + b['chips'] + '</div>' if b['chips'] else ''}
{'<h2>Temas relacionados</h2><div class="secciones">' + b['secciones'] + '</div>' if b['secciones'] else ''}
<h2>Fuentes</h2><ul class="fuentes">{b['fuentes']}</ul></div>{pie}</div>"""
    return (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>{titulo}</title>'
            f"<style>{_css(paleta, ancho, alto)}</style></head><body>{cuerpo}</body></html>")


# ---------------------------------------------------------------- exportar con el navegador
def exportar(html_doc: str, formato: str, pieza: str) -> bytes:
    """HTML → PDF o PNG usando Edge/Chromium sin ventana. Si no hay navegador, lanza RuntimeError."""
    if formato == "html":
        return html_doc.encode()
    if not EDGE:
        raise RuntimeError("No encontré Edge/Chromium para exportar a PDF o PNG (puedo darte el HTML).")
    ancho, alto = TAMANOS[pieza]
    with tempfile.TemporaryDirectory() as tmp:
        entrada = Path(tmp) / "pieza.html"
        entrada.write_text(html_doc, encoding="utf-8")
        salida = Path(tmp) / f"salida.{formato}"
        args = [EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--virtual-time-budget=3000", "--disable-extensions",
                f"--user-data-dir={Path(tmp) / 'perfil'}"]
        if formato == "pdf":
            args += ["--no-pdf-header-footer", f"--print-to-pdf={salida}"]
        else:
            args += [f"--screenshot={salida}", f"--window-size={ancho},{alto if pieza != 'presentacion' else alto}"]
        subprocess.run([*args, entrada.as_uri()], capture_output=True, timeout=90, check=False)
        if not salida.exists():
            raise RuntimeError("El navegador no pudo exportar el diseño.")
        return salida.read_bytes()
