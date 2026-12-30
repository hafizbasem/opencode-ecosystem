$ErrorActionPreference = 'SilentlyContinue'
$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$bootLog = Join-Path $logDir 'boot.log'
function Log($m) { Add-Content -Path $bootLog -Value ("[" + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + "] " + $m) -Encoding UTF8 }
Log "boot-start basladi"
& (Join-Path $PSScriptRoot 'web-start.ps1') | Out-Null
Log "web panel hazir"
$chrome = @("C:\Program Files\Google\Chrome\Application\chrome.exe", "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')) | Where-Object { Test-Path $_ } | Select-Object -First 1
$proc = @(Get-Process chrome -ErrorAction SilentlyContinue)
if ($proc.Count -eq 0 -and $chrome) {
    Start-Process -FilePath $chrome -ArgumentList @('--restore-last-session', 'https://web.whatsapp.com/') -WindowStyle Minimized
    Log "Chrome baslatildi (WhatsApp Web)"
    Start-Sleep -Seconds 6
} else {
    Log ("Chrome zaten calisiyor: " + $proc.Count + " surec")
}
$env:PYTHONPATH = (Join-Path $root 'src')
$env:HAJJBOT_ROOT = $root
$env:PYTHONIOENCODING = 'utf-8'
& (Join-Path $PSScriptRoot 'wa.ps1') boot-check --source logon *> (Join-Path $logDir 'boot-last.json')
Log "boot-check tamamlandi"
exit 0
