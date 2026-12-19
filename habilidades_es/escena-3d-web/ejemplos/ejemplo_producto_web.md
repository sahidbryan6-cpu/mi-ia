# Ejemplo de trabajo bien hecho: producto que gira en la tienda

**Pedido:** «Pon mi botella verde en 3D girando en la página de la tienda.»

**Escena:** `revolucion` con el perfil de la botella (0.23 m de alto, aluminio anodizado #15803d) y tapa `cilindro`
de plástico mate; luz `producto_suave`; fondo color #f5f5f5; `autogiro` verdadero.

**Resultado de `pagina_3d`:** «bien · 32 cuadros/s · 3,074 triángulos · 5 llamadas · 0 errores» y una captura.

**Respuesta:**
> Listo en la carpeta **botella3d/** (index.html, escena.js y Three.js incluido; funciona sin internet).
> ✓ Comprobado en Chromium: 32 cuadros/s en la prueba sin tarjeta de video, 3,074 triángulos (muy ligero para celular),
> sin errores; si el visitante tiene activado "reducir movimiento", no gira.
> Para ponerla en tu página: copia `vendor/` y `escena.js` y agrega `<div id="escena"></div>` donde quieras la botella.
> Si quieres tu logo en 3D junto a ella, lo hago con `render_3d` y lo exportamos a .glb desde Blender.
