<#
.SYNOPSIS
  Sentinel <-> Git HEAD Senkron Koruma Betigi (Round 10 Ku3, v2.21).
  logs/antigravity-done.json icindeki head/commits alanlarinin guncel git HEAD ile hizali oldugunu dogrular.
  -Fix verilirse sentinel'i mevcut HEAD'e senkronlar (git post-commit kancasi veya tur sonu kontrolu icin).
#>
param(
  [string]$Root = '',
  [switch]$Fix = $false
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = $codeRoot }

$head = (& git -C $Root rev-parse --short HEAD 2>$null | Out-String).Trim()
$sentPath = Join-Path $Root 'logs\antigravity-done.json'
if (-not (Test-Path -LiteralPath $sentPath)) {
  [ordered]@{ ok = $false; reason = 'sentinel_missing'; head = $head } | ConvertTo-Json -Compress
  exit 1
}
$obj = Get-Content -LiteralPath $sentPath -Raw -Encoding UTF8 | ConvertFrom-Json
$sHead = [string]$obj.head
$synced = ($head -and ($sHead -eq $head))
if ((-not $synced) -and $Fix) {
  $obj.head = $head
  $commits = @($obj.commits)
  if ($commits -notcontains $head) { $commits += $head }
  $obj.commits = $commits
  $obj.finished_at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
  $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
  [System.IO.File]::WriteAllText($sentPath, ($obj | ConvertTo-Json -Depth 6), $utf8NoBom)
  $synced = $true
  $sHead = $head
}
[ordered]@{
  ok = $synced
  head = $head
  sentinel_head = $sHead
  fixed = [bool]($Fix -and $synced)
} | ConvertTo-Json -Compress
if (-not $synced) { exit 1 }
exit 0
