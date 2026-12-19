"""Paso 2: convierte la Wikipedia descargada en pasajes (buscador) y texto limpio (cerebro GPT)."""
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from mi_ia.corpus import MIN_PALABRAS_ARTICULO, es_desambiguacion, parrafos, pasajes  # noqa: E402


def procesar_parte(args):
    ruta, bytes_gpt = args
    salida_p = ruta.with_suffix(".pasajes.jsonl")
    salida_g = ruta.with_suffix(".gpt.txt")
    n_art = n_pas = escritos_gpt = 0
    with open(salida_p, "w", encoding="utf-8") as fp, open(salida_g, "w", encoding="utf-8") as fg:
        archivo = pq.ParquetFile(ruta)
        for lote in archivo.iter_batches(batch_size=2000, columns=["url", "title", "text"]):
            for url, titulo, texto in zip(*(lote.column(c).to_pylist() for c in ("url", "title", "text"))):
                if not texto or es_desambiguacion(texto) or len(texto.split()) < MIN_PALABRAS_ARTICULO:
                    continue
                pars = parrafos(texto)
                if not pars:
                    continue
                n_art += 1
                for trozo in pasajes(pars, config.PALABRAS_POR_PASAJE, config.PASAJES_POR_ARTICULO):
                    fp.write(json.dumps({"t": titulo, "x": trozo, "u": url}, ensure_ascii=False) + "\n")
                    n_pas += 1
                if escritos_gpt < bytes_gpt:
                    bloque = "\n".join(pars[:6]) + "\n\n"
                    fg.write(bloque)
                    escritos_gpt += len(bloque.encode())
    return ruta.name, n_art, n_pas


def unir(partes, sufijo, destino):
    with open(destino, "wb") as out:
        for p in partes:
            parcial = p.with_suffix(sufijo)
            with open(parcial, "rb") as f:
                while bloque := f.read(1 << 24):
                    out.write(bloque)
            parcial.unlink()


def main():
    partes = sorted(config.WIKI_DIR.glob("parte-*.parquet"))
    if not partes:
        sys.exit("Primero ejecuta scripts/descargar.py")
    bytes_gpt = config.MB_TEXTO_GPT * 1_000_000 // len(partes)
    inicio = time.time()
    with Pool(min(len(partes), 8)) as pool:
        for nombre, n_art, n_pas in pool.imap_unordered(procesar_parte, [(p, bytes_gpt) for p in partes]):
            print(f"  {nombre}: {n_art:,} artículos, {n_pas:,} pasajes ({time.time() - inicio:.0f} s)", flush=True)
    unir(partes, ".pasajes.jsonl", config.PASAJES)
    unir(partes, ".gpt.txt", config.TEXTO_GPT)
    print(f"Listo: {config.PASAJES} y {config.TEXTO_GPT} en {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
