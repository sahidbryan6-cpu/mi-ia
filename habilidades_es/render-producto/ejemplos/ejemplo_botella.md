# Ejemplo de trabajo bien hecho: render de botella para tienda en línea

**Pedido:** «Hazme un render de mi botella de agua verde para la tienda, fondo blanco.»

**Decisiones:** formato vertical 4:5 (catálogo), luz `producto_suave` (aluminio anodizado refleja tiras largas), lente
`producto_100`, ángulo `tres_cuartos`, fondo `ciclorama` blanco #f2f2f2, botella por revolución de 0.23 m de alto.

**Escena enviada a `render_3d`:**
```json
{"objetos": [{"tipo": "revolucion", "perfil": [[0,0],[0.034,0],[0.036,0.16],[0.014,0.205],[0.014,0.23],[0,0.23]],
              "material": {"preset": "aluminio_anodizado", "color": "#15803d"}},
             {"tipo": "primitiva", "forma": "cilindro", "tamano": [0.03,0.03,0.02], "posicion": [0,0,0.23], "material": "plastico_mate"}],
 "luces": "producto_suave", "camara": {"angulo": "tres_cuartos", "lente": "producto_100", "encuadre": "centrado", "llenado": 0.6},
 "fondo": {"tipo": "ciclorama", "color": "#f2f2f2"}, "render": {"calidad": "revision", "formato": "vertical"}}
```

**Resultado de la herramienta:** Ronda 1: 62/100 (fondo quemado 4 %, poca separación) → bajó la intensidad y oscureció
el fondo. Ronda 2: 65/100 → subió la luz de contorno. Ronda 3: 90/100 aprobado. Final 1024×1280 con .blend.

**Respuesta final:**
> Listo: **botella.png** (1024×1280, vertical para catálogo) y **botella.blend** para editarla en Blender.
> La rúbrica del estudio la calificó con **90/100**: la primera prueba tenía el fondo quemado y poca separación;
> se corrigieron en dos rondas.
> ✓ Comprobado: exposición, encuadre (ocupa 58 % del alto, márgenes parejos), separación y ruido medidos en la imagen final.
> Supuse: verde #15803d y tapa negra mate; dime el color exacto de tu marca si es otro.
