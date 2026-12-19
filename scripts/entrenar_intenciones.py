"""Entrena la red de intenciones (segundos) y muestra su precisión con ejemplos que no vio."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from mi_ia.intenciones import RedIntenciones, cargar_datos, dataset, matriz  # noqa: E402


def main():
    datos = cargar_datos(config.INTENCIONES_JSON)
    entreno, prueba, etiquetas = dataset(datos)
    Xe, ye = matriz(entreno)
    Xp, yp = matriz(prueba)
    red = RedIntenciones(etiquetas)
    perdida = red.entrenar(Xe, ye)
    print(f"Pérdida final: {perdida:.3f}")
    print(f"Precisión en entrenamiento: {red.precision(Xe, ye):.0%}")
    print(f"Precisión en ejemplos nuevos: {red.precision(Xp, yp):.0%}")

    # Modelo final con todos los ejemplos
    X, y = matriz(entreno + prueba)
    final = RedIntenciones(etiquetas)
    final.entrenar(X, y)
    config.MODELO_INTENCIONES.parent.mkdir(parents=True, exist_ok=True)
    final.guardar(config.MODELO_INTENCIONES)
    print(f"Guardado en {config.MODELO_INTENCIONES}")
    for frase in ["holaaa qué tal", "quién descubrió la penicilina", "escribe un poema sobre el mar", "quién eres tú"]:
        print(f"  {frase!r} → {final.predecir(frase)}")


if __name__ == "__main__":
    main()
