"""Leer el contexto de un proyecto completo antes de actuar.

Construye un índice del proyecto: árbol de archivos, tipo de proyecto, archivos clave, reglas del
usuario (REGLAS.md, CLAUDE.md, README), símbolos (funciones y clases) y un buscador BM25 por
fragmentos. Así el modelo, que tiene poco contexto, recibe solo lo relevante para la tarea.
"""
from __future__ import annotations

import ast
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..herramientas.archivos import IGNORAR, es_binario, leer_texto

LENGUAJES = {".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".ts": "typescript",
             ".tsx": "typescript", ".jsx": "javascript", ".html": "html", ".css": "css", ".json": "json", ".md": "markdown",
             ".sql": "sql", ".ps1": "powershell", ".sh": "bash", ".java": "java", ".c": "c", ".cpp": "cpp", ".cs": "csharp",
             ".go": "go", ".rs": "rust", ".php": "php", ".txt": "texto", ".csv": "csv", ".yml": "yaml", ".yaml": "yaml",
             ".toml": "toml", ".ipynb": "notebook"}
CLAVE = ["REGLAS.md", "CLAUDE.md", "AGENTS.md", "README.md", "README.txt", "package.json", "requirements.txt",
         "pyproject.toml", "setup.py", ".env.example", "index.html", "manifest.json", "tsconfig.json", "vite.config.js",
         "next.config.js", "servir.py", "main.py", "app.py", "cerebro.py"]
REGLAS = ["REGLAS.md", "CLAUDE.md", "AGENTS.md"]


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def fichas(texto: str) -> list[str]:
    """Palabras para buscar: separa camelCase y snake_case y quita acentos."""
    t = re.sub(r"([a-z])([A-Z])", r"\1 \2", texto)
    return [w for w in re.findall(r"[a-z0-9ñ]+", normalizar(t).replace("_", " ")) if len(w) > 1]


@dataclass
class Fragmento:
    archivo: str
    inicio: int
    fin: int
    texto: str
    fichas: list[str] = field(default_factory=list)


@dataclass
class IndiceProyecto:
    raiz: Path
    max_archivos: int = 3000
    max_bytes: int = 300_000
    lineas_por_fragmento: int = 40
    archivos: list[dict] = field(default_factory=list)
    fragmentos: list[Fragmento] = field(default_factory=list)
    simbolos: list[dict] = field(default_factory=list)
    reglas: str = ""
    tipo: str = "desconocido"
    _df: Counter = field(default_factory=Counter)
    _largo_medio: float = 1.0

    def construir(self) -> "IndiceProyecto":
        self.raiz = Path(self.raiz).resolve()
        for p in sorted(self.raiz.rglob("*")):
            rel = p.relative_to(self.raiz)
            if IGNORAR & set(rel.parts) or not p.is_file():
                continue
            if len(self.archivos) >= self.max_archivos:
                break
            tam = p.stat().st_size
            leng = LENGUAJES.get(p.suffix.lower(), "otro")
            info = {"ruta": rel.as_posix(), "bytes": tam, "lenguaje": leng, "lineas": 0}
            self.archivos.append(info)
            if tam > self.max_bytes or leng in ("otro", "notebook") or es_binario(p):
                continue
            texto, _, _ = leer_texto(p)
            lineas = texto.split("\n")
            info["lineas"] = len(lineas)
            for i in range(0, len(lineas), self.lineas_por_fragmento):
                trozo = "\n".join(lineas[i:i + self.lineas_por_fragmento])
                f = Fragmento(rel.as_posix(), i + 1, min(len(lineas), i + self.lineas_por_fragmento), trozo,
                              fichas(rel.as_posix() + " " + trozo))
                self.fragmentos.append(f)
            self.simbolos += extraer_simbolos(rel.as_posix(), texto, leng)
            if p.name in REGLAS and p.parent == self.raiz:
                self.reglas += f"\n## {p.name}\n{texto[:6000]}"
        self.tipo = detectar_tipo([a["ruta"] for a in self.archivos])
        for f in self.fragmentos:
            self._df.update(set(f.fichas))
        self._largo_medio = sum(len(f.fichas) for f in self.fragmentos) / max(1, len(self.fragmentos))
        return self

    def buscar(self, consulta: str, k: int = 8) -> list[tuple[float, Fragmento]]:
        """BM25 (k1=1.5, b=0.75) sobre fragmentos de ~40 líneas."""
        q = fichas(consulta)
        n = max(1, len(self.fragmentos))
        puntajes = []
        for f in self.fragmentos:
            tf = Counter(f.fichas)
            s = 0.0
            for w in q:
                if w not in tf:
                    continue
                idf = math.log(1 + (n - self._df[w] + 0.5) / (self._df[w] + 0.5))
                s += idf * tf[w] * 2.5 / (tf[w] + 1.5 * (0.25 + 0.75 * len(f.fichas) / self._largo_medio))
            if s > 0:
                puntajes.append((s, f))
        return sorted(puntajes, key=lambda x: -x[0])[:k]

    def arbol(self, profundidad: int = 3, maximo: int = 120) -> str:
        lineas, vistos = [], set()
        for a in self.archivos:
            partes = a["ruta"].split("/")
            for d in range(1, min(len(partes), profundidad) + 1):
                clave = "/".join(partes[:d])
                if clave in vistos:
                    continue
                vistos.add(clave)
                es_archivo = d == len(partes)
                lineas.append("  " * (d - 1) + partes[d - 1] + ("" if es_archivo else "/"))
                if len(lineas) >= maximo:
                    return "\n".join(lineas) + f"\n… ({len(self.archivos)} archivos en total)"
        return "\n".join(lineas)

    def archivos_clave(self) -> list[str]:
        rutas = {a["ruta"] for a in self.archivos}
        return [c for c in CLAVE if c in rutas]

    def comandos_de_prueba(self) -> list[str]:
        rutas = [a["ruta"] for a in self.archivos]
        cmds = []
        if any(re.search(r"(^|/)(test_[^/]+|[^/]+_test)\.py$", r) for r in rutas):
            cmds.append("python -m pytest -q")
        pj = self.raiz / "package.json"
        if pj.exists():
            try:
                scripts = json.loads(pj.read_text(encoding="utf-8")).get("scripts", {})
                if "test" in scripts and "no test specified" not in scripts["test"]:
                    cmds.append("npm test")
            except json.JSONDecodeError:
                pass
        if not any(c == "npm test" for c in cmds) and any(re.search(r"\.test\.m?js$", r) for r in rutas):
            cmds.append("node --test")
        return cmds

    def resumen(self, maximo: int = 6000) -> str:
        partes = [f"Proyecto: {self.raiz.name} · tipo {self.tipo} · {len(self.archivos)} archivos",
                  "Archivos clave: " + (", ".join(self.archivos_clave()) or "ninguno"),
                  "Pruebas: " + (", ".join(self.comandos_de_prueba()) or "no encontré pruebas"),
                  "Árbol:\n" + self.arbol()]
        if self.simbolos:
            por_archivo: dict[str, list[str]] = {}
            for s in self.simbolos:
                por_archivo.setdefault(s["archivo"], []).append(s["nombre"])
            partes.append("Símbolos:\n" + "\n".join(f"  {a}: {', '.join(n[:12])}" for a, n in list(por_archivo.items())[:40]))
        texto = "\n".join(partes)
        return texto[:maximo]

    def contexto_para(self, tarea: str, presupuesto: int = 12000) -> str:
        partes = []
        if self.reglas:
            partes.append("REGLAS DEL USUARIO (obligatorias):" + self.reglas[:3000])
        partes.append(self.resumen(4000))
        usado = sum(len(p) for p in partes)
        for puntaje, f in self.buscar(tarea, k=12):
            bloque = f"\n--- {f.archivo} (líneas {f.inicio}-{f.fin}) ---\n{f.texto}"
            if usado + len(bloque) > presupuesto:
                break
            partes.append(bloque)
            usado += len(bloque)
        return "\n".join(partes)


def detectar_tipo(rutas: list[str]) -> str:
    nombres = {r.split("/")[-1] for r in rutas}
    tipos = []
    if "package.json" in nombres:
        tipos.append("node")
    if nombres & {"requirements.txt", "pyproject.toml", "setup.py"} or any(r.endswith(".py") for r in rutas):
        tipos.append("python")
    if "index.html" in nombres:
        tipos.append("web")
    return "+".join(tipos) if tipos else "otro"


def extraer_simbolos(ruta: str, texto: str, lenguaje: str) -> list[dict]:
    salida = []
    if lenguaje == "python":
        try:
            arbol = ast.parse(texto)
        except SyntaxError:
            return [{"archivo": ruta, "nombre": "(error de sintaxis)", "linea": 0, "tipo": "error"}]
        for nodo in ast.walk(arbol):
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                salida.append({"archivo": ruta, "nombre": nodo.name, "linea": nodo.lineno,
                               "tipo": "clase" if isinstance(nodo, ast.ClassDef) else "función"})
    elif lenguaje in ("javascript", "typescript"):
        patron = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(function\*?|class|const|let)\s+([A-Za-z_$][\w$]*)", re.M)
        for m in patron.finditer(texto):
            if m.group(1) in ("const", "let") and not re.match(r"\s*=\s*(async\s*)?(\(|function|[A-Za-z_$][\w$]*\s*=>)",
                                                                  texto[m.end():m.end() + 40]):
                continue
            salida.append({"archivo": ruta, "nombre": m.group(2), "linea": texto[:m.start()].count("\n") + 1,
                           "tipo": "clase" if m.group(1) == "class" else "función"})
    return salida
