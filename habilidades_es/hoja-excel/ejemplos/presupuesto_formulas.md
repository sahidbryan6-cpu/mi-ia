# Ejemplo de trabajo bien hecho: presupuesto con fórmulas

**Pedido:** «Hazme un Excel con mis gastos del mes y que me diga cuánto me sobra de 9,000.»

**Trabajo:** `crear_excel("presupuesto.xlsx", …)` con columnas Concepto y Monto, total con =SUM(B2:B7), celda
"Ingreso" 9000 y "Sobrante" con =B10-B8, formato de moneda, encabezado fijo → «bien. 2 fórmulas, recalculado sin errores».
Comprobación aparte: `calcular("9000-(2500+400+150+1200+600+800)")` → 3350.

**Respuesta:**
> Listo: **presupuesto.xlsx**. Gastos: $5,650.00; te sobran **$3,350.00** de $9,000.
> Los totales son fórmulas: si cambias un gasto, el sobrante se actualiza solo.
> ✓ Comprobado: se recalculó sin errores y el sobrante coincide con la calculadora.
