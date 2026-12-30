# AJAN ALTYAPI KITI - restic yedegi (Z6)
# Amac: ajan kokunu (%LOCALAPPDATA%\<agentRootName>\{settings.json,state,artifacts})
#       ve OpenCode kullanici ayarlarini (~\.config\opencode) sifreli, artimli ve
#       offsite bir restic reposuna yedeklemek. 3-2-1-1-0 hedefi:
#       3 kopya, 2 farkli medya, 1 offsite, 1 degistirilemez (immutable), 0 hatali yedek.
# Varsayilan hedef sayilar (kurumca netlesene kadar): RPO 24 saat (gunluk yedek), RTO 4 saat.
#
# ON SARTLAR (env degiskenleri - gizli degerleri buraya YAZMAYIN, dosya/ortamdan verin):
#   $env:RESTIC_REPOSITORY   = 's3:https://<s3-endpoint>/<bucket>/ajan-<pc>' (veya yerel yol)
#   $env:RESTIC_PASSWORD_FILE = '<sifre-dosyasinin-tam-yolu>'  (sifre dosyasi git'e GIREMEZ; bkz. .gitignore secrets/)
#   Alternatif: $env:RESTIC_PASSWORD (ortamda) desteklenir; komut satirindan -PasswordFile/-Repository de verilebilir.
#   Repo parolasi kaybolursa yedekler KURTARILAMAZ; parolayi DPAPI/secrets altinda saklayip yedek-disinda da tutun.
#
# S3 OBJECT LOCK NOTU:
#   Hedef S3 bucket'inda versiyonlama + Object Lock (Compliance modu) acik olmali ve retention
#   suresi (orn. 30-90 gun) dolmadan nesneler silinemez/kisaltilamaz; bu, ransomware'e karsi
#   "silinen yedek de silinemez" katmani saglar. Restic'in kendi kilitleri (lock dosyasi) runbook'ta
#   unutulmamali: cok uzun kalan stale lock'lar 'restic unlock' ile temizlenir.
#   Aylik izole restore tatbikati takvimde olmali; restore edilemeyen yedek yedek degildir.
#
# RESTORE ADIMLARI (yeni PC / kurtarma):
#   1) Yeni makinede restic'i kurun: winget install --id restic.restic --exact
#   2) Ortam degiskenlerini ayni degerlerle set edin (RESTIC_REPOSITORY / RESTIC_PASSWORD_FILE).
#   3) Dogrula: restic snapshots          (repo ve parola dogru mu?)
#   4) restic check                        (repo tutarliligi; ilk kurulumda 1 kez)
#   5) Geri yukle (ornek, hedef gecici klasor):
#        restic restore latest --target "$env:LOCALAPPDATA\restore-ajan"
#      (restic yollari oldugu gibi geri acar; settings.json/state/artifacts ve
#       ~\.config\opencode altindaki yollar hedef altinda ayni yapida bulunur)
#   6) Dosyalari yerine koyun: %LOCALAPPDATA%\<agentRootName>\{settings.json,state,artifacts}
#      ve ~\.config\opencode; stale pid dosyalari (state\*.pid) varsa silin.
#   7) Kontrol duzlemini yeniden baslatin ve 'ajanctl doctor' ile dogrulayin.
#   8) Telefon el ile baglanma provasi icin: docs\TELEFON-KURULUM.md
#
# Kullanim:
#   .\scripts\backup-restic.ps1                        # gunluk yedek
#   .\scripts\backup-restic.ps1 -ApplyRetention        # yedek + retention (7 gunluk/4 haftalik/6 aylik sakla)
#   .\scripts\backup-restic.ps1 -Init                  # repo henuz yoksa 'restic init' (yalniz ilk seferde)
#   .\scripts\backup-restic.ps1 -InstallTask           # haftalik gorev kurar: <taskPrefix>-Backup (Pazar 03:00, -ApplyRetention ile)
#   .\scripts\backup-restic.ps1 -Restore -SnapshotId latest -RestoreTarget "$env:LOCALAPPDATA\restore-ajan"
#                                                      # snapshot geri aclimi (interactive'de EVET onayi ister; unattended icin -Force)
#   .\scripts\backup-restic.ps1 -InstallTask -DryRun   # DRY-RUN: gorevi YAZMAZ; gorev adi/action/trigger/principal/settings + calistirilacak komutu raporlar
#   .\scripts\backup-restic.ps1 -Restore -DryRun -SnapshotId latest -RestoreTarget "$env:LOCALAPPDATA\restore-ajan"
#                                                      # DRY-RUN: klasor olusturmaz, restic restore CAGIRMAZ, EVET sormaz; plani raporlar
#   .\scripts\backup-restic.ps1 -DryRun [-ApplyRetention] [-Init]  # DRY-RUN: backup/init/forget CAGIRMAZ; kapsam + planlanan komutlari raporlar
#
# DRY-RUN NOTU (S1 dogrulama): -DryRun hicbir mutasyon yapmaz (gorev yazilmaz, klasor olusturulmaz,
#   restic backup/restore/init/forget calistirilmaz). Eksik on sartlar (restic yok, RESTIC_REPOSITORY /
#   RESTIC_PASSWORD_FILE tanimsiz/yok) DryRun'da [UYARI] olarak raporlanir ve plan yine yazdirilir;
#   gercek kosumda ayni eksikler [HATA] ile durdurur. Restore oncesi once '-Restore -DryRun' ile
#   snapshot/hedefi gozden gecirin; gercek restore ayrica 'restic snapshots' dogrulamasindan sonra kosulur.

[CmdletBinding()]
param(
    # Bos birakilirsa lib.ps1 uzerinden settings.json'daki agentRootName okunur; bulunamazsa 'AjanInfra'.
    [string]$AgentRootName = '',
    # Bos birakilirsa $env:RESTIC_REPOSITORY kullanilir.
    [string]$Repository = '',
    # Bos birakilirsa $env:RESTIC_PASSWORD_FILE (yoksa $env:RESTIC_PASSWORD) kullanilir.
    [string]$PasswordFile = '',
    [string[]]$ExtraPaths = @(),
    [switch]$ApplyRetention,
    [switch]$Init,
    # Haftalik zamanlanmis gorev kurulumu (<settings.taskPrefix>-Backup, Pazar 03:00). Gorev kurulup cikilir; yedek alinmaz.
    [switch]$InstallTask,
    # Geri yukleme modu: -SnapshotId + -RestoreTarget ile 'restic restore' cagrilir (oncesinde interactive onay).
    [switch]$Restore,
    [string]$SnapshotId = 'latest',
    [string]$RestoreTarget = '',
    # Interactive onayi atlar (yalniz unattended/otomasyon icin; elle kosumda EVET onayi beklenir).
    [switch]$Force,
    # Kuru calisma: gorev yazmadan / restic cagirmadan / klasor acmadan plani raporla (S1 dogrulama).
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

function Write-Fail([string]$Msg, [int]$Code = 2) {
    Write-Host "[HATA] $Msg" -ForegroundColor Red
    exit $Code
}

# 1) restic var mi?
#    DryRun'da eksiklik yalniz [UYARI] (plan yine raporlanir); gercek kosumda [HATA] ile durulur.
$resticCmd = Get-Command restic -ErrorAction SilentlyContinue
if (-not $resticCmd) {
    if ($DryRun) {
        Write-Host "[UYARI][DryRun] restic bulunamadi. Gercek kosum oncesi kurulum: winget install --id restic.restic --exact" -ForegroundColor Yellow
        $restic = 'restic'
    } else {
        Write-Fail "restic bulunamadi. Kurulum: winget install --id restic.restic --exact"
    }
} else {
    $restic = $resticCmd.Source
}

# 2) Repo / parola env kontrolleri (DryRun'da eksikler [UYARI], gercek kosumda [HATA])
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

# 3) agentRootName cozumu: parametre > settings.json (lib.ps1) > env > varsayilan
#    taskPrefix de ayni settings'ten okunur (-InstallTask gorev adi icin); bulunamazsa 'AjanInfra'.
$taskPrefix = 'AjanInfra'
if (-not $AgentRootName) {
    $lib = Join-Path $PSScriptRoot 'lib.ps1'
    if (Test-Path -LiteralPath $lib) {
        try {
            . $lib
            $s = Get-Settings
            if ($s -and $s.agentRootName) { $AgentRootName = $s.agentRootName }
            if ($s -and $s.taskPrefix) { $taskPrefix = $s.taskPrefix }
        } catch {
            Write-Host ("[UYARI] settings.json okunamadi ({0}); varsayilan agent kokune dusuluyor." -f $_.Exception.Message) -ForegroundColor Yellow
        }
    }
}
if (-not $AgentRootName) { $AgentRootName = $env:AJAN_AGENT_ROOT_NAME }
if (-not $AgentRootName) { $AgentRootName = 'AjanInfra' }
if ($taskPrefix -eq 'AjanInfra') {
    # Parametreyle agentRootName verildiginde de taskPrefix'i settings'ten dene (gorev adi dogru olsun).
    $lib = Join-Path $PSScriptRoot 'lib.ps1'
    if (Test-Path -LiteralPath $lib) {
        try {
            . $lib
            $s2 = Get-Settings
            if ($s2 -and $s2.taskPrefix) { $taskPrefix = $s2.taskPrefix }
        } catch {}
    }
}

# 3b) (Istege bagli) haftalik yedek gorevi kurulumu: <taskPrefix>-Backup (Pazar 03:00, retention dahil)
if ($InstallTask) {
    $taskName = "{0}-Backup" -f $taskPrefix
    $scriptPath = $PSCommandPath
    if (-not $scriptPath) { $scriptPath = $MyInvocation.MyCommand.Path }
    if (-not $scriptPath -or -not (Test-Path -LiteralPath $scriptPath)) {
        Write-Fail "Bu scriptin yolu bulunamadi; gorev kurulamadi."
    }
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    try {
        $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -ApplyRetention' -f $scriptPath)
        $trg = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At '03:00'
        $prn = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $setTask = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
        if ($DryRun) {
            # Gorev nesneleri bellege kuruldu (parametre baglama dogrulandi); Register-ScheduledTask CAGIRILMAZ.
            Write-Host "[DryRun] Zamanlanmis gorev YAZILMADI. Yazilacak gorev:" -ForegroundColor Yellow
            Write-Host ("  TaskName  : {0}" -f $taskName)
            Write-Host ("  Execute   : {0}" -f $act.Execute)
            Write-Host ("  Argument  : {0}" -f $act.Arguments)
            Write-Host "  Trigger   : Weekly Sunday 03:00"
            Write-Host ("  Principal : UserId={0} LogonType=Interactive RunLevel=Limited" -f $user)
            Write-Host "  Settings  : AllowStartIfOnBatteries DontStopIfGoingOnBatteries StartWhenAvailable ExecutionTimeLimit=02:00:00 MultipleInstances=IgnoreNew"
            Write-Host ("  Script    : {0}" -f $scriptPath)
            Write-Host "  Not       : Gorev, RESTIC_REPOSITORY / RESTIC_PASSWORD_FILE kullanici ortam degiskenlerini okur; gercek kosum oncesi tanimli olduklarini dogrulayin (Get-ChildItem Env:RESTIC_*)" -ForegroundColor DarkGray
            exit 0
        }
        Register-ScheduledTask -TaskName $taskName -Action $act -Trigger $trg -Principal $prn -Settings $setTask -Force -ErrorAction Stop | Out-Null
    } catch {
        Write-Fail ("Zamanlanmis gorev yazilamadi ({0}): {1}" -f $taskName, $_.Exception.Message) 1
    }
    Write-Host ("Haftalik yedek gorevi kuruldu: {0} (Pazar 03:00, -ApplyRetention ile calisir)" -f $taskName) -ForegroundColor Green
    Write-Host "Not: Gorev, RESTIC_REPOSITORY / RESTIC_PASSWORD_FILE kullanici ortam degiskenlerini okur; tanimli olduklarini dogrulayin (Get-ChildItem Env:RESTIC_*)" -ForegroundColor DarkGray
    exit 0
}

# 3c) (Istege bagli) restore modu: snapshot'i hedefe geri ac (interactive'de EVET onayi)
if ($Restore) {
    if (-not $RestoreTarget) {
        Write-Fail "-Restore icin -RestoreTarget gerekli. Ornek: -Restore -SnapshotId latest -RestoreTarget `"`$env:LOCALAPPDATA\restore-ajan`""
    }
    if (-not $SnapshotId) { $SnapshotId = 'latest' }
    if ($DryRun) {
        # Klasor olusturulmaz, EVET sorulmaz, restic restore CAGIRILMAZ; yalniz plan raporlanir.
        Write-Host "[DryRun] Restore YAPILMADI. Planlanan restore:" -ForegroundColor Yellow
        Write-Host ("  Snapshot     : {0}" -f $SnapshotId)
        Write-Host ("  RestoreTarget: {0}" -f $RestoreTarget)
        Write-Host ("  Komut        : {0} restore {1} --target {2}" -f $restic, $SnapshotId, $RestoreTarget)
        Write-Host "  Not          : Gercek restore oncesi 'restic snapshots' ile snapshot dogrulayin; sonra interactive EVET (veya unattended -Force) ile kosun. Dosyalari yerine koyma: bkz. RESTORE ADIMLARI 6-7." -ForegroundColor DarkGray
        exit 0
    }
    $isInteractive = $false
    try { $isInteractive = [Environment]::UserInteractive } catch {}
    if ($isInteractive -and -not $Force) {
        Write-Host ("RESTORE: snapshot={0} -> hedef={1}" -f $SnapshotId, $RestoreTarget) -ForegroundColor Yellow
        Write-Host "Dosyalar bu hedefe geri acilacak; hedefin icinde varolan dosyalarin uzerine yazilabilir." -ForegroundColor Yellow
        $ans = $null
        try { $ans = Read-Host "Devam etmek icin EVET yazin (iptal icin Enter'a basin)" } catch {
            Write-Fail ("Etkilesimli onay alinamadi ({0}); unattended ise -Force kullanin." -f $_.Exception.Message)
        }
        if ($ans -ne 'EVET') {
            Write-Host "Restore iptal edildi (onay verilmedi)." -ForegroundColor Yellow
            exit 2
        }
    }
    try { New-Item -ItemType Directory -Force -Path $RestoreTarget | Out-Null } catch {}
    & $restic restore $SnapshotId --target $RestoreTarget
    if ($LASTEXITCODE -ne 0) {
        Write-Fail ("restic restore basarisiz (cikis kodu {0})." -f $LASTEXITCODE) 1
    }
    Write-Host ("Restore tamamlandi: snapshot={0} hedef={1}" -f $SnapshotId, $RestoreTarget) -ForegroundColor Green
    Write-Host "Sonraki adim: dosyalari yerine koyun (bkz. dosya basindaki RESTORE ADIMLARI 6-7); stale state\*.pid varsa silin." -ForegroundColor DarkGray
    exit 0
}

# 4) Yedek kapsami
$agentRoot = Join-Path $env:LOCALAPPDATA $AgentRootName
$paths = @(
    (Join-Path $agentRoot 'settings.json'),
    (Join-Path $agentRoot 'state'),
    (Join-Path $agentRoot 'artifacts'),
    (Join-Path $env:USERPROFILE '.config\opencode')
)
if ($ExtraPaths) { $paths += $ExtraPaths }

$existing = @()
foreach ($p in $paths) {
    if (Test-Path -LiteralPath $p) { $existing += $p }
    else { Write-Host ("[UYARI] Yol yok, yedegi atlanacak: {0}" -f $p) -ForegroundColor Yellow }
}
if ($existing.Count -eq 0) {
    if ($DryRun) {
        Write-Host ("[UYARI][DryRun] Yedeklenecek yol bulunamadi (yukaridaki uyarilara bakin); planlanan yollar: {0}" -f ($paths -join '; ')) -ForegroundColor Yellow
        Write-Host "[DryRun] Yedek YAPILMADI (kapsam bos)." -ForegroundColor Yellow
        exit 0
    }
    Write-Fail "Yedeklenecek yol bulunamadi (yukaridaki uyarilara bakin)."
}

Write-Host ("restic: {0}" -f $restic) -ForegroundColor DarkGray
Write-Host ("repo  : {0}" -f $Repository) -ForegroundColor DarkGray
Write-Host ("kapsam: {0}" -f ($existing -join '; ')) -ForegroundColor DarkGray

if ($DryRun) {
    # restic init/backup/forget/snapshots CAGIRILMAZ; yalniz planlanan komutlar raporlanir.
    $tagHostDry = "host-{0}" -f ($env:COMPUTERNAME -replace '[^A-Za-z0-9_-]', '-')
    Write-Host "[DryRun] Yedek YAPILMADI. Planlanan komutlar:" -ForegroundColor Yellow
    if ($Init) { Write-Host ("  {0} init" -f $restic) }
    Write-Host ("  {0} backup --tag ajan-altyapi --tag {1} --exclude=*.pid --exclude=*.log {2}" -f $restic, $tagHostDry, ($existing -join ' '))
    Write-Host ("  {0} snapshots --last 1" -f $restic)
    if ($ApplyRetention) { Write-Host ("  {0} forget --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune" -f $restic) }
    exit 0
}

# 5) (Istege bagli) repo ilk kurulum
if ($Init) {
    Write-Host "restic init calistiriliyor (repo yoksa olusturulur)..." -ForegroundColor Yellow
    & $restic init
    if ($LASTEXITCODE -ne 0) { Write-Fail ("restic init basarisiz (cikis kodu {0})." -f $LASTEXITCODE) 1 }
}

# 6) Yedek
$tagHost = "host-{0}" -f ($env:COMPUTERNAME -replace '[^A-Za-z0-9_-]', '-')
$backupArgs = @('backup', '--tag', 'ajan-altyapi', '--tag', $tagHost, '--exclude=*.pid', '--exclude=*.log') + $existing
& $restic @backupArgs
if ($LASTEXITCODE -ne 0) {
    Write-Fail ("restic backup basarisiz (cikis kodu {0})." -f $LASTEXITCODE) 1
}

# 7) (Istege bagli) retention: eski snapshot'lari buda (silme yalniz retention politikasina gore)
if ($ApplyRetention) {
    Write-Host "Retention uygulaniyor: gunluk 7, haftalik 4, aylik 6 saklanacak..." -ForegroundColor Yellow
    & $restic forget --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune
    if ($LASTEXITCODE -ne 0) {
        Write-Fail ("restic forget basarisiz (cikis kodu {0})." -f $LASTEXITCODE) 1
    }
}

& $restic snapshots --last 1
Write-Host "Yedek tamamlandi." -ForegroundColor Green
exit 0
