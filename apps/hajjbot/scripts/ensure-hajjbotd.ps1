# HajjBot APEX-FLEET v4.6 — Zero-UAC hajjbotd Watchdog (scripts/ensure-hajjbotd.ps1)
param(
    [int]$Port = 8766,
    [string]$BindHost = "127.0.0.1",
    [switch]$Restart
)
$ErrorActionPreference = "Stop"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$Exe = Join-Path $Root "rust\target\release\hajjbotd.exe"
$LogOut = Join-Path $Root "logs\hajjbotd.stdout.log"
$LogErr = Join-Path $Root "logs\hajjbotd.stderr.log"

if (-not (Test-Path $Exe)) {
    throw "hajjbotd.exe not found at $Exe"
}

if ($Restart) {
    Get-Process -Name "hajjbotd" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 400
}

$alive = $false
try {
    $resp = Invoke-RestMethod -Uri "http://${BindHost}:${Port}/api/status" -TimeoutSec 2
    if ($resp -and $resp.version) { $alive = $true }
} catch { $alive = $false }

if (-not $alive) {
    $env:HAJJBOT_ROOT = $Root
    Start-Process -FilePath $Exe -ArgumentList @("--host", $BindHost, "--port", "$Port") `
        -WorkingDirectory $Root -WindowStyle Hidden `
        -RedirectStandardOutput $LogOut -RedirectStandardError $LogErr
    Start-Sleep -Milliseconds 1200
    $resp = Invoke-RestMethod -Uri "http://${BindHost}:${Port}/api/status" -TimeoutSec 3
    Write-Output ("STARTED hajjbotd v{0} on http://{1}:{2} (total_groups={3})" -f $resp.version, $BindHost, $Port, $resp.total_groups)
} else {
    Write-Output ("ALIVE hajjbotd v{0} on http://{1}:{2} (total_groups={3})" -f $resp.version, $BindHost, $Port, $resp.total_groups)
}
