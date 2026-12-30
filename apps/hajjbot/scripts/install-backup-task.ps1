# HajjBot otomatik SQLite yedek + log rotasyon gorevi kurucusu (Item #8)
# Her 12 saatte bir kullanici oturumunda (UAC gerekmeden) `wa.ps1 maintain --tag auto` calistirir.
# Kullanim:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install-backup-task.ps1
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install-backup-task.ps1 -WhatIf
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install-backup-task.ps1 -Uninstall
param(
  [int]$IntervalHours = 12,
  [switch]$WhatIf,
  [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$taskName = 'HajjBot-AutoBackup'
$root = Split-Path -Parent $PSScriptRoot
$wa = Join-Path $root 'scripts\wa.ps1'

if ($Uninstall) {
  if ($WhatIf) {
    Write-Output (@{ ok = $true; dry_run = $true; action = 'uninstall'; task = $taskName } | ConvertTo-Json -Compress)
    exit 0
  }
  $out = (& schtasks.exe /Delete /TN $taskName /F 2>&1 | Out-String).Trim()
  Write-Output (@{ ok = ($LASTEXITCODE -eq 0); action = 'uninstall'; task = $taskName; detail = $out } | ConvertTo-Json -Compress)
  exit 0
}

$tr = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$wa`" maintain --tag auto"
if ($WhatIf) {
  Write-Output (@{
    ok = $true
    dry_run = $true
    task = $taskName
    interval_hours = $IntervalHours
    command = $tr
  } | ConvertTo-Json -Compress)
  exit 0
}

# UAC gerektirmeyen kullanici-duzeyi zamanlanmis gorev (schtasks /SC HOURLY /MO 12)
$createOut = (& schtasks.exe /Create /SC HOURLY /MO $IntervalHours /TN $taskName /TR $tr /F 2>&1 | Out-String).Trim()
$ok = ($LASTEXITCODE -eq 0)
$qOut = if ($ok) { (& schtasks.exe /Query /TN $taskName /FO LIST 2>&1 | Out-String).Trim() } else { '' }
$nextRun = ''
foreach ($ln in ($qOut -split "`r?`n")) {
  if ($ln -match 'Next Run Time:\s*(.+)$' -or $ln -match 'Sonraki.*:\s*(.+)$') {
    $nextRun = $Matches[1].Trim()
    break
  }
}
Write-Output (@{
  ok = $ok
  task = $taskName
  interval_hours = $IntervalHours
  next_run = $nextRun
  detail = $createOut
  command = $tr
} | ConvertTo-Json -Compress)
if (-not $ok) { exit 1 }
