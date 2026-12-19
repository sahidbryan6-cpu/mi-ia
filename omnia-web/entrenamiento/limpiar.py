"""Limpieza de un corpus de texto con licencia abierta.

    python limpiar.py --entrada crudo/*.txt --salida limpio/ --reporte reporte.json
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import unicodedata

CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
TELEFONO = re.compile(r"\+?\d[\d\s-]{8,}\d")
CURP = re.compile(r"\b[A-Z][AEIOUX][A-Z]{2}\d{6}[HM][A-Z]{5}[0-9A-Z]\d\b")
TARJETA = re.compile(r"\b(?:\d[ -]?){13,19}\b")
URL_LARGA = re.compile(r"https?://\S{120,}")
ESPACIOS = re.compile(r"[ \t]+")
LINEAS_VACIAS = re.compile(r"\n{3,}")


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFC", texto)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    texto = "".join(c for c in texto if c in "\n\t" or unicodedata.category(c)[0] != "C")
    texto = ESPACIOS.sub(" ", texto)
    return LINEAS_VACIAS.sub("\n\n", texto).strip()


def quitar_datos_personales(texto: str) -> tuple[str, int]:
    n = 0
    for patron, reemplazo in ((CORREO, "[correo]"), (TELEFONO, "[teléfono]"), (CURP, "[identificación]"), (TARJETA, "[número]"), (URL_LARGA, "[enlace]")):
        texto, k = patron.subn(reemplazo, texto)
        n += k
    return texto, n


def calidad(texto: str) -> dict:
    letras = sum(c.isalpha() for c in texto)
    total = max(1, len(texto))
    palabras = texto.split()
    lineas = [l for l in texto.split("\n") if l.strip()]
    repetidas = len(lineas) - len(set(lineas))
    return {
        "proporcion_letras": letras / total,
        "palabras": len(palabras),
        "longitud_media_palabra": sum(len(p) for p in palabras) / max(1, len(palabras)),
        "proporcion_lineas_repetidas": repetidas / max(1, len(lineas)),
    }


def aceptable(m: dict) -> bool:
    return (
        m["palabras"] >= 50
        and 0.6 <= m["proporcion_letras"] <= 0.95
        and 3 <= m["longitud_media_palabra"] <= 10
        and m["proporcion_lineas_repetidas"] <= 0.3
    )


def huellas_minhash(texto: str, n: int = 5, k: int = 64) -> list[int]:
    palabras = texto.lower().split()
    tejas = {" ".join(palabras[i : i + n]) for i in range(max(1, len(palabras) - n + 1))}
    firmas = []
    for semilla in range(k):
        minimo = min(int.from_bytes(hashlib.blake2b(f"{semilla}:{t}".encode(), digest_size=8).digest(), "little") for t in tejas)
        firmas.append(minimo)
    return firmas


def similitud(a: list[int], b: list[int]) -> float:
    return sum(x == y for x, y in zip(a, b)) / len(a)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", nargs="+", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--reporte", default="reporte_limpieza.json")
    ap.add_argument("--umbral", type=float, default=0.8)
    args = ap.parse_args()
    os.makedirs(args.salida, exist_ok=True)

    vistos_exactos: set[str] = set()
    cubetas: dict[tuple, list[list[int]]] = {}
    reporte = {"documentos": 0, "aceptados": 0, "duplicados_exactos": 0, "casi_duplicados": 0, "baja_calidad": 0, "datos_personales_quitados": 0}
    archivos = [r for patron in args.entrada for r in sorted(glob.glob(patron))]
    for ruta in archivos:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            documentos = f.read().split("\n\n\n")
        salida = []
        for doc in documentos:
            reporte["documentos"] += 1
            doc = normalizar(doc)
            doc, n = quitar_datos_personales(doc)
            reporte["datos_personales_quitados"] += n
            if not aceptable(calidad(doc)):
                reporte["baja_calidad"] += 1
                continue
            h = hashlib.sha256(doc.encode()).hexdigest()
            if h in vistos_exactos:
                reporte["duplicados_exactos"] += 1
                continue
            vistos_exactos.add(h)
            firmas = huellas_minhash(doc)
            banda = tuple(firmas[:8])
            candidatos = cubetas.setdefault(banda, [])
            if any(similitud(firmas, c) >= args.umbral for c in candidatos):
                reporte["casi_duplicados"] += 1
                continue
            candidatos.append(firmas)
            salida.append(doc)
            reporte["aceptados"] += 1
        nombre = os.path.join(args.salida, os.path.basename(ruta))
        with open(nombre, "w", encoding="utf-8") as f:
            f.write("\n\n\n".join(salida))
    with open(args.reporte, "w", encoding="utf-8") as f:
        json.dump(reporte, f, ensure_ascii=False, indent=2)
    print(json.dumps(reporte, ensure_ascii=False))


if __name__ == "__main__":
    main()
