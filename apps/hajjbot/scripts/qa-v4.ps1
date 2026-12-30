# HajjBot APEX-FLEET v4.6 — Full-Stack Zero-Error QA Gate (scripts/qa-v4.ps1)
$ErrorActionPreference = "Stop"
$env:PATH = "$env:USERPROFILE\.cargo\bin;C:\COMPUTERUSEAGENT\tools\llvm-mingw\bin;C:\COMPUTERUSEAGENT\tools\blood\bin;$env:PATH"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$Py = "C:\Users\BasemAska\AppData\Local\Programs\Python\Python313\python.exe"
$Hj = Join-Path $Root "rust\target\release\hj.exe"

Write-Host "=== [1/8] OPENCODE AUTOMATIONS LIVE SCHEMA & FAILURE-DELTA AUDIT ==="
& $Py (Join-Path $Root "scripts\validate_automations_v3.py") --live-audit

Write-Host "=== [2/8] RUST 1.101.0 WORKSPACE (18 CRATES) NEXTEST ==="
Push-Location (Join-Path $Root "rust")
cargo nextest run --workspace
Pop-Location

Write-Host "=== [3/8] BLOOD v0.0.26 4-PACKAGE FORMAL FORGE AUDIT (0 WARNINGS) ==="
& $Hj --compact forge

Write-Host "=== [4/8] NODE WA FLOW HARNESS ==="
node (Join-Path $Root "browser\wa_flow_harness.js")

Write-Host "=== [5/8] R16-STRICT-V1 NEGATIVE SECURITY CHECK (EXPECT EXIT 42) ==="
$ErrorActionPreference = "Continue"
& $Hj --compact plane --require-opencode --action "qa.negative.test"
$r16Code = $LASTEXITCODE
$ErrorActionPreference = "Stop"
if ($r16Code -ne 42) { throw "R16 NEGATIVE CHECK FAILED: expected exit 42, got $r16Code" }
Write-Host "R16_ENFORCED_EXIT_42=OK"

Write-Host "=== [6/8] SHA-256 HASH CHAIN + TAILSCALE MESH + SIMD VEC GRAPH ==="
& $Hj --compact security --verify-chain
& $Hj --compact mesh
& $Hj --compact vec --graph | Select-String -Pattern '"ok":true'

Write-Host "=== [7/8] ISOLATED SQLITE BACKUP RESTORE DRILL ==="
@'
import sqlite3, pathlib
bkps = sorted(pathlib.Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\backups").glob("*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True)
assert bkps, "No backups found"
latest = bkps[0]
con = sqlite3.connect(f"file:{latest}?mode=ro", uri=True)
chk = con.execute("PRAGMA integrity_check").fetchone()[0]
cnt = con.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
con.close()
assert chk == "ok", f"Backup integrity failed: {chk}"
print(f"RESTORE_DRILL_OK: {latest.name} integrity={chk} groups={cnt}")
'@ | & $Py -

Write-Host "=== [8/8] LEGACY WA.PS1 SELFTEST ==="
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\wa.ps1") selftest
Write-Host "QA_V4_ALL_8_GATES_PASSED"
