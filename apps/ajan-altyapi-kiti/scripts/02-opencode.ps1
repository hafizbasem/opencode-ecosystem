param([switch]$Unattended, [switch]$SkipTasks, [switch]$SyncServiceEnv)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'opencode'
$failed = $false
try {
    Refresh-Path
    Write-Host "=== OPENCODE SUNUCUSU (yukseltilmis, kalici) ===" -ForegroundColor Cyan
    if (-not (Test-IsAdmin)) { throw "Bu adim yonetici hakki ister. apply.ps1 uzerinden calistir." }
    $s = Get-Settings
    $label = $s.machine.label

    # --- OpenCode Desktop/CLI bul / kur (v3.1: resmi winget oncelikli) ---
    $oc = Find-OpenCode
    if (-not $oc) {
        Write-Host "OpenCode bulunamadi; resmi winget paketleri deneniyor (Anomaly.OpenCode.Desktop / Anomaly.OpenCode)..."
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            foreach ($pkgId in @('Anomaly.OpenCode.Desktop', 'Anomaly.OpenCode')) {
                & winget install --id $pkgId -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
                Refresh-Path
                $oc = Find-OpenCode
                if ($oc) { break }
            }
        }
        if (-not $oc -and (Get-Command npm -ErrorAction SilentlyContinue)) {
            Write-Host "winget ile bulunamadi; npm fallback deneniyor..."
            & npm install -g @opencode/cli 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
            Refresh-Path
            $oc = Find-OpenCode
        }
    }
    if (-not $oc) { throw "OpenCode CLI bulunamadi/kurulamadi. Kurulum: winget install --id Anomaly.OpenCode.Desktop --exact" }
    Write-Host ("[OK] OpenCode CLI: " + $oc)
    try { Write-Host ("Surum: " + (& $oc --version 2>&1 | Select-Object -First 1)) } catch {}

    # --- Runtime klasoru ---
    $root = Get-AgentRoot $s
    foreach ($d in @($root, "$root\runtime", "$root\secrets", "$root\logs", "$root\state", "$root\artifacts", "$root\tools")) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
    Set-Content -LiteralPath (Join-Path $root 'opencode-path.txt') -Value $oc -Encoding ASCII
    Set-Content -LiteralPath (Join-Path $root 'kit-root.txt') -Value $kit -Encoding ASCII
    Copy-Item -Path (Join-Path $kit 'runtime\*.ps1') -Destination (Join-Path $root 'runtime') -Force
    $ssSrc = Join-Path $kit 'scripts\secret-store.ps1'
    if (Test-Path -LiteralPath $ssSrc) { Copy-Item -LiteralPath $ssSrc -Destination (Join-Path $root 'runtime\secret-store.ps1') -Force }
    Copy-Item -LiteralPath (Get-SettingsPath) -Destination (Join-Path $root 'settings.json') -Force
    Write-Host ("[OK] Runtime klasoru: " + $root + "  (profil: " + $s.profile + ", etiket: " + $label + ")")

    # --- Sunucu sifresi (kalici, DPAPI sifreli) ---
    $pwFile = Join-Path $root 'secrets\opencode-password.txt'
    $pw = Get-SecretFile -Path $pwFile
    if ($pw -and -not (Test-SecretFileEncrypted -Path $pwFile)) {
        Write-Host "[UYARI] Eski duz-metin sunucu sifresi bulundu; deger korunarak DPAPI ile yeniden sifrelendi (dosya adi ayni)."
        Set-SecretFile -Path $pwFile -Value $pw
    }
    if (-not $pw -or $pw.Length -lt 24) {
        $pw = New-RandomPassword 48
        Set-SecretFile -Path $pwFile -Value $pw
        Write-Host "[OK] Yeni guclu sunucu sifresi uretildi ve DPAPI ile kaydedildi."
    } else {
        Write-Host "[OK] Mevcut sunucu sifresi kullaniliyor (DPAPI)."
    }

    # --- Servis ayarlari (v3.1: DPAPI sirlar surec bellegine yuklenir; argv sizintisi en aza indirilir) ---
    & $oc service set hostname ([string]$s.opencode.hostname) 2>&1 | Out-Null
    & $oc service set port ([string]$s.opencode.port) 2>&1 | Out-Null
    $env:OPENCODE_PASSWORD = $pw
    & $oc service set password $pw 2>&1 | Out-Null

    # DPAPI kasasindaki tum API anahtarlarini mevcut surece yukle (Start-OpenCodeElevated.ps1 de her acilista aynisini yapar).
    $loadedKeys = @(Import-VaultSecretsToEnv -AgentRoot $root -KeyNames @($s.secretKeys))
    if ($loadedKeys.Count -gt 0) {
        Write-Host ("[OK] DPAPI kasasindan {0} anahtar surec bellegine yuklendi ({1})." -f $loadedKeys.Count, ($loadedKeys -join ', '))
    }
    if ($SyncServiceEnv) {
        Write-Host "[BILGI] -SyncServiceEnv verildi: anahtarlar OpenCode servis yapilandirmasina da yaziliyor." -ForegroundColor Yellow
        foreach ($k in @($s.secretKeys)) {
            if (-not $k) { continue }
            $v = [Environment]::GetEnvironmentVariable($k, 'Process')
            if (-not $v) { $v = [Environment]::GetEnvironmentVariable($k, 'User') }
            if ($v) {
                & $oc service set env $k $v 2>&1 | Out-Null
                Write-Host ("[OK] Servis env esitlendi: " + $k)
            }
        }
    }

    & $oc service start 2>&1 | Out-Null
    Start-Sleep -Seconds 3
    Write-Host "--- Servis durumu ---"
    & $oc service status 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
    Write-Host ("Sifre dosyasi (DPAPI sifreli; icerigi duz metin degildir): " + $pwFile)

    # --- Yukseltilmis oturum acilis gorevi ---
    if (-not $SkipTasks) {
        $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
        $startScript = Join-Path $root 'runtime\Start-OpenCodeElevated.ps1'
        $taskName = Get-TaskName 'OpenCode' $s
        try {
            $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}"' -f $startScript)
            $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
            try { $trigger.Delay = 'PT8S' } catch {}
            $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
            $setTask = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
            Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $setTask -Force -ErrorAction Stop | Out-Null
            Write-Host ("[OK] Zamanlanmis gorev: {0} (oturum acilinca yukseltilmis baslar)" -f $taskName)
        } catch {
            Write-Host ("[UYARI] {0} gorevi yazilamadi: {1}" -f $taskName, $_.Exception.Message) -ForegroundColor Yellow
        }
    }

    Write-Host ""
    Write-Host ("--- SONRAKI ADIMLAR ({0}) ---" -f $label) -ForegroundColor Cyan
    Write-Host "- Telefon eslestirmesi: 'pair.ps1' (veya 'opencode pair --remote --yes'). QR 5 dk gecerli, tek kullanimlik."
    Write-Host ("- Diger PC: OpenCode yalniz 127.0.0.1 dinler; uzaktan erisim icin 'tailscale serve --bg http://127.0.0.1:{0}' (Serve HTTPS) kullan, dogrudan IP baglantisi yok." -f $s.opencode.port)
    Write-Host "- Bu PC'deki OpenCode Desktop ayni paylasilan servisi kullanir; oturumlar telefondan da gorunur."
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
    $failed = $true
} finally {
    Stop-KitTranscript $tr
    if (-not $Unattended) { Read-Host "Bu pencereyi kapatmak icin Enter" | Out-Null }
}
if ($failed) { exit 1 } else { exit 0 }
