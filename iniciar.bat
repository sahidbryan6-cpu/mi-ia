@echo off
chcp 65001 >nul
title Mi IA
cd /d "%~dp0"
rem Enciende Ollama (el cerebro conversacional) si no está encendido
tasklist /FI "IMAGENAME eq ollama.exe" | find /I "ollama.exe" >nul || start "" /B "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve

rem Si Mi IA ya está encendida, solo abre la página
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8765/ | Out-Null; exit 0 } catch { exit 1 }" && goto abrir

echo Encendiendo Mi IA en segundo plano...
rem Sin ventana: cerrar algo por accidente ya no la apaga. Registro en servidor.log y servidor.err.log
powershell -NoProfile -Command "$env:PYTHONIOENCODING='utf-8'; Start-Process python -ArgumentList '-u','servidor.py' -WorkingDirectory '%CD%' -RedirectStandardOutput '%CD%\servidor.log' -RedirectStandardError '%CD%\servidor.err.log' -WindowStyle Hidden"

set /a intentos=0
:esperar
timeout /t 2 /nobreak >nul
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8765/ | Out-Null; exit 0 } catch { exit 1 }" && goto abrir
set /a intentos+=1
if %intentos% lss 45 goto esperar
echo.
echo No pude encender Mi IA. Revisa servidor.err.log en esta carpeta.
pause
exit /b 1

:abrir
start "" http://localhost:8765/
exit /b 0
