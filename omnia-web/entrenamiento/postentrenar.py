"""Ajuste supervisado con los ejemplos del Apéndice CT.
La pérdida solo cuenta los tokens del asistente.

    python postentrenar.py --punto puntos/ultimo.pt --ejemplos datos/sft/*.json --salida puntos_sft --epocas 2
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random

import torch

from modelo import Config, Omnia
from tokenizador import Tokenizador


def cargar_ejemplos(patrones: list[str]) -> list[dict]:
    ejemplos: list[dict] = []
    for patron in patrones:
        for ruta in sorted(glob.glob(patron)):
            with open(ruta, encoding="utf-8") as f:
                datos = json.load(f)
            ejemplos.extend(datos if isinstance(datos, list) else [datos])
    return ejemplos


def codificar_ejemplo(tok: Tokenizador, ejemplo: dict, sistema: str, maximo: int) -> tuple[list[int], list[int]] | None:
    ids: list[int] = [tok.especial("<|inicio|>")]
    mascara: list[int] = [0]

    def agregar(nuevos: list[int], aprender: bool) -> None:
        ids.extend(nuevos)
        mascara.extend([1 if aprender else 0] * len(nuevos))

    agregar([tok.especial("<|sistema|>"), *tok.codificar(sistema), tok.especial("<|fin|>")], False)
    for turno in ejemplo["turnos"]:
        rol = turno["rol"]
        if rol == "usuario":
            agregar([tok.especial("<|usuario|>"), *tok.codificar(turno["texto"]), tok.especial("<|fin|>")], False)
        elif rol == "herramienta":
            agregar([tok.especial("<|herramienta|>"), tok.especial("<|dato|>"), *tok.codificar(turno["texto"]),
                     tok.especial("<|fin_dato|>"), tok.especial("<|fin|>")], False)
        elif rol == "asistente":
            agregar([tok.especial("<|asistente|>")], False)
            texto = turno["texto"]
            partes: list[int] = []
            # Las llamadas se escriben con marcas especiales reales, no como texto.
            while "<|llamada|>" in texto:
                antes, resto = texto.split("<|llamada|>", 1)
                llamada, texto = resto.split("<|fin_llamada|>", 1)
                partes += tok.codificar(antes) + [tok.especial("<|llamada|>")] + tok.codificar(llamada) + [tok.especial("<|fin_llamada|>")]
            partes += tok.codificar(texto)
            agregar(partes + [tok.especial("<|fin|>")], True)
        else:
            raise ValueError(f"Rol desconocido: {rol}")
    if len(ids) > maximo:
        return None
    return ids, mascara


def lotes(datos: list[tuple[list[int], list[int]]], tam: int, relleno: int):
    random.shuffle(datos)
    for i in range(0, len(datos), tam):
        grupo = datos[i : i + tam]
        largo = max(len(x) for x, _ in grupo)
        x = torch.full((len(grupo), largo), relleno, dtype=torch.long)
        m = torch.zeros((len(grupo), largo), dtype=torch.long)
        for j, (ids, mas) in enumerate(grupo):
            x[j, : len(ids)] = torch.tensor(ids)
            m[j, : len(mas)] = torch.tensor(mas)
        yield x[:, :-1], x[:, 1:], m[:, 1:]


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--punto", required=True)
    a.add_argument("--tokenizador", default="modelos/tokenizador.json")
    a.add_argument("--ejemplos", nargs="+", required=True)
    a.add_argument("--sistema", default="prompts/00-nucleo.txt")
    a.add_argument("--salida", required=True)
    a.add_argument("--epocas", type=int, default=2)
    a.add_argument("--lote", type=int, default=8)
    a.add_argument("--lr", type=float, default=5e-5)
    args = a.parse_args()

    random.seed(5)
    torch.manual_seed(5)
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    tok = Tokenizador.cargar(args.tokenizador)
    with open(args.sistema, encoding="utf-8") as f:
        sistema = f.read()
    p = torch.load(args.punto, map_location=dispositivo, weights_only=False)
    c = Config(**p["config"])
    modelo = Omnia(c).to(dispositivo)
    modelo.load_state_dict(p["modelo"])

    ejemplos = cargar_ejemplos(args.ejemplos)
    codificados = [e for e in (codificar_ejemplo(tok, x, sistema, c.contexto) for x in ejemplos) if e]
    print(f"Ejemplos usables: {len(codificados)} de {len(ejemplos)}")
    validacion = codificados[: max(1, len(codificados) // 20)]
    entrenamiento = codificados[len(validacion):]

    opt = torch.optim.AdamW(modelo.parameters(), lr=args.lr, weight_decay=0.0)
    relleno = tok.especial("<|relleno|>")
    pasos_totales = args.epocas * math.ceil(len(entrenamiento) / args.lote)
    paso = 0
    for epoca in range(args.epocas):
        modelo.train()
        for x, y, m in lotes(list(entrenamiento), args.lote, relleno):
            lr = args.lr * 0.5 * (1 + math.cos(math.pi * paso / max(1, pasos_totales)))
            for g in opt.param_groups:
                g["lr"] = lr
            x, y, m = x.to(dispositivo), y.to(dispositivo), m.to(dispositivo)
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=torch.cuda.is_available()):
                _, perdida = modelo(x, y, mascara=m)
            opt.zero_grad(set_to_none=True)
            perdida.backward()
            torch.nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
            opt.step()
            paso += 1
            if paso % 20 == 0:
                print(json.dumps({"epoca": epoca, "paso": paso, "perdida": round(perdida.item(), 4)}))
        modelo.eval()
        with torch.no_grad():
            total = 0.0
            for x, y, m in lotes(list(validacion), args.lote, relleno):
                _, pv = modelo(x.to(dispositivo), y.to(dispositivo), mascara=m.to(dispositivo))
                total += pv.item()
        print(f"Época {epoca}: validación {total / max(1, math.ceil(len(validacion) / args.lote)):.4f}")
    os.makedirs(args.salida, exist_ok=True)
    torch.save({"modelo": modelo.state_dict(), "config": c.a_dict(), "paso": paso}, f"{args.salida}/ultimo.pt")
    print("Post-entrenamiento guardado")


if __name__ == "__main__":
    main()
