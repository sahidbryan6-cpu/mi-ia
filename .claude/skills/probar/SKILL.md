---
name: probar
description: Corre las pruebas de Mi IA (todas o las de un archivo) y resume el resultado con números.
argument-hint: "[archivo-de-pruebas]"
disable-model-invocation: true
---
Corre las pruebas y reporta con números.

1. Si `$ARGUMENTS` trae un archivo (por ejemplo `pruebas_modo_pro/test_nube.py`), corre `python -m pytest -q $ARGUMENTS`.
   Si no, corre `python -m pytest -q pruebas_modo_pro` (unos 9 minutos) y
   `$env:PYTHONPATH = "."; python -m pytest -q tests` (la página).
2. Si alguna falla: muestra el nombre de la prueba y las 10 líneas clave del error, explica la causa probable y
   propone el arreglo. No cambies la prueba para que pase sin decirlo.
3. Reporta: "N pasan, M fallan, K omitidas" y, si hubo omitidas, qué programa faltó (Blender, LibreOffice, Chromium…).
