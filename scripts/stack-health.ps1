# Birlesik C:\COMPUTERUSEAGENT Yigin Saglik Kontrolu v2.24 (OpenCode + AjanInfra + HajjBot + Browse + Chrome + OS Tasks)
$ErrorActionPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$hajjHeaders = @{}
$tokFile = 'C:\COMPUTERUSEAGENT\whatsapp-groups\data\web.token'
if ($env:HAJJBOT_WEB_TOKEN) {
  $hajjHeaders['X-HajjBot-Token'] = $env:HAJJBOT_WEB_TOKEN
} elseif (Test-Path $tokFile) {
  $t = (Get-Content -Raw $tokFile).Trim()
  if ($t) { $hajjHeaders['X-HajjBot-Token'] = $t }
}

function Check-Http($url, $timeoutSec = 3, $headers = $null) {
  try {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    if ($headers -and $headers.Count -gt 0) {
      $r = Invoke-RestMethod -Uri $url -Headers $headers -TimeoutSec $timeoutSec
    } else {
      $r = Invoke-RestMethod -Uri $url -TimeoutSec $timeoutSec
    }
    $sw.Stop()
    return @{ ok = $true; ms = $sw.ElapsedMilliseconds; data = $r }
  } catch {
    return @{ ok = $false; ms = 0; error = $_.Exception.Message }
  }
}

function Check-Port($port) {
  try {
    $t = New-Object System.Net.Sockets.TcpClient
    $ar = $t.BeginConnect('127.0.0.1', $port, $null, $null)
    $ok = $ar.AsyncWaitHandle.WaitOne(400, $false)
    if ($ok) { $t.EndConnect($ar) }
    $t.Close()
    return $ok
  } catch { return $false }
}

$agentd  = Check-Http 'http://127.0.0.1:28900/health' 2
$hajj    = Check-Http 'http://127.0.0.1:8765/api/health' 2 $hajjHeaders
$wd      = Check-Http 'http://127.0.0.1:8765/api/watchdog' 4 $hajjHeaders
$ch      = Check-Http 'http://127.0.0.1:8765/api/channels' 2 $hajjHeaders
$doc     = Check-Http 'http://127.0.0.1:8765/api/doctor' 4 $hajjHeaders
$sla     = Check-Http 'http://127.0.0.1:8765/api/fleet/sla-scorecard' 4 $hajjHeaders
$pre     = Check-Http 'http://127.0.0.1:8765/api/coordinator/pre-resume' 4 $hajjHeaders
$ocPort  = Check-Port 28894
$brPort  = Check-Port 19988

$chromeProcs = @(Get-Process chrome -ErrorAction SilentlyContinue)
$chromeWins = @($chromeProcs | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle })
$chromeMb = if ($chromeProcs.Count) { [math]::Round((($chromeProcs | Measure-Object WorkingSet64 -Sum).Sum / 1MB), 1) } else { 0 }

$webTask = Get-ScheduledTask -TaskName 'HajjBot-WebPanel' -ErrorAction SilentlyContinue
$bkpTask = Get-ScheduledTask -TaskName 'HajjBot-AutoBackup' -ErrorAction SilentlyContinue
$stopExists = Test-Path 'C:\COMPUTERUSEAGENT\whatsapp-groups\STOP-COORDINATOR.txt'

$ocBin = Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop\opencode-cli.exe'
$mcpLines = @()
if (Test-Path $ocBin) {
  $mcpLines = @(& $ocBin mcp list 2>&1 | ForEach-Object { $_.ToString().Trim() } | Where-Object { $_ })
}

$summary = [ordered]@{
  ts = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
  opencode_port_28894 = $ocPort
  browse_relay_19988 = $brPort
  stop_coordinator_active = $stopExists
  ajan_agentd = @{ ok = $agentd.ok; ms = $agentd.ms; version = $agentd.data.version }
  hajjbot_panel = @{
    ok = $hajj.ok
    ms = $hajj.ms
    version = $hajj.data.version
    root = $hajj.data.root
    auth_required = $hajj.data.auth_required
    auth_enabled = $hajj.data.auth_enabled
    scheduled_task_state = if ($webTask) { [string]$webTask.State } else { 'NotInstalled' }
    autobackup_task_state = if ($bkpTask) { [string]$bkpTask.State } else { 'NotInstalled' }
  }
  hajjbot_doctor = if ($doc.ok) { @{ score = $doc.data.score; total = $doc.data.total_checks; ms = $doc.ms } } else { @{ ok = $false } }
  hajjbot_sla = if ($sla.ok) { @{ grade = $sla.data.fleet_grade; avg = $sla.data.fleet_avg_score; agents = $sla.data.agents_count; ms = $sla.ms } } else { @{ ok = $false } }
  hajjbot_pre_resume = if ($pre.ok) { @{ ok = $pre.data.ok; passed = $pre.data.passed; total = $pre.data.total; ms = $pre.ms } } else { @{ ok = $false } }
  hajjbot_watchdog = if ($wd.ok) {
    @{
      overall = $wd.data.overall
      issues_count = @($wd.data.issues).Count
      detached_loops_active = $wd.data.detached_loops_active
      open_circuits = @($wd.data.open_circuits).Count
      ms = $wd.ms
    }
  } else { @{ ok = $false } }
  hajjbot_channels = if ($ch.ok) { @{ comptia_retired = $ch.data.comptia_retired; missing_groups = @($ch.data.missing_groups) } } else { @{ ok = $false } }
  chrome = @{ windows = $chromeWins.Count; processes = $chromeProcs.Count; ram_mb = $chromeMb }
  opencode_mcp = $mcpLines
}

$summary | ConvertTo-Json -Depth 5
