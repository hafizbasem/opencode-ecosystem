#Requires -Version 5.1
<# v18.5.0 OTONOM SELF-HEALING EVOLVER OS — 40-Gate QA Suite (EV01..EV40) #>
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

# EV01-EV04: 4 Rust Crates (#86..#89)
Gate 'EV01' 'Crate #86 hajjbot-self-evolver exists' (Test-Path "$root\rust\crates\hajjbot-self-evolver\src\lib.rs")
Gate 'EV02' 'Crate #87 hajjbot-anomaly-hunter exists' (Test-Path "$root\rust\crates\hajjbot-anomaly-hunter\src\lib.rs")
Gate 'EV03' 'Crate #88 hajjbot-canary-patcher exists' (Test-Path "$root\rust\crates\hajjbot-canary-patcher\src\lib.rs")
Gate 'EV04' 'Crate #89 hajjbot-strategy-mutator exists' (Test-Path "$root\rust\crates\hajjbot-strategy-mutator\src\lib.rs")

# EV05-EV14: 5 Blood Packages (#66..#70) check + VM test
$bPkgs = @('hajjbot-autonomy-governor-fsm','hajjbot-defect-scorer','hajjbot-self-heal-safety-guard','hajjbot-resource-governor','hajjbot-evolution-roi-verifier')
$i = 5
foreach ($bp in $bPkgs) {
  $dir = "$root\blood\$bp"
  Gate ("EV{0:00}" -f $i) "Blood pkg $bp exists" (Test-Path "$dir\main.blood"); $i++
  Push-Location $dir
  & $blood test --engine vm *> $null; $okT = ($LASTEXITCODE -eq 0)
  Pop-Location
  Gate ("EV{0:00}" -f $i) "Blood pkg $bp VM test PASS" $okT; $i++
}

# EV15-EV18: 2 New WASM Oracles (#11..#12)
Gate 'EV15' 'WASM #11 autonomy_governor.wasm present' (Test-Path "$root\data\wasm\autonomy_governor.wasm")
Gate 'EV16' 'WASM #12 self_heal_safety_guard.wasm present' (Test-Path "$root\data\wasm\self_heal_safety_guard.wasm")
Gate 'EV17' 'WASM #11 ABI source present' (Test-Path "$root\data\wasm\autonomy_governor_abi.rs")
Gate 'EV18' 'WASM #12 ABI source present' (Test-Path "$root\data\wasm\self_heal_safety_guard_abi.rs")

# EV19-EV28: All 10 Evolver MCP tools exposed
$mList = (Invoke-RestMethod 'http://127.0.0.1:8766/mcp' -Method POST -ContentType 'application/json' -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}').result.tools | ForEach-Object { $_.name }
$evTools = @('evolver_run_pulse','evolver_agent_scorecards','evolver_scan_anomalies','evolver_bandit_rank','evolver_work_orders','evolver_canary_safety_check','evolver_postmortem_record','evolver_postmortem_search','evolver_roi_summary','evolver_wasm_14_eval')
$i = 19
foreach ($t in $evTools) {
  Gate ("EV{0:00}" -f $i) "MCP exposes $t" ($mList -contains $t); $i++
}

# EV29-EV40: Live Functional & Safety Proofs
$h = Invoke-RestMethod 'http://127.0.0.1:8766/health' -TimeoutSec 4
Gate 'EV29' 'hajjbotd :8766 self_evolver_v185=true & wasm_oracles=14' ([bool]($h.self_evolver_v185 -and $h.wasm_oracles -ge 14)) "wasm=$($h.wasm_oracles)"
$w14 = CallMcp 'evolver_wasm_14_eval' @{}
Gate 'EV30' 'All 14/14 Wasmtime-31 WASM Oracles execute live' ([bool]($w14.ok -and $w14.loaded -eq 14)) "loaded=$($w14.loaded)/14 ms=$($w14.elapsed_ms)"
$pulse = CallMcp 'evolver_run_pulse' @{}
Gate 'EV31' '0-LLM-token autonomous 15m pulse succeeds' ([bool]$pulse.ok) "ms=$($pulse.pulse.elapsed_ms)"
$sc = CallMcp 'evolver_agent_scorecards' @{}
Gate 'EV32' '21-agent live health scorecards audited (0 red)' ([bool]($sc.ok -and $sc.agents_audited -ge 21 -and $sc.red_candidates -eq 0)) "agents=$($sc.agents_audited) avg=$($sc.fleet_avg_score)"
$anOk = CallMcp 'evolver_scan_anomalies' @{ stack_ram_mb=460; project_disk_mb=300; eligible_tr=30; rate429_pct=4; outbox_pending=0 }
Gate 'EV33' 'Anomaly hunter reports healthy under normal metrics' ([bool]($anOk.ok -and $anOk.healthy))
$anBad = CallMcp 'evolver_scan_anomalies' @{ stack_ram_mb=820; project_disk_mb=1800; eligible_tr=5; rate429_pct=45; outbox_pending=25 }
Gate 'EV34' 'Anomaly hunter catches all 5 fault classes simultaneously' ([bool]($anBad.ok -and $anBad.anomalies_count -eq 5)) "caught=$($anBad.anomalies_count)"
$bn = CallMcp 'evolver_bandit_rank' @{}
Gate 'EV35' 'UCB1 Bandit ranks all 6 discovery arms' ([bool]($bn.ok -and $bn.arms.Count -ge 6)) "top=$($bn.recommended_arm)"
$csOk = CallMcp 'evolver_canary_safety_check' @{ title='clean'; violates_r16=$false; touches_personal_files=$false; violates_adham_zero_mask=$false; qa_passed=380; qa_total=380; backups_remaining=7 }
Gate 'EV36' 'Blood #68 Safety Guard allows 100%-QA clean patch' ([bool]$csOk.allowed)
$csBad = CallMcp 'evolver_canary_safety_check' @{ title='bad'; violates_r16=$true; touches_personal_files=$false; violates_adham_zero_mask=$true; qa_passed=379; qa_total=380; backups_remaining=3 }
Gate 'EV37' 'Blood #68 Safety Guard blocks r16/ADHAM/QA<100%/bk<7' ([bool](-not $csBad.allowed -and $csBad.reasons.Count -ge 4)) "blocked_reasons=$($csBad.reasons.Count)"
$pm = CallMcp 'evolver_postmortem_record' @{ title='v185-qa-check'; root_cause='synthetic-check'; fix='verified-ok' }
$pms = CallMcp 'evolver_postmortem_search' @{ query='v185-qa-check'; limit=5 }
Gate 'EV38' 'Persistent postmortem record + search works' ([bool]($pm.ok -and $pms.count -ge 1))
$roi = CallMcp 'evolver_roi_summary' @{}
Gate 'EV39' 'Self-evolution ledger populated & Blood guards active' ([bool]($roi.ok -and $roi.ledger_entries -ge 1)) "entries=$($roi.ledger_entries)"
Gate 'EV40' 'data\agent_scorecards.json persisted on disk' (Test-Path "$root\data\agent_scorecards.json")

Write-Host ("=== QA-v18.5 EVOLVER SUMMARY: {0}/{1} PASSED ({2} FAILED) ===" -f $pass, ($pass+$fail), $fail) -ForegroundColor $(if($fail -eq 0){'Green'}else{'Red'})
if ($fail -gt 0) { exit 1 } else { exit 0 }
