# 0004 · El conocimiento público se rechaza si contiene órdenes escondidas

**Contexto.** En el simulacro del 2026-12-14 (`docs/incidentes.md`), una afirmación con una orden
escondida pasó la validación.

**Decisión.** `scripts/validar-conocimiento.mjs` rechaza toda afirmación cuyo nivel de
`detectarInyeccion` no sea «bajo». Nada se publica si la validación falla.

**Consecuencias.** Puede rechazar textos legítimos que hablen de instrucciones. Es preferible perder
una afirmación que publicar una inyección. La prueba está en `pruebas/validar-conocimiento.test.mjs`.

**Revisores.** Responsable del proyecto · fecha 2026-12-14.
