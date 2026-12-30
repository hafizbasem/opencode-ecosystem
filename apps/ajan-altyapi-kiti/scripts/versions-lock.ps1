# AJAN ALTYAPI KITI v3.2 - bilesen surum kilidi (Q6, A2 ile birlikte)
# Amac: referans makinedeki bilesen surumlerini versions.lock.json'a kilitlemek
#       ve sonradan ayni makinede -Check ile sapmayi (surum degisimi) yakalamak.
# v3.2: lib.ps1 (Find-OpenCode/Find-Browse/Find-Chrome) kullanir, winget UTF-8
#       mojibake'ini duzeltir, kullanilmayan bun'u kaldirir, UTF-8 BOM'suz yazar.
#
# KULLANIM:
#   .\scripts\versions-lock.ps1 -Generate
#   .\scripts\versions-lock.ps1 -Check
#   .\scripts\versions-lock.ps1 -Generate -LockPath <yol> -SkipWinget
#
# Exit kodlari: 0 = OK | 1 = fark var (veya lock yok) | 2 = kullanim hatasi

[CmdletBinding()]
param(
    [switch]$Generate,
    [switch]$Check,
    [string]$LockPath = '',
    [switch]$SkipWinget
)

$ErrorActionPreference = 'Stop'

if ($Generate -and $Check) {
    Write-Host "[HATA] -Generate ve -Check birlikte kullanilamaz; birini secin." -ForegroundColor Red
    exit 2
}
if (-not $Generate -and -not $Check) {
    Write-Host "[HATA] Bir mod secin: -Generate (lock uret) veya -Check (lock ile karsilastir)." -ForegroundColor Red
    Write-Host "  .\scripts\versions-lock.ps1 -Generate"
    Write-Host "  .\scripts\versions-lock.ps1 -Check"
    exit 2
}

$libPath = Join-Path $PSScriptRoot 'lib.ps1'
if (Test-Path -LiteralPath $libPath) {
    . $libPath
    Refresh-Path
}

if ([string]::IsNullOrWhiteSpace($LockPath)) {
    $repoRoot = Split-Path -Parent $PSScriptRoot
    $LockPath = Join-Path $repoRoot 'versions.lock.json'
}

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    $enc = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Text, $enc)
}

function Format-Value($Value) {
    if ($null -eq $Value) { return '(yok)' }
    return [string]$Value
}

function Get-FirstLine([string]$Text) {
    if ([string]::IsNullOrWhiteSpace($Text)) { return $null }
    foreach ($line in ($Text -split "`r?`n")) {
        $t = $line.Trim()
        if (-not [string]::IsNullOrWhiteSpace($t)) { return $t }
    }
    return $null
}

function Get-ExeVersion([string]$ExePath, [string[]]$VersionArgs) {
    if ([string]::IsNullOrWhiteSpace($ExePath)) { return $null }
    $resolved = $ExePath
    if (-not (Test-Path -LiteralPath $resolved)) {
        $cmd = Get-Command $ExePath -ErrorAction SilentlyContinue
        if ($null -eq $cmd) { return $null }
        $resolved = $cmd.Source
    }
    $ErrorActionPreference = 'Continue'
    try {
        $raw = (& $resolved @VersionArgs 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0) { return $null }
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = 'Stop'
    }
    return (Get-FirstLine $raw)
}

function Get-ChromeFileVersion {
    $chrome = $null
    if (Get-Command Find-Chrome -ErrorAction SilentlyContinue) { $chrome = Find-Chrome }
    if (-not $chrome -or -not (Test-Path -LiteralPath $chrome)) { return $null }
    try {
        $fv = (Get-Item -LiteralPath $chrome).VersionInfo.ProductVersion
        if (-not [string]::IsNullOrWhiteSpace($fv)) { return $fv.Trim() }
    } catch {}
    return $null
}

function Get-WingetLines {
    if ($SkipWinget) { return $null }
    $cmd = Get-Command 'winget' -ErrorAction SilentlyContinue
    if ($null -eq $cmd) { return $null }
    $prevOutEnc = $null
    $ErrorActionPreference = 'Continue'
    try {
        try {
            $prevOutEnc = [Console]::OutputEncoding
            [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
        } catch {}
        $raw = (& $cmd.Source 'list' '--accept-source-agreements' '--disable-interactivity' 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0) { return $null }
    } catch {
        return $null
    } finally {
        if ($null -ne $prevOutEnc) {
            try { [Console]::OutputEncoding = $prevOutEnc } catch {}
        }
        $ErrorActionPreference = 'Stop'
    }
    if ([string]::IsNullOrWhiteSpace($raw)) { return $null }
    $lines = @()
    $seenHeader = $false
    foreach ($line in ($raw -split "`r?`n")) {
        $t = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($t)) { continue }
        if ($t -match '^\d+(\.\d+)?%\s*$') { continue }
        if (-not $seenHeader -and $t -cmatch '^Name\s+Id\s+') { $seenHeader = $true }
        if (-not $seenHeader -and $raw -cmatch '(?m)^Name\s+Id\s+') { continue }
        $lines += $t
    }
    if ($lines.Count -eq 0) { return $null }
    return $lines
}

function Get-PackageLockInfo {
    $candidates = @(
        (Join-Path $PSScriptRoot '..\src\package-lock.json'),
        (Join-Path $PSScriptRoot '..\package-lock.json')
    )
    foreach ($candidate in $candidates) {
        $full = [System.IO.Path]::GetFullPath($candidate)
        if (Test-Path -LiteralPath $full) {
            $hash = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
            $rel = $full.Substring((Split-Path -Parent $PSScriptRoot).Length).TrimStart('\', '/') -replace '\\', '/'
            return [ordered]@{ path = $rel; sha256 = $hash }
        }
    }
    return $null
}

function New-Snapshot {
    $nodeExe = if (Get-Command Find-Node -ErrorAction SilentlyContinue) { Find-Node } else { 'node' }
    if (-not $nodeExe) { $nodeExe = 'node' }
    $ocExe = if (Get-Command Find-OpenCode -ErrorAction SilentlyContinue) { Find-OpenCode } else { 'opencode' }
    if (-not $ocExe) { $ocExe = 'opencode' }
    $brExe = if (Get-Command Find-Browse -ErrorAction SilentlyContinue) { Find-Browse } else { 'browse' }
    if (-not $brExe) { $brExe = 'browse' }
    $uvExe = 'uv'
    $localUv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (-not (Get-Command uv -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath $localUv)) { $uvExe = $localUv }

    $winMcpPin = $null
    try {
        if (Get-Command Get-Settings -ErrorAction SilentlyContinue) {
            $s = Get-Settings
            if ($s -and $s.desktop -and $s.desktop.version) { $winMcpPin = ('windows-mcp@' + [string]$s.desktop.version) }
        }
    } catch {}

    $components = [ordered]@{
        node       = Get-ExeVersion $nodeExe   @('-v')
        git        = Get-ExeVersion 'git'      @('--version')
        opencode   = Get-ExeVersion $ocExe     @('--version')
        uv         = Get-ExeVersion $uvExe     @('--version')
        browse     = Get-ExeVersion $brExe     @('--version')
        chrome     = Get-ChromeFileVersion
        python     = Get-ExeVersion 'python'   @('--version')
        tailscale  = Get-ExeVersion 'tailscale' @('version')
        windowsMcp = $winMcpPin
    }
    $packageLock = Get-PackageLockInfo
    $notes = @(
        'Q6 hash notu: bu repoda package-lock.json yoktur (src/package.json zero-dependency); npm integrity hash zorlanmiyor.',
        'package-lock.json eklenirse sha256 ozeti packageLock alanina yazilir ve -Check fark sayar.',
        'Lock referans makineye ozeldir; baska makinedeki -Check farklari beklenen davranistir.'
    )
    if ($null -ne $packageLock) {
        $notes = @(
            'package-lock.json bulundu; sha256 ozeti packageLock alanindadir (Q6).',
            'Lock referans makineye ozeldir; baska makinedeki -Check farklari beklenen davranistir.'
        )
    }
    $snapshot = [ordered]@{
        generatedAt = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
        generator   = 'scripts/versions-lock.ps1 (v3.2)'
        host        = [ordered]@{
            computerName = $env:COMPUTERNAME
            os           = [System.Environment]::OSVersion.VersionString
            arch         = $(if ($env:PROCESSOR_ARCHITECTURE) { $env:PROCESSOR_ARCHITECTURE } else { 'unknown' })
            psVersion    = $PSVersionTable.PSVersion.ToString()
        }
        components  = $components
        winget      = (Get-WingetLines)
        packageLock = $packageLock
        notes       = $notes
    }
    return $snapshot
}

if ($Generate) {
    $snapshot = New-Snapshot
    $parent = Split-Path -Parent $LockPath
    if (-not [string]::IsNullOrWhiteSpace($parent) -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $jsonOut = ($snapshot | ConvertTo-Json -Depth 5) + "`r`n"
    Write-Utf8NoBom $LockPath $jsonOut
    Write-Host "[OK] Surum kilidi yazildi (UTF-8 BOM'suz): $LockPath"
    foreach ($key in $snapshot.components.Keys) {
        Write-Host ("  {0,-11} {1}" -f $key, (Format-Value $snapshot.components[$key]))
    }
    if ($null -eq $snapshot.winget) {
        Write-Host "  winget      (yok/atlandi)"
    } else {
        Write-Host ("  winget      {0} satir" -f @($snapshot.winget).Count)
    }
    if ($null -eq $snapshot.packageLock) {
        Write-Host "  pack-lock   (yok - zero-dependency)"
    } else {
        Write-Host ("  pack-lock   {0} sha256={1}" -f $snapshot.packageLock.path, $snapshot.packageLock.sha256)
    }
    exit 0
}

# --- -Check modu ---
if (-not (Test-Path -LiteralPath $LockPath)) {
    Write-Host "[HATA] Lock dosyasi yok: $LockPath (once -Generate kosun)" -ForegroundColor Red
    exit 1
}

$lock = Get-Content -LiteralPath $LockPath -Raw -Encoding UTF8 | ConvertFrom-Json
$current = New-Snapshot
$diffs = @()

foreach ($key in $current.components.Keys) {
    $lockVal = $null
    if ($null -ne $lock.components) { $lockVal = $lock.components.$key }
    $curVal = $current.components[$key]
    if ([string]$lockVal -ne [string]$curVal) {
        $diffs += ("{0}: lock={1} suanki={2}" -f $key, (Format-Value $lockVal), (Format-Value $curVal))
    }
}
if ($null -ne $lock.components) {
    foreach ($prop in $lock.components.PSObject.Properties) {
        if (-not $current.components.Contains($prop.Name)) {
            $diffs += ("{0}: lock={1} suanki=(listede yok)" -f $prop.Name, (Format-Value $prop.Value))
        }
    }
}

$lockWinget = $null
if ($null -ne $lock.winget) { $lockWinget = @($lock.winget | ForEach-Object { [string]$_ }) }
$curWinget = $null
if ($null -ne $current.winget) { $curWinget = @($current.winget | ForEach-Object { [string]$_ }) }
if (($null -eq $lockWinget) -ne ($null -eq $curWinget)) {
    $diffs += ("winget: lock={0} suanki={1}" -f (Format-Value $(if ($null -eq $lockWinget) { $null } else { "$($lockWinget.Count) satir" })), (Format-Value $(if ($null -eq $curWinget) { $null } else { "$($curWinget.Count) satir" })))
} elseif ($null -ne $lockWinget -and $null -ne $curWinget) {
    $cmp = Compare-Object -ReferenceObject $lockWinget -DifferenceObject $curWinget
    if ($null -ne $cmp) {
        $removed = @($cmp | Where-Object { $_.SideIndicator -eq '<=' })
        $added = @($cmp | Where-Object { $_.SideIndicator -eq '=>' })
        $diffs += ("winget: lock'ta olup artik olmayan {0} satir (ilk ornekler):" -f $removed.Count)
        foreach ($r in ($removed | Select-Object -First 5)) { $diffs += "  - $($r.InputObject)" }
        $diffs += ("winget: su anda olup lock'ta olmayan {0} satir (ilk ornekler):" -f $added.Count)
        foreach ($a in ($added | Select-Object -First 5)) { $diffs += "  + $($a.InputObject)" }
    }
}

$lockSha = $null
if ($null -ne $lock.packageLock) { $lockSha = [string]$lock.packageLock.sha256 }
$curSha = $null
if ($null -ne $current.packageLock) { $curSha = [string]$current.packageLock.sha256 }
if ($lockSha -ne $curSha) {
    $diffs += ("packageLock: lock={0} suanki={1}" -f (Format-Value $lockSha), (Format-Value $curSha))
}

if ($diffs.Count -gt 0) {
    Write-Host ("[FARK] {0} fark bulundu (lock: {1}):" -f $diffs.Count, $LockPath)
    foreach ($d in $diffs) { Write-Host "  $d" }
    Write-Host "Guncellemek icin: .\scripts\versions-lock.ps1 -Generate"
    exit 1
}

$wingetInfo = if ($null -eq $curWinget) { 'winget yok/atlandi' } else { "winget $($curWinget.Count) satir" }
Write-Host "[OK] versions.lock ile uyumlu: $LockPath ($wingetInfo, packageLock: $(Format-Value $curSha))"
exit 0
