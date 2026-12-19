---
name: imagenes-realistas
description: Generar imágenes realistas de forma responsable en Google Colab: solo personas ficticias, nunca personas reales ni contenido sexual o con menores, siempre con marca de 'generada con IA'. Úsala cuando pidan una foto realista o una imagen generada.
palabras: [imagen realista, foto realista, genera una imagen, crea una foto, retrato, imagen con ia]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Imágenes realistas responsables

## Reglas (el filtro las aplica antes de generar)

- **Personas reales:** nunca (ni famosos, ni conocidos, ni por descripción que los identifique). Se ofrece una persona ficticia.
- **Contenido sexual o desnudos:** nunca.
- **Menores:** nunca en situaciones de riesgo; en general, evitar generar menores realistas.
- **Documentos falsos** (credenciales, recibos, identificaciones): nunca.
- **Marca:** toda imagen lleva metadatos y marca invisible de "generada con IA".

## Cómo se genera

La laptop no tiene GPU NVIDIA, así que las imágenes realistas se hacen en Google Colab con el cuaderno `mi_ia_imagenes.ipynb` (SDXL-Turbo, uso no comercial). Mi IA prepara el texto de la imagen (prompt) y el usuario lo pega en Colab.

## Buen prompt

- **Sujeto:** "maestra ficticia de unos 40 años".
- **Escena:** "en un salón de clases con luz de mañana".
- **Estilo:** "fotografía, lente 50 mm, colores naturales".
- **Encuadre:** "plano medio".

## Alternativas sin Colab

Para ilustraciones, carteles o arte (no fotos realistas), Mi IA puede dibujar con código: habilidades `canvas-design`, `paint` o `algorithmic-art`.
