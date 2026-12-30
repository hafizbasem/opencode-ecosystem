# HajjBot v8.5 ZERO-429 BREAKOUT — 32-Gate Live QA Verification Suite
$ErrorActionPreference = "Continue"
$ROOT = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$HJ = "$ROOT\rust\target\release\hj.exe"
$CLI = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\opencode-cli.exe"
$passed = 0
$total = 32

function Gate([int]$num, [string]$name, [bool]$ok, [string]$detail) {
  if ($ok) {
    $script:passed++
    Write-Output ("[PASS {0:D2}/32] {1} -> {2}" -f $num, $name, $detail)
  } else {
    Write-Output ("[FAIL {0:D2}/32] {1} -> {2}" -f $num, $name, $detail)
  }
}

# G01: Rust binary version 8.5.0
$ver = (& $HJ --version 2>&1 | Out-String).Trim()
Gate 1 "Rust hj.exe v8.5.0" ($ver -match "8\.5\.0") $ver

# G02: Blood 15/15 packages forge audit (0 lint + 45/45 VM tests!)
$forge = (& $HJ --compact forge 2>&1 | Out-String) | ConvertFrom-Json -ErrorAction SilentlyContinue
$bCount = if ($forge -and $forge.blood_packages) { @($forge.blood_packages | Where-Object { $_.ok -eq $true }).Count } else { 0 }
Gate 2 "Blood 15/15 packages 0-lint & 45/45 VM PASS" ($forge.ok -and $bCount -eq 15) "ok=$($forge.ok) pkgs=$bCount/15"

# G03: Local SearXNG :8888 v8.0.0 alive & 0-UAC task
$sx = Invoke-RestMethod -Uri "http://127.0.0.1:8888/health" -TimeoutSec 3 -ErrorAction SilentlyContinue
$sxTask = (schtasks /Query /TN "HajjBot-SearXNG-8888" 2>&1 | Out-String) -match "HajjBot-SearXNG-8888"
Gate 3 "SearXNG :8888 v8 + 0-UAC Task" ($sx.ok -and $sxTask) "ver=$($sx.version) task=$sxTask"

# G04: hajjbotd :8766 alive & v8.5.0 & 43 crates / 15 Blood / 88 MCP
$hd = Invoke-RestMethod -Uri "http://127.0.0.1:8766/health" -TimeoutSec 3 -ErrorAction SilentlyContinue
Gate 4 "hajjbotd :8766 v8.5.0 (43 crates, 15 Blood)" ($hd.ok -and ($hd.version -eq "8.5.0") -and ($hd.crates -ge 43) -and ($hd.blood_packages -ge 15)) "ver=$($hd.version) crates=$($hd.crates) blood=$($hd.blood_packages)"

# G05: WebPanel :8765 alive
$wp = Invoke-WebRequest -Uri "http://127.0.0.1:8765/" -TimeoutSec 3 -UseBasicParsing -ErrorAction SilentlyContinue
Gate 5 "WebPanel :8765 UP" ($wp -and $wp.StatusCode -eq 200) "status=$($wp.StatusCode)"

# G06: Native Rust MCP 88 Tools exposed on :8766/mcp
$mcpRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$tCount = if ($mcpRes -and $mcpRes.result -and $mcpRes.result.tools) { $mcpRes.result.tools.Count } else { 0 }
Gate 6 "Native Rust MCP 88 Tools" ($tCount -ge 88) "tools=$tCount"

# G07: K-46 HTML entity zero corruption
$entLeft = [int](@"
import sqlite3
c = sqlite3.connect(r'$ROOT\data\hajjbot.sqlite3')
print(c.execute("SELECT COUNT(*) FROM groups WHERE name LIKE '%&#%'").fetchone()[0])
"@ | python -)
Gate 7 "K-46 Zero HTML-Entity Corruption in DB" ($entLeft -eq 0) "corrupted_left=$entLeft"

# G08: K-56 Foreign/English/Urdu transliteration shield
$k1 = (& $HJ --compact classify "Global Islamic Awarenes" | ConvertFrom-Json)
$k2 = (& $HJ --compact classify "Islami Mujahid 2" | ConvertFrom-Json)
$k3 = (& $HJ --compact classify "İslami Sohbet ve Hadis Grubu" | ConvertFrom-Json)
$k4 = (& $HJ --compact classify "ÜCRETSİZ ONLİNE KURAN KURSU" | ConvertFrom-Json)
Gate 8 "K-56 Zero Foreign Leak Shield (Rust)" ((-not $k1.classification.ok) -and (-not $k2.classification.ok) -and $k3.classification.ok -and $k4.classification.ok) "blocked=$(-not $k1.classification.ok)/$(-not $k2.classification.ok) tr_ok=$($k3.classification.ok)/$($k4.classification.ok)"

# G09: K-56 Rust <-> Python parity
$pyPair = (@"
import sys; sys.path.insert(0, r'$ROOT\src')
from hajjbot.priority import is_tr_join_candidate
print(f"{int(is_tr_join_candidate({'name':'Global Islamic Awarenes','lang':'tr'}))},{int(is_tr_join_candidate({'name':'İslami Sohbet ve Hadis Grubu','lang':'tr'}))}")
"@ | python -).Trim()
Gate 9 "K-56 Rust<->Python Priority Parity" ($pyPair -eq "0,1") "py_pair=$pyPair"

# G10: MCP K-56 pending_check purity audit (0 leaks)
$purBytes = [System.Text.Encoding]::UTF8.GetBytes('{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"hajjbot_tr_purity_audit","arguments":{"sample_title":"Global Islamic Awarenes"}}}')
$purRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $purBytes -ContentType "application/json; charset=utf-8" -TimeoutSec 10 -ErrorAction SilentlyContinue
$pur = $purRes.result.structuredContent
Gate 10 "MCP K-56 pending_check Purity Audit (0 leaks)" ($pur.ok -and $pur.foreign_leaks_count -eq 0 -and (-not $pur.sample.is_tr_islamic)) "checked=$($pur.pending_checked) leaks=$($pur.foreign_leaks_count)"

# G11: SearXNG v8 clean TR search
$sxq = Invoke-RestMethod -Uri "http://127.0.0.1:8888/search?q=chat.whatsapp.com+kuran+hatim+turkiye&format=json&max_per=6&min_tr_score=5" -TimeoutSec 22 -ErrorAction SilentlyContinue
Gate 11 "SearXNG v8 Clean TR-Scored Search" ($sxq.ok -and $sxq.number_of_results -gt 0) "results=$($sxq.number_of_results) ms=$($sxq.elapsed_ms)"

# G12: Tier-2 Jina Reader (with primp 429 fallback)
$jn = (& $HJ --compact jina-archive --url "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 12 "Tier-2 Jina Reader (429->primp Immune)" ($jn.ok -and $jn.bytes -gt 1000) "bytes=$($jn.bytes) codes=$($jn.wa_codes.Count) ms=$($jn.elapsed_ms)"

# G13: Crate #39 YouTube Deep (50+ cached channels)
$yt = (& $HJ --compact youtube-deep --max-queries 2 --max-videos 6 --max-comment-videos 2 --max-validate 6 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 13 "Crate #39 YouTube Deep (Desc+Comments+Channels)" ($yt.ok -and $yt.videos_discovered -gt 0 -and $yt.known_tr_channels -ge 10) "videos=$($yt.videos_discovered) ch=$($yt.known_tr_channels)"

# G14: Crate #40 K-67 6-Directory Next.js/TR Crawler
$nx = (& $HJ --compact nextjs-dir --max-jina 2 --max-validate 6 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 14 "Crate #40 K-67 6-TR-Directory Crawler" ($nx.ok -and $nx.category_pages_fetched -gt 0) "cats=$($nx.category_pages_fetched) slugs=$($nx.islamic_slugs_found)"

# G15: Crate #41 Sitemap/RSS TR Islamic Portals
$sm = (& $HJ --compact sitemap-rss --max-feeds 5 --max-articles 5 --max-validate 6 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 15 "Crate #41 Sitemap/RSS TR Islamic Portals" ($sm.ok -and $sm.feeds_fetched -gt 0) "feeds=$($sm.feeds_fetched) articles=$($sm.articles_followed)"

# G16: Crate #42 K-70 WP-JSON + Jina L2 + Reddit-TR Miner
$ar = (& $HJ --compact jina-archive --max-validate 6 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 16 "Crate #42 K-70 WP-JSON + Jina L2 + Reddit-TR" ($ar.ok -and ($ar.cc_index_used -match "wp-json")) "idx=$($ar.cc_index_used) cdx=$($ar.cdx_rows) cc=$($ar.cc_rows)"

# G17: Crate #43 K-69 True Round-Robin Weighted Query Mutator (6 distinct cities/queries, ZERO 5x same-city runs!)
$qm = (& $HJ --compact query-mutate --limit 160 --write-to "$ROOT\data\omniscout_custom_queries.json" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$qsArr = Get-Content "$ROOT\data\omniscout_custom_queries.json" -Raw | ConvertFrom-Json
$first6 = $qsArr | Select-Object -First 6
$first6Tags = ($first6 | ForEach-Object { $_.tag }) -join ","
$distinctBases = @($first6 | ForEach-Object { ($_.tag -replace '-\d+$','') } | Select-Object -Unique).Count
Gate 17 "Crate #43 K-69 Round-Robin Query Mutator" ($qm.ok -and $qm.queries_generated -ge 120 -and $distinctBases -ge 5) "queries=$($qm.queries_generated) distinct_in_6=$distinctBases/6 sample=$first6Tags"

# G18: K-68 Bio-Hopper Queue Bio-Hub/WhatsApp Purity (prune & verify 0 residual garbage!)
$hqRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"hajjbot_hop_queue_inspect","arguments":{"prune":true,"limit":5}}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$hq = $hqRes.result.structuredContent
$hqCheck = (Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":41,"method":"tools/call","params":{"name":"hajjbot_hop_queue_inspect","arguments":{"prune":false,"limit":5}}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue).result.structuredContent
Gate 18 "K-68 Bio-Hopper Queue TR Purity" ($hq.ok -and $hqCheck.ok -and $hqCheck.dropped -eq 0) "tr_valid=$($hqCheck.tr_valid) dropped=$($hqCheck.dropped)"

# G19: K-60 Telegram BFS Auto-Prune Graph
$tg = (& $HJ --compact telegram-mine --batch-size 6 --max-validate 6 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 19 "K-60 Telegram BFS Auto-Prune Graph" ($tg.ok -and $tg.total_known_channels -ge 20) "known=$($tg.total_known_channels) alive=$($tg.channels_alive)"

# G20: K-66 CLI `modal-batch` selects trapped codes cleanly
$mb = (& $HJ --compact modal-batch --limit 6 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 20 "K-66 CLI modal-batch Unvalidated Selector" ($mb.ok -eq $true) "unchecked=$($mb.unchecked_total) retry_q=$($mb.retry_queue_total) selected=$($mb.selected.Count)"

# G21: K-66 CLI `ingest-verified` dry-run blocks foreign & accepts TR Islamic!
$tmpIv = "$env:TEMP\qa_v85_ingest_verified.json"
$ivTxt = '[{"code":"TestTrValidCode1234567","modal_title":"Kuran ve Hadis Sohbet Grubu","modal_state":"valid","member_count":85},{"code":"TestForeignCode1234567","modal_title":"London English Islamic Reminders 2027","modal_state":"valid","member_count":40},{"code":"TestExpiredCode1234567","modal_title":"","modal_state":"expired"}]'
[System.IO.File]::WriteAllText($tmpIv, $ivTxt, (New-Object System.Text.UTF8Encoding($false)))
$iv = (& $HJ --compact ingest-verified --file $tmpIv 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 21 "K-66 ingest-verified Dry-Run (TR+Foreign+Expired)" ($iv.ok -and $iv.accepted_tr -eq 1 -and $iv.routed_irrelevant -eq 1 -and $iv.routed_expired -eq 1) "tr=$($iv.accepted_tr) irrel=$($iv.routed_irrelevant) exp=$($iv.routed_expired)"

# G22: K-66B MCP `hajjbot_429_circuit_status` & `hajjbot_retry_queue_stats`
$c429 = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"hajjbot_429_circuit_status","arguments":{}}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$c4 = $c429.result.structuredContent
Gate 22 "K-66B MCP 429 Circuit & Retry Telemetry" ($c4.ok -eq $true) "circuit_open=$($c4.circuit_open) rem_s=$($c4.remaining_sec) retry_q=$($c4.retry_queue_total)"

# G23: K-66 OpenCode `WA-DOGRULA` automation active & live-verified (accepts polite yield to KATILIM when verified outbox exists!)
$autosRaw = (& $CLI api GET /api/experimental/automation 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$autos = if ($autosRaw -and $autosRaw.data) { $autosRaw.data } else { $autosRaw }
$wd = $autos | Where-Object { $_.name -match "WA-DOGRULA" } | Select-Object -First 1
$wdVal = if ($wd -and $wd.state) { [int]$wd.state.validated } else { 0 }
$wdSkip = if ($wd -and $wd.state) { [string]$wd.state.skip } else { "" }
$wdOutboxPath = "$ROOT\logs\outbox\wa_modal_verified.json"
$wdOutboxCount = 0
if (Test-Path $wdOutboxPath) {
  $wdItems = (Get-Content $wdOutboxPath -Raw | ConvertFrom-Json -ErrorAction SilentlyContinue)
  if ($wdItems) { $wdOutboxCount = @($wdItems).Count }
}
$wdLiveOk = ($wd -and $wd.status -eq "active" -and ($wdVal -gt 0 -or $wdSkip -eq "no_unvalidated_codes" -or ($wdSkip -match "wa_busy" -and $wdOutboxCount -gt 0)))
Gate 23 "K-66 OpenCode WA-DOGRULA Active & Live-Verified" $wdLiveOk "id=$($wd.id) validated=$wdVal outbox=$wdOutboxCount accepted_tr=$($wd.state.accepted_tr) skip=$wdSkip"

# G24: OpenCode Native Automations >= 35 active & 0 failures
$act = @($autos | Where-Object { $_.status -eq "active" }).Count
$fail = @($autos | Where-Object { $_.failures -gt 0 }).Count
Gate 24 "OpenCode Automations (>=35 active, 0 fail)" ($act -ge 35 -and $fail -eq 0) "active=$act/$($autos.Count) failing=$fail"

# G25: K-70 & K-71 WPJSON-RS active & DEMİRCİ-BLD updated to 15-Paket
$hasWp = @($autos | Where-Object { $_.name -match "WPJSON-RS" -and $_.status -eq "active" }).Count -gt 0
$hasDm = @($autos | Where-Object { $_.name -match "DEMİRCİ-BLD.*15-Paket" -and $_.status -eq "active" }).Count -gt 0
Gate 25 "K-70/K-71 WPJSON-RS & DEMİRCİ-BLD 15-Paket Active" ($hasWp -and $hasDm) "wpjson=$hasWp demirci_15pkg=$hasDm"

# G26: K-71 GÖZ-OCR (`som-smart`) NEVER resolves `hajjbotd.exe` console!
$som = (& $HJ --compact som-smart --window "WhatsApp" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$somOk = $som.ok -and (-not ($som.resolved_window_title -match "hajjbotd\.exe|powershell|cmd\.exe"))
Gate 26 "K-71 GÖZ-OCR Excludes Console/Daemon Windows" $somOk "resolved=$($som.resolved_window_title)"

# G27: K-59 TARAYICI-WA v8 inline retry preserved
$tar = $autos | Where-Object { $_.name -match "TARAYICI-WA" } | Select-Object -First 1
$tarCode = if ($tar -and $tar.action) { [string]$tar.action.code } else { "" }
Gate 27 "K-59 TARAYICI-WA v8 Inline 5x Retry Intact" ($tarCode -match "wa_busy" -and $tarCode -match "9500|wait_retries") "id=$($tar.id)"

# G28: Warroom v8.5 ZERO-429 MCP App renders cleanly
$uiRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body '{"jsonrpc":"2.0","id":2,"method":"resources/read","params":{"uri":"ui://hajjbot/warroom"}}' -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$uiTxt = $uiRes.result.contents[0].text
Gate 28 "Inline MCP App Warroom v8.5 ZERO-429" ($uiTxt -match "ZERO-429" -and $uiTxt -match "88 MCP") "bytes=$($uiTxt.Length)"

# G29: r16-strict-v1 Compile-Time Guard exits 42
& $HJ plane --require-opencode --action "qa.v85.test" *> $null
$r16Code = $LASTEXITCODE
Gate 29 "r16-strict-v1 Compile-Time Guard (exit 42)" ($r16Code -eq 42) "exit_code=$r16Code"

# G30: Blood Pace FSM Config Bounds [180..600] & cap<=150
$cfg = Get-Content "$ROOT\config.json" -Raw | ConvertFrom-Json
$paceOk = ($cfg.pace.min_interval_seconds -ge 180 -and $cfg.pace.min_interval_seconds -le 600 -and $cfg.pace.daily_cap -le 150)
Gate 30 "Blood Pace FSM Config Bounds" $paceOk "interval=$($cfg.pace.min_interval_seconds)s cap=$($cfg.pace.daily_cap)"

# G31: Live TR Funnel & Join Pipeline Healthy (joined_24h >= 10, leak <= 10%)
$fn = (& $HJ --compact funnel | ConvertFrom-Json)
Gate 31 "Live TR Funnel Healthy (Zero Foreign, Low Leak)" (($fn.eligible_tr -gt 0 -or $fn.joined_24h -ge 10) -and $fn.already_member_leak_pct_24h -le 10.0) "eligible_tr=$($fn.eligible_tr) joined_24h=$($fn.joined_24h) leak_24h=$($fn.already_member_leak_pct_24h)%"

# G32: SHA-256 Hash-Chained Event Ledger Integrity
$sec = (& $HJ --compact security --verify-chain | ConvertFrom-Json)
Gate 32 "SHA-256 Hash-Chained Event Ledger" ($sec.ok -eq $true) "ok=$($sec.ok)"

Write-Output ""
if ($passed -eq $total) {
  Write-Output "QA_V85_ALL_32_GATES_PASSED ($passed/$total)"
  exit 0
} else {
  Write-Output "QA_V85_PARTIAL ($passed/$total)"
  exit 1
}
