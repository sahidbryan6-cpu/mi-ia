---
nombre: rendimiento-web
descripcion: Medir y mejorar la velocidad de páginas y programas.
origen: adaptada de performance-optimization
---

# Rendimiento

Adaptada de la skill performance-optimization.

1. Mide antes de cambiar: tiempo de carga, LCP, INP, CLS, tamaño de los archivos, tokens por segundo del motor (js/medir.js).
2. Encuentra el cuello de botella real con el perfilador; no optimices a ciegas.
3. Web: imágenes con tamaño correcto y formato moderno, carga diferida, JavaScript dividido y cargado bajo demanda, sin bloquear el hilo principal (usa workers).
4. Datos: índices en las consultas frecuentes, sin N+1, paginación.
5. Algoritmos: revisa la complejidad (O grande) antes de micro-optimizar.
6. Vuelve a medir y reporta antes/después con números.
