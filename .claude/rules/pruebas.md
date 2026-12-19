# Pruebas

- Todo cambio con su prueba en `pruebas_modo_pro/` (o `tests/` si es de la página o de `mi_ia/`). Corre al menos el
  archivo de pruebas de lo que tocaste y, antes de entregar, las dos suites: `python -m pytest -q pruebas_modo_pro` y
  `$env:PYTHONPATH = "."; python -m pytest -q tests`.
- Las pruebas no usan internet ni modelos reales: usan dobles (`OllamaFalso`, `GitHubFalso`, transcriptores de prueba).
- Si una prueba falla, lee el error completo y arregla la causa; no la borres ni la "afloje" sin decirlo.
- Las pruebas que necesitan programas que no están (Blender, LibreOffice, Chromium) se omiten solas: está bien.
- Reporta siempre el número exacto: "536 pasan, 0 fallan, 3 omitidas".
