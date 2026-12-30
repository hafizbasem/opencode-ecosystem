# AJAN ALTYAPI KITI - ortak yardimcilar (v3.1, profil tabanli)
# Windows PowerShell 5.1 ve PowerShell 7 uyumlu, ASCII-only.

$script:OfficeKitRoot = Split-Path -Parent $PSScriptRoot

$secretStorePath = Join-Path $PSScriptRoot 'secret-store.ps1'
if (Test-Path -LiteralPath $secretStorePath) { . $secretStorePath }

function Get-KitRoot {
    return $script:OfficeKitRoot
}

function Get-KitVersion {
    $vf = Join-Path (Get-KitRoot) 'VERSION'
    if (Test-Path -LiteralPath $vf) {
        try {
            $v = (Get-Content -LiteralPath $vf -Raw -ErrorAction Stop).Trim()
            if ($v) { return $v }
        } catch {}
    }
    return '3.1.0'
}

function Refresh-Path {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $parts = @()
    if ($m) { $parts += $m }
    if ($u) { $parts += $u }
    $env:Path = ($parts -join ';')
}

function Test-IsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $pr = New-Object Security.Principal.WindowsPrincipal($id)
    return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-SettingsPath {
    if ($env:AJAN_SETTINGS_PATH) { return $env:AJAN_SETTINGS_PATH }
    $prof = if ($env:AJAN_PROFILE) { $env:AJAN_PROFILE } else { 'work' }
    return (Join-Path (Get-KitRoot) ("rendered\{0}\runtime\settings.json" -f $prof))
}

# Bu bilgisayarin hostname'ini profiles/*.json icindeki machine.hostname alanlariyla eslestirir.
function Find-ProfileForHost {
    param([string]$HostName = '')
    if (-not $HostName) { $HostName = $env:COMPUTERNAME }
    if (-not $HostName) { $HostName = [System.Net.Dns]::GetHostName() }
    $hostLower = $HostName.Trim().ToLowerInvariant()
    $profDir = Join-Path (Get-KitRoot) 'profiles'
    $known = @()
    $unclaimed = @()
    $matchedProfile = $null
    $matchedLabel = $null
    if (Test-Path -LiteralPath $profDir) {
        $files = @(Get-ChildItem -LiteralPath $profDir -Filter '*.json' -File |
            Where-Object { -not $_.Name.StartsWith('_') -and -not $_.Name.EndsWith('.schema.json') } |
            Sort-Object Name)
        foreach ($f in $files) {
            try {
                $obj = Get-Content -LiteralPath $f.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
                $pName = if ($obj.profile) { [string]$obj.profile } else { [System.IO.Path]::GetFileNameWithoutExtension($f.Name) }
                $mHost = if ($obj.machine -and $obj.machine.hostname) { ([string]$obj.machine.hostname).Trim() } else { '' }
                $mLabel = if ($obj.machine -and $obj.machine.label) { [string]$obj.machine.label } else { $pName.ToUpperInvariant() }
                $known += [pscustomobject]@{ Profile = $pName; Label = $mLabel; Hostname = $mHost }
                if ($mHost -and $mHost.ToLowerInvariant() -eq $hostLower) {
                    $matchedProfile = $pName
                    $matchedLabel = $mLabel
                } elseif (-not $mHost) {
                    $unclaimed += $pName
                }
            } catch {}
        }
    }
    $suggested = if ($matchedProfile) { $matchedProfile } elseif ($unclaimed.Count -gt 0) { $unclaimed[0] } else { 'work' }
    return [pscustomobject]@{
        HostName         = $HostName
        Matched          = [bool]$matchedProfile
        Profile          = $matchedProfile
        Label            = $matchedLabel
        SuggestedProfile = $suggested
        Unclaimed        = $unclaimed
        Known            = $known
    }
}

function Get-Settings {
    $p = Get-SettingsPath
    if (-not (Test-Path -LiteralPath $p)) {
        throw ("settings.json bulunamadi: {0}. Once apply.ps1 calistir (profil render edilsin)." -f $p)
    }
    return (Get-Content -LiteralPath $p -Raw -Encoding UTF8 | ConvertFrom-Json)
}

function Get-AgentRoot {
    param($Settings)
    if (-not $Settings) { $Settings = Get-Settings }
    return (Join-Path $env:LOCALAPPDATA $Settings.agentRootName)
}

function Get-TaskName {
    param([string]$Suffix, $Settings)
    if (-not $Settings) { $Settings = Get-Settings }
    return ("{0}-{1}" -f $Settings.taskPrefix, $Suffix)
}

# Modulo bias'siz kriptografik rastgele parola uretici (rejection sampling + Dispose).
function New-RandomPassword {
    param([int]$Length = 48)
    if ($Length -lt 1) { return '' }
    $chars = [char[]]((48..57) + (65..90) + (97..122))
    $alphabetLen = $chars.Length
    $limit = [int](256 - (256 % $alphabetLen))
    $sb = New-Object System.Text.StringBuilder($Length)
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $buf = New-Object byte[] ($Length * 2)
        while ($sb.Length -lt $Length) {
            $rng.GetBytes($buf)
            foreach ($b in $buf) {
                if ($b -lt $limit) {
                    [void]$sb.Append($chars[$b % $alphabetLen])
                    if ($sb.Length -ge $Length) { break }
                }
            }
        }
    } finally {
        $rng.Dispose()
    }
    return $sb.ToString()
}

# Ek PowerShell sureci (Start-Job) acmadan hafif zaman asimli alt surec calistirici.
function Invoke-ProcessWithTimeout {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string]$Arguments = '',
        [int]$TimeoutMs = 10000
    )
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = $Arguments
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    try {
        [void]$proc.Start()
        $outTask = $proc.StandardOutput.ReadToEndAsync()
        $errTask = $proc.StandardError.ReadToEndAsync()
        $done = $proc.WaitForExit($TimeoutMs)
        if (-not $done) {
            try { $proc.Kill() } catch {}
            return [pscustomobject]@{ TimedOut = $true; ExitCode = -1; StdOut = ''; StdErr = '' }
        }
        $stdout = ''
        $stderr = ''
        try { if ($outTask.Wait(2000)) { $stdout = [string]$outTask.Result } } catch {}
        try { if ($errTask.Wait(1000)) { $stderr = [string]$errTask.Result } } catch {}
        return [pscustomobject]@{ TimedOut = $false; ExitCode = $proc.ExitCode; StdOut = $stdout; StdErr = $stderr }
    } finally {
        try { if (-not $proc.HasExited) { $proc.Kill() } } catch {}
        try { $proc.Dispose() } catch {}
    }
}

function Find-OpenCode {
    $cands = New-Object System.Collections.Generic.List[string]
    try {
        $cmds = Get-Command opencode -All -ErrorAction SilentlyContinue
        foreach ($c in $cmds) { if ($c.Source) { $cands.Add($c.Source) } }
    } catch {}
    $cands.Add((Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop\opencode-cli.exe'))
    $cands.Add((Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop\opencode.exe'))
    $cands.Add((Join-Path $env:LOCALAPPDATA 'Programs\opencode\opencode.exe'))
    $cands.Add((Join-Path $env:APPDATA 'npm\opencode.cmd'))
    $cands.Add((Join-Path $env:APPDATA 'npm\opencode.exe'))
    $cands.Add((Join-Path $env:USERPROFILE '.opencode\bin\opencode.exe'))
    foreach ($p in $cands) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    return $null
}

function Find-Node {
    try {
        $c = Get-Command node -ErrorAction SilentlyContinue
        if ($c -and $c.Source -and (Test-Path -LiteralPath $c.Source)) { return $c.Source }
    } catch {}
    foreach ($p in @((Join-Path $env:ProgramFiles 'nodejs\node.exe'), (Join-Path $env:LOCALAPPDATA 'Programs\nodejs\node.exe'))) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    return $null
}

function Find-Browse {
    try {
        $cmds = Get-Command browse -All -ErrorAction SilentlyContinue
        foreach ($c in $cmds) { if ($c.Source -and (Test-Path -LiteralPath $c.Source)) { return $c.Source } }
    } catch {}
    $c1 = Join-Path $env:USERPROFILE '.local\bin\browse.exe'
    if (Test-Path -LiteralPath $c1) { return $c1 }
    $c2 = Join-Path $env:APPDATA 'npm\browse.cmd'
    if (Test-Path -LiteralPath $c2) { return $c2 }
    $c3 = Join-Path $env:APPDATA 'npm\browse.ps1'
    if (Test-Path -LiteralPath $c3) { return $c3 }
    return $null
}

function Find-Chrome {
    $list = @(
        (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe'),
        (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
    )
    foreach ($p in $list) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    return $null
}

function Start-KitTranscript {
    param([string]$LogDir, [string]$Name)
    try {
        $p = Join-Path $LogDir ($Name + '.log')
        if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue }
        Start-Transcript -Path $p -ErrorAction Stop | Out-Null
        return $true
    } catch {
        return $false
    }
}

function Stop-KitTranscript {
    param($On)
    if ($On) {
        try { Stop-Transcript -ErrorAction SilentlyContinue | Out-Null } catch {}
    }
}
