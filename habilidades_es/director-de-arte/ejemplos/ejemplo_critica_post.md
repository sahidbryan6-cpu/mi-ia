# Ejemplo de trabajo bien hecho: crítica y corrección de un post

**Pedido:** «¿Qué le mejorarías a mi post de promoción del gym?» (post.png, 1080×1080)

**Medición:** `criticar_diseno("post.png", "post de promoción de gimnasio", "grafico")` → 64/100: título verde sobre
negro con contraste 2.9:1; tres tamaños de letra casi iguales; botón pegado al borde inferior (2 % de margen).

**Respuesta:**
> Tres cambios, en orden de impacto:
> 1. **Contraste del título:** el verde #15803d sobre negro da 2.9:1 (mínimo 4.5:1). Usa #4ade80 o pon el título en
>    blanco y deja el verde para el botón.
> 2. **Jerarquía:** título 86 px, apoyo 40 px, detalle 28 px (ahora son 48, 42 y 40: compiten entre sí).
> 3. **Margen:** sube el botón para dejar al menos 65 px (6 %) al borde.
>
> Si quieres lo rehago con `diseno_2d` con esos cambios y te muestro el puntaje antes y después.
