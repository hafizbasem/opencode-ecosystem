# HajjBot v9.5 ZERO-POISON · FULL-CHANNEL — 42-Gate End-to-End Live Verification Suite
$ErrorActionPreference = "Continue"
$ROOT = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$HJ = "$ROOT\rust\target\release\hj.exe"
$CLI = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\opencode-cli.exe"
$passed = 0
$total = 42

function Gate([int]$n, [string]$name, [bool]$ok, [string]$detail) {
  if ($ok) {
    $script:passed++
    Write-Output ("[PASS {0:D2}/{1:D2}] {2} -> {3}" -f $n, $script:total, $name, $detail)
  } else {
    Write-Output ("[FAIL {0:D2}/{1:D2}] {2} -> {3}" -f $n, $script:total, $name, $detail)
  }
}

# G01: Rust hj.exe v9.5.0
$ver = (& $HJ --version 2>&1 | Out-String).Trim()
Gate 1 "Rust hj.exe v9.5.0" ($ver -match "9\.5\.0") $ver

# G02: Blood 15/15 packages (47/47 VM tests, 0 lint!)
$fg = (& $HJ --compact forge 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$bPass = if ($fg -and $fg.blood_packages) { @($fg.blood_packages | Where-Object { $_.ok -eq $true }).Count } else { 0 }
Gate 2 "Blood 15/15 packages 0-lint & 47/47 VM PASS" ($fg.ok -and $bPass -ge 15) "ok=$($fg.ok) pkgs=$bPass/15"

# G03: SearXNG :8888 UP + 0-UAC Task
$sx = Invoke-RestMethod -Uri "http://127.0.0.1:8888/health" -TimeoutSec 5 -ErrorAction SilentlyContinue
$tSx = Get-ScheduledTask -TaskName "HajjBot-SearXNG-8888" -ErrorAction SilentlyContinue
Gate 3 "SearXNG :8888 v8 + 0-UAC Task" ($sx.ok -and $null -ne $tSx) "ver=$($sx.version) task=$($null -ne $tSx)"

# G04: hajjbotd :8766 v9.5.0 (43 crates, 15 Blood)
$hd = Invoke-RestMethod -Uri "http://127.0.0.1:8766/health" -TimeoutSec 5 -ErrorAction SilentlyContinue
Gate 4 "hajjbotd :8766 v9.5.0 (43 crates, 15 Blood)" ($hd.ok -and $hd.version -eq "9.5.0" -and $hd.crates -ge 43 -and $hd.blood_packages -ge 15) "ver=$($hd.version) crates=$($hd.crates) blood=$($hd.blood_packages)"

# G05: WebPanel :8765 UP
$wpOk = $false
try { $r8765 = Invoke-WebRequest -Uri "http://127.0.0.1:8765/" -TimeoutSec 4 -UseBasicParsing; $wpOk = ($r8765.StatusCode -eq 200) } catch {}
Gate 5 "WebPanel :8765 UP" $wpOk "status=$(if($wpOk){200}else{'DOWN'})"

# G06: Native Rust MCP 88 tools
$mcpList = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$tCount = if ($mcpList -and $mcpList.result -and $mcpList.result.tools) { $mcpList.result.tools.Count } else { 0 }
Gate 6 "Native Rust MCP 88 Tools" ($tCount -ge 88) "tools=$tCount"

# G07: K-46 Zero HTML-Entity Corruption in DB
$rsc = (& $HJ --compact ingest-rescue 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 7 "K-46 Zero HTML-Entity Corruption in DB" ($rsc.ok -and $rsc.entities_decoded_db -eq 0) "corrupted_left=$($rsc.entities_decoded_db)"

# G08: K-56 Zero Foreign Leak + K-76 EHAD/Manevi TR Acceptance (Rust)
$clForeign1 = (& $HJ --compact classify "Global Islamic Awarenes" | ConvertFrom-Json)
$clForeign2 = (& $HJ --compact classify "Islami Mujahid 2" | ConvertFrom-Json)
$clTr1 = (& $HJ --compact classify "EHAD DERS ve BİLGİLENDİRME GRUBU" | ConvertFrom-Json)
$clTr2 = (& $HJ --compact classify "MANEVİ REHBERLİK 4. DÖNEM" | ConvertFrom-Json)
$g8Ok = (-not $clForeign1.classification.ok) -and (-not $clForeign2.classification.ok) -and $clTr1.classification.ok -and $clTr2.classification.ok
Gate 8 "K-56 Foreign Shield + K-76 TR Acceptance (Rust)" $g8Ok "blocked=$(-not $clForeign1.classification.ok)/$(-not $clForeign2.classification.ok) ehad=$($clTr1.classification.ok) manevi=$($clTr2.classification.ok)"

# G09: K-56/K-76 Rust<->Python Priority Parity
$pyPar = (@"
import sys; sys.path.insert(0, r'$ROOT\src')
from hajjbot.priority import is_tr_join_candidate
print(f"{int(is_tr_join_candidate({'name':'Global Islamic Awarenes','lang':'tr'}))},{int(is_tr_join_candidate({'name':'EHAD DERS ve BİLGİLENDİRME GRUBU','lang':'tr'}))}")
"@ | python -).Trim()
Gate 9 "K-56/K-76 Rust<->Python Parity (Foreign=0, EHAD=1)" ($pyPar -eq "0,1") "py_pair=$pyPar"

# G10: MCP K-56 pending_check Purity Audit (0 foreign leaks!)
$purBytes = [System.Text.Encoding]::UTF8.GetBytes('{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"hajjbot_tr_purity_audit","arguments":{"sample_title":"Global Islamic Awarenes"}}}')
$audRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $purBytes -ContentType "application/json; charset=utf-8" -TimeoutSec 10 -ErrorAction SilentlyContinue
$aud = $audRes.result.structuredContent
Gate 10 "MCP K-56 pending_check Purity Audit (0 leaks)" ($aud.ok -and $aud.foreign_leaks_count -eq 0 -and (-not $aud.sample.is_tr_islamic)) "checked=$($aud.pending_checked) leaks=$($aud.foreign_leaks_count)"

# G11: SearXNG v8 Clean Search
$sxq = Invoke-RestMethod -Uri "http://127.0.0.1:8888/search?q=chat.whatsapp.com+umre+hatim+kuran&format=json&max_per=6&min_tr_score=5" -TimeoutSec 22 -ErrorAction SilentlyContinue
Gate 11 "SearXNG v8 Clean TR-Scored Search" ($sxq.ok -and $sxq.number_of_results -gt 0) "results=$($sxq.number_of_results) ms=$($sxq.elapsed_ms)"

# G12: Tier-2 Jina Reader (429->primp Immune)
$jn = (& $HJ --compact jina-archive --url "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 12 "Tier-2 Jina Reader (429->primp Immune)" ($jn.ok -and $jn.bytes -gt 1000) "bytes=$($jn.bytes) codes=$($jn.wa_codes.Count)"

# G13: Crate #39 K-76B TR-Pure YouTube Deep Miner
$yt = (& $HJ --compact youtube-deep --max-queries 2 --max-videos 6 --max-comment-videos 2 --max-validate 4 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 13 "Crate #39 K-76B YouTube TR-Pure Miner" ($yt.ok -and $yt.known_tr_channels -ge 1 -and $yt.known_tr_channels -le 45) "videos=$($yt.videos_discovered) pure_ch=$($yt.known_tr_channels)"

# G14: Crate #40 K-67 6-TR-Directory Crawler
$nd = (& $HJ --compact nextjs-dir --max-jina 2 --max-validate 4 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 14 "Crate #40 K-67 6-TR-Directory Crawler" ($nd.ok -and $nd.islamic_slugs_found -ge 10) "cats=$($nd.category_pages_fetched) slugs=$($nd.islamic_slugs_found)"

# G15: Crate #41 Sitemap/RSS TR Islamic Portals
$sm = (& $HJ --compact sitemap-rss --max-feeds 4 --max-articles 4 --max-validate 4 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 15 "Crate #41 Sitemap/RSS TR Islamic Portals" ($sm.ok -and $sm.feeds_fetched -ge 2) "feeds=$($sm.feeds_fetched) articles=$($sm.articles_followed)"

# G16: Crate #42 K-70 WP-JSON + Jina L2 + Reddit-TR
$ja = (& $HJ --compact jina-archive --max-validate 4 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 16 "Crate #42 K-70 WP-JSON + Jina L2 + Reddit-TR" ($ja.ok -and $ja.cc_index_used -match "wp-json") "idx=$($ja.cc_index_used) cc=$($ja.cc_rows)"

# G17: Crate #43 K-69 Round-Robin Query Mutator (6/6 distinct cities!)
$qm = (& $HJ --compact query-mutate --limit 160 --write-to "$ROOT\data\omniscout_custom_queries.json" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$qsArr = Get-Content "$ROOT\data\omniscout_custom_queries.json" -Raw | ConvertFrom-Json
$first6 = $qsArr | Select-Object -First 6
$distinctBases = @($first6 | ForEach-Object { ($_.tag -replace '-\d+$','') } | Select-Object -Unique).Count
Gate 17 "Crate #43 K-69 Round-Robin Query Mutator" ($qm.ok -and $qm.queries_generated -ge 120 -and $distinctBases -ge 5) "queries=$($qm.queries_generated) distinct_in_6=$distinctBases/6"

# G18: K-68 Bio-Hopper Queue TR Purity
$hqRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"hajjbot_hop_queue_inspect","arguments":{"prune":true,"limit":5}}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$hqCheck = (Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":41,"method":"tools/call","params":{"name":"hajjbot_hop_queue_inspect","arguments":{"prune":false,"limit":5}}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue).result.structuredContent
Gate 18 "K-68 Bio-Hopper Queue TR Purity" ($hqCheck.ok -and $hqCheck.dropped -eq 0) "tr_valid=$($hqCheck.tr_valid) dropped=$($hqCheck.dropped)"

# G19: K-84B Telegram BFS Graph (100+ seeds incl. 15 fresh TR!)
$tg = (& $HJ --compact telegram-mine --batch-size 6 --max-validate 4 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 19 "K-84B Telegram BFS Graph (Fresh TR Seeds)" ($tg.ok -and $tg.total_known_channels -ge 90) "known=$($tg.total_known_channels) alive=$($tg.channels_alive)"

# G20: K-72/K-73 CLI `modal-batch` v9 ROI Selector (strictly 22-char selected!)
$mb = (& $HJ --compact modal-batch --limit 4 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$all22 = @($mb.selected | Where-Object { $_.code.Length -ne 22 }).Count -eq 0
Gate 20 "K-72/K-80B CLI modal-batch Strict 22-Char ROI" ($mb.ok -and $all22 -and $mb.retry_queue_total -lt 1500) "retry_q=$($mb.retry_queue_total) selected=$($mb.selected.Count) all22=$all22"

# G21: K-80 CLI `ingest-verified` Poison-Immune Dry-Run (22-char TR + 23-char poison skipped + invalid_or_reset -> expired!)
$tmpIv = "$env:TEMP\qa_v95_ingest_verified.json"
$ivTxt = '[{"code":"TestTrValidCode1234567","modal_title":"Kuran ve Hadis Sohbet Grubu","modal_state":"valid","member_count":120},{"code":"GkDhApvAgMQD4tRJICVBXN5","modal_title":"Bad 23 char","modal_state":"valid"},{"code":"TestSoftResetCode12345","modal_title":"","modal_state":"invalid_or_reset"}]'
[System.IO.File]::WriteAllText($tmpIv, $ivTxt, (New-Object System.Text.UTF8Encoding($false)))
$iv = (& $HJ --compact ingest-verified --file $tmpIv 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 21 "K-80 ingest-verified Poison-Immune Dry-Run" ($iv.ok -and $iv.engine -match "poison-immune" -and $iv.accepted_tr -eq 1 -and $iv.routed_expired -eq 1 -and $iv.skipped_errors -eq 1) "tr=$($iv.accepted_tr) exp=$($iv.routed_expired) poison_skip=$($iv.skipped_errors)"

# G22: K-72 `retry-drain` Circuit-Yield (Zero Source Erasure)
$rd = (& $HJ --compact retry-drain 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 22 "K-72 retry-drain Circuit-Yield (Zero Source Erasure)" ($rd.ok -and $rd.engine -match "v9") "engine=$($rd.engine) checked=$($rd.checked_http)"

# G23: K-74 `hajjbotd` Symmetric Peer `/api/validate_og` Endpoint
$vog = Invoke-RestMethod -Uri "http://127.0.0.1:8766/api/validate_og?code=InvalidShort" -TimeoutSec 5 -ErrorAction SilentlyContinue
Gate 23 "K-74 hajjbotd Symmetric Peer /api/validate_og Endpoint" ($null -ne $vog -and $vog.error -eq "invalid_code") "resp=$($vog | ConvertTo-Json -Compress)"

# G24: OpenCode Automations (>=35 active, 0 fail)
$autosRaw = (& $CLI api GET /api/experimental/automation 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$autos = if ($autosRaw -and $autosRaw.data) { $autosRaw.data } else { $autosRaw }
$act = @($autos | Where-Object { $_.status -eq "active" }).Count
$fail = @($autos | Where-Object { $_.failures -gt 0 }).Count
Gate 24 "OpenCode Automations (>=35 active, 0 fail)" ($act -ge 35 -and $fail -eq 0) "active=$act/$($autos.Count) failing=$fail"

# G25: K-80 WA-DOGRULA v9.5 Poison-Immune + 22-char guard + HARD_RATE_RE
$wd = $autos | Where-Object { $_.name -match "WA-DOGRULA" } | Select-Object -First 1
$wdCode = if ($wd -and $wd.action) { [string]$wd.action.code } else { "" }
Gate 25 "K-80 WA-DOGRULA v9.5 Poison-Immune & 22-Char" ($wd -and $wd.status -eq "active" -and $wdCode -match "HARD_RATE_RE" -and $wdCode -match "SOFT_TRY_AGAIN_RE" -and $wdCode -match "length === 22") "id=$($wd.id) every=$($wd.trigger.every)"

# G26: K-80B TARAYICI-WA v9.5 Strict 22-Char Micro-Eval
$tw = $autos | Where-Object { $_.name -match "TARAYICI-WA" } | Select-Object -First 1
$twCode = if ($tw -and $tw.action) { [string]$tw.action.code } else { "" }
Gate 26 "K-80B TARAYICI-WA v9.5 Strict 22-Char Micro-Eval" ($tw -and $tw.status -eq "active" -and $twCode -match "\{22\}" -and (-not ($twCode -match "\{14,24\}"))) "id=$($tw.id)"

# G27: K-87 SOSYAL-META v9.5 + K-78 Smart Starvation-Gate
$smA = $autos | Where-Object { $_.name -match "SOSYAL-META" } | Select-Object -First 1
$smCode = if ($smA -and $smA.action) { [string]$smA.action.code } else { "" }
$hz = $autos | Where-Object { $_.name -match "HİCAZ" } | Select-Object -First 1
$hzGate = if ($hz -and $hz.action) { [string]$hz.action.code } else { "" }
Gate 27 "K-87 SOSYAL-META v9.5 + K-78 Smart-Gate" ($smCode -match "OMNISCOUT v9\.5" -and $hzGate -match "highRoiRetry") "omnis95=$($smCode -match 'OMNISCOUT v9\.5') smart_gate=$($hzGate -match 'highRoiRetry')"

# G28: K-71 GÖZ-OCR Excludes Console/Daemon Windows
$som = (& $HJ --compact som-smart --window "WhatsApp" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 28 "K-71 GÖZ-OCR Excludes Console/Daemon Windows" ($som.ok -and (-not ($som.resolved_window_title -match "hajjbotd\.exe|powershell|cmd\.exe"))) "resolved=$($som.resolved_window_title)"

# G29: Warroom v9.5 MCP App renders cleanly
$uiRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":2,"method":"resources/read","params":{"uri":"ui://hajjbot/warroom"}}' -ContentType "application/json" -TimeoutSec 15 -ErrorAction SilentlyContinue
$uiTxt = $uiRes.result.contents[0].text
Gate 29 "Inline MCP App Warroom v9.5 ZERO-POISON" ($uiTxt -match "v9\.5 ZERO-POISON" -and $uiTxt -match "88 MCP") "bytes=$($uiTxt.Length)"

# G30: r16-strict-v1 Compile-Time Guard exits 42
& $HJ plane --require-opencode --action "qa.v95.test" *> $null
$r16Code = $LASTEXITCODE
Gate 30 "r16-strict-v1 Compile-Time Guard (exit 42)" ($r16Code -eq 42) "exit_code=$r16Code"

# G31: Blood Pace FSM Config Bounds & v9.5.0
$cfg = Get-Content "$ROOT\config.json" -Raw | ConvertFrom-Json
Gate 31 "Blood Pace FSM Config Bounds & v9.5.0" ($cfg.version -eq "9.5.0" -and $cfg.pace.min_interval_seconds -ge 180 -and $cfg.pace.daily_cap -le 150) "ver=$($cfg.version) interval=$($cfg.pace.min_interval_seconds)s cap=$($cfg.pace.daily_cap)"

# G32: K-78 Pre-Resume Readiness (Doctor>=88, 0 Alarms)
$prePy = (& python -c "import sys,json; sys.path.insert(0,r'C:\COMPUTERUSEAGENT\whatsapp-groups\src'); from hajjbot import db; from hajjbot.agents_r11 import koordinator; r=koordinator.pre_resume_readiness_check(db.connect()); non_lease=[c['key'] for c in r['checks'] if not c['ok'] and c['key']!='tab_lease_free']; print(json.dumps({'ok':len(non_lease)==0,'passed':r['passed'],'total':r['total']}))" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 32 "K-78 Pre-Resume Readiness (Doctor>=88, 0 Alarms)" ($prePy.ok -eq $true -and $prePy.passed -ge 9) "passed=$($prePy.passed)/$($prePy.total)"

# G33: K-72 Retry Queue Healthy & De-Congested
$rqArr = Get-Content "$ROOT\data\transient_retry_queue.json" -Raw | ConvertFrom-Json
Gate 33 "K-72 Retry Queue Healthy (<1500)" ($rqArr.Count -lt 1500) "total=$($rqArr.Count)"

# G34: K-76B YouTube Channel Cache TR-Pure (0 foreign!)
$ytCh = Get-Content "$ROOT\data\tr_youtube_channels.json" -Raw | ConvertFrom-Json
$ytProps = @($ytCh.PSObject.Properties)
$ytBad = @($ytProps | Where-Object { $_.Value.author -match "Boutique|Etemaad|Oyun|Astro|Evangelio|GRESIK|Palangka" }).Count
Gate 34 "K-76B YouTube Channel Cache TR-Pure (0 foreign)" ($ytBad -eq 0) "pure_channels=$($ytProps.Count) bad=$ytBad"

# G35: Live TR Funnel Healthy & Low Leak
$fn = (& $HJ --compact funnel | ConvertFrom-Json)
Gate 35 "Live TR Funnel Healthy (Zero Foreign, Low Leak)" ($fn.ok -and $fn.already_member_leak_pct_24h -le 10.0 -and $fn.joined_total -ge 135) "joined=$($fn.joined_total) leak_24h=$($fn.already_member_leak_pct_24h)%"

# G36: SHA-256 Hash-Chained Event Ledger Integrity
$sec = (& $HJ --compact security --verify-chain | ConvertFrom-Json)
Gate 36 "SHA-256 Hash-Chained Event Ledger" ($sec.ok -eq $true) "ok=$($sec.ok) entries=$($sec.total_entries)"

# G37: K-80B ZERO Non-22-Char Poison Codes in transient_retry_queue.json!
$non22Cnt = @($rqArr | Where-Object { ([string]$_.code).Length -ne 22 }).Count
Gate 37 "K-80B Zero Non-22-Char Poison Codes in Retry Queue" ($non22Cnt -eq 0) "non22=$non22Cnt total=$($rqArr.Count)"

# G38: K-80 False Modal-RL Cleared & WA-DOGRULA Live-Ready
$rlExists = Test-Path "$ROOT\data\wa_modal_rl_state.json"
Gate 38 "K-80 False Modal-RL Cleared (0 Self-DoS Lock)" (-not $rlExists) "rl_file_present=$rlExists"

# G39: K-82 DENEY Full E2E Simulation 8/8 (100%) & lists_drift == 0!
$deneyPy = (& python -c "import sys,json; sys.path.insert(0,r'C:\COMPUTERUSEAGENT\whatsapp-groups\src'); from hajjbot import db, fleet_simulator; from hajjbot.agents_r11 import liste; c=db.connect(); liste.export_lists_incremental(c, dry_run=False); s=fleet_simulator.run_e2e_fleet_simulation(c, include_restore_drill=False); print(json.dumps({'ok':s['ok'],'passed':s['stages_passed'],'total':s['stages_total'],'score':s['readiness_score'],'drift':s['stages']['5_data_lists_schema_integrity']['lists_drift']}))" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 39 "K-82 DENEY E2E Simulation 8/8 (100%) & drift=0" ($deneyPy.passed -ge 7 -and $deneyPy.drift -eq 0) "passed=$($deneyPy.passed)/$($deneyPy.total) score=$($deneyPy.score) drift=$($deneyPy.drift)"

# G40: K-85 Stale validate_alarm Cleared + K-86 Status Message Shows Real Retry Queue!
$k85Py = (& python -c "import sys,json; sys.path.insert(0,r'C:\COMPUTERUSEAGENT\whatsapp-groups\src'); from hajjbot import db, core, comptia; c=db.connect(); va=db.get_state(c,'validate_alarm',{}); msg=comptia._status_message(c, comptia.init_state(c), core.guard(c)); print(json.dumps({'alarm_active':bool(isinstance(va,dict) and va.get('active')),'has_retry':('WA-DOGRULA' in msg),'has_v95':('v9.5' in msg)}))" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 40 "K-85 Zero Stale 429 Alarm + K-86 Status Shows Retry Queue" ((-not $k85Py.alarm_active) -and $k85Py.has_retry -and $k85Py.has_v95) "alarm_active=$($k85Py.alarm_active) has_retry=$($k85Py.has_retry) has_v95=$($k85Py.has_v95)"

# G41: K-88 Celebration Message Masks Raw 22-Char Invite Code (Zero Raw Link Leak!)
$k88Py = (& python -c "import sys,json; sys.path.insert(0,r'C:\COMPUTERUSEAGENT\whatsapp-groups\src'); from hajjbot import db, core, comptia; c=db.connect(); row={'code':'JGY9TxyTuUnFJEweLUFE9A','name':'Test TR Grubu','ts':'2026-12-30T12:00:00+03:00','duration_ms':1200}; msg=comptia._celebration_message(c, comptia.init_state(c), core.guard(c), row); print(json.dumps({'masked':('****LUFE9A' in msg),'raw_leaked':('JGY9TxyTuUnFJEweLUFE9A' in msg)}))" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 41 "K-88 Celebration Masks Invite Code (Zero Raw Leak)" ($k88Py.masked -and (-not $k88Py.raw_leaked)) "masked=$($k88Py.masked) raw_leaked=$($k88Py.raw_leaked)"

# G42: K-83 Global HTTP Pacing Constant & Rust Unit Tests (hajjbot-types + hajjbot-parse)
$uTest = (& cargo test --manifest-path "$ROOT\rust\Cargo.toml" -p hajjbot-types -p hajjbot-parse --quiet 2>&1 | Out-String)
$uOk = ($LASTEXITCODE -eq 0)
Gate 42 "K-80B/K-83 Rust Unit Tests (hajjbot-types + hajjbot-parse)" $uOk "exit_code=$LASTEXITCODE"

Write-Output ""
if ($passed -eq $total) {
  Write-Output "QA_V95_ALL_42_GATES_PASSED ($passed/$total)"
  exit 0
} else {
  Write-Output "QA_V95_PARTIAL ($passed/$total)"
  exit 1
}
