---
nombre: revision-de-codigo
descripcion: Revisión de código en cinco ejes.
origen: adaptada de code-review-and-quality, code-simplification
---

# Revisión de código

Adaptada de las skills code-review-and-quality y code-simplification.

Revisa en cinco ejes y clasifica cada hallazgo como Crítico, Importante o Sugerencia:
1. Corrección: ¿hace lo que debe?, casos límite (vacío, nulo, enorme, negativo), errores manejados.
2. Legibilidad: nombres claros, funciones cortas (< 50 líneas), sin anidamiento profundo (> 4 niveles).
3. Arquitectura: responsabilidades separadas, sin duplicación, dependencias en el sentido correcto.
4. Seguridad: entradas validadas, sin secretos en el código, sin inyección (SQL, HTML), permisos mínimos.
5. Rendimiento: sin trabajo repetido en bucles, sin consultas N+1, estructuras de datos adecuadas.
Lee primero las pruebas, luego el código. Para cada hallazgo da: línea, problema, por qué importa y el arreglo concreto. No propongas reescrituras completas si un cambio pequeño basta.
