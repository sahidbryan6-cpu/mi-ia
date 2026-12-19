---
name: diagnostico
description: Revisa el estado de la PC y de Mi IA: Python, RAM, Ollama, llaves (sin mostrarlas), configuración y modo nube.
disable-model-invocation: true
---
Haz un diagnóstico sin cambiar nada y sin mostrar secretos.

1. `python --version` y si existe `.venv`.
2. RAM libre y los 8 procesos que más usan (PowerShell: `Get-Process | Sort-Object WS -Descending | Select-Object -First 8 Name, @{n='MB';e={[int]($_.WS/1MB)}}`).
3. `ollama ps` (¿hay modelos cargados ocupando RAM?).
4. ¿Hay llave? Solo sí/no: `[bool][Environment]::GetEnvironmentVariable('MI_IA_OPENROUTER_KEY','User')` (igual con
   `MI_IA_GITHUB_TOKEN`). Nunca imprimas el valor.
5. ¿Responde la página? `(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8765/).StatusCode` y, si falla, las
   últimas 20 líneas de `servidor.err.log`.
6. Configuración: lee `$env:USERPROFILE\.mi_ia\config.json` y di `motor`, modelos y repositorios (sin datos personales).
7. `python -c "from modo_pro.nube.ligero import memoria_del_proceso; print(memoria_del_proceso())"`.
8. Resume en una tabla: qué está bien, qué falta y el comando exacto para arreglar cada cosa.
