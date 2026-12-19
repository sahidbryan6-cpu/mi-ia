"""Búsqueda por significado en tus archivos: la base de la memoria de Mi IA.

Cómo funciona:
1. Cada archivo se parte en trozos de ~900 caracteres (por párrafos, con un poco de solape).
2. Cada trozo se convierte en un vector con un modelo de embeddings de Ollama (qwen3-embedding:0.6b).
3. Al buscar, la pregunta también se convierte en vector y se comparan (similitud coseno).
4. Además se busca por palabras (BM25), porque los embeddings a veces fallan con nombres propios o códigos.
   Las dos listas se combinan (fusión por posición, RRF).

Todo se guarda en un archivo SQLite local. Antes de guardar, se tapan contraseñas, tarjetas, CURP, RFC y
claves: la memoria nunca debe tenerlos. Reindexar es incremental: solo se procesan los archivos que cambiaron.
"""
from __future__ import annotations

import array
import hashlib
import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from ..nucleo.privacidad import PROHIBIDOS_EN_MEMORIA, censurar

EXTENSIONES = {".md", ".txt", ".py", ".js", ".mjs", ".ts", ".html", ".css", ".json", ".csv", ".yml", ".yaml", ".ini", ".sql", ".docx"}
IGNORAR = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".mi_ia"}
_PALABRA = re.compile(r"\w+", re.UNICODE)


def trocear(texto: str, tamano: int = 900, solape: int = 150) -> list[str]:
    parrafos = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]
    trozos, actual = [], ""
    for p in parrafos:
        while len(p) > tamano:   # un párrafo gigante se parte en pedazos
            if actual:
                trozos.append(actual)
                actual = ""
            trozos.append(p[:tamano])
            p = p[tamano - solape:]
        if len(actual) + len(p) + 2 > tamano and actual:
            trozos.append(actual)
            actual = actual[-solape:] + "\n\n" + p if solape else p
        else:
            actual = (actual + "\n\n" + p) if actual else p
    if actual:
        trozos.append(actual)
    return trozos


def _palabras(texto: str) -> list[str]:
    return [w for w in _PALABRA.findall(texto.lower()) if len(w) > 1]


def _coseno(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return num / (na * nb) if na and nb else 0.0


def leer_texto(ruta: Path) -> str:
    if ruta.suffix.lower() == ".docx":
        from ..oficina.verificar import texto_docx
        return texto_docx(ruta)
    return ruta.read_text(encoding="utf-8", errors="replace")


@dataclass
class Encontrado:
    fuente: str
    texto: str
    puntaje: float
    trozo: int = 0

    def cita(self) -> str:
        return f"{self.fuente}#{self.trozo}"


class AlmacenVectores:
    def __init__(self, archivo: str | Path, embeber: Callable[[list[str]], list[list[float]]] | None = None):
        self.archivo = Path(archivo)
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self.embeber = embeber
        self.db = sqlite3.connect(str(self.archivo))
        self.db.execute("CREATE TABLE IF NOT EXISTS trozos (fuente TEXT, n INTEGER, texto TEXT, vector BLOB, PRIMARY KEY (fuente, n))")
        self.db.execute("CREATE TABLE IF NOT EXISTS fuentes (fuente TEXT PRIMARY KEY, huella TEXT, mtime REAL)")
        self.db.commit()

    def cerrar(self) -> None:
        self.db.close()

    # ------------------------------------------------------------------ escribir
    def agregar(self, fuente: str, texto: str, huella: str = "", mtime: float = 0.0) -> int:
        texto = censurar(texto, PROHIBIDOS_EN_MEMORIA)
        trozos = trocear(texto)
        vectores = self.embeber(trozos) if (self.embeber and trozos) else [[] for _ in trozos]
        self.db.execute("DELETE FROM trozos WHERE fuente = ?", (fuente,))
        for i, (t, v) in enumerate(zip(trozos, vectores)):
            self.db.execute("INSERT INTO trozos VALUES (?, ?, ?, ?)", (fuente, i, t, array.array("f", v).tobytes()))
        self.db.execute("INSERT OR REPLACE INTO fuentes VALUES (?, ?, ?)", (fuente, huella or hashlib.sha256(texto.encode()).hexdigest(), mtime))
        self.db.commit()
        return len(trozos)

    def borrar(self, fuente: str) -> None:
        self.db.execute("DELETE FROM trozos WHERE fuente = ?", (fuente,))
        self.db.execute("DELETE FROM fuentes WHERE fuente = ?", (fuente,))
        self.db.commit()

    def fuentes(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT fuente FROM fuentes ORDER BY fuente")]

    def indexar_carpeta(self, carpeta: str | Path, extensiones: Iterable[str] = EXTENSIONES, max_kb: int = 800) -> dict:
        carpeta = Path(carpeta)
        ext = {e.lower() for e in extensiones}
        conteo = {"nuevos": 0, "actualizados": 0, "sin_cambio": 0, "borrados": 0, "omitidos": 0}
        vistos = set()
        for ruta in sorted(carpeta.rglob("*")):
            if not ruta.is_file() or any(p in IGNORAR for p in ruta.relative_to(carpeta).parts) or ruta.suffix.lower() not in ext:
                continue
            if ruta.stat().st_size > max_kb * 1024:
                conteo["omitidos"] += 1
                continue
            fuente = str(ruta.resolve())
            vistos.add(fuente)
            fila = self.db.execute("SELECT huella, mtime FROM fuentes WHERE fuente = ?", (fuente,)).fetchone()
            mtime = ruta.stat().st_mtime
            if fila and abs(fila[1] - mtime) < 1e-6:
                conteo["sin_cambio"] += 1
                continue
            try:
                texto = leer_texto(ruta)
            except Exception:
                conteo["omitidos"] += 1
                continue
            huella = hashlib.sha256(texto.encode("utf-8", "replace")).hexdigest()
            if fila and fila[0] == huella:
                self.db.execute("UPDATE fuentes SET mtime = ? WHERE fuente = ?", (mtime, fuente))
                conteo["sin_cambio"] += 1
                continue
            self.agregar(fuente, texto, huella, mtime)
            conteo["actualizados" if fila else "nuevos"] += 1
        prefijo = str(carpeta.resolve())
        for f in self.fuentes():
            if f.startswith(prefijo) and f not in vistos:
                self.borrar(f)
                conteo["borrados"] += 1
        self.db.commit()
        return conteo

    # ------------------------------------------------------------------ buscar
    def _bm25(self, consulta: str, filas: list[tuple], k1: float = 1.5, b: float = 0.75) -> list[float]:
        q = set(_palabras(consulta))
        docs = [_palabras(f[2]) for f in filas]
        n = len(docs) or 1
        promedio = sum(len(d) for d in docs) / n or 1
        df = {w: sum(1 for d in docs if w in d) for w in q}
        puntajes = []
        for d in docs:
            s = 0.0
            for w in q:
                tf = d.count(w)
                if tf:
                    idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                    s += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(d) / promedio))
            puntajes.append(s)
        return puntajes

    def buscar(self, consulta: str, k: int = 5, prefijo: str = "") -> list[Encontrado]:
        filas = list(self.db.execute("SELECT fuente, n, texto, vector FROM trozos WHERE fuente LIKE ?", (prefijo + "%",)))
        if not filas:
            return []
        bm = self._bm25(consulta, filas)
        orden_bm = sorted(range(len(filas)), key=lambda i: -bm[i])
        listas = [[i for i in orden_bm if bm[i] > 0]]
        if self.embeber:
            qv = self.embeber([consulta])[0]
            sims = [_coseno(qv, array.array("f", f[3]).tolist()) if f[3] else 0.0 for f in filas]
            listas.append(sorted(range(len(filas)), key=lambda i: -sims[i]))
        rrf: dict[int, float] = {}
        for lista in listas:
            for pos, i in enumerate(lista):
                rrf[i] = rrf.get(i, 0.0) + 1.0 / (60 + pos)
        mejores = sorted(rrf, key=lambda i: -rrf[i])[:k]
        return [Encontrado(filas[i][0], filas[i][2], round(rrf[i], 5), filas[i][1]) for i in mejores]
