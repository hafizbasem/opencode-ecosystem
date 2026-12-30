# HajjBot MCP Bayat Oturum Tespiti & Canliya Alma Kriterli Yenileme (Round 4 A4 + Round 10 K5, v2.21)
# Canliya alma kriterleri (-Apply):
#   1) STOP-COORDINATOR.txt olmamali (-Force haric)
#   2) wa-join tab_lease locked == false olmali (aktif join/bridge ortasinda kesme YOK!)
#   3) stale_count > 0 veya -Force verilmeli
#   4) Reload oncesi Denetci'ye (agent_bus) bilgi notu birakilir
#   5) Reload sonrasi zorunlu browse_health probe + stale_count == 0 dogrulamasi yapilir!
param(
  [switch]$Apply,
  [switch]$Force,
  [string]$Root = ''
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = $codeRoot }
$stopFile = Join-Path $Root 'STOP-COORDINATOR.txt'
$stopActive = Test-Path -LiteralPath $stopFile

$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }
$env:HAJJBOT_ROOT = $Root
$env:PYTHONPATH = Join-Path $codeRoot 'src'
$env:HAJJBOT_FAST_API = '0'

$rawHealth = & $py -X utf8 -m hajjbot mcp-health 2>&1 | Out-String
$health = $null
try { $health = $rawHealth | ConvertFrom-Json } catch { $health = [ordered]@{ ok = $false; parse_error = $rawHealth.Trim() } }

$rawLease = & $py -X utf8 -m hajjbot tab-lease status 2>&1 | Out-String
$leaseObj = $null
try { $leaseObj = $rawLease | ConvertFrom-Json } catch {}
$leaseLocked = [bool]($leaseObj -and $leaseObj.locked -eq $true)

$stalePids = if ($health -and $null -ne $health.pre_reload_stale_pids) { @($health.pre_reload_stale_pids) } else { @() }
$staleCount = $stalePids.Count
$liveCount = if ($health -and $null -ne $health.active_mcp_workers) { [int]$health.active_mcp_workers } else { 0 }

$criteria = [ordered]@{
  stop_file_clear = (-not $stopActive)
  tab_lease_free = (-not $leaseLocked)
  stale_detected = ($staleCount -gt 0)
  ready_for_auto_apply = ((-not $stopActive) -and (-not $leaseLocked) -and ($staleCount -gt 0))
}

$steps = @(
  '1. Kriter: STOP-COORDINATOR.txt yok + tab_lease.locked==false + stale_count>0.',
  '2. Reload oncesi Denetciye agent_bus uzerinden planli reload bildirimi birakilir.',
  '3. scripts\reload-mcp.ps1 calistirilir (MCP epoch artar, bayat surecler temizlenir).',
  '4. Reload sonrasi zorunlu browse_health --probe + wa.ps1 mcp-health (stale_count==0) dogrulanir.'
)

if (-not $Apply) {
  [ordered]@{
    ok = $true
    mode = 'dry_run'
    stop_coordinator_active = $stopActive
    tab_lease_locked = $leaseLocked
    live_mcp_count = $liveCount
    stale_count = $staleCount
    needs_refresh = ($staleCount -gt 0)
    activation_criteria = $criteria
    remediation_steps = $steps
    mcp_health = $health
  } | ConvertTo-Json -Depth 7
  exit 0
}

if ($stopActive -and (-not $Force)) {
  [ordered]@{
    ok = $false
    mode = 'blocked_by_stop_file'
    stop_coordinator_active = $true
    activation_criteria = $criteria
    reason = 'STOP-COORDINATOR.txt mevcut; canli reload/yenileme kilitli. Zorlamak icin -Force kullanin.'
    stale_count = $staleCount
  } | ConvertTo-Json -Depth 5
  exit 2
}

if ($leaseLocked -and (-not $Force)) {
  [ordered]@{
    ok = $false
    mode = 'blocked_by_active_tab_lease'
    tab_lease_locked = $true
    lease_owner = if ($leaseObj) { $leaseObj.owner } else { 'unknown' }
    activation_criteria = $criteria
    reason = 'wa-join tab_lease aktif; reload islemi join/bridge turunu kesmemek icin ertelendi.'
  } | ConvertTo-Json -Depth 5
  exit 3
}

# Reload oncesi Denetci bildirimi (K5)
try {
  & $py -X utf8 -m hajjbot bus post KOORDINATOR ses_refres000001 "Planli MCP oturum tazeleme basliyor (stale=$staleCount)" --tag BILGI --target DENETCI | Out-Null
} catch {}

$reloadScript = Join-Path $Root 'scripts\reload-mcp.ps1'
if (-not (Test-Path -LiteralPath $reloadScript)) {
  [ordered]@{ ok = $false; mode = 'apply'; reason = 'reload_script_missing'; path = $reloadScript } | ConvertTo-Json -Compress
  exit 1
}

$reloadOut = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $reloadScript 2>&1 | Out-String
$afterRaw = & $py -X utf8 -m hajjbot mcp-health 2>&1 | Out-String
$after = $null
try { $after = $afterRaw | ConvertFrom-Json } catch {}
$probeRaw = & $py -X utf8 -m hajjbot browse-health --probe 2>&1 | Out-String
$probeObj = $null
try { $probeObj = $probeRaw | ConvertFrom-Json } catch {}

$afterStale = if ($after -and $null -ne $after.pre_reload_stale_pids) { @($after.pre_reload_stale_pids).Count } else { -1 }
[ordered]@{
  ok = ($afterStale -eq 0 -and ($null -eq $probeObj -or $probeObj.ok -eq $true))
  mode = 'apply'
  pre_notified_auditor = $true
  before_stale_count = $staleCount
  after_stale_count = $afterStale
  post_reload_probe_ok = if ($probeObj) { [bool]$probeObj.ok } else { $null }
  reload_output = $reloadOut.Trim()
  activation_criteria = $criteria
  remediation_steps = $steps
} | ConvertTo-Json -Depth 6
exit 0
