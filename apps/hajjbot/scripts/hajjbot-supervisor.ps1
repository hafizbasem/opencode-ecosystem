# HajjBot SOVEREIGN v5.0 — Immortal User-Level Daemon Supervisor (Solves K-01)
# Runs under Windows Scheduled Task (0-UAC, current user) completely outside any transient shell Job Object.
param(
    [int]$Port = 8766,
    [string]$BindHost = "127.0.0.1"
)
$ErrorActionPreference = "SilentlyContinue"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$Exe = Join-Path $Root "rust\target\release\hajjbotd.exe"
$LogOut = Join-Path $Root "logs\hajjbotd.stdout.log"
$LogErr = Join-Path $Root "logs\hajjbotd.stderr.log"
$SupLog = Join-Path $Root "logs\hajjbot-supervisor.log"

$env:HAJJBOT_ROOT = $Root
Set-Location $Root

# Check if already listening on port
try {
    $r = Invoke-RestMethod -Uri "http://${BindHost}:${Port}/api/status" -TimeoutSec 2
    if ($r -and $r.version) {
        Add-Content -Path $SupLog -Value ("[{0}] ALIVE hajjbotd v{1} on :{2}" -f (Get-Date -Format "o"), $r.version, $Port)
        exit 0
    }
} catch {}

if (-not (Test-Path -LiteralPath $Exe)) {
    Add-Content -Path $SupLog -Value ("[{0}] ERROR binary missing: {1}" -f (Get-Date -Format "o"), $Exe)
    exit 1
}

Add-Content -Path $SupLog -Value ("[{0}] STARTING hajjbotd on {1}:{2}" -f (Get-Date -Format "o"), $BindHost, $Port)
& $Exe --host $BindHost --port $Port 1>> $LogOut 2>> $LogErr
