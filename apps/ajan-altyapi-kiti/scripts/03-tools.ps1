param([switch]$Unattended, [switch]$AllowRemoteScript)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'tools'
$failed = $false
try {
    Refresh-Path
    $s = Get-Settings
    Write-Host ("=== ARACLAR: uv + Windows-MCP + Browse ({0}) ===" -f $s.machine.label) -ForegroundColor Cyan
    $localBin = Join-Path $env:USERPROFILE '.local\bin'

    # --- uv + Python + windows-mcp on yukleme (v3.1: imzali winget oncelikli, irm|iex yalniz -AllowRemoteScript) ---
    if ($s.features.windowsMcp -eq $false) {
        Write-Host "[BILGI] Profilde windowsMcp kapali; uv/windows-mcp adimi atlandi."
    } else {
        $uv = $null
        $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
        if ($uvCmd) { $uv = $uvCmd.Source }
        if (-not $uv -and (Test-Path -LiteralPath (Join-Path $localBin 'uv.exe'))) { $uv = Join-Path $localBin 'uv.exe' }
        if (-not $uv) {
            if (Get-Command winget -ErrorAction SilentlyContinue) {
                Write-Host "uv imzali winget ile kuruluyor (astral-sh.uv)..."
                & winget install --id astral-sh.uv -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 |
                    ForEach-Object { Write-Host ("  " + $_) }
                Refresh-Path
                $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
                if ($uvCmd) { $uv = $uvCmd.Source }
                if (-not $uv -and (Test-Path -LiteralPath (Join-Path $localBin 'uv.exe'))) { $uv = Join-Path $localBin 'uv.exe' }
            }
            if (-not $uv -and $AllowRemoteScript) {
                Write-Host "[UYARI] winget ile kurulamadi; -AllowRemoteScript ile resmi install.ps1 calistiriliyor..." -ForegroundColor Yellow
                & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" 2>&1 |
                    ForEach-Object { Write-Host ("  " + $_) }
                Refresh-Path
                $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
                if ($uvCmd) { $uv = $uvCmd.Source }
                if (-not $uv -and (Test-Path -LiteralPath (Join-Path $localBin 'uv.exe'))) { $uv = Join-Path $localBin 'uv.exe' }
            } elseif (-not $uv) {
                Write-Host "[UYARI] uv winget ile kurulamadi; hash-dogrulamasiz irm|iex varsayilan olarak engellendi." -ForegroundColor Yellow
                Write-Host "        Elle kurulum: winget install --id astral-sh.uv -e  (veya -AllowRemoteScript ile tekrar kos)"
            }
        }
        if ($uv) {
            Write-Host ("[OK] uv: " + $uv)
            $uvDir = Split-Path -Parent $uv
            $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
            if (-not $userPath) { $userPath = '' }
            if ($userPath -notlike "*$uvDir*") {
                [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $uvDir), 'User')
                Write-Host ("Kullanici PATH'e eklendi: " + $uvDir)
            }
            $winVer = if ($s.desktop -and $s.desktop.version) { [string]$s.desktop.version } else { '0.9.1' }
            $pyVer = if ($s.desktop -and $s.desktop.pythonVersion) { [string]$s.desktop.pythonVersion } else { '3.14' }
            $uvx = Join-Path $uvDir 'uvx.exe'
            Write-Host ("Python {0} ve windows-mcp@{1} on indiriliyor (ilk seferde birkac dakika surebilir)..." -f $pyVer, $winVer)
            & $uv python install $pyVer 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
            if (Test-Path -LiteralPath $uvx) {
                & $uvx --python $pyVer ("windows-mcp@" + $winVer) --help 2>&1 | Select-Object -First 20 | ForEach-Object { Write-Host ("  " + $_) }
            } else {
                & $uv tool run --python $pyVer ("windows-mcp@" + $winVer) --help 2>&1 | Select-Object -First 20 | ForEach-Object { Write-Host ("  " + $_) }
            }
            Write-Host "[OK] windows-mcp on yukleme denemesi bitti (hata varsa interneti kontrol et)."
            # v3.2: Yeni kurulan uvx.exe mutlak yolunu canli opencode.jsonc icine isle.
            $cfgApply = Join-Path $PSScriptRoot 'config-apply.ps1'
            if (Test-Path -LiteralPath $cfgApply) {
                & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $cfgApply -Unattended | Out-Null
            }
        } else {
            Write-Host "[UYARI] uv kurulamadi. Elle: winget install --id astral-sh.uv -e" -ForegroundColor Yellow
            $failed = $true
        }
    }

    # --- browse (OpenCode'un gercek Chrome MCP'si) ---
    $b = Find-Browse
    if (-not $b) {
        if (Get-Command npm -ErrorAction SilentlyContinue) {
            Write-Host "browse kuruluyor (npm @opencode/browse)..."
            & npm install -g @opencode/browse 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
            Refresh-Path
            $b = Find-Browse
        }
        if (-not $b -and $AllowRemoteScript) {
            Write-Host "[UYARI] npm yolu olmadi; -AllowRemoteScript ile resmi install.ps1 calistiriliyor..." -ForegroundColor Yellow
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "irm https://opencode.ai/browse/install.ps1 | iex" 2>&1 |
                ForEach-Object { Write-Host ("  " + $_) }
            Refresh-Path
            $b = Find-Browse
        } elseif (-not $b) {
            Write-Host "[UYARI] browse npm ile kurulamadi; hash-dogrulamasiz irm|iex varsayilan olarak engellendi (-AllowRemoteScript ile acilabilir)." -ForegroundColor Yellow
        }
    }
    if ($b) {
        Write-Host ("[OK] browse: " + $b)
        $npmBrowseCmd = Join-Path $env:APPDATA 'npm\browse.cmd'
        $localBrowseExe = Join-Path $env:USERPROFILE '.local\bin\browse.exe'
        if ((Test-Path -LiteralPath $npmBrowseCmd) -and (Test-Path -LiteralPath $localBrowseExe)) {
            Write-Host "[UYARI] Hem npm browse.cmd hem .local\\bin\\browse.exe bulundu; PATH sirasi cakismasi yasarsaniz eski npm kopyasini kaldirin: npm uninstall -g @opencode/browse" -ForegroundColor Yellow
        }
        $ocCfgFile = Join-Path $env:USERPROFILE '.config\opencode\opencode.jsonc'
        $beforeHash = if (Test-Path -LiteralPath $ocCfgFile) { (Get-FileHash -LiteralPath $ocCfgFile -Algorithm SHA256).Hash } else { '' }
        Write-Host "browse install -a opencode (MCP kaydini OpenCode config'e ekler; Chrome Web Store acilabilir)..."
        & $b install -a opencode 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
        $afterHash = if (Test-Path -LiteralPath $ocCfgFile) { (Get-FileHash -LiteralPath $ocCfgFile -Algorithm SHA256).Hash } else { '' }
        if ($beforeHash -and $afterHash -and $beforeHash -ne $afterHash) {
            Write-Host "[BILGI] browse install opencode.jsonc dosyasini guncelledi; guardian/policies bloklarinin korundugunu 'scripts\06-verify.ps1' ile dogrula ve 'scripts\tools-lock.ps1 -Generate' kos." -ForegroundColor Yellow
        }
        Write-Host "--- browse status ---"
        & $b status 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
        Write-Host ""
        Write-Host "--- ELLE YAPILACAKLAR (Chrome eklentisi) ---" -ForegroundColor Cyan
        Write-Host "1) Acilan Chrome Web Store sayfasindan 'browse' eklentisini Chrome'a ekle (giris yaptigin gercek profilde)."
        Write-Host "2) Eklenti kendiliginden eslesmediyse normal bir terminalde 'browse pair' calistir; cikan kodu"
        Write-Host "   Eklentiler > browse > Secenekler > Pairing code alanina gir."
        Write-Host "3) 'browse status' ciktisinda extension bagli/paired gorunmeli."
        $brFallback = if ($s.browser -and $s.browser.fallback) { [string]$s.browser.fallback } else { 'none' }
        if ($brFallback -eq 'chrome-devtools-autoconnect') {
            Write-Host "4) Yedek MCP (chrome-devtools-autoconnect) etkin: Chrome 144+ icinde 'chrome://inspect/#remote-debugging' acip uzaktan hata ayiklamaya izin ver." -ForegroundColor Yellow
        } elseif ($brFallback -eq 'playwright-bridge') {
            Write-Host "4) Yedek MCP (playwright-bridge) etkin: Chrome Web Store'dan Playwright MCP Bridge eklentisini kur." -ForegroundColor Yellow
        }
    } else {
        Write-Host "[UYARI] browse kurulamadi. Elle: npm install -g @opencode/browse (veya https://opencode.ai/product/browse)" -ForegroundColor Yellow
    }
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
    $failed = $true
} finally {
    Stop-KitTranscript $tr
}
if ($failed) { exit 1 } else { exit 0 }
