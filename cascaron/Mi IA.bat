@echo off
rem Abre Mi IA en modo nube (el modelo piensa en GitHub Models; nada se carga en tu RAM).
cd /d "%~dp0\.."
set "PYTHONIOENCODING=utf-8"
rem Con .venv (instalar_cascaron.ps1) se usa ese; si no, el Python de Windows, que ya trae las bibliotecas de Office.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m modo_pro.terminal %*
  exit /b
)
where python >nul 2>nul || (
  echo No encontre Python. Instala el cascaron: powershell -ExecutionPolicy Bypass -File cascaron\instalar_cascaron.ps1
  pause
  exit /b 1
)
python -m modo_pro.terminal %*
