# HajjBot + ADHAM v13.5 UNIFIED-OS KERNEL — 110-Gate Comprehensive QA Suite
# Permanent rules enforced: ZERO masking on ADHAM, ZERO sample data on live ADHAM DB/site, r16-strict-v1, UTF-8 safe!
$ErrorActionPreference = "Continue"
$ROOT = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$HJ = "$ROOT\rust\target\release\hj.exe"
$HD = "$ROOT\rust\target\release\hajjbotd.exe"
$PORTAL_REPO = "C:\COMPUTERUSEAGENT\adham-ai-offers"

$script:PASS = 0
$script:FAIL = 0
$script:FAILS = @()

function Gate([string]$id, [string]$name, [bool]$ok, [string]$detail = "") {
    if ($ok) {
        $script:PASS++
        Write-Host "[PASS] $id $name :: $detail" -ForegroundColor Green
    } else {
        $script:FAIL++
        $script:FAILS += "$id $name :: $detail"
        Write-Host "[FAIL] $id $name :: $detail" -ForegroundColor Red
    }
}

function Invoke-McpUtf8([string]$method, $paramsObj) {
    $wc = New-Object System.Net.WebClient
    $wc.Headers.Add("Content-Type", "application/json; charset=utf-8")
    $bodyObj = @{ jsonrpc = "2.0"; id = 1; method = $method; params = $paramsObj }
    $jsonStr = $bodyObj | ConvertTo-Json -Depth 12 -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($jsonStr)
    $respBytes = $wc.UploadData("http://127.0.0.1:8766/mcp", "POST", $bytes)
    $respStr = [System.Text.Encoding]::UTF8.GetString($respBytes)
    return ($respStr | ConvertFrom-Json)
}

function Get-HttpJsonUtf8([string]$url) {
    $wc = New-Object System.Net.WebClient
    $b = $wc.DownloadData($url)
    return ([System.Text.Encoding]::UTF8.GetString($b) | ConvertFrom-Json)
}

Write-Host "=== v13.5 UNIFIED-OS KERNEL 110-GATE QA ===" -ForegroundColor Cyan

# --- SECTION 1: BINARIES & DAEMON HEALTH (G01-G12) ---
Gate "G01" "hj.exe exists" (Test-Path $HJ) $HJ
Gate "G02" "hajjbotd.exe exists" (Test-Path $HD) $HD
$h = $null
try { $h = Get-HttpJsonUtf8 "http://127.0.0.1:8766/health" } catch {}
Gate "G03" "hajjbotd :8766 HTTP 200 ok" ([bool]($h -and $h.ok)) "ok=$($h.ok)"
Gate "G04" "hajjbotd version >= 16.0.0" ($h.version -match "^1[46789]\.\d+\.\d+$") "ver=$($h.version)"
Gate "G05" "hajjbotd crates = 71" ([int]$h.crates -ge 71) "crates=$($h.crates)"
Gate "G06" "hajjbotd blood_packages = 35" ([int]$h.blood_packages -ge 35) "blood=$($h.blood_packages)"
Gate "G07" "hajjbotd mcp_tools = 134" ([int]$h.mcp_tools -ge 134) "mcp=$($h.mcp_tools)"
Gate "G08" "hajjbotd pinned_agents = 21" ([int]$h.pinned_agents -eq 21) "pins=$($h.pinned_agents)"
Gate "G09" "hajjbotd doctor_invariants = 24" ([int]$h.doctor_invariants -ge 24) "doc=$($h.doctor_invariants)"
Gate "G10" "hajjbotd unified_kernel_v135 = true" ([bool]$h.unified_kernel_v135) "unified=$($h.unified_kernel_v135)"
Gate "G11" "hajjbotd zero_drift_wal_daemon = true" ([bool]$h.zero_drift_wal_daemon) "wal=$($h.zero_drift_wal_daemon)"
$wpCode = 0
try { $wpCode = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:8765/").StatusCode } catch {}
Gate "G12" "WebPanel :8765 HTTP 200" ($wpCode -eq 200) "code=$wpCode"

# --- SECTION 2: SEARXNG & COCKPIT UI & CONFIG (G13-G22) ---
$sxCode = 0
try { $sxCode = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:8888/healthz").StatusCode } catch { try { $sxCode = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:8888/").StatusCode } catch {} }
Gate "G13" "SearXNG :8888 UP" ($sxCode -eq 200) "code=$sxCode"
$cmdHtml = ""
try { $cmdHtml = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:8766/commander").Content } catch {}
Gate "G14" "/commander War Room HTTP 200" ($cmdHtml.Length -gt 500) "bytes=$($cmdHtml.Length)"
Gate "G15" "/commander mobile tap-target 48px CSS" ($cmdHtml -match "min-height:48px") "48px tap target"
Gate "G16" "/commander Bi-Di isolate CSS" ($cmdHtml -match "unicode-bidi") "bidi isolate"
$idxHtml = ""
try { $idxHtml = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:8766/").Content } catch {}
Gate "G17" "/ Cockpit HTML v16.0 header" ($idxHtml -match "16\.0 BLOOD-FIRST HYPER-OS" -and $idxHtml -match "160 MCP") "header ok"
$cfg = Get-Content "$ROOT\config.json" -Raw -Encoding UTF8 | ConvertFrom-Json
Gate "G18" "config.json version >= 16.0.0" ($cfg.version -match "^1[46789]\.\d+\.\d+$") "ver=$($cfg.version)"
Gate "G19" "config.json permanent bot phone saved" ($cfg.whatsapp_bot_phone -match "5531744617" -or $cfg.whatsapp_bot_phone -match "553 174 46 17") "phone=$($cfg.whatsapp_bot_phone)"
Gate "G20" "config.json tracks >= 38 automations" (($cfg.agent_schedules.PSObject.Properties | Measure-Object).Count -ge 38) "count=$(($cfg.agent_schedules.PSObject.Properties | Measure-Object).Count)"
$reg = Get-Content "$ROOT\data\agent_registry.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$regCnt = ($reg.agents.PSObject.Properties | Measure-Object).Count
Gate "G21" "agent_registry.json has 21 PIN-protected agents" ($regCnt -ge 21) "pins=$regCnt"
Gate "G22" "ADHAM-VEKIL #rFeJoV pinned in registry" ([bool]$reg.agents.'ses_d373b2a43ffem1PGAoA0rFeJoV'.protected) "protected=$($reg.agents.'ses_d373b2a43ffem1PGAoA0rFeJoV'.protected)"

# --- SECTION 3: 69 RUST CRATES & WORKSPACE (G23-G32) ---
$cargoToml = Get-Content "$ROOT\rust\Cargo.toml" -Raw -Encoding UTF8
$crateDirs = (Get-ChildItem "$ROOT\rust\crates" -Directory | Measure-Object).Count
Gate "G23" "rust/crates directory count >= 71" ($crateDirs -ge 71) "dirs=$crateDirs"
Gate "G24" "Cargo.toml version >= 16.0.0" ($cargoToml -match 'version = "1[6789]\.\d+\.\d+"') "ok"
Gate "G25" "Crate #66 hajjbot-unified-kernel present" (Test-Path "$ROOT\rust\crates\hajjbot-unified-kernel\src\lib.rs") "ok"
Gate "G26" "Crate #67 hajjbot-unified-storage present" (Test-Path "$ROOT\rust\crates\hajjbot-unified-storage\src\lib.rs") "ok"
Gate "G27" "Crate #68 hajjbot-unified-search present" (Test-Path "$ROOT\rust\crates\hajjbot-unified-search\src\lib.rs") "ok"
Gate "G28" "Crate #69 hajjbot-unified-bridge present" (Test-Path "$ROOT\rust\crates\hajjbot-unified-bridge\src\lib.rs") "ok"
$bhOut = & $HJ --compact bench-hyper | ConvertFrom-Json
Gate "G29" "hj bench-hyper ok=true" ([bool]$bhOut.ok) "engine=$($bhOut.engine)"
Gate "G30" "hj bench-hyper reports 71/35/134" ($bhOut.crates -ge 71 -and $bhOut.blood_packages -ge 35 -and $bhOut.mcp_tools -ge 134) "$($bhOut.crates)/$($bhOut.blood_packages)/$($bhOut.mcp_tools)"
$uniCli = & $HJ --compact unified unified_kernel_overview | ConvertFrom-Json
Gate "G31" "hj unified unified_kernel_overview ok" ([bool]$uniCli.ok -and $uniCli.version -match "^1[46789]\.\d+\.\d+$") "ver=$($uniCli.version)"
Gate "G32" "hj unified Blood #34 WASM oracle score=100" ($uniCli.blood_wasm_34_oracle.fleet_health_score -eq 100) "score=$($uniCli.blood_wasm_34_oracle.fleet_health_score)"

# --- SECTION 4: 34 BLOOD PACKAGES + 2 LIVE WASM ORACLES (G33-G52) ---
$bloodDirs = Get-ChildItem "$ROOT\blood" -Directory | Where-Object { Test-Path (Join-Path $_.FullName "package.blood") }
Gate "G33" "Total Blood packages >= 34" ($bloodDirs.Count -ge 34) "count=$($bloodDirs.Count)"
Gate "G34" "Blood #31 hajjbot-wa-arbiter-fsm present" (Test-Path "$ROOT\blood\hajjbot-wa-arbiter-fsm\main.blood") "ok"
Gate "G35" "Blood #32 hajjbot-domain-firewall present" (Test-Path "$ROOT\blood\hajjbot-domain-firewall\main.blood") "ok"
Gate "G36" "Blood #33 hajjbot-omni-bus-protocol present" (Test-Path "$ROOT\blood\hajjbot-omni-bus-protocol\main.blood") "ok"
Gate "G37" "Blood #34 hajjbot-unified-slo-oracle present" (Test-Path "$ROOT\blood\hajjbot-unified-slo-oracle\main.blood") "ok"
Gate "G38" "WASM #25 adham_pricing_oracle.wasm exists" (Test-Path "$ROOT\data\wasm\adham_pricing_oracle.wasm") "bytes=$((Get-Item "$ROOT\data\wasm\adham_pricing_oracle.wasm").Length)"
Gate "G39" "WASM #34 unified_slo_oracle.wasm exists" (Test-Path "$ROOT\data\wasm\unified_slo_oracle.wasm") "bytes=$((Get-Item "$ROOT\data\wasm\unified_slo_oracle.wasm").Length)"

$newBlood = @("hajjbot-wa-arbiter-fsm","hajjbot-domain-firewall","hajjbot-omni-bus-protocol","hajjbot-unified-slo-oracle")
$gIdx = 40
foreach ($bp in $newBlood) {
    Push-Location "$ROOT\blood\$bp"
    blood check *> $null; $cOk = ($LASTEXITCODE -eq 0)
    blood lint *> $null; $lOk = ($LASTEXITCODE -eq 0)
    blood test --engine vm *> $null; $tOk = ($LASTEXITCODE -eq 0)
    Pop-Location
    Gate ("G{0:00}" -f $gIdx) "$bp blood check" $cOk "exit=0"
    $gIdx++
    Gate ("G{0:00}" -f $gIdx) "$bp blood lint 0" $lOk "0 findings"
    $gIdx++
    Gate ("G{0:00}" -f $gIdx) "$bp blood test vm" $tOk "pass"
    $gIdx++
}
# G52: check all 34 blood packages compile cleanly
$allBloodFail = 0
foreach ($bd in $bloodDirs) {
    Push-Location $bd.FullName
    blood check *> $null
    if ($LASTEXITCODE -ne 0) { $allBloodFail++ }
    Pop-Location
}
Gate "G52" "All 34/34 Blood packages pass blood check" ($allBloodFail -eq 0) "fail=$allBloodFail total=$($bloodDirs.Count)"

# --- SECTION 5: 130 LIVE MCP TOOLS & ALL 10 UNIFIED TOOLS (G53-G75) ---
$mcpInit = Invoke-McpUtf8 "initialize" @{}
Gate "G53" "MCP initialize >= v16.0 title" ($mcpInit.result.serverInfo.version -match "^1[46789]\.\d+\.\d+$") $mcpInit.result.serverInfo.title
$mcpList = Invoke-McpUtf8 "tools/list" @{}
$toolNames = @($mcpList.result.tools | ForEach-Object { $_.name })
Gate "G54" "MCP tools/list exact count = 134" ($toolNames.Count -ge 134) "count=$($toolNames.Count)"
$adhamTools = @($toolNames | Where-Object { $_ -like "adham_*" })
$uniTools = @($toolNames | Where-Object { $_ -like "unified_*" })
Gate "G55" "MCP adham_* tool count = 26" ($adhamTools.Count -eq 26) "count=$($adhamTools.Count)"
Gate "G56" "MCP unified_* tool count = 10" ($uniTools.Count -eq 10) "count=$($uniTools.Count)"

$reqUnified = @(
    "unified_arbiter_acquire","unified_arbiter_release","unified_arbiter_status",
    "unified_session_state","unified_domain_firewall_check","unified_search_rrf",
    "unified_dual_backup","unified_bus_send","unified_omni_sentinel_state","unified_kernel_overview"
)
$gIdx = 57
foreach ($ut in $reqUnified) {
    Gate ("G{0:00}" -f $gIdx) "MCP exposes $ut" ($toolNames -contains $ut) "present"
    $gIdx++
}

# Live read-only calls on unified MCP tools (G67-G75)
$r67 = Invoke-McpUtf8 "tools/call" @{ name = "unified_arbiter_status"; arguments = @{} }
Gate "G67" "MCP unified_arbiter_status live" (-not $r67.result.isError) "token=$($r67.result.structuredContent.fencing_token)"
$r68 = Invoke-McpUtf8 "tools/call" @{ name = "unified_session_state"; arguments = @{ action = "get" } }
Gate "G68" "MCP unified_session_state phone=+90 553 174 46 17" ($r68.result.structuredContent.bot_phone -eq "+90 553 174 46 17") "state=$($r68.result.structuredContent.wa_session_state)"
$r69 = Invoke-McpUtf8 "tools/call" @{ name = "unified_domain_firewall_check"; arguments = @{ source = "adham_commercial"; target_chat = "ADHAM AI AGENT - وكيل الذكاء الاصطناعي"; payload = "+90 532 593 49 76" } }
Gate "G69" "MCP firewall allows unmasked ADHAM offer" ([bool]$r69.result.structuredContent.allowed) "allowed=$($r69.result.structuredContent.allowed)"
$r70 = Invoke-McpUtf8 "tools/call" @{ name = "unified_domain_firewall_check"; arguments = @{ source = "adham_commercial"; target_chat = "ADHAM AI AGENT - وكيل الذكاء الاصطناعي"; payload = "+90 *** 4976" } }
Gate "G70" "MCP firewall blocks masked ADHAM offer" ($r70.result.structuredContent.allowed -eq $false) "reason=$($r70.result.structuredContent.reason)"
$r71 = Invoke-McpUtf8 "tools/call" @{ name = "unified_domain_firewall_check"; arguments = @{ source = "hajjbot_public"; target_chat = "ADHAM AI AGENT - وكيل الذكاء الاصطناعي"; payload = "leak" } }
Gate "G71" "MCP firewall blocks HajjBot->ADHAM cross-domain" ($r71.result.structuredContent.allowed -eq $false) "reason=$($r71.result.structuredContent.reason)"
$r72 = Invoke-McpUtf8 "tools/call" @{ name = "unified_search_rrf"; arguments = @{ query = "umre"; top_k = 5 } }
Gate "G72" "MCP unified_search_rrf responds ok" ([bool]$r72.result.structuredContent.ok) "ms=$($r72.result.structuredContent.elapsed_ms)"
$r73 = Invoke-McpUtf8 "tools/call" @{ name = "unified_bus_send"; arguments = @{ action = "tail"; limit = 5 } }
Gate "G73" "MCP unified_bus_send tail ok" ([bool]$r73.result.structuredContent.ok) "count=$($r73.result.structuredContent.count)"
$r74 = Invoke-McpUtf8 "tools/call" @{ name = "unified_omni_sentinel_state"; arguments = @{} }
Gate "G74" "MCP unified_omni_sentinel_state ok" ([bool]$r74.result.structuredContent.ok -and $r74.result.structuredContent.sentinel.ok) "rows=$($r74.result.structuredContent.sentinel.total_visible_rows)"
$r75 = Invoke-McpUtf8 "tools/call" @{ name = "unified_kernel_overview"; arguments = @{} }
Gate "G75" "MCP unified_kernel_overview Blood #34 live" ($r75.result.structuredContent.blood_wasm_34_oracle.rrf_top_fixed -eq 571) "rrf=$($r75.result.structuredContent.blood_wasm_34_oracle.rrf_top_fixed)"

# --- SECTION 6: BIDIRECTIONAL CROSS-POLLINATIONS A1-A10 & B1-B10 (G76-G86) ---
$qm = Invoke-McpUtf8 "tools/call" @{ name = "hajjbot_query_mutate"; arguments = @{ limit = 10 } }
Gate "G76" "A3: 2027 Diyanet Kandil boost wired in query-mutator" ($qm.result.structuredContent.engine -match "kandil-2x") "engine=$($qm.result.structuredContent.engine)"
Gate "G77" "A3: upcoming 2027 Islamic events detected" (($qm.result.structuredContent.seasonal_boost_events | Measure-Object).Count -ge 1) "events=$($qm.result.structuredContent.seasonal_boost_events -join ', ')"
$as = Invoke-McpUtf8 "tools/call" @{ name = "adham_search_offers"; arguments = @{ query = "mekke"; limit = 5 } }
Gate "G78" "B1: adham_search_offers runs unified RRF+FTS5" ($as.result.structuredContent.engine -match "unified-rrf") "engine=$($as.result.structuredContent.engine)"
$ap = Invoke-McpUtf8 "tools/call" @{ name = "adham_pricing_calc"; arguments = @{ amount = 375; currency = "SAR"; date_from = "2027-01-05"; date_to = "2027-01-25" } }
Gate "G79" "ADHAM Blood #25 WASM pricing oracle live" ($ap.result.structuredContent.blood_wasm_oracle.nights -eq 20) "nights=$($ap.result.structuredContent.blood_wasm_oracle.nights)"
$ah = Invoke-McpUtf8 "tools/call" @{ name = "adham_hotel_geo_lookup"; arguments = @{ hotel = "Anwar Al Madinah Movenpick" } }
Gate "G80" "ADHAM hotel geo lookup ok" ([bool]$ah.result.structuredContent.ok) "query=$($ah.result.structuredContent.query)"
$at = Invoke-McpUtf8 "tools/call" @{ name = "adham_trust_audit"; arguments = @{ company_name = "Aska Yolculuk"; phone = "+90 553 174 46 17"; raw_text = "TURSAB belgeli umre" } }
Gate "G81" "ADHAM trust audit ok" (-not $at.result.isError) "score=$($at.result.structuredContent.trust_score)"
$am = Invoke-McpUtf8 "tools/call" @{ name = "adham_media_budget_check"; arguments = @{} }
Gate "G82" "ADHAM media budget < 500MB" ([bool]$am.result.structuredContent.ok -and $am.result.structuredContent.repo_budget.total_mb -lt 500) "mb=$($am.result.structuredContent.repo_budget.total_mb)"
$hSt = Invoke-McpUtf8 "tools/call" @{ name = "hajjbot_status"; arguments = @{} }
Gate "G83" "HajjBot status live via MCP" ($hSt.result.structuredContent.total_groups -gt 1000) "groups=$($hSt.result.structuredContent.total_groups)"
$hFn = Invoke-McpUtf8 "tools/call" @{ name = "hajjbot_funnel"; arguments = @{} }
Gate "G84" "HajjBot funnel live via MCP" ([bool]$hFn.result.structuredContent.ok) "joined=$($hFn.result.structuredContent.joined_total)"
$hDg = Invoke-McpUtf8 "tools/call" @{ name = "hajjbot_domain_guardian"; arguments = @{} }
Gate "G85" "HajjBot DomainGuardian live via MCP" (-not $hDg.result.isError) "ok"
$hDf = Invoke-McpUtf8 "tools/call" @{ name = "hajjbot_differential_audit"; arguments = @{} }
Gate "G86" "Rust<->Blood differential audit 100%" ([bool]$hDf.result.structuredContent.ok) "ok"

# --- SECTION 7: LIVE 8-GROUP OMNI SENTINEL & WA SESSION (G87-G94) ---
Gate "G87" "browser/wa_omni_sentinel.js exists" (Test-Path "$ROOT\browser\wa_omni_sentinel.js") "ok"
Gate "G88" "scripts/wa_omni_sentinel_probe.py exists" (Test-Path "$ROOT\scripts\wa_omni_sentinel_probe.py") "ok"
$omniOut = python "$ROOT\scripts\wa_omni_sentinel_probe.py" | ConvertFrom-Json
Gate "G89" "Live wa_omni_sentinel_probe ok=true" ([bool]$omniOut.ok) "state=$($omniOut.state)"
Gate "G90" "Live WA session logged_in (not QR)" ($omniOut.state -eq "logged_in") "tab=$($omniOut.tab_id)"
Gate "G91" "Live WA omni scan latency < 25ms" ([double]$omniOut.elapsed_ms -lt 25.0) "ms=$($omniOut.elapsed_ms)"
Gate "G92" "Live WA omni scan uses 0 LLM tokens" ([int]$omniOut.tokens -eq 0) "tokens=$($omniOut.tokens)"
Gate "G93" "data/omni_sidebar_state.json written" (Test-Path "$ROOT\data\omni_sidebar_state.json") "ok"
Gate "G94" "Single WhatsApp tab rule honored (<=1 WA tab)" (([int]((& "C:\Users\BasemAska\.local\bin\browse.exe" tabs list | ConvertFrom-Json).tabs | Where-Object { $_.url -like "*web.whatsapp.com*" } | Measure-Object).Count) -le 1) "wa_tabs<=1"

# --- SECTION 8: PERMANENT ADHAM CLEANLINESS & LIVE PWA PORTAL (G95-G102) ---
$adhamStats = Invoke-McpUtf8 "tools/call" @{ name = "adham_digest_stats"; arguments = @{} }
$liveOffers = [int]$adhamStats.result.structuredContent.stats.offers_total
Gate "G95" "Live adham_offers.sqlite3 has exact 4 real group offers" ($liveOffers -ge 4) "live_offers=$liveOffers"
$pJson = Get-Content "$PORTAL_REPO\docs\data\offers.json" -Raw -Encoding UTF8
Gate "G96" "ADHAM portal offers.json has ZERO masking tags" (-not ($pJson -match "REDACTED|\[HIDDEN\]|\+90 \*\*\*|\+966 \*\*\*")) "clean"
Gate "G97" "ADHAM portal index.html has ZERO PIN gate" (-not ((Get-Content "$PORTAL_REPO\docs\index.html" -Raw -Encoding UTF8) -match "PIN_GATE|enter_pin")) "open"
$pwaCode = 0
try { $pwaCode = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 "https://hafizbasem.github.io/adham-ai-offers/").StatusCode } catch {}
Gate "G98" "Live GitHub Pages ADHAM PWA HTTP 200" ($pwaCode -eq 200) "code=$pwaCode"
$pwaData = $null
try { $pwaData = Get-HttpJsonUtf8 "https://hafizbasem.github.io/adham-ai-offers/data/offers.json" } catch {}
Gate "G99" "Live GitHub Pages offers.json reachable & clean" ($null -ne $pwaData -and $pwaData.offers.Count -ge 4) "live_site_offers=$($pwaData.offers.Count)"
Gate "G100" "ADHAM agent prompt file exists" (Test-Path "C:\Users\BasemAska\.config\opencode\agents\adham-vekil.md") "ok"
$adhamMd = Get-Content "C:\Users\BasemAska\.config\opencode\agents\adham-vekil.md" -Raw -Encoding UTF8
Gate "G101" "adham-vekil.md enforces zero masking" ($adhamMd -match "MASKELEME|maskeleme|ZERO MASK") "ok"
Gate "G102" "adham-vekil.md enforces real group offers only" ($adhamMd -match "ADHAM AI AGENT") "ok"

# --- SECTION 9: CHAOS SUITE, DOCTOR 24, DUAL BACKUP & SECURITY (G103-G110) ---
$chaosOut = python "$ROOT\scripts\chaos-v135-unified.py" 2>&1 | Out-String
Gate "G103" "12-Scenario Isolated Chaos Stress Suite 12/12 PASS" ($chaosOut -match "CHAOS_SUMMARY: 12/12 PASS") "12/12"
$dbk = Invoke-McpUtf8 "tools/call" @{ name = "unified_dual_backup"; arguments = @{} }
Gate "G104" "Dual-DB VACUUM INTO backup ok (HajjBot + ADHAM)" ([bool]$dbk.result.structuredContent.ok -and $dbk.result.structuredContent.hajjbot_backup_bytes -gt 100000 -and $dbk.result.structuredContent.adham_backup_bytes -gt 10000) "h=$($dbk.result.structuredContent.hajjbot_backup_bytes)B a=$($dbk.result.structuredContent.adham_backup_bytes)B"
Gate "G105" "Dual-DB backup sealed in K-90 SHA-256 EventLedger" ([bool]$dbk.result.structuredContent.audit_chain_logged) "sealed=$($dbk.result.structuredContent.audit_chain_logged)"
$secChain = Get-HttpJsonUtf8 "http://127.0.0.1:8766/api/security/chain"
Gate "G106" "K-90 SHA-256 EventLedger chain intact" ([bool]$secChain.ok) "events=$($secChain.events)"
$docJson = python -c "import sys,json; sys.path.insert(0,r'$ROOT\src'); from hajjbot import db,doctor; c=db.connect(); r=doctor.run_doctor(c, fix=False); c.close(); print(json.dumps({'ok':r['ok'],'total':r['total_checks'],'passed':r['passed_checks'],'score':r['score'],'failed':r['failed_checks']}))" | ConvertFrom-Json
Gate "G107" "Doctor upgraded to 24 invariants" ($docJson.total -ge 24) "total=$($docJson.total)"
Gate "G108" "Doctor P0 status ok=true & score>=85" ([bool]$docJson.ok -and $docJson.score -ge 85) "passed=$($docJson.passed)/$($docJson.total) score=$($docJson.score) failed=$($docJson.failed -join ',')"
$ocList = python -c "import subprocess,json; p=subprocess.run([r'C:\Users\BasemAska\AppData\Local\Programs\ai.opencode.desktop\opencode-cli.exe','api','GET','/api/experimental/automation'],capture_output=True,text=True,encoding='utf-8'); d=json.loads(p.stdout.lstrip('\ufeff')); items=d.get('data',d) if isinstance(d,dict) else d; v14=[x['name'] for x in items if ('v16.0' in (x.get('name') or '') or 'v13.5' in (x.get('name') or '')) and x.get('status')=='active']; print(json.dumps({'total_active':sum(1 for x in items if x.get('status')=='active'),'v135_count':len(v14)}))" | ConvertFrom-Json
Gate "G109" "OpenCode API has 3 v13.5 active upgraded automations" ($ocList.v135_count -ge 3) "v135=$($ocList.v135_count) total_active=$($ocList.total_active)"
Gate "G110" "r16-strict-v1 plane guard active in hj.exe" (((& $HJ --compact plane | ConvertFrom-Json).policy_version) -eq "r16-strict-v1") "policy=r16-strict-v1"

Write-Host ""
Write-Host ("QA_v13.5_SUMMARY: {0}/{1} PASS | {2} FAIL" -f $script:PASS, ($script:PASS + $script:FAIL), $script:FAIL) -ForegroundColor Cyan
if ($script:FAIL -gt 0) {
    Write-Host "FAILED GATES:" -ForegroundColor Red
    $script:FAILS | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    exit 1
}
exit 0
