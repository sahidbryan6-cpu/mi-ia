# 0002 · El modelo solo responde con pérdida de validación ≤ 3.5

**Contexto.** El 2026-12-14 se publicó el modelo `diminuto-20261214-p200` (pérdida de validación 5.90).
En la página respondía texto sin sentido e impedía el modo básico, que contesta bien con citas.

**Decisión.** El orquestador (`PERDIDA_MAXIMA_UTIL` en `js/workers/orquestador.worker.js`) solo usa
el modelo si `perdida_validacion` del manifiesto es ≤ 3.5. Si es mayor, sigue en modo básico y lo dice.
Quien quiera probarlo marca «Usar el modelo aunque siga en entrenamiento» en Ajustes.

**Consecuencias.** Un modelo poco entrenado nunca empeora las respuestas. Cambiar el umbral exige
medir antes la calidad en los bancos HON, CONV y PRG.

**Revisores.** Responsable del proyecto · fecha 2026-12-14.
