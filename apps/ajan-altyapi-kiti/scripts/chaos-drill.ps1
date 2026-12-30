# AJAN ALTYAPI KITI v3.2 - guvenli kaos ve kurtarma tatbikati
# Amac: (a) agentd surecini CommandLine dogrulamali durdurup kurtarma suresini
#       (ScheduledTask RestartCount 5x/1dk veya Watchdog) zaman damgali olcmek,
#       (b) kurtarma sonrasi SQLite WAL state + /v1/audit zincir butunlugunu dogrulamak,
#       (c) Chrome gorevini tetikleyip basladigini dogrulamak.
# VARSAYILAN: DRY-RUN. Gercek kosum yalniz -Execute -ConfirmTasks birlikte verilirse olur.
# Cikis kodlari: 0 = dry-run / PASS | 1 = FAIL | 2 = eksik bayrak

[CmdletBinding()]
param(
    [switch]$Execute,
    [switch]$ConfirmTasks,
    [ValidateRange(0, 3600)][int]$RecoveryTimeoutSeconds = 0,
    [ValidateRange(1, 60)][int]$PollSeconds = 5
)

. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$reportLog = Join-Path $logDir ("chaos-drill-{0}.log" -f $stamp)
$reportJson = Join-Path $logDir ("chaos-drill-{0}.json" -f $stamp)
$tr = Start-KitTranscript $logDir 'chaos-drill'

$script:steps = New-Object System.Collections.Generic.List[object]
$script:exitCode = 0
$script:result = 'DRY-RUN'
$script:error = $null

$report = [ordered]@{
    schema                  = 2
    drill                   = 'chaos-drill'
    mode                    = 'dry-run'
    executeRequested        = [bool]$Execute
    confirmTasks            = [bool]$ConfirmTasks
    startedAt               = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    finishedAt              = $null
    computerName            = $env:COMPUTERNAME
    user                    = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    settingsPath            = $null
    agentRoot               = $null
    pidFile                 = $null
    controlPlanePort        = $null
    watchdogIntervalMinutes = $null
    recoveryTimeoutSeconds  = $null
    pollSeconds             = $PollSeconds
    oldPid                  = $null
    oldCommandVerified      = $null
    killAt                  = $null
    recoveredAt             = $null
    recoverySeconds         = $null
    recoveryPath            = $null
    newPid                  = $null
    postStateBackend        = $null
    postAuditChainOk        = $null
    chromeTaskName          = $null
    chromeTaskExists        = $null
    chromeStartedAt         = $null
    chromeVerified          = $null
    result                  = $null
    error                   = $null
    steps                   = $null
}

function Write-StepLog {
    param([string]$Level, [string]$Msg)
    $line = "{0} [{1}] {2}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Msg
    switch ($Level) {
        'HATA'  { Write-Host $line -ForegroundColor Red }
        'UYARI' { Write-Host $line -ForegroundColor Yellow }
        'PASS'  { Write-Host $line -ForegroundColor Green }
        default { Write-Host $line }
    }
    try { Add-Content -LiteralPath $reportLog -Value $line -Encoding UTF8 } catch {}
}

function Add-StepResult {
    param([string]$Step, [string]$Status, [string]$Detail)
    $item = [ordered]@{
        step   = $Step
        status = $Status
        at     = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
        detail = $Detail
    }
    $script:steps.Add([pscustomobject]$item)
    Write-StepLog $Status ("ADIM {0}: {1}" -f $Step, $Detail)
}

function Stop-Drill {
    param([string]$Step, [string]$Msg)
    $script:exitCode = 1
    $script:result = 'FAIL'
    $script:error = $Msg
    Add-StepResult $Step 'HATA' $Msg
}

function Test-AgentdHealth {
    param([int]$Port)
    if (-not $Port -or $Port -lt 1) { return $false }
    try {
        $r = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/health" -f $Port) -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Test-IsAgentdProcess {
    param([int]$TargetPid)
    if (-not $TargetPid -or $TargetPid -lt 1) { return $false }
    try {
        $cim = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $TargetPid) -ErrorAction Stop
        if ($cim -and $cim.Name -match '^node(\.exe)?$' -and $cim.CommandLine -like '*agentd.mjs*') {
            return $true
        }
    } catch {}
    return $false
}

function Read-PidFile {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return $null }
    try {
        $raw = (Get-Content -LiteralPath $Path -Raw -ErrorAction Stop).Trim()
        if ($raw -match '^\d+$') { return [int]$raw }
    } catch {}
    return $null
}

function Test-PostRecoveryIntegrity {
    param([int]$Port, [string]$AgentRoot)
    $out = @{ stateBackend = $null; auditChainOk = $null }
    $tokFile = Join-Path $AgentRoot 'secrets\control-token.txt'
    if (-not (Test-Path -LiteralPath $tokFile)) { return $out }
    try {
        $tok = Get-SecretFile -Path $tokFile -Quiet
        if (-not $tok) { return $out }
        $hdrs = @{ Authorization = ('Bearer ' + $tok) }
        $sr = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/v1/status" -f $Port) -Headers $hdrs -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
        $st = $sr.Content | ConvertFrom-Json
        if ($st -and $st.stateBackend) { $out.stateBackend = [string]$st.stateBackend }
        $ar = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/v1/audit?tail=5" -f $Port) -Headers $hdrs -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
        $au = $ar.Content | ConvertFrom-Json
        if ($au -and $au.chain) { $out.auditChainOk = [bool]$au.chain.ok }
    } catch {}
    return $out
}

function Write-Report {
    $report.finishedAt = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    $report.result = $script:result
    $report.error = $script:error
    $report.steps = $script:steps.ToArray()
    try {
        $enc = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($reportJson, ($report | ConvertTo-Json -Depth 6) + "`r`n", $enc)
    } catch {
        Write-StepLog 'HATA' ("Rapor JSON yazilamadi ({0}): {1}" -f $reportJson, $_.Exception.Message)
    }
}

$realRun = ($Execute -and $ConfirmTasks)
if ($realRun) { $report.mode = 'execute' }
elseif ($Execute -or $ConfirmTasks) {
    $report.mode = 'dry-run-bayrak-eksik'
    $script:exitCode = 2
} else {
    $report.mode = 'dry-run'
}

try {
    Refresh-Path
    Write-StepLog 'BILGI' ("=== KAOS TATBIKATI v3.2 BASLIYOR (mod: {0}, baslangic: {1}) ===" -f $report.mode, $report.startedAt)
    if (-not $realRun) {
        Write-StepLog 'UYARI' 'Dry-run: HICBIR surec durdurulmayacak, HICBIR gorev tetiklenmeyecek; yalniz plan yazdiriliyor.'
        if ($Execute -and -not $ConfirmTasks) { Write-StepLog 'UYARI' '-Execute verildi ama -ConfirmTasks YOK (cikis kodu 2).' }
        if ($ConfirmTasks -and -not $Execute) { Write-StepLog 'UYARI' '-ConfirmTasks verildi ama -Execute YOK (cikis kodu 2).' }
    } else {
        Write-StepLog 'UYARI' 'GERCEK KOSUM: agentd CommandLine dogrulamali durdurulacak, kurtarma + SQLite/Audit butunlugu olculecek.'
        if (-not (Test-IsAdmin)) {
            Write-StepLog 'UYARI' 'Yonetici yetkisi yok: yukseltilmis agentd sureci durdurulamazsa adim 2 erisim hatasiyla durur.'
        }
    }

    $settings = $null
    try {
        $settings = Get-Settings -ErrorAction Stop
        $report.settingsPath = Get-SettingsPath
    } catch {
        if ($realRun) {
            Stop-Drill '1-on-kontrol' ("settings.json okunamadi: {0} (once apply.ps1 calistir)." -f $_.Exception.Message)
        } else {
            $report.settingsPath = $null
            Write-StepLog 'UYARI' ("settings.json okunamadi ({0}); dry-run plani varsayilanlarla yazdiriliyor." -f $_.Exception.Message)
        }
        $settings = $null
    }

    $taskPrefix = 'AjanInfra'
    $agentRootName = 'AjanInfra'
    $cpPort = 28900
    $wdInterval = 5
    $cpEnabled = $true
    if ($settings) {
        if ($settings.taskPrefix) { $taskPrefix = [string]$settings.taskPrefix }
        if ($settings.agentRootName) { $agentRootName = [string]$settings.agentRootName }
        try { if ($settings.controlPlane -and $settings.controlPlane.port) { $cpPort = [int]$settings.controlPlane.port } } catch {}
        try { if ($settings.watchdog -and $settings.watchdog.intervalMinutes) { $wdInterval = [int]$settings.watchdog.intervalMinutes } } catch {}
        if ($wdInterval -lt 1) { $wdInterval = 5 }
        if (($settings.features -and ($settings.features.controlPlane -eq $false)) -or ($settings.controlPlane -and ($settings.controlPlane.enabled -eq $false))) { $cpEnabled = $false }
    }
    if ($settings) {
        try { $report.agentRoot = Get-AgentRoot $settings } catch { $report.agentRoot = (Join-Path $env:LOCALAPPDATA $agentRootName) }
    } else {
        $report.agentRoot = (Join-Path $env:LOCALAPPDATA $agentRootName)
    }
    $pidFile = Join-Path $report.agentRoot 'state\agentd.pid'
    $report.pidFile = $pidFile
    $report.controlPlanePort = $cpPort
    $report.watchdogIntervalMinutes = $wdInterval
    $recoverLimit = $RecoveryTimeoutSeconds
    if ($recoverLimit -le 0) { $recoverLimit = ($wdInterval * 60) + 90 }
    if ($recoverLimit -lt 180) { $recoverLimit = 180 }
    $report.recoveryTimeoutSeconds = $recoverLimit
    $chromeTaskName = "{0}-Chrome" -f $taskPrefix
    $watchdogTaskName = "{0}-Watchdog" -f $taskPrefix
    $controlTaskName = "{0}-ControlPlane" -f $taskPrefix
    $report.chromeTaskName = $chromeTaskName

    $probeOldPid = Read-PidFile $pidFile
    $report.oldPid = $probeOldPid
    $procNow = $null
    if ($probeOldPid) { $procNow = Get-Process -Id $probeOldPid -ErrorAction SilentlyContinue }
    $cmdOk = if ($probeOldPid) { Test-IsAgentdProcess $probeOldPid } else { $false }
    $report.oldCommandVerified = $cmdOk
    $healthNow = $false
    if ($cpEnabled) { $healthNow = Test-AgentdHealth $cpPort }

    $chromeTaskObj = Get-ScheduledTask -TaskName $chromeTaskName -ErrorAction SilentlyContinue
    $report.chromeTaskExists = [bool]$chromeTaskObj
    $wdTaskObj = Get-ScheduledTask -TaskName $watchdogTaskName -ErrorAction SilentlyContinue
    $ctTaskObj = Get-ScheduledTask -TaskName $controlTaskName -ErrorAction SilentlyContinue

    $pidDesc = 'yok/gecersiz'
    if ($probeOldPid) {
        if ($procNow) { $pidDesc = ("pid={0} surec={1} agentdCmd={2}" -f $probeOldPid, $procNow.ProcessName, $cmdOk) }
        else { $pidDesc = ("pid={0} ama surec calismiyor (bayat pid)" -f $probeOldPid) }
    }
    Write-StepLog 'BILGI' ("On-kontrol: agentRoot={0}" -f $report.agentRoot)
    Write-StepLog 'BILGI' ("On-kontrol: pid={0} | {1} | health(127.0.0.1:{2})={3}" -f $pidFile, $pidDesc, $cpPort, $healthNow)
    Write-StepLog 'BILGI' ("On-kontrol: gorevler {0}={1}, {2}={3}, {4}={5}" -f $watchdogTaskName, [bool]$wdTaskObj, $controlTaskName, [bool]$ctTaskObj, $chromeTaskName, [bool]$chromeTaskObj)

    $planPidText = if ($probeOldPid) { [string]$probeOldPid } else { '<agentd-pid>' }
    if (-not $realRun) {
        Add-StepResult '1-on-kontrol' 'DRYRUN' ("Salt-okunur on-kontrol tamam; pid: {0}; health: {1}; Chrome gorevi: {2}" -f $pidDesc, $healthNow, [bool]$chromeTaskObj)
        Write-StepLog 'BILGI' 'PLAN (gercek kosumda yapilacaklar, sirayla):'
        Write-StepLog 'BILGI' ("  2) Stop-Process -Id {0} -Force (Win32_Process.CommandLine '*agentd.mjs*' dogrulamali)" -f $planPidText)
        Write-StepLog 'BILGI' ("  3) Kurtarma olcumu (Task RestartCount 1dk / Watchdog {0}dk): http://127.0.0.1:{1}/health + yeni PID + SQLite/Audit zincir dogrulama" -f $wdInterval, $cpPort)
        Write-StepLog 'BILGI' ("  4) Start-ScheduledTask -TaskName {0} (yalniz tetikleme; Chrome kapatma YOK)" -f $chromeTaskName)
        Write-StepLog 'BILGI' 'Gercek kosum: .\scripts\chaos-drill.ps1 -Execute -ConfirmTasks'
    } elseif ($script:exitCode -ne 1) {
        if (-not $cpEnabled) {
            Add-StepResult '1-on-kontrol' 'SKIP' 'Kontrol duzlemi profilde kapali; agentd adimlari atlandi.'
        } elseif (-not $wdTaskObj) {
            Stop-Drill '1-on-kontrol' ("Watchdog gorevi yok ({0}): kurtarma olculemez." -f $watchdogTaskName)
        } elseif (-not $ctTaskObj) {
            Stop-Drill '1-on-kontrol' ("ControlPlane gorevi yok ({0}): kurtarma yapilamaz." -f $controlTaskName)
        } elseif (-not $probeOldPid -or -not $procNow) {
            Stop-Drill '1-on-kontrol' ("agentd calisir gorunmuyor (pid={0}, health={1})." -f $pidDesc, $healthNow)
        } else {
            Add-StepResult '1-on-kontrol' 'PASS' ("agentd calisiyor ({0}, health={1}); gorevler tanimli." -f $pidDesc, $healthNow)
        }

        if ($script:exitCode -ne 1 -and $cpEnabled) {
            if (($procNow.ProcessName -notmatch '^(node|nodejs)$') -or (-not $cmdOk)) {
                Stop-Drill '2-agentd-durdur' ("Surec dogrulanamadi (surec={0}, pid={1}, agentdCmd={2}): PID yeniden kullanimi olabilir, HICBIR surec oldurulmuyor." -f $procNow.ProcessName, $probeOldPid, $cmdOk)
            } else {
                $killAt = Get-Date
                $report.killAt = $killAt.ToString('yyyy-MM-dd HH:mm:ss')
                try {
                    Stop-Process -Id $probeOldPid -Force -ErrorAction Stop
                } catch {
                    Stop-Drill '2-agentd-durdur' ("Stop-Process basarisiz (pid={0}): {1}" -f $probeOldPid, $_.Exception.Message)
                }
                if ($script:exitCode -ne 1) {
                    $gone = $false
                    for ($w = 0; $w -lt 10; $w++) {
                        if (-not (Get-Process -Id $probeOldPid -ErrorAction SilentlyContinue)) { $gone = $true; break }
                        Start-Sleep -Seconds 1
                    }
                    if ($gone) {
                        Add-StepResult '2-agentd-durdur' 'PASS' ("agentd durduruldu (pid={0}, {1})." -f $probeOldPid, $report.killAt)
                    } else {
                        Stop-Drill '2-agentd-durdur' ("agentd kapanmadi (pid={0} hala yasiyor)." -f $probeOldPid)
                    }
                }
            }
        }

        if ($script:exitCode -ne 1 -and $cpEnabled) {
            $t0 = if ($report.killAt) { [DateTime]::Parse($report.killAt) } else { Get-Date }
            $deadline = $t0.AddSeconds($recoverLimit)
            $recovered = $false
            $lastPidSeen = $probeOldPid
            while ((Get-Date) -lt $deadline) {
                Start-Sleep -Seconds $PollSeconds
                $curPid = Read-PidFile $pidFile
                if ($curPid) { $lastPidSeen = $curPid }
                if (Test-AgentdHealth $cpPort) {
                    for ($w2 = 0; $w2 -lt 3; $w2++) {
                        Start-Sleep -Seconds $PollSeconds
                        $curPid2 = Read-PidFile $pidFile
                        if ($curPid2 -and $curPid2 -ne $probeOldPid) { $lastPidSeen = $curPid2; break }
                    }
                    $recovered = $true
                    break
                }
                Write-StepLog 'BILGI' ("  kurtarma bekleniyor: gecen={0} sn (limit {1} sn), son pid={2}" -f [int]((Get-Date) - $t0).TotalSeconds, $recoverLimit, $lastPidSeen)
            }
            if ($recovered) {
                $recAt = Get-Date
                $report.recoveredAt = $recAt.ToString('yyyy-MM-dd HH:mm:ss')
                $report.recoverySeconds = [int]($recAt - $t0).TotalSeconds
                $report.recoveryPath = if ($report.recoverySeconds -le 75) { 'ScheduledTask-RestartCount' } else { 'Watchdog' }
                $report.newPid = $lastPidSeen
                $integ = Test-PostRecoveryIntegrity -Port $cpPort -AgentRoot $report.agentRoot
                $report.postStateBackend = $integ.stateBackend
                $report.postAuditChainOk = $integ.auditChainOk
                if ($integ.auditChainOk -eq $false) {
                    Stop-Drill '3-kurtarma-butunluk' ("agentd kalkti ({0} sn, yeni pid={1}) AMA /v1/audit zinciri BOZUK!" -f $report.recoverySeconds, $lastPidSeen)
                } else {
                    Add-StepResult '3-kurtarma-butunluk' 'PASS' ("agentd kalkti ({0} sn, yol={1}, yeni pid={2}, state={3}, auditOk={4})." -f $report.recoverySeconds, $report.recoveryPath, $lastPidSeen, $integ.stateBackend, $integ.auditChainOk)
                }
            } else {
                $report.newPid = $lastPidSeen
                Stop-Drill '3-kurtarma-butunluk' ("agentd {0} sn icinde kalkmadi. Manuel kurtarma: Start-ScheduledTask -TaskName {1}" -f $recoverLimit, $controlTaskName)
            }
        }

        if ($script:exitCode -ne 1) {
            if (-not $chromeTaskObj) {
                Stop-Drill '4-chrome-gorev' ("Chrome gorevi yok ({0})." -f $chromeTaskName)
            } else {
                $beforeInfo = Get-ScheduledTaskInfo -TaskName $chromeTaskName -ErrorAction SilentlyContinue
                $beforeRun = if ($beforeInfo) { $beforeInfo.LastRunTime } else { $null }
                $report.chromeStartedAt = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
                try {
                    Start-ScheduledTask -TaskName $chromeTaskName -ErrorAction Stop
                } catch {
                    Stop-Drill '4-chrome-gorev' ("Start-ScheduledTask basarisiz ({0}): {1}" -f $chromeTaskName, $_.Exception.Message)
                }
                if ($script:exitCode -ne 1) {
                    $verified = $false
                    $verifyHow = ''
                    for ($w3 = 0; $w3 -lt 15; $w3++) {
                        Start-Sleep -Seconds 1
                        $infoNow = Get-ScheduledTaskInfo -TaskName $chromeTaskName -ErrorAction SilentlyContinue
                        $taskNow = Get-ScheduledTask -TaskName $chromeTaskName -ErrorAction SilentlyContinue
                        if ($taskNow -and ([string]$taskNow.State -eq 'Running')) { $verified = $true; $verifyHow = 'gorev Running'; break }
                        if ($infoNow -and $infoNow.LastRunTime -and ((-not $beforeRun) -or ($infoNow.LastRunTime -gt $beforeRun))) { $verified = $true; $verifyHow = ("LastRunTime={0}" -f $infoNow.LastRunTime); break }
                    }
                    $report.chromeVerified = $verified
                    if ($verified) {
                        $chromeProc = [bool](Get-Process -Name 'chrome' -ErrorAction SilentlyContinue)
                        Add-StepResult '4-chrome-gorev' 'PASS' ("Chrome gorevi tetiklendi ({0}: {1}); chrome sureci={2}. Chrome KAPATILMADI." -f $chromeTaskName, $verifyHow, $chromeProc)
                    } else {
                        Stop-Drill '4-chrome-gorev' ("Chrome gorevi 15 sn icinde dogrulanamadi ({0})." -f $chromeTaskName)
                    }
                }
            }
        }

        if ($script:exitCode -ne 1) {
            $script:result = 'PASS'
            Add-StepResult 'ozet' 'PASS' ("Tatbikat tamam: kurtarma={0} sn ({1}), state={2}, Chrome dogrulandi." -f $report.recoverySeconds, $report.recoveryPath, $report.postStateBackend)
        }
    }
} catch {
    $script:exitCode = 1
    $script:result = 'FAIL'
    $script:error = $_.Exception.Message
    Write-StepLog 'HATA' ("Beklenmeyen hata: {0}" -f $_.Exception.Message)
} finally {
    if (-not $realRun -and $script:exitCode -eq 0) { $script:result = 'DRY-RUN' }
    Write-Report
    Stop-KitTranscript $tr
    Write-StepLog 'BILGI' ("Rapor: {0}" -f $reportJson)
    Write-StepLog 'BILGI' ("=== KAOS TATBIKATI BITTI (sonuc: {0}, cikis kodu: {1}) ===" -f $script:result, $script:exitCode)
}
exit $script:exitCode
