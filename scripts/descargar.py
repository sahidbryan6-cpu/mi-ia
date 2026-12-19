"""Descarga la Wikipedia en español (13 archivos parquet, ~3.3 GB). Se puede reanudar."""
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

BLOQUE = 1 << 20


def descargar(url: str, destino: Path) -> None:
    parcial = destino.with_suffix(".part")
    hecho = parcial.stat().st_size if parcial.exists() else 0
    req = urllib.request.Request(url, headers={"Range": f"bytes={hecho}-", "User-Agent": "mi-ia/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = hecho + int(resp.headers.get("Content-Length", 0))
        modo = "ab" if resp.status == 206 else "wb"
        if modo == "wb":
            hecho = 0
        with open(parcial, modo) as f:
            while bloque := resp.read(BLOQUE):
                f.write(bloque)
                hecho += len(bloque)
                print(f"\r  {destino.name}: {hecho / 1e6:,.0f} / {total / 1e6:,.0f} MB", end="", flush=True)
    parcial.rename(destino)
    print()


def main(partes: int = config.WIKI_PARTES) -> None:
    config.WIKI_DIR.mkdir(parents=True, exist_ok=True)
    for i in range(partes):
        destino = config.WIKI_DIR / f"parte-{i:02d}.parquet"
        if destino.exists():
            print(f"  {destino.name}: ya descargado")
            continue
        for intento in range(3):
            try:
                descargar(config.WIKI_URL.format(i), destino)
                break
            except OSError as e:
                print(f"\n  Error ({e}); reintento {intento + 1}/3")
        else:
            sys.exit(f"No se pudo descargar la parte {i}")
    print("Descarga completa.")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else config.WIKI_PARTES)
