# OpenCode Browse Role & Eklenti Zombi Yari-Acik WebSocket Doktoru (v2.15)
# - `status`/`tabs list` connected donerken `tabs new`/`navigate` ms=0 'browse extension is not connected'
#   hatasini (yari-acik zombi WS) tespit eder, `-Probe` ile guvenli about:blank target testi yapar ve
#   `-Heal` ile YALNIZ browse.exe rolesini yeniden baslatir.
# - KALICI KULLANICI KURALI: Yeni WhatsApp sekmesi ASLA acmaz ve WA sekmesini YENILEMEZ!
#
# Kullanim:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\browse-doctor.ps1 [-Probe]
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\browse-doctor.ps1 -Heal -Smoke
param(
  [switch]$Probe,
  [switch]$Heal,
  [switch]$Force,
  [switch]$Smoke
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$root = Split-Path -Parent $PSScriptRoot
$wa = Join-Path $root 'scripts\wa.ps1'
$argsList = @('browse-health')
if ($Probe) { $argsList += '--probe' }
if ($Heal) { $argsList += '--heal' }
if ($Force) { $argsList += '--force' }
if ($Smoke) { $argsList += '--smoke' }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $wa @argsList
exit $LASTEXITCODE
