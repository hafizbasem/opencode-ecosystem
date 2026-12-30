$root = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $root 'logs\web.pid'
if (Test-Path $pidFile) {
    $procId = (Get-Content $pidFile | Select-Object -First 1).Trim()
    try {
        Stop-Process -Id ([int]$procId) -Force -ErrorAction Stop
        "Durduruldu (PID $procId)"
    } catch {
        "PID $procId zaten calismiyor olabilir"
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
} else {
    "PID dosyasi yok (web\web.pid)"
}
