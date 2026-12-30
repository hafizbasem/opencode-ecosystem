<#
.SYNOPSIS
  Round 8 Gorev 1: Chrome Temiz Baslatma + Tek Kalici wa-join Sekmesi + OpenCode Browse 0.5.1 Ayarlari
  - Yalniz tab_lease bostayken (veya -Force ile) calisir (tab_lease desenine %100 uyumlu).
  - Tum mevcut Chrome pencerelerini (New Tab / about:blank zombileri ve wa-sabah dahil) zarifce kapatir.
  - Chrome Preferences icinde exit_type='Normal' ayarlar ('Restore pages?' uyarisi ASLA cikmaz!).
  - --restore-last-session OLMADAN tek temiz pencere acar, OpenCode Browse eklentisinin baglanmasini bekler.
  - OpenCode Browse 0.5.1 ayarlarini sertlestirir (window=current, grouping=shared, groupCollapse=auto,
    idleMinutes=10, muteTabs=on, handoffNotifications=always).
  - Tek wa-join sekmesini --id wa-join --group wa-join --keepOpen --keepVisible --allowedOrigins ile acar.
  - Oturum aciksa (#pane-side yuklu, QR yok) tab-lease observe --authorized gunceller; QR cikarsa DURUR ve uyarir!
#>
param(
  [switch]$Force,
  [int]$ExtensionWaitSeconds = 30,
  [int]$WaLoadWaitSeconds = 75,
  [string]$ProofScreenshot = ""
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$root = Split-Path -Parent $PSScriptRoot
$waPs1 = Join-Path $root 'scripts\wa.ps1'
$browseExe = Join-Path $env:USERPROFILE '.local\bin\browse.exe'
$chromeExe = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
if (-not (Test-Path -LiteralPath $chromeExe)) {
  $chromeExe = 'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe'
}

if (-not (Test-Path -LiteralPath $browseExe)) {
  Write-Output (@{ ok = $false; error = "browse.exe bulunamadi: $browseExe" } | ConvertTo-Json -Compress)
  exit 1
}
if (-not (Test-Path -LiteralPath $chromeExe)) {
  Write-Output (@{ ok = $false; error = "chrome.exe bulunamadi" } | ConvertTo-Json -Compress)
  exit 1
}

function Invoke-WaJson([string[]]$wArgs) {
  $raw = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $waPs1 @wArgs 2>&1 | Out-String).Trim()
  $i = $raw.IndexOf('{'); $j = $raw.LastIndexOf('}')
  if ($i -ge 0 -and $j -gt $i) {
    try { return ($raw.Substring($i, $j - $i + 1) | ConvertFrom-Json) } catch {}
  }
  return $null
}

function Invoke-BrowseJson([string]$tool, [string]$jsonPayload) {
  # PowerShell 5.1 native .exe cagrisinda cift tirnaklari korumak icin backslash ile kacir!
  $esc = $jsonPayload.Replace('\', '\\').Replace('"', '\"')
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $out = (& $browseExe $tool '--json' $esc 2>&1 | Out-String).Trim()
    return $out
  } finally {
    $ErrorActionPreference = $prevEap
  }
}

# 1) tab_lease kontrolu (aktif join/bridge kilidi varsa -Force olmadan dokunma!)
$tlBefore = Invoke-WaJson @('tab-lease', 'status')
if ($tlBefore -and $tlBefore.locked -and (-not $Force)) {
  Write-Output ([ordered]@{
    ok = $false
    reason = 'tab_lease_busy'
    owner = $tlBefore.owner
    remaining_seconds = $tlBefore.remaining_seconds
    hint = 'Aktif tab_lease bitmesini bekleyin veya -Force verin.'
  } | ConvertTo-Json -Depth 4)
  exit 2
}

# Kisa sureli recovery kirasi al (baska ajanlarin araya girmesini engeller)
$leaseTok = $null
$acq = Invoke-WaJson @('tab-lease', 'try-acquire', 'recovery', '--lease', '180', '--purpose', 'chrome-clean-start')
if ($acq -and $acq.acquired) { $leaseTok = [string]$acq.token }

try {
  # 2) Mevcut tum Chrome pencerelerini zarifce kapat (exit_type=Crashed olmasini onle)
  $beforeProcs = @(Get-Process -Name chrome -ErrorAction SilentlyContinue)
  $beforeCount = $beforeProcs.Count
  foreach ($p in $beforeProcs) {
    if ($p.MainWindowHandle -ne 0) {
      try { [void]$p.CloseMainWindow() } catch {}
    }
  }
  $deadline = (Get-Date).AddSeconds(6)
  while ((Get-Date) -lt $deadline) {
    if (@(Get-Process -Name chrome -ErrorAction SilentlyContinue).Count -eq 0) { break }
    Start-Sleep -Milliseconds 300
  }
  $leftovers = @(Get-Process -Name chrome -ErrorAction SilentlyContinue)
  if ($leftovers.Count -gt 0) {
    $leftovers | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 900
  }

  # 3) Chrome Preferences temizligi: exit_type='Normal', exited_cleanly=true (Restore pages? pop-up'ini tamamen engelle)
  $prefPath = Join-Path $env:LOCALAPPDATA 'Google\Chrome\User Data\Default\Preferences'
  $prefFixed = $false
  if (Test-Path -LiteralPath $prefPath) {
    try {
      $prefTxt = [System.IO.File]::ReadAllText($prefPath, [System.Text.Encoding]::UTF8)
      $prefTxt2 = $prefTxt -replace '"exit_type"\s*:\s*"Crashed"', '"exit_type":"Normal"'
      $prefTxt2 = $prefTxt2 -replace '"exited_cleanly"\s*:\s*false', '"exited_cleanly":true'
      if ($prefTxt2 -ne $prefTxt) {
        [System.IO.File]::WriteAllText($prefPath, $prefTxt2, (New-Object System.Text.UTF8Encoding($false)))
        $prefFixed = $true
      }
    } catch {}
  }

  # Onceki Chrome oturumundan kalma 'Sessions' tab restore dosyalarini arsivlemeden yalniz temiz tek pencere ile baslat
  # Not: Login cerezleri/IndexedDB/LocalStorage 'Default' profilinde 100% korunur; yalniz eski New Tab yigini geri gelmez!
  $sessDir = Join-Path $env:LOCALAPPDATA 'Google\Chrome\User Data\Default\Sessions'
  $sessCleared = 0
  if (Test-Path -LiteralPath $sessDir) {
    $sessBak = Join-Path $root ('data\backups\chrome-sessions-' + (Get-Date).ToString('yyyyMMdd-HHmmss'))
    New-Item -ItemType Directory -Path $sessBak -Force | Out-Null
    foreach ($sf in (Get-ChildItem -LiteralPath $sessDir -File -ErrorAction SilentlyContinue)) {
      try {
        Copy-Item -LiteralPath $sf.FullName -Destination (Join-Path $sessBak $sf.Name) -Force
        Remove-Item -LiteralPath $sf.FullName -Force
        $sessCleared++
      } catch {}
    }
  }

  # 4) Tek temiz Chrome penceresi DETACHED baslat (Win32_Process Create: betik bitince Chrome ASLA kapanmaz! --restore-last-session YOK!)
  $chromeCmd = "`"$chromeExe`" --no-first-run --no-default-browser-check --new-window --window-position=845,537 --window-size=1075,495 about:blank"
  $cr = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $chromeCmd }
  $launchedPid = [int]$cr.ProcessId

  # 5) OpenCode Browse eklentisinin yeniden baglanmasini bekle
  $extReady = $false
  $statusObj = $null
  $extDeadline = (Get-Date).AddSeconds($ExtensionWaitSeconds)
  while ((Get-Date) -lt $extDeadline) {
    Start-Sleep -Milliseconds 800
    try {
      $stRaw = (& $browseExe status --json 2>&1 | Out-String).Trim()
      if ($stRaw.StartsWith('{')) {
        $statusObj = $stRaw | ConvertFrom-Json
        if ($statusObj.connected -and $statusObj.extension -and $statusObj.extension.connected -and $statusObj.extension.browserConnected) {
          $extReady = $true
          break
        }
      }
    } catch {}
  }
  if (-not $extReady) {
    # Tek bir guvenli relay restart dene
    try { & $browseExe restart 2>&1 | Out-Null } catch {}
    Start-Sleep -Seconds 3
    try {
      $stRaw = (& $browseExe status --json 2>&1 | Out-String).Trim()
      if ($stRaw.StartsWith('{')) {
        $statusObj = $stRaw | ConvertFrom-Json
        $extReady = [bool]($statusObj.connected -and $statusObj.extension -and $statusObj.extension.connected)
      }
    } catch {}
  }
  if (-not $extReady) {
    Write-Output ([ordered]@{ ok = $false; reason = 'browse_extension_not_connected_after_launch'; chrome_pid = $launchedPid; status = $statusObj } | ConvertTo-Json -Depth 5)
    exit 3
  }

  # 6) OpenCode Browse 0.5.1 ayarlarini sertlestir (groupCollapse=off: wa-join sekmesi kullaniciya hep gorunur)
  $setJson = '{"set":{"window":"current","grouping":"shared","groupCollapse":"off","idleMinutes":10,"muteTabs":"on","handoffNotifications":"always"}}'
  $settingsRes = $null
  try {
    $sr = Invoke-BrowseJson 'settings' $setJson
    if ($sr.StartsWith('{')) { $settingsRes = $sr | ConvertFrom-Json }
  } catch {}

  # 7) Tek kalici wa-join sekmesini OpenCode Browse 0.5.1 yerel parametreleriyle ac (--id wa-join --keepOpen --keepVisible --allowedOrigins)
  $newTabJson = '{"action":"new","id":"wa-join","group":"wa-join","keepOpen":true,"keepVisible":true,"allowedOrigins":["https://web.whatsapp.com","https://chat.whatsapp.com"],"url":"https://web.whatsapp.com/"}'
  $ntRaw = Invoke-BrowseJson 'tabs' $newTabJson
  $ntObj = if ($ntRaw.StartsWith('{')) { $ntRaw | ConvertFrom-Json } else { $null }
  $waTabId = if ($ntObj -and $ntObj.tab) { $ntObj.tab } else { $null }
  if (-not $waTabId) {
    Write-Output ([ordered]@{ ok = $false; reason = 'wa_join_tab_create_failed'; raw = $ntRaw } | ConvertTo-Json -Depth 4)
    exit 4
  }

  # 8) WhatsApp Web DOM hazirligini izle (oturum acik vs QR kontrolu — QR cikarsa DUR!)
  $waState = 'loading'
  $domInfo = $null
  $pyBin = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
  $waDeadline = (Get-Date).AddSeconds($WaLoadWaitSeconds)
  while ((Get-Date) -lt $waDeadline) {
    Start-Sleep -Seconds 2
    try {
      $evPy = @'
import json, subprocess, sys
exe = sys.argv[1]
expr = (
    '(() => {'
    ' const pane = !!document.querySelector("#pane-side");'
    ' const rows = document.querySelectorAll("#pane-side [role=row], #pane-side [role=listitem]").length;'
    ' const qr = !!(document.querySelector("canvas[aria-label*=Scan],[data-ref],[data-testid=qrcode]")'
    '   || /scan this qr|log in with phone number|link with phone number/i.test((document.body.innerText||"").slice(0,500)));'
    ' const loading = !!document.querySelector("[data-testid=wa-web-loading-screen]")'
    '   || /Loading your chats|Your messages are downloading|Syncing/i.test((document.body.innerText||"").slice(0,500));'
    ' return JSON.stringify({url:location.href,title:document.title,pane:pane,rows:rows,qr:qr,loading:loading,vis:document.visibilityState});'
    '})()'
)
r = subprocess.run([exe, "eval", "--json", json.dumps({"tab": "wa-join", "expression": expr})], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=12)
if r.returncode == 0 and r.stdout.strip():
    raw = r.stdout.strip()
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, str) and parsed.startswith("{"):
            print(parsed)
        elif isinstance(parsed, dict):
            print(parsed.get("value") if isinstance(parsed.get("value"), str) else json.dumps(parsed))
    except Exception:
        pass
'@
      $evRaw = ($evPy | & $pyBin -X utf8 - $browseExe 2>$null | Out-String).Trim()
      if ($evRaw.StartsWith('{')) {
        $domInfo = $evRaw | ConvertFrom-Json
        if ($domInfo.pane -and (-not $domInfo.qr)) {
          $waState = 'ok'
          break
        }
        if ($domInfo.qr -and (-not $domInfo.pane)) {
          $waState = 'qr'
          break
        }
      }
    } catch {}
  }

  # 9) tab_lease baseline'ini yetkili sekilde guncelle (tab-ID sapma alarmi olmasin!)
  $obsArgs = @('tab-lease', 'observe', '--tab-id', [string]$waTabId, '--url', 'https://web.whatsapp.com/', '--state', $waState, '--observer', 'antigravity', '--authorized')
  if ($waState -eq 'ok') { $obsArgs += '--no-notify' }
  $obsRes = Invoke-WaJson $obsArgs

  # QR ciktiysa koordinatore telefon-kodu yolu hazir bildirimi birak ve DUR
  if ($waState -eq 'qr') {
    [void](Invoke-WaJson @('bus', 'post', 'ALTYAPI', 'ses_chrome_clean', "Temiz Chrome acildi (tab=$waTabId) ancak WhatsApp QR/giris ekrani cikti — DURULDU; telefon-kodu giris yolu hazir (wa.ps1 auth-assist).", '--tag', 'UYARI', '--target', 'KOORDINATOR'))
  }

  # Kanit ekran goruntusu istenmisse browse screenshot ile al (odak calmaz!)
  $shotRes = $null
  if ($ProofScreenshot) {
    try {
      $shOut = (& $browseExe screenshot --tab wa-join --output $ProofScreenshot 2>&1 | Out-String).Trim()
      $shotRes = @{ ok = (Test-Path -LiteralPath $ProofScreenshot); path = $ProofScreenshot; raw = $shOut.Substring(0, [Math]::Min(180, $shOut.Length)) }
    } catch { $shotRes = @{ ok = $false; error = $_.Exception.Message } }
  }

  $tabsAfterRaw = (& $browseExe tabs 2>&1 | Out-String).Trim()
  $tabsAfter = if ($tabsAfterRaw.StartsWith('{')) { $tabsAfterRaw | ConvertFrom-Json } else { $null }
  $chromeWinCnt = @(Get-Process -Name chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }).Count

  [ordered]@{
    ok = ($waState -eq 'ok')
    wa_state = $waState
    qr_required = ($waState -eq 'qr')
    before_chrome_procs = $beforeCount
    preferences_exit_normal_fixed = $prefFixed
    stale_session_files_cleared = $sessCleared
    chrome_window_count_after = $chromeWinCnt
    wa_tab_id = $waTabId
    wa_named_id = 'wa-join'
    dom = $domInfo
    browse_settings_applied = ($null -ne $settingsRes)
    tab_lease_observe = $obsRes
    tabs_after = $tabsAfter
    proof_screenshot = $shotRes
  } | ConvertTo-Json -Depth 6
} finally {
  if ($leaseTok) {
    try { [void](Invoke-WaJson @('tab-lease', 'release', 'recovery', '--token', $leaseTok)) } catch {}
  }
}
