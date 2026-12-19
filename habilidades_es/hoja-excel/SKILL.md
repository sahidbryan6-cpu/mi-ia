---
name: hoja-excel
description: Crear hojas de Excel (.xlsx) con datos, fórmulas reales, formatos, totales y gráficas, y comprobar que las fórmulas calculan bien. Úsala para presupuestos, listas, controles, calificaciones, inventarios o cualquier tabla con cálculos.
palabras: [excel, xlsx, hoja de excel, hoja de calculo, presupuesto, calificaciones, inventario, control de gastos, gastos, gastos del mes, mis gastos, tabla con formulas, lista de precios]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Hoja de Excel

Una hoja profesional usa **fórmulas** (no números calculados a mano), se lee bien y **no tiene errores** como `#REF!` o `#DIV/0!`.

## Cuándo usar esta habilidad

- Piden una tabla para llenar, ordenar o calcular: presupuesto, calificaciones, inventario, ventas, gastos.
- Piden "en Excel" o ".xlsx".
- Para **modificar un Excel existente** con fórmulas complejas o recalcular, usa también `usar_habilidad("xlsx")`.

## Pasos

1. **Diseñar columnas**: qué datos entran (con su tipo: texto, número, fecha, moneda) y qué se calcula.
2. **Datos como números**: escribe `150.5`, no `"$150.50"` (el formato de moneda se pone aparte).
3. **Fórmulas, no resultados**: si la columna C es el 16 % de B, la fila 2 lleva `=B2*0.16`, no el resultado.
4. **Construir** con `crear_excel(ruta, descripcion)`.
5. **Comprobar** con `revisar_archivo(ruta, {"hojas": ["Ventas"]})`: LibreOffice recalcula y avisa si alguna celda da error.
6. **Verificar un número a mano**: toma un total y compruébalo con `calcular` o `ejecutar_python`. Di en el informe que lo comprobaste.

## Formato de la descripción para `crear_excel`

```json
{"hojas": [{"nombre": "Ventas",
  "encabezados": ["Mes", "Importe", "IVA"],
  "filas": [["Enero", 449.5, "=B2*0.16"], ["Febrero", 539.4, "=B3*0.16"]],
  "formatos": {"B": "moneda", "C": "moneda"},
  "anchos": {"A": 14},
  "totales": {"columnas": ["B", "C"], "funcion": "SUM", "etiqueta": "Total"},
  "formulas": {"E2": "=AVERAGE(B2:B3)"},
  "congelar": "A2", "filtro": true,
  "grafica": {"tipo": "barras", "titulo": "Ventas por mes", "categorias": "A2:A3", "valores": "B1:B3", "celda": "G2"}}]}
```

- Formatos: `moneda`, `porcentaje`, `entero`, `decimal`, `fecha`, `texto`.
- Gráficas: `barras`, `lineas`, `pastel`. `valores` incluye la fila del encabezado (B1) para que la serie tenga nombre.
- Las fórmulas se escriben en inglés (SUM, AVERAGE, IF, VLOOKUP). Si escribes `=SUMA(B2:B5;C2)` se convierte sola a `=SUM(B2:B5,C2)`.
- Nombres de hoja: máximo 31 caracteres, sin `\ / * ? : [ ]`.

## Reglas de una hoja profesional

- Encabezados claros con unidades ("Importe (MXN)").
- Una fila por registro, una columna por dato. Nada de celdas combinadas en la zona de datos.
- Totales al final con fórmula.
- Si hay supuestos (tasa de IVA, porcentaje de descuento), ponlos en celdas aparte y refiérete a ellas (`=B2*$F$1`).

## Comprobación

- [ ] `revisar_archivo` sin errores de fórmulas.
- [ ] Al menos un total verificado por otro camino.
- [ ] Los números son números (alineados a la derecha), no texto.

## Errores comunes

| Error | Solución |
|---|---|
| `#DIV/0!` | Usa `=IF(B2=0,0,A2/B2)` |
| `#REF!` | La fórmula apunta a una fila o columna que no existe: revisa los rangos |
| Totales escritos a mano | Siempre fórmula |
| Rango de la gráfica equivocado | Categorías = columna de etiquetas sin encabezado; valores = columna con encabezado |
