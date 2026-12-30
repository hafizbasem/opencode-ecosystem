param(
    [switch]$Unattended,
    # Eski duz-metin HKCU\Environment anahtarlarini DPAPI deposuna tasidiktan sonra Registry'den siler.
    [switch]$PurgePlainEnv
)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'research'
$failed = $false
try {
    $s = Get-Settings
    $root = Get-AgentRoot $s
    $secDir = Join-Path $root 'secrets'
    New-Item -ItemType Directory -Force -Path $secDir | Out-Null

    Write-Host ("=== ARASTIRMA VE YEDEK ZEKA API ANAHTARLARI (DPAPI KASASI - {0}) ===" -f $s.machine.label) -ForegroundColor Cyan
    $keys = @($s.secretKeys | Where-Object { $_ })
    if ($keys.Count -eq 0) {
        $keys = @('OPENROUTER_API_KEY', 'EXA_API_KEY', 'TAVILY_API_KEY', 'FIRECRAWL_API_KEY', 'PERPLEXITY_API_KEY', 'PARALLEL_API_KEY', 'TINYFISH_API_KEY')
    }
    Write-Host ("v3.1: Anahtarlar duz-metin Registry yerine DPAPI sifreli olarak {0} altinda saklanir." -f $secDir)
    Write-Host "Bos birak = atla. OPENROUTER_API_KEY = yedek zeka; EXA_API_KEY = birincil arama saglayicisi."

    # 1) Eski duz-metin HKCU\Environment anahtarlarini otomatik algila ve DPAPI kasasina tasi.
    $plainFound = @()
    foreach ($k in $keys) {
        $regVal = [Environment]::GetEnvironmentVariable($k, 'User')
        if ($regVal -and $regVal.Trim()) {
            $plainFound += $k
            $secFile = Get-SecretKeyFilePath -AgentRoot $root -KeyName $k
            if (-not (Test-SecretFileEncrypted -Path $secFile)) {
                Set-SecretFile -Path $secFile -Value $regVal.Trim()
                Write-Host ("[OK] Eski duz-metin HKCU\\Environment anahtari DPAPI kasasina tasindi: " + $k) -ForegroundColor Green
            }
        }
    }

    # 2) Etkilesimli anahtar girisi (yalniz DPAPI kasasina yazar; Registry'ye duz-metin YAZMAZ).
    $savedAny = $false
    if ($Unattended) {
        Write-Host "Unattended mod: etkilesimli anahtar sorma adimi atlandi."
    } else {
        foreach ($k in $keys) {
            $secFile = Get-SecretKeyFilePath -AgentRoot $root -KeyName $k
            $hasVault = Test-SecretFileEncrypted -Path $secFile
            $label = $k
            if ($hasVault) { $label += " (DPAPI kasasinda mevcut; degistirmek icin deger gir, bos = koru)" }
            $sec = Read-Host -AsSecureString ($label)
            $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
            try {
                $val = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)
            } finally {
                [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b)
            }
            if ($val -and $val.Trim()) {
                Set-SecretFile -Path $secFile -Value $val.Trim()
                [Environment]::SetEnvironmentVariable($k, $val.Trim(), 'Process')
                $savedAny = $true
                Write-Host ("  {0}: DPAPI kasasina kaydedildi" -f $k) -ForegroundColor Green
            } elseif ($hasVault) {
                Write-Host ("  {0}: mevcut DPAPI kaydi korundu" -f $k)
            } else {
                Write-Host ("  {0}: atlandi" -f $k)
            }
        }
    }

    # 3) Eski duz-metin HKCU\Environment kopyalarini temizleme (istege bagli / -PurgePlainEnv).
    if ($plainFound.Count -gt 0) {
        $shouldPurge = [bool]$PurgePlainEnv
        if (-not $shouldPurge -and -not $Unattended) {
            Write-Host ""
            Write-Host ("[UYARI] Duz-metin HKCU\\Environment icinde hala su anahtarlar var: " + ($plainFound -join ', ')) -ForegroundColor Yellow
            $ans = Read-Host "DPAPI kopyalari hazir; eski duz-metin Registry kopyalarini silmek ister misin? [e/H]"
            if ($ans -match '^(?i)(e|evet|y|yes)$') { $shouldPurge = $true }
        }
        if ($shouldPurge) {
            foreach ($k in $plainFound) {
                [Environment]::SetEnvironmentVariable($k, $null, 'User')
                Write-Host ("[OK] Duz-metin HKCU\\Environment temizlendi: " + $k) -ForegroundColor Green
            }
        } else {
            Write-Host "[UYARI] Duz-metin Registry kopyalari korundu. Temizlemek icin: scripts\04-research.ps1 -PurgePlainEnv" -ForegroundColor Yellow
        }
    }

    $vaultKeys = @()
    foreach ($k in $keys) {
        $secFile = Get-SecretKeyFilePath -AgentRoot $root -KeyName $k
        if (Test-Path -LiteralPath $secFile) { $vaultKeys += $k }
    }
    if ($vaultKeys.Count -eq 0) {
        Write-Host "[IPUCU] DPAPI kasasinda henuz arama/LLM anahtari yok. EXA_API_KEY (birincil arama) eklemen onerilir." -ForegroundColor Yellow
    } else {
        Write-Host ("[OK] DPAPI kasasinda {0} anahtar hazir ({1}). Servis baslaticilari bunlari yalniz surec bellegine yukler." -f $vaultKeys.Count, ($vaultKeys -join ', ')) -ForegroundColor Green
    }

    # v3.2: Yeni anahtar kaydedildiyse calisan ControlPlane gorevini yenile ki agentd DPAPI kasasini aninda bellege alsin.
    if ($savedAny) {
        try {
            $cpTask = Get-TaskName 'ControlPlane' $s
            $tObj = Get-ScheduledTask -TaskName $cpTask -ErrorAction SilentlyContinue
            if ($tObj) {
                Stop-ScheduledTask -TaskName $cpTask -ErrorAction SilentlyContinue
                Start-Sleep -Milliseconds 600
                Start-ScheduledTask -TaskName $cpTask -ErrorAction SilentlyContinue
                Write-Host ("[OK] {0} gorevi yeni DPAPI anahtarlarini yuklemek icin yenilendi." -f $cpTask) -ForegroundColor Green
            }
        } catch {
            Write-Host "[BILGI] Yeni anahtarin hemen aktif olmasi icin ControlPlane gorevini (veya PC'yi) yenileyin." -ForegroundColor DarkGray
        }
    }
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
    $failed = $true
} finally {
    Stop-KitTranscript $tr
}
if ($failed) { exit 1 } else { exit 0 }
