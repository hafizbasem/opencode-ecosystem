# AJAN ALTYAPI KITI - restic restore tatbikati (Z6/S1 devami, Tur 6 D6)
# Amac: en son snapshot'i gecici hedefe geri acip dosya listesi + SHA256 ile
#       orijinallerle karsilastirmak. "Restore edilemeyen yedek yedek degildir."
# Varsayilan hedef: %TEMP%\ajan-restore-drill-<tarih> (yyyyMMdd-HHmmss)
#   Orijinallere DOKUNULMAZ (yalniz okunur / hash'lenir); geri acma yalniz hedefedir.
#   Gecici hedef SILINMEZ: script bitince yolu yazdirir, silme kullanicinin isidir.
#
# ON SARTLAR (backup-restic.ps1 ile ayni env):
#   $env:RESTIC_REPOSITORY   = 's3:https://<s3-endpoint>/<bucket>/ajan-<pc>' (veya yerel yol)
#   $env:RESTIC_PASSWORD_FILE = '<sifre-dosyasinin-tam-yolu>'  (sifre dosyasi git'e GIREMEZ)
#   Alternatif: $env:RESTIC_PASSWORD (ortamda) desteklenir; parametreyle de verilebilir.
#
# KULLANIM:
#   .\scripts\restore-drill.ps1 -DryRun        # PLAN: restic CAGRILMAZ, klasor OLUSTURULMAZ
#   .\scripts\restore-drill.ps1                # GERCEK tatbikat (en son snapshot + karsilastirma)
#   .\scripts\restore-drill.ps1 -SnapshotId latest -RestoreTarget "C:\...\hedef"
#   .\scripts\restore-drill.ps1 -ReportPath "C:\...\rapor.txt"   # rapor yolu (varsayilan: <hedef>\restore-drill-raporu.txt)
#
# DAVRANIS:
#   - restic yoksa: net rapor (kurulum komutu + plan) yazdirilir ve exit 0 ile cikilir
#     (dry gibi davranir; hicbir klasor olusturulmaz). Bu, restic'siz makinelerde de
#     tatbikat planinin gozden gecirilmesini saglar.
#   - -DryRun: restic hicbir sekilde cagrilmaz; snapshot dogrulama dahil tum adimlar plan olarak yazdirilir.
#   - Gercek kosum: once 'restic snapshots --last 1' ile repo/snapshot dogrulanir, sonra
#     'restic restore <id> --target <hedef>' calistirilir; ardindan dosya listesi + SHA256
#     karsilastirmasi yapilir ve rapor dosyasi uretilir. Hedef SILINMEZ.
#   - Karsilastirma kapsami yedekle aynidir: ajan koku {settings.json, state, artifacts}
#     ve ~\.config\opencode; *.pid / *.log harictir (backup dislamasiyla ayni).
#   - Canli state yedek sonrasi degismis olabilir; bu yuzden farklar [UYARI] olarak
#     raporlanir ancak tatbikat tamamlandiysa exit 0 donulur. Altyapi hatalari
#     (repo erisilemez, snapshot yok, restore basarisiz) exit 1 doner.
#
# SONRAKI ADIMLAR (gercek kurtarmada): dosyalari yerine koyun (bkz. backup-restic.ps1
#   RESTORE ADIMLARI 6-7), stale state\*.pid varsa silin, 'ajanctl doctor' ile dogrulayin.

[CmdletBinding()]
param(
    # Bos birakilirsa lib.ps1 uzerinden settings.json'daki agentRootName okunur; bulunamazsa 'AjanInfra'.
    [string]$AgentRootName = '',
    # Bos birakilirsa $env:RESTIC_REPOSITORY kullanilir.
    [string]$Repository = '',
    # Bos birakilirsa $env:RESTIC_PASSWORD_FILE (yoksa $env:RESTIC_PASSWORD) kullanilir.
    [string]$PasswordFile = '',
    [string]$SnapshotId = 'latest',
    # Bos birakilirsa %TEMP%\ajan-restore-drill-<tarih> kullanilir.
    [string]$RestoreTarget = '',
    # Bos birakilirsa <hedef>\restore-drill-raporu.txt kullanilir.
    [string]$ReportPath = '',
    # Kuru calisma: restic cagrilmadan plani raporla (klasor olusturmaz).
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

function Write-Fail([string]$Msg, [int]$Code = 1) {
    Write-Host "[HATA] $Msg" -ForegroundColor Red
    exit $Code
}

function Get-RelativePathCompat([string]$Root, [string]$Path) {
    $r = $Root.TrimEnd('\')
    if ($Path.StartsWith($r, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $Path.Substring($r.Length).TrimStart('\')
    }
    return [System.IO.Path]::GetFileName($Path)
}

function Get-ScopedFiles([string]$Root, [string]$KeyPrefix) {
    # Root altindaki dosyalari *.pid/*.log haric listeler; her kayit: Original + Key (son ek eslesmesi icin).
    $list = @()
    if (-not (Test-Path -LiteralPath $Root)) { return $list }
    $item = Get-Item -LiteralPath $Root
    $files = @()
    if ($item.PSIsContainer) {
        $files = @(Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction SilentlyContinue |
                   Where-Object { $_.Extension -notin @('.pid', '.log') })
    } else {
        $files = @($item)
    }
    foreach ($f in $files) {
        $rel = Get-RelativePathCompat $Root $f.FullName
        $list += [PSCustomObject]@{
            Original = $f.FullName
            Rel      = $rel
            Key      = ("{0}\{1}" -f $KeyPrefix, $rel)
        }
    }
    return $list
}

# 1) agentRootName cozumu: parametre > settings.json (lib.ps1) > env > varsayilan
if (-not $AgentRootName) {
    $lib = Join-Path $PSScriptRoot 'lib.ps1'
    if (Test-Path -LiteralPath $lib) {
        try {
            . $lib
            $s = Get-Settings
            if ($s -and $s.agentRootName) { $AgentRootName = $s.agentRootName }
        } catch {
            Write-Host ("[UYARI] settings.json okunamadi ({0}); varsayilan agent kokune dusuluyor." -f $_.Exception.Message) -ForegroundColor Yellow
        }
    }
}
if (-not $AgentRootName) { $AgentRootName = $env:AJAN_AGENT_ROOT_NAME }
if (-not $AgentRootName) { $AgentRootName = 'AjanInfra' }

$agentRoot = Join-Path $env:LOCALAPPDATA $AgentRootName
$configRoot = Join-Path $env:USERPROFILE '.config\opencode'

# 2) Hedef cozumu: parametre > %TEMP%\ajan-restore-drill-<tarih>
if (-not $RestoreTarget) {
    $tempRoot = $env:TEMP
    if (-not $tempRoot) { $tempRoot = [System.IO.Path]::GetTempPath() }
    $RestoreTarget = Join-Path $tempRoot ("ajan-restore-drill-{0}" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
}
if (-not $SnapshotId) { $SnapshotId = 'latest' }
if (-not $ReportPath) { $ReportPath = Join-Path $RestoreTarget 'restore-drill-raporu.txt' }

# 3) Plan ozeti (restic yoksa ve DryRun'da aynen yazdirilir)
function Write-Plan([bool]$ResticYok) {
    Write-Host "Planlanan tatbikat adimlari:" -ForegroundColor Yellow
    Write-Host ("  Snapshot     : {0}" -f $SnapshotId)
    Write-Host ("  Hedef        : {0}  (gecici; script SILMEZ, silme kullanicinin)" -f $RestoreTarget)
    Write-Host ("  Rapor        : {0}" -f $ReportPath)
    Write-Host ("  1) restic snapshots --last 1   (repo/snapshot dogrulama)")
    Write-Host ("  2) restic restore {0} --target {1}" -f $SnapshotId, $RestoreTarget)
    Write-Host "  3) Dosya listesi + SHA256 karsilastirmasi (orijinaller: ajan koku settings.json/state/artifacts + ~\.config\opencode; *.pid/*.log haric)"
    Write-Host "  4) Rapor dosyasi uret; gecici hedefi SILME, yolu yazdir"
    if ($ResticYok) {
        Write-Host "  Kurulum      : winget install --id restic.restic --exact"
    }
}

# 4) restic var mi? Yoksa net rapor + exit 0 (dry gibi davran; klasor olusturma).
$resticCmd = Get-Command restic -ErrorAction SilentlyContinue
if (-not $resticCmd) {
    $tag = if ($DryRun) { '[UYARI][DryRun]' } else { '[RAPOR]' }
    Write-Host ("{0} restic bulunamadi. Gercek tatbikat icin kurulum: winget install --id restic.restic --exact" -f $tag) -ForegroundColor Yellow
    Write-Host "Hicbir klasor olusturulmadi, restic cagrilmadi; asagidaki plan restic kurulunca aynen uygulanacak." -ForegroundColor DarkGray
    Write-Plan $true
    exit 0
}
$restic = $resticCmd.Source

# 5) Repo / parola env kontrolleri (DryRun'da eksikler [UYARI], gercek kosumda [HATA])
if (-not $Repository) { $Repository = $env:RESTIC_REPOSITORY }
if (-not $Repository) {
    if ($DryRun) {
        Write-Host "[UYARI][DryRun] RESTIC_REPOSITORY tanimli degil. Ornek: `$env:RESTIC_REPOSITORY = 's3:https://<endpoint>/<bucket>/ajan-<pc>'" -ForegroundColor Yellow
        $Repository = '<RESTIC_REPOSITORY tanimsiz>'
    } else {
        Write-Fail "RESTIC_REPOSITORY tanimli degil. Ornek: `$env:RESTIC_REPOSITORY = 's3:https://<endpoint>/<bucket>/ajan-<pc>'"
    }
} else {
    $env:RESTIC_REPOSITORY = $Repository
}

if (-not $PasswordFile) { $PasswordFile = $env:RESTIC_PASSWORD_FILE }
if ($PasswordFile) {
    if (-not (Test-Path -LiteralPath $PasswordFile)) {
        if ($DryRun) {
            Write-Host ("[UYARI][DryRun] RESTIC_PASSWORD_FILE yolu bulunamadi: {0}" -f $PasswordFile) -ForegroundColor Yellow
        } else {
            Write-Fail ("RESTIC_PASSWORD_FILE yolu bulunamadi: {0}" -f $PasswordFile)
        }
    } else {
        $env:RESTIC_PASSWORD_FILE = $PasswordFile
    }
} elseif (-not $env:RESTIC_PASSWORD) {
    if ($DryRun) {
        Write-Host "[UYARI][DryRun] RESTIC_PASSWORD_FILE (veya RESTIC_PASSWORD) tanimli degil. Sifreyi dosyada tutun; git'e koymayin." -ForegroundColor Yellow
    } else {
        Write-Fail "RESTIC_PASSWORD_FILE (veya RESTIC_PASSWORD) tanimli degil. Sifreyi dosyada tutun; git'e koymayin."
    }
}

# 6) DryRun: plan yazdir, cik (restic CAGRILMAZ, klasor OLUSTURULMAZ)
if ($DryRun) {
    Write-Host "[DryRun] Tatbikat YAPILMADI. Hedef ve rapor yolu yalniz planda gosterildi." -ForegroundColor Yellow
    Write-Host ("  restic       : {0}" -f $restic) -ForegroundColor DarkGray
    Write-Host ("  repo         : {0}" -f $Repository) -ForegroundColor DarkGray
    Write-Plan $false
    exit 0
}

# 7) Gercek tatbikat
$targetExisted = Test-Path -LiteralPath $RestoreTarget
try { New-Item -ItemType Directory -Force -Path $RestoreTarget | Out-Null } catch {
    Write-Fail ("Hedef klasor olusturulamadi ({0}): {1}" -f $RestoreTarget, $_.Exception.Message)
}
if ($targetExisted) {
    Write-Host ("[UYARI] Hedef zaten vardi, restore uzerine yazilabilir: {0}" -f $RestoreTarget) -ForegroundColor Yellow
}
$reportDir = Split-Path -Parent $ReportPath
if ($reportDir -and -not (Test-Path -LiteralPath $reportDir)) {
    try { New-Item -ItemType Directory -Force -Path $reportDir | Out-Null } catch {}
}

Write-Host ("restic: {0}" -f $restic) -ForegroundColor DarkGray
Write-Host ("repo  : {0}" -f $Repository) -ForegroundColor DarkGray
Write-Host ("hedef : {0}" -f $RestoreTarget) -ForegroundColor DarkGray

Write-Host "Repo/snapshot dogrulaniyor (restic snapshots --last 1)..." -ForegroundColor Yellow
$snapOut = @(& $restic snapshots --last 1 2>&1)
if ($LASTEXITCODE -ne 0) {
    Write-Fail ("'restic snapshots' basarisiz (cikis kodu {0}). RESTIC_REPOSITORY / RESTIC_PASSWORD_FILE degerlerini ve ag baglantisini dogrulayin; elle: restic snapshots" -f $LASTEXITCODE)
}
$snapOut | ForEach-Object { Write-Host ("  {0}" -f $_) }

Write-Host ("Snapshot geri aciliyor: {0} -> {1}" -f $SnapshotId, $RestoreTarget) -ForegroundColor Yellow
& $restic restore $SnapshotId --target $RestoreTarget
if ($LASTEXITCODE -ne 0) {
    Write-Fail ("restic restore basarisiz (cikis kodu {0}). Hedef bosaltildi sayilmaz; {1} altinda kalanlari gozden gecirin." -f $LASTEXITCODE, $RestoreTarget)
}
Write-Host "Restore tamamlandi; dosya listesi + SHA256 karsilastirmasi yapiliyor..." -ForegroundColor Yellow

# 7a) Orijinal kapsam (yedekle ayni): settings.json + state + artifacts + .config\opencode; *.pid/*.log haric
$originals = @()
$originals += Get-ScopedFiles (Join-Path $agentRoot 'settings.json') $AgentRootName
$originals += Get-ScopedFiles (Join-Path $agentRoot 'state') $AgentRootName
$originals += Get-ScopedFiles (Join-Path $agentRoot 'artifacts') $AgentRootName
$originals += Get-ScopedFiles $configRoot '.config\opencode'

$restoredFiles = @(Get-ChildItem -LiteralPath $RestoreTarget -Recurse -File -ErrorAction SilentlyContinue |
                   Where-Object { $_.FullName -ne $ReportPath })

$okList = @(); $diffList = @(); $missingList = @(); $errList = @()
$matchedRestored = @{}
foreach ($o in $originals) {
    # Restic yolu oldugu gibi geri acar: once surucusuz dogrudan yolu dene, sonra son-ek aramasi.
    $direct = Join-Path $RestoreTarget ($o.Original -creplace '^[A-Za-z]:\\', '')
    $hit = $null
    if (Test-Path -LiteralPath $direct) {
        $hit = Get-Item -LiteralPath $direct
    } else {
        $suffix = '\' + $o.Key.ToLower()
        $candidates = @($restoredFiles | Where-Object { $_.FullName.ToLower().EndsWith($suffix) } | Sort-Object FullName)
        if ($candidates.Count -gt 0) { $hit = $candidates[0] }
    }
    if (-not $hit) {
        $missingList += ("{0}  (snapshot'ta bulunamadi)" -f $o.Original)
        continue
    }
    $matchedRestored[$hit.FullName] = $true
    try {
        $hOrig = (Get-FileHash -LiteralPath $o.Original -Algorithm SHA256 -ErrorAction Stop).Hash
        $hRest = (Get-FileHash -LiteralPath $hit.FullName -Algorithm SHA256 -ErrorAction Stop).Hash
    } catch {
        $errList += ("OKUNAMADI: {0} ({1})" -f $o.Original, $_.Exception.Message)
        continue
    }
    if ($hOrig -eq $hRest) {
        $okList += ("{0}  sha256={1}" -f $o.Original, $hOrig)
    } else {
        $diffList += ("{0}  orijinal={1} restored={2}" -f $o.Original, $hOrig, $hRest)
    }
}

$onlyRestored = @($restoredFiles | Where-Object { -not $matchedRestored.ContainsKey($_.FullName) } |
                  ForEach-Object { $_.FullName } | Sort-Object)

# 7b) Rapor (konsol + dosya)
$tarih = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
$lines = @()
$lines += "AJAN ALTYAPI KITI - restic restore tatbikat raporu"
$lines += ("Tarih     : {0}" -f $tarih)
$lines += ("Host      : {0}" -f $env:COMPUTERNAME)
$lines += ("restic    : {0}" -f $restic)
$lines += ("repo      : {0}" -f $Repository)
$lines += ("snapshot  : {0}" -f $SnapshotId)
$lines += ("hedef     : {0}  (SILINMEDI; silme kullanicinin gorevi)" -f $RestoreTarget)
$lines += ("ajan koku : {0}" -f $agentRoot)
$lines += ""
$lines += "restic snapshots --last 1 ciktisi:"
foreach ($l in $snapOut) { $lines += ("  {0}" -f $l) }
$lines += ""
$lines += ("Ozet: OK={0} FARKLI={1} EKSIK(snapshot'ta yok)={2} OKUNAMADI={3} YALNIZ-RESTORED={4} (orijinal toplam={5}, restored toplam={6})" -f $okList.Count, $diffList.Count, $missingList.Count, $errList.Count, $onlyRestored.Count, $originals.Count, $restoredFiles.Count)
$lines += "Not: FARKLI/EKSIK canli state'in yedek sonrasi degismesiyle aciklanabilir; her dosyayi tek tek gozden gecirin."
$lines += ""
$lines += "== OK (sha256 eslesiyor) =="
if ($okList.Count -eq 0) { $lines += "  (yok)" } else { foreach ($x in $okList) { $lines += ("  {0}" -f $x) } }
$lines += "== FARKLI (sha256 uyusmuyor) =="
if ($diffList.Count -eq 0) { $lines += "  (yok)" } else { foreach ($x in $diffList) { $lines += ("  {0}" -f $x) } }
$lines += "== EKSIK (orijinal var, snapshot'ta yok) =="
if ($missingList.Count -eq 0) { $lines += "  (yok)" } else { foreach ($x in $missingList) { $lines += ("  {0}" -f $x) } }
$lines += "== OKUNAMADI (hash alinamadi) =="
if ($errList.Count -eq 0) { $lines += "  (yok)" } else { foreach ($x in $errList) { $lines += ("  {0}" -f $x) } }
$lines += "== YALNIZ-RESTORED (snapshot'ta var, orijinalde yok; ilk 50) =="
if ($onlyRestored.Count -eq 0) { $lines += "  (yok)" } else {
    $onlyRestored | Select-Object -First 50 | ForEach-Object { $lines += ("  {0}" -f $_) }
    if ($onlyRestored.Count -gt 50) { $lines += ("  ... (toplam {0}; tam liste icin hedefi gozden gecirin)" -f $onlyRestored.Count) }
}
$lines += ""
$lines += ("Gecici hedef SILINMEDI: {0}" -f $RestoreTarget)
$lines += "Silme (isiniz bittikten sonra): Remove-Item -Recurse -Force <yukaridaki yol>"
$lines += "Gercek kurtarma: bkz. backup-restic.ps1 RESTORE ADIMLARI 6-7 (dosyalari yerine koyun, stale pid silin, ajanctl doctor)."

$reportText = ($lines -join "`r`n")
try {
    Set-Content -LiteralPath $ReportPath -Value $reportText -Encoding UTF8
} catch {
    Write-Fail ("Rapor dosyasi yazilamadi ({0}): {1}" -f $ReportPath, $_.Exception.Message)
}

$reportText -split "`r`n" | ForEach-Object { Write-Host $_ }
Write-Host ""
Write-Host "[TAMAMLANDI] Tatbikat raporu yazildi." -ForegroundColor Green
Write-Host ("  Rapor dosya : {0}" -f $ReportPath)
Write-Host ("  Gecici hedef: {0}  (SILINMEDI - isiniz bittikten sonra siz silin)" -f $RestoreTarget) -ForegroundColor Yellow
if ($diffList.Count -gt 0 -or $missingList.Count -gt 0 -or $errList.Count -gt 0) {
    Write-Host ("[UYARI] FARKLI={0} EKSIK={1} OKUNAMADI={2} - canli state degisimi olabilir; raporu dosya dosya gozden gecirin." -f $diffList.Count, $missingList.Count, $errList.Count) -ForegroundColor Yellow
}
exit 0
