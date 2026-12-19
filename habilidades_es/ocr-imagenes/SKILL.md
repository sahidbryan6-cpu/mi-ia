---
name: ocr-imagenes
description: Sacar el texto de fotos, capturas de pantalla e imágenes de documentos (OCR) y entender imágenes con un modelo con visión. Úsala cuando compartan una foto o captura y pregunten qué dice o qué muestra.
palabras: [que dice la imagen, texto de la foto, captura de pantalla, foto de un documento, ocr, escanea, que ves]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Texto e imágenes

Hay dos caminos y conviene elegir bien:

| Necesitas | Usa | Por qué |
|---|---|---|
| El **texto exacto** de una foto de documento, recibo o pizarrón | `leer_texto_de_imagen(ruta)` (OCR) | Es más fiel letra por letra |
| **Entender** una imagen (qué muestra, un error en pantalla, una gráfica, un diseño) | `ver_imagen(ruta, pregunta)` | El modelo con visión describe y razona |
| Las dos cosas | Primero OCR, luego `ver_imagen` con el texto como contexto | |

## Pasos

1. Si la foto está torcida u oscura, el OCR lo dirá con baja confianza: pide otra foto si es importante.
2. Para capturas de errores de programación: copia el texto del error con OCR y luego busca la causa.
3. No identifiques a personas reales en fotos. Puedes describir la escena, no decir quién es alguien.

## Privacidad

Las credenciales, recibos e identificaciones traen datos personales. Úsalos solo para lo que se pidió y no los guardes en la memoria.
