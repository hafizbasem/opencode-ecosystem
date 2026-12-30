# AJAN ALTYAPI KITI v3.2 - Sifir-Sir Tasinabilir Aktarim Paketi Olusturucu
# Amac: Kiti bu PC'den (sahsi base laptop) baska bir PC'ye (is PC) tasirken
#       hicbir sirrin (DPAPI token, parola, .env), logun veya gecici dosyanin
#       pakete girmemesini garantilemek + SHA256SUMS.txt + IS-PC-KURULUM.txt uretmek.
# Kullanim:
#   .\scripts\export-kit.ps1
#   .\scripts\export-kit.ps1 -Zip
#   .\scripts\export-kit.ps1 -OutDir "D:\COMPUTERUSEAGENT\transfer\AJAN-ALTYAPI-KITI-v3.2.0-IS-PC" -Zip -ZipOnly
[CmdletBinding()]
param(
    [string]$OutDir = '',
    [switch]$Zip,
    [switch]$ZipOnly
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lib.ps1')
Refresh-Path

$kit = Get-KitRoot
$node = Find-Node
if (-not $node) { throw "Node.js bulunamadi. export-kit.ps1 icin Node 24+ gerekir." }

$ctl = Join-Path $kit 'src\bin\ajanctl.mjs'
if (-not (Test-Path -LiteralPath $ctl)) { throw ("ajanctl bulunamadi: " + $ctl) }

if ($ZipOnly) { $Zip = $true }
$cleanOutDir = if ($OutDir -and $OutDir.Trim()) { $OutDir.Trim() } else { '' }
if ($cleanOutDir -and (Test-Path -LiteralPath $cleanOutDir)) {
    Remove-Item -LiteralPath $cleanOutDir -Recurse -Force
}

$argsList = @($ctl, 'bundle', '--kit-root', $kit)
if ($cleanOutDir) {
    $argsList += @('--out', $cleanOutDir)
}

Write-Host ("=== SIFIR-SIR AKTARIM PAKETI (v{0}) ===" -f (Get-KitVersion)) -ForegroundColor Cyan
$rawOut = (& $node @argsList 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0) {
    Write-Host $rawOut -ForegroundColor Red
    exit 1
}

$info = $rawOut | ConvertFrom-Json
Write-Host ("[OK] Klasor hazir    : {0}" -f $info.outDir) -ForegroundColor Green
Write-Host ("[OK] Dosya sayisi    : {0} (sir taramasi: TEMIZ)" -f $info.filesCopied) -ForegroundColor Green
Write-Host ("[OK] SHA256 manifest : {0}" -f $info.manifest)
Write-Host ("[OK] Is PC rehberi   : {0}" -f $info.guide)

if ($Zip) {
    $zipPath = $info.outDir + '.zip'
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    Compress-Archive -Path (Join-Path $info.outDir '*') -DestinationPath $zipPath -CompressionLevel Optimal -Force
    $zipHash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $zipSizeMb = [Math]::Round((Get-Item -LiteralPath $zipPath).Length / 1MB, 2)
    # ZIP icerik ve sifir-sir son dogrulamasi
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $za = [System.IO.Compression.ZipFile]::OpenRead($zipPath)
    try {
        $entryCount = $za.Entries.Count
        $badEntries = @($za.Entries | Where-Object { $_.FullName -cmatch '(^|[\\/])(secrets|logs|backups|node_modules|\.git|transfer)([\\/]|$)|\.env$|\.bak-|\.pid$|\.db$' })
    } finally {
        $za.Dispose()
    }
    if ($badEntries.Count -gt 0) {
        Remove-Item -LiteralPath $zipPath -Force -ErrorAction SilentlyContinue
        throw ("ZIP dogrulamasi basarisiz (hassas/gecici dosya tespit edildi): " + (($badEntries | ForEach-Object { $_.FullName }) -join ', '))
    }
    $shaFile = $zipPath + '.sha256'
    Set-Content -LiteralPath $shaFile -Value ("{0}  {1}" -f $zipHash, (Split-Path -Leaf $zipPath)) -Encoding ASCII
    Write-Host ("[OK] ZIP arsivi      : {0} ({1} MB, {2} oge, hassas=0)" -f $zipPath, $zipSizeMb, $entryCount) -ForegroundColor Green
    Write-Host ("[OK] ZIP SHA256      : {0} ({1})" -f $zipHash, $shaFile) -ForegroundColor DarkGray
    if ($ZipOnly) {
        Remove-Item -LiteralPath $info.outDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "[OK] Gecici klasor temizlendi (-ZipOnly)." -ForegroundColor DarkGray
    }
}

Write-Host ""
Write-Host "Is PC'ye tasidiktan sonra: BASLAT.cmd -> [7] (Tek tikla Yeni IS PC tam kurulumu: Tani + Kur + Dogrula)" -ForegroundColor Cyan
exit 0
