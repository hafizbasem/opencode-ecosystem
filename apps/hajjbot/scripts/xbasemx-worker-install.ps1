# HajjBot v6.0 — One-Command Remote Worker Installer for XBASEMX (100.x.x.x) or Secondary Nodes
# Starts HMAC-SHA256 authenticated `hj.exe worker --host 0.0.0.0 --port 8767` as a persistent 0-UAC Windows Task!
param(
    [int]$Port = 8767,
    [string]$Secret = $env:HAJJBOT_WORKER_SECRET
)
$ErrorActionPreference = "Stop"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$Hj = Join-Path $Root "rust\target\release\hj.exe"
if (-not (Test-Path -LiteralPath $Hj)) { throw "hj.exe not found at $Hj" }
if ([string]::IsNullOrWhiteSpace($Secret)) {
    $secPath = Join-Path $Root "data\worker.secret"
    if (Test-Path -LiteralPath $secPath) {
        $Secret = (Get-Content -LiteralPath $secPath -Raw).Trim()
    } else {
        $Secret = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
        Set-Content -LiteralPath $secPath -Value $Secret -Encoding ASCII
    }
}
$TaskName = "HajjBot-Worker-$Port"
$Action = New-ScheduledTaskAction -Execute $Hj -Argument "worker --host 0.0.0.0 --port $Port --secret $Secret" -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName
Start-Sleep -Seconds 2
$h = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3
Write-Output ("[WORKER-OK] {0} listening on :{1} -> node={2}, offload_ready={3}" -f $TaskName, $Port, $h.node, $h.offload_ready)
