---
name: cerrar-sesion
description: Al terminar una sesión, actualiza CLAUDE.local.md con lo hecho, decisiones y pendientes (sin datos personales sensibles).
disable-model-invocation: true
---
Actualiza la memoria privada del proyecto, `CLAUDE.local.md` (no se sube al repositorio).

Estructura del archivo (créalo si no existe a partir de `CLAUDE.local.ejemplo.md`):
- `## Dónde nos quedamos` (3 a 6 líneas)
- `## Pendientes` (lista con fecha)
- `## Decisiones` (lista con fecha y por qué)
- `## Historial` (una línea por sesión: fecha, qué se hizo, pruebas que pasan)

Reglas: máximo 80 líneas (resume el historial viejo en una línea por mes); sin tokens, contraseñas ni datos personales
sensibles; escribe hechos comprobados, no planes vagos. Al final, di en una línea qué actualizaste.
