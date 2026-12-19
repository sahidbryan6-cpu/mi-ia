---
name: analizar-datos
description: Analizar datos de CSV o Excel con Python: limpiar, resumir, calcular, comparar, encontrar patrones y hacer gráficas claras. Úsala cuando pidan sacar conclusiones, promedios, totales, tendencias o gráficas de una tabla.
palabras: [analiza los datos, promedio, grafica, tendencia, estadistica, csv, resumen de datos, que conclusiones, compara los datos]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Analizar datos

**Nunca calcules de cabeza.** Todo número sale de `ejecutar_python` o `calcular`.

## Pasos

1. **Cargar y mirar:**

```python
import pandas as pd
df = pd.read_csv("datos.csv")          # o pd.read_excel("datos.xlsx", sheet_name=None)
print(df.shape); print(df.dtypes); print(df.head(10)); print(df.isna().sum())
```

2. **Limpiar con cuidado:**
   - números guardados como texto: `pd.to_numeric(df["x"].str.replace(",", ""), errors="coerce")`;
   - fechas: `pd.to_datetime(df["fecha"], dayfirst=True)`;
   - duplicados: dilo antes de borrarlos.
3. **Responder la pregunta concreta:** totales, promedios, comparaciones por grupo (`groupby`).
4. **Gráfica** solo si ayuda. Una idea por gráfica, título que diga la conclusión, ejes con unidades:

```python
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
ax = df.groupby("mes")["importe"].sum().plot(kind="bar", title="Febrero fue el mejor mes")
ax.set_ylabel("Importe (MXN)"); plt.tight_layout(); plt.savefig("ventas.png", dpi=150)
```

5. **Conclusiones honestas:** qué dicen los datos, qué no dicen (correlación no es causa) y qué tan confiables son (pocos datos, huecos).
6. **Entregar:** respuesta en texto con los números clave. Si se va a reutilizar, una hoja de Excel con fórmulas (habilidad `hoja-excel`).

## Errores comunes

- Promediar porcentajes de grupos de distinto tamaño.
- Ignorar filas vacías.
- Mezclar meses de años distintos.
- Gráficas de pastel con más de 5 partes: usa barras.
