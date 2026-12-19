"""Paso 3: construye el índice BM25 del buscador a partir de los pasajes."""
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from mi_ia.buscador import COLUMNAS, columnas_y_frecuencias, hash_titulo, pesos_bm25  # noqa: E402

LOTE = 20_000


def procesar(lineas: list[bytes]):
    cols, tfs, n_por_pasaje, largos, tcols, n_tit = [], [], [], [], [], []
    for linea in lineas:
        p = json.loads(linea)
        c, tf = columnas_y_frecuencias(p["t"] + ". " + p["x"])
        cols.append(c)
        tfs.append(tf)
        n_por_pasaje.append(len(c))
        largos.append(tf.sum())
        tc, _ = columnas_y_frecuencias(p["t"])
        tcols.append(tc)
        n_tit.append(len(tc))
    vacio = np.zeros(0, np.int32)
    return (
        np.concatenate(cols) if cols else vacio,
        np.concatenate(tfs) if tfs else vacio.astype(np.float32),
        np.array(n_por_pasaje, np.int32),
        np.array(largos, np.float32),
        np.concatenate(tcols) if tcols else vacio,
        np.array(n_tit, np.int32),
    )


def leer_lotes(offsets: list, titulos_nuevos: list):
    """Lee pasajes.jsonl en lotes, guardando el offset de cada línea y dónde empieza cada artículo."""
    anterior = None
    with open(config.PASAJES, "rb") as f:
        lote = []
        pos = 0
        for linea in f:
            offsets.append(pos)
            pos += len(linea)
            titulo = json.loads(linea)["t"]
            if titulo != anterior:
                titulos_nuevos.append((hash_titulo(titulo), len(offsets) - 1))
                anterior = titulo
            lote.append(linea)
            if len(lote) == LOTE:
                yield lote
                lote = []
        if lote:
            yield lote


def main():
    if not config.PASAJES.exists():
        sys.exit("Primero ejecuta scripts/preparar.py")
    config.INDICE_DIR.mkdir(parents=True, exist_ok=True)
    inicio = time.time()
    offsets, titulos_nuevos = [], []
    partes = []
    with Pool(8) as pool:
        for i, r in enumerate(pool.imap(procesar, leer_lotes(offsets, titulos_nuevos), chunksize=1)):
            partes.append(r)
            if i % 20 == 0:
                print(f"  {len(offsets):,} pasajes leídos ({time.time() - inicio:.0f} s)", flush=True)

    cols = np.concatenate([p[0] for p in partes])
    tfs = np.concatenate([p[1] for p in partes])
    n_por = np.concatenate([p[2] for p in partes])
    largos = np.concatenate([p[3] for p in partes])
    tcols = np.concatenate([p[4] for p in partes])
    n_tit = np.concatenate([p[5] for p in partes])
    del partes
    n = len(n_por)
    filas = np.repeat(np.arange(n, dtype=np.int32), n_por)
    print(f"  Calculando pesos BM25 de {len(cols):,} entradas…", flush=True)
    matriz, idf = pesos_bm25(filas, cols, tfs, largos, n)
    del filas, tfs
    sparse.save_npz(config.INDICE_DIR / "bm25.npz", matriz, compressed=False)
    del matriz

    tfilas = np.repeat(np.arange(n, dtype=np.int32), n_tit)
    titulos = sparse.csc_matrix((np.ones(len(tcols), np.float32), (tfilas, tcols)), shape=(n, COLUMNAS))
    sparse.save_npz(config.INDICE_DIR / "titulos.npz", titulos, compressed=False)

    hashes = np.array([h for h, _ in titulos_nuevos], np.uint32)
    ids = np.array([i for _, i in titulos_nuevos], np.int64)
    orden = np.argsort(hashes, kind="stable")
    np.save(config.INDICE_DIR / "hash_titulos.npy", hashes[orden])
    np.save(config.INDICE_DIR / "id_titulos.npy", ids[orden])
    np.save(config.INDICE_DIR / "n_terms_titulo.npy", n_tit.astype(np.float32))
    np.save(config.INDICE_DIR / "idf.npy", idf)
    np.save(config.INDICE_DIR / "offsets.npy", np.array(offsets, np.int64))
    print(f"Índice listo: {n:,} pasajes, {len(hashes):,} artículos, {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
