# Bagimsiz Gozlemlenebilirlik Probu — SIFIR MCP Bagimliligi (Round 4 D2 + Round 9 Track B, v2.20)
# Denetci <-> Supervizor karsilikli izlemesinde ortak-mod MCP hatasi kor noktasini kaldirir:
# - MCP sunucusunu veya Web Panel RPC'sini KULLANMAZ (HAJJBOT_FAST_API=0)
# - SQLite'i salt-okunur (?mode=ro) okur, TCP 8765 / 19988 / 28900 portlarini, Chrome pencere sayisini,
#   STOP dosyasini, mcp_epoch.json, alarms-active.json ve outbox-delivery-ledger.jsonl butunlugunu bagimsiz olcer.
# - -Compact: LLM baglamina <900 B ozet doner.
# - -NotifyOnFail: P0 bulgu varsa MCP'ye ihtiyac duymadan dogrudan logs/alarms-active.json + Koordinator/Supervizor inbox yazar!
# Kullanim:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\independent-probe.ps1 -Compact
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\independent-probe.ps1 -Compact -NotifyOnFail
param(
  [string]$Root = '',
  [switch]$Compact = $false,
  [switch]$NotifyOnFail = $false
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = $codeRoot }
$env:HAJJBOT_FAST_API = '0'
$env:HAJJBOT_ROOT = $Root
$env:PYTHONPATH = (Join-Path $codeRoot 'src')
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }

function Test-TcpPort([string]$HostName, [int]$Port, [int]$TimeoutMs = 500) {
  $c = $null
  try {
    $c = New-Object System.Net.Sockets.TcpClient
    $iar = $c.BeginConnect($HostName, $Port, $null, $null)
    if ($iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) {
      $c.EndConnect($iar)
      return $true
    }
    return $false
  } catch { return $false } finally { if ($c) { try { $c.Close() } catch {} } }
}

$stopFile = Join-Path $Root 'STOP-COORDINATOR.txt'
$panelUp = Test-TcpPort '127.0.0.1' 8765 500
$browseUp = Test-TcpPort '127.0.0.1' 19988 500
$agentdUp = Test-TcpPort '127.0.0.1' 28900 500
$chromeWins = @(Get-Process chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero })
$chromeWinCount = $chromeWins.Count

$pyScript = @'
import json, os, sqlite3
from pathlib import Path
from hajjbot import config, comptia, agent_bus, browse_health

root = Path(os.environ["HAJJBOT_ROOT"])
config.ROOT = root
config.reload_if_changed(force=True)
dbp = config.rel_path("db")
out = {"db_exists": dbp.exists(), "db_paused": False}
if dbp.exists():
    c = sqlite3.connect(dbp.resolve().as_uri() + "?mode=ro", uri=True, timeout=3.0)
    c.row_factory = sqlite3.Row
    try:
        out["total_groups"] = int(c.execute("SELECT COUNT(*) FROM groups").fetchone()[0])
        out["pending_check"] = int(c.execute("SELECT COUNT(*) FROM groups WHERE status='pending_check'").fetchone()[0])
        out["unchecked"] = int(c.execute("SELECT COUNT(*) FROM groups WHERE status='unchecked'").fetchone()[0])
        paused_r = c.execute("SELECT value FROM state WHERE key='paused'").fetchone()
        out["db_paused"] = json.loads(paused_r["value"]) if paused_r else False
        last_att = c.execute("SELECT ts, outcome FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
        out["last_attempt"] = dict(last_att) if last_att else None
    finally:
        c.close()

try:
    out["outbox_sla"] = comptia.outbox_sla_stats(paused=bool(out.get("db_paused")))
except TypeError:
    out["outbox_sla"] = comptia.outbox_sla_stats()
out["outbox_integrity"] = comptia.outbox_integrity_audit()
out["chat_integrity"] = agent_bus.verify_chat_integrity()
out["browse_log"] = browse_health.analyze_relay_log()
out["active_alarms_count"] = len(agent_bus.read_active_alarms(limit=20))
ep_p = root / "data" / "mcp_epoch.json"
if ep_p.exists():
    try:
        out["mcp_epoch"] = json.loads(ep_p.read_text(encoding="utf-8-sig"))
    except Exception:
        out["mcp_epoch"] = None
print(json.dumps(out, ensure_ascii=False))
'@

$pyOutRaw = ($pyScript | & $py -X utf8 - 2>&1 | Out-String).Trim()
$pyObj = $null
try {
  $i = $pyOutRaw.IndexOf('{')
  $j = $pyOutRaw.LastIndexOf('}')
  if ($i -ge 0 -and $j -gt $i) { $pyObj = $pyOutRaw.Substring($i, $j - $i + 1) | ConvertFrom-Json }
} catch {}

# Bagimsiz P0/P1 bulgu tespiti (MCP olmadan)
$alerts = @()
if (-not $panelUp) { $alerts += 'P0:web_panel_8765_down' }
if (-not $browseUp) { $alerts += 'P0:browse_relay_19988_down' }
if ($chromeWinCount -gt 2) { $alerts += "P1:chrome_window_bloat:$chromeWinCount" }
if ($null -eq $pyObj -or (-not $pyObj.db_exists)) { $alerts += 'P0:sqlite_db_missing' }
else {
  if ($pyObj.outbox_integrity -and $pyObj.outbox_integrity.lost_messages_count -gt 0) {
    $alerts += "P0:outbox_silent_loss:$($pyObj.outbox_integrity.lost_messages_count)"
  }
  if ($pyObj.chat_integrity -and (-not $pyObj.chat_integrity.ok)) {
    $alerts += 'P0:chat_log_integrity_broken'
  }
  if ($pyObj.outbox_sla -and $pyObj.outbox_sla.critical_breach -and (-not $pyObj.db_paused)) {
    $alerts += "P1:outbox_sla_critical:$($pyObj.outbox_sla.max_outbox_minutes)m"
  }
}

$notified = $false
if ($NotifyOnFail -and $alerts.Count -gt 0) {
  $nowIso = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
  $alarmSummary = ($alerts -join ', ')
  $alPath = Join-Path $Root 'logs\alarms-active.json'
  $alList = @()
  if (Test-Path -LiteralPath $alPath) {
    try {
      $loaded = Get-Content -LiteralPath $alPath -Raw -Encoding UTF8 | ConvertFrom-Json
      if ($loaded -is [System.Collections.IEnumerable]) { $alList = @($loaded) }
    } catch { $alList = @() }
  }
  $entry = [ordered]@{
    content_hash = 'indprobe_' + (Get-Date).ToString('yyyyMMddHH')
    ts = $nowIso
    severity = if ($alarmSummary -like '*P0:*') { 'P0' } else { 'P1' }
    source = '[INDEPENDENT-PROBE #oob000]'
    title = "Bagimsiz Prob Alarmi: $alarmSummary"
    evidence = "panel=$panelUp browse=$browseUp chrome_wins=$chromeWinCount"
    recommendation = 'MCP/Web Panel bagimsiz kontrol edildi; Koordinator ve Supervizor acil incelemeli.'
  }
  $alList = @($alList | Where-Object { $_.content_hash -ne $entry.content_hash }) + @($entry)
  $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
  [System.IO.File]::WriteAllText($alPath, ($alList | Select-Object -Last 50 | ConvertTo-Json -Depth 5), $utf8NoBom)
  $inboxDir = Join-Path $Root 'data\agent_inbox'
  if (-not (Test-Path -LiteralPath $inboxDir)) { New-Item -ItemType Directory -Path $inboxDir -Force | Out-Null }
  $ibRec = ([ordered]@{
    id = 'oob_' + (Get-Date).ToString('yyyyMMdd_HHmmss')
    ts = $nowIso
    sender_role = 'INDEPENDENT_PROBE'
    signature = '[INDEPENDENT-PROBE #oob000]'
    tag = 'ALARM'
    text = $entry.title
    message_is_not_task = $true
    read = $false
  } | ConvertTo-Json -Compress)
  foreach ($roleFile in @('koordinator.jsonl', 'supervizor.jsonl')) {
    [System.IO.File]::AppendAllText((Join-Path $inboxDir $roleFile), ($ibRec + "`n"), $utf8NoBom)
  }
  $notified = $true
}

if ($Compact) {
  $res = [ordered]@{
    ok = ($null -ne $pyObj -and $pyObj.db_exists -eq $true -and $alerts.Count -eq 0)
    compact = $true
    mode = 'independent_out_of_band_no_mcp'
    at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
    stop = (Test-Path -LiteralPath $stopFile)
    ports = [ordered]@{ panel = $panelUp; browse = $browseUp; agentd = $agentdUp }
    chrome_wins = $chromeWinCount
    paused = if ($pyObj) { $pyObj.db_paused } else { $null }
    pending = if ($pyObj) { $pyObj.pending_check } else { $null }
    outbox = if ($pyObj -and $pyObj.outbox_sla) { $pyObj.outbox_sla.outbox_total } else { $null }
    lost = if ($pyObj -and $pyObj.outbox_integrity) { $pyObj.outbox_integrity.lost_messages_count } else { $null }
    chat_ok = if ($pyObj -and $pyObj.chat_integrity) { $pyObj.chat_integrity.ok } else { $null }
    mcp_epoch = if ($pyObj -and $pyObj.mcp_epoch) { $pyObj.mcp_epoch.epoch } else { $null }
    alerts = $alerts
    notified_oob = $notified
  }
  $res | ConvertTo-Json -Depth 5 -Compress
  exit 0
}

$res = [ordered]@{
  ok = ($null -ne $pyObj -and $pyObj.db_exists -eq $true)
  probe_mode = 'independent_out_of_band_no_mcp'
  at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
  stop_file_present = (Test-Path -LiteralPath $stopFile)
  chrome_window_count = $chromeWinCount
  ports = [ordered]@{
    web_panel_8765 = $panelUp
    browse_relay_19988 = $browseUp
    ajan_agentd_28900 = $agentdUp
  }
  alerts = $alerts
  notified_oob = $notified
  snapshot = $pyObj
}
$res | ConvertTo-Json -Depth 7
exit 0
