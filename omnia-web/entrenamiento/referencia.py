"""Genera evaluacion/referencia_logits.json simulando la cuantización int8 en PyTorch."""
import argparse
import json

import numpy as np
import torch

from exportar import cuantizar_int8
from modelo import Config, Omnia


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--punto", required=True)
    a.add_argument("--salida", default="evaluacion/referencia_logits.json")
    a.add_argument("--grupo", type=int, default=64)
    args = a.parse_args()
    p = torch.load(args.punto, map_location="cpu", weights_only=False)
    c = Config(**p["config"])
    m = Omnia(c)
    m.load_state_dict(p["modelo"])
    with torch.no_grad():
        for nombre, param in m.named_parameters():
            if param.dim() == 2:
                q, s = cuantizar_int8(param.numpy(), args.grupo)
                deq = q.astype(np.float32).reshape(q.shape[0], -1, args.grupo) * s[:, :, None]
                param.copy_(torch.from_numpy(deq.reshape(param.shape)))
    m.eval()
    casos = []
    rng = np.random.default_rng(3)
    for largo in (1, 5, 17, 64):
        tokens = rng.integers(300, c.vocab, size=largo).tolist()
        with torch.no_grad():
            logits, _ = m(torch.tensor([tokens]))
        casos.append({"tokens": tokens, "logits_finales": logits[0, -1].tolist()})
    with open(args.salida, "w", encoding="utf-8") as f:
        json.dump(casos, f)
    print(f"{len(casos)} casos de referencia")


if __name__ == "__main__":
    main()
