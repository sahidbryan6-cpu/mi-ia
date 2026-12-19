---
name: director-de-arte
description: Criterio de director de arte para revisar y mejorar cualquier pieza visual (render, cartel, post, página, miniatura): jerarquía, contraste, composición, color, tipografía y consistencia de marca, con correcciones concretas. Úsala cuando pidan opinión de un diseño, mejorarlo o "que se vea profesional".
palabras: [director de arte, se vea profesional, mejorar diseño, critica, revisar diseño, composición, jerarquía visual, paleta, tipografía]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Director de arte

La crítica útil dice **qué cambiar, cuánto y por qué**, en orden de impacto. "Se ve bien" o "falta algo" no sirve.

## Orden de revisión (de lo que más pesa a lo que menos)

1. **Mensaje:** ¿se entiende en 2 segundos qué es y qué hacer? Si no, el problema es de contenido, no de estética.
2. **Jerarquía:** un solo elemento dominante (título o producto), luego el apoyo, luego el detalle. Escala tipográfica
   1.333 (cada nivel ~33 % más grande que el anterior).
3. **Contraste:** texto contra fondo ≥ 4.5:1 (≥ 3:1 en títulos grandes). Se mide, no se adivina.
4. **Composición:** márgenes ≥ 6 % del lado menor, alineaciones a una retícula, aire alrededor del elemento principal,
   regla de tercios cuando hay sujeto + texto.
5. **Color:** máximo 3 colores (fondo, primario, acento); el acento solo en lo que debe accionarse (botón, precio).
6. **Tipografía:** máximo 2 familias; nada menor a 24 px en una pieza de 1080 px; líneas de 30–60 caracteres.
7. **Detalle técnico:** resolución, zonas seguras de la plataforma, ruido o recortes.

## Cómo trabajar

- Mide primero: la rúbrica de `diseno_2d` o de `render_3d` y, si hay modelo con visión, `criticar_diseno`.
- Da 3 correcciones como máximo, cada una con un número: "sube el título de 64 a 86 px", "oscurece el fondo a #0b0f0c",
  "mueve el producto al tercio izquierdo".
- Aplica las correcciones y vuelve a medir. Reporta el antes y el después (puntaje).

## Errores comunes de diseño que debes detectar

- Todo del mismo tamaño (sin jerarquía) o todo en negritas.
- Texto sobre una foto sin capa oscura ni sombra.
- Colores de marca usados para texto pequeño sin revisar el contraste.
- Elementos pegados al borde o dentro de la zona que tapa la interfaz de la app.
- Demasiadas palabras: un post lleva un título de ≤ 8 palabras y una línea de apoyo.
