---
name: escena-3d-web
description: Escenas 3D interactivas para páginas web con Three.js (producto que gira, logo 3D, visor de modelos .glb, fondo 3D para una landing), probadas en un navegador real. Úsala cuando pidan 3D en una página web, un visor 3D o una animación 3D interactiva.
palabras: [three.js, 3d web, página 3d, visor 3d, glb, gltf, modelo 3d en la página, landing 3d, webgl]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Escena 3D para la web

Una escena web profesional **carga rápido, se ve bien en celular, respeta a quien no quiere animaciones y no se rompe
si el navegador no tiene WebGL**. La herramienta `pagina_3d` genera todo eso y lo prueba en Chromium.

## Pasos

1. Define el objetivo: producto que gira (tienda), logo (portada), visor de un .glb del usuario.
2. Describe la escena con las mismas plantillas del estudio (`catalogo_estudio`): objetos (`primitiva`, `revolucion` e
   `importar` solo .glb/.gltf), luz, fondo y `autogiro`. **Un logo o texto en 3D** no se arma en la página: créalo con
   `render_3d` (objeto `texto3d`), abre el .blend en Blender, *Archivo → Exportar → glTF 2.0 (.glb)* y luego impórtalo aquí.
3. `pagina_3d(escena, carpeta)` → genera index.html + escena.js + Three.js incluido (funciona sin internet) y lo prueba:
   cuadros por segundo, triángulos, llamadas de dibujo, errores de consola y una captura.
4. Revisa los números:
   - ≥ 30 cuadros/s en la prueba (en un celular será menos: apunta a ≥ 50 en la PC).
   - < 100,000 triángulos y < 50 llamadas para celulares.
   - 0 errores de consola.
5. Si va dentro de una página existente, explica cómo insertarla (un `<div id="escena">` y el script de módulo).

## Reglas de calidad

- Tamaño de los .glb: < 5 MB; comprime texturas a 1024–2048 px.
- Mapeo de tonos AgX y color sRGB (ya vienen en la plantilla) para que los colores coincidan con el diseño.
- `prefers-reduced-motion`: si el usuario lo pide, sin autogiro.
- Siempre un texto alternativo cuando no hay WebGL.
- Controles de órbita con límites: que no se pueda meter la cámara dentro del objeto.

## Errores comunes

- Modelos enormes exportados sin optimizar (la página tarda 20 s).
- Luz insuficiente: los materiales PBR se ven negros sin entorno (la plantilla usa RoomEnvironment).
- Abrir index.html con doble clic cuando importa .glb: algunos navegadores bloquean archivos locales; usa un servidor
  local (`python -m http.server`) o la opción incluida.
