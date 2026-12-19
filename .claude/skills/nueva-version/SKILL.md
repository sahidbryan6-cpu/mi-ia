---
name: nueva-version
description: Integra una nueva versión del prompt maestro de Mi IA: lee lo nuevo, implementa por partes con pruebas y documenta.
argument-hint: "[archivo del prompt]"
disable-model-invocation: true
---
Integra una versión nueva del prompt maestro.

1. Lee la portada y la parte "lo que pidió el usuario" de `$ARGUMENTS`; lista lo nuevo respecto a lo instalado.
2. Haz un plan por bloques (módulo, pruebas, integración, documentación) y muéstralo.
3. Por cada bloque: implementa, escribe pruebas, corre la suite. No avances con pruebas rotas.
4. Las entregas usan otras carpetas: `pruebas/` es aquí `pruebas_modo_pro/`, `web/` es `web_llave/` y `ejemplos/` es
   `ejemplos_modo_pro/`. Fusiona a tres vías (base: la versión anterior de la entrega) para no perder cambios locales
   (la página HUD, OpenRouter). Haz antes una etiqueta `git tag antes-de-vN`. Actualiza `README.md`.
5. Reporta con el formato fijo y actualiza `CLAUDE.local.md`.
