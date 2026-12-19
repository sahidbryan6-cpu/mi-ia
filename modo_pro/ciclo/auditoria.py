"""Auditoría final según el área: lo que la lista de revisión permite comprobar de forma automática."""
from __future__ import annotations

from pathlib import Path


def auditar(area: str, archivos: list[str]) -> list[tuple[tuple[str, str] | None, str | None]]:
    """Devuelve una lista de (probado, pendiente); cada elemento puede ser None."""
    salida: list[tuple[tuple[str, str] | None, str | None]] = []
    codigo = [a for a in archivos if Path(a).suffix in (".py", ".js", ".mjs", ".ts", ".jsx", ".tsx", ".html", ".php", ".sql")]
    if codigo:
        from ..areas.programacion import revisar_seguridad
        hallazgos = revisar_seguridad(codigo)
        graves = [h for h in hallazgos if h["gravedad"] == "alta"]
        if graves:
            for h in graves[:8]:
                salida.append((None, f"Seguridad: {h['archivo']}:{h['linea']} {h['problema']}"))
        else:
            salida.append(((f"Revisión de seguridad de {len(codigo)} archivo(s)", f"{len(hallazgos)} avisos menores, 0 graves"), None))
        depuracion = [h for h in hallazgos if h["tipo"] == "depuracion"]
        for h in depuracion[:5]:
            salida.append((None, f"Código de depuración olvidado: {h['archivo']}:{h['linea']}"))
    html = [a for a in archivos if Path(a).suffix in (".html", ".htm")]
    if html:
        from ..areas.diseno import auditar_html
        for a in html:
            problemas = auditar_html(Path(a).read_text(encoding="utf-8", errors="replace"))
            if problemas:
                for p in problemas[:6]:
                    salida.append((None, f"Accesibilidad en {Path(a).name}: {p}"))
            else:
                salida.append(((f"Accesibilidad básica de {Path(a).name}", "lang, título, alt, etiquetas y nombres de botón presentes"), None))
    textos = [a for a in archivos if Path(a).suffix in (".md", ".txt")]
    if textos and area == "documentos":
        from ..areas.documentos import revisar_texto
        for a in textos:
            r = revisar_texto(Path(a).read_text(encoding="utf-8", errors="replace"))
            salida.append(((f"Legibilidad de {Path(a).name}", f"índice Fernández-Huerta {r['legibilidad']} ({r['nivel']})"), None))
            for aviso in r["avisos"][:5]:
                salida.append((None, f"{Path(a).name}: {aviso}"))
    return salida
