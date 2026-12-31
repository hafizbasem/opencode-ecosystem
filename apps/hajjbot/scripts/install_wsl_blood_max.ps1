#Requires -Version 5.1
<#
  v17.7.0 TAM MAX WSL2 + Official blood-browser v0.1.14 (CDP :9222 / MCP :8769 / Agent)
  + Official firecrawl/firecrawl-blood fcb v0.6.0 (:8768 / MCP) Automated Installer
#>
$ErrorActionPreference = 'Continue'
$root = 'C:\COMPUTERUSEAGENT\whatsapp-groups'
$stage = 'C:\COMPUTERUSEAGENT\tools\wsl-blood-max'

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "  BLOOD BROWSER v0.1.14 + FIRECRAWL-BLOOD fcb v0.6.0 MAX KURULUM" -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan

# Check if Ubuntu WSL is already installed via instant registry check (never hangs!)
$lxssKeys = @(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss' -ErrorAction SilentlyContinue | ForEach-Object { (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).DistributionName })
$hasUbuntu = ($lxssKeys | Where-Object { $_ -match 'Ubuntu' }).Count -gt 0

if (-not $hasUbuntu) {
  $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
  if (-not $isAdmin) {
    Write-Host "[!] WSL2 kurulumu icin Windows Yonetici (UAC) onayi gerekiyor..." -ForegroundColor Yellow
    Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    exit 0
  }
  Write-Host "[1/3] WSL2 + Ubuntu kuruluyor (wsl --install -d Ubuntu)..." -ForegroundColor Green
  wsl.exe --install -d Ubuntu
  Write-Host ""
  Write-Host "[2/3] Yeniden baslatma sonrasi otomatik devam icin gorev kaydediliyor..." -ForegroundColor Green
  Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce' -Name 'FinishWslBloodMax' -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
  Write-Host ""
  Write-Host "[HAZIR] Bilgisayar 1 kez yeniden basladiginda Ubuntu acilir ve blood-browser + fcb v0.6.0 otomatik kurulur!" -ForegroundColor Cyan
  Write-Host "        Simdi bilgisayari yeniden baslatabilirsiniz." -ForegroundColor Yellow
  Read-Host "Kapatmak icin Enter'a basin"
  exit 0
}

Write-Host "[1/3] WSL2 Ubuntu tespit edildi! Resmi Linux x86_64 blood-browser + fcb v0.6.0 kuruluyor..." -ForegroundColor Green
# Ensure LF endings on bootstrap script before passing to bash
$shPath = "$root\scripts\wsl_blood_bootstrap.sh"
$shContent = (Get-Content $shPath -Raw) -replace "`r`n","`n"
[System.IO.File]::WriteAllText($shPath, $shContent, (New-Object System.Text.UTF8Encoding($false)))

wsl.exe -d Ubuntu -- bash /mnt/c/COMPUTERUSEAGENT/whatsapp-groups/scripts/wsl_blood_bootstrap.sh

Write-Host "[2/3] OpenCode opencode.json icine blood_browser_wsl & firecrawl_blood_wsl (pool:true) baglaniyor..." -ForegroundColor Green
$ocPath = "$env:USERPROFILE\.config\opencode\opencode.json"
if (Test-Path $ocPath) {
  $cfg = Get-Content $ocPath -Raw | ConvertFrom-Json
  if (-not $cfg.mcp) { $cfg | Add-Member -NotePropertyName mcp -NotePropertyValue ([PSCustomObject]@{ servers = [PSCustomObject]@{} }) }
  $cfg.mcp.servers | Add-Member -Force -NotePropertyName 'blood_browser_wsl' -NotePropertyValue ([PSCustomObject]@{
    type = 'local'
    pool = $true
    command = @('wsl.exe', '-d', 'Ubuntu', '--', 'bash', '-lc', '~/.local/bin/blood-browser mcp')
  })
  $cfg.mcp.servers | Add-Member -Force -NotePropertyName 'firecrawl_blood_wsl' -NotePropertyValue ([PSCustomObject]@{
    type = 'local'
    pool = $true
    command = @('wsl.exe', '-d', 'Ubuntu', '--', 'bash', '-lc', 'FIRECRAWL_CLOUD=off ~/.local/bin/fcb mcp')
  })
  $cfg | ConvertTo-Json -Depth 12 | Set-Content -Path $ocPath -Encoding UTF8
  Write-Host "    OpenCode MCP baglantisi tamam!" -ForegroundColor Green
}

Write-Host "[3/3] Canli dogrulama (http://127.0.0.1:8767/wsl/status)..." -ForegroundColor Green
Start-Sleep -Seconds 2
try {
  $st = Invoke-RestMethod 'http://127.0.0.1:8767/wsl/status' -TimeoutSec 5
  Write-Host ($st | ConvertTo-Json -Depth 5) -ForegroundColor Cyan
} catch {
  Write-Host "Live Deck :8767 yeniden baslatiliyor..." -ForegroundColor Yellow
}
Write-Host ""
Write-Host "TAM MAX WSL2 BLOOD + FCB v0.6.0 KURULUMU TAMAMLANDI!" -ForegroundColor Green
