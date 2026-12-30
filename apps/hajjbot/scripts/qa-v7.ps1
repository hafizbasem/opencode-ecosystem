# HajjBot v7.0 HYDRA-10X — 20-Gate Live QA Verification Suite
$ErrorActionPreference = "Continue"
$ROOT = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$HJ = "$ROOT\rust\target\release\hj.exe"
$CLI = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\opencode-cli.exe"
$passed = 0
$total = 20

function Gate([int]$num, [string]$name, [bool]$ok, [string]$detail) {
  if ($ok) {
    $script:passed++
    Write-Output ("[PASS {0:D2}/20] {1} -> {2}" -f $num, $name, $detail)
  } else {
    Write-Output ("[FAIL {0:D2}/20] {1} -> {2}" -f $num, $name, $detail)
  }
}

# G01: Rust binary version 7.0.0
$ver = (& $HJ --version 2>&1 | Out-String).Trim()
Gate 1 "Rust hj.exe v7.0.0" ($ver -match "7\.0\.0") $ver

# G02: Blood 12/12 packages forge audit (0 lint + VM tests)
$forge = (& $HJ --compact forge 2>&1 | Out-String) | ConvertFrom-Json -ErrorAction SilentlyContinue
$bCount = if ($forge -and $forge.blood_packages) { ($forge.blood_packages | Where-Object { $_.ok -eq $true }).Count } else { 0 }
Gate 2 "Blood 12/12 packages 0-lint & VM PASS" ($forge.ok -and $bCount -eq 12) "ok=$($forge.ok) pkgs=$bCount/12"

# G03: Local SearXNG :8888 alive & immortal task registered
$sx = Invoke-RestMethod -Uri "http://127.0.0.1:8888/health" -TimeoutSec 3 -ErrorAction SilentlyContinue
$sxTask = (schtasks /Query /TN "HajjBot-SearXNG-8888" 2>&1 | Out-String) -match "HajjBot-SearXNG-8888"
Gate 3 "Local 0-CAPTCHA SearXNG :8888 + 0-UAC Task" ($sx.ok -and $sxTask) "ok=$($sx.ok) task=$sxTask"

# G04: hajjbotd :8766 alive & v7.0.0
$hd = Invoke-RestMethod -Uri "http://127.0.0.1:8766/health" -TimeoutSec 3 -ErrorAction SilentlyContinue
Gate 4 "hajjbotd :8766 v7.0.0 UP" ($hd.ok -and ($hd.version -eq "7.0.0")) "ok=$($hd.ok) ver=$($hd.version)"

# G05: WebPanel :8765 alive
$wp = Invoke-WebRequest -Uri "http://127.0.0.1:8765/" -TimeoutSec 3 -UseBasicParsing -ErrorAction SilentlyContinue
Gate 5 "WebPanel :8765 UP" ($wp -and $wp.StatusCode -eq 200) "status=$($wp.StatusCode)"

# G06: MCP 72 tools exposed on :8766/mcp
$mcpBody = '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
$mcpRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $mcpBody -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$tCount = if ($mcpRes -and $mcpRes.result -and $mcpRes.result.tools) { $mcpRes.result.tools.Count } else { 0 }
Gate 6 "Native Rust MCP 72 Tools" ($tCount -ge 72) "tools=$tCount"

# G07: K-46 HTML entity zero corruption in SQLite
$pyCode = @"
import sqlite3
c = sqlite3.connect(r'$ROOT\data\hajjbot.sqlite3')
print(c.execute("SELECT COUNT(*) FROM groups WHERE name LIKE '%&#%'").fetchone()[0])
"@
$entLeft = [int]($pyCode | python -)
Gate 7 "K-46 Zero HTML-Entity Corruption in DB" ($entLeft -eq 0) "corrupted_left=$entLeft"

# G08: K-54 Broad 15-category TR Islamic lexicon accepts Hadis/Kur'an/Diyanet/Esma & blocks spam/foreign
$c1 = (& $HJ --compact classify "D&#x130;YANET T&#xdc;M SINAVLAR - UZMAN AKADEM&#x130;" | ConvertFrom-Json)
$c2 = (& $HJ --compact classify "Hadis Grubu" | ConvertFrom-Json)
$c3 = (& $HJ --compact classify "OKKYNDHO_TIKET UMRAH" | ConvertFrom-Json)
Gate 8 "K-54 15-Cat Lexicon Recall + Foreign Shield" ($c1.classification.ok -and $c2.classification.ok -and (-not $c3.classification.ok)) "diyanet=$($c1.classification.ok) hadis=$($c2.classification.ok) foreign_blocked=$(-not $c3.classification.ok)"

# G09: QueryGen 15x81 dynamic queries >= 400
$qg = (& $HJ --compact query-gen --limit 500 | ConvertFrom-Json)
Gate 9 "15-Cat x 81-Province Dynamic QueryGen" ($qg.ok -and $qg.count -ge 400) "generated=$($qg.count)"

# G10: SearXNG live search returns results
$sxq = Invoke-RestMethod -Uri "http://127.0.0.1:8888/search?q=chat.whatsapp.com+kuran+hatim&format=json&max_per=6" -TimeoutSec 20 -ErrorAction SilentlyContinue
Gate 10 "SearXNG Live TR Multi-Engine Query" ($sxq.ok -and $sxq.number_of_results -gt 0) "results=$($sxq.number_of_results) ms=$($sxq.elapsed_ms)"

# G11: BoringSSL primp proxy live fetch 200 OK
$bf = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8888/fetch" -Body '{"url":"https://whatshafiz.org.tr/","timeout":8}' -ContentType "application/json" -TimeoutSec 15 -ErrorAction SilentlyContinue
Gate 11 "BoringSSL primp Stealth Fetch" ($bf.ok -and $bf.status -eq 200) "status=$($bf.status) bytes=$($bf.bytes) ms=$($bf.elapsed_ms)"

# G12: YouTube Innertube Rust miner live check
$yt = (& $HJ --compact youtube-mine --max-queries 2 --max-videos 6 --max-validate 10 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 12 "Rust YouTube Innertube Live Miner" ($yt.ok -and $yt.videos_discovered -gt 0) "videos=$($yt.videos_discovered) descs=$($yt.descriptions_fetched)"

# G13: Telegram BFS graph catalog >= 90 channels
$tg = (& $HJ --compact telegram-mine --batch-size 8 --max-validate 10 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
Gate 13 "Rust Telegram BFS Graph (100+ Channels)" ($tg.ok -and $tg.total_known_channels -ge 90) "known=$($tg.total_known_channels) alive=$($tg.channels_alive)"

# G14: Hydra Bandit v7 10x velocity analytics
$bd = (& $HJ --compact hydra-bandit --top-n 10 | ConvertFrom-Json)
Gate 14 "Thompson Bandit v7 Velocity Engine" ($bd.ok -and $bd.top_winning_arms.Count -gt 0) "eligible_tr=$($bd.eligible_tr_now) arms=$($bd.top_winning_arms.Count)"

# G15: Warroom v7 MCP App UI resource renders HYDRA-10X
$uiBody = '{"jsonrpc":"2.0","id":2,"method":"resources/read","params":{"uri":"ui://hajjbot/warroom"}}'
$uiRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -Body $uiBody -ContentType "application/json" -TimeoutSec 5 -ErrorAction SilentlyContinue
$uiTxt = $uiRes.result.contents[0].text
Gate 15 "Inline MCP App Warroom v7.0 HYDRA-10X" ($uiTxt -match "HYDRA-10X" -and $uiTxt -match "hajjbot_hydra_wave") "bytes=$($uiTxt.Length)"

# G16: OpenCode automations >= 29 active & 0 failures
$autosRaw = (& $CLI api GET /api/experimental/automation 2>&1 | Out-String | ConvertFrom-Json -ErrorAction SilentlyContinue)
$autos = if ($autosRaw -and $autosRaw.data) { $autosRaw.data } else { $autosRaw }
$act = ($autos | Where-Object { $_.status -eq "active" }).Count
$fail = ($autos | Where-Object { $_.failures -gt 0 }).Count
Gate 16 "OpenCode Native Automations (>=29 active, 0 fail)" ($act -ge 29 -and $fail -eq 0) "active=$act/$($autos.Count) failing=$fail"

# G17: r16-strict-v1 control plane enforcement still exits 42
& $HJ plane --require-opencode --action "qa.test" *> $null
$r16Code = $LASTEXITCODE
Gate 17 "r16-strict-v1 Compile-Time Guard (exit 42)" ($r16Code -eq 42) "exit_code=$r16Code"

# G18: Adaptive Pace Config within Blood FSM safe bounds [180..600] & cap<=150
$cfg = Get-Content "$ROOT\config.json" -Raw | ConvertFrom-Json
$paceOk = ($cfg.pace.min_interval_seconds -ge 180 -and $cfg.pace.min_interval_seconds -le 600 -and $cfg.pace.daily_cap -le 150)
Gate 18 "Blood Pace FSM Config Bounds" $paceOk "interval=$($cfg.pace.min_interval_seconds)s cap=$($cfg.pace.daily_cap)"

# G19: Live eligible_tr queue non-starving (>0 after HYDRA wave!)
$fn = (& $HJ --compact funnel | ConvertFrom-Json)
Gate 19 "Live eligible_tr Starvation Broken (>0)" ($fn.eligible_tr -gt 0) "eligible_tr=$($fn.eligible_tr) leak_24h=$($fn.already_member_leak_pct_24h)%"

# G20: SHA-256 Event Ledger integrity
$sec = (& $HJ --compact security --verify-chain | ConvertFrom-Json)
Gate 20 "SHA-256 Hash-Chained Event Ledger" ($sec.ok -eq $true) "ok=$($sec.ok)"

Write-Output ""
if ($passed -eq $total) {
  Write-Output "QA_V7_ALL_20_GATES_PASSED ($passed/$total)"
  exit 0
} else {
  Write-Output "QA_V7_PARTIAL ($passed/$total)"
  exit 1
}
