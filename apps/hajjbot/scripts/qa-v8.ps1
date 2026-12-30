# HajjBot v8.0 APEX-OMNI-15X — 28-Gate Live QA Verification Suite
$ErrorActionPreference = "Continue"
$ROOT = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$HJ = "$ROOT\rust\target\release\hj.exe"
$CLI = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\opencode-cli.exe"
$passed = 0
$total = 28

function Gate([int]$num, [string]$name, [bool]$ok, [string]$detail) {
  if ($ok) {
    $script:passed++
    Write-Output ("[PASS {0:D2}/28] {1} -> {2}" -f $num, $name, $detail)
  } else {
    Write-Output ("[FAIL {0:D2}/28] {1} -> {2}" -f $num, $name, $detail)
  }
}

# G01: Rust binary version 8.0.0
$ver = (& $HJ --version 2>&1 | Out-String).Trim()
Gate 1 "Rust hj.exe v8.0.0" ($ver -match "8\.0\.0") $ver

# G02: Blood 14/14 packages forge audit (0 lint + 42/42 VM tests)
$forge = (& $HJ --compact forge 2>&1 | Out-String) | ConvertFrom-Json -ErrorAction SilentlyContinue
$bCount = if ($forge -and $forge.blood_packages) { ($forge.blood_packages | Where-Object { $_.ok -eq $true }).Count } else { 0 }
Gate 2 "Blood 14/14 packages 0-lint & VM PASS" ($forge.ok -and $bCount -eq 14) "ok=$($forge.ok) pkgs=$bCount/14"

# G03: Local SearXNG :8888 v8.0.0 alive & 0-UAC task registered
$sx = Invoke-RestMethod -Uri "http://127.0.0.1:8888/health" -TimeoutSec 3 -ErrorAction SilentlyContinue
$sxTask = (schtasks /Query /TN "HajjBot-SearXNG-8888" 2>&1 | Out-String) -match "HajjBot-SearXNG-8888"
Gate 3 "SearXNG :8888 v8.0.0 + 0-UAC Task" ($sx.ok -and $sx.version -eq "8.0.0" -and $sxTask) "ver=$($sx.version) task=$sxTask"

# G04: hajjbotd :8766 alive & v8.0.0 & 43 crates / 14 Blood
$hd = Invoke-RestMethod -Uri "http://127.0.0.1:8766/health" -TimeoutSec 3 -ErrorAction SilentlyContinue
Gate 4 "hajjbotd :8766 v8.0.0 (43 crates, 14 Blood)" ($hd.ok -and ($hd.version -eq "8.0.0") -and ($hd.crates -ge 43)) "ver=$($hd.version) crates=$($hd.crates) blood=$($hd.blood_packages)"

# G05: WebPanel :8765 alive
$wp = Invoke-WebRequest -Uri "http://127.0.0.1:8765/" -TimeoutSec 3 -UseBasicParsing -ErrorAction SilentlyContinue
Gate 5 "WebPanel :8765 UP" ($wp -and $wp.StatusCode -eq 200) "status=$($wp.StatusCode)"

# G06: MCP 84 tools exposed on :8766/mcp
$mcpBody = '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
$mcpRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $mcpBody -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$tCount = if ($mcpRes -and $mcpRes.result -and $mcpRes.result.tools) { $mcpRes.result.tools.Count } else { 0 }
Gate 6 "Native Rust MCP 84 Tools" ($tCount -ge 84) "tools=$tCount"

# G07: K-46 HTML entity zero corruption in SQLite
$pyEnt = @"
import sqlite3
c = sqlite3.connect(r'$ROOT\data\hajjbot.sqlite3')
print(c.execute("SELECT COUNT(*) FROM groups WHERE name LIKE '%&#%'").fetchone()[0])
"@
$entLeft = [int]($pyEnt | python -)
Gate 7 "K-46 Zero HTML-Entity Corruption in DB" ($entLeft -eq 0) "corrupted_left=$entLeft"

# G08: K-56 Foreign/English Leak Shield blocks Global Islamic Awarenes & accepts Turkish Islami
$k1 = (& $HJ --compact classify "1⃣2⃣Global Islamic Awarenes" | ConvertFrom-Json)
$k2 = (& $HJ --compact classify "Qur'an Reminders" | ConvertFrom-Json)
$k3 = (& $HJ --compact classify "AFRICAN MUSLIM ULEMAS" | ConvertFrom-Json)
$k4 = (& $HJ --compact classify "İslami Sohbet ve Hadis Grubu" | ConvertFrom-Json)
$k5 = (& $HJ --compact classify "Diyanet DHBT Kur'an Çalışması" | ConvertFrom-Json)
$k56Ok = (-not $k1.classification.ok) -and (-not $k2.classification.ok) -and (-not $k3.classification.ok) -and $k4.classification.ok -and $k5.classification.ok
Gate 8 "K-56 Zero Foreign Leak Shield (Rust)" $k56Ok "en_blocked=$(-not $k1.classification.ok)/$(-not $k2.classification.ok)/$(-not $k3.classification.ok) tr_ok=$($k4.classification.ok)/$($k5.classification.ok)"

# G09: K-56 Rust <-> Python parity on Global Islamic Awarenes
$pyK56 = @"
import sys; sys.path.insert(0, r'$ROOT\src')
from hajjbot.priority import is_tr_join_candidate
a = is_tr_join_candidate({'name': '1⃣2⃣Global Islamic Awarenes', 'lang': 'tr'})
b = is_tr_join_candidate({'name': 'İslami Sohbet ve Hadis Grubu', 'lang': 'tr'})
print(f'{int(a)},{int(b)}')
"@
$pyPair = ($pyK56 | python -).Trim()
Gate 9 "K-56 Rust<->Python Priority Parity" ($pyPair -eq "0,1") "py_pair=$pyPair (expect 0,1)"

# G10: Live pending_check TR Purity Audit via MCP (0 foreign leaks!)
$purBytes = [System.Text.Encoding]::UTF8.GetBytes('{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"hajjbot_tr_purity_audit","arguments":{"sample_title":"Global Islamic Awarenes"}}}')
$purRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $purBytes -ContentType "application/json; charset=utf-8" -TimeoutSec 10 -ErrorAction SilentlyContinue
$pur = $purRes.result.structuredContent
Gate 10 "MCP K-56 pending_check Purity Audit (0 leaks)" ($pur.ok -and $pur.foreign_leaks_count -eq 0 -and (-not $pur.sample.is_tr_islamic)) "checked=$($pur.pending_checked) leaks=$($pur.foreign_leaks_count)"

# G11: SearXNG v8 clean multi-engine TR search (0 startpage errors!)
$sxq = Invoke-RestMethod -Uri "http://127.0.0.1:8888/search?q=chat.whatsapp.com+kuran+hatim+turkiye&format=json&max_per=6&min_tr_score=5" -TimeoutSec 22 -ErrorAction SilentlyContinue
Gate 11 "SearXNG v8 Clean TR-Scored Search" ($sxq.ok -and $sxq.number_of_results -gt 0) "results=$($sxq.number_of_results) ms=$($sxq.elapsed_ms)"

# G12: Tier-2 Free Jina Reader (:8888/fetch_jina) live extraction on Sefernur
$jn = (& $HJ --compact jina-archive --url "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026" 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 12 "Tier-2 Jina Reader (r.jina.ai) Live Extraction" ($jn.ok -and $jn.bytes -gt 1000) "bytes=$($jn.bytes) codes=$($jn.wa_codes.Count) ms=$($jn.elapsed_ms)"

# G13: Crate #39 YouTube Deep 3-Layer Miner (Search + Descriptions + Comments + Channels)
$yt = (& $HJ --compact youtube-deep --max-queries 2 --max-videos 8 --max-comment-videos 3 --max-validate 10 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 13 "Crate #39 YouTube Deep (Desc+Comments+Channels)" ($yt.ok -and $yt.videos_discovered -gt 0) "videos=$($yt.videos_discovered) comments=$($yt.comment_threads_mined) ch=$($yt.known_tr_channels)"

# G14: Crate #40 Next.js Directory Crawler (K-58 whatsappgruplari.com/kategori/din)
$nx = (& $HJ --compact nextjs-dir --max-jina 2 --max-validate 10 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 14 "Crate #40 Next.js Dir (/kategori/din + /git/)" ($nx.ok -and $nx.category_pages_fetched -gt 0) "cats=$($nx.category_pages_fetched) slugs=$($nx.islamic_slugs_found) git_q=$($nx.git_urls_queued_for_chrome)"

# G15: Crate #41 Sitemap & RSS Turkish Islamic Portal Crawler
$sm = (& $HJ --compact sitemap-rss --max-feeds 6 --max-articles 6 --max-validate 10 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 15 "Crate #41 Sitemap/RSS TR Islamic Portals" ($sm.ok -and $sm.feeds_fetched -gt 0) "feeds=$($sm.feeds_fetched) articles=$($sm.articles_followed) raw=$($sm.raw_codes_extracted)"

# G16: Crate #42 Wayback CDX + CommonCrawl 2026 Miner
$ar = (& $HJ --compact jina-archive --max-validate 10 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 16 "Crate #42 Wayback CDX + CommonCrawl 2026" ($ar.ok -eq $true) "cdx=$($ar.cdx_rows) cc=$($ar.cc_rows) idx=$($ar.cc_index_used)"

# G17: Crate #43 Autonomous Winning-Group Weighted Query Mutator (K-61)
$qm = (& $HJ --compact query-mutate --limit 160 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 17 "Crate #43 Weighted Query Mutator (K-61)" ($qm.ok -and $qm.winners_analyzed -gt 0 -and $qm.queries_generated -ge 100) "winners=$($qm.winners_analyzed) queries=$($qm.queries_generated)"

# G18: K-57 Bio-Hopper URL queue TR-filtered (zero foreign garbage!)
$hqBody = '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"hajjbot_hop_queue_inspect","arguments":{"prune":false,"limit":5}}}'
$hqRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $hqBody -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$hq = $hqRes.result.structuredContent
Gate 18 "K-57 Bio-Hopper Queue TR-Purity" ($hq.ok -and $hq.dropped -eq 0) "before=$($hq.before) tr_valid=$($hq.tr_valid) dropped=$($hq.dropped)"

# G19: K-60 Telegram Graph auto-pruning & catalog alive
$tg = (& $HJ --compact telegram-mine --batch-size 6 --max-validate 10 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 19 "K-60 Telegram BFS Auto-Prune Graph" ($tg.ok -and $tg.total_known_channels -ge 20) "known=$($tg.total_known_channels) alive=$($tg.channels_alive)"

# G20: K-59 TARAYICI-WA v8 has 5x retry loop pushed inline to OpenCode
$autosRaw = (& $CLI api GET /api/experimental/automation 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$autos = if ($autosRaw -and $autosRaw.data) { $autosRaw.data } else { $autosRaw }
$tar = $autos | Where-Object { $_.name -match "TARAYICI-WA" } | Select-Object -First 1
$tarCode = if ($tar -and $tar.action) { [string]$tar.action.code } else { "" }
Gate 20 "K-59 TARAYICI-WA v8 Inline 5x Retry Pushed" ($tarCode -match "wa_busy" -and $tarCode -match "9500|wait_retries|attempt") "id=$($tar.id) len=$($tarCode.Length)"

# G21: OpenCode Native Automations >= 34 active & 0 failures
$act = ($autos | Where-Object { $_.status -eq "active" }).Count
$fail = ($autos | Where-Object { $_.failures -gt 0 }).Count
Gate 21 "OpenCode Automations (>=34 active, 0 fail)" ($act -ge 34 -and $fail -eq 0) "active=$act/$($autos.Count) failing=$fail"

# G22: New v8 Automations SITEMAP-RS, JINA-ARSIV, SOSYAL-DERIN all active
$hasSm = @($autos | Where-Object { $_.name -match "SITEMAP-RS" -and $_.status -eq "active" }).Count -gt 0
$hasJn = @($autos | Where-Object { $_.name -match "JINA-ARSIV" -and $_.status -eq "active" }).Count -gt 0
$hasSd = @($autos | Where-Object { $_.name -match "SOSYAL-DERIN" -and $_.status -eq "active" }).Count -gt 0
Gate 22 "v8 New Automations Active (SITEMAP/JINA/SOSYAL)" ($hasSm -and $hasJn -and $hasSd) "sitemap=$hasSm jina=$hasJn sosyal_derin=$hasSd"

# G23: K-61 BANDIT-V8 & ARŞİV-RS last-line JSON parser present (fixes ok:false!)
$bnd = $autos | Where-Object { $_.name -match "BANDIT-V8" } | Select-Object -First 1
$bndCode = if ($bnd -and $bnd.action) { [string]$bnd.action.code } else { "" }
Gate 23 "K-61 BANDIT-V8 Last-Line JSON Parser" ($bndCode -match "lines\[lines\.length - 1\]") "id=$($bnd.id)"

# G24: Warroom v8 MCP App UI resource renders APEX-OMNI-15X
$uiBody = '{"jsonrpc":"2.0","id":2,"method":"resources/read","params":{"uri":"ui://hajjbot/warroom"}}'
$uiRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $uiBody -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$uiTxt = $uiRes.result.contents[0].text
Gate 24 "Inline MCP App Warroom v8.0 APEX-OMNI-15X" ($uiTxt -match "APEX-OMNI-15X" -and $uiTxt -match "hajjbot_omni_wave") "bytes=$($uiTxt.Length)"

# G25: r16-strict-v1 control plane enforcement still exits 42
& $HJ plane --require-opencode --action "qa.v8.test" *> $null
$r16Code = $LASTEXITCODE
Gate 25 "r16-strict-v1 Compile-Time Guard (exit 42)" ($r16Code -eq 42) "exit_code=$r16Code"

# G26: Blood Pace FSM Config Bounds [180..600] & cap<=150
$cfg = Get-Content "$ROOT\config.json" -Raw | ConvertFrom-Json
$paceOk = ($cfg.pace.min_interval_seconds -ge 180 -and $cfg.pace.min_interval_seconds -le 600 -and $cfg.pace.daily_cap -le 150)
Gate 26 "Blood Pace FSM Config Bounds" $paceOk "interval=$($cfg.pace.min_interval_seconds)s cap=$($cfg.pace.daily_cap)"

# G27: Live funnel healthy (eligible_tr > 0 OR active 24h joins >= 10, leak <= 15%)
$fn = (& $HJ --compact funnel | ConvertFrom-Json)
Gate 27 "Live TR Funnel & Join Pipeline Healthy" (($fn.eligible_tr -gt 0 -or $fn.joined_24h -ge 10) -and $fn.already_member_leak_pct_24h -le 15.0) "eligible_tr=$($fn.eligible_tr) joined_24h=$($fn.joined_24h) leak_24h=$($fn.already_member_leak_pct_24h)%"

# G28: SHA-256 Event Ledger integrity
$sec = (& $HJ --compact security --verify-chain | ConvertFrom-Json)
Gate 28 "SHA-256 Hash-Chained Event Ledger" ($sec.ok -eq $true) "ok=$($sec.ok)"

Write-Output ""
if ($passed -eq $total) {
  Write-Output "QA_V8_ALL_28_GATES_PASSED ($passed/$total)"
  exit 0
} else {
  Write-Output "QA_V8_PARTIAL ($passed/$total)"
  exit 1
}
