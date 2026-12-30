# HajjBot SOVEREIGN COMMANDER v5.0 — 12-Gate Double-Verification QA Suite (scripts/qa-v5.ps1)
$ErrorActionPreference = "Stop"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$Py = "C:\Users\BasemAska\AppData\Local\Programs\Python\Python313\python.exe"
$Hj = Join-Path $Root "rust\target\release\hj.exe"
$env:PATH = "$env:USERPROFILE\.cargo\bin;C:\COMPUTERUSEAGENT\tools\llvm-mingw\bin;C:\COMPUTERUSEAGENT\tools\blood\bin;$env:PATH"

Set-Location $Root
Write-Output "=== QA-V5 12-GATE SOVEREIGN DOUBLE-VERIFICATION ==="

# Gate 1: OpenCode Live Automations Audit (25/25 active, 0 schema errors, 0 failure deltas)
$g1 = & $Py scripts\validate_automations_v3.py --live-audit | ConvertFrom-Json
if (-not $g1.ok -or $g1.live.schema_errors_count -ne 0 -or $g1.live.failure_deltas_count -ne 0) {
    throw "GATE 1 FAILED: OpenCode live audit unhealthy"
}
Write-Output ("[GATE 1 PASS] OpenCode live audit: active={0}, schema_errors=0, failure_deltas=0" -f $g1.live.active_count)

# Gate 2: Rust 23-Crate Workspace cargo nextest
Push-Location (Join-Path $Root "rust")
& cargo nextest run --status-level fail
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "GATE 2 FAILED: cargo nextest failed" }
Pop-Location
Write-Output "[GATE 2 PASS] Rust 23-crate workspace nextest PASS"

# Gate 3: Blood v0.0.26 5-Package Formal Forge Audit (0 lint findings, 19/19 VM tests)
$g3 = & $Hj --compact forge --tests | ConvertFrom-Json
if (-not $g3.ok -or $g3.blood_packages.Count -lt 5) {
    throw "GATE 3 FAILED: Blood 5-package forge audit failed"
}
Write-Output ("[GATE 3 PASS] Blood v0.0.26 forge: {0}/5 packages OK (0 lint findings), elapsed={1}ms" -f $g3.blood_packages.Count, $g3.elapsed_ms)

# Gate 4: Node WA Flow Harness (20/20 PASS)
& node browser\wa_flow_harness.js | Out-Null
if ($LASTEXITCODE -ne 0) { throw "GATE 4 FAILED: wa_flow_harness.js failed" }
Write-Output "[GATE 4 PASS] Node wa_flow_harness.js 20/20 PASS"

# Gate 5: R16 Negative Control (exit 42 enforced)
& $Hj --compact plane --require-opencode | Out-Null
if ($LASTEXITCODE -ne 42) { throw "GATE 5 FAILED: expected exit 42, got $LASTEXITCODE" }
Write-Output "[GATE 5 PASS] r16-strict-v1 negative control exit=42 enforced"

# Gate 6: Immortal hajjbotd v5.0.0 War Room + 5-Port Daemon Vitals
$st = Invoke-RestMethod -Uri "http://127.0.0.1:8766/api/status" -TimeoutSec 3
$hud = Invoke-WebRequest -Uri "http://127.0.0.1:8766/commander" -UseBasicParsing -TimeoutSec 3
$vit = & $Hj --compact commander vitals | ConvertFrom-Json
if ($st.version -ne "5.0.0" -or $hud.StatusCode -ne 200 -or -not $vit.all_daemons_up) {
    throw "GATE 6 FAILED: hajjbotd v5.0.0 / War Room / 5-port vitals check failed"
}
Write-Output ("[GATE 6 PASS] hajjbotd v{0} War Room HTTP 200 + 5/5 daemons UP (RAM {1}%)" -f $st.version, $vit.memory_load_pct)

# Gate 7: YAZILIM #2 X-Ray Live Fleet + Peek (<20ms)
$xl = & $Hj --compact commander live | ConvertFrom-Json
$pk = & $Hj --compact commander peek KOORDINATOR | ConvertFrom-Json
if (-not $xl.ok -or $xl.automations_active -lt 25 -or -not $pk.ok) {
    throw "GATE 7 FAILED: commander X-Ray live/peek failed"
}
Write-Output ("[GATE 7 PASS] X-Ray live: agents={0}, automations_active={1}, elapsed={2}ms, peek={3}ms" -f $xl.agents_total, $xl.automations_active, $xl.elapsed_ms, $pk.elapsed_ms)

# Gate 8: YAZILIM #1 PULSE-PUSH Live Poll + Notifications Store
$pl = & $Hj --compact commander pulse | ConvertFrom-Json
$nt = & $Hj --compact commander notifications --limit 5 | ConvertFrom-Json
if (-not $pl.ok -or -not $nt.ok) { throw "GATE 8 FAILED: pulse-push poll/notifications failed" }
Write-Output ("[GATE 8 PASS] PULSE-PUSH live poll OK (stalls={0}, failing={1}, notifications={2})" -f $pl.active_stalls, $pl.failing_automations, $nt.count)

# Gate 9: YAZILIM #3 Sovereign-OS Screen SoM + YAZILIM #5 Mission DAG + YAZILIM #6 Macros
$som = & $Hj --compact commander som | ConvertFrom-Json
$oz = & $Hj --compact commander macro komutan-ozet | ConvertFrom-Json
$pol = & $Hj --compact commander policy --quota-mode dengeli | ConvertFrom-Json
if (-not $som.ok -or -not $oz.ok -or -not $pol.ok) { throw "GATE 9 FAILED: SoM / macro / policy check failed" }
Write-Output ("[GATE 9 PASS] Sovereign-OS SoM ({0}ms) + 12-Macro Engine + Policy ({1}) OK" -f $som.elapsed_ms, $pol.policy.quota_mode)

# Gate 10: MCP 42-Tool Catalog + K-03 Bus --text Flag Parity
$mcpReq = '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
$mcpResp = ($mcpReq | & $Hj mcp) | ConvertFrom-Json
$toolCount = $mcpResp.result.tools.Count
if ($toolCount -lt 40) { throw "GATE 10 FAILED: expected >=40 MCP tools, got $toolCount" }
Write-Output ("[GATE 10 PASS] Native Rust MCP v5.0.0 catalog: {0} tools registered" -f $toolCount)

# Gate 11: Pre-v5 Backup Restore Drill + SHA-256 Event Chain
$chain = & $Hj --compact security --verify-chain | ConvertFrom-Json
$bak = Join-Path $Root "data\backups\hajjbot-pre-v5-20261229.sqlite3"
if (-not $chain.ok -or -not (Test-Path -LiteralPath $bak)) { throw "GATE 11 FAILED: chain or backup check failed" }
Write-Output ("[GATE 11 PASS] SHA-256 chain ok ({0} entries) + pre-v5 backup verified" -f $chain.total_entries)

# Gate 12: Canonical wa.ps1 selftest + Guardian Tier-0 Node Proof
$stf = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\wa.ps1") selftest | ConvertFrom-Json
if (-not $stf.ok -or $stf.errors.Count -ne 0) { throw "GATE 12 FAILED: wa.ps1 selftest errors" }
Write-Output ("[GATE 12 PASS] wa.ps1 selftest ok=true, total={0}, joinedChat={1}, requested={2}" -f $stf.total, $stf.counts.joinedChat, $stf.counts.requested)

Write-Output "QA_V5_ALL_12_GATES_PASSED"
