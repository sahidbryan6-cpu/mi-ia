---
nombre: depuracion
descripcion: Encontrar y corregir la causa raíz de un error.
origen: adaptada de debugging-and-error-recovery
---

# Depuración

Adaptada de la skill debugging-and-error-recovery.

1. Detente: no sigas añadiendo funciones sobre algo roto.
2. Reproduce: consigue el caso mínimo que falla siempre. Copia el mensaje de error completo.
3. Localiza: ¿qué cambió desde que funcionaba? Divide a la mitad (comenta código, bisección de commits) hasta encontrar la línea.
4. Reduce: quita todo lo que no hace falta para que el error ocurra.
5. Corrige la causa raíz, no el síntoma (no envuelvas en try/catch para silenciar).
6. Protege: escribe una prueba que fallaba antes del arreglo y pasa después.
7. Verifica de punta a punta: la prueba nueva, todas las demás y el flujo real en la página.
8. Explica al usuario en dos líneas qué estaba mal y por qué el arreglo lo resuelve.
