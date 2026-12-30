param(
    [switch]$Local,
    [switch]$Tailscale,
    [switch]$ConfigureServe,
    [switch]$IncludePanel,
    [switch]$SyncProfile,
    [switch]$QrImage,
    [string]$Url = '',
    [switch]$Unattended
)
# OpenCode Mobile, uzak OpenCode Desktop ve Mobil Komuta Merkezi (/panel) eslestirme (v3.2).
# QR / pairing linki 5 dakika gecerli ve tek kullanimliktir; eslesme 30 gunluk oturum jetonu olusturur.
# Kullanim:
#   .\pair.ps1                                              (internetten OpenTunnel ile mobil eslestirme)
#   .\pair.ps1 -Tailscale                                   (Tailscale Serve HTTPS uzerinden Desktop + Mobile)
#   .\pair.ps1 -Tailscale -ConfigureServe -IncludePanel     (443 OpenCode + 8443 /panel & /mcp Serve kurar)
#   .\pair.ps1 -Url https://pc.tail.ts.net                  (ozel HTTPS adresle eslestirme)
#   .\pair.ps1 -Local                                       (ayni Wi-Fi / LAN ile eslestirme)
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'scripts\lib.ps1')
Refresh-Path

$oc = Find-OpenCode
if (-not $oc) {
    Write-Host "[HATA] opencode bulunamadi. Once apply.ps1 calistir." -ForegroundColor Red
    exit 1
}

$settings = $null
try { $settings = Get-Settings } catch {}
$label = if ($settings -and $settings.machine -and $settings.machine.label) { [string]$settings.machine.label } else { '' }
$profileName = if ($settings -and $settings.profile) { [string]$settings.profile } else { '' }
$ocPort = if ($settings -and $settings.opencode -and $settings.opencode.port) { [int]$settings.opencode.port } else { 28894 }
$cpPort = if ($settings -and $settings.controlPlane -and $settings.controlPlane.port) { [int]$settings.controlPlane.port } else { 28900 }

if ($label) { Write-Host ("Makine: " + $label + $(if ($profileName) { " (" + $profileName + ")" } else { "" })) -ForegroundColor DarkGray }
Write-Host ("OpenCode: " + $oc)

function Get-TailscaleServeEndpoints {
    $res = @{ primary = $null; panel = $null; all = @() }
    if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) { return $res }
    try {
        $raw = (& tailscale serve status 2>&1 | Out-String)
        $invIc = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
        if ($raw -and -not [regex]::IsMatch($raw, 'no serve|not configured|no config', $invIc)) {
            $matches = [regex]::Matches($raw, 'https://[A-Za-z0-9.-]+\.ts\.net(?::\d+)?(?:/[^\s)]*)?', $invIc)
            $seen = @{}
            foreach ($m in $matches) {
                $u = $m.Value.TrimEnd('/')
                if (-not $seen.ContainsKey($u)) {
                    $seen[$u] = $true
                    $res.all += $u
                    if ($u -cmatch ':8443(?:/|$)') {
                        if (-not $res.panel) { $res.panel = $u }
                    } else {
                        if (-not $res.primary) { $res.primary = $u }
                    }
                }
            }
        }
    } catch {}
    return $res
}

$targetUrl = ''
$panelUrl = ''
if ($Url -and $Url.Trim()) {
    $targetUrl = $Url.Trim()
} elseif ($Tailscale) {
    if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) {
        Write-Host "[HATA] tailscale komutu bulunamadi. Once connectivity adimini calistir." -ForegroundColor Red
        exit 1
    }
    $eps = Get-TailscaleServeEndpoints
    $targetUrl = $eps.primary
    $panelUrl = $eps.panel
    if ($ConfigureServe) {
        if (-not $targetUrl) {
            Write-Host ("Tailscale Serve (443 -> OpenCode) yapilandiriliyor: http://127.0.0.1:{0} ..." -f $ocPort) -ForegroundColor Cyan
            & tailscale serve --bg ("http://127.0.0.1:{0}" -f $ocPort) 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
        }
        if ($IncludePanel -and -not $panelUrl) {
            Write-Host ("Tailscale Serve (8443 -> Komuta Merkezi /panel & /mcp) yapilandiriliyor: http://127.0.0.1:{0} ..." -f $cpPort) -ForegroundColor Cyan
            & tailscale serve --bg --https=8443 ("http://127.0.0.1:{0}" -f $cpPort) 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
        }
        Start-Sleep -Seconds 2
        $eps = Get-TailscaleServeEndpoints
        $targetUrl = $eps.primary
        $panelUrl = $eps.panel
    }
    if (-not $targetUrl) {
        Write-Host "[HATA] Aktif Tailscale Serve HTTPS adresi bulunamadi." -ForegroundColor Red
        Write-Host ("Once su komutu calistir (veya -ConfigureServe -IncludePanel ekle): tailscale serve --bg http://127.0.0.1:{0}" -f $ocPort) -ForegroundColor Yellow
        exit 1
    }
    if ($panelUrl) {
        Write-Host ("[OK] Mobil Komuta Merkezi (HTTPS 8443): {0}/panel" -f $panelUrl) -ForegroundColor Green
        Write-Host ("[OK] Uzak MCP Streamable HTTP        : {0}/mcp" -f $panelUrl) -ForegroundColor Green
    } elseif ($IncludePanel) {
        Write-Host ("[UYARI] 8443 Panel Serve henuz gorunmuyor. Elle: tailscale serve --bg --https=8443 http://127.0.0.1:{0}" -f $cpPort) -ForegroundColor Yellow
    }
    if (($SyncProfile -or $ConfigureServe) -and $profileName) {
        $enrollScript = Join-Path $PSScriptRoot 'scripts\enroll-device.ps1'
        if (Test-Path -LiteralPath $enrollScript) {
            Write-Host ("Profil ve filo peer URL'leri guncelleniyor ({0})..." -f $profileName) -ForegroundColor DarkGray
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $enrollScript -Profile $profileName -SkipRender | Out-Null
        }
    }
}

function Show-CrispQrImage {
    param([string]$RawOutput)
    try {
        $clean = $RawOutput -replace '\x1b\[[0-9;]*m', ''
        $qrLines = @($clean -split "`r?`n" | Where-Object { $_ -match '[\u2588\u2580\u2584]' })
        if ($qrLines.Count -lt 10) { return }
        $minIndent = [int](($qrLines | ForEach-Object { ($_ -replace '^(\s*).*$', '$1').Length } | Measure-Object -Minimum).Minimum)
        $qrLines = @($qrLines | ForEach-Object { $_.Substring($minIndent).TrimEnd() })
        $w = [int](($qrLines | ForEach-Object { $_.Length } | Measure-Object -Maximum).Maximum)
        $h = [int]($qrLines.Count * 2 - 1)
        if ($w -lt 10 -or $h -lt 10) { return }
        $scale = 12; $pad = 36
        Add-Type -AssemblyName System.Drawing
        $bmp = New-Object System.Drawing.Bitmap ([int]($w * $scale + $pad * 2)), ([int]($h * $scale + $pad * 2))
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.Clear([System.Drawing.Color]::White)
        $black = [System.Drawing.Brushes]::Black
        for ($r = 0; $r -lt $qrLines.Count; $r++) {
            $line = $qrLines[$r]
            for ($c = 0; $c -lt $line.Length; $c++) {
                $ch = [int][char]$line[$c]
                $topBlack = ($ch -eq 0x20 -or $ch -eq 0x2584)
                $botBlack = ($ch -eq 0x20 -or $ch -eq 0x2580)
                if ($topBlack) { $g.FillRectangle($black, [int]($pad + $c * $scale), [int]($pad + ($r * 2) * $scale), $scale, $scale) }
                if ($botBlack -and $r -lt ($qrLines.Count - 1)) { $g.FillRectangle($black, [int]($pad + $c * $scale), [int]($pad + ($r * 2 + 1) * $scale), $scale, $scale) }
            }
        }
        $g.Dispose()
        $outPng = Join-Path $env:TEMP ("ajan-pair-qr-" + (Get-Date -Format 'HHmmss') + ".png")
        $bmp.Save($outPng, [System.Drawing.Imaging.ImageFormat]::Png)
        $bmp.Dispose()
        Write-Host ("[OK] Yuksek kontrastli QR gorseli acildi: " + $outPng) -ForegroundColor Green
        Start-Process -FilePath $outPng
    } catch {
        Write-Host ("[UYARI] PNG QR acilamadi (terminaldeki link/QR kullanilabilir): " + $_.Exception.Message) -ForegroundColor Yellow
    }
}

$pairOutput = ''
if ($targetUrl) {
    Write-Host ("Mod: Tailscale/HTTPS (--url {0})" -f $targetUrl) -ForegroundColor Cyan
    Write-Host "Diger PC'de OpenCode Desktop > Settings > Connection > Add connection veya OpenCode Mobile ile esle." -ForegroundColor Cyan
    Write-Host "Link 5 dk gecerli, tek kullanimliktir (eslesme 30 gunluk oturum jetonu acar)." -ForegroundColor DarkGray
    $pairOutput = (& $oc pair --url $targetUrl 2>&1 | Out-String)
} elseif ($Local) {
    Write-Host "Mod: Yerel ag (LAN/Wi-Fi)" -ForegroundColor Cyan
    Write-Host "Telefondaki OpenCode uygulamasindan QR'i okut veya linki yapistir. Link 5 dk gecerli, tek kullanimlik." -ForegroundColor Cyan
    $pairOutput = (& $oc pair 2>&1 | Out-String)
} else {
    Write-Host "Mod: Uzaktan (OpenTunnel)" -ForegroundColor Cyan
    Write-Host "Telefondaki OpenCode uygulamasindan QR'i okut veya linki yapistir. Link 5 dk gecerli, tek kullanimlik." -ForegroundColor Cyan
    Write-Host "Ipucu: Ozel Tailscale agi uzerinden Desktop/Mobile + Panel eslestirme icin '.\pair.ps1 -Tailscale -ConfigureServe -IncludePanel -QrImage' kullanabilirsin." -ForegroundColor DarkGray
    $pairOutput = (& $oc pair --remote --yes 2>&1 | Out-String)
}
$pairExit = $LASTEXITCODE
if ($pairOutput) { Write-Host $pairOutput }
if ($pairExit -ne 0) {
    Write-Host "[HATA] pair basarisiz. Servisin calistigini kontrol et: opencode service status" -ForegroundColor Red
    exit 1
}
if ($QrImage -and $pairOutput) { Show-CrispQrImage -RawOutput $pairOutput }
exit 0
