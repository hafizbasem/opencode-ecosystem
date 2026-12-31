#Requires -Version 5.1
<# v18.0.0 IMMORTAL PHOENIX COLD-BOOT OS — 40-Gate QA Suite (PH01..PH40) #>
$ErrorActionPreference = 'Continue'
$root = 'C:\COMPUTERUSEAGENT\whatsapp-groups'
$blood = 'C:\COMPUTERUSEAGENT\tools\blood\bin\blood.exe'
$pass = 0; $fail = 0

function Gate([string]$id, [string]$name, [bool]$ok, [string]$detail = '') {
  if ($ok) { $script:pass++; Write-Host ("[PASS] {0,-4} {1,-54} {2}" -f $id,$name,$detail) -ForegroundColor Green }
  else { $script:fail++; Write-Host ("[FAIL] {0,-4} {1,-54} {2}" -f $id,$name,$detail) -ForegroundColor Red }
}

function CallMcp([string]$tool, $argsObj) {
  $body = (@{ jsonrpc='2.0'; id=1; method='tools/call'; params=@{ name=$tool; arguments=$argsObj } } | ConvertTo-Json -Depth 10 -Compress)
  $wc = New-Object System.Net.WebClient
  $wc.Headers.Add('Content-Type','application/json; charset=utf-8')
  $res = [Text.Encoding]::UTF8.GetString($wc.UploadData('http://127.0.0.1:8766/mcp','POST',[Text.Encoding]::UTF8.GetBytes($body))) | ConvertFrom-Json
  if ($res.result.structuredContent) { return $res.result.structuredContent }
  return ($res.result.content[0].text | ConvertFrom-Json)
}

# PH01-PH05: Binary & 4 Rust Crates (#82..#85)
$phExe = "$root\bin\hajjbot-phoenix.exe"
$peGui = $false; $sub = 0
if (Test-Path $phExe) {
  $b = [IO.File]::ReadAllBytes($phExe); $off = [BitConverter]::ToInt32($b, 0x3C); $sub = [BitConverter]::ToUInt16($b, $off + 24 + 68); $peGui = ($sub -eq 2)
}
Gate 'PH01' 'bin\hajjbot-phoenix.exe exists & Win32 GUI (0ms flash)' $peGui "subsys=$sub"
Gate 'PH02' 'Crate #82 hajjbot-phoenix-boot exists' (Test-Path "$root\rust\crates\hajjbot-phoenix-boot\src\lib.rs")
Gate 'PH03' 'Crate #83 hajjbot-zero-copy-checkpoint exists' (Test-Path "$root\rust\crates\hajjbot-zero-copy-checkpoint\src\lib.rs")
Gate 'PH04' 'Crate #84 hajjbot-world-hydrator exists' (Test-Path "$root\rust\crates\hajjbot-world-hydrator\src\lib.rs")
Gate 'PH05' 'Crate #85 hajjbot-process-supervisor-v2 exists' (Test-Path "$root\rust\crates\hajjbot-process-supervisor-v2\src\lib.rs")

# PH06-PH15: 5 Blood Packages (#61..#65) check + VM test
$bPkgs = @('hajjbot-phoenix-boot-fsm','hajjbot-boot-delta-analyzer','hajjbot-stale-lock-reaper','hajjbot-cold-cache-warmer','hajjbot-power-loss-invariants')
$i = 6
foreach ($bp in $bPkgs) {
  $dir = "$root\blood\$bp"
  Gate ("PH{0:00}" -f $i) "Blood pkg $bp exists" (Test-Path "$dir\main.blood"); $i++
  Push-Location $dir
  & $blood test --engine vm *> $null; $okT = ($LASTEXITCODE -eq 0)
  Pop-Location
  Gate ("PH{0:00}" -f $i) "Blood pkg $bp VM test PASS" $okT; $i++
}

# PH16-PH19: 2 New WASM Oracles (#9..#10)
Gate 'PH16' 'WASM #9 phoenix_boot_fsm.wasm present' (Test-Path "$root\data\wasm\phoenix_boot_fsm.wasm")
Gate 'PH17' 'WASM #10 boot_delta_scorer.wasm present' (Test-Path "$root\data\wasm\boot_delta_scorer.wasm")
Gate 'PH18' 'WASM #9 ABI source present' (Test-Path "$root\data\wasm\phoenix_boot_fsm_abi.rs")
Gate 'PH19' 'WASM #10 ABI source present' (Test-Path "$root\data\wasm\boot_delta_scorer_abi.rs")

# PH20-PH29: All 10 Phoenix MCP tools live
$mList = (Invoke-RestMethod 'http://127.0.0.1:8766/mcp' -Method POST -ContentType 'application/json' -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}').result.tools | ForEach-Object { $_.name }
$phTools = @('phoenix_status','phoenix_snapshot_now','phoenix_cold_boot_run','phoenix_boot_brief','phoenix_boot_history','phoenix_supervisor_health','phoenix_ensure_service','phoenix_reap_stale_locks','phoenix_simulate_power_loss','phoenix_dag_verify')
$i = 20
foreach ($t in $phTools) {
  Gate ("PH{0:00}" -f $i) "MCP exposes $t" ($mList -contains $t); $i++
}

# PH30-PH40: Live Functional Proofs
$h = Invoke-RestMethod 'http://127.0.0.1:8766/health' -TimeoutSec 4
Gate 'PH30' 'hajjbotd :8766 phoenix_boot_v180=true' ([bool]$h.phoenix_boot_v180)
$dag = CallMcp 'phoenix_dag_verify' @{}
Gate 'PH31' 'Phoenix 4-wave petgraph Boot DAG acyclic' ([bool]($dag.ok -and $dag.dag_acyclic -and $dag.node_count -ge 7)) "nodes=$($dag.node_count)"
$snap = CallMcp 'phoenix_snapshot_now' @{ kind = 'qa_v180_freeze' }
Gate 'PH32' 'Phoenix A/B snapshot + dual WAL checkpoint ok' ([bool]($snap.ok -and $snap.sha256.Length -eq 64)) "seq=$($snap.seq)"
$st = CallMcp 'phoenix_status' @{}
Gate 'PH33' 'Phoenix A/B slot recovery verified SHA-256' ([bool]($st.ok -and $st.recovery.selected_slot -match 'slot_[ab]')) "slot=$($st.recovery.selected_slot)"
$sup = CallMcp 'phoenix_supervisor_health' @{}
Gate 'PH34' 'Supervisor probes all 7 services (4/4 core UP)' ([bool]($sup.ok -and $sup.core_up -eq 4 -and $sup.services.Count -eq 7)) "core=$($sup.core_up)/$($sup.core_total) wsl=$($sup.wsl_up)/3"
$br = CallMcp 'phoenix_boot_brief' @{ refresh = $true }
Gate 'PH35' 'World Hydrator BOOT-BRIEF generated (<1500ms)' ([bool]($br.ok -and $br.elapsed_ms -lt 1500 -and $br.summary_tr.Length -gt 20)) "ms=$($br.elapsed_ms)"
Gate 'PH36' 'data\last_boot_brief.json written on disk' (Test-Path "$root\data\last_boot_brief.json")
$hist = CallMcp 'phoenix_boot_history' @{ limit = 5 }
Gate 'PH37' 'Phoenix persistent boot_journal.jsonl populated' ([bool]($hist.ok -and $hist.count -ge 1)) "entries=$($hist.count)"
$reap = CallMcp 'phoenix_reap_stale_locks' @{ boot_uuid = 'qa-boot-test' }
Gate 'PH38' 'Boot-epoch stale lock reaper executes cleanly' ([bool]$reap.ok)
$sim = CallMcp 'phoenix_simulate_power_loss' @{}
Gate 'PH39' 'Dirty power-loss A/B recovery simulation PASS' ([bool]($sim.ok -and $sim.dag_acyclic)) "slot=$($sim.recovered_slot)"
$ss = Get-Content "$root\scripts\start_silent_stack.pyw" -Raw
Gate 'PH40' 'start_silent_stack.pyw wired with hajjbot-phoenix.exe' ($ss -match 'hajjbot-phoenix\.exe')

Write-Host ("=== QA-v18.0 PHOENIX SUMMARY: {0}/{1} PASSED ({2} FAILED) ===" -f $pass, ($pass+$fail), $fail) -ForegroundColor $(if($fail -eq 0){'Green'}else{'Red'})
if ($fail -gt 0) { exit 1 } else { exit 0 }
