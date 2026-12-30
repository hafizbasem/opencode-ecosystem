param([switch]$Unattended, [switch]$EgressEnforce, [switch]$AllowDirectOpenCodePort)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'connectivity'
$failed = $false
try {
    Refresh-Path
    Write-Host "=== BAGLANTI KATMANI: Tailscale, RustDesk, OpenSSH, Firewall ===" -ForegroundColor Cyan
    if (-not (Test-IsAdmin)) { throw "Bu adim yonetici hakki ister. apply.ps1 uzerinden calistir." }
    $s = Get-Settings
    $prefix = $s.taskPrefix
    $cidr = [string]$s.access.tailnetCidr
    $ocPort = [int]$s.opencode.port
    Write-Host ("Profil: {0} ({1}) | taskPrefix: {2} | tailnet: {3}" -f $s.profile, $s.machine.label, $prefix, $cidr)

    function Install-WingetPackage {
        param([string]$Id, [string]$Display)
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            Write-Host ("[UYARI] winget yok; {0} elle kurulmali." -f $Display) -ForegroundColor Yellow
            return $false
        }
        Write-Host ("winget ile kuruluyor: {0} ({1}) ..." -f $Display, $Id)
        & winget install --id $Id -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 |
            ForEach-Object { Write-Host ("  " + $_) }
        Refresh-Path
        return $true
    }

    # --- Tailscale ---
    if ($s.access.tailscale -eq $false) {
        Write-Host "[BILGI] Profilde Tailscale kapali; atlandi."
    } elseif (Get-Command tailscale -ErrorAction SilentlyContinue) {
        Write-Host "[OK] Tailscale kurulu."
    } else {
        Install-WingetPackage 'Tailscale.Tailscale' 'Tailscale' | Out-Null
        Refresh-Path
        $tsLocal = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
        if (Get-Command tailscale -ErrorAction SilentlyContinue) { Write-Host "[OK] Tailscale kuruldu." }
        elseif (Test-Path -LiteralPath $tsLocal) { Write-Host ("[OK] Tailscale kuruldu: " + $tsLocal) }
        else { Write-Host "[UYARI] Tailscale kurulamadi. Elle: https://tailscale.com/download/windows" -ForegroundColor Yellow }
    }

    # --- RustDesk ---
    if ($s.access.rustdesk -eq $false) {
        Write-Host "[BILGI] Profilde RustDesk kapali; atlandi."
    } else {
        $rdSvc = Get-Service -Name 'RustDesk' -ErrorAction SilentlyContinue
        $rdExe = Join-Path $env:ProgramFiles 'RustDesk\rustdesk.exe'
        if ($rdSvc -or (Test-Path -LiteralPath $rdExe)) {
            Write-Host "[OK] RustDesk kurulu."
        } else {
            Install-WingetPackage 'RustDesk.RustDesk' 'RustDesk' | Out-Null
            $rdSvc = Get-Service -Name 'RustDesk' -ErrorAction SilentlyContinue
            $rdExe = Join-Path $env:ProgramFiles 'RustDesk\rustdesk.exe'
            if (-not $rdSvc -and -not (Test-Path -LiteralPath $rdExe)) {
                # v3.2: winget paket deposunda yoksa resmi imzali GitHub Releases x86_64 MSI yedege gec.
                Write-Host "RustDesk resmi GitHub Releases (imzali x86_64 MSI) kontrol ediliyor..." -ForegroundColor DarkGray
                $tmpMsi = $null
                try {
                    $rel = Invoke-RestMethod -Uri 'https://api.github.com/repos/rustdesk/rustdesk/releases/latest' -Headers @{ 'User-Agent' = 'AjanInfraKit' } -TimeoutSec 15 -ErrorAction Stop
                    $asset = @($rel.assets | Where-Object { $_.name -cmatch 'x86_64\.msi$' }) | Select-Object -First 1
                    if ($asset -and $asset.browser_download_url) {
                        $tmpMsi = Join-Path $env:TEMP $asset.name
                        Write-Host ("Indiriliyor: {0} ..." -f $asset.name)
                        Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $tmpMsi -UseBasicParsing -TimeoutSec 180 -ErrorAction Stop
                        $sig = Get-AuthenticodeSignature -LiteralPath $tmpMsi
                        if ($sig.Status -eq 'Valid') {
                            Write-Host ("[OK] Dijital imza gecerli ({0}); sessiz kuruluyor..." -f $sig.SignerCertificate.Subject)
                            $p = Start-Process -FilePath 'msiexec.exe' -ArgumentList @('/i', ('"' + $tmpMsi + '"'), '/qn', '/norestart') -PassThru -Wait
                            if ($p.ExitCode -eq 0 -or $p.ExitCode -eq 3010) {
                                Start-Sleep -Seconds 2
                            }
                        } else {
                            Write-Host ("[UYARI] RustDesk MSI imzasi gecersiz ({0}); guvenlik geregi kurulmadi." -f $sig.Status) -ForegroundColor Yellow
                        }
                    }
                } catch {
                    Write-Host ("[UYARI] RustDesk GitHub MSI indirme/kurulum hatasi: " + $_.Exception.Message) -ForegroundColor Yellow
                } finally {
                    if ($tmpMsi -and (Test-Path -LiteralPath $tmpMsi)) { Remove-Item -LiteralPath $tmpMsi -Force -ErrorAction SilentlyContinue }
                }
            }
            $rdSvc = Get-Service -Name 'RustDesk' -ErrorAction SilentlyContinue
            $rdExe = Join-Path $env:ProgramFiles 'RustDesk\rustdesk.exe'
            if ($rdSvc -or (Test-Path -LiteralPath $rdExe)) { Write-Host "[OK] RustDesk kuruldu." }
            else { Write-Host "[UYARI] RustDesk kurulamadi. Elle: https://rustdesk.com/download" -ForegroundColor Yellow }
        }
    }

    # --- OpenSSH Server ---
    if ($s.access.ssh -eq $false) {
        Write-Host "[BILGI] Profilde SSH kapali; atlandi."
    } else {
        $capName = 'OpenSSH.Server~~~~0.0.1.0'
        $cap = Get-WindowsCapability -Online -Name $capName -ErrorAction SilentlyContinue
        if ($cap -and $cap.State -ne 'Installed') {
            Write-Host "OpenSSH Server kuruluyor (birkac dakika surebilir)..."
            Add-WindowsCapability -Online -Name $capName -ErrorAction SilentlyContinue | Out-Null
        }
        $sshd = Get-Service -Name sshd -ErrorAction SilentlyContinue
        if ($sshd) {
            Set-Service -Name sshd -StartupType Automatic -ErrorAction SilentlyContinue
            Start-Service -Name sshd -ErrorAction SilentlyContinue
            Write-Host ("[OK] sshd servisi: " + (Get-Service sshd -ErrorAction SilentlyContinue).Status)
            # E3 + v3.1: yalniz anahtar ile giris (parola dogrulama kapali).
            # KRITIK: Windows OpenSSH sshd_config sonunda 'Match Group administrators' blogu vardir;
            # direktifler sona eklenirse yalniz Match icine duser. Global etki icin ilk Match blogundan ONCE yazilir.
            $sshdConfig = Join-Path $env:ProgramData 'ssh\sshd_config'
            if (Test-Path -LiteralPath $sshdConfig) {
                $sshdBak = $sshdConfig + '.bak-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
                Copy-Item -LiteralPath $sshdConfig -Destination $sshdBak -Force -ErrorAction SilentlyContinue
                $rawLines = @(Get-Content -LiteralPath $sshdConfig -ErrorAction SilentlyContinue)
                $cleaned = @($rawLines | Where-Object {
                    $_ -notmatch '^\s*PasswordAuthentication\s+' -and
                    $_ -notmatch '^\s*PubkeyAuthentication\s+' -and
                    $_ -notmatch '^\s*#\s*AJAN ALTYAPI KITI \(E3\)'
                })
                $headerDirectives = @(
                    '# AJAN ALTYAPI KITI (E3): global parola kapali, yalniz anahtar (Match bloklarindan once)',
                    'PasswordAuthentication no',
                    'PubkeyAuthentication yes'
                )
                $insertAt = -1
                for ($li = 0; $li -lt $cleaned.Count; $li++) {
                    if ($cleaned[$li] -match '^\s*Match\s+') { $insertAt = $li; break }
                }
                if ($insertAt -eq 0) {
                    $finalLines = $headerDirectives + $cleaned
                } elseif ($insertAt -gt 0) {
                    $finalLines = @($cleaned[0..($insertAt - 1)]) + $headerDirectives + @($cleaned[$insertAt..($cleaned.Count - 1)])
                } else {
                    $finalLines = $headerDirectives + $cleaned
                }
                Set-Content -LiteralPath $sshdConfig -Value $finalLines -Encoding ASCII
                try {
                    Restart-Service -Name sshd -Force -ErrorAction Stop
                    Write-Host ("[OK] sshd global sertlestirildi (Match oncesi): PasswordAuthentication no, PubkeyAuthentication yes (yedek: " + $sshdBak + ")")
                } catch {
                    Write-Host ("[UYARI] sshd yeniden baslatilamadi (sshd_config yazildi; elle Restart-Service sshd): " + $_.Exception.Message) -ForegroundColor Yellow
                }
            } else {
                Write-Host ("[UYARI] sshd_config bulunamadi: " + $sshdConfig) -ForegroundColor Yellow
            }
        } else {
            Write-Host "[UYARI] OpenSSH Server kurulamadi (opsiyonel)." -ForegroundColor Yellow
        }
        # OpenSSH'in herkese acik varsayilan kuralini kapat; sadece Tailscale kapsamli kural kullanilacak.
        Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue | Disable-NetFirewallRule -ErrorAction SilentlyContinue
    }

    # --- Tailscale agina kisitli firewall kurallari ---
    function Set-TailnetRule {
        param([string]$name, [string]$display, [int]$port)
        Remove-NetFirewallRule -Name $name -ErrorAction SilentlyContinue
        New-NetFirewallRule -Name $name -DisplayName $display -Direction Inbound -Action Allow -Protocol TCP -LocalPort $port -RemoteAddress $cidr -Profile Any -ErrorAction Stop | Out-Null
        Write-Host ("[OK] Firewall: {0} (port {1}, sadece {2})" -f $display, $port, $cidr)
    }
    if ($s.access.tailscale -ne $false) {
        $ocRuleName = "{0}-OpenCode-Tailnet" -f $prefix
        if ($AllowDirectOpenCodePort) {
            Set-TailnetRule $ocRuleName ("{0} OpenCode (Tailscale fallback)" -f $prefix) $ocPort
        } else {
            Remove-NetFirewallRule -Name $ocRuleName -ErrorAction SilentlyContinue
            Write-Host ("[OK] Firewall: TCP {0} disariya kapali tutuldu (v3.1 ADR-02: loopback 127.0.0.1 + Tailscale Serve HTTPS 443)." -f $ocPort)
        }
        if ($s.access.ssh -ne $false) { Set-TailnetRule ("{0}-SSH-Tailnet" -f $prefix) ("{0} SSH (Tailscale)" -f $prefix) 22 }
    }

    # --- RDP (yalnizca Pro/Enterprise/Education ve profilde aciksa) ---
    $osCap = (Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue).Caption
    if ($s.access.rdp -eq $false) {
        Write-Host "[BILGI] Profilde RDP kapali; atlandi."
    } elseif ($osCap -match 'Pro|Enterprise|Education') {
        Set-ItemProperty -Path 'HKLM:\System\CurrentControlSet\Control\Terminal Server' -Name 'fDenyTSConnections' -Value 0 -ErrorAction SilentlyContinue
        Set-Service -Name TermService -StartupType Automatic -ErrorAction SilentlyContinue
        Start-Service -Name TermService -ErrorAction SilentlyContinue
        if ($s.access.tailscale -ne $false) { Set-TailnetRule ("{0}-RDP-Tailnet" -f $prefix) ("{0} RDP (Tailscale)" -f $prefix) 3389 }
        Write-Host "[OK] RDP acildi (sadece Tailscale agindan)."
    } else {
        Write-Host "[BILGI] Windows Home: RDP yok; GUI yedegi RustDesk kullanilacak." -ForegroundColor Yellow
    }

    # --- Egress (V6): varsayilan BILGILENDIRME modu; -EgressEnforce ile program bazli allow kurallari ---
    Write-Host ""
    Write-Host "--- Egress (V6: cikan trafik / outbound) ---"
    try {
        Write-Host "  Bilgi modu: mevcut cikan kurallari listelenir, onerilen allowlist yazdirilir. Kural degistirmez."
        try {
            $fwProfiles = @(Get-NetFirewallProfile -ErrorAction SilentlyContinue)
            foreach ($fp in $fwProfiles) {
                Write-Host ("  Profil {0}: Enabled={1} DefaultInbound={2} DefaultOutbound={3}" -f $fp.Name, $fp.Enabled, $fp.DefaultInboundAction, $fp.DefaultOutboundAction)
            }
            Write-Host "  Not: DefaultOutboundAction NotConfigured/Allow ise Windows varsayilani cikana izin vermektir; tek basina Allow kurali eklemek diger programlari BLOKLAMAZ. Gercek deny-by-default ancak DefaultOutboundAction=Block ile olur (tum sistemi etkiler) - bu script onu ASLA otomatik degistirmez."
        } catch { Write-Host "  Firewall profilleri sorgulanamadi (atlandi)." }
        try {
            $outRules = @(Get-NetFirewallRule -Direction Outbound -Enabled True -ErrorAction SilentlyContinue)
            Write-Host ("  Etkin cikan (outbound) kural sayisi: {0}" -f $outRules.Count)
            if ($outRules.Count -gt 0) {
                $outRules | Group-Object Action | ForEach-Object { Write-Host ("    Action {0}: {1}" -f $_.Name, $_.Count) }
            }
            $kitRules = @($outRules | Where-Object { $_.Name -like ("*{0}*" -f $prefix) -or $_.DisplayName -like ("*{0}*" -f $prefix) })
            if ($kitRules.Count -gt 0) {
                Write-Host ("  Kit ile ilgili etkin cikan kurallar ({0}):" -f $kitRules.Count)
                foreach ($kr in $kitRules) {
                    $portTxt = '?'
                    $progTxt = '?'
                    try { $pf = Get-NetFirewallPortFilter -AssociatedNetFirewallRule $kr -ErrorAction SilentlyContinue; if ($pf) { $portTxt = ("{0} remote={1}" -f $pf.Protocol, $pf.RemotePort) } } catch {}
                    try { $af = Get-NetFirewallApplicationFilter -AssociatedNetFirewallRule $kr -ErrorAction SilentlyContinue; if ($af) { $progTxt = $af.Program } } catch {}
                    Write-Host ("    {0} | {1} | {2} | prog={3}" -f $kr.Name, $kr.Action, $portTxt, $progTxt)
                }
            } else {
                Write-Host "  Kit ile ilgili etkin cikan kural yok (prefix eslesmesi yok)."
            }
            Write-Host "  Tam liste (elle): Get-NetFirewallRule -Direction Outbound -Enabled True | Select-Object Name,DisplayName,Action,Profile"
        } catch { Write-Host "  Cikan kurallar listelenemedi (atlandi)." }
        $ocEgress = $null
        $nodeEgress = $null
        try { $ocEgress = Find-OpenCode } catch {}
        try { $nodeEgress = Find-Node } catch {}
        Write-Host "  Onerilen egress allowlist (program + RemotePort; Windows Firewall alan adina gore filtreleyemez, sadece program/port):"
        Write-Host ("    opencode-cli.exe : {0}" -f $(if ($ocEgress) { $ocEgress } else { 'bulunamadi (YOK)' }))
        Write-Host "      TCP 443: saglayici API'leri (OpenCode Go / openrouter.ai) + Tailscale Serve HTTPS"
        Write-Host "      TCP 80 : yalniz yonlendirme/http yedegi (normalde 443 kullanilir)"
        Write-Host ("    node.exe (agentd): {0}" -f $(if ($nodeEgress) { $nodeEgress } else { 'bulunamadi (YOK)' }))
        Write-Host "      TCP 443: agentd OpenRouter yedegi + filo (Tailscale Serve HTTPS) + guncelleme akislari"
        Write-Host "      TCP 80 : yalniz yonlendirme yedegi (varsayilan 443; ham 28894 acilmaz)."
        Write-Host "  Onemli sinirlar (V6): (1) Program bazli kural script bazli degil; agentd=node.exe oldugu icin ayni exe'yi calistiran her script ayni hakka sahip. (2) Alan adi (domain) allowlist'i Windows Firewall'da yok; DNS/proxy katmani ayri is ister - bilinmeyen alana giden istek ancak proxy/DNS logunda gorulur. (3) Diger programlarin cikisini loglamak istersen firewall loglamayi elle ac (or. netsh advfirewall firewall add rule ... / Set-NetFirewallProfile -LogBlocked True) - toplu bloglama yapmadan once log ile gozlemle."
        if (-not $EgressEnforce) {
            Write-Host "[BILGI] -EgressEnforce yok: hicbir cikan kurali olusturulmadi/degistirilmedi. Uygulamak icin yonetici olarak: scripts\01-connectivity.ps1 -EgressEnforce"
        } else {
            $egressPorts = if ($AllowDirectOpenCodePort) { @(443, 80, $ocPort) } else { @(443, 80) }
            $portLabel = ($egressPorts -join ',')
            Write-Host ("[UYARI] -EgressEnforce verildi: opencode-cli.exe ve node.exe icin outbound Allow (TCP {0}) kurallari olusturulacak. DefaultOutboundAction degistirilmiyor." -f $portLabel)
            $egressTargets = @()
            if ($ocEgress -and ($ocEgress -like '*.exe')) {
                $egressTargets += @{ Key = 'OpenCode-Egress'; Label = 'OpenCode'; Path = $ocEgress }
            } elseif ($ocEgress) {
                Write-Host ("[UYARI] OpenCode yolu .exe degil ({0}); -Program kurali icin atlandi (cmd shim sureci eslesmez)." -f $ocEgress) -ForegroundColor Yellow
            } else {
                Write-Host "[UYARI] OpenCode CLI bulunamadi; OpenCode egress kurali atlandi." -ForegroundColor Yellow
            }
            if ($nodeEgress -and ($nodeEgress -like '*.exe')) {
                $egressTargets += @{ Key = 'Node-Egress'; Label = 'Node/agentd'; Path = $nodeEgress }
            } else {
                Write-Host "[UYARI] node.exe bulunamadi; Node/agentd egress kurali atlandi." -ForegroundColor Yellow
            }
            foreach ($et in $egressTargets) {
                $rName = ("{0}-{1}" -f $prefix, $et.Key)
                $rDisp = ("{0} {1} egress (TCP {2})" -f $prefix, $et.Label, $portLabel)
                try {
                    Remove-NetFirewallRule -Name $rName -ErrorAction SilentlyContinue
                    New-NetFirewallRule -Name $rName -DisplayName $rDisp -Direction Outbound -Action Allow -Protocol TCP -RemotePort $egressPorts -Program $et.Path -Profile Any -Enabled True -ErrorAction Stop | Out-Null
                    Write-Host ("[OK] Egress firewall: {0} -> {1} (TCP {2}, Outbound Allow)" -f $rDisp, $et.Path, $portLabel)
                } catch {
                    Write-Host ("[UYARI] Egress kurali olusturulamadi ({0}): {1}" -f $rName, $_.Exception.Message) -ForegroundColor Yellow
                }
            }
            Write-Host "  Geri alma: Remove-NetFirewallRule -Name '<prefix>-OpenCode-Egress','<prefix>-Node-Egress' (prefix'i profil taskPrefix'inle degistir)."
            Write-Host "  Istege bagli sertlestirme (ELLE, test ederek): Set-NetFirewallProfile -All -DefaultOutboundAction Block + yukaridaki Allow kurallari; geri alma: Set-NetFirewallProfile -All -DefaultOutboundAction NotConfigured. Bu script bunu yapmaz."
        }
    } catch {
        Write-Host ("[UYARI] Egress bolumu tamamlanamadi (baglanti adimi devam ediyor): " + $_.Exception.Message) -ForegroundColor Yellow
    }

    Write-Host ""
    Write-Host ("--- ELLE YAPILACAKLAR (baglanti - {0}) ---" -f $s.machine.label) -ForegroundColor Cyan
    Write-Host "1) Tailscale'i ac -> 'Log in' ile giris yap. Tepsi menusunden 'Unattended mode' / 'Run unattended' acik olsun."
    Write-Host "2) RustDesk'i ac -> Ayarlar > Guvenlik: kalici sifre belirle, 'Unattended access' acik olsun. ID'yi not al."
    Write-Host "3) Telefona Tailscale + RustDesk kur, ayni hesapla giris yap, bu PC'ye baglanmayi test et."
    Write-Host "4) BG: 'tailscale status' ile bu PC'nin 100.x IP'sini ogren (diger PC baglantisi icin)."
    Write-Host ("5) BG (birincil yol, ADR-02): OpenCode yalniz 127.0.0.1:{0} dinler. Tek komutla 443 OpenCode + 8443 /panel + net QR icin: '.\pair.ps1 -Tailscale -ConfigureServe -IncludePanel -QrImage' (durum: 'tailscale serve status')." -f $ocPort)
    Write-Host "6) SSH (opsiyonel, anahtar-only): Diger PC'den SSH icin genel anahtarini (%USERPROFILE%\.ssh\id_ed25519.pub) yonetici hesapta 'C:\ProgramData\ssh\administrators_authorized_keys' dosyasina ekle."
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
    $failed = $true
} finally {
    Stop-KitTranscript $tr
    if (-not $Unattended) { Read-Host "Bu pencereyi kapatmak icin Enter" | Out-Null }
}
if ($failed) { exit 1 } else { exit 0 }
