# Forma de trabajar (detalle)

## Antes de tocar código
- Lee `CLAUDE.local.md` (dónde nos quedamos) y corre `git status` para ver si hay cambios sin guardar.
- Busca dónde vive lo que te piden (`modo_pro/…`) y lee la función completa y sus pruebas (`pruebas_modo_pro/test_*.py` o `tests/test_*.py`).
- Si la tarea es grande, escribe el plan en 3 a 8 pasos con la comprobación de cada uno y muéstralo antes de empezar.

## Mientras trabajas
- Cambios pequeños y en orden. Después de cada uno, corre sus pruebas. Si fallan, arregla antes de seguir.
- No cambies el comportamiento de algo que funciona sin una razón dicha. Si cambias una regla, ajusta su prueba y dilo.
- Si una herramienta o comando falla dos veces igual, **cambia de enfoque** (lee el error completo, busca la causa).
- No borres archivos del usuario. Si algo sobra, muévelo a una carpeta `_para_borrar` y avisa.

## Calidad que se espera
- Todo lo nuevo con prueba. Nombres en español como el resto del proyecto. Mensajes de error que digan qué hacer.
- Nada de "TODO" ni código a medias en una entrega. Si algo no se pudo, va en "No pude".
- Respeta los presupuestos de tokens (el modo nube tiene 8,000 por petición) y la RAM (nada pesado al arrancar).

## Al reportar
Formato fijo, corto:
- **Hice:** …
- **Comprobado:** pruebas que pasan (número), lo que mediste.
- **Supuse:** …
- **Falta / No pude:** … y el siguiente paso concreto.
