---
name: instalar-mi-ia
description: Instala o actualiza Mi IA en Windows paso a paso (cascarón, dependencias, modo nube) comprobando cada paso.
argument-hint: "[carpeta]"
disable-model-invocation: true
---
Instala Mi IA con el usuario, paso a paso. Antes de instalar paquetes o programas, pide permiso.

1. Comprueba Python 3.11+ y que la carpeta tenga `modo_pro/` y `cascaron/`.
2. Pide permiso y corre `powershell -ExecutionPolicy Bypass -File cascaron\instalar_cascaron.ps1`.
3. Si falta la llave de OpenRouter, explica cómo crearla en https://openrouter.ai/settings/keys (cuenta gratis, sin
   tarjeta) y guárdala con una ventana aparte que la pida con `Read-Host -AsSecureString`, en `MI_IA_OPENROUTER_KEY`
   y `OPENROUTER_API_KEY`. **Nunca** le pidas que te pegue la llave.
4. Corre `python -m pytest -q pruebas_modo_pro/test_nube.py pruebas_modo_pro/test_openrouter.py pruebas_modo_pro/test_mente.py` para comprobar la instalación.
5. Abre Mi IA (`cascaron\Mi IA.bat`) y pídele que escriba `/nube`; debe nombrar un modelo de OpenRouter (por ejemplo `nemotron`)
   y decir que no carga nada en tu RAM. En la página, el medidor «Modelo» también lo muestra.
6. Si la RAM sigue alta, ofrece `/liberar-ram`.
7. Anota en `CLAUDE.local.md` qué quedó instalado y qué falta.
