---
name: liberar-ram
description: Libera la RAM de la PC: saca modelos de Ollama de la memoria y muestra qué más ocupa memoria.
disable-model-invocation: true
---
Libera memoria sin cerrar nada del usuario sin preguntar.

1. Muestra RAM libre y los procesos que más usan.
2. `ollama ps`; si hay modelos cargados y Mi IA está en modo nube, pide permiso y corre `ollama stop <modelo>`.
3. Si el usuario quiere, ofrece `cascaron\liberar_memoria.ps1` y explica cómo quitar Ollama del inicio de Windows.
4. Vuelve a medir la RAM y reporta cuánto se liberó.
