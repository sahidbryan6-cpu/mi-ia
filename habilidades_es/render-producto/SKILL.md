---
name: render-producto
description: Renders 3D de producto con calidad de estudio en Blender (botellas, cajas, logos 3D, empaques, maquetas): luz, cámara, materiales y corrección automática con medidas. Úsala cuando pidan un render, una imagen 3D de producto, una maqueta o un logo en 3D.
palabras: [render, 3d, blender, producto, botella, empaque, maqueta, logo 3d, fotografía de producto, mockup 3d, packshot]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Render de producto

Un render profesional se reconoce por cuatro cosas: **luz que dibuja la forma, sujeto separado del fondo, encuadre
limpio y materiales creíbles**. La herramienta `render_3d` hace borradores, los mide y los corrige sola; tu trabajo es
describir bien la escena y decidir como director de arte.

## Pasos

1. **Brief en una línea:** qué producto, para qué (tienda en línea, post, presentación), formato (cuadrado, vertical,
   horizontal) y estilo (limpio y claro, dramático, lujo, natural). Si no lo dicen, elige según el uso y dilo.
2. **Consulta el catálogo** con `catalogo_estudio` la primera vez: plantillas de luz, lentes, ángulos, encuadres,
   materiales y fondos.
3. **Describe la escena** (JSON) con medidas reales en metros: una botella mide ~0.23 m, una taza ~0.10 m, una caja de
   zapatos ~0.33 × 0.20 × 0.12 m. Usa `revolucion` para objetos redondos (botellas, vasos), `caja_redondeada` para
   empaques y `texto3d` para logos.
4. **Elige la luz por el material:**
   - Vidrio y metal pulido → `producto_suave` o `joyeria` (tiras largas que dibujan reflejos).
   - Plástico mate, cartón, tela → `estudio_tres_puntos`.
   - Lujo o tecnología → `dramatica` con fondo oscuro.
   - Comida o natural → `interior_dia` o `exterior_dia`.
5. **Cámara:** lente `producto_100` para productos (sin deformar), ángulo `tres_cuartos` o `frente`; encuadre `centrado`
   (tienda) o `tercio_izquierdo` (si llevará texto a la derecha).
6. **`render_3d`** con 3 rondas. Lee las rondas: qué midió y qué corrigió.
7. **Si el usuario pidió calidad alta**, pasa el final por `criticar_diseno` y aplica la corrección más importante.
8. **Entrega** el PNG y el .blend (editable en Blender), la calificación y lo que supusiste.

## Rúbrica (la que mide la herramienta)

| Aspecto | Bien | Mal |
|---|---|---|
| Exposición | sujeto entre 0.35 y 0.75 de brillo, <1 % quemado | sujeto oscuro o fondo quemado |
| Encuadre | sujeto ocupa 35–70 %, márgenes parejos | cortado o perdido en el cuadro |
| Separación | contraste sujeto/fondo claro | sujeto "se pierde" en el fondo |
| Ruido | grano invisible al 100 % | puntos (faltan muestras) |
| Color | blancos neutros | dominante de color no buscada |

## Errores comunes

- Medidas en centímetros como si fueran metros (objetos gigantes: la luz no alcanza).
- Fondo del mismo tono que el producto (sin separación): oscurece el fondo o usa la luz de contorno.
- Texto 3D sin grosor ni bisel: se ve plano. Usa `extrusion` 0.02–0.05 y `bisel` 0.003–0.008.
- Prometer "realismo fotográfico" de personas o marcas reales: no se hacen personas reales; las marcas solo si son del usuario.
