"""Entrenamiento por sesiones. Pensado para cuadernos gratuitos con tiempo limitado:
guarda punto de control cada N pasos y antes de agotar el tiempo de la sesión.

Ejemplo:
    python entrenar.py --talla diminuto --datos datos_tok --salida puntos --pasos 20000 --minutos 540
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time

import torch

from datos import Cargador
from modelo import TALLAS, Omnia


def tasa(paso: int, maximo: float, calentamiento: int, total: int, minimo_frac: float = 0.1) -> float:
    if paso < calentamiento:
        return maximo * (paso + 1) / calentamiento
    progreso = min(1.0, (paso - calentamiento) / max(1, total - calentamiento))
    return maximo * (minimo_frac + (1 - minimo_frac) * 0.5 * (1 + math.cos(math.pi * progreso)))


# bfloat16 solo en GPU que lo soportan de verdad (Ampere o posterior). En una T4 gratuita
# se emula y va más lento que float32, así que ahí se entrena en float32.
BF16 = torch.cuda.is_available() and torch.cuda.get_device_capability()[0] >= 8


def guardar(ruta: str, modelo, opt, paso: int, cargador: Cargador, metricas: list) -> None:
    tmp = f"{ruta}.tmp"
    torch.save({
        "modelo": modelo.state_dict(),
        "opt": opt.state_dict(),
        "paso": paso,
        "cargador": cargador.estado(),
        "rng_torch": torch.get_rng_state(),
        "rng_cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
        "config": modelo.c.a_dict(),
        "metricas": metricas[-1000:],
    }, tmp)
    os.replace(tmp, ruta)


@torch.no_grad()
def evaluar(modelo, cargador_val, lotes: int = 20) -> float:
    modelo.eval()
    total = 0.0
    it = iter(cargador_val)
    for _ in range(lotes):
        x, y = next(it)
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=BF16):
            _, p = modelo(x, y)
        total += p.item()
    modelo.train()
    return total / lotes


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--talla", default="diminuto", choices=list(TALLAS))
    a.add_argument("--datos", required=True)
    a.add_argument("--validacion", default=None)
    a.add_argument("--salida", required=True)
    a.add_argument("--pasos", type=int, default=20000)
    a.add_argument("--lote", type=int, default=16)
    a.add_argument("--acumular", type=int, default=4)
    a.add_argument("--contexto", type=int, default=1024)
    a.add_argument("--lr", type=float, default=6e-4)
    a.add_argument("--calentamiento", type=int, default=500)
    a.add_argument("--guardar_cada", type=int, default=500)
    a.add_argument("--minutos", type=float, default=540)
    args = a.parse_args()

    torch.manual_seed(1234)
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    os.makedirs(args.salida, exist_ok=True)
    ruta_punto = f"{args.salida}/ultimo.pt"

    c = TALLAS[args.talla]
    modelo = Omnia(c).to(dispositivo)
    print(f"Parámetros: {modelo.contar_parametros() / 1e6:.1f} M")
    decaimiento = [p for n, p in modelo.named_parameters() if p.dim() >= 2]
    sin_decaimiento = [p for n, p in modelo.named_parameters() if p.dim() < 2]
    opt = torch.optim.AdamW(
        [{"params": decaimiento, "weight_decay": 0.1}, {"params": sin_decaimiento, "weight_decay": 0.0}],
        lr=args.lr, betas=(0.9, 0.95), eps=1e-8, fused=torch.cuda.is_available(),
    )
    cargador = Cargador(args.datos, args.lote, args.contexto, semilla=1, dispositivo=dispositivo)
    cargador_val = Cargador(args.validacion, args.lote, args.contexto, semilla=99, dispositivo=dispositivo) if args.validacion else None

    paso = 0
    metricas: list = []
    if os.path.exists(ruta_punto):
        p = torch.load(ruta_punto, map_location=dispositivo, weights_only=False)
        modelo.load_state_dict(p["modelo"])
        opt.load_state_dict(p["opt"])
        paso = p["paso"]
        cargador.restaurar(p["cargador"])
        torch.set_rng_state(p["rng_torch"])
        if p["rng_cuda"] is not None and torch.cuda.is_available():
            torch.cuda.set_rng_state_all(p["rng_cuda"])
        metricas = p.get("metricas", [])
        print(f"Reanudando en el paso {paso}")

    inicio = time.time()
    limite = args.minutos * 60 - 300
    it = iter(cargador)
    modelo.train()
    while paso < args.pasos:
        lr = tasa(paso, args.lr, args.calentamiento, args.pasos)
        for g in opt.param_groups:
            g["lr"] = lr
        opt.zero_grad(set_to_none=True)
        perdida_total = 0.0
        for _ in range(args.acumular):
            x, y = next(it)
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=BF16):
                _, perdida = modelo(x, y)
            (perdida / args.acumular).backward()
            perdida_total += perdida.item() / args.acumular
        norma = torch.nn.utils.clip_grad_norm_(modelo.parameters(), 1.0).item()
        if not math.isfinite(perdida_total) or not math.isfinite(norma):
            raise RuntimeError(f"Pérdida o gradiente no finito en el paso {paso}; revisar datos y tasa")
        opt.step()
        paso += 1
        if paso % 50 == 0:
            registro = {"paso": paso, "perdida": round(perdida_total, 4), "lr": lr, "norma": round(norma, 3)}
            metricas.append(registro)
            print(json.dumps(registro))
        if paso % args.guardar_cada == 0 or time.time() - inicio > limite:
            if cargador_val is not None:
                pv = evaluar(modelo, cargador_val)
                metricas.append({"paso": paso, "validacion": round(pv, 4)})
                print(f"Validación: {pv:.4f}")
            guardar(ruta_punto, modelo, opt, paso, cargador, metricas)
            if time.time() - inicio > limite:
                print("Tiempo de sesión casi agotado: punto de control guardado. Reanuda en la siguiente sesión.")
                return
    guardar(ruta_punto, modelo, opt, paso, cargador, metricas)
    print("Entrenamiento completo")


if __name__ == "__main__":
    main()
