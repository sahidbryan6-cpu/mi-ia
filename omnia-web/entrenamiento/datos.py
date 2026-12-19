"""Prepara datos tokenizados en archivos uint16/uint32 y los sirve por lotes."""
from __future__ import annotations

import glob
import json
import os
from typing import Iterator

import numpy as np
import torch

from tokenizador import Tokenizador


def preparar(archivos: list[str], tokenizador: str, salida: str, tam_fragmento: int = 50_000_000) -> None:
    tok = Tokenizador.cargar(tokenizador)
    os.makedirs(salida, exist_ok=True)
    tipo = np.uint16 if len(tok.vocab) < 65536 else np.uint32
    fin = tok.especial("<|fin|>")
    buffer: list[int] = []
    n = 0
    total = 0
    for ruta in archivos:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            documento = f.read()
        for doc in documento.split("\n\n\n"):
            if len(doc.strip()) < 50:
                continue
            buffer.extend(tok.codificar(doc))
            buffer.append(fin)
            if len(buffer) >= tam_fragmento:
                np.array(buffer[:tam_fragmento], dtype=tipo).tofile(f"{salida}/frag-{n:04d}.bin")
                total += tam_fragmento
                buffer = buffer[tam_fragmento:]
                n += 1
    if buffer:
        np.array(buffer, dtype=tipo).tofile(f"{salida}/frag-{n:04d}.bin")
        total += len(buffer)
    with open(f"{salida}/info.json", "w", encoding="utf-8") as f:
        json.dump({"tokens": total, "tipo": np.dtype(tipo).name, "fragmentos": n + 1}, f)
    print(f"{total:,} tokens en {n + 1} fragmentos")


class Cargador:
    def __init__(self, carpeta: str, lote: int, contexto: int, semilla: int = 0, dispositivo: str = "cuda"):
        with open(f"{carpeta}/info.json", encoding="utf-8") as f:
            info = json.load(f)
        self.tipo = np.dtype(info["tipo"])
        self.archivos = sorted(glob.glob(f"{carpeta}/frag-*.bin"))
        self.lote = lote
        self.contexto = contexto
        self.rng = np.random.default_rng(semilla)
        self.dispositivo = dispositivo
        self.mapas = [np.memmap(a, dtype=self.tipo, mode="r") for a in self.archivos]

    def estado(self) -> dict:
        return {"rng": self.rng.bit_generator.state}

    def restaurar(self, estado: dict) -> None:
        self.rng.bit_generator.state = estado["rng"]

    def __iter__(self) -> Iterator[tuple[torch.Tensor, torch.Tensor]]:
        while True:
            xs, ys = [], []
            for _ in range(self.lote):
                m = self.mapas[self.rng.integers(len(self.mapas))]
                i = int(self.rng.integers(0, len(m) - self.contexto - 1))
                trozo = torch.from_numpy(np.asarray(m[i : i + self.contexto + 1], dtype=np.int64))
                xs.append(trozo[:-1])
                ys.append(trozo[1:])
            x = torch.stack(xs).to(self.dispositivo, non_blocking=True)
            y = torch.stack(ys).to(self.dispositivo, non_blocking=True)
            yield x, y
