# HajjBot-WebPanel Windows Scheduled Task Kurulumu & Restart Araci (v2.23.0)
# Amac: Web Panel'in (http://127.0.0.1:8765) agent oturumu bitince olmesini engellemek
# ve Windows oturumu acildiginda + hata aninda otomatik baslamasini saglamak.
param(
    [switch]$Restart,
    [switch]$StatusOnly
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$taskName = 'HajjBot-WebPanel'
$launcher = Join-Path $root 'scripts\Start-WebPanel.ps1'
$port = 8765
$healthUrl = "http://127.0.0.1:$port/api/health"

function Test-Health {
    try {
        $r = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
        return ($r -and $r.ok -eq $true)
    } catch {
        return $false
    }
}

function Get-ListenPid {
    $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return [int]$c.OwningProcess }
    return 0
}

function Stop-PanelListeners {
    $existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($existing -and $existing.State -eq 'Running') {
        Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 400
    }
    for ($i = 0; $i -lt 5; $i++) {
        $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        if (-not $conns) { break }
        foreach ($c in $conns) {
            if ($c.OwningProcess -gt 4) {
                Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
            }
        }
        Start-Sleep -Milliseconds 300
    }
}

$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($StatusOnly) {
    $out = [ordered]@{
        ok = (Test-Health)
        task_name = $taskName
        task_installed = ($null -ne $task)
        task_state = if ($task) { [string]$task.State } else { 'NotInstalled' }
        port_open = (Get-ListenPid) -gt 0
        pid = (Get-ListenPid)
    }
    $out | ConvertTo-Json -Compress
    exit 0
}

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "Start-WebPanel.ps1 bulunamadi: $launcher"
}

$installedViaTask = $false
$installError = $null
try {
    $userId = "$env:USERDOMAIN\$env:USERNAME"
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$launcher`"" -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $userId
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    $principal = New-ScheduledTaskPrincipal -UserId $userId -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'HajjBot Web Panel (127.0.0.1:8765) — 7/24 OS-kalici sunucu' -Force | Out-Null
    $installedViaTask = $true
} catch {
    $installError = $_.Exception.Message
}

if ($Restart) {
    Stop-PanelListeners
}

$startedMethod = 'none'
if (-not (Test-Health)) {
    if ($installedViaTask) {
        Start-ScheduledTask -TaskName $taskName
        $startedMethod = 'scheduled_task'
    } else {
        # Fallback: WMI Win32_Process.Create (Job Object disinda tamamen bagimsiz surec)
        $cmdLine = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$launcher`""
        $wmiRes = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmdLine; CurrentDirectory = $root }
        $startedMethod = "wmi_detached_rc_$($wmiRes.ReturnValue)"
    }
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 350
        if (Test-Health) { break }
    }
} else {
    $startedMethod = 'already_healthy'
}

$taskAfter = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$healthy = Test-Health
$listenPid = Get-ListenPid
$res = [ordered]@{
    ok = $healthy
    task_name = $taskName
    task_installed = ($null -ne $taskAfter)
    task_state = if ($taskAfter) { [string]$taskAfter.State } else { 'NotInstalled' }
    started_method = $startedMethod
    install_error = $installError
    pid = $listenPid
    url = "http://127.0.0.1:$port"
}
$res | ConvertTo-Json -Compress
if (-not $healthy) { exit 1 }
exit 0
