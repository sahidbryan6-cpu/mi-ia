# Windows

- Comandos para el usuario: PowerShell, en bloque de código, uno por línea. Explica en una frase qué hace cada uno.
- Variables: `setx NOMBRE "valor"` es permanente pero solo aplica en terminales nuevas; `$env:NOMBRE = "valor"` solo en
  la actual. Para comprobar sin mostrar un secreto: `[bool][Environment]::GetEnvironmentVariable('MI_IA_OPENROUTER_KEY','User')`.
- Python: `python --version`; si no existe, `py --version`. Entorno del proyecto: `.venv\Scripts\python.exe`.
- Scripts `.ps1` bloqueados: `powershell -ExecutionPolicy Bypass -File ruta\script.ps1` (solo para ese script).
- Rutas: entre comillas si tienen espacios. `%USERPROFILE%` en CMD, `$env:USERPROFILE` en PowerShell.
- Acentos rotos en la consola: `$env:PYTHONUTF8 = "1"` y `chcp 65001`.
- RAM: `Get-Process | Sort-Object WS -Descending | Select-Object -First 8 Name, @{n='MB';e={[int]($_.WS/1MB)}}`.
- Ollama ocupa varios GB con un modelo cargado: `ollama ps` para ver, `ollama stop <modelo>` para sacarlo.
