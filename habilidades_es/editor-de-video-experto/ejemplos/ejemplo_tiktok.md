# Ejemplo de trabajo bien hecho: video hablado para TikTok

**Pedido:** «Deja listo para TikTok mi video grabacion.mp4 (estoy explicando las subredes).»

**Trabajo:**
1. `revisar_video("grabacion.mp4", "tiktok")` → horizontal 1920×1080, 2:41 min, −22 LUFS, 3.1 s de silencio al inicio.
2. `editar_video_hablado("grabacion.mp4", destino="tiktok", look="contraste", color_marca="#facc15")` → quitó 38 s de
   silencios y 11 muletillas, vertical siguiendo la cara (3 tramos), subtítulos palabra por palabra, −14.2 LUFS.
3. La revisión del resultado: 1080×1920, 2:03 min, −14.2 LUFS, pico −1.3 dB, sin negros ni congelados; aviso: dura más
   de 60 s.

**Respuesta:**
> Listo: **grabacion_editado.mp4** (vertical 1080×1920, 2:03).
> - Quité 38 s de silencios y 11 muletillas; la cámara sigue tu cara; subtítulos palabra por palabra en amarillo de tu marca.
> - ✓ Comprobado: −14.2 LUFS (volumen de TikTok), sin silencio al inicio, sin cuadros negros ni congelados.
> - **No pude:** dejarlo en menos de 60 s sin cortar contenido. ¿Quieres que saque 2 clips de 45 s con las mejores partes
>   (por ejemplo, "qué es una máscara" y "cómo calcular los equipos")?
