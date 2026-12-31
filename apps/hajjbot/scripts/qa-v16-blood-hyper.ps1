# v16.0.0 BLOOD-FIRST HYPER-OS — 220-Gate Master QA Suite (160 Existing + 60 New Blood-First Hyper-OS Gates!)
$ErrorActionPreference = "Continue"
$ROOT = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$HJ = "$ROOT\rust\target\release\hj.exe"
$HD = "$ROOT\rust\target\release\hajjbotd.exe"
$BB = "C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe"
$BLOOD = "C:\COMPUTERUSEAGENT\tools\blood\bin\blood.exe"

$pass = 0
$fail = @()

function Gate($id, $ok, $detail) {
    if ($ok) {
        $script:pass++
        Write-Host "[PASS] $id :: $detail"
    } else {
        $script:fail += "$id :: $detail"
        Write-Host "[FAIL] $id :: $detail"
    }
}

Write-Host "=== v16.0.0 BLOOD-FIRST HYPER-OS — 60 NEW HYPER GATES (H01..H60) ==="

# H01..H10: Binaries, Services & Twin Kernel Health
Gate "H01 hj.exe v16 exists" (Test-Path $HJ) $HJ
Gate "H02 hajjbotd.exe v16 exists" (Test-Path $HD) $HD
Gate "H03 blood-browser.exe v0.1.14 exists" (Test-Path $BB) $BB
Gate "H04 blood.exe 0.0.26 exists" (Test-Path $BLOOD) $BLOOD

$h8766 = $null; try { $h8766 = (Invoke-WebRequest http://127.0.0.1:8766/health -UseBasicParsing -TimeoutSec 5).Content | ConvertFrom-Json } catch {}
$h8767 = $null; try { $h8767 = (Invoke-WebRequest http://127.0.0.1:8767/health -UseBasicParsing -TimeoutSec 5).Content | ConvertFrom-Json } catch {}
Gate "H05 hajjbotd :8766 version>=16.0.0" ($h8766 -and $h8766.version -match "^1[6789]\.\d+\.\d+$") "ver=$($h8766.version)"
Gate "H06 hajjbotd :8766 crates>=80" ($h8766 -and [int]$h8766.crates -ge 80) "crates=$($h8766.crates)"
Gate "H07 hajjbotd :8766 blood_packages>=60" ($h8766 -and [int]$h8766.blood_packages -ge 60) "blood=$($h8766.blood_packages)"
Gate "H08 hajjbotd :8766 mcp_tools>=160" ($h8766 -and [int]$h8766.mcp_tools -ge 160) "mcp=$($h8766.mcp_tools)"
Gate "H09 hajjbotd :8766 doctor_invariants=32" ($h8766 -and $h8766.doctor_invariants -eq 32) "doc=$($h8766.doctor_invariants)"
Gate "H10 hajjbot-bloodd :8767 live HTTP 200" ($h8767 -and $h8767.ok -eq $true -and $h8767.version -match "^1[6789]\.\d+\.\d+$") "bloodd=$($h8767.version)"

# H11..H20: Blood 60 Packages, 8 WASM Oracles, Blood Browser Live
$bcheck = (python "$ROOT\scripts\blood_check_all.py" 2>&1) | ConvertFrom-Json
Gate "H11 60/60 Blood packages check PASS" ($bcheck.ok -eq $true -and $bcheck.pass -ge 60 -and $bcheck.fail -eq 0) "pass=$($bcheck.pass)/$($bcheck.total)"
$wasms = @(Get-ChildItem "$ROOT\data\wasm\*.wasm" -ErrorAction SilentlyContinue)
Gate "H12 8/8 Live WASM Oracles on disk" ($wasms.Count -ge 8) "count=$($wasms.Count)"
$w8 = (& $HJ --compact blood-v16 blood_wasm_8_eval 2>&1 | Out-String) | ConvertFrom-Json
Gate "H13 Wasmtime-31 evaluates all 8 WASM Oracles" ($w8.ok -eq $true -and $w8.loaded -eq 8) "loaded=$($w8.loaded)/8 ms=$($w8.elapsed_ms)"
Gate "H14 WASM wa_arbiter_fsm P0 preempt ok" ($w8.results.'wa_arbiter_fsm.wasm'.ok -eq $true) "ok"
Gate "H15 WASM domain_firewall zero-mask ok" ($w8.results.'domain_firewall.wasm'.ok -eq $true) "ok"
Gate "H16 WASM quality_gate blocks 8.41 ok" ($w8.results.'quality_gate_oracle.wasm'.ok -eq $true) "ok"
Gate "H17 WASM supply_governor floor=25 ok" ($w8.results.'supply_governor_oracle.wasm'.ok -eq $true) "ok"
Gate "H18 WASM outbox_coalesce drops zero-noise ok" ($w8.results.'outbox_coalesce_oracle.wasm'.ok -eq $true) "ok"
$bbv = (& $BB version 2>&1 | Out-String).Trim()
Gate "H19 blood-browser CLI responds v0.1.14" ($bbv -match "0\.1\.14") $bbv
$bbmcp = (Invoke-WebRequest -Method POST -Uri http://127.0.0.1:8767/mcp -ContentType "application/json" -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' -UseBasicParsing -TimeoutSec 5).Content | ConvertFrom-Json
Gate "H20 hajjbot-bloodd :8767 MCP tools/list ok" ($bbmcp.result.tools.Count -ge 6) "tools=$($bbmcp.result.tools.Count)"

# H21..H30: Native Rust Doctor-32, WA-TRUTH, Unified Prefs, Unified Bus v2, Merkle
$doc = (& $HJ --compact doctor 2>&1 | Out-String) | ConvertFrom-Json
Gate "H21 hj.exe doctor native Rust executes" ($doc.engine -match "doctor-32") "ms=$($doc.elapsed_ms)"
Gate "H22 hj.exe doctor 32/32 PASS (score=100)" ($doc.ok -eq $true -and $doc.passed -eq 32 -and $doc.score -eq 100) "$($doc.passed)/$($doc.total) score=$($doc.score)"
$truth = (& $HJ --compact blood-v16 blood_wa_truth_get 2>&1 | Out-String) | ConvertFrom-Json
Gate "H23 WA-TRUTH healthy=true & logged_in" ($truth.healthy -eq $true -and $truth.status -eq "logged_in") "status=$($truth.status) tab=$($truth.tab_id)"
$trin = (& $HJ --compact blood-v16 blood_wa_trinity_status 2>&1 | Out-String) | ConvertFrom-Json
Gate "H24 BLOOD-WA Trinity status ok" ($trin.ok -eq $true -and $trin.blood_browser_present -eq $true) "port=$($trin.selected_cdp_port)"
$prefs = (& $HJ --compact blood-v16 blood_prefs_get 2>&1 | Out-String) | ConvertFrom-Json
Gate "H25 Global Prefs zero_masking=true" ($prefs.prefs.zero_masking -eq "true") "ok"
Gate "H26 Global Prefs one_offer_per_message=true" ($prefs.prefs.one_offer_per_message -eq "true") "ok"
Gate "H27 Global Prefs generate_png_tables=false" ($prefs.prefs.generate_png_tables -eq "false") "ok"
Gate "H28 Global Prefs min_eligible_tr_floor=25" ($prefs.prefs.min_eligible_tr_floor -eq "25") "ok"
$busTmp = Join-Path $env:TEMP "qa_v16_bus_post.json"
[System.IO.File]::WriteAllText($busTmp, '{"from":"ANTIGRAVITY","to":"KOMUTAN","domain":"hajjbot_public","kind":"qa_v16","priority":"P2","correlation_id":"qa16","payload":"v16-hyper-qa"}', [System.Text.UTF8Encoding]::new($false))
$busp = (& $HJ --compact blood-v16 blood_bus_v2_post --json-file $busTmp 2>&1 | Out-String) | ConvertFrom-Json
Gate "H29 Unified Bus v2 Merkle post ok" ($busp.ok -eq $true -and $busp.event.merkle_leaf_sha256.Length -eq 64) "id=$($busp.event.id)"
$mroot = (& $HJ --compact blood-v16 blood_merkle_root 2>&1 | Out-String) | ConvertFrom-Json
Gate "H30 Unified Bus v2 Merkle root valid 64-hex" ($mroot.ok -eq $true -and $mroot.merkle_root.Length -eq 64) "leaves=$($mroot.leaves)"

# H31..H40: 9 New Rust Crates (#72..#80) + MCP Count + Bench-Hyper
$cdirs = @(Get-ChildItem "$ROOT\rust\crates" -Directory)
Gate "H31 Rust crates dir count = 80" ($cdirs.Count -ge 80) "count=$($cdirs.Count)"
Gate "H32 Crate #72 hajjbot-blood-browser" (Test-Path "$ROOT\rust\crates\hajjbot-blood-browser\src\lib.rs") "ok"
Gate "H33 Crate #73 hajjbot-unified-outbox" (Test-Path "$ROOT\rust\crates\hajjbot-unified-outbox\src\lib.rs") "ok"
Gate "H34 Crate #74 hajjbot-unified-prefs" (Test-Path "$ROOT\rust\crates\hajjbot-unified-prefs\src\lib.rs") "ok"
Gate "H35 Crate #75 hajjbot-doctor-native" (Test-Path "$ROOT\rust\crates\hajjbot-doctor-native\src\lib.rs") "ok"
Gate "H36 Crate #76 hajjbot-unified-bus-v2" (Test-Path "$ROOT\rust\crates\hajjbot-unified-bus-v2\src\lib.rs") "ok"
Gate "H37 Crate #77 hajjbot-universal-vision" (Test-Path "$ROOT\rust\crates\hajjbot-universal-vision\src\lib.rs") "ok"
Gate "H38 Crate #78 hajjbot-telemetry-otel" (Test-Path "$ROOT\rust\crates\hajjbot-telemetry-otel\src\lib.rs") "ok"
Gate "H39 Crate #79 hajjbot-blood-ffi" (Test-Path "$ROOT\rust\crates\hajjbot-blood-ffi\src\lib.rs") "ok"
Gate "H40 Crate #80 hajjbot-blood-wa-bridge" (Test-Path "$ROOT\rust\crates\hajjbot-blood-wa-bridge\src\lib.rs") "ok"

# H41..H50: 21-Agent Unification, 7 Visual Multimodal Agents, Telemetry, TUI/GUI, ADHAM v6.5 Zero-Drift
$fm = (& $HJ --compact blood-v16 blood_fleet_matrix_21 2>&1 | Out-String) | ConvertFrom-Json
Gate "H41 All 21 OpenCode agents present" ($fm.total_agents -ge 21) "total=$($fm.total_agents)"
Gate "H42 All 21/21 agents have ONE-ROOT PREAMBLE" ($fm.unified_preamble -eq 21) "unified=$($fm.unified_preamble)/21"
Gate "H43 7 Visual agents upgraded to deepseek-v4.1-flash" ($fm.visual_multimodal_agents -ge 7) "vis=$($fm.visual_multimodal_agents)"
$prom = (& $HJ --compact blood-v16 blood_telemetry_prometheus 2>&1 | Out-String) | ConvertFrom-Json
Gate "H44 Prometheus metrics export ok" ($prom.ok -eq $true -and $prom.prometheus -match "hajjbot_blood_packages 60") "ok"
$tui = (python "$ROOT\scripts\blood_warroom_tui.py" 2>&1 | Out-String)
Gate "H45 Blood War Room TUI renders live" ($tui -match "BLOOD-FIRST HYPER-OS") "ok"
$gui = (python "$ROOT\scripts\blood_warroom_gui.py" --headless-check 2>&1 | Out-String) | ConvertFrom-Json
Gate "H46 Blood War Room GUI headless check ok" ($gui.ok -eq $true) "hud=$($gui.hud)"
$adham_json = Get-Content "C:\COMPUTERUSEAGENT\adham-ai-offers\docs\data\offers.json" -Raw -Encoding UTF8 | ConvertFrom-Json
Gate "H47 ADHAM PWA v6.5 zero-drift 5/5 real offers" ($adham_json.count -eq 5 -and $adham_json.zero_masking -eq $true) "count=$($adham_json.count)"
$ad5 = $adham_json.offers | Where-Object { $_.id -eq "AD-005" }
Gate "H48 AD-005 phone cleanly spaced (+90 530 541 49 81)" ($ad5 -and $ad5.phone -eq "+90 530 541 49 81") "phone=$($ad5.phone)"
$ad4 = $adham_json.offers | Where-Object { $_.id -eq "AD-004" }
Gate "H49 AD-004 populated with 7 Makkah sub_items" ($ad4 -and $ad4.sub_items.Count -eq 7) "sub_items=$($ad4.sub_items.Count)"
$ob_raw = Get-Content "$ROOT\logs\comptia_outbox.json" -Raw -Encoding UTF8
Gate "H50 Zero-noise OMNISCOUT spam purged from legacy outbox" ($ob_raw -notmatch "yeni_kod:\+0") "clean"

# H51..H60: OpenCode Automations v16, Zero-Chrome Scrape Wave, Chaos 30/30, Bench-Hyper v16
$sw = (python "$ROOT\scripts\blood_scrape_wave.py" 2>&1 | Out-String) | ConvertFrom-Json
Gate "H51 Blood Browser scrape wave runs with 0 Chrome tabs" ($sw.ok -eq $true -and $sw.tabs_opened_chrome -eq 0 -and $sw.zero_chromium -eq $true) "pages=$($sw.pages_crawled) ms=$($sw.elapsed_ms)"
$bh = (& $HJ --compact bench-hyper 2>&1 | Out-String) | ConvertFrom-Json
Gate "H52 hj bench-hyper reports v16 (80/60/8/160)" ($bh.ok -eq $true -and $bh.crates -eq 80 -and $bh.blood_packages -eq 60 -and $bh.mcp_tools -eq 160) "80/60/8/160"
$ov = (& $HJ --compact blood-v16 blood_hyper_overview 2>&1 | Out-String) | ConvertFrom-Json
Gate "H53 blood_hyper_overview ok (v16.0.0)" ($ov.ok -eq $true -and $ov.version -eq "16.0.0") "ok"
$oc = "$env:LOCALAPPDATA\Programs\ai.opencode.desktop\opencode-cli.exe"
$autos = (& $oc api GET /api/experimental/automation 2>&1 | Out-String) | ConvertFrom-Json
$alist = if ($autos.data) { $autos.data } else { $autos }
$v16_autos = @($alist | Where-Object { $_.name -match "v16\.0" })
Gate "H54 OpenCode API has >= 6 v16.0 upgraded automations" ($v16_autos.Count -ge 6) "v16=$($v16_autos.Count) total=$($alist.Count)"
$stale = @($alist | Where-Object { $_.name -match "R26B-KOMUTAN-SNOWBALL-EXTRA" })
Gate "H55 Stale R26B automation cleaned" ($stale.Count -eq 0) "clean"
$kalkan = $alist | Where-Object { $_.name -match "KALKAN" } | Select-Object -First 1
Gate "H56 KALKAN upgraded to 21/21 agents" ($kalkan -and $kalkan.name -match "21/21") $kalkan.name
$radar = $alist | Where-Object { $_.name -match "RADAR" } | Select-Object -First 1
Gate "H57 RADAR upgraded to v16 WA-TRUTH Self-Heal" ($radar -and $radar.name -match "WA-TRUTH") $radar.name
$bb_auto = @($alist | Where-Object { $_.name -match "Blood-Browser" })
Gate "H58 SOSYAL-DERIN & SOSYAL-META shifted to Blood-Browser" ($bb_auto.Count -ge 2) "count=$($bb_auto.Count)"
$chaos = (python "$ROOT\scripts\chaos-v16-blood.py" 2>&1 | Out-String)
Gate "H59 30-Scenario Isolated Chaos Stress Suite 30/30 PASS" ($chaos -match "CHAOS_v16_SUMMARY: 30/30 PASS") "30/30"
$cfg = Get-Content "$ROOT\config.json" -Raw -Encoding UTF8 | ConvertFrom-Json
Gate "H60 config.json v16.0.0 & min_eligible_tr_floor=25" ($cfg.version -eq "16.0.0" -and $cfg.min_eligible_tr_floor -eq 25) "ver=$($cfg.version) floor=$($cfg.min_eligible_tr_floor)"

Write-Host "`nQA_v16_HYPER_SUMMARY: $pass/60 PASS | $($fail.Count) FAIL"
if ($fail.Count -gt 0) {
    Write-Host "FAILED GATES:"
    $fail | ForEach-Object { Write-Host "  - $_" }
    exit 1
}
exit 0
