---
name: correo-y-github
description: Preparar correos (Gmail) y trabajar con GitHub (repositorios, commits, issues) con el permiso del usuario: borradores primero, nada se envía ni se publica sin confirmación. Úsala cuando pidan mandar un correo, subir un proyecto o revisar un repositorio.
palabras: [correo, gmail, manda un correo, borrador, github, sube el proyecto, commit, repositorio, pull request]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Correo y GitHub

## Regla de oro

**Borrador primero, envío solo con permiso.** Enviar un correo o publicar en GitHub no se puede deshacer, así que Mi IA:

1. prepara el borrador o el cambio;
2. lo muestra completo;
3. pide confirmación explícita;
4. envía o publica y confirma que se hizo.

## Correo

- **Asunto claro** con la acción o el tema ("Entrega práctica 3 — Redes, grupo 2-C").
- **Cuerpo:**
  - saludo;
  - para qué escribe, en la primera oración;
  - el detalle;
  - qué necesita del otro y para cuándo;
  - despedida.
- **Adjuntos:** confirma que existen y que son la versión correcta.
- El usuario inicia sesión en su cuenta él mismo. Mi IA nunca pide ni guarda contraseñas.

## GitHub

1. Revisar el estado: `git status`, `git diff`.
2. **Antes de subir**, comprobar que no se suben secretos (`.env`, claves, contraseñas). El modo profesional lo revisa.
3. Mensaje de commit que diga qué y por qué ("Agrega página de precios del gimnasio").
4. `git push` es una acción externa: pide permiso.
5. Si no hay `.gitignore`, crea uno adecuado (node_modules, .venv, .env, __pycache__).
