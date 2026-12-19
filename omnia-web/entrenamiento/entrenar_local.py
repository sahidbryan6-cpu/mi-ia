"""Entrena el modelo diminuto de ÓMNIA en esta PC (solo CPU), de punta a punta.

Es la versión local de las celdas del Apéndice CL (cuaderno gratuito): usa el corpus de
Wikipedia en español que Mi IA ya descargó (CC BY-SA) y deja los archivos pesados fuera
de OneDrive, en ~/mi-ia-datos/omnia.

Uso:
    python entrenar_local.py corpus        # 1. corta el corpus en entrenamiento/validación
    python entrenar_local.py tokenizador   # 2. BPE propio -> ../modelos/tokenizador.json
    python entrenar_local.py preparar      # 3. tokeniza a binario uint16
    python entrenar_local.py entrenar --minutos 240 --pasos 4000
    python entrenar_local.py exportar      # 5. int8 en fragmentos -> ../modelos/diminuto + manifiesto
    python entrenar_local.py todo --minutos 240 --pasos 4000
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
WEB = AQUI.parent
TRABAJO = Path.home() / "mi-ia-datos" / "omnia"
CORPUS_ORIGEN = Path.home() / "mi-ia-datos" / "texto_gpt.txt"
TOKENIZADOR = WEB / "modelos" / "tokenizador.json"

MB_ENTRENAMIENTO = 40
MB_VALIDACION = 1
MB_TOKENIZADOR = 25


def paso_corpus() -> None:
    """Separa artículos con tres saltos de línea (formato que espera datos.py)."""
    if not CORPUS_ORIGEN.exists():
        sys.exit(f"Falta {CORPUS_ORIGEN}: ejecuta antes scripts/descargar.py y scripts/preparar.py de Mi IA")
    TRABAJO.mkdir(parents=True, exist_ok=True)
    texto = CORPUS_ORIGEN.read_text(encoding="utf-8", errors="replace")
    articulos = [a.strip() for a in texto.split("\n\n") if len(a.strip()) >= 200]
    val, ent, tam_v, tam_e = [], [], 0, 0
    for a in reversed(articulos):  # validación: el final del corpus, nunca visto al entrenar
        if tam_v >= MB_VALIDACION * 1_000_000:
            break
        val.append(a)
        tam_v += len(a.encode("utf-8"))
    for a in articulos[: len(articulos) - len(val)]:
        if tam_e >= MB_ENTRENAMIENTO * 1_000_000:
            break
        ent.append(a)
        tam_e += len(a.encode("utf-8"))
    (TRABAJO / "entrenamiento.txt").write_text("\n\n\n".join(ent), encoding="utf-8")
    (TRABAJO / "validacion.txt").write_text("\n\n\n".join(val), encoding="utf-8")
    print(f"Corpus: {len(ent)} artículos ({tam_e / 1e6:.1f} MB) y {len(val)} de validación")


def subir_prioridad(pid: int) -> None:
    """Windows confina los procesos en segundo plano a los núcleos de eficiencia (~1 núcleo).
    Con prioridad «superior a lo normal» el entrenamiento usa ~6-7 núcleos: 5 veces más rápido."""
    try:
        import psutil
        proceso = psutil.Process(pid)
        proceso.nice(psutil.ABOVE_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else -5)
    except (ImportError, OSError, AttributeError) as e:
        print(f"(No pude subir la prioridad: {e}; seguirá más lento)", flush=True)


def correr(*args: str) -> None:
    print("$", " ".join(args), flush=True)
    proceso = subprocess.Popen([sys.executable, *args], cwd=AQUI)
    subir_prioridad(proceso.pid)
    if proceso.wait() != 0:
        raise subprocess.CalledProcessError(proceso.returncode, args)


def paso_tokenizador() -> None:
    TOKENIZADOR.parent.mkdir(parents=True, exist_ok=True)
    correr("tokenizador.py", "entrenar", "--corpus", str(TRABAJO / "entrenamiento.txt"),
           "--vocab", "16384", "--limite-mb", str(MB_TOKENIZADOR), "--salida", str(TOKENIZADOR))


def paso_preparar() -> None:
    sys.path.insert(0, str(AQUI))
    from datos import preparar
    for nombre in ("validacion", "entrenamiento"):
        t = time.time()
        preparar([str(TRABAJO / f"{nombre}.txt")], str(TOKENIZADOR), str(TRABAJO / f"tok_{nombre}"))
        print(f"{nombre}: {time.time() - t:.0f} s", flush=True)


def paso_entrenar(minutos: float, pasos: int) -> None:
    correr("entrenar.py", "--talla", "diminuto",
           "--datos", str(TRABAJO / "tok_entrenamiento"),
           "--validacion", str(TRABAJO / "tok_validacion"),
           "--salida", str(TRABAJO / "puntos"),
           # Lote 8 x 4 acumulaciones = mismos tokens por paso que 16 x 2, con la mitad de RAM.
           "--pasos", str(pasos), "--lote", "4", "--acumular", "8", "--contexto", "256",
           "--calentamiento", "150", "--guardar_cada", "100", "--minutos", str(minutos))


def paso_exportar(version: str | None = None, punto: Path | None = None) -> None:
    """Cuantiza a int8, genera la referencia de logits y escribe modelos/manifiesto.json."""
    import json
    import torch
    punto = punto or TRABAJO / "puntos" / "ultimo.pt"
    if not punto.exists():
        sys.exit(f"No hay punto de control en {punto}: entrena primero")
    p = torch.load(punto, map_location="cpu", weights_only=False)
    version = version or f"diminuto-{time.strftime('%Y%m%d')}-p{p['paso']}"
    salida = WEB / "modelos" / "diminuto"
    for viejo in salida.glob("*"):
        viejo.unlink()
    correr("exportar.py", "--punto", str(punto), "--salida", str(salida), "--version", version)
    correr("referencia.py", "--punto", str(punto), "--salida", str(WEB / "evaluacion" / "referencia_logits.json"))
    validacion = [m["validacion"] for m in p.get("metricas", []) if "validacion" in m]
    cabecera = json.loads((salida / "cabecera.json").read_text(encoding="utf-8"))
    # Paso 31: el manifiesto lista las versiones publicadas (historial) y la recomendada.
    ruta_manifiesto = WEB / "modelos" / "manifiesto.json"
    previo = json.loads(ruta_manifiesto.read_text(encoding="utf-8")) if ruta_manifiesto.exists() else {}
    historial = previo.get("tallas", {}).get("diminuto", {}).get("versiones", [])
    historial = [v for v in historial if v != version][-4:] + [version]
    manifiesto = {
        "version": 1,
        "tallas": {
            "diminuto": {
                "version": version,
                "recomendada": version,
                "versiones": historial,
                "pasos": p["paso"],
                "perdida_validacion": validacion[-1] if validacion else None,
                "bytes": sum(f["bytes"] for f in cabecera["fragmentos"]),
                "datos": "Wikipedia en español (CC BY-SA 4.0), volcado 2023-11-01",
            }
        },
    }
    (WEB / "modelos" / "manifiesto.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Exportado {version}: {manifiesto['tallas']['diminuto']['bytes'] / 1e6:.1f} MB")


def paso_colab() -> None:
    """Empaqueta código y datos tokenizados para entrenar en un cuaderno gratuito con GPU
    (Apéndice CL). Así el entrenamiento no consume la RAM de esta laptop."""
    import zipfile
    destino = Path.home() / "Downloads" / "omnia_colab.zip"
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre in ("modelo.py", "datos.py", "tokenizador.py", "entrenar.py"):
            z.write(AQUI / nombre, f"omnia/{nombre}")
        for carpeta in ("tok_entrenamiento", "tok_validacion"):
            for f in sorted((TRABAJO / carpeta).iterdir()):
                z.write(f, f"omnia/{carpeta}/{f.name}")
    print(f"Paquete listo: {destino} ({destino.stat().st_size / 1e6:.1f} MB)")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("paso", choices=["corpus", "tokenizador", "preparar", "entrenar", "exportar", "colab", "todo"])
    p.add_argument("--punto", type=Path, default=None, help="punto de control a exportar (por defecto puntos/ultimo.pt)")
    p.add_argument("--minutos", type=float, default=240)
    p.add_argument("--pasos", type=int, default=3000)
    a = p.parse_args()
    if a.paso in ("corpus", "todo"):
        paso_corpus()
    if a.paso in ("tokenizador", "todo"):
        paso_tokenizador()
    if a.paso in ("preparar", "todo"):
        paso_preparar()
    if a.paso in ("entrenar", "todo"):
        paso_entrenar(a.minutos, a.pasos)
    if a.paso == "colab":
        paso_colab()
    if a.paso in ("exportar", "todo"):
        paso_exportar(punto=a.punto)


if __name__ == "__main__":
    main()
