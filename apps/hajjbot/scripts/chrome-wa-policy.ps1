# Chrome Memory Saver / WhatsApp Web aktif-site politikasi salt-okunur denetleyici (Komple Paket #7, v2.14)
# Chrome dosyalarini YAZMAZ; yalniz web.whatsapp.com adresinin arka plan uyutma (Memory Saver / tab discarding)
# istisna listesinde olup olmadigini denetler ve eksikse tek adimlik ayari raporlar.
param(
  [string]$ProfileDir = (Join-Path $env:LOCALAPPDATA 'Google\Chrome\User Data\Default')
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$prefPath = Join-Path $ProfileDir 'Preferences'
$localStatePath = Join-Path (Split-Path -Parent $ProfileDir) 'Local State'

$result = [ordered]@{
  ok = $true
  profile_dir = $ProfileDir
  preferences_exists = (Test-Path -LiteralPath $prefPath)
  local_state_exists = (Test-Path -LiteralPath $localStatePath)
  memory_saver_state = 'unknown'
  wa_exempt_from_discard = $false
  exceptions = @()
  recommendation = ''
}

if (Test-Path -LiteralPath $localStatePath) {
  try {
    $ls = Get-Content -LiteralPath $localStatePath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($ls.performance_tuning -and $null -ne $ls.performance_tuning.high_efficiency_mode) {
      $st = $ls.performance_tuning.high_efficiency_mode.state
      $result.memory_saver_state = switch ($st) {
        0 { 'disabled' }
        1 { 'enabled_on_timer' }
        2 { 'enabled' }
        default { [string]$st }
      }
    }
    if ($ls.tab_stats) {
      $result.tab_discards_urgent = [int]($ls.tab_stats.discards_urgent)
      $result.tab_discards_proactive = [int]($ls.tab_stats.discards_proactive)
    }
  } catch {}
}

if (Test-Path -LiteralPath $prefPath) {
  try {
    $pf = Get-Content -LiteralPath $prefPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $exc = @()
    # Chrome 159 hem yerel performance_tuning hem de Google hesap senkronlu account_values.performance_tuning altini kullanir!
    $tdNodes = @()
    if ($pf.performance_tuning -and $pf.performance_tuning.tab_discarding) { $tdNodes += $pf.performance_tuning.tab_discarding }
    if ($pf.account_values -and $pf.account_values.performance_tuning -and $pf.account_values.performance_tuning.tab_discarding) {
      $tdNodes += $pf.account_values.performance_tuning.tab_discarding
    }
    foreach ($td in $tdNodes) {
      if ($td.exceptions) { $exc += @($td.exceptions) }
      if ($td.exceptions_with_time) { $exc += @($td.exceptions_with_time.PSObject.Properties.Name) }
    }
    $exc = @($exc | Where-Object { $_ } | Select-Object -Unique)
    $result.exceptions = $exc
    $result.wa_exempt_from_discard = (@($exc | Where-Object { $_ -match 'web\.whatsapp\.com|whatsapp\.com' }).Count -gt 0)
  } catch {
    $result.parse_error = $_.Exception.Message
  }
}

if ($result.wa_exempt_from_discard -or $result.memory_saver_state -eq 'disabled') {
  $urg = if ($null -ne $result.tab_discards_urgent) { [int]$result.tab_discards_urgent } else { 0 }
  if ($urg -gt 0) {
    $result.recommendation = "OK: web.whatsapp.com Memory Saver istisnasinda; ancak Chrome acil RAM baskisiyla $urg sekme atmis (discards_urgent=$urg) — gereksiz arastirma sekmelerini kapali tutun."
  } else {
    $result.recommendation = 'OK: web.whatsapp.com arka plan uyutma (Memory Saver) korumasinda.'
  }
} else {
  $result.recommendation = "Chrome -> Ayarlar -> Performans -> 'Bu siteleri her zaman etkin tut' listesine web.whatsapp.com ekleyin (eval 40sn donma ve arka plan uyutmayi engeller)."
}

$result | ConvertTo-Json -Depth 5
