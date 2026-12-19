---
name: presentacion-powerpoint
description: Crear presentaciones de PowerPoint (.pptx) claras y bien diseñadas para exposiciones, clases o proyectos, con notas del orador. Úsala cuando pidan diapositivas, una presentación o una exposición.
palabras: [powerpoint, pptx, presentacion, diapositivas, exposicion, slides, presentar proyecto]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Presentación de PowerPoint

Una buena presentación **apoya a quien expone**: poco texto por diapositiva, ideas claras, imágenes que explican y notas del orador con lo que se va a decir.

## Cuándo usar esta habilidad

- Piden una exposición, presentación, diapositivas o "en PowerPoint".
- Para **editar un .pptx existente** o usar una plantilla con diseños propios, usa también `usar_habilidad("pptx")`.
- Para elegir colores, puedes usar `usar_habilidad("theme-factory")`.

## Pasos

1. **Público y tiempo**: ¿cuántos minutos? Regla: una diapositiva por minuto, más portada y cierre.
2. **Historia**: problema → qué se hizo → resultados → conclusión → preguntas.
3. **Una idea por diapositiva**, máximo 6 viñetas de pocas palabras (si pones más, se parten solas).
4. **Notas del orador** en cada diapositiva con lo que se va a decir (2 a 4 oraciones).
5. **Construir** con `crear_presentacion(ruta, descripcion)`.
6. **Revisar** con `revisar_archivo(ruta, {"diapositivas": N})`: avisa si algo se sale de la diapositiva o si no abre.

## Formato de la descripción para `crear_presentacion`

```json
{"titulo": "Fraternidad Tierra",
 "tema": {"fondo": "#FFFFFF", "texto": "#1F2937", "acento": "#15803D", "fuente": "Calibri"},
 "diapositivas": [
   {"tipo": "titulo", "titulo": "Fraternidad Tierra", "subtitulo": "Cuidado de áreas verdes"},
   {"tipo": "vinetas", "titulo": "Objetivos", "vinetas": ["Limpiar canchas", "Reforestar"], "notas": "…"},
   {"tipo": "dos_columnas", "titulo": "Antes y después", "izquierda": ["…"], "derecha": ["…"]},
   {"tipo": "imagen", "titulo": "Evidencia", "ruta": "foto.jpg", "pie": "Jornada del 5 de mayo"},
   {"tipo": "tabla", "titulo": "Calendario", "encabezados": ["Fecha", "Actividad"], "filas": [["5/5", "Limpieza"]]},
   {"tipo": "cierre", "titulo": "¡Gracias!", "subtitulo": "Preguntas"}]}
```

- El contraste entre `texto` y `fondo` debe ser de al menos 4.5 (si no, la herramienta lo rechaza).
- Las imágenes deben existir. Para gráficas, créalas antes con `ejecutar_python` (matplotlib) y guárdalas como PNG.

## Reglas de diseño

- Títulos que dicen la idea ("Las ventas subieron 20 %"), no solo el tema ("Ventas").
- Letra grande: el texto del cuerpo nunca menor a 18 pt (ya viene así).
- Un color de acento, no cinco.
- Nada de párrafos completos en la diapositiva: eso va en las notas.

## Comprobación

- [ ] `revisar_archivo` dice "bien" y el número de diapositivas es el esperado.
- [ ] Cada diapositiva tiene notas si se van a exponer.
- [ ] Se puede exponer en el tiempo pedido.
