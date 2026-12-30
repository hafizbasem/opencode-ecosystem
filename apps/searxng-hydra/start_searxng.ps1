$ErrorActionPreference = "Stop"
$dir = "C:\COMPUTERUSEAGENT\searxng-local"
$py = "$dir\.venv\Scripts\python.exe"
$srv = "$dir\searx_hydra_server.py"
$logOut = "$dir\searx_hydra.log"
$logErr = "$dir\searx_hydra.err.log"

# Stop any stale instance on port 8888
$existing = Get-NetTCPConnection -LocalPort 8888 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
  foreach ($c in $existing) {
    try { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue } catch {}
  }
  Start-Sleep -Milliseconds 600
}

# Register immortal 0-UAC Windows Scheduled Task (AtLogOn + immediate start)
$taskName = "HajjBot-SearXNG-8888"
$action = New-ScheduledTaskAction -Execute $py -Argument "`"$srv`"" -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 365)
try {
  Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
} catch {
  Write-Output "TASK_REG_WARN: $($_.Exception.Message)"
}

Start-Process -FilePath $py -ArgumentList "`"$srv`"" -WorkingDirectory $dir -WindowStyle Hidden -RedirectStandardOutput $logOut -RedirectStandardError $logErr

for ($i = 0; $i -lt 15; $i++) {
  Start-Sleep -Milliseconds 500
  try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:8888/health" -TimeoutSec 2
    if ($h.ok) {
      Write-Output ("SEARX_HYDRA_UP: " + ($h | ConvertTo-Json -Compress))
      exit 0
    }
  } catch {}
}
Write-Error "SEARX_HYDRA_FAILED_TO_START"
exit 1
