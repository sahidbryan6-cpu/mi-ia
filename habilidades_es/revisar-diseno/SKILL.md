---
name: revisar-diseno
description: Revisar el diseño de una página o pantalla: contraste, tamaño de botones, jerarquía visual, espaciado, versión móvil y accesibilidad, con mediciones reales. Úsala cuando pidan revisar, criticar o mejorar cómo se ve algo.
palabras: [revisa el diseño, como se ve, mejora el diseño, contraste, accesibilidad, se ve feo, critica visual, version movil]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Revisar diseño

Una revisión de diseño útil **mide** y dice qué cambiar exactamente.

## Qué medir (el área de diseño del modo profesional lo hace)

- **Contraste** del texto sobre su fondo: 4.5:1 mínimo (3:1 en texto grande).
- **Tamaño de objetivos táctiles:** 44×44 px mínimo.
- **Ancho de línea** de texto: 45 a 80 caracteres.
- **Jerarquía:** un solo elemento principal por pantalla; títulos claramente más grandes.
- **Espaciado** consistente (múltiplos de 4 u 8 px).
- **Móvil:** captura a 390 px; nada se corta ni se encima.

## Pasos

1. Captura la página en escritorio (1280 px) y móvil (390 px).
2. Mira las capturas con `ver_imagen` y pide una crítica concreta.
3. Mide contraste y tamaños.
4. Lista los problemas por gravedad: **bloquea uso** → **dificulta** → **estético**.
5. Para cada problema: dónde está, qué medida tiene y qué valor debe tener ("botón 'Inscribirme' de 30×30 px → 44×44 px").
6. Si te piden arreglarlo, cambia el CSS y vuelve a capturar para comprobar.

## Para crear algo nuevo con buen diseño

Carga `usar_habilidad("frontend-design")` para elegir una dirección visual con intención.
