# HajjBot Web Panel (127.0.0.1:8765) — OS-Kalici Baslatici (v2.23.0)
# HajjBot-WebPanel Windows Scheduled Task tarafindan bagimsiz oturumda calistirilir.
# Agent oturumu kapansa dahi 7/24 canli kalir; tekil port/PID korumali ve log rotasyonludur.
$ErrorActionPreference = 'SilentlyContinue'

$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$daemonLog = Join-Path $logDir 'web-daemon.log'
$outLog = Join-Path $logDir 'web.out.log'
$errLog = Join-Path $logDir 'web.err.log'
$pidFile = Join-Path $logDir 'web.pid'
$port = 8765
$healthUrl = "http://127.0.0.1:$port/api/health"

# >2 MB log rotasyonu
foreach ($lf in @($daemonLog, $outLog, $errLog)) {
    try {
        if (Test-Path -LiteralPath $lf) {
            $fi = Get-Item -LiteralPath $lf -ErrorAction Stop
            if ($fi.Length -gt 2097152) {
                $bak = $lf + '.1'
                if (Test-Path -LiteralPath $bak) { Remove-Item -LiteralPath $bak -Force -ErrorAction SilentlyContinue }
                Move-Item -LiteralPath $lf -Destination $bak -Force -ErrorAction SilentlyContinue
            }
        }
    } catch {}
}

function Write-DaemonLog([string]$msg) {
    $line = "{0} [web-daemon] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
    Add-Content -LiteralPath $daemonLog -Value $line -Encoding UTF8
}

function Test-PanelHealth {
    try {
        $r = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
        return ($r -and $r.ok -eq $true)
    } catch {
        return $false
    }
}

# Zaten saglikli calisiyorsa ikinci kopyayi baslatma
if (Test-PanelHealth) {
    $existing = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($existing -and $existing.OwningProcess -gt 4) {
        Set-Content -LiteralPath $pidFile -Value $existing.OwningProcess -Encoding ASCII
        Write-DaemonLog "Zaten calisiyor (PID=$($existing.OwningProcess)); cikiliyor."
    }
    exit 0
}

# Eski/takili port 8765 dinleyicilerini temizle
for ($i = 0; $i -lt 4; $i++) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if (-not $conns) { break }
    foreach ($c in $conns) {
        if ($c.OwningProcess -gt 4) {
            Write-DaemonLog "Eski port $port dinleyicisi durduruluyor PID=$($c.OwningProcess)"
            Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
    Start-Sleep -Milliseconds 300
}

$env:PYTHONPATH = (Join-Path $root 'src')
$env:HAJJBOT_ROOT = $root
$env:PYTHONIOENCODING = 'utf-8'

$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $py = $cmd.Source }
}
if (-not $py -or -not (Test-Path -LiteralPath $py)) {
    Write-DaemonLog "HATA: Python bulunamadi!"
    exit 1
}

# Fail-closed auth_required aktifse token dosyasi garanti altina alinir
$tokFile = Join-Path $root 'data\web.token'
if (-not $env:HAJJBOT_WEB_TOKEN -and -not (Test-Path -LiteralPath $tokFile)) {
@'
from hajjbot import config, web
if (config.CONFIG.get("web") or {}).get("auth_required"):
    web.ensure_web_token()
'@ | & $py -X utf8 - 2>$null
}

Set-Location -LiteralPath $root
Write-DaemonLog "HajjBot Web Panel baslatiliyor ($py -X utf8 -m hajjbot web)..."
$proc = Start-Process -FilePath $py -ArgumentList @('-X', 'utf8', '-m', 'hajjbot', 'web') -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
if ($proc -and $proc.Id) {
    Set-Content -LiteralPath $pidFile -Value $proc.Id -Encoding ASCII
    Write-DaemonLog "Python Web Panel PID=$($proc.Id) baslatildi; bekleniyor..."
    Wait-Process -Id $proc.Id -ErrorAction SilentlyContinue
    Write-DaemonLog "Python Web Panel PID=$($proc.Id) cikti (ExitCode=$($proc.ExitCode))."
    exit $proc.ExitCode
}
Write-DaemonLog "HATA: Start-Process basarisiz oldu."
exit 1
