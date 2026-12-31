#Requires -Version 5.1
<#
  v17.5.0 CLEAN-SILENT-LEAN x BLOOD-NATIVE REPLACER 40-Gate QA Suite
  Verifies Zero-Flash, ~25+ GB Disk Recovery, Live RAM Recovery, Visible Blood Live Deck,
  Legacy Purge, 81 Rust Crates, 60 Blood Packages (VM tested), and all v16.0 Gaps Closed.
#>
$ErrorActionPreference = 'Continue'
$root = 'C:\COMPUTERUSEAGENT\whatsapp-groups'
$pass = 0
$fail = 0
$results = @()

function Gate([string]$id, [string]$name, [bool]$ok, [string]$detail = '') {
  if ($ok) {
    $script:pass++
    Write-Host ("[PASS] {0,-4} {1,-54} {2}" -f $id, $name, $detail) -ForegroundColor Green
  } else {
    $script:fail++
    Write-Host ("[FAIL] {0,-4} {1,-54} {2}" -f $id, $name, $detail) -ForegroundColor Red
  }
  $script:results += [PSCustomObject]@{ id = $id; name = $name; ok = $ok; detail = $detail }
}

# --- G01-G08: Zero-Flash & Silent Execution ---
$sePath = "$root\bin\silent-exec.exe"
$seGui = $false
if (Test-Path $sePath) {
  $bytes = [System.IO.File]::ReadAllBytes($sePath)
  $peOff = [BitConverter]::ToInt32($bytes, 0x3C)
  $subsys = [BitConverter]::ToUInt16($bytes, $peOff + 24 + 68)
  $seGui = ($subsys -eq 2)
}
Gate 'G01' 'bin\silent-exec.exe exists & GUI subsystem (0ms flash)' $seGui "exists=$(Test-Path $sePath) subsys=$subsys"

$binsOk = (Test-Path "$root\bin\hj.exe") -and (Test-Path "$root\bin\hajjbotd.exe")
Gate 'G02' 'bin\hj.exe & bin\hajjbotd.exe pinned in bin\' $binsOk "hj=$(Test-Path "$root\bin\hj.exe") hajjbotd=$(Test-Path "$root\bin\hajjbotd.exe")"

Gate 'G03' 'scripts\run_webpanel_silent.pyw exists (pythonw)' (Test-Path "$root\scripts\run_webpanel_silent.pyw")

$rustCmdFiles = Get-ChildItem "$root\rust\crates" -Recurse -Filter '*.rs' | Where-Object { (Get-Content $_.FullName -Raw) -match 'Command::new\(' }
$rustUnpatched = @()
foreach ($f in $rustCmdFiles) {
  $raw = Get-Content $f.FullName -Raw
  if ($raw -notmatch '0x08000000|CREATE_NO_WINDOW|creation_flags|_no_win') { $rustUnpatched += $f.Name }
}
Gate 'G04' 'Rust Command::new sites have CREATE_NO_WINDOW' ($rustUnpatched.Count -eq 0) "checked=$($rustCmdFiles.Count) unpatched=$($rustUnpatched.Count)"

$pyCheckFiles = @("$root\scripts\hajjbot_bloodd.py","$root\scripts\blood_scrape_wave.py","$root\src\hajjbot\doctor.py","$root\src\hajjbot\opencode_client.py")
$pyPatched = ($pyCheckFiles | Where-Object { (Test-Path $_) -and ((Get-Content $_ -Raw) -match 'CREATE_NO_WINDOW') }).Count
Gate 'G05' 'Core Python subprocess scripts patched CREATE_NO_WINDOW' ($pyPatched -eq $pyCheckFiles.Count) "$pyPatched/$($pyCheckFiles.Count)"

$badTasks = @('HajjBot-WebPanel','HajjBot-SearXNG-8888','HajjBot-Sovereign-Daemon')
$stillPresent = @($badTasks | Where-Object { Get-ScheduledTask -TaskName $_ -ErrorAction SilentlyContinue })
Gate 'G06' '3 user flashing Scheduled Tasks unregistered (Admin AjanInfra noted)' ($stillPresent.Count -eq 0) "remaining=$($stillPresent.Count)"

$odRun = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'OneDrive' -ErrorAction SilentlyContinue
Gate 'G07' 'HKCU\Run\OneDrive autostart removed' ($null -eq $odRun)

$cleanTask = Get-ScheduledTask -TaskName 'HajjBot-Silent-Stack' -ErrorAction SilentlyContinue
Gate 'G08' 'Zero-flash HajjBot-Silent-Stack task registered' ($null -ne $cleanTask)

# --- G09-G16: Disk Recovery & Harmful Legacy Purge ---
Gate 'G09' 'Duplicate data\backup\ (775 MB) purged' (-not (Test-Path "$root\data\backup"))

$bkSqlite = @(Get-ChildItem "$root\data\backups" -Filter '*.sqlite3' -ErrorAction SilentlyContinue)
Gate 'G10' 'data\backups\ rotated (<=20 sqlite3 files, >=2 fresh)' ($bkSqlite.Count -ge 2 -and $bkSqlite.Count -le 20) "count=$($bkSqlite.Count)"

$rustBloatGone = (-not (Test-Path "$root\rust\target\debug")) -and (-not (Test-Path "$root\rust\target\release\deps"))
Gate 'G11' 'rust\target\debug & release\deps (~20+ GB) purged' $rustBloatGone

$legacyNames = @('browse-doctor.ps1','hajjbot-supervisor.ps1','comptia_bridge_code.js','comptia_bridge_loader.js','qa-v8.ps1','qa-v9.ps1','qa-v10.ps1','qa-v115.ps1','run-web-panel.ps1')
$legacyLeft = @($legacyNames | Where-Object { Test-Path "$root\scripts\$_" })
Gate 'G12' 'Obsolete/flashing legacy scripts purged' ($legacyLeft.Count -eq 0) "left=$($legacyLeft.Count)"

$oldRounds = @(Get-ChildItem "$root\logs\handoffs" -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^round\d+' })
Gate 'G13' 'Old logs\handoffs\round*.md purged' ($oldRounds.Count -eq 0) "left=$($oldRounds.Count)"

$repPngs = @(Get-ChildItem 'C:\COMPUTERUSEAGENT\ajanslar-raporu' -Filter '*.png' -Recurse -File -ErrorAction SilentlyContinue)
Gate 'G14' 'ajanslar-raporu debug PNGs trimmed (<=10)' ($repPngs.Count -le 10) "count=$($repPngs.Count)"

$inArch = @(Get-ChildItem "$root\inbox\archive" -File -ErrorAction SilentlyContinue)
Gate 'G15' 'inbox\archive trimmed (<=30 files)' ($inArch.Count -le 30) "count=$($inArch.Count)"

$projGB = [math]::Round(((Get-ChildItem $root -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1GB), 2)
Gate 'G16' 'whatsapp-groups total disk size < 2.5 GB (from 31.1 GB)' ($projGB -lt 2.5) "size=${projGB}GB"

# --- G17-G24: Visible Blood Browser Live Deck & GUI ---
$bHealth = $null
try { $bHealth = Invoke-RestMethod 'http://127.0.0.1:8767/health' -TimeoutSec 3 } catch {}
Gate 'G17' 'hajjbot-bloodd :8767 UP v17.5.0 zero_flash' ([bool]($bHealth.ok -and $bHealth.version -eq '17.5.0')) "ver=$($bHealth.version)"

$deckCode = 0; $deckHasViewer = $false
try {
  $r = Invoke-WebRequest 'http://127.0.0.1:8767/' -UseBasicParsing -TimeoutSec 3
  $deckCode = $r.StatusCode
  $deckHasViewer = ($r.Content -match 'Blood Browser')
} catch {}
Gate 'G18' 'Visible Blood Browser Live Deck GET / HTTP 200' ($deckCode -eq 200 -and $deckHasViewer) "http=$deckCode"

$shotBytes = 0
try {
  $rs = Invoke-WebRequest 'http://127.0.0.1:8767/browse/live-shot' -UseBasicParsing -TimeoutSec 4
  $shotBytes = $rs.RawContentLength
} catch {}
Gate 'G19' 'Blood Live Deck /browse/live-shot serves real PNG' ($shotBytes -gt 10000) "bytes=$shotBytes"

$histOk = $false
try {
  $rh = Invoke-RestMethod 'http://127.0.0.1:8767/browse/history' -TimeoutSec 3
  $histOk = ($null -ne $rh.items)
} catch {}
Gate 'G20' 'Blood Live Deck /browse/history JSON endpoint works' $histOk

$guiJson = $null
try { $guiJson = (python "$root\scripts\blood_warroom_gui.py" --headless-check 2>$null) | ConvertFrom-Json } catch {}
Gate 'G21' 'blood_warroom_gui.py v17.5 headless-check PASS' ([bool]($guiJson.ok -and $guiJson.hud -eq 'blood-warroom-gui-v17.5')) "hud=$($guiJson.hud)"

$idxHtml = Get-Content "$root\src\hajjbot\static\index.html" -Raw -ErrorAction SilentlyContinue
Gate 'G22' 'WebPanel index.html links Visible Blood Live Deck :8767' ($idxHtml -match '127\.0\.0\.1:8767')

$wpCode = 0
try { $wpCode = (Invoke-WebRequest 'http://127.0.0.1:8765/api/status' -UseBasicParsing -TimeoutSec 4).StatusCode } catch {}
Gate 'G23' 'WebPanel :8765 UP silently via pythonw' ($wpCode -eq 200) "http=$wpCode"

$sxCode = 0
try { $sxCode = (Invoke-WebRequest 'http://127.0.0.1:8888/' -UseBasicParsing -TimeoutSec 4).StatusCode } catch {}
Gate 'G24' 'SearXNG :8888 responsive' ($sxCode -eq 200) "http=$sxCode"

# --- G25-G32: All v16.0 Remaining Gaps Closed + Rust/Blood Core ---
$hHealth = $null
try { $hHealth = Invoke-RestMethod 'http://127.0.0.1:8766/health' -TimeoutSec 3 } catch {}
Gate 'G25' 'hajjbotd :8766 UP >=v17.5.0 crates>=81 zero_flash' ([bool]($hHealth.ok -and $hHealth.version -match '^1[789]\.\d+\.\d+$' -and $hHealth.crates -ge 81 -and $hHealth.zero_flash_v175)) "ver=$($hHealth.version) crates=$($hHealth.crates)"

$rDoc = $null
try { $rDoc = (& "$root\bin\hj.exe" --compact doctor 2>$null) | ConvertFrom-Json } catch {}
Gate 'G26' 'Rust bin\hj.exe doctor 32/32 PASS' ([bool]($rDoc.ok -and $rDoc.passed -ge 32)) "passed=$($rDoc.passed)/$($rDoc.total)"

$env:PYTHONPATH = "$root\src"
$pDoc = $null
try { $pDoc = (python -m hajjbot doctor 2>$null) | ConvertFrom-Json } catch {}
Gate 'G27' 'Python hajjbot doctor >=23/24 PASS (score>=95)' ([bool]($pDoc.ok -and $pDoc.passed_checks -ge 23 -and $pDoc.score -ge 95)) "passed=$($pDoc.passed_checks)/$($pDoc.total_checks) score=$($pDoc.score)"

$coreRs = Get-Content "$root\rust\crates\hajjbot-core\src\lib.rs" -Raw
Gate 'G28' 'E-07 tab_lease unified with wa_arbiter_state.json' ($coreRs -match 'wa_arbiter_state\.json')

$adhamRs = Get-Content "$root\rust\crates\hajjbot-adham-memory\src\lib.rs" -Raw
Gate 'G29' 'E-09 adham-memory save_offer populates price_history' ($adhamRs -match 'INSERT INTO price_history')

$wavePy = Get-Content "$root\scripts\blood_scrape_wave.py" -Raw
Gate 'G30' 'E-08 blood_scrape_wave.py dynamic hop_url_queue + SearXNG' ($wavePy -match 'hop_url_queue\.jsonl' -and $wavePy -match '8888')

$bloodPkgs = @(Get-ChildItem "$root\blood" -Directory | Where-Object { Test-Path "$($_.FullName)\package.blood" })
Gate 'G31' '60/60 Blood 0.0.26 packages intact' ($bloodPkgs.Count -ge 60) "count=$($bloodPkgs.Count)"

Gate 'G32' '8/8 Wasmtime-31 WASM Oracles loaded live' ([int]$bHealth.wasm_oracles_count -ge 8) "wasm=$($bHealth.wasm_oracles_count)"

# --- G33-G40: RAM, Live Services, ADHAM Zero-Mask & Data Integrity ---
$stackMB = [math]::Round(((Get-Process -Name python,pythonw,node,hajjbotd,powershell -ErrorAction SilentlyContinue | Measure-Object WorkingSet64 -Sum).Sum / 1MB), 1)
Gate 'G33' 'Agent/MCP/Daemon background stack RAM < 600 MB (was ~2.2GB)' ($stackMB -lt 600.0) "stack=${stackMB}MB"

$psCount = @(Get-Process powershell -ErrorAction SilentlyContinue).Count
Gate 'G34' 'Background powershell.exe count <= 3 (was 7 flashing)' ($psCount -le 3) "count=$psCount"

$odProcs = @(Get-Process OneDrive* -ErrorAction SilentlyContinue).Count
Gate 'G35' 'OneDrive frozen processes stopped (0 running)' ($odProcs -eq 0) "count=$odProcs"

$hSqlOk = ($pDoc.checks | Where-Object { $_.key -eq 'sqlite_integrity_wal' }).ok
Gate 'G36' 'data\hajjbot.sqlite3 quick_check=ok & WAL' ([bool]$hSqlOk)

$aSqlOk = ($pDoc.checks | Where-Object { $_.key -eq 'adham_db_integrity_wal' }).ok
Gate 'G37' 'data\adham_offers.sqlite3 quick_check=ok & 5 real offers' ([bool]$aSqlOk)

$pMaskOk = ($pDoc.checks | Where-Object { $_.key -eq 'adham_portal_zero_mask' }).ok
Gate 'G38' 'ADHAM portal zero-masking contract intact' ([bool]$pMaskOk)

$waOk = ($bHealth.wa_truth.status -eq 'logged_in')
Gate 'G39' 'WA-TRUTH (+905531744617) status == logged_in' $waOk "status=$($bHealth.wa_truth.status)"

$maintPy = Get-Content "$root\src\hajjbot\maintenance.py" -Raw
Gate 'G40' 'maintenance.py default backup_keep=7 prevents future bloat' ($maintPy -match 'backup_keep_days",\s*7')

Write-Host ""
Write-Host ("=== QA-v17.5 CLEAN-SILENT SUMMARY: {0}/{1} PASSED ({2} FAILED) ===" -f $pass, ($pass+$fail), $fail) -ForegroundColor $(if($fail -eq 0){'Green'}else{'Yellow'})
if ($fail -gt 0) { exit 1 } else { exit 0 }
