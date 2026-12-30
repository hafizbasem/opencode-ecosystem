param(
    [switch]$Restart
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$installer = Join-Path $root 'scripts\install-webpanel-task.ps1'
$port = 8765
$health = "http://127.0.0.1:$port/api/health"
function Test-Health { try { $r = Invoke-RestMethod -Uri $health -TimeoutSec 2; return ($r.ok -eq $true) } catch { return $false } }

if (-not $Restart -and (Test-Health)) {
    "HajjBot web panel zaten calisiyor: http://127.0.0.1:$port"
    exit 0
}

# OS-kalici HajjBot-WebPanel gorevi (veya WMI bagimsiz surec) uzerinden baslat/yeniden baslat
if (Test-Path -LiteralPath $installer) {
    $argsList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $installer)
    if ($Restart) { $argsList += '-Restart' }
    $raw = & powershell.exe @argsList
    if ($LASTEXITCODE -eq 0) {
        $obj = $null
        try { $obj = $raw | ConvertFrom-Json } catch {}
        if ($obj -and $obj.ok) {
            "HajjBot web panel basladi (OS-kalici $($obj.started_method)): http://127.0.0.1:$port (PID $($obj.pid))"
            exit 0
        }
    }
}

# Son yedek: dogrudan baslat
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$pidFile = Join-Path $logDir 'web.pid'
if (Test-Path $pidFile) { Remove-Item $pidFile -Force -ErrorAction SilentlyContinue }
$env:PYTHONPATH = (Join-Path $root 'src')
$env:HAJJBOT_ROOT = $root
$env:PYTHONIOENCODING = 'utf-8'
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
$out = Join-Path $logDir 'web.out.log'
$err = Join-Path $logDir 'web.err.log'
$p = Start-Process -FilePath $py -ArgumentList @('-X', 'utf8', '-m', 'hajjbot', 'web') -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
Set-Content -Path $pidFile -Value $p.Id -Encoding ASCII
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 400
    if (Test-Health) { "HajjBot web panel basladi: http://127.0.0.1:$port (PID $($p.Id))"; exit 0 }
}
"Baslatilamadi; logs\web.err.log dosyasina bakin."
exit 1
