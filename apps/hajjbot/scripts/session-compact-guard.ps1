<#
.SYNOPSIS
  HajjBot / OpenCode Baglam Tavani & /compact Koruma Betigi (Round 9 Track E + Bulgu F7, v2.20).
  - Rol bazli baglam butcesini (40K-150K) asan uzun omurlu OpenCode oturumlarini (?mode=ro) tespit eder.
  - Varsayilan olarak SALT-OKUNUR (DryRun) eylem plani + tahmini tur-basi token tasarrufu uretir.
  - -Apply ile STOP-COORDINATOR.txt kontrolu yaparak yalniz butce-asan oturumlar icin guvenli HTTP summarize/compact cagrisi dener.
.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\session-compact-guard.ps1
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\session-compact-guard.ps1 -Compact
#>
param(
  [string]$Root = '',
  [int]$KeepTokens = 20000,
  [switch]$Compact = $false,
  [switch]$Apply = $false,
  [switch]$Force = $false,
  [string]$OpenCodeUrl = 'http://127.0.0.1:28894'
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = $codeRoot }
$stopFile = Join-Path $Root 'STOP-COORDINATOR.txt'
$stopPresent = Test-Path -LiteralPath $stopFile

$env:HAJJBOT_FAST_API = '0'
$env:HAJJBOT_ROOT = $Root
$env:PYTHONPATH = (Join-Path $codeRoot 'src')
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }

$pyCode = @"
import json
from hajjbot import token_economy
plan = token_economy.session_compaction_plan(target_keep_tokens=$KeepTokens)
print(json.dumps(plan, ensure_ascii=False))
"@
$raw = ($pyCode | & $py -X utf8 - 2>&1 | Out-String).Trim()
$plan = $null
$i = $raw.IndexOf('{'); $j = $raw.LastIndexOf('}')
if ($i -ge 0 -and $j -gt $i) { $plan = $raw.Substring($i, $j - $i + 1) | ConvertFrom-Json }
if (-not $plan) {
  [ordered]@{ ok = $false; error = 'session_compaction_plan parse failed'; raw = $raw.Substring(0, [math]::Min(300, $raw.Length)) } | ConvertTo-Json -Depth 4
  exit 1
}

$applied = @()
$skippedReason = $null
if ($Apply) {
  if ($stopPresent -and (-not $Force)) {
    $skippedReason = 'STOP-COORDINATOR.txt present (use -Force to override)'
  } else {
    # R16-B2: Bozuk /session/{sid}/summarize yerine resmi OpenCode HttpApi POST /api/session/{sid}/compact (opencode_control)!
    $sidsJson = (@($plan.actions | ForEach-Object { [string]$_.session_id } | Where-Object { $_ }) | ConvertTo-Json -Compress)
    if (-not $sidsJson) { $sidsJson = '[]' }
    if ($sidsJson.StartsWith('"')) { $sidsJson = "[$sidsJson]" }
    $env:R16_COMPACT_SIDS = $sidsJson
    $applyRaw = (@'
import json, os
from hajjbot import opencode_control
sids = json.loads(os.environ.get("R16_COMPACT_SIDS") or "[]")
out = [opencode_control.compact_agent_session(sid, delivery="queue", retry_once=True) for sid in sids]
print(json.dumps(out, ensure_ascii=False))
'@ | & $py -X utf8 - 2>&1 | Out-String).Trim()
    try {
      $parsedApplied = $applyRaw | ConvertFrom-Json
      foreach ($item in @($parsedApplied)) { $applied += $item }
    } catch {
      $applied += [ordered]@{ ok = $false; error = 'compact_apply_parse_failed'; raw = $applyRaw.Substring(0, [math]::Min(240, $applyRaw.Length)) }
    }
  }
}

if ($Compact) {
  $top = @($plan.actions | Select-Object -First 8 | ForEach-Object {
    "$($_.priority):$($_.short_id)($($_.role) $($_.current_ctx_K)K->$($_.projected_after_compact_K)K -$($_.per_turn_reduction_pct)%)"
  })
  [ordered]@{
    ok = $plan.ok
    compact = $true
    dry_run = (-not $Apply)
    stop_file = $stopPresent
    over_budget = $plan.over_budget_count
    audited = $plan.total_audited
    avg_before_K = $plan.avg_per_turn_before_K
    avg_after_K = $plan.avg_per_turn_after_K
    projected_reduction_pct = $plan.projected_per_turn_reduction_pct
    meets_50pct = $plan.meets_50pct_per_turn_target
    top_targets = $top
    applied_count = $applied.Count
    skipped_reason = $skippedReason
  } | ConvertTo-Json -Depth 4 -Compress
  exit 0
}

[ordered]@{
  ok = $plan.ok
  dry_run = (-not $Apply)
  stop_file_present = $stopPresent
  skipped_reason = $skippedReason
  applied = $applied
  plan = $plan
} | ConvertTo-Json -Depth 6
exit 0
