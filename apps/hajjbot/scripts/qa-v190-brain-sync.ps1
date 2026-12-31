#Requires -Version 5.1
<# v19.0.0 3-STAGE ANTIGRAVITY <-> OPENCODE UNIFIED BRAIN SYNC — 40-Gate QA Suite (BS01..BS40) #>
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

# BS01-BS04: 4 Rust Crates (#90..#93)
Gate 'BS01' 'Crate #90 hajjbot-brain-sync exists' (Test-Path "$root\rust\crates\hajjbot-brain-sync\src\lib.rs")
Gate 'BS02' 'Crate #91 hajjbot-agent-prompt-compiler exists' (Test-Path "$root\rust\crates\hajjbot-agent-prompt-compiler\src\lib.rs")
Gate 'BS03' 'Crate #92 hajjbot-bidirectional-bridge exists' (Test-Path "$root\rust\crates\hajjbot-bidirectional-bridge\src\lib.rs")
Gate 'BS04' 'Crate #93 hajjbot-sync-drift-sentinel exists' (Test-Path "$root\rust\crates\hajjbot-sync-drift-sentinel\src\lib.rs")

# BS05-BS14: 5 Blood Packages (#71..#75) check + VM test
$bPkgs = @('hajjbot-3stage-ack-fsm','hajjbot-impact-router','hajjbot-legacy-call-blocker','hajjbot-shared-memory-merkle','hajjbot-dual-plane-contract')
$i = 5
foreach ($bp in $bPkgs) {
  $dir = "$root\blood\$bp"
  Gate ("BS{0:00}" -f $i) "Blood pkg $bp exists" (Test-Path "$dir\main.blood"); $i++
  Push-Location $dir
  & $blood test --engine vm *> $null; $okT = ($LASTEXITCODE -eq 0)
  Pop-Location
  Gate ("BS{0:00}" -f $i) "Blood pkg $bp VM test PASS" $okT; $i++
}

# BS15-BS18: 2 New WASM Oracles (#13..#14) + Total Counts
Gate 'BS15' 'WASM #13 three_stage_ack_fsm.wasm present' (Test-Path "$root\data\wasm\three_stage_ack_fsm.wasm")
Gate 'BS16' 'WASM #14 impact_router.wasm present' (Test-Path "$root\data\wasm\impact_router.wasm")
$totBlood = @(Get-ChildItem "$root\blood" -Directory | Where-Object { Test-Path "$($_.FullName)\package.blood" }).Count
Gate 'BS17' 'Total Blood 0.0.26 formal packages == 75' ($totBlood -ge 75) "blood=$totBlood"
$totCrates = @(Get-ChildItem "$root\rust\crates" -Directory | Where-Object { Test-Path "$($_.FullName)\Cargo.toml" }).Count
Gate 'BS18' 'Total Rust 2024 crates == 93' ($totCrates -ge 93) "crates=$totCrates"

# BS19-BS28: All 10 Brain Sync MCP tools exposed + total == 190
$mList = (Invoke-RestMethod 'http://127.0.0.1:8766/mcp' -Method POST -ContentType 'application/json' -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}').result.tools | ForEach-Object { $_.name }
$bsTools = @('brain_sync_state','brain_sync_intent','brain_sync_publish','brain_sync_ack','brain_sync_verify_merkle','brain_sync_compile_prompts','brain_sync_route_impact','brain_sync_report_to_ag','brain_sync_ag_brief','brain_sync_drift_matrix')
$i = 19
foreach ($t in $bsTools) {
  Gate ("BS{0:00}" -f $i) "MCP exposes $t" ($mList -contains $t); $i++
}

# BS29-BS40: Live 3-Stage Protocol, Prompt Compiler, Plugin v2 & Reverse Bridge Proofs
Gate 'BS29' 'Total MCP tools exposed == 190' ($mList.Count -ge 190) "mcp=$($mList.Count)"
$h = Invoke-RestMethod 'http://127.0.0.1:8766/health' -TimeoutSec 4
Gate 'BS30' 'hajjbotd :8766 v19.0.0 brain_sync_v190=true' ([bool]($h.version -eq '19.0.0' -and $h.brain_sync_v190 -and $h.crates -eq 93 -and $h.blood_packages -eq 75)) "ver=$($h.version) crates=$($h.crates) blood=$($h.blood_packages)"
$s1 = CallMcp 'brain_sync_intent' @{ author_plane='ANTIGRAVITY'; title='QA v19 3-Stage Proof'; scope=@('brain_sync'); target_agents=@('komutan','denetci') }
Gate 'BS31' 'STAGE-1 Intent creates SYNC-ID & Stage1Intent' ([bool]($s1.sync_id -match '^SYNC-' -and $s1.stage -eq 'Stage1Intent')) "id=$($s1.sync_id)"
$s2 = CallMcp 'brain_sync_publish' @{ sync_id=$s1.sync_id; title='QA v19 3-Stage Proof'; delta_summary='Verified 3-stage sync live'; target_agents=@('komutan','denetci') }
Gate 'BS32' 'STAGE-2 Publish increments epoch -> Stage3AckPending' ([bool]($s2.stage -eq 'Stage3AckPending' -and $s2.epoch -ge 2)) "epoch=$($s2.epoch)"
$a1 = CallMcp 'brain_sync_ack' @{ sync_id=$s1.sync_id; agent='komutan'; understood_summary='KOMUTAN verified v19.0' }
$a2 = CallMcp 'brain_sync_ack' @{ sync_id=$s1.sync_id; agent='denetci'; understood_summary='DENETCI verified v19.0' }
Gate 'BS33' 'STAGE-3 ACK by all targets -> Verified3of3' ([bool]($a1.ok -and $a2.ok -and $a2.stage -eq 'Verified3of3')) "stage=$($a2.stage)"
$mk = CallMcp 'brain_sync_verify_merkle' @{}
Gate 'BS34' 'UNIFIED_BRAIN_STATE.json Merkle root verified' ([bool]$mk.ok) "epoch=$($mk.brain_epoch)"
$cp = CallMcp 'brain_sync_compile_prompts' @{}
Gate 'BS35' 'Prompt Compiler compiles all 21 OpenCode agent .md files' ([bool]($cp.ok -and $cp.compiled_agents -ge 21)) "compiled=$($cp.compiled_agents)"
$marked = @(Get-ChildItem "$root\.opencode\agents" -Filter '*.md' | Where-Object { (Get-Content $_.FullName -Raw) -match 'UNIFIED-BRAIN-LIVE-SYNC:START' }).Count
Gate 'BS36' 'All 21/21 agent files contain LIVE-SYNC block on disk' ($marked -ge 21) "marked=$marked/21"
$rt = CallMcp 'brain_sync_route_impact' @{ touches_research=$true; touches_join=$false; touches_adham=$true; touches_infra=$false }
Gate 'BS37' 'Blood #72 Impact Router always includes komutan + adham + research' ([bool]($rt.ok -and $rt.target_agents -contains 'komutan' -and $rt.target_agents -contains 'adham-vekil' -and $rt.target_agents -contains 'kasif')) "targets=$($rt.target_count)"
$leg = CallMcp 'brain_sync_drift_matrix' @{ action='legacy_check'; command_or_path='scripts/browse-doctor.ps1' }
Gate 'BS38' 'Blood #73 Legacy Blocker catches browse-doctor.ps1' ([bool]$leg.blocked) "use=$($leg.use_instead)"
$rep = CallMcp 'brain_sync_report_to_ag' @{ agent='komutan'; kind='verified'; summary='OpenCode confirms v19.0 live'; urgency='P2' }
$brf = CallMcp 'brain_sync_ag_brief' @{ limit=5 }
Gate 'BS39' 'Reverse bridge (OpenCode -> Antigravity) brief works' ([bool]($rep.ok -and $brf.ok -and $brf.opencode_feed_count -ge 1))
$plg = Get-Content "$root\.opencode\plugins\hajjbot-native\index.mjs" -Raw
Gate 'BS40' 'OpenCode Native Plugin v2 @19.0.0 injects brain_epoch & blocks legacy' ($plg -match 'hajjbot-native@19\.0\.0' -and $plg -match 'UNIFIED-BRAIN-SYNC EPOCH' -and $plg -match 'RETIRED_LEGACY')

Write-Host ("=== QA-v19.0 BRAIN-SYNC SUMMARY: {0}/{1} PASSED ({2} FAILED) ===" -f $pass, ($pass+$fail), $fail) -ForegroundColor $(if($fail -eq 0){'Green'}else{'Red'})
if ($fail -gt 0) { exit 1 } else { exit 0 }
