# Libera la RAM que usa Ollama cuando Mi IA ya trabaja en la nube.
# No borra modelos ni datos: solo los saca de la memoria y cierra Ollama. Puedes volver a abrirlo cuando quieras.
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) {
  $cargados = ollama ps 2>$null | Select-Object -Skip 1 | ForEach-Object { ($_ -split '\s+')[0] } | Where-Object { $_ }
  foreach ($m in $cargados) { Write-Host "Sacando de la memoria: $m"; ollama stop $m }
}
$procesos = Get-Process -Name "ollama", "ollama app" -ErrorAction SilentlyContinue
if ($procesos) {
  $respuesta = Read-Host "¿Cierro Ollama por completo? (s/n)"
  if ($respuesta -eq "s") { $procesos | Stop-Process; Write-Host "Ollama cerrado." }
}
Write-Host "Para que no se abra solo con Windows: Administrador de tareas -> Inicio -> Ollama -> Deshabilitar."
