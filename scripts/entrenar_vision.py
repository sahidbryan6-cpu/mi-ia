"""Entrena los ojos de Mi IA desde cero con CIFAR-10 (versión binaria: solo bytes, nada ejecutable).

Uso:  python scripts/entrenar_vision.py [--epocas 20]
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from mi_ia.vision import CLASES, DESVIO, MEDIA, RedVision  # noqa: E402
from scripts.descargar import descargar  # noqa: E402

# Las mismas 60 000 fotos de CIFAR-10, servidas desde el espejo de Hugging Face (más rápido).
URL = "https://huggingface.co/datasets/uoft-cs/cifar10/resolve/main/plain_text/{}-00000-of-00001.parquet"


def _leer_parquet(ruta: Path) -> tuple[np.ndarray, np.ndarray]:
    """Las fotos vienen como PNG dentro de un parquet: se decodifican a píxeles (solo datos)."""
    import io

    import pyarrow.parquet as pq
    from PIL import Image
    tabla = pq.read_table(ruta).to_pydict()
    columna_img = "img" if "img" in tabla else "image"
    fotos = np.stack([np.asarray(Image.open(io.BytesIO(d["bytes"])).convert("RGB")) for d in tabla[columna_img]])
    return fotos.transpose(0, 3, 1, 2).copy(), np.array(tabla["label"], dtype=np.int64)


def obtener_datos() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    carpeta = config.VISION_DIR
    carpeta.mkdir(parents=True, exist_ok=True)
    cache = carpeta / "cifar10.npz"
    if cache.exists():
        d = np.load(cache)
        return d["xe"], d["ye"], d["xp"], d["yp"]
    partes = {}
    for nombre in ("train", "test"):
        archivo = carpeta / f"{nombre}.parquet"
        if not archivo.exists():
            print(f"Descargando CIFAR-10 ({nombre})…")
            descargar(URL.format(nombre), archivo)
        partes[nombre] = _leer_parquet(archivo)
    (xe, ye), (xp, yp) = partes["train"], partes["test"]
    np.savez(cache, xe=xe, ye=ye, xp=xp, yp=yp)
    return xe, ye, xp, yp


def normalizar(x: np.ndarray) -> torch.Tensor:
    t = torch.from_numpy(x).float() / 255
    return (t - torch.tensor(MEDIA).view(1, 3, 1, 1)) / torch.tensor(DESVIO).view(1, 3, 1, 1)


def aumentar(lote: torch.Tensor) -> torch.Tensor:
    """Espejo aleatorio + recorte aleatorio con relleno de 4 píxeles (aprende a no depender de la posición)."""
    n = lote.shape[0]
    espejo = torch.rand(n) < 0.5
    lote = torch.where(espejo.view(-1, 1, 1, 1), lote.flip(3), lote)
    relleno = nn.functional.pad(lote, (4, 4, 4, 4), mode="reflect")
    dy, dx = np.random.randint(0, 9, 2)
    return relleno[:, :, dy:dy + 32, dx:dx + 32]


@torch.no_grad()
def evaluar(red, x, y) -> float:
    red.eval()
    aciertos = sum((red(x[i:i + 1000]).argmax(1) == y[i:i + 1000]).sum().item() for i in range(0, len(x), 1000))
    red.train()
    return aciertos / len(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epocas", type=int, default=20)
    ap.add_argument("--canales", type=int, default=32)
    args = ap.parse_args()
    torch.set_num_threads(config.GPT_HILOS)
    torch.manual_seed(0)

    xe, ye, xp, yp = obtener_datos()
    xe, xp = normalizar(xe), normalizar(xp)
    ye, yp = torch.from_numpy(ye), torch.from_numpy(yp)
    print(f"Fotos: {len(xe)} de entrenamiento, {len(xp)} de prueba · clases: {', '.join(CLASES)}")

    red = RedVision(args.canales)
    print(f"Parámetros: {sum(p.numel() for p in red.parameters()):,}")
    lote = 128
    pasos = args.epocas * (len(xe) // lote)
    opt = torch.optim.SGD(red.parameters(), lr=0.1, momentum=0.9, weight_decay=5e-4, nesterov=True)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=0.1, total_steps=pasos, pct_start=0.25)
    perdida_fn = nn.CrossEntropyLoss(label_smoothing=0.1)

    mejor = 0.0
    for epoca in range(1, args.epocas + 1):
        t0 = time.time()
        orden = torch.randperm(len(xe))
        total = 0.0
        for i in range(len(xe) // lote):
            idx = orden[i * lote:(i + 1) * lote]
            perdida = perdida_fn(red(aumentar(xe[idx])), ye[idx])
            opt.zero_grad(set_to_none=True)
            perdida.backward()
            opt.step()
            sched.step()
            total += perdida.item()
        precision = evaluar(red, xp, yp)
        print(f"Época {epoca:2d}/{args.epocas} · pérdida {total / (len(xe) // lote):.3f} · "
              f"precisión en fotos nunca vistas {precision:.1%} · {time.time() - t0:.0f} s", flush=True)
        if precision > mejor:
            mejor = precision
            torch.save({"modelo": red.state_dict(), "canales": args.canales, "precision": precision}, config.MODELO_VISION)
    print(f"Listo. Mejor precisión: {mejor:.1%} → {config.MODELO_VISION}")


if __name__ == "__main__":
    main()
