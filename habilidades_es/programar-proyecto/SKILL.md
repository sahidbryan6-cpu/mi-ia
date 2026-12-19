---
name: programar-proyecto
description: Programar con método profesional: entender el proyecto, planear cambios pequeños, escribir pruebas, ejecutar, corregir con la causa real y entregar con informe. Úsala para crear o arreglar código, scripts, apps o páginas con lógica.
palabras: [programa, codigo, arregla el error, bug, script, api, funcion, proyecto de programacion, refactoriza, agrega una funcion]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Programar un proyecto

## Antes de escribir código

1. **Leer el proyecto:**
   - `listar_carpeta` y el README;
   - cómo se ejecuta y cómo se prueba (package.json, requirements, pytest…);
   - el archivo `REGLAS.md` si existe.
2. **Reproducir el problema** (si es un error):
   - ejecuta el comando que falla y lee el error completo;
   - no adivines la causa.
3. **Plan corto:** qué archivos cambian y cómo se va a comprobar cada cambio.

## Mientras programas

- **Cambios pequeños**, uno a la vez, y probarlos.
- `reemplazar_en_archivo` con el texto **exacto** (cópialo de `leer_archivo`; si no lo encuentra, vuelve a leer).
- **Primero la prueba:** para un error, escribe una prueba que falle por ese error; luego arréglalo y la prueba debe pasar.
- Respeta el estilo del proyecto: nombres, formato, idioma de los comentarios.
- **Nada de secretos en el código:** claves y contraseñas van en variables de entorno.

## Cuando algo falla

1. Lee el mensaje completo; la línea importante suele estar al final.
2. Busca la **causa real**: ¿qué valor tenía la variable? ¿qué archivo faltaba?
3. Cambia de enfoque si el mismo arreglo falló dos veces.
4. **Nunca "arregles" una prueba** cambiándola para que pase, ni la borres, salvo que la prueba esté mal y lo expliques.

## Comprobar

- [ ] Las pruebas del proyecto pasan (`ejecutar_comando("python -m pytest -q")` o `npm test`).
- [ ] La sintaxis de los archivos tocados es válida.
- [ ] Revisión de seguridad: sin claves en el código, entradas del usuario validadas, consultas SQL con parámetros.
- [ ] El informe dice qué se cambió, qué se probó y qué no.

## Para tareas grandes

Usa el modo profesional (`/pro`): planea, ejecuta, verifica, corrige e informa, y se puede reanudar si se corta.
