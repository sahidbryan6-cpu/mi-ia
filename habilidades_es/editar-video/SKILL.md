---
name: editar-video
description: Hacer videos nuevos desde un guion (motion graphics, intros, texto en pantalla) con ffmpeg y el área de video del modo profesional. Para editar una grabación (silencios, vertical, subtítulos, color, clips) usa editor-de-video-experto.
palabras: [hacer un video, video desde cero, intro, animación de texto, motion graphics, video con guion]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Editar video

## Antes de empezar

- Comprueba que ffmpeg está instalado (`ejecutar_comando("ffmpeg -version")`; si no, `/instalar ffmpeg`).
- Revisa el video de entrada con ffprobe: duración, resolución, fps, audio.
- Para videos de clientes: confirma la duración, el formato (vertical 1080×1920 u horizontal 1920×1080) y si lleva música con derechos.

## Hacer un video desde un guion

El modo profesional tiene `/video guion.json`, que arma escenas, texto y subtítulos y comprueba el resultado con ffprobe. El guion de ejemplo está en `ejemplos/guion_ejemplo.json`.

## Operaciones comunes (ffmpeg)

```text
Cortar sin recodificar:   ffmpeg -ss 00:00:05 -to 00:00:20 -i entrada.mp4 -c copy corte.mp4
Vertical 1080x1920:       ffmpeg -i entrada.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2" -c:a copy vertical.mp4
Subtítulos quemados:      ffmpeg -i video.mp4 -vf "subtitles=subs.srt:force_style='FontSize=18,MarginV=160'" -c:a copy con_subs.mp4
Música de fondo baja:     ffmpeg -i video.mp4 -i musica.mp3 -filter_complex "[1:a]volume=0.15[m];[0:a][m]amix=inputs=2:duration=first" -c:v copy final.mp4
```

Usa `-preset veryfast` al recodificar para no tardar de más.

## Reglas para TikTok y Reels

- Texto y subtítulos **arriba del 20 % inferior** (ahí van los botones).
- Primeros 2 segundos con gancho.
- Letra grande y con contorno; contraste alto.

## Comprobar

- [ ] ffprobe confirma resolución, duración y que hay audio.
- [ ] Revisa 3 cuadros (inicio, mitad, final) como imagen con `ver_imagen`.
- [ ] El archivo abre y pesa lo razonable.
- [ ] **Una sola entrega:** al corregir, sobrescribe el mismo archivo final (o borra las versiones de prueba). El
      usuario no debe encontrar `video_final_v3.mp4` junto a cuatro intentos; dile el nombre del único archivo bueno.
