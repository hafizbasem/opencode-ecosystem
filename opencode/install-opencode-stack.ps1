<#
.SYNOPSIS
  Tek komutta 20 OpenCode Ajanını, 21 Slash Komutunu, 62 Skilli ve 2 Eklentiyi
  yerel %USERPROFILE%\.config\opencode dizinine kurar (mevcut ayarların yedeğini alır).
#>
param(
  [string]$TargetDir = "$env:USERPROFILE\.config\opencode",
  [switch]$IncludeExampleConfigs
)

$ErrorActionPreference = "Stop"
$srcRoot = $PSScriptRoot
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

Write-Host "[OpenCode Stack Installer] Target: $TargetDir" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null

foreach ($sub in @("agents", "commands", "plugins", "skills")) {
  $src = Join-Path $srcRoot $sub
  $dst = Join-Path $TargetDir $sub
  if (-not (Test-Path $src)) { continue }
  if (Test-Path $dst) {
    $bak = "$dst.bak-$stamp"
    Copy-Item -Recurse -Force $dst $bak
    Write-Host "  [BACKUP] $dst -> $bak" -ForegroundColor DarkGray
  }
  New-Item -ItemType Directory -Force -Path $dst | Out-Null
  Copy-Item -Path "$src\*" -Destination $dst -Recurse -Force
  $count = (Get-ChildItem $dst -Force).Count
  Write-Host "  [OK] $sub ($count items)" -ForegroundColor Green
}

if ($IncludeExampleConfigs) {
  $tpl = Join-Path $srcRoot "templates"
  if (Test-Path "$tpl\opencode.example.json") {
    $cfg = Join-Path $TargetDir "opencode.json"
    if (-not (Test-Path $cfg)) {
      Copy-Item "$tpl\opencode.example.json" $cfg
      Write-Host "  [CREATED] $cfg (API anahtarlarinizi doldurun!)" -ForegroundColor Yellow
    } else {
      Write-Host "  [SKIP] $cfg zaten var, uzerine yazilmadi." -ForegroundColor DarkGray
    }
  }
}

Write-Host "`n[DONE] OpenCode ajan/komut/skill/eklenti yigini kuruldu!" -ForegroundColor Green
