# HajjBot Cocuk Oturum Otomatik Temizleyici (Round 5 Madde 2, v2.17)
# - 480-942 cocuk oturum birikimini PIN korumali ve mesgul oturumlara ASLA dokunmadan denetler/temizler.
# - Varsayilan mod salt-okunur dry-run'dur; silmek icin -Apply gerekir (opencode.db'ye ASLA yazmaz, opencode-cli kullanir).
# - STOP-COORDINATOR.txt varken -Apply guvenle reddeder (-Force olmadan).
param(
  [double]$MaxAgeHours = 6.0,
  [int]$MaxDelete = 100,
  [switch]$Apply,
  [switch]$Force,
  [string]$Root = ''
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = $codeRoot }

$stopFile = Join-Path $Root 'STOP-COORDINATOR.txt'
if ($Apply -and (Test-Path -LiteralPath $stopFile) -and (-not $Force)) {
  [ordered]@{
    ok = $false
    mode = 'blocked_by_stop_file'
    reason = 'STOP-COORDINATOR.txt aktif; -Apply reddedildi (zorlamak icin -Force).'
  } | ConvertTo-Json -Compress
  exit 2
}

$env:HAJJBOT_ROOT = $Root
$env:PYTHONPATH = Join-Path $codeRoot 'src'
$env:HAJJBOT_FAST_API = '0'
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }

$cliArgs = @('-X', 'utf8', '-m', 'hajjbot', 'sessions', 'prune-children', '--max-age-hours', "$MaxAgeHours", '--max-delete', "$MaxDelete")
if ($Apply) { $cliArgs += '--apply' }
& $py @cliArgs
exit $LASTEXITCODE
