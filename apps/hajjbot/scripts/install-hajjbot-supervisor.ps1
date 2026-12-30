# HajjBot SOVEREIGN v5.0 — Zero-UAC Current-User Scheduled Task Installer for hajjbotd (Solves K-01 & K-07)
$ErrorActionPreference = "Stop"
$TaskName = "HajjBot-Sovereign-Daemon"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$SupScript = Join-Path $Root "scripts\hajjbot-supervisor.ps1"
$FullUser = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$SupScript`""
$triggerRepeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 2) -RepetitionDuration (New-TimeSpan -Days 3650)
$principal = New-ScheduledTaskPrincipal -UserId $FullUser -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggerRepeat -Principal $principal -Settings $settings -Description "HajjBot SOVEREIGN v5.0 persistent hajjbotd (:8766) daemon + 2min self-heal watchdog (0-UAC)" -Force | Out-Null

# Start immediately via Task Scheduler (completely outside this shell's Job Object!)
Start-ScheduledTask -TaskName $TaskName
$resp = $null
for ($i = 0; $i -lt 10; $i++) {
    Start-Sleep -Milliseconds 600
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8766/api/status" -TimeoutSec 2
        if ($resp -and $resp.version) { break }
    } catch {}
}
if (-not $resp) { throw "hajjbotd :8766 did not become healthy within 6s after Start-ScheduledTask" }
Write-Output ("SUPERVISOR_INSTALLED_OK task={0} user={1} version={2} total_groups={3} elapsed_ms={4}" -f $TaskName, $FullUser, $resp.version, $resp.total_groups, $resp.elapsed_ms)
