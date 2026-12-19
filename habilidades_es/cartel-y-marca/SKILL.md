---
name: cartel-y-marca
description: Carteles, posts, historias, banners y piezas de marca con reglas de diseñador (retícula, escala tipográfica, contraste medido, zonas seguras, colores de marca) en PNG, PDF y SVG. Úsala cuando pidan un cartel, póster, flyer, post para Instagram o Facebook, historia, banner o una pieza con su marca.
palabras: [cartel, póster, flyer, post, historia, instagram, facebook, banner, publicidad, anuncio, marca, identidad, promoción]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Cartel y marca

Una pieza gráfica profesional **se entiende en 2 segundos, se lee en el celular y respeta la marca**. `diseno_2d`
construye la pieza con retícula y la mide con una rúbrica; tú decides el mensaje.

## Pasos

1. **Mensaje:** una frase principal (≤ 8 palabras), una de apoyo y una acción ("Inscríbete", "Compra ya").
   Investiga **como máximo una búsqueda** (un cartel no es un informe: las vueltas de herramientas se gastan en diseñar
   y corregir). En un evento van **fecha, hora y lugar**; si el usuario no los dio, pon «Fecha por confirmar» y dile
   que la cambie: nunca inventes una fecha.
2. **Formato por destino:** `post` 1080×1080 (feed), `historia` 1080×1920 (stories/reels), `banner` 1500×500
   (portadas), `carta` (impresión), `presentacion` 1920×1080.
3. **Plantilla por intención:** `anuncio` (oferta), `evento` (fecha y lugar), `producto` (precio), `dato` (un número
   grande), `cita` (frase).
4. **Marca:** nombre, primario, secundario, fondo y texto. Si el usuario no tiene, propón una paleta de 3 colores y dilo.
5. `diseno_2d(diseno, salida)` → PNG, PDF y SVG + rúbrica. El espacio libre se llena solo con una composición en los colores de la marca;
   si tienes una foto o ilustración (`contenido.imagen`, ruta a un PNG/JPG), va en ese espacio.
6. Si la rúbrica marca algo, corrígelo (texto más corto, más contenido para llenar un hueco, otro color) y vuelve a
   generar. Reporta el puntaje final.

## Reglas que mide la rúbrica

- Contraste ≥ 4.5:1 en todo el texto (se mide sobre la imagen sin texto).
- Nada recortado ni fuera de márgenes.
- Zonas seguras en historias: 13 % arriba y 18 % abajo libres de texto.
- Jerarquía: al menos 2 niveles de tamaño claramente distintos.
- Máximo 2 familias tipográficas y pocas palabras.
- Sin huecos vacíos de más de un tercio.

## Errores comunes

- Meter toda la información del negocio en un post: va lo esencial; el resto en la descripción.
- Usar el color de marca para texto pequeño sin revisar contraste (la herramienta lo ajusta y lo dice).
- Olvidar la acción: un anuncio sin "qué hago ahora" no convierte.
