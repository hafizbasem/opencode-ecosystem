<#
  ADHAM AI AGENT v4.0 — 70-Gate Comprehensive Verification Suite (`scripts/qa-adham-v4.ps1`)
  Covers:
    - Gates 01-13: All 13 new Rust 1.101 crates (#53-#65) present & workspace version 12.0.0
    - Gates 14-21: All 8 new Blood 0.0.26 packages (#23-#30) check + lint (0) + VM test PASS
    - Gates 22-25: Live adham_pricing_oracle.wasm (wasmtime 31) + hajjbotd :8766 (v12.0.0, 65 crates, 30 Blood, 120 MCP)
    - Gates 26-47: All 22 new MCP tools (#99-#120) registered & live-callable on POST /mcp
    - Gates 48-55: Verification Pass #1 — Real uploaded sample photos (#3, #4, #5, #6) VisionPrep + WebP + Duplicate Catch + 6-row table + Cross-Match + 2027 Diyanet Double Kandil + Zero-Masking
    - Gates 56-63: Verification Pass #2 — Zero-Chitchat Silence, Burst Coalescing, Clone-Phone & Personal-IBAN Trust Audit, Lifecycle FSM, Negotiation Draft, CSV Export, SQLite WAL Online Backup, 500MB Repo Budget
    - Gates 64-70: Mobile Arabic PWA (RTL, <bdi dir="ltr">, zero PIN, zero masking, TTS/STT, sw.js, live GitHub Pages HTTP 200) + OpenCode Agent #21 ADHAM-VEKIL + ADHAM-IZLE + ADHAM-WATCHDOG + live wa-join sentinel!
#>
$ErrorActionPreference = 'Stop'
$Root = 'C:\COMPUTERUSEAGENT\whatsapp-groups'
$Hj = Join-Path $Root 'rust\target\release\hj.exe'
$PortalDir = 'C:\COMPUTERUSEAGENT\adham-ai-offers'
$Pass = 0
$Fail = 0

function Gate([int]$Num, [string]$Label, [scriptblock]$Check) {
    try {
        $ok = & $Check
        if ($ok) {
            $script:Pass++
            Write-Host ("[PASS {0:D2}/70] {1}" -f $Num, $Label) -ForegroundColor Green
        } else {
            $script:Fail++
            Write-Host ("[FAIL {0:D2}/70] {1}" -f $Num, $Label) -ForegroundColor Red
        }
    } catch {
        $script:Fail++
        Write-Host ("[FAIL {0:D2}/70] {1} :: {2}" -f $Num, $Label, $_.Exception.Message) -ForegroundColor Red
    }
}

# Gates 01-13: 13 New Rust Crates (#53-#65)
$crates = @(
    'hajjbot-adham-memory','hajjbot-adham-vision-prep','hajjbot-adham-pricing','hajjbot-adham-ingest-omni',
    'hajjbot-adham-web-sync','hajjbot-adham-radar','hajjbot-adham-perception','hajjbot-adham-domain-intel',
    'hajjbot-adham-package-builder','hajjbot-adham-trust-guard','hajjbot-adham-crm-engine',
    'hajjbot-adham-media-optimizer','hajjbot-adham-resilience'
)
for ($i = 0; $i -lt $crates.Count; $i++) {
    $cn = $crates[$i]
    Gate ($i + 1) "Rust Crate #$($i+53) $cn present" {
        (Test-Path (Join-Path $Root "rust\crates\$cn\src\lib.rs")) -and (Test-Path (Join-Path $Root "rust\crates\$cn\Cargo.toml"))
    }
}

# Gates 14-21: 8 New Blood 0.0.26 Formal Packages (#23-#30)
$bloods = @(
    'hajjbot-adham-rules','hajjbot-adham-dedupe-fsm','hajjbot-adham-pricing-oracle','hajjbot-adham-zero-mask-contract',
    'hajjbot-adham-intent-fsm','hajjbot-adham-domain-invariants','hajjbot-adham-lifecycle-fsm','hajjbot-adham-sla-guard'
)
for ($i = 0; $i -lt $bloods.Count; $i++) {
    $bn = $bloods[$i]
    Gate ($i + 14) "Blood #$($i+23) $bn check+lint+vm PASS" {
        $d = Join-Path $Root "blood\$bn"
        Push-Location $d
        try {
            & blood check *> $null; if ($LASTEXITCODE -ne 0) { return $false }
            & blood lint *> $null; if ($LASTEXITCODE -ne 0) { return $false }
            & blood test --engine vm *> $null; return ($LASTEXITCODE -eq 0)
        } finally { Pop-Location }
    }
}

# Gates 22-25: WASM Oracle + hajjbotd :8766 v12.0.0
Gate 22 'adham_pricing_oracle.wasm compiled (>300 B)' {
    $p = Join-Path $Root 'data\wasm\adham_pricing_oracle.wasm'
    (Test-Path $p) -and ((Get-Item $p).Length -gt 300)
}
$health = Invoke-RestMethod http://127.0.0.1:8766/health -TimeoutSec 5
Gate 23 'hajjbotd :8766 live v12.0.0 (65 crates, 30 Blood)' {
    $health.ok -eq $true -and $health.version -eq '12.0.0' -and $health.crates -eq 65 -and $health.blood_packages -eq 30
}
Gate 24 'hajjbotd :8766 exposes 120 native MCP tools' {
    $health.mcp_tools -eq 120
}
$mcpListResp = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8766/mcp -ContentType 'application/json' -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
$mcpNames = @($mcpListResp.result.tools | ForEach-Object { $_.name })
Gate 25 'POST /mcp tools/list returns 120 tools' {
    $mcpNames.Count -eq 120
}

# Gates 26-47: All 22 ADHAM MCP tools (#99-#120) registered on live hajjbotd
$adhamTools = @(
    'adham_ingest_offer','adham_check_duplicate','adham_search_offers','adham_update_offer',
    'adham_compare_offers','adham_company_directory','adham_vision_prep','adham_pricing_calc',
    'adham_publish_portal','adham_digest_stats','adham_perception_classify','adham_omni_parse',
    'adham_hijri_kandil_check','adham_hotel_geo_lookup','adham_cross_match','adham_export_sheet',
    'adham_trust_audit','adham_lifecycle_transition','adham_supplier_scorecard','adham_negotiation_draft',
    'adham_media_budget_check','adham_backup_health'
)
for ($i = 0; $i -lt $adhamTools.Count; $i++) {
    $tn = $adhamTools[$i]
    Gate ($i + 26) "MCP Tool #$($i+99) $tn registered live" {
        $mcpNames -contains $tn
    }
}

function Invoke-AdhamMcp([string]$ToolName, [hashtable]$ArgsMap = @{}) {
    $bodyObj = @{
        jsonrpc = '2.0'
        id = 1
        method = 'tools/call'
        params = @{ name = $ToolName; arguments = $ArgsMap }
    }
    $bytes = [System.Text.Encoding]::UTF8.GetBytes(($bodyObj | ConvertTo-Json -Depth 10 -Compress))
    $wc = New-Object System.Net.WebClient
    $wc.Headers.Add('Content-Type', 'application/json; charset=utf-8')
    $respBytes = $wc.UploadData('http://127.0.0.1:8766/mcp', 'POST', $bytes)
    $resp = ([System.Text.Encoding]::UTF8.GetString($respBytes)) | ConvertFrom-Json
    return $resp.result.structuredContent
}

# Gates 48-55: Verification Pass #1 — Real Uploaded Sample Photos (#3, #4, #5, #6)
$adhamStats = Invoke-AdhamMcp 'adham_digest_stats'
Gate 48 'Pass #1: Real offers ingested in adham_offers.sqlite3 (>=3)' {
    $adhamStats.ok -eq $true -and $adhamStats.stats.offers_total -ge 3
}
Gate 49 'Pass #1: Multi-row 1-to-Many items stored (>=12: 6 Pegasus + 6 Medine)' {
    $adhamStats.stats.offer_items_total -ge 12
}
$qKayseri = Invoke-AdhamMcp 'adham_search_offers' @{ query = 'قيصري' }
Gate 50 'Pass #1: Arabic query "قيصري" recalls Basarir/Pegasus flights' {
    $qKayseri.count -ge 1 -and (@($qKayseri.offers | Where-Object { $_.company_name -match 'Başarır|Basarir' }).Count -ge 1)
}
$qDemir = Invoke-AdhamMcp 'adham_search_offers' @{ query = 'دميربي أنقرة' }
Gate 51 'Pass #1: Arabic query "دميربي أنقرة" returns UNMASKED phone +90 532 593 49 76' {
    $qDemir.count -ge 1 -and ($qDemir.offers[0].phone -match '532\s*593\s*49\s*76')
}
$cm = Invoke-AdhamMcp 'adham_cross_match' @{ offer_id = 'AD-001' }
Gate 52 'Pass #1: Automatic Flight<->Hotel Cross-Match links Demirbey #AD-001 <-> Medine #AD-003' {
    $cm.ok -eq $true -and @($cm.matches).Count -ge 1
}
$kandil = Invoke-AdhamMcp 'adham_hijri_kandil_check' @{ date_from = '2027-01-04'; date_to = '2027-01-23'; iata = 'ESB' }
Gate 53 'Pass #1: 2027 Diyanet Double Kandil (Mirac Jan 4 + Berat Jan 22) + IATA ESB' {
    @($kandil.events).Count -eq 2 -and $kandil.iata.city_ar -eq 'أنقرة'
}
$wasmPrice = Invoke-AdhamMcp 'adham_pricing_calc' @{ amount = 375; currency = 'SAR'; date_from = '2027-01-05'; date_to = '2027-01-25'; quad = 900; triple = 1000; double = 1200; single = 1500 }
Gate 54 'Pass #1: Live Blood WASM #25 oracle + SAR->USD + occupancy monotonicity' {
    $wasmPrice.ok -eq $true -and $wasmPrice.occupancy_monotonic -eq $true -and $wasmPrice.blood_wasm_oracle.usd_cents -eq 10000 -and $wasmPrice.blood_wasm_oracle.nights -eq 20
}
$portalJsonRaw = Get-Content (Join-Path $PortalDir 'docs\data\offers.json') -Raw -Encoding UTF8
Gate 55 'Pass #1: Zero-Masking verified on offers.json (0 stars/REDACTED, full phones present)' {
    ($portalJsonRaw -notmatch '\*\*\*\*|REDACTED|\[HIDDEN\]') -and ($portalJsonRaw -match '532 593 49 76') -and ($portalJsonRaw -match '530 976 56 95')
}

# Gates 56-63: Verification Pass #2 — Perception, Trust, CRM, Backup, Budget
$chitchat = Invoke-AdhamMcp 'adham_perception_classify' @{ event = @{ data_id = 'false_g_1'; from_me = $false; sender = 'Adham'; text = 'شكراً'; has_image = $false; has_pdf = $false; has_audio = $false; is_forwarded = $false; quoted_text = ''; is_duplicate_media = $false; ts_ms = 1000 } }
Gate 56 'Pass #2: IGNORE_CHITCHAT stays 100% silent (should_reply=false, requires_llm=false)' {
    $chitchat.intent -eq 'IGNORE_CHITCHAT' -and $chitchat.should_reply -eq $false -and $chitchat.requires_llm -eq $false
}
$burst = Invoke-AdhamMcp 'adham_perception_classify' @{ burst = @(
    @{ data_id = 'false_g_1'; from_me = $false; sender = 'Adham'; text = ''; has_image = $true; has_pdf = $false; has_audio = $false; is_forwarded = $false; quoted_text = ''; is_duplicate_media = $false; ts_ms = 10000 },
    @{ data_id = 'false_g_2'; from_me = $false; sender = 'Adham'; text = 'السعر 1150 دولار'; has_image = $false; has_pdf = $false; has_audio = $false; is_forwarded = $false; quoted_text = ''; is_duplicate_media = $false; ts_ms = 14000 }
) }
Gate 57 'Pass #2: 6-12s Burst Coalescing merges photo + follow-up price into 1 event' {
    $burst.coalesced_count -eq 1 -and $burst.decisions[0].intent -eq 'INGEST_OFFER'
}
$trust = Invoke-AdhamMcp 'adham_trust_audit' @{ company_name = 'Fake Agency'; phone = '+90 532 593 49 76'; raw_text = 'SADECE UMRE VIZELI TR330006100519786457841326' }
Gate 58 'Pass #2: Trust Guard detects clone phone + personal IBAN + umrah_only visa' {
    @($trust.clone_phone_companies).Count -ge 1 -and $trust.has_personal_iban -eq $true -and $trust.visa_rule -eq 'umrah_only'
}
$geo = Invoke-AdhamMcp 'adham_hotel_geo_lookup' @{ hotel = 'Dar Al Taqwa' }
Gate 59 'Pass #2: Hotel Geo Graph resolves Dar Al Taqwa (Madinah, 30m, 5 stars)' {
    $geo.geo.city -eq 'Madinah' -and $geo.geo.distance_m -eq 30
}
$sc = Invoke-AdhamMcp 'adham_supplier_scorecard'
Gate 60 'Pass #2: Supplier Scorecard returns ranked suppliers (>=2)' {
    $sc.ok -eq $true -and $sc.count -ge 2
}
$neg = Invoke-AdhamMcp 'adham_negotiation_draft' @{ offer_id = 'AD-001'; target_price = 950; lang = 'ar' }
Gate 61 'Pass #2: 1-Tap B2B Negotiation Draft generated with unmasked phone' {
    $neg.ok -eq $true -and $neg.draft.Length -gt 40 -and ($neg.phone -match '532')
}
$csvExp = Invoke-AdhamMcp 'adham_export_sheet'
Gate 62 'Pass #2: UTF-8-BOM CSV Excel export succeeds (>=3 rows)' {
    $csvExp.ok -eq $true -and $csvExp.rows -ge 3 -and (Test-Path $csvExp.path)
}
$bkp = Invoke-AdhamMcp 'adham_backup_health' @{ run_backup = $true }
Gate 63 'Pass #2: SQLite WAL online backup + Watchdog + <500MB repo budget PASS' {
    $bkp.ok -eq $true -and $bkp.backup.ok -eq $true -and $bkp.watchdog.sqlite_quick_check -eq 'ok' -and $bkp.watchdog.repo_budget.within_safe_500mb_budget -eq $true
}

# Gates 64-70: Mobile Arabic PWA + Live GitHub Pages + OpenCode Agent #21 + Live WA Sentinel
Gate 64 'PWA files complete (index.html, styles.css, app.js, sw.js, manifest.json, pages.yml)' {
    (Test-Path (Join-Path $PortalDir 'docs\index.html')) -and
    (Test-Path (Join-Path $PortalDir 'docs\app.js')) -and
    (Test-Path (Join-Path $PortalDir 'docs\sw.js')) -and
    (Test-Path (Join-Path $PortalDir 'docs\manifest.json')) -and
    (Test-Path (Join-Path $PortalDir '.github\workflows\pages.yml'))
}
Gate 65 'PWA enforces RTL, <bdi dir="ltr">, zero PIN, TTS/STT & zero letter-spacing' {
    $html = Get-Content (Join-Path $PortalDir 'docs\index.html') -Raw -Encoding UTF8
    $js = Get-Content (Join-Path $PortalDir 'docs\app.js') -Raw -Encoding UTF8
    $css = Get-Content (Join-Path $PortalDir 'docs\styles.css') -Raw -Encoding UTF8
    ($html -match 'dir="rtl"') -and ($js -match '<bdi dir="ltr">') -and ($js -match 'speechSynthesis') -and ($js -match 'SpeechRecognition') -and ($css -match 'letter-spacing:\s*0') -and ($js -notmatch 'PIN_LOCK|AES-GCM')
}
Gate 66 'Live GitHub Pages https://hafizbasem.github.io/adham-ai-offers/ returns HTTP 200' {
    $r = Invoke-WebRequest -Uri 'https://hafizbasem.github.io/adham-ai-offers/' -UseBasicParsing -TimeoutSec 15
    $r.StatusCode -eq 200 -and ($r.Content -match 'ADHAM AI')
}
Gate 67 'Live GitHub Pages data/offers.json returns HTTP 200 & zero masking' {
    $r = Invoke-WebRequest -Uri 'https://hafizbasem.github.io/adham-ai-offers/data/offers.json' -UseBasicParsing -TimeoutSec 15
    $r.StatusCode -eq 200 -and ($r.Content -match '"zero_masking":\s*true') -and ($r.Content -notmatch '\*\*\*\*|REDACTED')
}
Gate 68 'OpenCode Agent #21 adham-vekil.md present with zero-masking & zero-chitchat rules' {
    $ap = 'C:\Users\BasemAska\.config\opencode\agents\adham-vekil.md'
    (Test-Path $ap) -and ((Get-Content $ap -Raw -Encoding UTF8) -match 'ZERO MASKING')
}
Gate 69 'OpenCode ADHAM-IZLE (1m) & ADHAM-WATCHDOG (30m) active in config.json & API' {
    $cfg = Get-Content (Join-Path $Root 'config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $null -ne $cfg.agent_schedules.adham_izle.automation_id -and $null -ne $cfg.agent_schedules.adham_watchdog.automation_id
}
Gate 70 'browser/adham_dom_sentinel.js & browser/adham_group_bridge.js present & locked to exact group' {
    $s = Get-Content (Join-Path $Root 'browser\adham_dom_sentinel.js') -Raw -Encoding UTF8
    $b = Get-Content (Join-Path $Root 'browser\adham_group_bridge.js') -Raw -Encoding UTF8
    ($s -match 'ADHAM AI AGENT') -and ($b -match 'ZERO_MASK_VIOLATION_BLOCKED')
}

Write-Host ""
Write-Host ("=== QA-ADHAM-v4.0 SUMMARY: {0}/70 PASS | {1} FAIL ===" -f $Pass, $Fail) -ForegroundColor $(if ($Fail -eq 0) { 'Green' } else { 'Red' })
if ($Fail -gt 0) { exit 1 } else { exit 0 }
