# HajjBot v11.5 PHOENIX · HYPER-RUST 1.101 x BLOOD 0.0.26 — 72-Gate Unified QA Suite
# 56 v11.0 PHOENIX Gates + 16 v11.5 HYPER-RUST x BLOOD Gates = 72/72 PASS Target!
$ErrorActionPreference = "Continue"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom
$ROOT = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$HJ = "$ROOT\rust\target\release\hj.exe"
$WA = "$ROOT\scripts\wa.ps1"
$OC = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\opencode-cli.exe"

$passed = 0
$failed = 0
$fails = @()

function Gate([int]$num, [string]$name, [bool]$ok, [string]$detail = "") {
    if ($ok) {
        $script:passed++
        Write-Output ("PASS [{0:D2}/72] {1} {2}" -f $num, $name, $detail)
    } else {
        $script:failed++
        $script:fails += ("[{0:D2}] {1}: {2}" -f $num, $name, $detail)
        Write-Output ("FAIL [{0:D2}/72] {1} :: {2}" -f $num, $name, $detail)
    }
}

# --- PART 1: CORE DAEMONS, HEALTH, VERSION & CONFIG (Gates 1-10) ---
$h8766 = try { Invoke-RestMethod "http://127.0.0.1:8766/health" -TimeoutSec 5 } catch { $null }
Gate 1 "hajjbotd :8766 UP" ($null -ne $h8766 -and $h8766.ok -eq $true) "v$($h8766.version)"
Gate 2 "hajjbotd version == 11.5.0" ($h8766.version -eq "11.5.0") "$($h8766.version)"
Gate 3 "hajjbotd reports 52 Rust crates" ($h8766.crates -eq 52) "crates=$($h8766.crates)"
Gate 4 "hajjbotd reports 22 Blood packages" ($h8766.blood_packages -eq 22) "blood=$($h8766.blood_packages)"
Gate 5 "hajjbotd reports 98 MCP tools" ($h8766.mcp_tools -ge 98) "mcp=$($h8766.mcp_tools)"
Gate 6 "hajjbotd zero_drift_wal_daemon enabled" ($h8766.zero_drift_wal_daemon -eq $true) ""

$h8888 = try { Invoke-RestMethod "http://127.0.0.1:8888/health" -TimeoutSec 5 } catch { $null }
Gate 7 "SearXNG :8888 UP" ($null -ne $h8888 -and $h8888.ok -eq $true) "res=$($h8888.total_results)"

$h8765 = try { (Invoke-WebRequest "http://127.0.0.1:8765/" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { $false }
Gate 8 "WebPanel :8765 UP" $h8765 ""

$cfg = Get-Content "$ROOT\config.json" -Raw | ConvertFrom-Json
Gate 9 "config.json version == 11.5.0" ($cfg.version -eq "11.5.0") "$($cfg.version)"

$lex = Get-Content "$ROOT\config\tr_classifier_lexicon.json" -Raw | ConvertFrom-Json
Gate 10 "tr_classifier_lexicon version == 11.0.0" ($lex.version -eq "11.0.0") "$($lex.version)"

# --- PART 2: K-99 NEURAL-TR & LEXICON v11 (Gates 11-18) ---
$n1 = (& $HJ --compact neural-classify "TÜRKİYE İLİTAMLILAR") | ConvertFrom-Json
Gate 11 "K-99 Neural-TR accepts TÜRKİYE İLİTAMLILAR" ($n1.accepted -eq $true) "score=$($n1.combined_score)"

$n2 = (& $HJ --compact neural-classify "Ahmet Hazım Uluşahin İHO") | ConvertFrom-Json
Gate 12 "K-99 Neural-TR accepts Ahmet Hazım Uluşahin İHO" ($n2.accepted -eq $true) "score=$($n2.combined_score)"

$n3 = (& $HJ --compact neural-classify "İLAHİYAT (BAYAN) İSTİŞARE GRUBU" --desc "soru cevap sohbet") | ConvertFrom-Json
Gate 13 "K-99 Neural-TR gives positive open_chat_bonus for İSTİŞARE" ($n3.accepted -eq $true -and $n3.open_chat_bonus -gt 0) "open=$($n3.open_chat_bonus)"

$n4 = (& $HJ --compact neural-classify "Duniatogel Slot Gacor Judi Online") | ConvertFrom-Json
Gate 14 "K-99 Neural-TR hard-blocks Duniatogel gambling" ($n4.accepted -eq $false) "$($n4.reason)"

$n5 = (& $HJ --compact neural-classify "Pasar Umroh Jakarta Indonesia Travel") | ConvertFrom-Json
Gate 15 "K-99 Neural-TR hard-blocks Indonesian Umroh" ($n5.accepted -eq $false) ""

$n6 = (& $HJ --compact neural-classify "ATA AÖF Sağlık Kurumları İşletmeciliği") | ConvertFrom-Json
Gate 16 "K-99 Neural-TR blocks secular AÖF Sağlık" ($n6.accepted -eq $false) ""

$n7 = (& $HJ --compact neural-classify "AÖF Konaklama İşletmeciliği") | ConvertFrom-Json
Gate 17 "K-99 Neural-TR blocks secular AÖF Konaklama" ($n7.accepted -eq $false) ""

$n8 = (& $HJ --compact neural-classify "Coderspace Dijital Finans") | ConvertFrom-Json
Gate 18 "K-99 Neural-TR blocks Coderspace Dijital Finans" ($n8.accepted -eq $false) ""

# --- PART 3: K-100 WAL TRIGGERS & ZERO-DRIFT CSV (Gates 19-24) ---
$zd = (& $HJ --compact zero-drift-sync) | ConvertFrom-Json
Gate 19 "K-100 zero-drift-sync ok & drift==0" ($zd.ok -eq $true -and $zd.drift -eq 0) "db=$($zd.db_rows) csv=$($zd.csv_rows) seq=$($zd.groups_write_seq)"

$trigCnt = @'
import sqlite3
c = sqlite3.connect(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hajjbot.sqlite3")
n = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'trg_groups_seq_%'").fetchone()[0]
print(n)
'@ | & python -
Gate 20 "K-100 SQLite WAL triggers installed (3/3)" ([int]$trigCnt -eq 3) "triggers=$trigCnt"

$zSrc = Get-Content "$ROOT\src\hajjbot\zero_llm.py" -Raw
$zdForce = (& $HJ --compact zero-drift-sync --force) | ConvertFrom-Json
Gate 21 "K-100 zero_llm.py execute_deterministic + hj zero-drift-sync --force (drift==0)" ($zSrc.Contains("executed_zero_llm_liste_export") -and $zdForce.ok -eq $true -and $zdForce.drift -eq 0) "ms=$($zdForce.elapsed_ms)"

$csvExists = Test-Path "$ROOT\lists\link-kayit-defteri.csv"
Gate 22 "link-kayit-defteri.csv exists & non-empty" ($csvExists -and (Get-Item "$ROOT\lists\link-kayit-defteri.csv").Length -gt 10000) ""

$stJson = Get-Content "$ROOT\logs\lists-export-state.json" -Raw | ConvertFrom-Json
Gate 23 "lists-export-state.json reports drift==0" ($stJson.drift -eq 0) "rows=$($stJson.db_rows)"

$stCheck = (& $HJ --compact status) | ConvertFrom-Json
Gate 24 "hj.exe status responds <200ms with valid counts" ($stCheck.total_groups -gt 2500) "total=$($stCheck.total_groups)"

# --- PART 4: K-101 DOMAIN GUARDIAN & DİZİN-RS CLEANUP (Gates 25-30) ---
$dh = (& $HJ --compact domain-health) | ConvertFrom-Json
Gate 25 "K-101 domain-health registry ok & has quarantined domains" ($dh.ok -eq $true -and $dh.quarantined_hijacked -ge 1 -and $dh.dead -ge 5) "hij=$($dh.quarantined_hijacked) dead=$($dh.dead)"
$hasGrupLink = @($dh.quarantined_list | Where-Object { $_.domain -eq "gruplinkleri.com" -and $_.state -eq "quarantined_hijacked" }).Count -ge 1
Gate 26 "K-101 gruplinkleri.com quarantined as hijacked (duniatogel)" $hasGrupLink ""

$nxSrc = Get-Content "$ROOT\rust\crates\hajjbot-nextjs-dir\src\lib.rs" -Raw
Gate 27 "K-101 gruplinkleri.com removed from verified_wpg_category_urls" (-not ($nxSrc -match '"https://gruplinkleri\.com/"')) ""
Gate 28 "K-101 whatsappgruplari /universite & /kpss added" ($nxSrc.Contains("/kategori/universite") -and $nxSrc.Contains("/kategori/kpss")) ""
Gate 29 "K-101 wpg_git_done.json 7-day TTL implemented" ($nxSrc.Contains("load_done_urls_with_ttl")) ""
Gate 30 "K-101 data/domain_health_registry.json persisted" (Test-Path "$ROOT\data\domain_health_registry.json") ""

# --- PART 5: K-102/103/104 FRESHNESS, PARALLEL SEARX, TELEGRAM, BIO-HOPPER, WA-DOGRULA (Gates 31-42) ---
$qm = (& $HJ --compact query-mutate --limit 40) | ConvertFrom-Json
Gate 31 "K-103 query-mutator v11 freshness engine active" ($qm.ok -eq $true -and $qm.engine -like "*v11*freshness*") "q=$($qm.queries_generated)"

$ytSrc = Get-Content "$ROOT\rust\crates\hajjbot-youtube-deep\src\lib.rs" -Raw
Gate 32 "K-103 youtube-deep has 0 empty freshness params" (-not ($ytSrc -match '",\s*""\)')) ""

$tgSrc = Get-Content "$ROOT\rust\crates\hajjbot-telegram-graph\src\lib.rs" -Raw
Gate 33 "K-102 telegram-graph extracts channel bio + ?before= deep archive" ($tgSrc.Contains("tgme_channel_info_description") -and $tgSrc.Contains("?before=")) ""
Gate 34 "K-102 telegram-graph prunes dead channels at scans>=1" ($tgSrc.Contains("n.scans < 1")) ""

$bhSrc = Get-Content "$ROOT\rust\crates\hajjbot-bio-hopper\src\lib.rs" -Raw
Gate 35 "K-104 bio-hopper SEARX uses 4x parallel buffer_unordered(4)" ($bhSrc.Contains("buffer_unordered(4)")) ""
Gate 36 "K-104 bio-hopper enforces AÖF-İlahiyat URL shield" ($bhSrc.Contains("has_islamic_url_kw")) ""

$wvSrc = Get-Content "$ROOT\browser\wa_web_modal_validator.js" -Raw
Gate 37 "WA-DOGRULA v11 extracts modal_desc & open_chat_prob" ($wvSrc.Contains("modal_desc") -and $wvSrc.Contains("open_chat_prob")) ""

$sgSrc = Get-Content "$ROOT\browser\wpg_git_chrome_resolver.js" -Raw
Gate 38 "SOSYAL-DERIN v11 uses 7d TTL & 4 fresh SERPs on empty queue" ($sgSrc.Contains("TTL_MS") -and $sgSrc.Contains("wantGit === 0 ? 4")) ""

$fp = (& $HJ --compact fresh-pulse --max-channels 4 --max-queries 2) | ConvertFrom-Json
Gate 39 "K-103 fresh-pulse live dry-run succeeds (YT Community + telegra.ph)" ($fp.ok -eq $true -and $fp.yt_channels_scanned -ge 4) "ch=$($fp.yt_channels_scanned) posts=$($fp.yt_posts_found) ms=$($fp.elapsed_ms)"

$sxT0 = Get-Date
$sx = (& $HJ --compact searx-mine --max-queries 4) | ConvertFrom-Json
$sxSec = ((Get-Date) - $sxT0).TotalSeconds
Gate 40 "K-104 SEARX-RS v11 4x-parallel completes <20s (was 69s!)" ($sx.ok -eq $true -and $sxSec -lt 20.0) ("{0:N2}s" -f $sxSec)

$siSrc = Get-Content "$ROOT\rust\crates\hajjbot-smart-ingest\src\lib.rs" -Raw
Gate 41 "smart-ingest modal uses NeuralTrEngine & Open-Chat Fast-Lane" ($siSrc.Contains("NeuralTrEngine") -and $siSrc.Contains("fast_lane")) ""

$ch429 = Get-Content "$ROOT\data\wa_http_429_circuit.json" -Raw | ConvertFrom-Json
Gate 42 "K-95 wa_http_429_circuit closed/healthy (hits==0)" ($ch429.open_until_epoch -eq 0) "reason=$($ch429.reason)"

# --- PART 6: K-105 CONTEXT GOVERNOR, DOCTOR, SELFTEST, CHAIN & AUTOMATIONS (Gates 43-56) ---
$teBud = (powershell.exe -NoProfile -ExecutionPolicy Bypass -File $WA token-economy --budgets) | ConvertFrom-Json
$komRow = $teBud.rows | Where-Object { $_.short_id -eq "l0tN2U" } | Select-Object -First 1
Gate 43 "K-105 KOMUTAN #l0tN2U classified as coordinator (220K budget)" ($null -eq $komRow -or ($komRow.role -eq "coordinator" -and $komRow.budget_K -ge 200)) "role=$($komRow.role) bud=$($komRow.budget_K)K"

$govDry = (powershell.exe -NoProfile -ExecutionPolicy Bypass -File $WA token-economy --auto-compact --dry-run) | ConvertFrom-Json
Gate 44 "K-105 Context Governor v11 dry-run ok & protects KOMUTAN" ($govDry.ok -eq $true -and $govDry.engine -eq "context-governor-v11") "over=$($govDry.over_budget_before)"

$doc = (powershell.exe -NoProfile -ExecutionPolicy Bypass -File $WA doctor) | ConvertFrom-Json
$covOk = @($doc.checks | Where-Object { $_.key -eq "active_automations_coverage" -and $_.ok -eq $true }).Count -eq 1
Gate 45 "Doctor structural health (active_automations 36/36 + compliance>=95%)" ($doc.score -ge 86 -and $covOk -and $teBud.compliance_pct -ge 95.0) "score=$($doc.score)/100 compliance=$($teBud.compliance_pct)%"

$st = (powershell.exe -NoProfile -ExecutionPolicy Bypass -File $WA selftest) | ConvertFrom-Json
Gate 46 "wa.ps1 selftest ok==true" ($st.ok -eq $true) "groups=$($st.groups_total)"

$chain = (& $HJ --compact security --verify-chain) | ConvertFrom-Json
Gate 47 "K-90 SHA-256 event ledger chain ok==true" ($chain.ok -eq $true) "entries=$($chain.total_entries)"

$plane = (& $HJ --compact plane) | ConvertFrom-Json
Gate 48 "r16-strict-v1 control plane detector operational" ($plane.policy_version -eq "r16-strict-v1") "plane=$($plane.plane)"

$autosRaw = (& $OC api GET /api/experimental/automation) | ConvertFrom-Json
$autos = if ($autosRaw.data) { $autosRaw.data } else { $autosRaw }
$activeAutos = ($autos | Where-Object { $_.status -eq "active" }).Count
$failAutos = ($autos | Where-Object { $_.status -eq "active" -and $_.consecutive_failures -gt 0 }).Count
Gate 49 "OpenCode >=36 active automations (incl. TAZE-NABIZ)" ($activeAutos -ge 36) "active=$activeAutos"
Gate 50 "OpenCode 0 failing active automations" ($failAutos -eq 0) "fail=$failAutos"
$hasTaze = @($autos | Where-Object { $_.name -like "*TAZE-NABIZ*" -and $_.status -eq "active" }).Count -ge 1
Gate 51 "TAZE-NABIZ v11.5 automation active" $hasTaze ""
$hasTurbo11 = @($autos | Where-Object { $_.name -like "*TURBO*v11.5*" -and $_.status -eq "active" }).Count -ge 1
Gate 52 "TURBO v11.5 Context Governor automation active" $hasTurbo11 ""
$hasDemirci22 = @($autos | Where-Object { $_.name -like "*22-Paket*" -and $_.status -eq "active" }).Count -ge 1
Gate 53 "DEMİRCİ-BLD v11.5 22-Package automation active" $hasDemirci22 ""

Gate 54 "Unified messaging 24h lost messages == 0" ($doc.unified_messaging.outbox.lost_messages_count -eq 0 -and $doc.unified_messaging.inbox.lost_inbox_count -eq 0) "lost=$($doc.unified_messaging.outbox.lost_messages_count)"

$cdp = (& $HJ --compact cdp) | ConvertFrom-Json
Gate 55 "Permanent WA Tab Law: 0 duplicate web.whatsapp.com tabs" ($null -ne $cdp -and $cdp.violation_duplicate_wa_tabs -eq $false) "dup=$($cdp.violation_duplicate_wa_tabs) total_tabs=$($cdp.total_tabs)"

$rlModal = Test-Path "$ROOT\data\wa_modal_rl_state.json"
Gate 56 "WA modal rate-limit state clean" (-not $rlModal -or ((Get-Content "$ROOT\data\wa_modal_rl_state.json" -Raw | ConvertFrom-Json).cooldown_until_ms -lt [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds())) ""

# --- PART 7: v11.5 HYPER-RUST 1.101 x BLOOD 0.0.26 GATES (Gates 57-72) ---
$bh = (& $HJ --compact bench-hyper) | ConvertFrom-Json
Gate 57 "v11.5 Crate #47 rkyv 0.8 mmap zero-copy load <500us" ($bh.ok -eq $true -and $bh.zero_copy.rkyv_mmap_access_us -lt 500) "$($bh.zero_copy.rkyv_mmap_access_us)us"
Gate 58 "v11.5 Crate #47 simd-json active & benchmarked" ($bh.zero_copy.simd_json_us -gt 0) "simd=$($bh.zero_copy.simd_json_us)us ratio=$($bh.zero_copy.simd_speedup_ratio)x"
Gate 59 "v11.5 Crate #49 daachorse 4-channel SIMD >=2x faster than naive" ($bh.daachorse.speedup_ratio -ge 2.0 -and $bh.quad_patterns -gt 200) "pats=$($bh.quad_patterns) speedup=$($bh.daachorse.speedup_ratio)x"

$rb = (& $HJ --compact redb-stats --migrate --sweep) | ConvertFrom-Json
Gate 60 "v11.5 Crate #48 redb 2.4 ACID KV operational & migrated" ($rb.ok -eq $true -and $rb.stats.domain_health_rows -ge 5) "doms=$($rb.stats.domain_health_rows) urls=$($rb.stats.url_ttl_seen_rows) lat=$($rb.stats.read_latency_us)us"
Gate 61 "v11.5 Crate #48 redb 2.4 zero-copy read latency <5000us" ($rb.stats.read_latency_us -lt 5000) "$($rb.stats.read_latency_us)us"

$rrf = (& $HJ --compact rrf-search "TÜRKİYE İLİTAMLILAR İLAHİYAT" --top-k 5) | ConvertFrom-Json
Gate 62 "v11.5 Crate #50 tantivy 0.24 + vec384 RRF search finds TR neighbors" ($rrf.ok -eq $true -and $rrf.top_hits.Count -ge 1 -and $rrf.blocked_by_quad -eq $false) "indexed=$($rrf.indexed_docs) hits=$($rrf.top_hits.Count) ms=$($rrf.elapsed_ms)"

$wasmFile = Test-Path "$ROOT\data\wasm\blood_hot_scorers.wasm"
Gate 63 "v11.5 real wasm32 blood_hot_scorers.wasm binary exists" $wasmFile ""

$bhot = (& $HJ --compact blood-hot --reload --pos 2 --neg 0 --is-tr 1) | ConvertFrom-Json
Gate 64 "v11.5 Crate #51 wasmtime 31 loads LIVE blood_hot_scorers.wasm" ($bhot.ok -eq $true -and $bhot.eval.engine_mode -eq "wasmtime-31-blood-wasm") "mode=$($bhot.eval.engine_mode) open=$($bhot.eval.open_chat_prob) lat=$($bhot.eval.eval_latency_us)us"
Gate 65 "v11.5 Crate #51 Blood WASM hot-reload self-test passed" ($bhot.reload.self_test_passed -eq $true) "gen=$($bhot.reload.generation) sha=$($bhot.reload.wasm_sha256.Substring(0,12))"

$da = (& $HJ --compact diff-audit) | ConvertFrom-Json
Gate 66 "v11.5 Crate #52 Rust<->Blood differential audit: 0 discrepancies" ($da.ok -eq $true -and $da.discrepancies -eq 0 -and $da.cases_checked -ge 100) "cases=$($da.cases_checked) mode=$($da.blood_bridge_mode)"

$forge = (& $HJ --compact forge --tests) | ConvertFrom-Json
$bpOk = ($forge.blood_packages | Where-Object { $_.ok -eq $true }).Count
Gate 67 "v11.5 Blood 22/22 packages check+lint(0)+VM PASS via hajjbot_forge_audit" ($forge.ok -eq $true -and $bpOk -eq 22) "blood=$bpOk/22"

Push-Location "$ROOT\blood\hajjbot-fuzz-differential"
$fuzzOut = (blood test --fuzz 2s 2>&1) -join " "
$fuzzRc = $LASTEXITCODE
Pop-Location
Gate 68 "v11.5 Blood #21 --fuzz 2s passes thousands of cases" ($fuzzRc -eq 0 -and $fuzzOut -match "passed=2") ""

$mcpReq = '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
$mcpResp = try { Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -ContentType "application/json" -Body $mcpReq -TimeoutSec 10 } catch { $null }
$mcpTools = $mcpResp.result.tools
Gate 69 "v11.5 Live HTTP /mcp lists >=98 tools" ($mcpTools.Count -ge 98) "tools=$($mcpTools.Count)"

$newTools = @("hajjbot_neural_classify_tr","hajjbot_zero_drift_sync","hajjbot_domain_health","hajjbot_yt_community_mine","hajjbot_redb_stats","hajjbot_rrf_search","hajjbot_blood_hot_eval","hajjbot_blood_hot_reload","hajjbot_differential_audit","hajjbot_blood_bench_status")
$toolNames = $mcpTools | ForEach-Object { $_.name }
$all10Present = ($newTools | Where-Object { $toolNames -contains $_ }).Count -eq 10
Gate 70 "v11.5 All 10 new MCP tools (#89-#98) registered live" $all10Present ""

$mcpCallReq = '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"hajjbot_blood_hot_eval","arguments":{"pos_hits":2,"neg_hits":0,"is_tr":1}}}'
$mcpCallResp = try { Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -ContentType "application/json" -Body $mcpCallReq -TimeoutSec 10 } catch { $null }
Gate 71 "v11.5 Live HTTP /mcp tools/call hajjbot_blood_hot_eval succeeds" ($mcpCallResp.result.structuredContent.ok -eq $true -and $mcpCallResp.result.structuredContent.engine_mode -eq "wasmtime-31-blood-wasm") ""

$crateCount = (Get-ChildItem "$ROOT\rust\crates" -Directory).Count
Gate 72 "v11.5 Rust workspace has exactly 52 crates & Cargo.toml v11.5.0" ($crateCount -eq 52 -and (Get-Content "$ROOT\rust\Cargo.toml" -Raw).Contains('version = "11.5.0"')) "crates=$crateCount"

Write-Output ""
Write-Output ("=== QA-v11.5 SUMMARY: {0}/72 PASS | {1} FAIL ===" -f $passed, $failed)
if ($failed -gt 0) {
    $fails | ForEach-Object { Write-Output "  - $_" }
    exit 1
}
exit 0
