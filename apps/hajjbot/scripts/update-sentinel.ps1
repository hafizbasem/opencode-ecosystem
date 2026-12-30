<#
.SYNOPSIS
  Otomatik Sentinel Guncelleyici (Round 6 Ku3 + Round 7 Madde 3) — logs/antigravity-done.json dosyasini
  canli git HEAD, canli /api/health, canli selftest, gercek birim test sonuclari (tests) ve mcp_epoch ile
  %100 senkron ve BOM'suz UTF-8 olarak yazar.
#>
[CmdletBinding()]
param(
  [string]$Round = "7",
  [string]$Summary = "",
  [string]$AlertsMsgId = "",
  [int]$TestsPassed = -1,
  [int]$TestsTotal = -1,
  [int]$TestsFailed = 0,
  [double]$TestsDurationSec = -1,
  [string]$TestsSummary = "",
  [switch]$RunTests,
  [switch]$SkipLiveProbe,
  [string]$Root = ""
)

$ErrorActionPreference = "Stop"
if (-not $Root) {
  $Root = Split-Path -Parent $PSScriptRoot
}
$Root = (Resolve-Path -LiteralPath $Root).Path
Set-Location -LiteralPath $Root

$head = ""
$recentCommits = @()
try {
  $head = (git rev-parse --short HEAD 2>$null).Trim()
  $recentCommits = @(git log -n 18 --format="%h" 2>$null | ForEach-Object { $_.Trim() } | Where-Object { $_ })
  [array]::Reverse($recentCommits)
} catch {}

$cfgVer = "unknown"
$cfgPath = Join-Path $Root "config.json"
if (Test-Path -LiteralPath $cfgPath) {
  try {
    $cfgObj = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($cfgObj.version) { $cfgVer = [string]$cfgObj.version }
  } catch {}
}

$health = $null
if (-not $SkipLiveProbe) {
  try { $health = Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/health" -TimeoutSec 4 } catch {}
}

$mcpEpoch = $null
$epPath = Join-Path $Root "data\mcp_epoch.json"
if (Test-Path -LiteralPath $epPath) {
  try { $mcpEpoch = (Get-Content -LiteralPath $epPath -Raw -Encoding UTF8 | ConvertFrom-Json).epoch } catch {}
}

$selftest = $null
if (-not $SkipLiveProbe) {
  $waScript = Join-Path $Root "scripts\wa.ps1"
  if (Test-Path -LiteralPath $waScript) {
    try {
      $raw = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $waScript selftest 2>&1 | Out-String
      $i = $raw.IndexOf("{"); $j = $raw.LastIndexOf("}")
      if ($i -ge 0 -and $j -gt $i) { $selftest = $raw.Substring($i, $j - $i + 1) | ConvertFrom-Json }
    } catch {}
  }
}

$prevPath = Join-Path $Root "logs\antigravity-done.json"
$prev = $null
if (Test-Path -LiteralPath $prevPath) {
  try { $prev = Get-Content -LiteralPath $prevPath -Raw -Encoding UTF8 | ConvertFrom-Json } catch {}
}

$nowIso = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss+03:00")

# Round 7 Madde 3: Gercek test sayisi (tests alani ASLA null kalmaz!)
$testsObj = $null
if ($RunTests) {
  $py = Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"
  if (-not (Test-Path -LiteralPath $py)) {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd) { $py = $pyCmd.Source }
  }
  $tOut = ""
  $tExit = 1
  if ($py -and (Test-Path -LiteralPath $py)) {
    $oldPP = $env:PYTHONPATH
    try {
      $env:PYTHONPATH = (Join-Path $Root "src")
      $tOut = & $py -X utf8 -m unittest discover -s (Join-Path $Root "tests") -p "test_*.py" 2>&1 | Out-String
      $tExit = $LASTEXITCODE
    } finally {
      $env:PYTHONPATH = $oldPP
    }
  }
  $ranTotal = 0
  $ranDur = $null
  if ($tOut -match 'Ran\s+(\d+)\s+tests?\s+in\s+([0-9.]+)s') {
    $ranTotal = [int]$Matches[1]
    $ranDur = [math]::Round([double]$Matches[2], 2)
  }
  $failCnt = 0
  if ($tOut -match 'failures=(\d+)') { $failCnt += [int]$Matches[1] }
  if ($tOut -match 'errors=(\d+)') { $failCnt += [int]$Matches[1] }
  if ($tExit -ne 0 -and $failCnt -eq 0 -and $ranTotal -gt 0) { $failCnt = 1 }
  $passCnt = [math]::Max(0, $ranTotal - $failCnt)
  $tOk = ($tExit -eq 0 -and $ranTotal -gt 0 -and $failCnt -eq 0)
  $durTxt = if ($null -ne $ranDur) { " (${ranDur}s)" } else { "" }
  $statusTxt = if ($tOk) { "PASS" } else { "FAIL" }
  $testsObj = [ordered]@{
    ok           = $tOk
    passed       = $passCnt
    total        = $ranTotal
    failed       = $failCnt
    duration_sec = $ranDur
    unittest     = "${passCnt}/${ranTotal} ${statusTxt}${durTxt}"
    selftest_ok  = if ($selftest) { [bool]$selftest.ok } else { $null }
    source       = "auto_unittest"
    measured_at  = $nowIso
  }
} elseif ($TestsTotal -ge 0 -or $TestsPassed -ge 0) {
  $tot = if ($TestsTotal -ge 0) { $TestsTotal } else { $TestsPassed + [math]::Max(0, $TestsFailed) }
  $fail = [math]::Max(0, $TestsFailed)
  $pass = if ($TestsPassed -ge 0) { $TestsPassed } else { [math]::Max(0, $tot - $fail) }
  if ($TestsPassed -ge 0 -and $TestsTotal -ge 0 -and $TestsFailed -eq 0 -and $tot -gt $pass) {
    $fail = $tot - $pass
  }
  $tOk = ($fail -eq 0 -and $tot -gt 0 -and $pass -eq $tot)
  $durVal = if ($TestsDurationSec -ge 0) { [math]::Round($TestsDurationSec, 2) } else { $null }
  $durTxt = if ($null -ne $durVal) { " (${durVal}s)" } else { "" }
  $statusTxt = if ($tOk) { "PASS" } else { "FAIL" }
  $uStr = if ($TestsSummary) { $TestsSummary } else { "${pass}/${tot} ${statusTxt}${durTxt}" }
  $testsObj = [ordered]@{
    ok           = $tOk
    passed       = $pass
    total        = $tot
    failed       = $fail
    duration_sec = $durVal
    unittest     = $uStr
    selftest_ok  = if ($selftest) { [bool]$selftest.ok } else { $null }
    source       = "cli_arg"
    measured_at  = $nowIso
  }
} elseif ($prev -and $prev.PSObject.Properties["tests"] -and $prev.tests -and $prev.tests.total -gt 0) {
  $testsObj = [ordered]@{
    ok           = [bool]$prev.tests.ok
    passed       = [int]$prev.tests.passed
    total        = [int]$prev.tests.total
    failed       = [int]$prev.tests.failed
    duration_sec = $prev.tests.duration_sec
    unittest     = [string]$prev.tests.unittest
    selftest_ok  = if ($selftest) { [bool]$selftest.ok } else { $prev.tests.selftest_ok }
    source       = "preserved_prev"
    measured_at  = if ($prev.tests.measured_at) { [string]$prev.tests.measured_at } else { $nowIso }
  }
} else {
  $testsObj = [ordered]@{
    ok           = if ($selftest) { [bool]$selftest.ok } else { $false }
    passed       = 0
    total        = 0
    failed       = 0
    duration_sec = $null
    unittest     = "not_run_pass_TestsTotal_or_RunTests"
    selftest_ok  = if ($selftest) { [bool]$selftest.ok } else { $null }
    source       = "unmeasured"
    measured_at  = $nowIso
  }
}

$prevAlertsId = if ($prev -and $prev.PSObject.Properties["alerts_completion_msg_id"]) { $prev.alerts_completion_msg_id } else { $null }
$prevSummary = if ($prev -and $prev.PSObject.Properties["summary"]) { [string]$prev.summary } else { "" }

$obj = [ordered]@{
  finished_at    = $nowIso
  version        = if ($health -and $health.loaded_version) { [string]$health.loaded_version } else { $cfgVer }
  round          = $Round
  head           = $head
  commits        = $recentCommits
  live_activated = (-not $SkipLiveProbe)
  live_health    = if ($health) {
    [ordered]@{
      pid                      = $health.pid
      loaded_version           = $health.loaded_version
      config_version           = $health.config_version
      code_changed_since_start = $health.code_changed_since_start
      mcp_epoch                = $mcpEpoch
    }
  } else { $null }
  tests          = $testsObj
  selftest       = if ($selftest) {
    [ordered]@{
      ok           = $selftest.ok
      total        = $selftest.total
      joinedChat   = $selftest.counts.joinedChat
      requested    = $selftest.counts.requested
      pendingCheck = $selftest.counts.pendingCheck
      unchecked    = $selftest.counts.unchecked
      recipes      = $selftest.recipes
    }
  } else { $null }
  alerts_completion_msg_id = if ($AlertsMsgId) { $AlertsMsgId } else { $prevAlertsId }
  summary        = if ($Summary) { $Summary } else { $prevSummary }
  report_path    = (Join-Path $Root "ANTIGRAVITYBULGULAR.md")
}

$logsDir = Split-Path -Parent $prevPath
if (-not (Test-Path -LiteralPath $logsDir)) {
  New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
}
$tmp = "$prevPath.tmp"
$jsonOut = $obj | ConvertTo-Json -Depth 8
[System.IO.File]::WriteAllText($tmp, $jsonOut + "`n", (New-Object System.Text.UTF8Encoding($false)))
Move-Item -LiteralPath $tmp -Destination $prevPath -Force
Write-Output ($obj | ConvertTo-Json -Depth 6)
