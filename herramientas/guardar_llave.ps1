# Guarda llaves de proveedores de IA gratis SIN mostrarlas en pantalla ni escribirlas en archivos.
# Uso (en PowerShell, desde la carpeta de Mi IA):
#   powershell -ExecutionPolicy Bypass -File herramientas\guardar_llave.ps1                 (pregunta por todos)
#   powershell -ExecutionPolicy Bypass -File herramientas\guardar_llave.ps1 groq            (solo uno)
#   powershell -ExecutionPolicy Bypass -File herramientas\guardar_llave.ps1 groq,nvidia     (varios)
# Si no tienes la llave de alguno, solo presiona Enter y se lo salta.
# Las llaves quedan en las variables de entorno de tu usuario de Windows (como hace setx). Luego reinicia Mi IA
# (detener.bat y después iniciar.bat). Nunca pegues una llave en el chat.
param([string[]]$Proveedor = @("groq", "nvidia", "gemini", "mistral", "cohere"))

$datos = [ordered]@{
    "groq"       = @{ vars = @("MI_IA_GROQ_KEY");    donde = "https://console.groq.com/keys  (Create API Key)" }
    "nvidia"     = @{ vars = @("MI_IA_NVIDIA_KEY");  donde = "https://build.nvidia.com  (inicia sesión -> Get API Key)" }
    "gemini"     = @{ vars = @("MI_IA_GEMINI_KEY");  donde = "https://aistudio.google.com/apikey  (Create API key)" }
    "mistral"    = @{ vars = @("MI_IA_MISTRAL_KEY"); donde = "https://console.mistral.ai/api-keys  (plan gratis -> Create new key)" }
    "cohere"     = @{ vars = @("MI_IA_COHERE_KEY");  donde = "https://dashboard.cohere.com/api-keys  (Trial key, uso personal)" }
    "openrouter" = @{ vars = @("MI_IA_OPENROUTER_KEY", "OPENROUTER_API_KEY"); donde = "https://openrouter.ai/settings/keys" }
}

$Proveedor = $Proveedor | ForEach-Object { $_ -split "," } | Where-Object { $_.Trim() }
foreach ($p in $Proveedor) {
    $p = $p.Trim().ToLower()
    if (-not $datos.Contains($p)) { Write-Host "No conozco '$p'. Usa: $($datos.Keys -join ', ')"; continue }
    Write-Host ""
    Write-Host "== $p ==  Crea tu llave gratis en: $($datos[$p].donde)"
    Write-Host "Pégala aquí (no se verá) y presiona Enter. Si no la tienes, solo presiona Enter:"
    $segura = Read-Host -AsSecureString
    $puntero = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($segura)
    try { $llave = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($puntero).Trim() }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($puntero) }
    if ($llave.Length -eq 0) { Write-Host "Me salto $p."; continue }
    if ($llave.Length -lt 20) { Write-Host "Eso no parece una llave (muy corta). No guardé $p."; $llave = $null; continue }
    foreach ($v in $datos[$p].vars) {
        [Environment]::SetEnvironmentVariable($v, $llave, "User")
        Write-Host "$v guardada: $([bool][Environment]::GetEnvironmentVariable($v, 'User'))"
    }
    $llave = $null
}
Write-Host ""
Write-Host "Listo. Reinicia Mi IA (detener.bat y luego iniciar.bat) para que use las llaves nuevas."
Read-Host "Presiona Enter para cerrar"
