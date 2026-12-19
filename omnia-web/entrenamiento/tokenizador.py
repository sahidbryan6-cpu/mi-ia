"""Tokenizador BPE a nivel de bytes, entrenado desde cero.

Uso:
    python tokenizador.py entrenar --corpus datos/*.txt --vocab 16384 --salida modelos/tokenizador.json
    python tokenizador.py probar --tokenizador modelos/tokenizador.json --texto "Hola, ¿cómo estás?"
"""
from __future__ import annotations

import argparse
import glob
import heapq
import json
import re
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Tuple

ESPECIALES = [
    "<|relleno|>",
    "<|inicio|>",
    "<|fin|>",
    "<|sistema|>",
    "<|usuario|>",
    "<|asistente|>",
    "<|herramienta|>",
    "<|dato|>",
    "<|fin_dato|>",
    "<|llamada|>",
    "<|fin_llamada|>",
]

# Letras (incluye acentos), números de hasta 3 dígitos, signos (incluido el guion bajo) y espacios.
PATRON = re.compile(
    r"""'(?:[sdmt]|ll|ve|re)| ?[^\W\d_]+| ?\d{1,3}| ?(?:[^\s\w]|_)+|\s+(?!\S)|\s+""",
    re.UNICODE,
)


def pretokenizar(texto: str) -> List[str]:
    return PATRON.findall(texto)


def a_bytes(fragmento: str) -> Tuple[int, ...]:
    return tuple(fragmento.encode("utf-8"))


def contar_palabras(archivos: Iterable[str], limite_bytes: int) -> Counter:
    conteo: Counter = Counter()
    leidos = 0
    for ruta in archivos:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            for linea in f:
                leidos += len(linea.encode("utf-8"))
                for frag in pretokenizar(linea):
                    conteo[a_bytes(frag)] += 1
                if leidos >= limite_bytes:
                    return conteo
    return conteo


def entrenar(conteo: Counter, tam_vocab: int) -> List[Tuple[int, int]]:
    """Devuelve la lista ordenada de fusiones (a, b) -> nuevo id."""
    base = 256 + len(ESPECIALES)
    n_fusiones = tam_vocab - base
    if n_fusiones <= 0:
        raise ValueError("El vocabulario debe ser mayor que 256 + especiales")

    palabras: List[List[int]] = [list(p) for p in conteo]
    frecuencias: List[int] = [conteo[p] for p in conteo]

    pares: Dict[Tuple[int, int], int] = defaultdict(int)
    donde: Dict[Tuple[int, int], set] = defaultdict(set)
    for i, palabra in enumerate(palabras):
        for a, b in zip(palabra, palabra[1:]):
            pares[(a, b)] += frecuencias[i]
            donde[(a, b)].add(i)

    monticulo = [(-c, par) for par, c in pares.items()]
    heapq.heapify(monticulo)
    fusiones: List[Tuple[int, int]] = []
    siguiente = base

    while len(fusiones) < n_fusiones and monticulo:
        negc, par = heapq.heappop(monticulo)
        actual = pares.get(par, 0)
        if actual <= 0:
            continue
        if -negc != actual:
            heapq.heappush(monticulo, (-actual, par))
            continue
        nuevo = siguiente
        siguiente += 1
        fusiones.append(par)
        afectadas = list(donde.pop(par, ()))
        pares.pop(par, None)
        for i in afectadas:
            palabra = palabras[i]
            f = frecuencias[i]
            for a, b in zip(palabra, palabra[1:]):
                if (a, b) in pares:
                    pares[(a, b)] -= f
                    donde[(a, b)].discard(i)
            j = 0
            nueva: List[int] = []
            while j < len(palabra):
                if j < len(palabra) - 1 and (palabra[j], palabra[j + 1]) == par:
                    nueva.append(nuevo)
                    j += 2
                else:
                    nueva.append(palabra[j])
                    j += 1
            palabras[i] = nueva
            for a, b in zip(nueva, nueva[1:]):
                pares[(a, b)] = pares.get((a, b), 0) + f
                donde[(a, b)].add(i)
                heapq.heappush(monticulo, (-pares[(a, b)], (a, b)))
    return fusiones


class Tokenizador:
    def __init__(self, fusiones: List[Tuple[int, int]]):
        self.base = 256 + len(ESPECIALES)
        self.fusiones = fusiones
        self.rango = {tuple(p): i for i, p in enumerate(fusiones)}
        self.especial_a_id = {t: 256 + i for i, t in enumerate(ESPECIALES)}
        self.id_a_especial = {v: k for k, v in self.especial_a_id.items()}
        self.vocab: Dict[int, bytes] = {i: bytes([i]) for i in range(256)}
        for i, (a, b) in enumerate(fusiones):
            self.vocab[self.base + i] = self.vocab[a] + self.vocab[b]
        self.cache: Dict[str, List[int]] = {}

    def _codificar_fragmento(self, frag: str) -> List[int]:
        if frag in self.cache:
            return self.cache[frag]
        ids = list(frag.encode("utf-8"))
        while len(ids) >= 2:
            mejor = None
            mejor_rango = None
            for k in range(len(ids) - 1):
                r = self.rango.get((ids[k], ids[k + 1]))
                if r is not None and (mejor_rango is None or r < mejor_rango):
                    mejor_rango = r
                    mejor = k
            if mejor is None:
                break
            nuevo = self.base + mejor_rango
            par = (ids[mejor], ids[mejor + 1])
            salida: List[int] = []
            k = 0
            while k < len(ids):
                if k < len(ids) - 1 and (ids[k], ids[k + 1]) == par:
                    salida.append(nuevo)
                    k += 2
                else:
                    salida.append(ids[k])
                    k += 1
            ids = salida
        if len(self.cache) < 100_000:
            self.cache[frag] = ids
        return ids

    def codificar(self, texto: str) -> List[int]:
        """Texto del usuario: los especiales NO se reconocen."""
        salida: List[int] = []
        for frag in pretokenizar(texto):
            salida.extend(self._codificar_fragmento(frag))
        return salida

    def especial(self, nombre: str) -> int:
        return self.especial_a_id[nombre]

    def decodificar(self, ids: List[int]) -> str:
        partes: List[bytes] = []
        for i in ids:
            if i in self.id_a_especial:
                continue
            partes.append(self.vocab[i])
        return b"".join(partes).decode("utf-8", errors="replace")

    def guardar(self, ruta: str, version: str = "1") -> None:
        datos = {
            "version": version,
            "tipo": "bpe-bytes",
            "especiales": ESPECIALES,
            "patron": PATRON.pattern,
            "fusiones": [list(p) for p in self.fusiones],
        }
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False)

    @classmethod
    def cargar(cls, ruta: str) -> "Tokenizador":
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        if datos["especiales"] != ESPECIALES:
            raise ValueError("Especiales distintos: tokenizador incompatible")
        return cls([tuple(p) for p in datos["fusiones"]])


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("entrenar")
    e.add_argument("--corpus", nargs="+", required=True)
    e.add_argument("--vocab", type=int, default=16384)
    e.add_argument("--limite-mb", type=int, default=2000)
    e.add_argument("--salida", required=True)
    t = sub.add_parser("probar")
    t.add_argument("--tokenizador", required=True)
    t.add_argument("--texto", required=True)
    a = p.parse_args()

    if a.cmd == "entrenar":
        archivos: List[str] = []
        for patron in a.corpus:
            archivos.extend(sorted(glob.glob(patron)))
        conteo = contar_palabras(archivos, a.limite_mb * 1_000_000)
        fusiones = entrenar(conteo, a.vocab)
        Tokenizador(fusiones).guardar(a.salida)
        print(f"Fusiones: {len(fusiones)} · guardado en {a.salida}")
    else:
        tok = Tokenizador.cargar(a.tokenizador)
        ids = tok.codificar(a.texto)
        print(ids)
        print(tok.decodificar(ids))


if __name__ == "__main__":
    main()
