"""Métricas de cada pedido: para saber dónde falla Mi IA de verdad, no por impresión.

Cada turno deja una línea en `.mi_ia/metricas.jsonl`: carril, modelo, segundos, tokens, velocidad, herramientas usadas,
habilidad, si la revisión aprobó y cuántos criterios de terminado se cumplieron. Nunca se guarda el texto del pedido ni
de la respuesta (privacidad): solo números y nombres. `/metricas` muestra el resumen y escribe un tablero HTML
(`.mi_ia/tablero.html`) que se abre en el navegador sin internet.
"""
from __future__ import annotations

import datetime as dt
import html
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Registro:
    fecha: str
    carril: str
    modelo: str
    segundos: float
    tokens_entrada: int = 0
    tokens_salida: int = 0
    tokens_por_segundo: float = 0.0
    herramientas: list[str] = field(default_factory=list)
    errores_herramientas: int = 0
    habilidad: str = ""
    revision: str = ""          # "" (no se revisó) | aprobada | corregida | rechazada
    criterios_total: int = 0
    criterios_ok: int = 0
    se_detuvo: str = ""
    area: str = ""


class Metricas:
    def __init__(self, archivo: str | Path):
        self.archivo = Path(archivo)

    def registrar(self, r: Registro) -> None:
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        with self.archivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")

    def leer(self, dias: int | None = None) -> list[Registro]:
        if not self.archivo.exists():
            return []
        limite = (dt.datetime.now() - dt.timedelta(days=dias)).isoformat() if dias else ""
        salida = []
        for linea in self.archivo.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if not limite or d.get("fecha", "") >= limite:
                salida.append(Registro(**{k: v for k, v in d.items() if k in Registro.__dataclass_fields__}))
        return salida

    def resumen(self, dias: int | None = 7) -> dict:
        regs = self.leer(dias)
        por_carril = defaultdict(list)
        for r in regs:
            por_carril[r.carril].append(r)
        revisadas = [r for r in regs if r.revision]
        con_criterios = [r for r in regs if r.criterios_total]
        herramientas = Counter(h for r in regs for h in r.herramientas)
        habilidades = Counter(r.habilidad for r in regs if r.habilidad)
        return {
            "pedidos": len(regs),
            "por_carril": {c: {"pedidos": len(v), "segundos_promedio": round(sum(x.segundos for x in v) / len(v), 1),
                               "tokens_por_segundo": round(sum(x.tokens_por_segundo for x in v) / len(v), 1)}
                           for c, v in sorted(por_carril.items())},
            "revision_aprobada_a_la_primera": (round(100 * sum(1 for r in revisadas if r.revision == "aprobada") / len(revisadas))
                                               if revisadas else None),
            "criterios_cumplidos": (round(100 * sum(r.criterios_ok for r in con_criterios) /
                                          max(1, sum(r.criterios_total for r in con_criterios))) if con_criterios else None),
            "herramientas_mas_usadas": herramientas.most_common(8),
            "habilidades_mas_usadas": habilidades.most_common(8),
            "con_errores_de_herramientas": sum(1 for r in regs if r.errores_herramientas),
            "detenidos": Counter(r.se_detuvo for r in regs if r.se_detuvo).most_common(),
        }

    def texto(self, dias: int | None = 7) -> str:
        s = self.resumen(dias)
        if not s["pedidos"]:
            return "Todavía no hay métricas."
        lineas = [f"Últimos {dias} días: {s['pedidos']} pedidos."]
        for c, d in s["por_carril"].items():
            lineas.append(f"- {c}: {d['pedidos']} pedidos, {d['segundos_promedio']} s en promedio, {d['tokens_por_segundo']} tokens/s")
        if s["revision_aprobada_a_la_primera"] is not None:
            lineas.append(f"- Revisión aprobada a la primera: {s['revision_aprobada_a_la_primera']} %")
        if s["criterios_cumplidos"] is not None:
            lineas.append(f"- Criterios de terminado cumplidos: {s['criterios_cumplidos']} %")
        if s["herramientas_mas_usadas"]:
            lineas.append("- Herramientas más usadas: " + ", ".join(f"{h} ({n})" for h, n in s["herramientas_mas_usadas"]))
        if s["detenidos"]:
            lineas.append("- Se detuvo por: " + ", ".join(f"{m} ({n})" for m, n in s["detenidos"]))
        return "\n".join(lineas)

    def tablero(self, destino: str | Path, dias: int | None = 30) -> Path:
        """HTML autónomo (sin internet) con barras en SVG."""
        s = self.resumen(dias)
        destino = Path(destino)

        def barras(pares: list[tuple[str, float]], unidad: str = "") -> str:
            if not pares:
                return "<p>Sin datos.</p>"
            maximo = max(v for _, v in pares) or 1
            alto = 28 * len(pares) + 8
            filas = []
            for i, (nombre, v) in enumerate(pares):
                ancho = int(360 * v / maximo)
                y = 8 + i * 28
                filas.append(f'<text x="0" y="{y + 15}" class="et">{html.escape(str(nombre))}</text>'
                             f'<rect x="170" y="{y}" width="{ancho}" height="20" rx="3" class="barra"/>'
                             f'<text x="{176 + ancho}" y="{y + 15}" class="val">{v}{unidad}</text>')
            return f'<svg viewBox="0 0 600 {alto}" role="img" width="100%">{"".join(filas)}</svg>'

        carriles = [(c, d["segundos_promedio"]) for c, d in s["por_carril"].items()]
        cuerpo = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Tablero de Mi IA</title>
<style>body{{font:16px system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#1f2937}}
h1{{font-size:24px}}h2{{font-size:18px;margin-top:28px}}.tarj{{display:flex;gap:12px;flex-wrap:wrap}}
.t{{border:1px solid #d1d5db;border-radius:8px;padding:12px 16px;min-width:150px}}.t b{{font-size:26px;display:block}}
.et{{font-size:13px;fill:#374151}}.val{{font-size:13px;fill:#111827}}.barra{{fill:#15803d}}</style></head><body>
<h1>Tablero de Mi IA (últimos {dias} días)</h1>
<div class="tarj"><div class="t"><b>{s['pedidos']}</b>pedidos</div>
<div class="t"><b>{s['revision_aprobada_a_la_primera'] if s['revision_aprobada_a_la_primera'] is not None else '–'} %</b>revisión aprobada a la primera</div>
<div class="t"><b>{s['criterios_cumplidos'] if s['criterios_cumplidos'] is not None else '–'} %</b>criterios cumplidos</div>
<div class="t"><b>{s['con_errores_de_herramientas']}</b>pedidos con errores de herramientas</div></div>
<h2>Segundos promedio por carril</h2>{barras(carriles, ' s')}
<h2>Herramientas más usadas</h2>{barras(s['herramientas_mas_usadas'])}
<h2>Habilidades más usadas</h2>{barras(s['habilidades_mas_usadas'])}
<p>Generado {dt.datetime.now():%Y-%m-%d %H:%M}. Solo números: no se guarda el texto de tus pedidos.</p></body></html>"""
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(cuerpo, encoding="utf-8")
        return destino
