---
name: publicar-seguro
description: Publica cambios en el repositorio público de Mi IA con la guardia de privacidad y permiso explícito.
argument-hint: "[mensaje del commit]"
disable-model-invocation: true
---
Publica sin filtrar nada personal.

1. `git status` y `git diff --stat`: muestra qué cambió.
2. Corre la guardia: `python -m modo_pro.nube.repositorio .`. Si rechaza algo, **detente** y explica qué y por qué.
3. Corre `python -m pytest -q pruebas_modo_pro` y `$env:PYTHONPATH = "."; python -m pytest -q tests`. Si falla algo, detente.
4. Muestra el resumen y pregunta: "¿Publico estos cambios en el repositorio público?". Solo con un sí claro:
   `git add` de los archivos revisados (nunca `git add -A` a ciegas), `git commit -m "$ARGUMENTS"`, `git push`.
5. Después del push, revisa que la acción "Revisión de privacidad" pase en GitHub.
