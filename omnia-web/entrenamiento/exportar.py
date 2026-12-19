"""Exporta un punto de control al formato web (Apéndice CC.1).

    python exportar.py --punto puntos/ultimo.pt --talla pequeno --salida ../omnia-web/modelos/pequeno --version omnia-pequeno-2026.12.1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os

import numpy as np
import torch

ALINEACION = 256
MAX_FRAGMENTO = 20 * 1024 * 1024 - 4096


def cuantizar_int8(w: np.ndarray, grupo: int) -> tuple[np.ndarray, np.ndarray]:
    n, k = w.shape
    if k % grupo != 0:
        raise ValueError(f"k={k} no es múltiplo del grupo {grupo}")
    g = w.reshape(n, k // grupo, grupo)
    maximo = np.abs(g).max(axis=2, keepdims=True)
    escala = np.where(maximo == 0, 1.0, maximo / 127.0).astype(np.float32)
    q = np.clip(np.round(g / escala), -127, 127).astype(np.int8)
    return q.reshape(n, k), escala.reshape(n, k // grupo)


def nombres_web(estado: dict, n_capas: int) -> list[tuple[str, str]]:
    pares = [("tok_emb", "tok_emb.weight"), ("norm_final", "norm_final.peso")]
    for i in range(n_capas):
        p = f"capas.{i}."
        pares += [
            (p + "norm_atn", p + "norm_atn.peso"),
            (p + "wq", p + "atn.wq.weight"),
            (p + "wk", p + "atn.wk.weight"),
            (p + "wv", p + "atn.wv.weight"),
            (p + "wo", p + "atn.wo.weight"),
            (p + "norm_ffn", p + "norm_ffn.peso"),
            (p + "w1", p + "ffn.w1.weight"),
            (p + "w2", p + "ffn.w2.weight"),
            (p + "w3", p + "ffn.w3.weight"),
        ]
    if "salida.weight" in estado:
        pares.append(("salida", "salida.weight"))
    return pares


class Escritor:
    def __init__(self, carpeta: str):
        self.carpeta = carpeta
        self.fragmentos: list[dict] = []
        self.actual = bytearray()
        self.desp_global = 0

    def _cerrar(self) -> None:
        if not self.actual:
            return
        nombre = f"w-{len(self.fragmentos):03d}.bin"
        with open(os.path.join(self.carpeta, nombre), "wb") as f:
            f.write(self.actual)
        self.fragmentos.append({"archivo": nombre, "bytes": len(self.actual), "sha256": hashlib.sha256(self.actual).hexdigest()})
        self.actual = bytearray()

    def escribir(self, datos: bytes) -> int:
        relleno = (-self.desp_global) % ALINEACION
        datos_alineados = b"\x00" * relleno + datos
        inicio = self.desp_global + relleno
        vista = memoryview(datos_alineados)
        while vista:
            libre = MAX_FRAGMENTO - len(self.actual)
            if libre <= 0:
                self._cerrar()
                continue
            trozo = vista[:libre]
            self.actual.extend(trozo)
            vista = vista[len(trozo):]
        self.desp_global += len(datos_alineados)
        return inicio

    def terminar(self) -> list[dict]:
        self._cerrar()
        return self.fragmentos


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--punto", required=True)
    a.add_argument("--salida", required=True)
    a.add_argument("--version", required=True)
    a.add_argument("--grupo", type=int, default=64)
    args = a.parse_args()

    p = torch.load(args.punto, map_location="cpu", weights_only=False)
    config = p["config"]
    estado = {k: v.float().numpy() for k, v in p["modelo"].items()}
    os.makedirs(args.salida, exist_ok=True)
    esc = Escritor(args.salida)
    tensores = []
    for nombre_web, nombre_pt in nombres_web(estado, config["n_capas"]):
        w = estado[nombre_pt]
        if w.ndim == 2:
            q, s = cuantizar_int8(w, args.grupo)
            desp = esc.escribir(q.tobytes(order="C"))
            desp_s = esc.escribir(s.astype("<f4").tobytes(order="C"))
            tensores.append({"nombre": nombre_web, "forma": list(w.shape), "tipo": "int8", "grupo": args.grupo,
                             "desp": desp, "bytes": q.nbytes, "desp_escala": desp_s, "bytes_escala": s.nbytes})
        else:
            datos = w.astype("<f4").tobytes()
            desp = esc.escribir(datos)
            tensores.append({"nombre": nombre_web, "forma": list(w.shape), "tipo": "f32", "desp": desp, "bytes": len(datos)})
    fragmentos = esc.terminar()
    cabecera = {"version": args.version, "formato": 1, "config": config, "tensores": tensores, "fragmentos": fragmentos}
    with open(os.path.join(args.salida, "cabecera.json"), "w", encoding="utf-8") as f:
        json.dump(cabecera, f, ensure_ascii=False, indent=1)
    total = sum(f["bytes"] for f in fragmentos)
    print(f"{len(fragmentos)} fragmentos, {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
