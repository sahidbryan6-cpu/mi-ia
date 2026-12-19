---
nombre: video-procedural
descripcion: Videos con línea de tiempo, títulos, subtítulos y transiciones.
origen: adaptada de hyperframes, remotion-best-practices
---

# Video procedural

Adaptada de las skills hyperframes y remotion-best-practices.

1. Guion primero: lista de escenas con duración en segundos, texto en pantalla y transición entre escenas.
2. Tiempos racionales (cuadro/fps), nunca flotantes acumulados: a 30 fps, 2 s = 60 cuadros exactos.
3. Títulos legibles: mínimo 5 % de la altura del cuadro, contraste alto, margen de seguridad del 5 % en los bordes.
4. Transiciones cortas (8 a 15 cuadros); una sola familia de transición por video.
5. Subtítulos: SRT o VTT con líneas de máximo 42 caracteres y 2 líneas; usa js/herramientas/medios/subtitulos.js.
6. Codifica con WebCodecs (H.264 o VP9) y multiplexa; si el navegador no tiene WebCodecs, ofrece WebM con MediaRecorder.
7. Verifica: la duración final coincide con la suma de escenas (± 1 cuadro) y el primer y último cuadro se ven bien.
8. Nunca generes videos que imiten a personas reales o que parezcan registros auténticos.
