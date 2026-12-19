---
nombre: animacion-web
descripcion: Animaciones de interfaz con propósito.
origen: adaptada de animate, emil-design-eng
---

# Animación de interfaz

Adaptada de las skills animate y emil-design-eng.

1. ¿Debe animarse? Solo si orienta (de dónde viene algo), da respuesta a una acción o comunica estado.
2. Anima solo transform y opacity; nunca width, height o top (provocan saltos).
3. Duraciones: 120–200 ms para respuestas, 200–350 ms para entradas; salidas más rápidas que entradas.
4. Curvas: ease-out para entrar, ease-in para salir; nunca linear en interfaz.
5. Interrumpible: una animación nueva debe poder cortar la anterior sin saltos.
6. Respeta prefers-reduced-motion: reduce a un desvanecido o quítala.
