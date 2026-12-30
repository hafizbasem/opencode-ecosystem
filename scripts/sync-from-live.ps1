<#
.SYNOPSIS
  Canli C:\COMPUTERUSEAGENT calisma alanindan tum OpenCode yazilimlarini temiz ve
  anonimlestirilmis sekilde bu GitHub deposuna senkronlar ve sifir-sizinti taramasi yapar.
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

python "$PSScriptRoot\sync-from-live.py"
if ($LASTEXITCODE -ne 0) { throw "sync-from-live.py failed ($LASTEXITCODE)" }

python "$PSScriptRoot\secret-scan.py"
if ($LASTEXITCODE -ne 0) { throw "secret-scan.py detected a leak! Push BLOCKED." }

Write-Host "`n[SYNC OK] Repo temiz ve push'a hazir: $root" -ForegroundColor Green
