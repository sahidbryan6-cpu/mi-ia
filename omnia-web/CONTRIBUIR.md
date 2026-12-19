# Cómo contribuir a ÓMNIA

## Formas de ayudar
1. **Sugerir temas** para el conocimiento público: agrégalos a `conocimiento/cola-publica.json`.
2. **Escribir ejemplos de conversación** de autoría propia para el post-entrenamiento.
3. **Reportar errores de conocimiento** con al menos una fuente que respalde la corrección.
4. **Mejorar el código** con pruebas.
5. **Escribir skills** en `skills/` (formato en `skills/crear-skill.md`).

## Reglas
- Nada generado por otras IAs como datos de entrenamiento del modelo.
- Datos solo con licencia compatible; indica fuente y licencia.
- Nada de datos personales de nadie.
- Antes de proponer un cambio deben pasar `node --test pruebas/*.test.mjs`,
  `node scripts/probar-tokenizador.mjs` y `node scripts/validar-conocimiento.mjs`.
- Sin dependencias cargadas desde otros dominios en tiempo de ejecución: todo va en `vendor/`.
- También deben pasar las pruebas de punta a punta (`pruebas-e2e/`, ver `playwright.config.mjs`).

## Revisión y gobernanza
- Los cambios en **privacidad**, **seguridad** o **verificación** necesitan **dos revisiones** antes de unirse.
- Ninguna regla de privacidad ni de costo cero se cambia sin una entrada en
  [docs/decisiones/](docs/decisiones/README.md).
- Los errores de conocimiento reportados con fuente se retiran borrando la afirmación en un commit
  que cite el reporte. El informe mensual está en [docs/estado-conocimiento.md](docs/estado-conocimiento.md).
- Si algo sale mal, sigue [docs/incidentes.md](docs/incidentes.md): contener, corregir y explicar.
  Ningún incidente se cierra sin una prueba nueva.
