# HajjBot MCP guvenli yenileme, epoch artirma, bayat surec temizligi ve reload-sonrasi browse target probe (v2.15 / Round 3 Madde 1 & 3)
# Kullanim: powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\reload-mcp.ps1 [-CleanStale] [-ProbeBrowse]
param(
  [switch]$CleanStale = $true,
  [int]$StaleAgeMinutes = 20,
  [switch]$ProbeBrowse = $true,
  [switch]$NotifyAuditor = $true,
  [switch]$CheckSessionRefresh = $true
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$sw = [Diagnostics.Stopwatch]::StartNew()

$root = Split-Path -Parent $PSScriptRoot
$ocBin = Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop\opencode-cli.exe'
if (-not (Test-Path $ocBin)) {
  Write-Output (@{ ok = $false; error = "opencode-cli.exe bulunamadi: $ocBin" } | ConvertTo-Json -Compress)
  exit 1
}

function Get-McpProcs {
  @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like '*hajjbot.mcp_server*' } |
    ForEach-Object {
      [ordered]@{
        pid = [int]$_.ProcessId
        ppid = [int]$_.ParentProcessId
        started = if ($_.CreationDate) { $_.CreationDate.ToString('yyyy-MM-ddTHH:mm:ss') } else { '' }
        age_min = if ($_.CreationDate) { [Math]::Round(((Get-Date) - $_.CreationDate).TotalMinutes, 1) } else { 0 }
      }
    })
}

# Round 3 Madde 3: MCP reload neslini (epoch) atomik artir ki uzun omurlu oturumlar eski MCP baglantisini aninda fark etsin
$epochFile = Join-Path $root 'data\mcp_epoch.json'
$prevEpoch = 0
if (Test-Path -LiteralPath $epochFile) {
  try {
    $epObj = Get-Content -LiteralPath $epochFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($epObj -and $null -ne $epObj.epoch) { $prevEpoch = [int]$epObj.epoch }
  } catch {}
}
$newEpoch = $prevEpoch + 1
$reloadedAt = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
$epPayload = ([ordered]@{ epoch = $newEpoch; reloaded_at = $reloadedAt; host = $env:COMPUTERNAME } | ConvertTo-Json -Compress)
$tmpEp = "$epochFile.tmp"
[System.IO.File]::WriteAllText($tmpEp, $epPayload, (New-Object System.Text.UTF8Encoding($false)))
Move-Item -LiteralPath $tmpEp -Destination $epochFile -Force

# Round 6 K6: Reload ONCESI Denetciye agent_bus uzerinden planli reload bildirimi birak (bayat baglanti surprizini onler!)
$preNotified = $false
$waPs1 = Join-Path $root 'scripts\wa.ps1'
if ($NotifyAuditor -and (Test-Path -LiteralPath $waPs1)) {
  try {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File $waPs1 bus post ALTYAPI ses_reload_mcp "Planli MCP reload baslatiliyor (epoch $($prevEpoch) -> $($newEpoch)); uzun omurlu oturumlar tazelenmeli." --tag BILGI --target DENETCI 2>$null | Out-Null
    $preNotified = $true
  } catch {}
}

$before = Get-McpProcs
$reloadOut = (& $ocBin reload 2>&1 | Out-String).Trim()
$mcpList = @()
$connectedCount = 0
$hajjbotConnected = $false
for ($attempt = 0; $attempt -lt 8; $attempt++) {
  Start-Sleep -Seconds 2
  $mcpList = @(& $ocBin mcp list 2>&1 | ForEach-Object { $_.ToString().Trim() } | Where-Object { $_ })
  $connectedCount = @($mcpList | Where-Object { $_ -match 'connected' }).Count
  $hajjbotConnected = (@($mcpList | Where-Object { $_ -match 'hajjbot\s+connected' }).Count -gt 0)
  if ($hajjbotConnected -and $connectedCount -ge 4) { break }
}
$after = Get-McpProcs

# Bayat hajjbot.mcp_server sureclerini temizle: yeni epoch surecleri geldikten sonra reload oncesi (age >= 1.5 dk veya StaleAgeMinutes) kalanlari durdur
$reapedPids = @()
if ($CleanStale -and $hajjbotConnected) {
  $freshCount = @($after | Where-Object { $_.age_min -lt 1.5 }).Count
  if ($freshCount -ge 1) {
    foreach ($p in $after) {
      if ($p.age_min -ge 1.5 -or $p.age_min -ge $StaleAgeMinutes) {
        try {
          Stop-Process -Id $p.pid -Force -ErrorAction Stop
          $reapedPids += $p.pid
        } catch {}
      }
    }
    if ($reapedPids.Count -gt 0) {
      Start-Sleep -Milliseconds 500
      $after = Get-McpProcs
    }
  }
}

# Reload sonrasi hizli saglik smoke testi (Panel + Browse target lifecycle probe — WA sekmesine ASLA dokunmaz!)
$panelOk = $false
try {
  $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/health' -TimeoutSec 2
  $panelOk = ($h.ok -eq $true)
} catch {}

$browseProbe = $null
$browseHealed = $false
if ($ProbeBrowse) {
  $waPs1 = Join-Path $root 'scripts\wa.ps1'
  try {
    $prRaw = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File $waPs1 browse-health --probe 2>$null | Out-String).Trim()
    if ($prRaw.StartsWith('{')) { $browseProbe = $prRaw | ConvertFrom-Json }
    if ($browseProbe -and ($browseProbe.ok -eq $false -or ($browseProbe.probe -and $browseProbe.probe.ok -eq $false))) {
      $healArgs = @('browse-health', '--heal', '--smoke')
      if ($browseProbe.probe -and $browseProbe.probe.ok -eq $false) { $healArgs += '--force' }
      $hlRaw = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File $waPs1 @healArgs 2>$null | Out-String).Trim()
      if ($hlRaw.StartsWith('{')) {
        $hlObj = $hlRaw | ConvertFrom-Json
        $browseHealed = [bool]($hlObj.restarted -eq $true)
      }
    }
  } catch {}
}

$sessionRefreshReport = $null
if ($CheckSessionRefresh) {
  $refPs1 = Join-Path $root 'scripts\mcp-session-refresh.ps1'
  if (Test-Path -LiteralPath $refPs1) {
    try {
      $srRaw = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File $refPs1 2>$null | Out-String).Trim()
      $si = $srRaw.IndexOf('{'); $sj = $srRaw.LastIndexOf('}')
      if ($si -ge 0 -and $sj -gt $si) { $sessionRefreshReport = $srRaw.Substring($si, $sj - $si + 1) | ConvertFrom-Json }
    } catch {}
  }
}

$sw.Stop()
$res = [ordered]@{
  ok = ($hajjbotConnected)
  hajjbot_connected = $hajjbotConnected
  panel_ok = $panelOk
  mcp_epoch = $newEpoch
  reloaded_at = $reloadedAt
  elapsed_ms = [int]$sw.ElapsedMilliseconds
  pre_notified_auditor = $preNotified
  opencode_cli = $ocBin
  reload_output = $reloadOut
  connected_count = $connectedCount
  mcp_list = $mcpList
  reaped_stale_pids = $reapedPids
  browse_probe = $browseProbe
  browse_healed = $browseHealed
  session_refresh = $sessionRefreshReport
  hajjbot_mcp_before = $before
  hajjbot_mcp_after = $after
}
$res | ConvertTo-Json -Depth 6
