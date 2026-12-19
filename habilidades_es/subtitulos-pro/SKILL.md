---
name: subtitulos-pro
description: Subtítulos profesionales (SRT y quemados en el video): transcripción en la PC, estilos tiktok, limpio o clase, palabra resaltada, zona segura y corrección de términos. Úsala cuando pidan subtítulos, captions, transcripción de un video o un archivo .srt.
palabras: [subtítulos, captions, srt, transcripción, transcribir video, subtitular, texto en el video]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Subtítulos profesionales

## Pasos

1. Transcripción en la PC (faster-whisper) o un .srt que ya tenga el usuario.
2. **Corrige términos**: nombres propios, marcas y palabras técnicas (subred, OSI, DHCP) que la transcripción suele
   equivocar. Si hay una lista de términos del usuario, úsala.
3. Estilo según destino: `tiktok` (palabra por palabra, grande, resaltada), `limpio` (2 líneas, sobrio), `clase`
   (abajo, más texto por línea, máxima legibilidad).
4. `subtitular(video, estilo, srt=...)` → video subtitulado + .srt aparte (sirve para YouTube).
5. Revisa que no queden en la zona que tapa la app y que no haya líneas de más de 42 caracteres.

## Reglas

- 2 líneas como máximo, 32–42 caracteres por línea.
- Cada subtítulo en pantalla ≥ 0.8 s.
- Sin cortar frases en lugares raros ("de la / red").
- Contraste: texto blanco con contorno o caja oscura.
