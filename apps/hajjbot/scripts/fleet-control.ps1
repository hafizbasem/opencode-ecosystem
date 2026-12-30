# Tek-Komutluk Filo Suspend / Resume / Status Kontrol Araci (Round 4 D3, v2.16)
# - Elle 8 pause + STOP dosyasi + 11 oturum bildirimi zincirini standart tek komuta indirir.
# - OpenCode dahili opencode.db'sine ASLA yazmaz; otomasyon pause/resume icin hazir eylem listesi uretir.
# - `-DryRun` ile hicbir dosya/DB degistirmeden onizleme yapilabilir.
# Kullanim:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\fleet-control.ps1 -Action status
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\fleet-control.ps1 -Action suspend -Reason "bakim" [-DryRun]
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\fleet-control.ps1 -Action resume -Reason "devam" [-DryRun]
param(
  [Parameter(Mandatory = $true)][ValidateSet('status', 'suspend', 'resume')][string]$Action,
  [string]$Reason = 'operator',
  [string]$Root = '',
  [switch]$DryRun,
  [switch]$SyncAutomations
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = $codeRoot }
$env:HAJJBOT_ROOT = $Root
$env:PYTHONPATH = (Join-Path $codeRoot 'src')
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }

$stopFile = Join-Path $Root 'STOP-COORDINATOR.txt'
$wa = Join-Path $codeRoot 'scripts\wa.ps1'

function Invoke-PyJson([string]$code) {
  $raw = ($code | & $py -X utf8 - 2>&1 | Out-String).Trim()
  $i = $raw.IndexOf('{')
  $j = $raw.LastIndexOf('}')
  if ($i -ge 0 -and $j -gt $i) { return ($raw.Substring($i, $j - $i + 1) | ConvertFrom-Json) }
  return $null
}

$cfgPath = Join-Path $Root 'config.json'
$cfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
$schedKeys = @()
if ($cfg -and $cfg.agent_schedules) {
  $schedKeys = @($cfg.agent_schedules.PSObject.Properties | ForEach-Object {
    [ordered]@{
      key = $_.Name
      automation_id = $_.Value.automation_id
      session = $_.Value.session
      interval_minutes = $_.Value.interval_minutes
    }
  })
}

if ($Action -eq 'status') {
  $st = Invoke-PyJson @"
import json, os
from pathlib import Path
from hajjbot import config, db, core, comptia, watchdog
config.ROOT = Path(os.environ['HAJJBOT_ROOT'])
config.reload_if_changed(force=True)
c = db.connect()
db.init_db(c)
g = core.guard(c)
wd = watchdog.check_health(c)
print(json.dumps({
  'db_paused': g['paused'],
  'stop_active': g['stop_active'],
  'lock_active': bool((g.get('lock') or {}).get('active')),
  'watchdog_overall': wd['overall'],
  'issues_count': len(wd['issues']),
  'outbox_integrity': comptia.outbox_integrity_audit(),
}, ensure_ascii=False))
c.close()
"@
  [ordered]@{
    ok = $true
    action = 'status'
    stop_file_present = (Test-Path -LiteralPath $stopFile)
    stop_file = $stopFile
    state = $st
    automations = $schedKeys
  } | ConvertTo-Json -Depth 6
  exit 0
}

if ($Action -eq 'suspend') {
  $actions = @()
  if (-not $DryRun) {
    $msg = "STOP - Fleet suspend ($((Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))): $Reason. Bu dosya varken HICBIR ajan yeni tur baslatmaz."
    [System.IO.File]::WriteAllText($stopFile, $msg + "`r`n", (New-Object System.Text.UTF8Encoding($false)))
    $actions += 'created_STOP-COORDINATOR.txt'
    $null = Invoke-PyJson @"
import json, os
from pathlib import Path
from hajjbot import config, db, core, agent_bus, identities, execution_plane
config.ROOT = Path(os.environ['HAJJBOT_ROOT'])
config.reload_if_changed(force=True)
c = db.connect()
db.init_db(c)
core.pause(c, 'fleet-control suspend: ' + $(ConvertTo-Json $Reason))
ko_sid = next((v.get('session_id') for v in (identities.load_registry().get('agents') or {}).values() if v.get('role') == 'KOORDINATOR'), 'ses_d66faab96ffeE81PWuCHl0tN2U')
pl = execution_plane.detect_caller_plane(allow_web_ui=True).get('plane')
bus_role, bus_sid = ('ANTIGRAVITY', 'ses_antigravity_f8365f') if pl == 'antigravity' else ('KOORDINATOR', ko_sid)
agent_bus.post_message(bus_role, bus_sid, 'Karar: Filo duraklatildi (suspend) cunku ' + $(ConvertTo-Json $Reason), tag='KARAR', conn=c)
print(json.dumps({'paused': True}))
c.close()
"@
    $actions += 'db_paused'
    $actions += 'bus_karar_logged'
  } else {
    $actions += 'dry_run_no_changes'
  }
  [ordered]@{
    ok = $true
    action = 'suspend'
    dry_run = [bool]$DryRun
    reason = $Reason
    stop_file_present = (Test-Path -LiteralPath $stopFile)
    actions_taken = $actions
    opencode_automations_to_pause = $schedKeys
    note = 'OpenCode otomasyonlari opencode.db salt-okunur kurali geregi OpenCode UI/automation araciyla pause edilmelidir.'
  } | ConvertTo-Json -Depth 6
  exit 0
}

if ($Action -eq 'resume') {
  $actions = @()
  $postCheck = $null
  if (-not $DryRun) {
    if (Test-Path -LiteralPath $stopFile) {
      Remove-Item -LiteralPath $stopFile -Force
      $actions += 'removed_STOP-COORDINATOR.txt'
    }
    $postCheck = Invoke-PyJson @"
import json, os
from pathlib import Path
from hajjbot import config, db, core, watchdog, agent_bus, comptia, identities, opencode_client, opencode_control, execution_plane
config.ROOT = Path(os.environ['HAJJBOT_ROOT'])
config.reload_if_changed(force=True)
c = db.connect()
db.init_db(c)
core.resume(c, 'fleet-control resume: ' + $(ConvertTo-Json $Reason))
hl = watchdog.heal(c, rearm=False)
reg_agents = list((identities.load_registry().get('agents') or {}).values())
ko_sid = next((v.get('session_id') for v in reg_agents if v.get('role') == 'KOORDINATOR'), 'ses_d66faab96ffeE81PWuCHl0tN2U')
pl = execution_plane.detect_caller_plane(allow_web_ui=True).get('plane')
bus_role, bus_sid = ('ANTIGRAVITY', 'ses_antigravity_f8365f') if pl == 'antigravity' else ('KOORDINATOR', ko_sid)
agent_bus.post_message(bus_role, bus_sid, 'Karar: Filo devam ettirildi (resume) cunku ' + $(ConvertTo-Json $Reason), tag='KARAR', conn=c)
# R14-B30 + R16-B1/B3: Resmi OpenCode HttpApi (/api/session/{id}/prompt) ile baglam-kirici uyandirma + opsiyonel otomasyon sync
nudged_roles = []
auto_sync = None
is_live_root = str(config.ROOT.resolve()).lower() == str(Path($(ConvertTo-Json $codeRoot)).resolve()).lower()
for v in reg_agents:
  role_u = str(v.get('role') or '').upper()
  sid = v.get('session_id')
  if is_live_root and role_u in ('KOORDINATOR', 'KOPRU', 'SUPERVIZOR', 'IZLEME') and sid and not os.environ.get('HAJJBOT_SKIP_RESUME_NUDGE'):
    nres = opencode_control.dispatch_session_prompt(
      sid,
      f'[FLEET RESUME — STOP KALDIRILDI] Kullanici acikca STOP korumasini kaldirdi: STOP-COORDINATOR.txt silindi, SQLite paused=False (can_attempt=True, cap=100). Once gercek aracla (hajjbot_status) dogrula, eski STOP mesajini tekrarlama, canli operasyona gec ({role_u}).',
      delivery='steer',
      resume=True,
      caller_note='fleet-control resume',
    )
    nudged_roles.append({'role': role_u, 'sid': sid, 'ok': bool(nres.get('ok')), 'inbox_id': nres.get('inbox_id'), 'elapsed_ms': nres.get('elapsed_ms')})
if is_live_root and $(if ($SyncAutomations) { 'True' } else { 'False' }):
  auto_sync = opencode_control.sync_split_brain_automations(c, dry_run=False)
print(json.dumps({
  'resumed': True,
  'watchdog_overall': hl.get('overall'),
  'reaped': hl.get('reaped'),
  'nudged_roles': nudged_roles,
  'automations_synced': auto_sync,
  'outbox_integrity': comptia.outbox_integrity_audit(),
}, ensure_ascii=False))
c.close()
"@
    $actions += 'db_resumed'
    $actions += 'watchdog_healed'
    $actions += 'bus_karar_logged'
  } else {
    $actions += 'dry_run_no_changes'
  }
  [ordered]@{
    ok = $true
    action = 'resume'
    dry_run = [bool]$DryRun
    reason = $Reason
    stop_file_present = (Test-Path -LiteralPath $stopFile)
    actions_taken = $actions
    post_resume_verification = $postCheck
    opencode_automations_to_resume = $schedKeys
    freshness_verify_hint = 'Baslatmadan 5 dk sonra scripts\independent-probe.ps1 ile tum ajan tur tazeligini dogrulayin.'
  } | ConvertTo-Json -Depth 6
  exit 0
}
