@echo off
chcp 65001 >nul
rem Apaga Mi IA (el servidor que corre en segundo plano) y libera la memoria del modelo
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'servidor\.py' -and $_.Name -match 'python' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
"%LOCALAPPDATA%\Programs\Ollama\ollama.exe" ps >nul 2>&1 && for /f "skip=1 tokens=1" %%m in ('"%LOCALAPPDATA%\Programs\Ollama\ollama.exe" ps') do "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" stop %%m >nul 2>&1
echo Mi IA está apagada.
timeout /t 2 >nul
