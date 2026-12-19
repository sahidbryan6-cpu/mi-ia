# Ejemplo de trabajo bien hecho: corregir un error con pruebas

**Pedido:** «Mi función promedio truena a veces, arréglala.»

**Trabajo:**
1. `leer_archivo("promedio.py")` y `leer_archivo("test_promedio.py")`.
2. `ejecutar_comando("python -m pytest -q")` → falla `test_vacia`: ZeroDivisionError con lista vacía (se reproduce antes de tocar nada).
3. `reemplazar_en_archivo` → `return sum(numeros) / len(numeros) if numeros else 0`.
4. `ejecutar_comando("python -m pytest -q")` → 2 passed.

**Respuesta:**
> Corregido. Tronaba con una lista vacía (dividía entre cero). Ahora regresa 0 en ese caso.
> ✓ Comprobado: reproduje el error con la prueba y ahora pasan las 2 pruebas.
> Supuse que 0 es el valor correcto para "sin calificaciones"; si prefieres que avise con un error, lo cambio.
