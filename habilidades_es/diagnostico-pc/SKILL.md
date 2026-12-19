---
name: diagnostico-pc
description: Revisar el estado de la PC (RAM, disco, CPU, procesos pesados, Ollama) y recomendar qué hacer para que Mi IA funcione mejor, sin cambiar nada sin permiso. Úsala cuando la PC esté lenta o antes de tareas pesadas.
palabras: [pc lenta, revisa mi pc, ram, memoria llena, disco lleno, diagnostico, por que va lento, ollama lento]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Diagnóstico de la PC

## Pasos

1. `/diagnostico` (o la herramienta de sistema) mide:
   - RAM libre;
   - disco libre;
   - CPU;
   - procesos que más memoria usan;
   - OneDrive;
   - si Ollama responde y qué modelos tiene cargados.
2. Interpreta los números para el usuario:

| Situación | Qué significa para Mi IA | Qué hacer |
|---|---|---|
| RAM libre < 2 GB | No cabe un modelo de 9B | Cerrar el navegador y otros programas, o usar `qwen3.5:4b` |
| Disco libre < 10 GB | No caben modelos nuevos ni temporales | Vaciar Descargas y la papelera, desinstalar lo que no use |
| OneDrive sincronizando | Usa CPU y disco | Pausar la sincronización mientras se trabaja |
| Ollama con dos modelos cargados | Usa el doble de RAM | `ollama stop <modelo>` o esperar a que se descargue solo |

3. Recomienda en orden de impacto y **pregunta antes** de cerrar programas o borrar algo.
4. Después de un cambio, vuelve a medir y muestra la diferencia.

## Configuración recomendada de Ollama en Windows

Variables de entorno (Panel de control → Variables de entorno del usuario), y reiniciar Ollama:
- `OLLAMA_CONTEXT_LENGTH=8192` (o 16384 con 16 GB de RAM o más);
- `OLLAMA_FLASH_ATTENTION=1` y `OLLAMA_KV_CACHE_TYPE=q8_0` (menos memoria con contexto largo);
- `OLLAMA_MAX_LOADED_MODELS=1` si hay poca RAM;
- `OLLAMA_KEEP_ALIVE=10m`.
