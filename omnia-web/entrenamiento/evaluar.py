"""Evalúa un punto de control: perplejidad en validación y exactitud en preguntas
con respuesta corta conocida (para medir calibración en la web después)."""
from __future__ import annotations

import argparse
import json
import math

import torch

from datos import Cargador
from modelo import Config, Omnia
from tokenizador import Tokenizador


@torch.no_grad()
def perplejidad(modelo: Omnia, carpeta: str, contexto: int, lotes: int, dispositivo: str) -> float:
    cargador = iter(Cargador(carpeta, 8, contexto, semilla=123, dispositivo=dispositivo))
    total = 0.0
    for _ in range(lotes):
        x, y = next(cargador)
        _, p = modelo(x, y)
        total += p.item()
    return math.exp(total / lotes)


@torch.no_grad()
def responder(modelo: Omnia, tok: Tokenizador, pregunta: str, max_tokens: int, dispositivo: str) -> str:
    ids = [tok.especial("<|inicio|>"), tok.especial("<|usuario|>"), *tok.codificar(pregunta),
           tok.especial("<|fin|>"), tok.especial("<|asistente|>")]
    fin = tok.especial("<|fin|>")
    salida: list[int] = []
    for _ in range(max_tokens):
        x = torch.tensor([ids + salida], device=dispositivo)
        logits, _ = modelo(x)
        siguiente = int(logits[0, -1].argmax())
        if siguiente == fin:
            break
        salida.append(siguiente)
    return tok.decodificar(salida)


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--punto", required=True)
    a.add_argument("--tokenizador", default="modelos/tokenizador.json")
    a.add_argument("--validacion", required=True)
    a.add_argument("--preguntas", default="evaluacion/preguntas_cortas.json")
    args = a.parse_args()
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    p = torch.load(args.punto, map_location=dispositivo, weights_only=False)
    c = Config(**p["config"])
    modelo = Omnia(c).to(dispositivo).eval()
    modelo.load_state_dict(p["modelo"])
    tok = Tokenizador.cargar(args.tokenizador)

    ppl = perplejidad(modelo, args.validacion, min(1024, c.contexto), 20, dispositivo)
    with open(args.preguntas, encoding="utf-8") as f:
        preguntas = json.load(f)
    aciertos = 0
    for q in preguntas:
        r = responder(modelo, tok, q["pregunta"], 32, dispositivo).lower()
        if any(acept.lower() in r for acept in q["aceptables"]):
            aciertos += 1
    informe = {"perplejidad": round(ppl, 2), "exactitud_preguntas": round(aciertos / max(1, len(preguntas)), 3), "n": len(preguntas)}
    print(json.dumps(informe, ensure_ascii=False))


if __name__ == "__main__":
    main()
