"""Análisis de datos que separa lo que dicen los datos de lo que uno interpreta.

1. Perfil de calidad antes de concluir: filas, tipos, nulos, duplicados y valores imposibles.
2. Estadísticas calculadas con pandas (nunca "a ojo" por el modelo).
3. Gráficas legibles: título, ejes con unidades, colores distinguibles.
4. Comprobación final: cada número que aparece en las conclusiones debe salir de los cálculos.
"""
from __future__ import annotations

import re
from pathlib import Path


def cargar(ruta: str | Path):
    import pandas as pd
    p = Path(ruta)
    if p.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(p)
    for cod in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(p, encoding=cod, sep=None, engine="python")
        except UnicodeDecodeError:
            continue
    raise ValueError(f"No pude leer {p.name}")


def perfil(df) -> dict:
    import pandas as pd
    columnas = {}
    for c in df.columns:
        s = df[c]
        info = {"tipo": str(s.dtype), "nulos": int(s.isna().sum()), "unicos": int(s.nunique(dropna=True))}
        if pd.api.types.is_numeric_dtype(s):
            d = s.describe()
            info.update(minimo=float(d["min"]) if s.notna().any() else None, maximo=float(d["max"]) if s.notna().any() else None,
                        media=round(float(d["mean"]), 4) if s.notna().any() else None,
                        negativos=int((s < 0).sum()))
        columnas[str(c)] = info
    avisos = []
    if df.duplicated().any():
        avisos.append(f"{int(df.duplicated().sum())} fila(s) duplicada(s).")
    for c, i in columnas.items():
        if i["nulos"]:
            avisos.append(f"La columna «{c}» tiene {i['nulos']} valor(es) vacío(s).")
        if i.get("negativos") and re.search(r"(?i)edad|precio|cantidad|calificaci|altura|peso|costo", c):
            avisos.append(f"La columna «{c}» tiene {i['negativos']} valor(es) negativo(s), que no parecen posibles.")
        serie = df[c]
        if (not pd.api.types.is_numeric_dtype(serie) and i["unicos"]
                and serie.dropna().astype(str).str.fullmatch(r"-?\d+([.,]\d+)?").mean() > 0.9):
            avisos.append(f"La columna «{c}» parece numérica pero está como texto (revisa comas decimales).")
    return {"filas": int(len(df)), "columnas": columnas, "avisos": avisos}


def numeros_de(texto: str) -> list[float]:
    return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", texto)]


def comprobar_conclusiones(conclusiones: str, calculados: list[float], tolerancia_rel: float = 0.01) -> list[str]:
    """Números de las conclusiones que no salen de ningún cálculo (posible invención)."""
    sueltos = []
    for n in numeros_de(conclusiones):
        if 1900 <= n <= 2100 and float(n).is_integer():
            continue  # años
        if not any(abs(n - c) <= max(abs(c) * tolerancia_rel, 0.01) for c in calculados):
            sueltos.append(n)
    return [f"El número {n:g} de las conclusiones no sale de los cálculos." for n in sueltos]


PALETA = ["#0b5cad", "#d1495b", "#2a9d8f", "#e9a400", "#6a4c93", "#3d405b"]


def grafica(df, x: str, y: str, tipo: str, salida: str | Path, titulo: str, unidad_y: str = "") -> str:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    if tipo == "barras":
        ax.bar(df[x].astype(str), df[y], color=PALETA[0])
    elif tipo == "lineas":
        ax.plot(df[x], df[y], color=PALETA[0], marker="o", linewidth=2)
    elif tipo == "dispersion":
        ax.scatter(df[x], df[y], color=PALETA[0], alpha=0.8)
    else:
        raise ValueError("tipo debe ser barras, lineas o dispersion")
    ax.set_title(titulo, fontsize=13, loc="left")
    ax.set_xlabel(x)
    ax.set_ylabel(f"{y} ({unidad_y})" if unidad_y else y)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    Path(salida).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida)
    plt.close(fig)
    return str(salida)


def informe_datos(df, objetivo: str = "") -> str:
    p = perfil(df)
    lineas = [f"Datos: {p['filas']} filas y {len(p['columnas'])} columnas."]
    if p["avisos"]:
        lineas.append("Calidad (revisar antes de concluir):\n" + "\n".join(f"  - {a}" for a in p["avisos"]))
    lineas.append("Lo que dicen los datos:")
    for c, i in p["columnas"].items():
        if i.get("media") is not None:
            lineas.append(f"  - {c}: de {i['minimo']:g} a {i['maximo']:g}, promedio {i['media']:g} ({p['filas'] - i['nulos']} valores)")
    lineas.append("Interpretación (mía, no de los datos): " + (f"pendiente según el objetivo «{objetivo}»." if objetivo else "pendiente."))
    return "\n".join(lineas)
