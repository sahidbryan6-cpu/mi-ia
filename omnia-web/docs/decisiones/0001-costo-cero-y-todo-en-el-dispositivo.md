# 0001 · Costo cero y todo en el dispositivo

**Contexto.** La edición web debe poder usarla cualquier estudiante sin pagar ni entregar sus datos (Partes 67 y 68).

**Decisión.** Página estática, modelo y memoria en el dispositivo, solo niveles gratuitos con su
alternativa documentada en `docs/servicios.json`, y ninguna biblioteca cargada desde otros dominios
(todo en `vendor/`). La memoria solo sale del dispositivo cifrada y hacia el almacenamiento del propio usuario.

**Consecuencias.** El modelo es pequeño. Cualquier propuesta que implique pagar, un servidor del
proyecto o enviar datos personales necesita una nueva decisión registrada aquí.

**Revisores.** Responsable del proyecto · fecha 2026-12-14.
