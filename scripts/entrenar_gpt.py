"""Paso 4: entrena el tokenizador BPE y luego el cerebro GPT desde cero.

Uso:  python scripts/entrenar_gpt.py --horas 3
Se puede detener (Ctrl+C) y reanudar: guarda el progreso cada pocos minutos.
"""
import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from mi_ia.bpe import BPE  # noqa: E402
from mi_ia.gpt import GPT  # noqa: E402

LOTE = config.GPT_LOTE
LR_MAX = 1e-3
LR_MIN = 1e-4
CALENTAMIENTO = 300
GUARDAR_CADA_S = 300
INFORMAR_CADA = 25


def preparar_tokenizador() -> BPE:
    if config.TOKENIZADOR.exists():
        return BPE.cargar(config.TOKENIZADOR)
    print("Entrenando el tokenizador BPE…", flush=True)
    with open(config.TEXTO_GPT, encoding="utf-8") as f:
        muestra = f.read(config.MB_TEXTO_BPE * 1_000_000)
    bpe = BPE.entrenar(muestra, config.VOCAB_BPE, informar=lambda i, n: print(f"  unión {i}/{n}", flush=True))
    bpe.guardar(config.TOKENIZADOR)
    return bpe


def preparar_tokens(bpe: BPE) -> np.ndarray:
    if config.TOKENS_GPT.exists():
        return np.load(config.TOKENS_GPT, mmap_mode="r")
    print("Convirtiendo el texto en tokens…", flush=True)
    ids: list[int] = []
    with open(config.TEXTO_GPT, encoding="utf-8") as f:
        for i, linea in enumerate(f):
            ids.extend(bpe.codificar(linea))
            if i % 100_000 == 0:
                print(f"  {len(ids):,} tokens", flush=True)
    arr = np.array(ids, dtype=np.uint16)
    np.save(config.TOKENS_GPT, arr)
    return arr


def lote(datos: np.ndarray, contexto: int, n: int):
    inicios = np.random.randint(0, len(datos) - contexto - 1, n)
    x = np.stack([datos[i : i + contexto] for i in inicios]).astype(np.int64)
    y = np.stack([datos[i + 1 : i + 1 + contexto] for i in inicios]).astype(np.int64)
    return torch.from_numpy(x), torch.from_numpy(y)


def tasa(paso: int, total: int) -> float:
    if paso < CALENTAMIENTO:
        return LR_MAX * (paso + 1) / CALENTAMIENTO
    avance = min(1.0, (paso - CALENTAMIENTO) / max(1, total - CALENTAMIENTO))
    return LR_MIN + 0.5 * (LR_MAX - LR_MIN) * (1 + math.cos(math.pi * avance))


@torch.no_grad()
def evaluar(modelo, val, contexto) -> float:
    modelo.eval()
    perdidas = [modelo(*lote(val, contexto, LOTE))[1].item() for _ in range(10)]
    modelo.train()
    return float(np.mean(perdidas))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--horas", type=float, default=3.0, help="tiempo de entrenamiento")
    ap.add_argument("--pasos", type=int, default=0, help="o un número fijo de pasos")
    args = ap.parse_args()
    torch.manual_seed(0)
    torch.set_num_threads(config.GPT_HILOS)

    bpe = preparar_tokenizador()
    datos = preparar_tokens(bpe)
    corte = int(len(datos) * 0.99)
    entreno, val = datos[:corte], datos[corte:]
    print(f"Tokens: {len(datos):,} · vocabulario: {bpe.tamaño}", flush=True)

    cfg = config.GPT
    modelo = GPT(bpe.tamaño, cfg["capas"], cfg["cabezas"], cfg["dim"], cfg["contexto"], cfg["dropout"])
    opt = torch.optim.AdamW(modelo.parameters(), lr=LR_MAX, betas=(0.9, 0.95), weight_decay=0.1)
    paso, segundos_previos = 0, 0.0
    if config.MODELO_GPT.exists():
        ck = torch.load(config.MODELO_GPT, map_location="cpu")
        modelo.load_state_dict(ck["modelo"])
        opt.load_state_dict(ck["opt"])
        paso, segundos_previos = ck["paso"], ck.get("segundos", 0.0)
        print(f"Reanudando desde el paso {paso}", flush=True)
    print(f"Parámetros: {modelo.parametros() / 1e6:.1f} millones", flush=True)

    limite_s = args.horas * 3600
    total_estimado = args.pasos or 10**9
    inicio = time.time()
    ultimo_guardado = inicio
    tokens_vistos = 0

    def guardar():
        torch.save({"modelo": modelo.state_dict(), "opt": opt.state_dict(), "paso": paso,
                    "segundos": segundos_previos + time.time() - inicio, "config": cfg, "vocab": bpe.tamaño},
                   config.MODELO_GPT)

    modelo.train()
    try:
        while True:
            transcurrido = time.time() - inicio
            if (args.pasos and paso >= args.pasos) or (not args.pasos and segundos_previos + transcurrido >= limite_s):
                break
            if not args.pasos:  # estima el total de pasos según la velocidad real
                vel = paso / max(segundos_previos + transcurrido, 1)
                total_estimado = max(paso + 1, int(vel * limite_s)) if paso > 50 else 10**6
            for g in opt.param_groups:
                g["lr"] = tasa(paso, total_estimado)
            x, y = lote(entreno, cfg["contexto"], LOTE)
            _, perdida = modelo(x, y)
            opt.zero_grad(set_to_none=True)
            perdida.backward()
            torch.nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
            opt.step()
            paso += 1
            tokens_vistos += x.numel()
            if paso % INFORMAR_CADA == 0:
                vel = tokens_vistos / (time.time() - inicio)
                print(f"paso {paso} · pérdida {perdida.item():.3f} · {vel:,.0f} tokens/s · "
                      f"{(segundos_previos + time.time() - inicio) / 60:.0f} min", flush=True)
            if time.time() - ultimo_guardado > GUARDAR_CADA_S:
                print(f"  validación: {evaluar(modelo, val, cfg['contexto']):.3f} · guardado", flush=True)
                guardar()
                ultimo_guardado = time.time()
    except KeyboardInterrupt:
        print("Detenido por el usuario.")
    guardar()
    print(f"Modelo guardado en {config.MODELO_GPT} (paso {paso}, validación {evaluar(modelo, val, cfg['contexto']):.3f})")
    muestra = torch.tensor([bpe.codificar("La historia de")], dtype=torch.long)
    print("Muestra:", "La historia de" + bpe.decodificar(list(modelo.generar(muestra, 60))))


if __name__ == "__main__":
    main()
