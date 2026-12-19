"""Redactor: arma documentos (informes, pósters, presentaciones) con lo que la IA leyó en su enciclopedia.

No inventa: cada oración sale de un artículo y el documento termina con sus fuentes.
"""
from __future__ import annotations

from .lector import _articulo_de, _pasajes_de_articulo
from .resumen import resumir
from .texto import oraciones

RELACIONADOS = 4


def contenido(tema: str, buscador) -> dict:
    """Contenido estructurado de un tema: título, introducción, datos clave, secciones, fuentes y pasos."""
    pasos = [f"Tema del documento: «{tema}»."]
    inicio = _articulo_de(buscador, tema, tema)
    if inicio is None:
        resultados = buscador.buscar(tema, k=1, tema=tema)
        if not resultados:
            raise LookupError(f"No encontré nada sobre «{tema}» para escribir el documento.")
        inicio = resultados[0].id
    principal = _pasajes_de_articulo(buscador, inicio)
    titulo = principal[0]["t"]
    pasos.append(f"Artículo principal: «{titulo}» ({len(principal)} fragmentos).")
    frases = oraciones(" ".join(p["x"] for p in principal))
    intro = " ".join(frases[:2])
    clave, info = resumir(" ".join(frases[2:]) or intro, n=6)
    pasos.append(f"Resumí {info.get('oraciones', 0)} oraciones con TextRank y elegí {len(clave)} datos clave.")

    fuentes = [{"titulo": titulo, "url": principal[0]["u"]}]
    secciones = []
    for r in buscador.buscar(tema, k=12, tema=titulo):
        if r.titulo in {f["titulo"] for f in fuentes} or len(secciones) >= RELACIONADOS:
            continue
        primera = oraciones(r.texto)[0] if r.texto else ""
        if len(primera.split()) >= 6:
            secciones.append({"titulo": r.titulo, "texto": primera})
            fuentes.append({"titulo": r.titulo, "url": r.url})
    pasos.append(f"Añadí {len(secciones)} temas relacionados y {len(fuentes)} fuentes.")
    return {"titulo": titulo, "intro": intro, "clave": clave, "palabras": info.get("palabras_clave") or [],
            "secciones": secciones, "fuentes": fuentes, "pasos": pasos}


def a_markdown(c: dict) -> str:
    md = [f"# {c['titulo']}", c["intro"], "## Datos clave", "\n".join(f"- {x}" for x in c["clave"])]
    if c["palabras"]:
        md += ["## Palabras clave", ", ".join(c["palabras"])]
    if c["secciones"]:
        md.append("## Temas relacionados")
        md += [f"**{s['titulo']}.** {s['texto']}" for s in c["secciones"]]
    md += ["## Fuentes", "\n".join(f"- [{f['titulo']}]({f['url']})" for f in c["fuentes"])]
    return "\n\n".join(md)


def informe(tema: str, buscador) -> tuple[str, list[dict], list[str]]:
    """Devuelve (markdown, fuentes, pasos)."""
    c = contenido(tema, buscador)
    return a_markdown(c), c["fuentes"], c["pasos"]
