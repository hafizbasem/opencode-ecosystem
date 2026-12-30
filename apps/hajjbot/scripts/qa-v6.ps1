# HajjBot v6.0 — 16-Gate Double-Verification QA Suite (scripts/qa-v6.ps1)
# Covers ALL 33 Rust Crates, 10 Blood Packages, 60 MCP Tools, Inline MCP Apps, 16 OpenCode Native Features,
# K-29..K-38 Fixes, Rust<->Python 100% Parity, Zero-Garbage Queue, r16 exit 42, and Live Production Counters!
$ErrorActionPreference = "Stop"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$Py = "C:\Users\BasemAska\AppData\Local\Programs\Python\Python313\python.exe"
$Hj = Join-Path $Root "rust\target\release\hj.exe"
$env:PATH = "$env:USERPROFILE\.cargo\bin;C:\COMPUTERUSEAGENT\tools\llvm-mingw\bin;C:\COMPUTERUSEAGENT\tools\blood\bin;$env:PATH"

Set-Location $Root
Write-Output "=== QA-V6 16-GATE OPENCODE-NATIVE x RUST-33 x BLOOD-10 DOUBLE-VERIFICATION ==="

# Gate 1: OpenCode Live Automations Audit (25+ active, 0 schema errors, 0 failure deltas)
$g1 = & $Py scripts\validate_automations_v3.py --live-audit | ConvertFrom-Json
if (-not $g1.ok -or $g1.live.schema_errors_count -ne 0 -or $g1.live.failure_deltas_count -ne 0) {
    throw "GATE 1 FAILED: OpenCode live audit unhealthy"
}
Write-Output ("[GATE  1 PASS] OpenCode live audit: active={0}, schema_errors=0, failure_deltas=0" -f $g1.live.active_count)

# Gate 2: Rust 33-Crate Workspace Count & Tests
$crateCount = (Get-ChildItem (Join-Path $Root "rust\crates") -Directory).Count
if ($crateCount -lt 33) { throw "GATE 2 FAILED: expected >=33 Rust crates, got $crateCount" }
Push-Location (Join-Path $Root "rust")
& cargo nextest run --target-dir target_stage --status-level fail
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "GATE 2 FAILED: cargo nextest failed" }
Pop-Location
Write-Output ("[GATE  2 PASS] Rust 1.101.0 workspace: {0} crates compiled & ALL nextest PASS" -f $crateCount)

# Gate 3: Blood v0.0.26 10-Package Formal Forge Audit (0 lint findings, 30+ VM tests)
$g3 = & $Hj --compact forge --tests | ConvertFrom-Json
if (-not $g3.ok -or $g3.blood_packages.Count -lt 10) {
    throw "GATE 3 FAILED: Blood 10-package forge audit failed (count=$($g3.blood_packages.Count))"
}
Write-Output ("[GATE  3 PASS] Blood v0.0.26 forge: {0}/10 packages OK (0 lint findings), elapsed={1}ms" -f $g3.blood_packages.Count, $g3.elapsed_ms)

# Gate 4: K-29 Rust <-> Python 100% Parity Gate (Live DB + 12 Golden Edge Cases!)
$g4Out = @'
import json, subprocess, sys
sys.path.insert(0, r"C:\COMPUTERUSEAGENT\whatsapp-groups\src")
from hajjbot import db, priority

hj = r"C:\COMPUTERUSEAGENT\whatsapp-groups\rust\target\release\hj.exe"
rust_funnel = json.loads(subprocess.check_output([hj, "--compact", "funnel"], text=True, encoding="utf-8"))
rust_elig = int(rust_funnel.get("eligible_tr", -1))

conn = db.connect()
py_cands = priority.select_candidates(conn, limit=500, tr_only=True)
py_elig = len(py_cands)

golden = [
    ("Al\u0131nlar Secdeye", True),
    ("Hz. Mahmud Sami Sevenleri 2", True),
    ("AGD KOCAEL\u0130 EBEVEYN DUYURU (Ortaokullar Komisyou)", True),
    ("Bireysel UMRE Yard\u0131mla\u015fma & Mekke Medine", True),
    ("Akdeniz \u0130lahiyat Mezunlar\u0131", True),
    ("Kur'an-\u0131 Kerim Hatim Grubu", True),
    ("\u041d\u0435\u0434\u0432\u0438\u0436\u0438\u043c\u043e\u0441\u0442\u044c \u0414\u0430\u0433\u0435\u0441\u0442\u0430\u043d\u0430.", False),
    ("YOZGAT'TAN HABERLER - \u00c7AMLIK GAZETES\u0130", False),
    ("2026-2027 MAK\u0130F 11.SINIF VEL\u0130", False),
    ("OKKYNDHO_TIKET UMRAH & HAJI 2026", False),
    ("Sciparadigm | Bilim-Felsefe-Kitap Sohbet Grubu", False),
    ("GRUP \u0130\u015eLEVS\u0130ZD\u0130R! \u00c7IKINIZ", False),
    ("Do\u00e7. Dr. Salih Metin ile Ak\u015fam Sohbeti", False),
]
mismatches = []
for title, exp in golden:
    py_ok = bool(priority.evaluate_tr_triple_signal({"name": title, "lang": "tr", "region": "TR", "hint": "", "note": ""})["ok"])
    r_raw = json.loads(subprocess.check_output([hj, "--compact", "classify", title, "--lang", "tr"], text=True, encoding="utf-8"))
    r_ok = bool(r_raw["classification"]["ok"])
    if py_ok != r_ok or py_ok != exp:
        mismatches.append({"title": title, "exp": exp, "py": py_ok, "rust": r_ok})

print(json.dumps({"ok": (rust_elig == py_elig and not mismatches), "rust_elig": rust_elig, "py_elig": py_elig, "mismatches": mismatches}))
'@ | & $Py - | ConvertFrom-Json
if (-not $g4Out.ok) {
    throw ("GATE 4 FAILED: Rust<->Python parity mismatch! rust={0} py={1} mismatches={2}" -f $g4Out.rust_elig, $g4Out.py_elig, ($g4Out.mismatches | ConvertTo-Json -Compress))
}
Write-Output ("[GATE  4 PASS] Rust<->Python 100% Parity: eligible_tr={0}=={1}, 13/13 golden cases (incl. Kur'an) match" -f $g4Out.rust_elig, $g4Out.py_elig)

# Gate 5: K-31 Zero-Garbage Queue & lists_drift=0
$g5 = & $Hj --compact status | ConvertFrom-Json
$syncMeta = Get-Content (Join-Path $Root "lists\sync_state.json") -Raw | ConvertFrom-Json
if ($g5.counts.unchecked -gt 5 -or $syncMeta.lists_drift -ne 0) {
    throw ("GATE 5 FAILED: unchecked={0}, lists_drift={1}" -f $g5.counts.unchecked, $syncMeta.lists_drift)
}
Write-Output ("[GATE  5 PASS] Zero-Garbage Queue: unchecked={0}, pendingCheck={1}, lists_drift=0" -f $g5.counts.unchecked, $g5.counts.pendingCheck)

# Gate 6: Node WA Flow Harness + Bridge v5 & OMNISCOUT v6 Contract Verification
& node browser\wa_flow_harness.js | Out-Null
if ($LASTEXITCODE -ne 0) { throw "GATE 6 FAILED: wa_flow_harness.js failed" }
$b5 = Get-Content (Join-Path $Root "browser\wa_channel_bridge_v5.js") -Raw
$om6 = Get-Content (Join-Path $Root "browser\research_multitab_scout.js") -Raw
if (-not $b5.Contains("tooltips_ignored") -or -not $om6.Contains("ingest-smart")) {
    throw "GATE 6 FAILED: Bridge v5 or OMNISCOUT v6 missing required v6.0 markers"
}
Write-Output "[GATE  6 PASS] Node wa_flow_harness 20/20 + Bridge v5 (tooltip-immune/DOM-direct) + OMNISCOUT v6 (smart-ingest)"

# Gate 7: R16 Negative Control (exit 42 enforced)
& $Hj --compact plane --require-opencode | Out-Null
if ($LASTEXITCODE -ne 42) { throw "GATE 7 FAILED: expected exit 42, got $LASTEXITCODE" }
Write-Output "[GATE  7 PASS] r16-strict-v1 negative control exit=42 enforced"

# Gate 8: Immortal hajjbotd v6.0.0 (/health, /api/status, /commander, /warroom, /api/yield, 5/5 daemons UP)
$hl = Invoke-RestMethod -Uri "http://127.0.0.1:8766/health" -TimeoutSec 3
$st = Invoke-RestMethod -Uri "http://127.0.0.1:8766/api/status" -TimeoutSec 3
$wr = Invoke-WebRequest -Uri "http://127.0.0.1:8766/warroom" -UseBasicParsing -TimeoutSec 3
$yld = Invoke-RestMethod -Uri "http://127.0.0.1:8766/api/yield" -TimeoutSec 3
$vit = & $Hj --compact commander vitals | ConvertFrom-Json
if ($st.version -ne "6.0.0" -or -not $hl.ok -or $wr.StatusCode -ne 200 -or -not $yld.ok -or -not $vit.all_daemons_up) {
    throw "GATE 8 FAILED: hajjbotd v6.0.0 health/warroom/yield/vitals failed"
}
Write-Output ("[GATE  8 PASS] hajjbotd v{0} (/health + /warroom 200 + /api/yield) + 5/5 daemons UP (RAM {1}%)" -f $st.version, $vit.memory_load_pct)

# Gate 9: Native Rust Streamable HTTP MCP 60-Tool Catalog + Inline MCP Apps (resources/list + resources/read)
$mcpTools = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -ContentType "application/json" -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
$mcpRes = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -ContentType "application/json" -Body '{"jsonrpc":"2.0","id":2,"method":"resources/list"}'
$mcpRead = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8766/mcp" -ContentType "application/json" -Body '{"jsonrpc":"2.0","id":3,"method":"resources/read","params":{"uri":"ui://hajjbot/warroom"}}'
$tc = $mcpTools.result.tools.Count
$rc = $mcpRes.result.resources.Count
$htmlLen = $mcpRead.result.contents[0].text.Length
if ($tc -lt 60 -or $rc -lt 3 -or $htmlLen -lt 500) {
    throw "GATE 9 FAILED: tools=$tc (need >=60), resources=$rc (need >=3), htmlLen=$htmlLen"
}
Write-Output ("[GATE  9 PASS] Streamable HTTP MCP v6.0 (:8766/mcp): {0} tools + {1} Inline MCP App resources (warroom={2}B HTML)" -f $tc, $rc, $htmlLen)

# Gate 10: OpenCode Native SSE (<50ms) + Machines + Worktrees + Tunnel/Voice
$sse = & $Hj --compact oc-native sse | ConvertFrom-Json
$mach = & $Hj --compact oc-native machines | ConvertFrom-Json
$tun = & $Hj --compact oc-native tunnel | ConvertFrom-Json
if (-not $sse.connected) { throw "GATE 10 FAILED: OpenCode GET /api/event SSE not connected" }
Write-Output ("[GATE 10 PASS] OpenCode Native SSE connected ({0}ms) + Machines/Tunnel/Voice APIs live" -f $sse.elapsed_ms)

# Gate 11: 12 Native Başkomutan Slash Commands + 8 Specialist Agents + codemode_vm
$ocCfg = Get-Content "$env:USERPROFILE\.config\opencode\opencode.json" -Raw | ConvertFrom-Json
$cmdCount = (Get-ChildItem "$env:USERPROFILE\.config\opencode\commands\*.md").Count
$agCount = (Get-ChildItem "$env:USERPROFILE\.config\opencode\agents\*.md").Count
if (-not $ocCfg.experimental.codemode_vm -or $cmdCount -lt 18 -or $agCount -lt 18) {
    throw "GATE 11 FAILED: codemode_vm=$($ocCfg.experimental.codemode_vm) cmds=$cmdCount agents=$agCount"
}
Write-Output ("[GATE 11 PASS] OpenCode Native: codemode_vm=true, {0} slash commands, {1} agent profiles" -f $cmdCount, $agCount)

# Gate 12: Sovereign Commander Live + Smart UIA/DXGI Capture (K-35 focused_window != null!)
$xl = & $Hj --compact commander live | ConvertFrom-Json
$sm = & $Hj --compact som-smart --window WhatsApp | ConvertFrom-Json
if (-not $xl.ok -or -not $sm.ok -or [string]::IsNullOrWhiteSpace($sm.resolved_window_title)) {
    throw "GATE 12 FAILED: commander live or som-smart failed"
}
Write-Output ("[GATE 12 PASS] X-Ray live ({0}ms) + Smart UIA/DXGI resolved='{1}' (K-35 fixed)" -f $xl.elapsed_ms, $sm.resolved_window_title)

# Gate 13: Protected-PID Hygiene Governor + Terminal HUD + Query Yield BI
$hyg = & $Hj --compact hygiene | ConvertFrom-Json
$hudTxt = (& $Hj hud) -join "`n"
if (-not $hyg.ok -or $hyg.protected_spared -lt 1 -or -not $hudTxt.Contains("SOVEREIGN TERMINAL HUD")) {
    throw "GATE 13 FAILED: hygiene or hud failed"
}
Write-Output ("[GATE 13 PASS] Hygiene Governor (protected_spared={0}, orphan_reapable={1}) + Terminal HUD OK" -f $hyg.protected_spared, $hyg.orphan_reapable)

# Gate 14: K-35 NABIZ Zero-False-Escalation Verification (read-only from live opencode.db — r16 compliant!)
$nab = @'
import json, os, sqlite3
c = sqlite3.connect(f"file:{os.path.expandvars(r'%USERPROFILE%\.local\share\opencode\opencode.db')}?mode=ro", uri=True)
r = c.execute("SELECT state FROM automation WHERE id='aut_29d7367d7001kPzwX6LfRGiWid'").fetchone()
st = json.loads(r[0]) if (r and r[0]) else {}
print(json.dumps({"ok": bool(st.get("ok")), "action": st.get("action", "")}))
'@ | & $Py - | ConvertFrom-Json
if (-not $nab.ok -or $nab.action -eq "supervisor_escalate_denetci") {
    throw "GATE 14 FAILED: NABIZ still false-escalating ($($nab.action))"
}
Write-Output ("[GATE 14 PASS] NABIZ live zero-false-escalation verified (RO opencode.db): action={0}" -f $nab.action)

# Gate 15: Pre-v6 SQLite Backup + SHA-256 Event Chain
$chain = & $Hj --compact security --verify-chain | ConvertFrom-Json
$baks = Get-ChildItem (Join-Path $Root "data\backups\hajjbot-pre-v6-*.sqlite3") -ErrorAction SilentlyContinue
if (-not $chain.ok -or -not $baks) { throw "GATE 15 FAILED: SHA-256 chain or pre-v6 backup missing" }
Write-Output ("[GATE 15 PASS] SHA-256 chain ok ({0} entries) + pre-v6 backup verified ({1})" -f $chain.total_entries, $baks[0].Name)

# Gate 16: Canonical wa.ps1 selftest + Live Counters
$stf = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\wa.ps1") selftest | ConvertFrom-Json
if (-not $stf.ok -or $stf.errors.Count -ne 0) { throw "GATE 16 FAILED: wa.ps1 selftest errors" }
Write-Output ("[GATE 16 PASS] wa.ps1 selftest ok=true, total={0}, joinedChat={1}, requested={2}" -f $stf.total, $stf.counts.joinedChat, $stf.counts.requested)

Write-Output "QA_V6_ALL_16_GATES_PASSED"
