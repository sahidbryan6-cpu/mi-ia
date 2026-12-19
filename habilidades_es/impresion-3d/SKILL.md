---
name: impresion-3d
description: Diseñar piezas para impresora 3D (organizadores, cajas con tapa, soportes, ganchos, placas con texto) con medidas en milímetros, OpenSCAD y revisión del STL (malla cerrada, voladizos, tamaño de cama, gramos). Úsala cuando pidan algo para imprimir en 3D, un STL o una pieza.
palabras: [impresión 3d, imprimir en 3d, stl, openscad, pieza, soporte, organizador, caja con tapa, gancho, filamento, pla]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Piezas para impresión 3D

Una pieza bien diseñada **se imprime a la primera**: medidas correctas, paredes suficientes, holguras para que encaje y
sin voladizos imposibles. `pieza_3d` genera el .scad paramétrico, lo convierte a STL y lo revisa.

## Pasos

1. **Medidas del mundo real** (en mm): pide la medida del objeto que va dentro o al lado (celular, plumas, pared). Si no
   la hay, usa medidas típicas y dilo.
2. **Elige plantilla:** `organizador`, `caja_con_tapa`, `soporte_celular`, `gancho_pared`, `placa_con_texto`.
3. **Reglas de diseño (las valida la herramienta):**
   - Pared ≥ 1.2 mm (2 mm para piezas que cargan peso).
   - Holgura de encaje 0.15–0.6 mm (0.3 mm es lo normal en PLA).
   - Relieve de texto ≥ 0.8 mm y letra ≥ 5 mm.
   - Voladizos ≤ 45°; si no, soportes o girar la pieza.
4. `pieza_3d(plantilla, parametros, nombre)` → .scad + .stl + revisión.
5. Lee la revisión: dimensiones, malla cerrada, voladizos, si cabe en la cama (220×220×250 mm por defecto) y gramos.
6. **Entrega** con recomendaciones de impresión: orientación, relleno (15–20 % decorativo, 30–40 % funcional), capa
   0.2 mm, soportes sí o no.

## Si no hay OpenSCAD

La herramienta guarda el .scad y lo dice. Instalación: `winget install OpenSCAD.OpenSCAD`. Luego se repite la petición.

## Errores comunes

- Medidas internas confundidas con externas (la caja no le cabe al objeto): suma pared × 2 + holgura.
- Tapas sin holgura: no cierran.
- Texto muy fino: no se imprime.
- Piezas más grandes que la cama: divídelas.
