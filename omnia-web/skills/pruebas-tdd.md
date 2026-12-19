---
nombre: pruebas-tdd
descripcion: Programar guiado por pruebas: rojo, verde, refactorizar.
origen: adaptada de test-driven-development
---

# Pruebas primero (TDD)

Adaptada de la skill test-driven-development.

1. Descubre la herramienta de pruebas del proyecto (node --test, pytest, vitest) antes de escribir nada.
2. ROJO: escribe una prueba pequeña que describa el comportamiento y comprueba que falla por la razón correcta.
3. VERDE: escribe el código mínimo para que pase.
4. REFACTORIZA con las pruebas en verde.
5. Para un bug: primero la prueba que lo reproduce (patrón "demuéstralo").
6. Buenas pruebas: nombre descriptivo, patrón Preparar-Actuar-Comprobar, un concepto por prueba, prueban estado y no detalles internos, preferir implementaciones reales a simulaciones.
7. Ejecuta las pruebas en el worker de código aislado y muestra el resultado real (cuántas pasan y cuántas fallan).
