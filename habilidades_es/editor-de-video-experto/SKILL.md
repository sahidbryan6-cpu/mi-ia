---
name: editor-de-video-experto
description: Edición de video como editor profesional: quitar silencios y muletillas, vertical con reencuadre a la cara, subtítulos palabra por palabra, color con LUT, música con ducking, volumen de plataforma (-14 LUFS) y revisión final. Úsala cuando pidan editar un video, dejarlo listo para TikTok, Reels, Shorts o YouTube, o mejorar uno grabado.
palabras: [editar video, edición, tiktok, silencios, quitar silencios, grabación, reels, shorts, youtube, video vertical, quitar silencios, subtítulos, color, lut, música de fondo, video para cliente]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Editor de video experto

Un video bien editado **engancha en los primeros 2 segundos, no tiene tiempos muertos, se entiende sin audio y suena
igual de fuerte que los demás**. Las herramientas hacen el trabajo técnico; tú decides el corte.

## Flujo profesional

1. **Diagnóstico** con `revisar_video(video, destino)`: formato, duración, volumen, silencio inicial, negros y
   cuadros congelados. Así sabes qué hay que arreglar.
2. **Video hablado para redes** → `editar_video_hablado`: quita silencios y muletillas, pasa a vertical siguiendo la
   cara, subtítulos palabra por palabra en la zona segura, color opcional y volumen de plataforma; revisa al final.
3. **Video largo → clips** → `clips_de_video`: busca frases con gancho y energía de voz; cada clip vertical con
   subtítulos y revisado.
4. **Ajustes sueltos:** `quitar_silencios`, `subtitular`, `color_video`, `voz_en_off` (con música y ducking).
5. **Revisión final** siempre con `revisar_video`: no se entrega un video sin revisar.

## Estándares por plataforma

| Destino | Formato | Duración | Volumen |
|---|---|---|---|
| TikTok / Reels / Shorts | 1080×1920 vertical | 15–60 s (gancho en 2 s) | −14 LUFS, pico ≤ −1 dB |
| YouTube | 1920×1080 | lo que pida el contenido | −14 LUFS |
| Clase / exposición | 1920×1080 | según la rúbrica | −16 LUFS, voz clara |

## Reglas de editor

- El primer segundo no puede ser silencio ni "hola, ¿cómo están?": empieza en la frase más fuerte.
- Subtítulos: 2–4 palabras por línea, resaltar la palabra que se dice, nunca en el 18 % inferior (lo tapa la app).
- Música 18–24 dB por debajo de la voz cuando se habla (el ducking lo hace solo).
- Color: un look consistente para toda la serie; guarda la LUT para reutilizarla.
- Cortes cada 2–4 s en redes; en clase, cortes solo para quitar errores.

## Lo que necesita la PC

ffmpeg (obligatorio), faster-whisper para transcribir (subtítulos y muletillas), YuNet de OpenCV para seguir la cara
(se descarga una vez, 230 KB) y Piper o la voz de Windows para voz en off. Si falta algo, la herramienta lo dice y lo
que no dependa de eso se hace igual.
