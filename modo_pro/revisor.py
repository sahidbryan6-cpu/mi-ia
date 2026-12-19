"""Segundo par de ojos: una revisión independiente antes de entregar.

Quien hizo el trabajo tiende a no ver sus propios errores. Por eso el revisor:
- No ve el razonamiento ni la conversación del autor: solo el pedido, la entrega y la evidencia (pruebas, conteos).
- Tiene instrucciones distintas ("eres un revisor exigente; no hiciste este trabajo") y una lista de criterios
  según el tipo de entrega (código, documento, datos, diseño).
- Devuelve problemas concretos con gravedad, lugar y arreglo. Si hay un problema "alto", la entrega no se aprueba
  y el asistente hace una ronda de corrección antes de entregar.
Con un modelo pequeño conviene usar temperatura baja y pocos criterios claros; si hay cuota de la nube y la entrega
no tiene datos privados, el revisor puede ser un modelo grande (opcional).
"""
from __future__ import annotations

import dataclasses

import re

from dataclasses import dataclass, field
from pathlib import Path

RUBRICAS = {
    "codigo": ["Hace lo que se pidió (no más, no menos)", "Las pruebas o la evidencia demuestran que funciona",
               "Sin errores evidentes de lógica, nombres o casos límite (vacío, cero, None)",
               "Sin secretos en el código y con entradas validadas", "Se entiende: nombres claros y comentarios donde hacen falta"],
    "documento": ["Responde exactamente lo pedido (tema, largo, formato)", "Estructura lógica: introducción, desarrollo, cierre",
                  "Datos y afirmaciones con fuente o evidencia; nada inventado", "Claro: sin relleno ni repeticiones, párrafos de una idea",
                  "Ortografía y formato consistentes"],
    "datos": ["Los números salen de cálculos (no de suposiciones)", "Las conclusiones se apoyan en los datos y dicen sus límites",
              "Gráficas con título, ejes y unidades", "Se mencionan datos faltantes o raros"],
    "diseno": ["Contraste suficiente (4.5:1) y texto legible", "Botones y enlaces de al menos 44×44 px",
               "Jerarquía clara: una acción principal por pantalla", "Funciona en celular (390 px)", "Accesible: etiquetas, alt, teclado"],
    "general": ["Responde lo que se pidió", "Es correcto y verificable", "Es claro y completo", "Dice con honestidad qué no se pudo hacer"],
}

ESQUEMA = {"type": "object", "properties": {
    "aprobado": {"type": "boolean"},
    "problemas": {"type": "array", "items": {"type": "object", "properties": {
        "gravedad": {"type": "string", "enum": ["alta", "media", "baja"]}, "donde": {"type": "string"},
        "que": {"type": "string"}, "arreglo": {"type": "string"}}, "required": ["gravedad", "que"]}},
    "resumen": {"type": "string"}}, "required": ["aprobado", "problemas"]}

EXT = {"codigo": {".py", ".js", ".mjs", ".ts", ".java", ".c", ".cpp", ".cs", ".go", ".rs", ".php", ".sql", ".sh", ".ps1"},
       "documento": {".md", ".txt", ".docx", ".pdf", ".pptx"}, "datos": {".csv", ".xlsx", ".json"}, "diseno": {".html", ".css"}}


@dataclass
class Problema:
    gravedad: str
    que: str
    donde: str = ""
    arreglo: str = ""


@dataclass
class Revision:
    aprobado: bool
    problemas: list[Problema] = field(default_factory=list)
    resumen: str = ""
    tipo: str = "general"
    error: str = ""
    corregido: bool = False          # ya se corrigió lo que señaló (para que el informe no lo cuente como «No pude»)

    def graves(self) -> list[Problema]:
        return [p for p in self.problemas if p.gravedad in ("alta", "media")]

    def para_corregir(self) -> str:
        lineas = [f"- [{p.gravedad}] {p.que}" + (f" (en {p.donde})" if p.donde else "") + (f" → {p.arreglo}" if p.arreglo else "")
                  for p in self.graves()]
        return ("Un revisor independiente encontró estos problemas en tu entrega. Corrígelos (y solo esos), "
                "vuelve a comprobar y entrega de nuevo:\n" + "\n".join(lineas)) if lineas else ""

    def a_texto(self) -> str:
        if self.error:
            return f"Revisión independiente: no se pudo hacer ({self.error})."
        if not self.problemas:
            return "Revisión independiente: sin problemas."
        return "Revisión independiente:\n" + "\n".join(f"- [{p.gravedad}] {p.que}" for p in self.problemas)


NIEGA_ARCHIVO = re.compile(r"no (existe|se cre[oó]|est[aá]|aparece|se encuentra|fue creado|se guard[oó])|inexistente|falta el archivo", re.I)


def hechos_en_disco(rutas: list[str] | None) -> str:
    """Lo que se comprobó en el disco, para que el revisor no lo contradiga de memoria."""
    lineas = []
    for ruta in dict.fromkeys(rutas or []):
        q = Path(ruta)
        lineas.append(f"{q.name}: existe ({q.stat().st_size} bytes)" if q.is_file() else f"{q.name}: NO existe")
    return ("COMPROBADO EN EL DISCO:\n" + "\n".join(lineas)) if lineas else ""


def sin_contradicciones(rev: "Revision", rutas: list[str] | None) -> "Revision":
    """Quita los problemas que dicen que falta un archivo que sí está en el disco (falsa alarma de modelos chicos)."""
    existentes = {Path(r).name.lower() for r in (rutas or []) if Path(r).is_file()}
    if not existentes:
        return rev

    def falso(pr: Problema) -> bool:
        texto = f"{pr.que} {pr.donde}"
        return bool(NIEGA_ARCHIVO.search(texto)) and any(n in texto.lower() for n in existentes)

    quedan = [pr for pr in rev.problemas if not falso(pr)]
    if len(quedan) == len(rev.problemas):
        return rev
    graves = [pr for pr in quedan if pr.gravedad == "alta"]
    return dataclasses.replace(rev, problemas=quedan, aprobado=rev.aprobado or not graves)


def tipo_de_entrega(rutas: list[str] | None = None, area: str = "") -> str:
    if area in ("programacion",):
        return "codigo"
    if area in ("documentos",):
        return "documento"
    if area in ("datos",):
        return "datos"
    if area in ("diseno",):
        return "diseno"
    conteo = {t: 0 for t in EXT}
    for r in rutas or []:
        ext = Path(r).suffix.lower()
        for t, exts in EXT.items():
            if ext in exts:
                conteo[t] += 1
    t, n = max(conteo.items(), key=lambda x: x[1])
    return t if n else "general"


def revisar_entrega(motor, modelo: str, pedido: str, entrega: str, tipo: str = "general", evidencia: str = "",
                    maximo: int = 7000) -> Revision:
    from .nucleo.llm import pedir_json
    criterios = RUBRICAS.get(tipo, RUBRICAS["general"])
    sistema = ("Eres un revisor exigente e independiente. NO hiciste este trabajo y no tienes por qué defenderlo. "
               "Juzga solo con lo que ves. Reporta problemas reales y concretos (dónde están y cómo arreglarlos); "
               "no inventes problemas ni pidas cosas que no se pidieron. Gravedad: 'alta' si la entrega no cumple o está mal, "
               "'media' si le falta algo importante, 'baja' si es un detalle. Aprueba solo si no hay problemas altos.\n\n"
               "Criterios:\n" + "\n".join(f"- {c}" for c in criterios))
    contenido = entrega if len(entrega) <= maximo else entrega[: maximo // 2] + "\n[…]\n" + entrega[-maximo // 2:]
    usuario = f"PEDIDO DEL USUARIO:\n{pedido}\n\nENTREGA:\n{contenido}"
    if evidencia:
        usuario += f"\n\nEVIDENCIA (pruebas, conteos, verificaciones):\n{evidencia[:2500]}"
    try:
        d = pedir_json(motor, modelo, [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}], ESQUEMA)
    except Exception as e:
        return Revision(True, tipo=tipo, error=f"{type(e).__name__}: {e}")
    problemas = [Problema(str(p.get("gravedad", "baja")), str(p.get("que", "")).strip(), str(p.get("donde", "")), str(p.get("arreglo", "")))
                 for p in d.get("problemas", []) if str(p.get("que", "")).strip()]
    aprobado = bool(d.get("aprobado")) and not any(p.gravedad == "alta" for p in problemas)
    return Revision(aprobado, problemas, str(d.get("resumen", "")), tipo)
