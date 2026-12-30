# AJAN ALTYAPI KITI - guncelleme raporu (I3, v3.1)
# Amac: OpenCode, Node, uv, browse, Chrome ve winget guncellemelerini SALT-OKUNUR raporlamak.
# Hicbir seyi otomatik guncellemez; bakim penceresinde kullanici karariyla uygulanir.
# Windows PowerShell 5.1 ve PowerShell 7 uyumlu, ASCII-only.

[CmdletBinding()]
param(
    [int]$MaxItems = 30,
    [switch]$SkipWinget
)

$ErrorActionPreference = 'Continue'

if ($MaxItems -lt 1) {
    Write-Host "[HATA] -MaxItems en az 1 olmali." -ForegroundColor Red
    exit 2
}

. (Join-Path $PSScriptRoot 'lib.ps1')
Refresh-Path

function Get-FirstLine([string]$Text) {
    if ([string]::IsNullOrWhiteSpace($Text)) { return $null }
    foreach ($line in ($Text -split "`r?`n")) {
        $t = $line.Trim()
        if (-not [string]::IsNullOrWhiteSpace($t)) { return $t }
    }
    return $null
}

$agentRoot = $null
try { $agentRoot = Get-AgentRoot } catch { $agentRoot = Join-Path $env:LOCALAPPDATA 'AjanInfra' }

Write-Host ("[BILGI] Guncelleme raporu (v{0} / I3) - salt rapor, hicbir sey guncellenmez." -f (Get-KitVersion))
Write-Host ("  Tarih: {0}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Write-Host ("  Host : {0}" -f $env:COMPUTERNAME)
Write-Host ""

# --- 1) OpenCode surumu (%LOCALAPPDATA%\<agentRootName>\opencode-path.txt > Find-OpenCode) ---
Write-Host "== OpenCode =="
$ocExe = $null
if ($agentRoot) {
    $pathFile = Join-Path $agentRoot 'opencode-path.txt'
    if (Test-Path -LiteralPath $pathFile) {
        $cand = (Get-Content -LiteralPath $pathFile -ErrorAction SilentlyContinue | Select-Object -First 1)
        if ($cand) { $cand = $cand.Trim() }
        if ($cand -and (Test-Path -LiteralPath $cand)) { $ocExe = $cand }
    }
}
if (-not $ocExe) { $ocExe = Find-OpenCode }
if ($ocExe) {
    try {
        $ocVer = Get-FirstLine (& $ocExe '--version' 2>&1 | Out-String)
        if ($ocVer) {
            Write-Host ("  [OK] opencode surumu: {0}" -f $ocVer)
            Write-Host ("       Yol: {0}" -f $ocExe)
        } else {
            Write-Host ("  [UYARI] opencode bulundu ama surum okunamadi: {0}" -f $ocExe)
        }
    } catch {
        Write-Host ("  [UYARI] opencode surumu okunamadi ({0}): {1}" -f $ocExe, $_.Exception.Message)
    }
} else {
    Write-Host "  [UYARI] opencode bulunamadi (kurulum: winget install --id Anomaly.OpenCode.Desktop --exact)."
}
Write-Host ""

# --- 2) Temel araclar (Node, uv, browse, Tailscale, Chrome) ---
Write-Host "== Temel Araclar =="
$nodeExe = Find-Node
if ($nodeExe) {
    $nv = Get-FirstLine (& $nodeExe '--version' 2>&1 | Out-String)
    Write-Host ("  [OK] Node     : {0} ({1})" -f $nv, $nodeExe)
} else { Write-Host "  [UYARI] Node bulunamadi." }

$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
if ($uvCmd) {
    $uvv = Get-FirstLine (& $uvCmd.Source '--version' 2>&1 | Out-String)
    Write-Host ("  [OK] uv       : {0} ({1})" -f $uvv, $uvCmd.Source)
} else { Write-Host "  [UYARI] uv bulunamadi." }

$bExe = Find-Browse
if ($bExe) {
    $bv = Get-FirstLine (& $bExe '--version' 2>&1 | Out-String)
    Write-Host ("  [OK] browse   : {0} ({1})" -f $(if ($bv) { $bv } else { 'kurulu' }), $bExe)
} else { Write-Host "  [UYARI] browse bulunamadi." }

$tsCmd = Get-Command tailscale -ErrorAction SilentlyContinue
if ($tsCmd) {
    $tsv = Get-FirstLine (& $tsCmd.Source 'version' 2>&1 | Out-String)
    Write-Host ("  [OK] Tailscale: {0}" -f $tsv)
} else { Write-Host "  [UYARI] Tailscale bulunamadi." }

$chrome = Find-Chrome
if ($chrome) {
    try {
        $info = (Get-Item -LiteralPath $chrome).VersionInfo
        $cver = if ([string]::IsNullOrWhiteSpace($info.FileVersion)) { $info.ProductVersion } else { $info.FileVersion }
        Write-Host ("  [OK] Chrome   : {0} ({1})" -f $cver, $chrome)
    } catch {
        Write-Host ("  [UYARI] Chrome bulundu ama surum okunamadi: {0}" -f $chrome)
    }
} else { Write-Host "  [UYARI] Chrome bulunamadi." }
Write-Host ""

# --- 3) winget upgrade ozeti (LISTELEME; kurulum yok) ---
Write-Host "== winget guncelleme ozeti =="
if ($SkipWinget) {
    Write-Host "  [BILGI] -SkipWinget verildi, winget adimi atlandi."
    Write-Host ""
    exit 0
}
$wingetCmd = Get-Command 'winget' -ErrorAction SilentlyContinue
if (-not $wingetCmd) {
    Write-Host "  [UYARI] winget bulunamadi; guncelleme ozeti atlandi."
    Write-Host ""
    exit 0
}
try {
    $raw = (& $wingetCmd.Source 'upgrade' '--accept-source-agreements' '--disable-interactivity' 2>&1 | Out-String)
    $exitCode = $LASTEXITCODE
} catch {
    Write-Host ("  [UYARI] winget calistirilamadi: {0}" -f $_.Exception.Message)
    Write-Host ""
    exit 0
}

$rows = @()
$footer = $null
$seenHeader = $false
$seenSeparator = $false
foreach ($line in ($raw -split "`r?`n")) {
    $t = $line.Trim()
    if ([string]::IsNullOrWhiteSpace($t)) { continue }
    if ($t -match '^\d+(\.\d+)?%\s*$') { continue }
    if ($t -match '^\d+\s+upgrades?\s+available\.?$') { $footer = $t; continue }
    if ($t -match '^\d+\s+packages?\(s\)\s+have\s+version\s+numbers') { continue }
    if ($t -match '^[Nn]o\s+installed\s+package|^No\s+upgrade') { $footer = $t; continue }
    if (-not $seenHeader) {
        if ($t -match '^Name\s+Id\s+') { $seenHeader = $true }
        continue
    }
    if (-not $seenSeparator) {
        if ($t -match '^[-=\s]+$' -and $t.Contains('-')) { $seenSeparator = $true }
        continue
    }
    $rows += $t
}

if ($rows.Count -gt 0) {
    $kitFocus = @($rows | Where-Object { $_ -match '(?i)Anomaly\.OpenCode|OpenJS\.NodeJS|astral-sh\.uv|Tailscale\.Tailscale|RustDesk\.RustDesk|Google\.Chrome|restic\.restic' })
    if ($kitFocus.Count -gt 0) {
        Write-Host ("  [KIT ONCELIKLI] {0} kit paketinde guncelleme mevcut:" -f $kitFocus.Count) -ForegroundColor Yellow
        foreach ($kf in $kitFocus) { Write-Host ("    * {0}" -f $kf) -ForegroundColor Yellow }
    }
    $shown = @($rows | Select-Object -First $MaxItems)
    Write-Host ("  [BILGI] Toplam {0} pakette guncelleme gorunuyor (exit={1}):" -f $rows.Count, $exitCode)
    foreach ($r in $shown) { Write-Host ("    {0}" -f $r) }
    if ($rows.Count -gt $MaxItems) {
        Write-Host ("    ... +{0} satir gizlendi (tam liste icin: winget upgrade)" -f ($rows.Count - $MaxItems))
    }
    if ($footer) { Write-Host ("  [BILGI] winget dipnotu: {0}" -f $footer) }
} elseif ($footer) {
    Write-Host ("  [OK] winget: {0}" -f $footer)
} elseif ($exitCode -ne 0) {
    $first = Get-FirstLine $raw
    Write-Host ("  [UYARI] winget upgrade ozeti alinamadi (exit={0}){1}" -f $exitCode, $(if ($first) { ": $first" } else { "" }))
} else {
    Write-Host "  [BILGI] winget raporunda satir yok (guncelleme beklenmiyor)."
}
Write-Host "  [BILGI] Hatirlatma: hicbir paket otomatik guncellenmedi (bakim penceresinde kullanici karariyla)."
Write-Host ""

exit 0
