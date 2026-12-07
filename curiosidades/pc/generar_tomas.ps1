# Lanza generar_tomas.py con Chatterbox en el PC: un proceso, prioridad BelowNormal.
# Uso: powershell -File generar_tomas.ps1 -Carpeta C:\Users\pc\tomas_<slug>
# Antes de lanzarlo, toma el cerrojo /workspace/gpu_lock en la caja (holder.txt).
param([Parameter(Mandatory = $true)][string]$Carpeta)
$ErrorActionPreference = 'Continue'
(Get-Process -Id $PID).PriorityClass = 'BelowNormal'
if (Get-Process python -ErrorAction SilentlyContinue) { 'Hay otro python en marcha: no se lanza (un proceso cada vez).'; exit 2 }
Set-Location $Carpeta
$env:HF_HOME = 'C:\TTS_tests\hf-cache'
$env:PYTHONIOENCODING = 'utf-8'
Remove-Item tomas.done, tomas.fail -ErrorAction SilentlyContinue
$p = Start-Process -FilePath 'C:\TTS_tests\chatterbox\Scripts\python.exe' `
  -ArgumentList @('generar_tomas.py', 'frases.json', 'out') -WorkingDirectory $Carpeta `
  -PassThru -WindowStyle Hidden -RedirectStandardOutput "$Carpeta\tomas.log" -RedirectStandardError "$Carpeta\tomas.err"
Start-Sleep -Seconds 2
try { $p.PriorityClass = 'BelowNormal' } catch {}
"pid $($p.Id) $(Get-Date -Format o)" | Out-File "$Carpeta\tomas.pid"
