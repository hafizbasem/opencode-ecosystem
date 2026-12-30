param([switch]$Unattended)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'verify'
$script:pass = 0
$script:warn = 0
$script:fail = 0
function Res {
    param([string]$state, [string]$msg)
    Write-Host ("[{0}] {1}" -f $state, $msg)
    switch ($state) { 'OK' { $script:pass++ } 'WARN' { $script:warn++ } 'FAIL' { $script:fail++ } }
}
try {
    Refresh-Path
    $s = Get-Settings
    Write-Host ("=== DOGRULAMA (VERIFY) - {0} / profil: {1} ===" -f $s.machine.label, $s.profile) -ForegroundColor Cyan

    $oc = Find-OpenCode
    if ($oc) { Res 'OK' ("OpenCode CLI: " + $oc) } else { Res 'FAIL' 'OpenCode CLI bulunamadi' }
    if ($oc) {
        $ver = & $oc --version 2>&1 | Select-Object -First 1
        Res 'OK' ("Surum: " + $ver)
        & $oc api get /api/info 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) { Res 'OK' ("Arka plan servisi saglikli (api /api/info, port {0})" -f $s.opencode.port) }
        else { Res 'FAIL' 'Arka plan servisi yanit vermiyor (opencode service start / restart)' }
    }

    $cfg = Join-Path $env:USERPROFILE '.config\opencode'
    $renderedOpen = Join-Path $kit ("rendered\{0}\opencode" -f $s.profile)
    $files = @(Get-ChildItem -LiteralPath $renderedOpen -Recurse -File -ErrorAction SilentlyContinue)
    foreach ($f in $files) {
        $rel = $f.FullName.Substring($renderedOpen.Length).TrimStart('\')
        if (Test-Path -LiteralPath (Join-Path $cfg $rel)) { Res 'OK' ("Config: " + $rel) } else { Res 'FAIL' ("Config eksik: " + $rel) }
    }

    $b = Find-Browse
    if ($b) {
        Res 'OK' ("browse: " + $b)
        $bs = (& $b status 2>&1 | Out-String)
        Write-Host $bs.Trim()
        if ($bs -match 'not paired|unpaired|no browser|disconnected|missing|not connected') { Res 'WARN' 'browse eklentisi/relay durumunu yukaridaki ciktidan kontrol et' }
        else { Res 'OK' 'browse status ciktisi alindi (eklenti baglantisini yukaridaki metinden dogrula)' }
    } else { Res 'WARN' 'browse kurulu degil' }

    $uvOk = $false
    if (Get-Command uv -ErrorAction SilentlyContinue) { $uvOk = $true }
    if (Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.local\bin\uv.exe')) { $uvOk = $true }
    if ($s.features.windowsMcp -eq $false) { Res 'OK' 'windowsMCP profilde kapali (uv kontrolu atlandi)' }
    elseif ($uvOk) { Res 'OK' 'uv kurulu' } else { Res 'FAIL' 'uv kurulu degil' }

    $chrome = Find-Chrome
    if ($chrome) { Res 'OK' ("Chrome: " + $chrome) } else { Res 'WARN' 'Chrome bulunamadi' }
    if (Get-Process -Name chrome -ErrorAction SilentlyContinue) { Res 'OK' 'Chrome calisiyor' }
    else { Res 'WARN' 'Chrome su an kapali (Chrome gorevi acilista baslatir)' }

    if ($s.access.tailscale -eq $false) { Res 'OK' 'Tailscale profilde kapali' }
    elseif (Get-Command tailscale -ErrorAction SilentlyContinue) {
        Res 'OK' 'Tailscale kurulu'
        # G1: derin dogrulama (best-effort; bu blok FAIL uretmez, yalniz OK/WARN)
        try {
            $tsJson = (& tailscale status --json 2>$null | Out-String)
            if ($tsJson -and $tsJson.Trim()) {
                $tsObj = $tsJson | ConvertFrom-Json
                if ($tsObj.BackendState -eq 'Running') {
                    $selfName = ''
                    if ($tsObj.Self -and $tsObj.Self.HostName) { $selfName = $tsObj.Self.HostName }
                    Res 'OK' ("Tailscale BackendState: Running" + $(if ($selfName) { " (Self: " + $selfName + ")" } else { '' }))
                } elseif ($tsObj.BackendState) { Res 'WARN' ("Tailscale BackendState: " + $tsObj.BackendState + " (Running degil)") }
                else { Res 'WARN' 'Tailscale BackendState okunamadi' }
                # G1: key expiry (30 gunden az kaldiysa WARN; sure dolmussa WARN)
                $keyExpiryRaw = $null
                if ($tsObj.Self) { $keyExpiryRaw = $tsObj.Self.KeyExpiry }
                if ($keyExpiryRaw) {
                    try {
                        $exp = $null
                        $asLong = 0
                        if ([long]::TryParse([string]$keyExpiryRaw, [ref]$asLong) -and $asLong -gt 1000000000) {
                            $exp = [DateTimeOffset]::FromUnixTimeSeconds($asLong)
                        } else {
                            $exp = [DateTimeOffset]::Parse([string]$keyExpiryRaw)
                        }
                        $daysLeft = ($exp - [DateTimeOffset]::Now).TotalDays
                        if ($daysLeft -lt 0) { Res 'WARN' ("Tailscale key expiry gecmis: " + $keyExpiryRaw) }
                        elseif ($daysLeft -lt 30) { Res 'WARN' ("Tailscale key expiry yaklasiyor: {0} ({1:0} gun kaldi)" -f $keyExpiryRaw, $daysLeft) }
                        else { Res 'OK' ("Tailscale key expiry: {0} ({1:0} gun kaldi)" -f $keyExpiryRaw, $daysLeft) }
                    } catch { Res 'WARN' ("Tailscale key expiry parse edilemedi: " + $keyExpiryRaw) }
                } else { Res 'WARN' 'Tailscale key expiry bilgisi yok (Self.KeyExpiry bos)' }
            } else { Res 'WARN' 'tailscale status --json cikti vermedi' }
        } catch { Res 'WARN' ("Tailscale status --json parse edilemedi: " + $_.Exception.Message) }
        # G1: Serve durumu ozeti (varsa ilk satirlar; yoksa bilgi OK)
        try {
            $serveOut = (& tailscale serve status 2>$null | Out-String)
            $serveOut = $(if ($serveOut) { $serveOut.Trim() } else { '' })
            if ($serveOut -and $serveOut -notmatch '(?i)no serve|not configured|no config') {
                Res 'OK' 'Tailscale Serve tanimli (ozet asagida)'
                ($serveOut -split "`r?`n" | Select-Object -First 3) | ForEach-Object { Write-Host ("    serve: " + $_) }
            } else { Res 'WARN' 'Tailscale Serve tanimli degil (ADR-02 uzak erisim icin: pair.ps1 -Tailscale -ConfigureServe)' }
        } catch { Res 'WARN' ("Tailscale Serve durumu okunamadi: " + $_.Exception.Message) }
    } else { Res 'WARN' 'Tailscale yok' }

    $svcList = @()
    if ($s.access.rustdesk -ne $false) { $svcList += 'RustDesk' }
    if ($s.access.ssh -ne $false) { $svcList += 'sshd' }
    if ($s.access.tailscale -ne $false) { $svcList += 'Tailscale' }
    foreach ($svc in $svcList) {
        $sv = Get-Service -Name $svc -ErrorAction SilentlyContinue
        if ($sv) {
            if ($sv.Status -eq 'Running') { Res 'OK' ("Servis {0}: Running" -f $svc) }
            else { Res 'WARN' ("Servis {0}: {1}" -f $svc, $sv.Status) }
        } else { Res 'WARN' ("Servis yok: " + $svc) }
    }

    # --- R5/G5: RustDesk raporu (yalniz OK/WARN; ayar DEGISTIRMEZ) ---
    # Servis durumu + RustDesk ID (varsa config'ten salt-okunur) raporlanir; 2FA/whitelist
    # manuel kontrol notu asagida. Bu blok hicbir RustDesk ayarini otomatik degistirmez.
    Write-Host ""
    Write-Host "=== RUSTDESK (R5/G5) ===" -ForegroundColor Cyan
    if ($s.access.rustdesk -eq $false) {
        Res 'OK' 'RustDesk profilde kapali (R5 bolumu atlandi)'
    } else {
        try {
            $rdSvc = Get-Service -Name 'RustDesk' -ErrorAction SilentlyContinue
            if (-not $rdSvc) { Res 'WARN' 'RustDesk servisi yok' }
            elseif ($rdSvc.Status -eq 'Running') { Res 'OK' 'RustDesk servisi: Running' }
            else { Res 'WARN' ("RustDesk servisi: " + $rdSvc.Status) }
            $rdId = $null
            $rdIdSrc = $null
            $rdCfgCandidates = @(
                (Join-Path $env:APPDATA 'RustDesk\config\RustDesk.toml'),
                (Join-Path $env:APPDATA 'RustDesk\config\RustDesk2.toml'),
                (Join-Path $env:ProgramData 'RustDesk\config\RustDesk.toml'),
                (Join-Path $env:ProgramData 'RustDesk\config\RustDesk2.toml')
            )
            foreach ($rdCfg in $rdCfgCandidates) {
                if (-not $rdCfg) { continue }
                try {
                    if (-not (Test-Path -LiteralPath $rdCfg)) { continue }
                    $rdText = Get-Content -LiteralPath $rdCfg -Raw -ErrorAction Stop
                    if (-not $rdText) { continue }
                    foreach ($rdKey in @('id', 'remote_id')) {
                        foreach ($rdPat in @(("(?m)^\s*{0}\s*=\s*'([^']+)'" -f $rdKey), ('(?m)^\s*{0}\s*=\s*"([^"]+)"' -f $rdKey))) {
                            $rdM = [regex]::Match($rdText, $rdPat)
                            if ($rdM.Success) {
                                $rdTry = $rdM.Groups[1].Value.Trim()
                                if ($rdTry -match '^[0-9][0-9-]*$') { $rdId = $rdTry; $rdIdSrc = $rdCfg; break }
                            }
                        }
                        if ($rdId) { break }
                    }
                } catch {}
                if ($rdId) { break }
            }
            if ($rdId) { Res 'OK' ("RustDesk ID: {0} (kaynak: {1})" -f $rdId, $rdIdSrc) }
            else { Res 'WARN' 'RustDesk ID bulunamadi (config dosyalarinda okunamadi; RustDesk UI icinden kontrol et)' }
        } catch { Res 'WARN' ("RustDesk (R5) kontrolu hatasi: " + $_.Exception.Message) }
        Write-Host "  [MANUEL] RustDesk > Ayarlar > Guvenlik: kalici sifre tanimli mi, 2FA acik mi, IP whitelist tanimli mi - elle dogrula. Bu script hicbir RustDesk ayarini otomatik DEGISTIRMEZ, yalniz raporlar (R5/G5)."
    }

    try {
        $fw = @(Get-NetFirewallRule -Name ($s.taskPrefix + '-*') -ErrorAction SilentlyContinue)
        if ($fw.Count -gt 0) { Res 'OK' ("Firewall kurallari: " + (($fw | ForEach-Object { $_.DisplayName }) -join ' | ')) }
        else { Res 'WARN' 'Firewall kurali yok' }
    } catch { Res 'WARN' 'Firewall kurallari okunamadi (yonetici gerekebilir)' }

    try {
        $tasks = @(Get-ScheduledTask -TaskName ($s.taskPrefix + '-*') -ErrorAction SilentlyContinue)
        if ($tasks.Count -gt 0) {
            foreach ($t in $tasks) {
                $state = [string]$t.State
                if ($state -eq 'Ready' -or $state -eq 'Running') { Res 'OK' ("Gorev {0}: {1}" -f $t.TaskName, $state) }
                else { Res 'WARN' ("Gorev {0}: {1}" -f $t.TaskName, $state) }
            }
        } else { Res 'WARN' 'Zamanlanmis gorev yok' }
    } catch { Res 'WARN' 'Gorevler okunamadi' }

    # Kontrol duzlemi + v3.1 bilesenleri (Guardian, Panel, Streamable HTTP /mcp, SQLite state, DPAPI hijyen)
    $root = Get-AgentRoot $s
    $guardPath = Join-Path $cfg 'plugins\ajan-guardian\index.mjs'
    if ($s.guardian -and $s.guardian.enabled -eq $false) {
        Res 'OK' 'Guardian eklentisi profilde kapali'
    } elseif (Test-Path -LiteralPath $guardPath) {
        Res 'OK' ("Guardian eklentisi kurulu: " + $guardPath)
    } else {
        Res 'FAIL' ("Guardian eklentisi eksik (apply.ps1 -Steps config calistir): " + $guardPath)
    }

    if (($s.features.controlPlane -eq $false) -or ($s.controlPlane.enabled -eq $false)) {
        Res 'OK' 'Kontrol duzlemi profilde kapali'
    } else {
        $cpPort = [int]$s.controlPlane.port
        $cpUp = $false
        try {
            $r = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/health" -f $cpPort) -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
            if ($r.StatusCode -eq 200) { $cpUp = $true; Res 'OK' ("Kontrol duzlemi saglikli: http://127.0.0.1:{0}/health" -f $cpPort) } else { Res 'FAIL' 'Kontrol duzlemi beklenmeyen yanit' }
        } catch { Res 'FAIL' ("Kontrol duzlemi yanit vermiyor (port {0})" -f $cpPort) }
        $tokFile = Join-Path $root 'secrets\control-token.txt'
        if (Test-Path -LiteralPath $tokFile) {
            if (Test-SecretFileEncrypted -Path $tokFile) { Res 'OK' ("Kontrol duzlemi token dosyasi DPAPI sifreli: " + $tokFile) }
            else { Res 'WARN' ("Kontrol duzlemi token dosyasi DUZ METIN! controlplane adimiyla DPAPI'ye tasi: " + $tokFile) }
        } else { Res 'FAIL' 'Kontrol duzlemi token dosyasi yok (controlplane adimini calistir)' }
        if (Test-Path -LiteralPath (Join-Path $root 'control-plane\agentd.mjs')) { Res 'OK' 'Kontrol duzlemi kodu kurulu' } else { Res 'FAIL' 'Kontrol duzlemi kodu kurulu degil' }
        if (Test-Path -LiteralPath (Join-Path $root 'control-plane\panel.html')) { Res 'OK' 'Mobil Komuta Merkezi panel.html kurulu' } else { Res 'WARN' 'control-plane\panel.html eksik (controlplane adimini calistir)' }

        $mcpTransport = if ($s.controlPlane -and $s.controlPlane.mcpTransport) { [string]$s.controlPlane.mcpTransport } else { 'stdio' }
        $mcpShim = Join-Path $root 'bin\ajan-mcp.cmd'
        if ($mcpTransport -eq 'http') {
            Res 'OK' 'MCP tasima modu: Streamable HTTP (POST /mcp; ajan-mcp shim opsiyonel)'
        } else {
            if (Test-Path -LiteralPath $mcpShim) { Res 'OK' ("ajan-mcp shim hazir: " + $mcpShim) } else { Res 'WARN' 'ajan-mcp shim yok (controlplane adimini calistir; OpenCode ajan MCP koprusu icin gerekir)' }
            if (Get-Command ajan-mcp -ErrorAction SilentlyContinue) { Res 'OK' 'ajan-mcp PATH icinde erisilebilir' } else { Res 'WARN' 'ajan-mcp PATH icinde bulunamadi (yeni terminal ac veya controlplane adimini calistir)' }
        }

        # Canli API + Streamable HTTP /mcp (2025-11-25) + Guardian + SQLite state dogrulamasi (v3.2)
        if ($cpUp -and (Test-Path -LiteralPath $tokFile)) {
            try {
                $tokVal = Get-SecretFile -Path $tokFile -Quiet
                if ($tokVal) {
                    $hdrs = @{ Authorization = ('Bearer ' + $tokVal) }
                    $stRes = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/v1/status" -f $cpPort) -Headers $hdrs -UseBasicParsing -TimeoutSec 10 -ErrorAction Stop
                    $stObj = $stRes.Content | ConvertFrom-Json
                    if ($stObj.stateBackend -eq 'sqlite') { Res 'OK' 'State backend: sqlite (WAL aktif)' }
                    else { Res 'WARN' ("State backend: {0} (sqlite WAL onerilir)" -f $stObj.stateBackend) }

                    if ($stObj.probes -and $stObj.probes.opencodeMcp) {
                        if ($stObj.probes.opencodeMcp.ok) {
                            Res 'OK' ("OpenCode MCP kopruleri: " + $stObj.probes.opencodeMcp.detail)
                        } else {
                            Res 'WARN' ("OpenCode MCP kopruleri eksik/kopuk: " + $stObj.probes.opencodeMcp.detail)
                        }
                    }

                    $mcpBody = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"verify","version":"3.2.0"}}}'
                    $mcpHdrs = @{ Authorization = ('Bearer ' + $tokVal); 'MCP-Protocol-Version' = '2025-11-25' }
                    $mcpRes = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/mcp" -f $cpPort) -Method Post -Headers $mcpHdrs -ContentType 'application/json' -Body $mcpBody -UseBasicParsing -TimeoutSec 8 -ErrorAction Stop
                    $mcpObj = $mcpRes.Content | ConvertFrom-Json
                    if ($mcpObj.result -and $mcpObj.result.protocolVersion) {
                        Res 'OK' ("Streamable HTTP /mcp hazir (protokol: {0})" -f $mcpObj.result.protocolVersion)
                    } else { Res 'WARN' 'Streamable HTTP /mcp beklenmeyen initialize yaniti verdi' }

                    try {
                        $gRes = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/v1/guardian?tail=5" -f $cpPort) -Headers $hdrs -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
                        $gObj = $gRes.Content | ConvertFrom-Json
                        if ($gObj -and $gObj.ok) {
                            Res 'OK' ("Guardian telemetri ucu (/v1/guardian) hazir (olay: {0})" -f $gObj.total)
                        }
                    } catch {
                        Res 'WARN' ("Guardian telemetri ucu (/v1/guardian) okunamadi: " + $_.Exception.Message)
                    }
                }
            } catch {
                Res 'WARN' ("Canli /v1/status veya /mcp dogrulamasi atlandi: " + $_.Exception.Message)
            }
        }
    }

    # DPAPI sir kasasi ve eski duz-metin Registry denetimi (v3.2)
    $anyKey = $false
    $plainRegKeys = @()
    $keysToCheck = @($s.secretKeys | Where-Object { $_ })
    if ($keysToCheck -notcontains 'OPENROUTER_API_KEY') { $keysToCheck = @('OPENROUTER_API_KEY') + $keysToCheck }
    foreach ($k in $keysToCheck) {
        if (-not $k) { continue }
        $secFile = Get-SecretKeyFilePath -AgentRoot $root -KeyName $k
        if (Test-SecretFileEncrypted -Path $secFile) { $anyKey = $true; Res 'OK' ("Anahtar DPAPI kasasinda: " + $k) }
        elseif (Test-Path -LiteralPath $secFile) { $anyKey = $true; Res 'WARN' ("Anahtar dosyasi DUZ METIN (04-research.ps1 ile sifrele): " + $k) }
        if ([Environment]::GetEnvironmentVariable($k, 'User')) { $anyKey = $true; $plainRegKeys += $k }
    }
    if ($plainRegKeys.Count -gt 0) {
        Res 'WARN' ("Eski duz-metin HKCU\\Environment anahtarlari tespit edildi ({0}) - 'scripts\04-research.ps1 -PurgePlainEnv' ile DPAPI'ye tasiyip temizle" -f ($plainRegKeys -join ', '))
    }
    if (-not $anyKey) { Res 'WARN' 'Hic arama/LLM API anahtari tanimli degil' }

    $pwFile = Join-Path $root 'secrets\opencode-password.txt'
    if (Test-Path -LiteralPath $pwFile) {
        if (Test-SecretFileEncrypted -Path $pwFile) { Res 'OK' ("Sunucu sifresi DPAPI sifreli: " + $pwFile) }
        else { Res 'WARN' ("Sunucu sifresi DUZ METIN! opencode adimini tekrar kos: " + $pwFile) }
    } else { Res 'WARN' 'Sunucu sifresi dosyasi yok (opencode adimini calistir)' }

    # --- S7: cihaz sertlestirme (best-effort; hepsi OK/WARN, FAIL yok - makineyi kilitleme) ---
    Write-Host ""
    Write-Host "=== SERTLESTIRME KONTROLU (S7) ===" -ForegroundColor Cyan

    try {
        $sb = Confirm-SecureBootUEFI -ErrorAction Stop
        if ($sb) { Res 'OK' 'SecureBoot: acik' } else { Res 'WARN' 'SecureBoot: kapali (BIOS/UEFI ayarlarindan acilmali)' }
    } catch { Res 'WARN' ("SecureBoot okunamadi: " + $_.Exception.Message) }

    try {
        $tpm = Get-Tpm -ErrorAction Stop
        if ($tpm -and $tpm.TpmPresent) { Res 'OK' ("TPM: var (spec={0}, hazir={1})" -f $tpm.TpmSpecificationVersion, $tpm.TpmReady) }
        elseif ($tpm -and ($null -ne $tpm.TpmPresent)) { Res 'WARN' ("TPM: yok veya hazir degil (present={0}, hazir={1})" -f $tpm.TpmPresent, $tpm.TpmReady) }
        else { Res 'WARN' 'TPM okunamadi (Get-Tpm bos/ozelliksiz cikti; VM ortaminda normal olabilir)' }
    } catch { Res 'WARN' ("TPM okunamadi (Get-Tpm): " + $_.Exception.Message) }

    try {
        $hvciKnown = $false; $hvciOn = $false; $hvciMsg = ''
        try {
            $dg = Get-CimInstance -Namespace 'root\Microsoft\Windows\DeviceGuard' -ClassName Win32_DeviceGuard -ErrorAction Stop | Select-Object -First 1
            if ($dg) {
                $hvciKnown = $true
                $running = @($dg.SecurityServicesRunning)
                if ($running -contains 2) { $hvciOn = $true }
                $hvciMsg = ("VBSstatus={0}, calisanServisler={1}" -f $dg.VirtualizationBasedSecurityStatus, ($running -join ','))
            }
        } catch {}
        if (-not $hvciKnown) {
            try {
                $regVal = (Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity' -Name 'Enabled' -ErrorAction Stop).Enabled
                $hvciKnown = $true
                if ([int]$regVal -eq 1) { $hvciOn = $true }
                $hvciMsg = ("registry HypervisorEnforcedCodeIntegrity Enabled={0}" -f $regVal)
            } catch {}
        }
        if (-not $hvciKnown) { Res 'WARN' 'HVCI/DeviceGuard okunamadi (Win32_DeviceGuard + registry)' }
        elseif ($hvciOn) { Res 'OK' ("HVCI: acik (" + $hvciMsg + ")") }
        else { Res 'WARN' ("HVCI: kapali gorunuyor (" + $hvciMsg + ") - Windows Guvenlik > Cihaz Guvenligi > Bellek butunlugu" ) }
    } catch { Res 'WARN' ("HVCI/DeviceGuard kontrolu hatasi: " + $_.Exception.Message) }

    try {
        $ppl = (Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' -Name 'RunAsPPL' -ErrorAction Stop).RunAsPPL
        # 1 = PPL acik (UEFI kilitsiz), 2 = PPL acik (UEFI kilitli); ikisi de "acik" sayilir.
        if ([int]$ppl -ge 1) { Res 'OK' ("LSASS PPL (RunAsPPL): acik (deger={0})" -f $ppl) } else { Res 'WARN' ("LSASS PPL (RunAsPPL)={0}, 1 veya 2 olmali" -f $ppl) }
    } catch { Res 'WARN' ("LSASS PPL kaydi okunamadi: " + $_.Exception.Message) }

    try {
        $mp = Get-MpComputerStatus -ErrorAction Stop
        if ($mp -and $mp.RealTimeProtectionEnabled) { Res 'OK' ("Defender gercek-zamanli koruma: acik (AV={0}, surum={1})" -f $mp.AntivirusEnabled, $mp.AMProductVersion) }
        elseif ($mp) { Res 'WARN' ("Defender gercek-zamanli koruma kapali (RT={0}, AV={1})" -f $mp.RealTimeProtectionEnabled, $mp.AntivirusEnabled) }
        else { Res 'WARN' 'Defender durumu okunamadi (Get-MpComputerStatus bos cikti)' }
    } catch { Res 'WARN' ("Defender durumu okunamadi (Get-MpComputerStatus): " + $_.Exception.Message) }

    # --- W4: MCP araclar kilidi (tools-lock) ozeti (best-effort; FAIL uretmez, yalniz OK/WARN) ---
    # tools-lock.ps1 `exit` kullandigi icin ayni oturumda degil, alt surec olarak kosulur.
    Write-Host ""
    Write-Host "=== MCP ARACLAR KILIDI (W4) ===" -ForegroundColor Cyan
    try {
        # v3.2: Makineye ozgu lock once %LOCALAPPDATA%\<agentRootName>\tools-lock.json altinda aranir (tasinabilir kiti kirletmez).
        $lockCandidates = @(
            (Join-Path $root 'tools-lock.json'),
            (Join-Path $root ("tools-{0}.lock.json" -f $s.machine.label)),
            (Join-Path $kit 'tools-lock.json')
        )
        $lockPath = $null
        foreach ($lc in $lockCandidates) {
            if ($lc -and (Test-Path -LiteralPath $lc)) { $lockPath = $lc; break }
        }
        $lockScript = Join-Path $PSScriptRoot 'tools-lock.ps1'
        if (-not $lockPath) {
            Res 'WARN' ("tools-lock (W4): lock yok - scripts\tools-lock.ps1 -Generate -LockPath `"{0}`" kos" -f (Join-Path $root 'tools-lock.json'))
        } elseif (-not (Test-Path -LiteralPath $lockScript)) {
            Res 'WARN' 'tools-lock (W4): tools-lock.json var ama tools-lock.ps1 bulunamadi'
        } else {
            $psExe = (Get-Process -Id $PID).Path
            if (-not $psExe) { $psExe = 'powershell.exe' }
            $lockOut = (& $psExe -NoProfile -ExecutionPolicy Bypass -File $lockScript -Check -LockPath $lockPath 2>&1 | Out-String)
            $lockCode = $LASTEXITCODE
            $lockLines = @()
            if ($lockOut) { $lockLines = @($lockOut.Trim() -split "`r?`n" | Where-Object { $_ -and $_.Trim() }) }
            if ($lockCode -eq 0) {
                $sonSatir = 'Check OK'
                if ($lockLines.Count -gt 0) { $sonSatir = $lockLines[$lockLines.Count - 1].Trim() }
                Res 'OK' ("tools-lock (W4): " + $sonSatir)
            } else {
                Res 'WARN' ("tools-lock (W4): Check fark buldu (exit {0}) - ayrinti asagida; bilincli degisiklikse tools-lock.ps1 -Generate -LockPath `"{1}`" kos" -f $lockCode, $lockPath)
                foreach ($dl in @($lockLines | Select-Object -First 5)) { Write-Host ("    tools-lock: " + $dl.Trim()) }
            }
        }
    } catch { Res 'WARN' ("tools-lock (W4) ozeti alinamadi: " + $_.Exception.Message) }

    Write-Host ""
    Write-Host ("OZET: OK={0} WARN={1} FAIL={2}" -f $script:pass, $script:warn, $script:fail) -ForegroundColor Cyan
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
} finally {
    Stop-KitTranscript $tr
}
if ($script:fail -gt 0) { exit 1 } else { exit 0 }
