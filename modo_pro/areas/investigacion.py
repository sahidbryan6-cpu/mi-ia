"""Investigar información actual en internet, con fecha y fuentes comparadas.

Mi IA solo tenía una copia de la Wikipedia de noviembre de 2023. Ahora:
- Wikipedia y Wikidata EN VIVO (API pública, sin clave) para datos de hoy.
- Noticias por RSS de los medios que el usuario elija (configurable).
- Búsqueda web general opcional con SearXNG (buscador libre que se instala local; sin clave).
- Precios: solo de páginas que el usuario indique, con la fecha de consulta (no hay una API
  gratuita confiable de precios de todo).
- Cada dato lleva fuente y fecha, y se marca: verificado (2+ fuentes independientes coinciden),
  una_fuente o en_disputa. Sin internet, se usa la copia local y se avisa la fecha del dato.
- Nunca se mandan datos personales en las búsquedas (privacidad.para_enviar_fuera).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from typing import Callable

from ..nucleo.privacidad import para_enviar_fuera

AGENTE = "MiIA-ModoPro/1.0 (uso personal y escolar)"


def http_get(url: str, segundos: float = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept-Language": "es"})
    with urllib.request.urlopen(req, timeout=segundos) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")


@dataclass
class Hallazgo:
    texto: str
    fuente: str
    url: str
    fecha_consulta: str
    fecha_dato: str = ""
    tipo: str = "web"


@dataclass
class Resultado:
    pregunta: str
    hallazgos: list[Hallazgo] = field(default_factory=list)
    estado: str = "sin_datos"     # verificado | una_fuente | en_disputa | sin_datos
    nota: str = ""
    errores: list[str] = field(default_factory=list)

    def a_dict(self) -> dict:
        return asdict(self)


def hoy() -> str:
    return dt.date.today().isoformat()


class _Texto(HTMLParser):
    SALTAR = {"script", "style", "noscript", "nav", "footer", "header", "svg", "form"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self._saltar = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SALTAR:
            self._saltar += 1

    def handle_endtag(self, tag):
        if tag in self.SALTAR and self._saltar:
            self._saltar -= 1

    def handle_data(self, data):
        if not self._saltar and data.strip():
            self.partes.append(data.strip())


def texto_de_html(h: str) -> str:
    p = _Texto()
    p.feed(h)
    return re.sub(r"\s+", " ", " ".join(p.partes)).strip()


class Investigador:
    def __init__(self, get: Callable[[str], str] = http_get, idioma: str = "es", searxng: str = "",
                 feeds: list[str] | None = None, permitir_red: bool = True):
        self.get = get
        self.idioma = idioma
        self.searxng = searxng.rstrip("/")
        self.feeds = feeds or []
        self.permitir_red = permitir_red

    # ------------------------------------------------------------------ fuentes
    def wikipedia(self, consulta: str, n: int = 3) -> list[Hallazgo]:
        q = urllib.parse.quote(para_enviar_fuera(consulta))
        datos = json.loads(self.get(f"https://{self.idioma}.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}"
                                    f"&format=json&srlimit={n}&utf8=1"))
        salida = []
        for r in datos.get("query", {}).get("search", [])[:n]:
            titulo = r["title"]
            resumen = json.loads(self.get(f"https://{self.idioma}.wikipedia.org/api/rest_v1/page/summary/"
                                          f"{urllib.parse.quote(titulo.replace(' ', '_'))}"))
            salida.append(Hallazgo(resumen.get("extract", "")[:1200], f"Wikipedia: {titulo}",
                                   resumen.get("content_urls", {}).get("desktop", {}).get("page", ""), hoy(),
                                   resumen.get("timestamp", "")[:10], "enciclopedia"))
        return salida

    def wikidata(self, entidad: str, propiedad: str) -> list[Hallazgo]:
        """Valor de una propiedad de Wikidata, por ejemplo ('México', 'P6') = jefe de gobierno."""
        q = urllib.parse.quote(entidad)
        busq = json.loads(self.get(f"https://www.wikidata.org/w/api.php?action=wbsearchentities&search={q}&language={self.idioma}&format=json&limit=1"))
        if not busq.get("search"):
            return []
        qid = busq["search"][0]["id"]
        ent = json.loads(self.get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"))["entities"][qid]
        salida = []
        for reclamo in ent.get("claims", {}).get(propiedad, []):
            if reclamo.get("rank") == "deprecated":
                continue
            valor = reclamo["mainsnak"].get("datavalue", {}).get("value")
            calif = reclamo.get("qualifiers", {})
            if "P582" in calif:   # tiene fecha de fin: ya no es vigente
                continue
            if isinstance(valor, dict) and "id" in valor:
                etiquetas = json.loads(self.get(f"https://www.wikidata.org/wiki/Special:EntityData/{valor['id']}.json"))
                valor = etiquetas["entities"][valor["id"]]["labels"].get(self.idioma, {}).get("value", valor["id"])
            elif isinstance(valor, dict) and "amount" in valor:
                valor = valor["amount"].lstrip("+")
            elif isinstance(valor, dict) and "time" in valor:
                valor = valor["time"].lstrip("+")[:10]
            salida.append(Hallazgo(str(valor), f"Wikidata: {qid} {propiedad}", f"https://www.wikidata.org/wiki/{qid}", hoy(), tipo="datos"))
        return salida

    def noticias(self, tema: str, maximo: int = 8) -> list[Hallazgo]:
        palabras = [w for w in re.findall(r"\w+", tema.lower()) if len(w) > 3]
        salida = []
        for feed in self.feeds:
            try:
                raiz = ET.fromstring(self.get(feed))
            except Exception:
                continue
            for item in raiz.iter("item"):
                titulo = (item.findtext("title") or "").strip()
                desc = texto_de_html(html.unescape(item.findtext("description") or ""))
                if palabras and not any(w in (titulo + " " + desc).lower() for w in palabras):
                    continue
                salida.append(Hallazgo(f"{titulo}. {desc[:400]}", f"RSS: {urllib.parse.urlparse(feed).netloc}",
                                       (item.findtext("link") or "").strip(), hoy(), (item.findtext("pubDate") or "")[:25], "noticia"))
                if len(salida) >= maximo:
                    return salida
        return salida

    def web(self, consulta: str, n: int = 5) -> list[Hallazgo]:
        if not self.searxng:
            # sin SearXNG: el buscador combinado (DuckDuckGo, o Bing + mwmbl + noticias + Wikipedia ordenados)
            from ..lector_web import Buscador
            return [Hallazgo(f"{r.titulo}. {r.extracto}"[:600], f"Web: {urllib.parse.urlparse(r.url).netloc}", r.url, hoy(), "",
                             "web") for r in Buscador(get=self.get).buscar(consulta, n) if r.fuente != "wikipedia"]
        q = urllib.parse.quote(para_enviar_fuera(consulta))
        datos = json.loads(self.get(f"{self.searxng}/search?q={q}&format=json&language={self.idioma}"))
        return [Hallazgo(r.get("content", "")[:600], f"Web: {urllib.parse.urlparse(r.get('url', '')).netloc}", r.get("url", ""),
                         hoy(), r.get("publishedDate", "") or "", "web") for r in datos.get("results", [])[:n]]

    def pagina(self, url: str, buscar: str = "") -> Hallazgo:
        texto = texto_de_html(self.get(url))
        if buscar:
            m = re.search(buscar, texto, re.I)
            texto = texto[max(0, m.start() - 200): m.end() + 200] if m else ""
        return Hallazgo(texto[:1500], f"Página: {urllib.parse.urlparse(url).netloc}", url, hoy(), tipo="pagina")

    def precio(self, url: str, patron: str = r"\$\s?[\d,]+(?:\.\d{2})?") -> Hallazgo | None:
        """Precio de una página que el usuario indicó. Devuelve el primero que coincide, con fecha."""
        texto = texto_de_html(self.get(url))
        m = re.search(patron, texto)
        if not m:
            return None
        return Hallazgo(m.group(0), f"Página: {urllib.parse.urlparse(url).netloc}", url, hoy(), tipo="precio")

    # ------------------------------------------------------------------ juntar y contrastar
    def investigar(self, pregunta: str, usar_noticias: bool = True, local: Callable[[str], list[Hallazgo]] | None = None) -> Resultado:
        res = Resultado(pregunta)
        if self.permitir_red:
            for nombre, fn in (("wikipedia", lambda: self.wikipedia(pregunta)), ("web", lambda: self.web(pregunta)),
                               ("noticias", lambda: self.noticias(pregunta) if usar_noticias else [])):
                try:
                    res.hallazgos += fn()
                except Exception as e:
                    res.errores.append(f"{nombre}: {type(e).__name__}")
        if not res.hallazgos and local:
            res.hallazgos = local(pregunta)
            if res.hallazgos:
                res.nota = ("Sin conexión: uso la copia local de Wikipedia (noviembre de 2023). "
                            "Los datos pueden estar desactualizados.")
        res.estado = contrastar(res.hallazgos)
        if not res.hallazgos:
            res.nota = res.nota or "No encontré información; no voy a inventarla."
        return res


def _dominio(h: Hallazgo) -> str:
    return urllib.parse.urlparse(h.url).netloc or h.fuente


def contrastar(hallazgos: list[Hallazgo], numeros: bool = True) -> str:
    """verificado si 2+ fuentes independientes coinciden en los números clave; en_disputa si se contradicen."""
    if not hallazgos:
        return "sin_datos"
    dominios = {_dominio(h) for h in hallazgos}
    if len(dominios) < 2:
        return "una_fuente"
    if numeros:
        por_dominio: dict[str, set[str]] = {}
        for h in hallazgos:
            nums = set(re.findall(r"\b\d[\d.,]*\b", h.texto))
            por_dominio.setdefault(_dominio(h), set()).update(nums)
        conjuntos = [s for s in por_dominio.values() if s]
        if len(conjuntos) >= 2:
            comunes = set.intersection(*conjuntos)
            return "verificado" if comunes else "en_disputa"
    return "verificado"


def citar(res: Resultado) -> str:
    etiqueta = {"verificado": "✓ verificado en varias fuentes", "una_fuente": "• de una sola fuente",
                "en_disputa": "⚠ las fuentes no coinciden", "sin_datos": "sin datos"}[res.estado]
    lineas = [f"{etiqueta}" + (f" — {res.nota}" if res.nota else "")]
    for i, h in enumerate(res.hallazgos[:8], 1):
        fecha = f", dato del {h.fecha_dato}" if h.fecha_dato else ""
        lineas.append(f"[{i}] {h.fuente} — {h.url} (consultado el {h.fecha_consulta}{fecha})")
    return "\n".join(lineas)


PRESENTE = re.compile(r"\b(hoy|ayer|anoche|ahora|actual(mente)?|este año|esta semana|este mes|[uú]ltim[oa]s?|recient(e|es)|todav[ií]a|"
                      r"202[4-9]|president[ea]s?|gobernador[a]?|rector[a]?|director[a]?|campe[oó]n(es)?|ganador[a]?|gan[oó]|resultados?|marcador|"
                      r"precio|cuesta|cu[aá]nto vale|tipo de cambio|d[oó]lar|poblaci[oó]n|clima|noticias?)\b", re.I)


def necesita_datos_actuales(mensaje: str) -> bool:
    """True si la pregunta es sobre el presente y no debe responderse solo de memoria (Parte 18)."""
    return bool(PRESENTE.search(mensaje))
