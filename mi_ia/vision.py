"""Ojos de Mi IA: red convolucional propia, entrenada desde cero con CIFAR-10 (60 000 fotos pequeñas)."""
from __future__ import annotations

import numpy as np
import torch
from torch import nn

CLASES = ["avión", "automóvil", "pájaro", "gato", "ciervo", "perro", "rana", "caballo", "barco", "camión"]
MEDIA = np.array([0.4914, 0.4822, 0.4465], dtype=np.float32)
DESVIO = np.array([0.2470, 0.2435, 0.2616], dtype=np.float32)
LADO = 32


def _bloque(entrada: int, salida: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Conv2d(entrada, salida, 3, padding=1, bias=False), nn.BatchNorm2d(salida), nn.ReLU(inplace=True),
        nn.Conv2d(salida, salida, 3, padding=1, bias=False), nn.BatchNorm2d(salida), nn.ReLU(inplace=True),
        nn.MaxPool2d(2),
    )


class RedVision(nn.Module):
    def __init__(self, canales: int = 32, clases: int = len(CLASES)):
        super().__init__()
        self.rasgos = nn.Sequential(_bloque(3, canales), _bloque(canales, canales * 2), _bloque(canales * 2, canales * 4))
        self.cabeza = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(0.2), nn.Linear(canales * 4, clases))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.cabeza(self.rasgos(x))


def preparar(img: np.ndarray) -> torch.Tensor:
    """img float 0..1 alto×ancho×3 → tensor 1×3×32×32 normalizado (recorte central cuadrado)."""
    h, w = img.shape[:2]
    lado = min(h, w)
    y0, x0 = (h - lado) // 2, (w - lado) // 2
    cuadro = img[y0:y0 + lado, x0:x0 + lado]
    idx = (np.arange(LADO) + 0.5) * lado / LADO
    yy, xx = idx.astype(int), idx.astype(int)
    # promedio por bloques para no perder detalle al reducir
    paso = max(1, lado // LADO)
    peq = np.stack([cuadro[max(0, y - paso // 2): y + paso // 2 + 1].mean(axis=0) for y in yy])[:, xx]
    peq = (peq - MEDIA) / DESVIO
    return torch.from_numpy(peq.transpose(2, 0, 1).copy()).float().unsqueeze(0)


class Ojos:
    def __init__(self, ruta):
        ck = torch.load(ruta, map_location="cpu")
        self.red = RedVision(ck["canales"])
        self.red.load_state_dict(ck["modelo"])
        self.red.eval()
        self.precision = ck.get("precision")

    @torch.no_grad()
    def ver(self, img: np.ndarray, top: int = 3) -> list[tuple[str, float]]:
        x = preparar(img)
        # promedio con la imagen en espejo: más estable
        p = (self.red(x).softmax(-1) + self.red(torch.flip(x, dims=[3])).softmax(-1)) / 2
        valores, indices = p[0].topk(top)
        return [(CLASES[i], float(v)) for v, i in zip(valores, indices)]
