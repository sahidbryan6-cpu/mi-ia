"""Descubrir, elegir y cargar habilidades sin llenar el contexto del modelo.

La idea (la misma que usa Claude): el modelo ve siempre un catálogo corto (nombre + para qué sirve) y solo
cuando una habilidad aplica se carga su contenido. Como Qwen tiene poco contexto, aquí se va un paso más allá:
si el SKILL.md es largo, se cargan solo las secciones que tienen que ver con el pedido, hasta un presupuesto
de tokens, y se le dice al modelo qué otros archivos puede pedir.

Las habilidades de Claude están en inglés; el usuario escribe en español. Por eso cada habilidad puede tener
`palabras` (en el encabezado, o en INDICE_ES.json para las copiadas sin modificar) con términos en español.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

RAIZ_PAQUETE = Path(__file__).resolve().parent.parent.parent   # carpeta que contiene modo_pro/
CARPETAS_INCLUIDAS = [RAIZ_PAQUETE / "habilidades_es", RAIZ_PAQUETE / "habilidades_claude"]


@dataclass
class Seccion:
    titulo: str
    nivel: int
    texto: str


@dataclass
class Habilidad:
    nombre: str
    descripcion: str
    carpeta: Path
    cuerpo: str
    origen: str = "propia"
    licencia: str = ""
    palabras: list[str] = field(default_factory=list)
    descripcion_es: str = ""
    secciones: list[Seccion] = field(default_factory=list)

    def archivos(self) -> list[str]:
        return sorted(str(p.relative_to(self.carpeta)).replace("\\", "/") for p in self.carpeta.rglob("*")
                      if p.is_file() and p.name not in ("SKILL.md",) and "__pycache__" not in p.parts
                      and p.suffix.lower() not in (".xsd", ".pyc", ".ttf", ".otf", ".woff", ".woff2"))[:60]

    def resumen(self, maximo: int = 180) -> str:
        d = self.descripcion_es or self.descripcion
        d = " ".join(d.split())
        return f"- {self.nombre}: {d if len(d) <= maximo else d[:maximo - 1].rsplit(' ', 1)[0] + '…'}"


def leer_encabezado(texto: str) -> tuple[dict, str]:
    """Lee el encabezado YAML sencillo de un SKILL.md (clave: valor, listas [a, b], bloques | y >)."""
    if not texto.startswith("---"):
        return {}, texto
    fin = texto.find("\n---", 3)
    if fin < 0:
        return {}, texto
    bloque, cuerpo = texto[3:fin].strip("\n"), texto[fin + 4:].lstrip("\n")
    meta: dict = {}
    lineas = bloque.splitlines()
    i = 0
    while i < len(lineas):
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", lineas[i])
        if not m:
            i += 1
            continue
        clave, valor = m.group(1), m.group(2).strip()
        if valor in ("|", ">", "|-", ">-"):
            partes = []
            i += 1
            while i < len(lineas) and (lineas[i].startswith((" ", "\t")) or not lineas[i].strip()):
                partes.append(lineas[i].strip())
                i += 1
            meta[clave] = ("\n" if valor.startswith("|") else " ").join(partes).strip()
            continue
        if valor.startswith("[") and valor.endswith("]"):
            meta[clave] = [x.strip().strip("'\"") for x in valor[1:-1].split(",") if x.strip()]
        else:
            meta[clave] = valor.strip("'\"")
        i += 1
    return meta, cuerpo


def partir_secciones(cuerpo: str) -> list[Seccion]:
    secciones, titulo, nivel, actual = [], "(inicio)", 0, []
    dentro_codigo = False
    for linea in cuerpo.splitlines():
        if linea.strip().startswith("```"):
            dentro_codigo = not dentro_codigo
        m = None if dentro_codigo else re.match(r"^(#{1,4})\s+(.+)$", linea)
        if m:
            if actual and "".join(actual).strip():
                secciones.append(Seccion(titulo, nivel, "\n".join(actual).strip()))
            titulo, nivel, actual = m.group(2).strip(), len(m.group(1)), [linea]
        else:
            actual.append(linea)
    if actual and "".join(actual).strip():
        secciones.append(Seccion(titulo, nivel, "\n".join(actual).strip()))
    return secciones


def _todas(t: str) -> list[str]:
    t = t.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return re.findall(r"[a-z0-9]+", t)


def _palabras(t: str) -> list[str]:
    return [w for w in _todas(t) if len(w) > 2]


def estimar_tokens(t: str) -> int:
    return int(len(t) / 3.5) + 1


_EXCEL = ("excel", "xlsx", "hoja de calculo", "hoja de excel", "csv")
_WORD = ("word", "docx")
_PPT = ("powerpoint", "pptx", "presentacion", "diapositivas")
_FORMATOS = {"hoja-excel": _EXCEL, "xlsx": _EXCEL, "documento-word": _WORD, "docx": _WORD,
             "presentacion-powerpoint": _PPT, "pptx": _PPT}
_PROGRAMA = re.compile(r"\b(python|programa|script|codigo|javascript|html|py)\b")


class Biblioteca:
    def __init__(self, carpetas: list[str | Path] | None = None, embeber: Callable[[list[str]], list[list[float]]] | None = None):
        self.carpetas = [Path(c) for c in (carpetas if carpetas is not None else CARPETAS_INCLUIDAS)]
        self.embeber = embeber
        self.habilidades: dict[str, Habilidad] = {}
        self.cargar()

    def cargar(self) -> None:
        self.habilidades = {}
        for base in self.carpetas:
            if not base.is_dir():
                continue
            indice = {}
            if (base / "INDICE_ES.json").exists():
                try:
                    indice = json.loads((base / "INDICE_ES.json").read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    indice = {}
            origen = "claude" if base.name == "habilidades_claude" else ("propia" if base.name == "habilidades_es" else "usuario")
            for skill in sorted(base.glob("*/SKILL.md")):
                texto = skill.read_text(encoding="utf-8", errors="replace")
                meta, cuerpo = leer_encabezado(texto)
                nombre = str(meta.get("name") or skill.parent.name)
                extra = indice.get(nombre, {})
                palabras = meta.get("palabras") or extra.get("palabras") or []
                if isinstance(palabras, str):
                    palabras = [p.strip() for p in palabras.split(",")]
                licencia = str(meta.get("license", ""))
                archivo_lic = next((skill.parent / n for n in ("LICENSE.txt", "LICENSE", "LICENSE.md")
                                    if (skill.parent / n).exists()), None)
                if (not licencia or "LICENSE" in licencia) and archivo_lic is not None:
                    lineas = [l.strip() for l in archivo_lic.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
                    licencia = lineas[0] if lineas else licencia   # p. ej. "Apache License"
                h = Habilidad(nombre, str(meta.get("description", "")), skill.parent, cuerpo, origen, licencia,
                              list(palabras), str(extra.get("descripcion_es", "")), partir_secciones(cuerpo))
                self.habilidades.setdefault(nombre, h)   # la primera carpeta gana (las propias antes que las copiadas)

    def nombres(self) -> list[str]:
        return sorted(self.habilidades)

    def obtener(self, nombre: str) -> Habilidad | None:
        return self.habilidades.get(nombre)

    def catalogo(self, maximo_caracteres: int = 2400) -> str:
        lineas, total = [], 0
        for h in sorted(self.habilidades.values(), key=lambda x: (x.origen != "propia", x.nombre)):
            r = h.resumen()
            if total + len(r) > maximo_caracteres:
                lineas.append(f"- (y {len(self.habilidades) - len(lineas)} más; pide la lista con listar_habilidades)")
                break
            lineas.append(r)
            total += len(r) + 1
        return "\n".join(lineas)

    # ------------------------------------------------------------------ elegir
    def _puntaje_palabras(self, pedido: str, h: Habilidad) -> float:
        q = set(_palabras(pedido))
        texto_pedido = " ".join(_todas(pedido))          # las frases se comparan completas, con palabras cortas
        frases = [" ".join(_todas(p)) for p in h.palabras if p.strip()]
        fuertes = sum(2.0 for f in frases if f and (f" {f} " in f" {texto_pedido} "))
        desc = set(_palabras(h.nombre.replace("-", " ") + " " + (h.descripcion_es or "") + " " + h.descripcion))
        comunes = len(q & desc)
        puntaje = fuertes + comunes / (1 + math.log(1 + len(desc)))
        formato = _FORMATOS.get(h.nombre)
        if formato and _PROGRAMA.search(texto_pedido) and not any(f" {t} " in f" {texto_pedido} " for t in formato):
            puntaje *= 0.3      # «programa en python que calcule calificaciones» no es una hoja de Excel
        return puntaje

    def elegir(self, pedido: str, k: int = 2, minimo: float = 1.5) -> list[tuple[Habilidad, float]]:
        puntos = [(h, self._puntaje_palabras(pedido, h)) for h in self.habilidades.values()]
        if self.embeber and self.habilidades:
            lista = list(self.habilidades.values())
            vecs = self.embeber([pedido] + [h.resumen() for h in lista])
            q = vecs[0]
            sims = {h.nombre: sum(a * b for a, b in zip(q, v)) for h, v in zip(lista, vecs[1:])}
            puntos = [(h, p + 2.0 * max(0.0, sims.get(h.nombre, 0.0) - 0.3)) for h, p in puntos]
        puntos.sort(key=lambda x: -x[1])
        return [(h, round(p, 3)) for h, p in puntos[:k] if p >= minimo]

    # ------------------------------------------------------------------ cargar instrucciones
    def instrucciones(self, nombre: str, pedido: str = "", presupuesto_tokens: int = 2500) -> str:
        h = self.habilidades.get(nombre)
        if not h:
            return f"No existe la habilidad '{nombre}'. Disponibles: {', '.join(self.nombres())}."
        encabezado = f"# Habilidad: {h.nombre}\n" + (f"(licencia: {h.licencia})\n" if h.licencia else "")
        archivos = h.archivos()
        pie = ("\n\nArchivos de esta habilidad que puedes pedir con leer_archivo_habilidad: " + ", ".join(archivos)) if archivos else ""
        ejemplo = self.ejemplo_para(nombre, pedido)
        if estimar_tokens(h.cuerpo) <= presupuesto_tokens:
            return encabezado + h.cuerpo.strip() + self._con_ejemplo(ejemplo, presupuesto_tokens - estimar_tokens(encabezado + h.cuerpo + pie)) + pie
        q = set(_palabras(pedido))
        elegidas, usados = [], estimar_tokens(encabezado + pie) + 60
        inicio = [s for s in h.secciones if s.nivel <= 1 or s.titulo == "(inicio)"][:1]
        resto = [s for s in h.secciones if s not in inicio]
        resto.sort(key=lambda s: -(len(q & set(_palabras(s.titulo))) * 3 + len(q & set(_palabras(s.texto))) / (1 + math.log(1 + len(s.texto)))))
        for s in inicio + resto:
            t = estimar_tokens(s.texto)
            if usados + t > presupuesto_tokens:
                if not elegidas:   # al menos el principio, recortado
                    elegidas.append(s.texto[: int((presupuesto_tokens - usados) * 3.5)] + "\n[…]")
                continue
            elegidas.append(s.texto)
            usados += t
        omitidas = [s.titulo for s in h.secciones if s.texto not in elegidas and s.titulo != "(inicio)"]
        nota = ("\n\n[Secciones no cargadas para ahorrar memoria: " + "; ".join(omitidas[:12])
                + ". Pídelas con leer_seccion_habilidad si las necesitas.]") if omitidas else ""
        return encabezado + "\n\n".join(elegidas) + nota + self._con_ejemplo(ejemplo, presupuesto_tokens - usados) + pie

    # ------------------------------------------------------------------ ejemplos dorados (versión 7)
    def ejemplos(self, nombre: str) -> list[Path]:
        """Entregas modelo de la habilidad: <carpeta>/ejemplos/*.md. Un modelo pequeño imita mejor de lo que obedece."""
        h = self.habilidades.get(nombre)
        if not h or not (h.carpeta / "ejemplos").is_dir():
            return []
        return sorted((h.carpeta / "ejemplos").glob("*.md"))

    def ejemplo_para(self, nombre: str, pedido: str) -> tuple[str, str] | None:
        """El ejemplo más parecido al pedido (por palabras en común con su título y su pedido de ejemplo)."""
        candidatos = self.ejemplos(nombre)
        if not candidatos:
            return None
        q = set(_palabras(pedido))
        mejor = max(candidatos, key=lambda r: len(q & set(_palabras(r.read_text(encoding="utf-8", errors="replace")[:600]))))
        return mejor.name, mejor.read_text(encoding="utf-8", errors="replace").strip()

    @staticmethod
    def _con_ejemplo(ejemplo: tuple[str, str] | None, presupuesto_restante: int) -> str:
        if not ejemplo:
            return ""
        nombre, texto = ejemplo
        if estimar_tokens(texto) + 40 <= presupuesto_restante:
            return f"\n\n## Ejemplo de trabajo bien hecho ({nombre}) — imita su nivel, no copies su contenido\n{texto}"
        return f"\n\n[Hay un ejemplo de trabajo bien hecho: ejemplos/{nombre}. Pídelo con leer_archivo_habilidad si dudas del nivel esperado.]"

    def seccion(self, nombre: str, titulo: str) -> str:
        h = self.habilidades.get(nombre)
        if not h:
            return f"No existe la habilidad '{nombre}'."
        for s in h.secciones:
            if titulo.lower() in s.titulo.lower():
                return s.texto
        return f"La habilidad {nombre} no tiene una sección '{titulo}'. Secciones: " + "; ".join(s.titulo for s in h.secciones)

    def leer_archivo(self, nombre: str, ruta: str, maximo: int = 8000) -> str:
        h = self.habilidades.get(nombre)
        if not h:
            return f"No existe la habilidad '{nombre}'."
        destino = (h.carpeta / ruta).resolve()
        if not str(destino).startswith(str(h.carpeta.resolve())) or not destino.is_file():
            return f"No existe '{ruta}' dentro de la habilidad {nombre}. Archivos: " + ", ".join(h.archivos())
        texto = destino.read_text(encoding="utf-8", errors="replace")
        return texto if len(texto) <= maximo else texto[:maximo] + f"\n[… {len(texto) - maximo} caracteres más]"
