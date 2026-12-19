"""Diseño que "ve" su resultado: contraste WCAG, auditoría de accesibilidad, captura real de la
página con un navegador y crítica visual con un modelo de visión (Gemma 3 en Ollama).

Antes Mi IA usaba plantillas y reglas fijas sin mirar el resultado. Ahora:
1. calcula el contraste de cada par de colores (mínimo 4.5:1);
2. revisa el HTML (idioma, título, textos alternativos, etiquetas, nombres de botones);
3. toma una captura con Playwright (o con Chrome/Edge sin ventana) en tamaño móvil y escritorio;
4. mide en el navegador el tamaño real de botones y enlaces (mínimo 44 × 44 px) y si algo se desborda;
5. pide al modelo de visión una crítica con la lista de diseño, y corrige.
"""
from __future__ import annotations

import html.parser
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

NOMBRES = {"black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000", "blue": "#0000ff", "gray": "#808080",
           "grey": "#808080", "yellow": "#ffff00", "orange": "#ffa500", "purple": "#800080", "navy": "#000080", "silver": "#c0c0c0"}


def a_rgb(color: str) -> tuple[float, float, float]:
    c = color.strip().lower()
    c = NOMBRES.get(c, c)
    if c.startswith("#"):
        h = c[1:]
        if len(h) in (3, 4):
            h = "".join(x * 2 for x in h[:3])
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    m = re.match(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)", c)
    if m:
        return tuple(float(x) for x in m.groups())  # type: ignore[return-value]
    m = re.match(r"hsla?\(\s*([\d.]+)(?:deg)?[,\s]+([\d.]+)%[,\s]+([\d.]+)%", c)
    if m:
        import colorsys
        h, s, l = float(m.group(1)) / 360, float(m.group(2)) / 100, float(m.group(3)) / 100
        r, g, b = colorsys.hls_to_rgb(h, l, s)
        return (r * 255, g * 255, b * 255)
    raise ValueError(f"Color no reconocido: {color}")


def luminancia(color: str) -> float:
    def canal(v: float) -> float:
        v = v / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = a_rgb(color)
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(texto: str, fondo: str) -> float:
    a, b = luminancia(texto), luminancia(fondo)
    claro, oscuro = max(a, b), min(a, b)
    return round((claro + 0.05) / (oscuro + 0.05), 2)


def cumple_contraste(texto: str, fondo: str, grande: bool = False) -> bool:
    return contraste(texto, fondo) >= (3.0 if grande else 4.5)


def mejorar_contraste(texto: str, fondo: str, objetivo: float = 4.5) -> str:
    """Oscurece o aclara el color del texto hasta alcanzar el contraste pedido."""
    r, g, b = a_rgb(texto)
    hacia_negro = luminancia(fondo) > 0.18
    for paso in range(0, 101):
        f = paso / 100
        if hacia_negro:
            c = (r * (1 - f), g * (1 - f), b * (1 - f))
        else:
            c = (r + (255 - r) * f, g + (255 - g) * f, b + (255 - b) * f)
        hexa = "#" + "".join(f"{int(round(x)):02x}" for x in c)
        if contraste(hexa, fondo) >= objetivo:
            return hexa
    return "#000000" if hacia_negro else "#ffffff"


class _Auditor(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.problemas: list[str] = []
        self.lang = False
        self.titulo = False
        self.viewport = False
        self.ids_label: set[str] = set()
        self.campos: list[tuple[str, dict]] = []
        self.niveles: list[int] = []
        self._boton: dict | None = None
        self._texto_boton = ""
        self._en_label = 0
        self._en_titulo = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "html" and a.get("lang"):
            self.lang = True
        if tag == "title":
            self._en_titulo = True
        if tag == "meta" and a.get("name") == "viewport":
            self.viewport = True
            if "user-scalable=no" in a.get("content", "") or "maximum-scale=1" in a.get("content", ""):
                self.problemas.append("El viewport impide hacer zoom (user-scalable=no o maximum-scale=1).")
        if tag == "img" and "alt" not in a:
            self.problemas.append(f"Imagen sin texto alternativo: {a.get('src', '?')[:60]} (agrega alt, vacío si es decorativa).")
        if tag == "label":
            self._en_label += 1
            if a.get("for"):
                self.ids_label.add(a["for"])
        if tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button", "reset", "image"):
            if self._en_label == 0:
                self.campos.append((tag, a))
        if tag in ("button", "a"):
            self._boton = a | {"_tag": tag}
            self._texto_boton = ""
        if re.fullmatch(r"h[1-6]", tag):
            self.niveles.append(int(tag[1]))
        estilo = a.get("style", "")
        m_c = re.search(r"(?:^|;)\s*color\s*:\s*([^;]+)", estilo)
        m_f = re.search(r"background(?:-color)?\s*:\s*([^;]+)", estilo)
        if m_c and m_f:
            try:
                r = contraste(m_c.group(1), m_f.group(1).split()[0])
                if r < 4.5:
                    self.problemas.append(f"Contraste {r}:1 en <{tag}> (mínimo 4.5:1).")
            except ValueError:
                pass
        for dim in ("width", "height"):
            m = re.search(rf"(?:^|;)\s*{dim}\s*:\s*(\d+)px", estilo)
            if tag in ("button", "a") and m and int(m.group(1)) < 44:
                self.problemas.append(f"<{tag}> con {dim} {m.group(1)}px: el mínimo táctil es 44px.")

    def handle_endtag(self, tag):
        if tag == "title":
            self._en_titulo = False
        if tag == "label":
            self._en_label = max(0, self._en_label - 1)
        if tag in ("button", "a") and self._boton is not None:
            nombre = self._texto_boton.strip() or self._boton.get("aria-label") or self._boton.get("title")
            if not nombre:
                self.problemas.append(f"<{tag}> sin nombre accesible (texto, aria-label o title).")
            self._boton = None

    def handle_data(self, data):
        if self._en_titulo and data.strip():
            self.titulo = True
        if self._boton is not None:
            self._texto_boton += data


def auditar_html(texto_html: str) -> list[str]:
    a = _Auditor()
    a.feed(texto_html)
    a.close()
    problemas = list(a.problemas)
    if "<html" in texto_html.lower():
        if not a.lang:
            problemas.append('Falta el idioma: <html lang="es">.')
        if not a.titulo:
            problemas.append("Falta <title> con texto.")
        if not a.viewport:
            problemas.append('Falta <meta name="viewport" content="width=device-width, initial-scale=1">.')
    for tag, attrs in a.campos:
        if not (attrs.get("id") in a.ids_label or attrs.get("aria-label") or attrs.get("aria-labelledby")):
            problemas.append(f"Campo <{tag}> sin etiqueta (label for=, aria-label o aria-labelledby).")
    for prev, sig in zip(a.niveles, a.niveles[1:]):
        if sig > prev + 1:
            problemas.append(f"Salto de encabezado h{prev} → h{sig}: no te saltes niveles.")
            break
    if a.niveles and a.niveles[0] != 1:
        problemas.append("El primer encabezado no es h1.")
    return problemas


def buscar_navegador() -> str | None:
    candidatos = ["google-chrome", "chrome", "chromium", "chromium-browser", "msedge", "microsoft-edge"]
    for c in candidatos:
        if shutil.which(c):
            return shutil.which(c)
    for ruta in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if Path(ruta).exists():
            return ruta
    return None


MEDIR_JS = """() => {
  const res = {pequenos: [], desbordes: [], contraste: []};
  const lum = (c) => { const m = c.match(/\\d+(\\.\\d+)?/g); if (!m) return null;
    const [r,g,b] = m.slice(0,3).map(Number).map(v => { v/=255; return v <= 0.04045 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); });
    return 0.2126*r + 0.7152*g + 0.0722*b; };
  const fondoDe = (el) => { while (el) { const b = getComputedStyle(el).backgroundColor;
    if (b && !b.startsWith('rgba(0, 0, 0, 0)') && b !== 'transparent') return b; el = el.parentElement; } return 'rgb(255, 255, 255)'; };
  for (const el of document.querySelectorAll('a, button, input, select, textarea, [role=button]')) {
    const r = el.getBoundingClientRect(); if (r.width === 0 && r.height === 0) continue;
    if (r.width < 44 || r.height < 44) res.pequenos.push({tag: el.tagName.toLowerCase(), texto: (el.innerText||el.value||'').slice(0,30), w: Math.round(r.width), h: Math.round(r.height)});
  }
  for (const el of document.querySelectorAll('body *')) {
    if (el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflowX === 'visible' && el.clientWidth > 0)
      res.desbordes.push({tag: el.tagName.toLowerCase(), clase: el.className && String(el.className).slice(0,30)});
    const t = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (t) { const a = lum(getComputedStyle(el).color), b = lum(fondoDe(el)); if (a !== null && b !== null) {
      const c = (Math.max(a,b)+0.05)/(Math.min(a,b)+0.05); if (c < 4.5) res.contraste.push({tag: el.tagName.toLowerCase(), texto: el.textContent.trim().slice(0,30), c: Math.round(c*100)/100}); } }
  }
  res.anchoDocumento = document.documentElement.scrollWidth; res.anchoVentana = window.innerWidth;
  return res; }"""


def capturar(html_o_url: str | Path, salida_png: str | Path, ancho: int = 1280, alto: int = 800, medir: bool = True) -> dict:
    """Captura la página como la vería una persona. Usa Playwright si está; si no, Chrome/Edge sin ventana."""
    destino = Path(salida_png)
    destino.parent.mkdir(parents=True, exist_ok=True)
    url = str(html_o_url)
    error_pw = ""
    if not re.match(r"^(https?|file):", url):
        url = Path(url).resolve().as_uri()
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            nav = p.chromium.launch()
            pagina = nav.new_page(viewport={"width": ancho, "height": alto})
            pagina.goto(url, wait_until="load", timeout=30000)
            pagina.screenshot(path=str(destino), full_page=True)
            medidas = pagina.evaluate(MEDIR_JS) if medir else {}
            nav.close()
        return {"ok": destino.exists(), "metodo": "playwright", "png": str(destino), "medidas": medidas}
    except ImportError:
        pass
    except Exception as e:  # navegador de Playwright no instalado: python -m playwright install chromium
        error_pw = str(e)[:300]
    nav = buscar_navegador()
    if not nav:
        return {"ok": False, "metodo": "ninguno", "error": "No encontré Playwright ni Chrome/Edge para hacer la captura."}
    with tempfile.TemporaryDirectory() as perfil:
        r = subprocess.run([nav, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={perfil}",
                            f"--window-size={ancho},{alto}", f"--screenshot={destino}", "--hide-scrollbars", url],
                           capture_output=True, text=True, timeout=90)
    return {"ok": destino.exists(), "metodo": "navegador sin ventana", "png": str(destino), "medidas": {},
            "error": "" if destino.exists() else (r.stderr[-300:] or error_pw)}


def problemas_de_medidas(m: dict) -> list[str]:
    salida = []
    for p in m.get("pequenos", [])[:10]:
        salida.append(f"<{p['tag']}> «{p['texto']}» mide {p['w']}×{p['h']} px (mínimo 44×44).")
    for c in m.get("contraste", [])[:10]:
        salida.append(f"Contraste {c['c']}:1 en <{c['tag']}> «{c['texto']}» (mínimo 4.5:1).")
    if m.get("anchoDocumento", 0) > m.get("anchoVentana", 10**9) + 2:
        salida.append(f"La página se desborda a lo ancho ({m['anchoDocumento']} px en una ventana de {m['anchoVentana']} px).")
    return salida


PROMPT_CRITICA = """Eres directora de arte y experta en accesibilidad. Mira la captura y evalúa con esta lista:
jerarquía visual clara, alineación a una retícula, espaciado consistente, tipografía legible (tamaño y contraste),
paleta coherente con intención, botones claros, nada cortado ni encimado, y si se ve bien en el tamaño de pantalla dado.
Responde JSON: {"puntuacion": 1-10, "problemas": [{"gravedad": "alta|media|baja", "donde": "...", "que": "...", "arreglo": "..."}], "bien": ["..."]}"""


def criticar(cliente, modelo_vision: str, png: str | Path, objetivo: str = "") -> dict:
    """Crítica visual con un modelo de visión. Si no hay modelo de visión, lo dice en lugar de inventar."""
    if not modelo_vision:
        return {"puntuacion": None, "problemas": [], "bien": [], "nota": "No hay modelo de visión instalado (ollama pull qwen3.5:4b)."}
    from ..nucleo.llm import pedir_json
    esquema = {"type": "object", "required": ["puntuacion", "problemas"],
               "properties": {"puntuacion": {"type": "integer"}, "problemas": {"type": "array"}, "bien": {"type": "array"}}}
    datos = Path(png).read_bytes()
    mensajes = [{"role": "system", "content": PROMPT_CRITICA},
                {"role": "user", "content": f"Objetivo del diseño: {objetivo or 'no indicado'}. Evalúa la imagen adjunta."}]
    texto = cliente.chat(modelo_vision, mensajes, formato=esquema, imagenes=[datos])
    from ..nucleo.llm import extraer_json, validar_esquema
    d = extraer_json(texto)
    if validar_esquema(d, esquema):
        return pedir_json(cliente, modelo_vision, mensajes, esquema)
    return d


def paleta_accesible(base: str, fondo_claro: str = "#ffffff", fondo_oscuro: str = "#121212") -> dict:
    """Variantes de un color de marca que cumplen 4.5:1 en modo claro y oscuro."""
    return {"claro": {"fondo": fondo_claro, "texto": "#1a1a1a", "acento": mejorar_contraste(base, fondo_claro)},
            "oscuro": {"fondo": fondo_oscuro, "texto": "#f2f2f2", "acento": mejorar_contraste(base, fondo_oscuro)}}
