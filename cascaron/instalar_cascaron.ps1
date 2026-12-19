# Instala el cascarón de Mi IA: un entorno de Python pequeño, sin modelos locales.
# Uso (en PowerShell, dentro de la carpeta de Mi IA):  powershell -ExecutionPolicy Bypass -File cascaron\instalar_cascaron.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

Write-Host "1/4 Revisando Python..."
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { Write-Host "No encontré Python. Instálalo desde python.org (marca 'Add python.exe to PATH') y vuelve a correr esto."; exit 1 }
python -c "import sys; assert sys.version_info >= (3, 11), 'Necesitas Python 3.11 o más nuevo'"

Write-Host "2/4 Creando el entorno .venv (solo la primera vez)..."
if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip --quiet
& .\.venv\Scripts\python.exe -m pip install -r cascaron\requisitos_cascaron.txt --quiet

Write-Host "3/4 Activando el motor de la nube (OpenRouter, modelos gratis) en tu configuración..."
& .\.venv\Scripts\python.exe -c "from modo_pro.nucleo.config import Config; c = Config.cargar(); c.motor = 'openrouter'; print('Configuración:', c.guardar())"

Write-Host "4/4 Revisando la llave..."
$llave = $env:MI_IA_OPENROUTER_KEY
if (-not $llave) { $llave = [Environment]::GetEnvironmentVariable('MI_IA_OPENROUTER_KEY', 'User') }
if (-not $llave) {
  Write-Host "Falta tu llave. Crea una cuenta gratis en openrouter.ai, luego una llave en openrouter.ai/settings/keys"
  Write-Host "y guárdala con:  setx MI_IA_OPENROUTER_KEY `"tu_llave`"   (luego reinicia Mi IA). Nunca la pegues en el chat."
} else {
  Write-Host "Llave encontrada."
}
Write-Host "(GitHub Models se retiró el 30 de julio de 2026; ya no hace falta un token de GitHub para pensar."
Write-Host " Para los repositorios, Mi IA usa tu sesión de «gh auth login».)"
Write-Host ""
Write-Host "Listo. Abre 'Mi IA.bat'. Si Ollama se abre solo con Windows y ya no lo usas, corre cascaron\liberar_memoria.ps1."
