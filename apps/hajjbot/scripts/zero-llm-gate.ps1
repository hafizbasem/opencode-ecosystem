# HajjBot Genellestirilmis Zero-LLM Pre-Gate & Deterministik Calistirici (Round 5 Madde 3 & 8, v2.17)
# - Bos/atlanan turlari ~15 ms'de 0 LLM tokeniyle bitirir (exit 0).
# - Deterministik rollerde (validate, report) `-Execute` ile tum isi Python'da 0 tokenle tamamlar (exit 0).
# - Yalniz gercekten LLM gerektiren durumlarda (orn. chat inbox > 0 veya join hazir) exit 10 doner.
# Kullanim:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\zero-llm-gate.ps1 -Role chat
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\zero-llm-gate.ps1 -Role validate -Execute
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\zero-llm-gate.ps1 -Role summary
param(
  [Parameter(Mandatory = $true)][ValidateSet('join', 'validate', 'report', 'chat', 'research', 'tr-research', 'wa-scan', 'liste', 'usage', 'cleanup', 'auditor', 'supervisor', 'bridge', 'summary')][string]$Role,
  [switch]$Execute,
  [string]$SinceHash = '',
  [string]$Root = ''
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = $codeRoot }

$env:HAJJBOT_ROOT = $Root
$env:PYTHONPATH = Join-Path $codeRoot 'src'
$env:HAJJBOT_FAST_API = '0'
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }

$cliArgs = @('-X', 'utf8', '-m', 'hajjbot', 'zero-llm', $Role)
if ($Execute) { $cliArgs += '--execute' }
if ($SinceHash) { $cliArgs += @('--since-hash', $SinceHash) }

$outRaw = (& $py @cliArgs 2>&1 | Out-String).Trim()
Write-Output $outRaw
try {
  $obj = $outRaw | ConvertFrom-Json
  if ($Role -ne 'summary' -and $obj.needs_llm -eq $true) { exit 10 }
  exit 0
} catch {
  exit 2
}
