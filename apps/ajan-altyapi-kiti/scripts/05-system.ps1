param(
    [switch]$Unattended,
    # v3.1: Sysinternals Autologon artik varsayilan olarak indirilmez/acilmaz (LSA Secrets + kilitsiz masaustu riski).
    # Yalnizca fiziksel olarak guvenli makinede bilerek acmak icin -EnableAutologon verin.
    [switch]$EnableAutologon
)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'system'
$failed = $false
try {
    Write-Host "=== SISTEM: guc, Chrome, watchdog (v3.1) ===" -ForegroundColor Cyan
    if (-not (Test-IsAdmin)) { throw "Bu adim yonetici hakki ister. apply.ps1 uzerinden calistir." }
    $s = Get-Settings
    $label = $s.machine.label
    $root = Get-AgentRoot $s
    foreach ($d in @($root, "$root\runtime", "$root\logs", "$root\tools")) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
    Copy-Item -Path (Join-Path $kit 'runtime\*.ps1') -Destination (Join-Path $root 'runtime') -Force

    # --- Guc ayarlari (AC'de uyku/hibernate/ekran/disk kapanmasin) ---
    foreach ($setting in @('standby-timeout-ac', 'hibernate-timeout-ac', 'monitor-timeout-ac', 'disk-timeout-ac')) {
        $o = & powercfg /change $setting 0 2>&1
        if ($LASTEXITCODE -eq 0) { Write-Host ("[OK] powercfg /change " + $setting + " 0") }
        else { Write-Host ("[UYARI] powercfg /change {0} 0: {1}" -f $setting, ($o | Out-String).Trim()) -ForegroundColor Yellow }
    }

    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $chrome = Find-Chrome

    # --- Chrome oturum acilinca normal yetkiyle baslasin (--restore-last-session) ---
    if ($s.features.chromeAutoStart -eq $false) {
        Write-Host "[BILGI] Profilde chromeAutoStart kapali; Chrome gorevi yazilmadi."
    } elseif ($chrome) {
        try {
            $act = New-ScheduledTaskAction -Execute $chrome -Argument '--restore-last-session'
            $trg = New-ScheduledTaskTrigger -AtLogOn -User $user
            try { $trg.Delay = 'PT15S' } catch {}
            $prn = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
            $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 1)
            $taskName = Get-TaskName 'Chrome' $s
            Register-ScheduledTask -TaskName $taskName -Action $act -Trigger $trg -Principal $prn -Settings $set -Force -ErrorAction Stop | Out-Null
            Write-Host ("[OK] Gorev: {0} (oturum acilinca normal yetkiyle Chrome)" -f $taskName)
        } catch {
            Write-Host ("[UYARI] Chrome gorevi yazilamadi: " + $_.Exception.Message) -ForegroundColor Yellow
        }
    } else {
        Write-Host "[UYARI] chrome.exe bulunamadi; Chrome gorevi atlandi." -ForegroundColor Yellow
    }

    # --- Watchdog gorevi (v3.1: suresiz repetition, 3650 gun siniri kaldirildi) ---
    $wdScript = Join-Path $root 'runtime\agent-watchdog.ps1'
    if (Test-Path -LiteralPath $wdScript) {
        try {
            $interval = [int]$s.watchdog.intervalMinutes
            if ($interval -lt 1) { $interval = 5 }
            $taskName = Get-TaskName 'Watchdog' $s
            $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}"' -f $wdScript)
            $t1 = New-ScheduledTaskTrigger -AtLogOn -User $user
            try { $t1.Delay = 'PT1M' } catch {}
            $t2 = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) -RepetitionInterval (New-TimeSpan -Minutes $interval)
            $prn = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
            $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
            Register-ScheduledTask -TaskName $taskName -Action $act -Trigger @($t1, $t2) -Principal $prn -Settings $set -Force -ErrorAction Stop | Out-Null
            Write-Host ("[OK] Gorev: {0} ({1} dakikada bir, suresiz, yukseltilmis)" -f $taskName, $interval)
        } catch {
            Write-Host ("[UYARI] Watchdog gorevi yazilamadi: " + $_.Exception.Message) -ForegroundColor Yellow
        }
    }

    # --- Autologon (v3.1: varsayilan KAPALI; yalniz -EnableAutologon ile acilir) ---
    if (-not $EnableAutologon) {
        Write-Host "[BILGI] Sysinternals Autologon atlandi (v3.1 guvenlik varsayilani: kilitsiz masaustu ve LSA Secrets riski)." -ForegroundColor Yellow
        Write-Host "        Gercekten 7/24 fiziksel guvenli makinede gerekirse: scripts\05-system.ps1 -EnableAutologon"
    } else {
        Write-Host ""
        Write-Host "--- OTOMATIK OTURUM ACMA (Autologon - opt-in) ---" -ForegroundColor Yellow
        Write-Host "[UYARI] Autologon Windows parolasini LSA Secrets icinde saklar ve acilista masaustunu kilitsiz acar." -ForegroundColor Yellow
        Write-Host "        Windows Hello PIN-only aciksa veya BitLocker baslangic PIN'i varsa Autologon tek basina yetmez."
        $toolsDir = Join-Path $root 'tools'
        $autoExe = $null
        $foundAuto = Get-ChildItem -LiteralPath $toolsDir -Filter 'Autologon*.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($foundAuto) { $autoExe = $foundAuto.FullName }
        if (-not $autoExe) {
            try {
                $zip = Join-Path $env:TEMP 'Autologon.zip'
                Invoke-WebRequest -Uri 'https://download.sysinternals.com/files/Autologon.zip' -OutFile $zip -UseBasicParsing -ErrorAction Stop
                Expand-Archive -LiteralPath $zip -DestinationPath $toolsDir -Force
                $foundAuto = Get-ChildItem -LiteralPath $toolsDir -Filter 'Autologon*.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($foundAuto) { $autoExe = $foundAuto.FullName }
            } catch {
                Write-Host ("[UYARI] Autologon indirilemedi: " + $_.Exception.Message) -ForegroundColor Yellow
            }
        }
        if ($autoExe) {
            if (-not $Unattended) {
                Write-Host "Autologon penceresi aciliyor: kullanici adi (or. BILGISAYAR\kullanici) ve Windows parolani gir, Enable tikla."
                Start-Process -FilePath $autoExe -Wait
                Write-Host "[BILGI] Autologon penceresi kapandi."
            } else {
                Write-Host "[BILGI] Unattended: Autologon GUI atlandi. Elle calistir: $autoExe"
            }
        } else {
            Write-Host "[UYARI] Autologon indirilemedi; elle: https://learn.microsoft.com/sysinternals/downloads/autologon" -ForegroundColor Yellow
        }
    }

    Write-Host ""
    Write-Host ("--- ELLE YAPILACAKLAR (sistem - {0}) ---" -f $label) -ForegroundColor Cyan
    Write-Host "1) BIOS/UEFI: 'AC Power Loss / Restore on AC Power Loss' = Power On (elektrik gelince PC kendiliginden acilsin)."
    Write-Host "2) Telefonundan kumanda edilen akilli priz veya WoL (scripts\wake-on-lan.ps1) hazirla."
    Write-Host "3) Chrome: Ayarlar > Baslangicta > 'Kaldigin yerden devam et' sec; gerekli sekmeleri (or. WhatsApp Web) sabitle."
    Write-Host "4) Windows Update > Gelismis: etkin saatleri ayarla. BitLocker acilista PIN istiyorsa not al."
    Write-Host "5) WhatsApp Web: telefondan 'Bagli cihazlar > Cihaz bagla' ile esle; telefonu 14 gunde bir kullan."
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
    $failed = $true
} finally {
    Stop-KitTranscript $tr
    if (-not $Unattended) { Read-Host "Bu pencereyi kapatmak icin Enter" | Out-Null }
}
if ($failed) { exit 1 } else { exit 0 }
