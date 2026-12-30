param([switch]$Unattended)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'preflight'
try {
    Refresh-Path
    $s = Get-Settings
    Write-Host "=== ON KONTROL (PREFLIGHT) ===" -ForegroundColor Cyan
    Write-Host ("Profil: {0} | Makine: {1} ({2}) | Rol: {3}" -f $s.profile, $s.machine.label, $s.machine.displayName, $s.machine.role)
    Write-Host ("Tarih: " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
    $os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
    Write-Host ("Bilgisayar: {0} | Kullanici: {1}" -f $env:COMPUTERNAME, "$env:USERDOMAIN\$env:USERNAME")
    if ($os) { Write-Host ("OS: {0} | Surum: {1} | Build: {2}" -f $os.Caption, $os.Version, $os.BuildNumber) }
    Write-Host ("PS surumu: " + $PSVersionTable.PSVersion.ToString() + " | Yonetici: " + (Test-IsAdmin))
    $cpu = Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cpu) { Write-Host ("CPU: " + $cpu.Name) }
    if ($os) {
        Write-Host ("RAM toplam: {0:N1} GB | su an kullanilabilir: {1:N1} GB" -f ($os.TotalVisibleMemorySize / 1MB), ($os.FreePhysicalMemory / 1MB))
    }
    $gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
    if ($gpus.Count -gt 0) { Write-Host ("GPU: " + ($gpus -join ', ') + "  (entegre/paylasimli olabilir; yerel agir is icin kullanma)") }
    Write-Host ("Kaynak ilkesi: tier={0} | localLlm={1} | heavyBuild={2} | headless={3} | agentd heap={4} MB -> ince istemci, agir is bulut/API'de" -f $s.resources.tier, $s.resources.localLlm, $s.resources.heavyBuild, $s.resources.headlessBrowser, $s.resources.controlPlaneNodeHeapMb)
    $d = Get-PSDrive C -ErrorAction SilentlyContinue
    if ($d) { Write-Host ("C: bos alan: {0:N1} GB" -f ($d.Free / 1GB)) }
    try { $sb = Confirm-SecureBootUEFI -ErrorAction Stop; Write-Host ("Secure Boot: " + $sb) } catch { Write-Host "Secure Boot: bilinmiyor/desteklenmiyor" }

    Write-Host ""
    Write-Host ("--- Profil ozeti (v{0}) ---" -f (Get-KitVersion))
    Write-Host ("  taskPrefix: {0} | agentRootName: {1} | OpenCode: {2}:{3} | agentd: {4}" -f $s.taskPrefix, $s.agentRootName, $s.opencode.hostname, $s.opencode.port, $s.controlPlane.port)
    Write-Host ("  OpenCode ajan: {0} | arastirmaci: {1} | izin modu: {2} | websearch: {3}" -f $s.opencode.agent, $s.opencode.researcherAgent, $s.opencode.permissionMode, $(if ($s.websearch) { $s.websearch.provider } else { 'exa' }))
    Write-Host ("  Desktop: {0}@{1} (py {2}, scale={3}) | Browser: {4} (webmcp={5}, fallback={6})" -f $s.desktop.provider, $s.desktop.version, $s.desktop.pythonVersion, $s.desktop.screenshotScale, $s.browser.engine, $s.browser.webmcp, $s.browser.fallback)
    $peerCount = if ($s.fleet -and $s.fleet.peers) { @($s.fleet.peers).Count } else { 0 }
    Write-Host ("  Guardian: etkin={0} (maxSame={1}, maxSession={2}) | MCP: {3} | attach: {4} | state: {5} | filo peer: {6}" -f $s.guardian.enabled, $s.guardian.maxConsecutiveSameTool, $s.guardian.maxSessionToolCalls, $s.controlPlane.mcpTransport, $s.controlPlane.attachToService, $(if ($s.controlPlane.stateBackend) { $s.controlPlane.stateBackend } else { 'auto' }), $peerCount)
    Write-Host ("  WhatsApp: etkin={0} mod={1} | arastirma={2} | kurulum={3} | windowsMCP={4} | kontrolDuzlemi={5}" -f $s.whatsapp.enabled, $s.whatsapp.mode, $s.features.research, $s.features.installer, $s.features.windowsMcp, $s.features.controlPlane)
    Write-Host ("  Rapor klasoru: {0}" -f $s.paths.reportDir)

    Write-Host ""
    Write-Host "--- BitLocker (C:) ---"
    try {
        $bde = & manage-bde -status C: 2>&1
        $bde | Select-String -Pattern 'Conversion Status|Encryption Method|Protection Status|Donusturme|Sifreleme|Koruma' | ForEach-Object { Write-Host ("  " + $_.Line.Trim()) }
    } catch { Write-Host "  manage-bde calistirilamadi" }

    Write-Host ""
    Write-Host "--- Arastirma / LLM API anahtarlari (DPAPI kasasi ve eski Registry) ---"
    $agentRoot = Get-AgentRoot $s
    foreach ($k in @($s.secretKeys)) {
        if (-not $k) { continue }
        $secFile = Get-SecretKeyFilePath -AgentRoot $agentRoot -KeyName $k
        $inVault = Test-SecretFileEncrypted -Path $secFile
        $inPlainEnv = [bool]([Environment]::GetEnvironmentVariable($k, 'User'))
        $st = if ($inVault -and $inPlainEnv) { 'DPAPI-VAR + [UYARI] DUZ-METIN-ENV' }
              elseif ($inVault) { 'DPAPI-KASADA' }
              elseif ($inPlainEnv) { '[UYARI] YALNIZ-DUZ-METIN-ENV (04-research.ps1 ile tasi)' }
              else { 'yok' }
        Write-Host ("  {0}: {1}" -f $k, $st)
    }

    Write-Host ""
    Write-Host "--- Araclar ---"
    foreach ($c in @('node', 'npm', 'uv', 'uvx', 'git', 'tailscale', 'winget')) {
        $x = Get-Command $c -ErrorAction SilentlyContinue
        Write-Host ("  {0}: {1}" -f $c, $(if ($x) { $x.Source } else { 'YOK' }))
    }
    $oc = Find-OpenCode
    Write-Host ("  OpenCode CLI: " + $(if ($oc) { $oc } else { 'YOK' }))
    if ($oc) { try { Write-Host ("  OpenCode surum: " + (& $oc --version 2>&1 | Select-Object -First 1)) } catch {} }

    Write-Host ""
    Write-Host "--- Chrome / browse ---"
    $chrome = Find-Chrome
    if ($chrome) {
        $ver = (Get-Item -LiteralPath $chrome).VersionInfo.ProductVersion
        Write-Host ("  Chrome: {0} (surum {1})" -f $chrome, $ver)
        Write-Host ("  Chrome calisiyor: " + [bool](Get-Process -Name chrome -ErrorAction SilentlyContinue))
    } else { Write-Host "  Chrome: bulunamadi (yol kontrol edin)" }
    $b = Find-Browse
    Write-Host ("  browse: " + $(if ($b) { $b } else { 'YOK' }))

    Write-Host ""
    Write-Host "--- Mevcut OpenCode yapilandirmasi ---"
    $cfg = Join-Path $env:USERPROFILE '.config\opencode'
    if (Test-Path -LiteralPath $cfg) {
        Get-ChildItem -LiteralPath $cfg -Force | ForEach-Object { Write-Host ("  - " + $_.Name) }
    } else { Write-Host "  (yok)" }

    Write-Host ""
    Write-Host "--- Ag arayuzleri (IPv4) ---"
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1' } |
        ForEach-Object { Write-Host ("  {0}: {1}" -f $_.InterfaceAlias, $_.IPAddress) }

    Write-Host ""
    Write-Host ("--- Zamanlanmis gorevler ({0}-*) ---" -f $s.taskPrefix)
    try {
        $ts = @(Get-ScheduledTask -TaskName ($s.taskPrefix + '-*') -ErrorAction SilentlyContinue)
        if ($ts.Count -gt 0) { $ts | ForEach-Object { Write-Host ("  {0}: {1}" -f $_.TaskName, $_.State) } }
        else { Write-Host "  (henuz yok)" }
    } catch { Write-Host "  sorgulanamadi" }

    # --- U5: Recall durumu (salt-okuma, best-effort; kayit degismez) ---
    Write-Host ""
    Write-Host "--- Recall durumu (U5, salt-okuma) ---"
    try {
        $recallAny = $false
        $recallOff = $false
        $recallPaths = @(
            'HKCU:\Software\Policies\Microsoft\Windows\WindowsAI',
            'HKLM:\Software\Policies\Microsoft\Windows\WindowsAI',
            'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
        )
        foreach ($rp in $recallPaths) {
            try {
                $props = Get-ItemProperty -Path $rp -ErrorAction SilentlyContinue
                if ($props) {
                    $hit = $props.PSObject.Properties['DisableAIDataAnalysis']
                    if ($hit) {
                        $recallAny = $true
                        if ([int]$hit.Value -eq 1) { $recallOff = $true }
                        Write-Host ("  {0} DisableAIDataAnalysis={1}" -f $rp, $hit.Value)
                    } else {
                        Write-Host ("  {0} DisableAIDataAnalysis=YOK" -f $rp)
                    }
                } else {
                    Write-Host ("  {0} (anahtar yok)" -f $rp)
                }
            } catch { Write-Host ("  {0} sorgulanamadi" -f $rp) }
        }
        if ($recallOff) { Write-Host "  Sonuc: Recall kapali gorunuyor (DisableAIDataAnalysis=1)." }
        elseif ($recallAny) { Write-Host "  Sonuc: DisableAIDataAnalysis=0 - Recall politikasi acik gorunuyor; Ayarlar'dan kapatmayi degerlendir." }
        else { Write-Host "  Sonuc: policy degeri bulunamadi; Recall durumu policy ile bilinmiyor." }
        Write-Host "  Manuel dogrulama: Ayarlar > Gizlilik ve guvenlik > Recall ve anlik goruntuler (Settings > Privacy & security > Recall & snapshots). Click to Do yuzeyini de kontrol et. Bu script kayda yazmaz."
    } catch { Write-Host "  Recall durumu sorgulanamadi (atlandi)." }

    # --- U6: Defender / ASR / CFA durumu (salt-okuma, best-effort) ---
    Write-Host ""
    Write-Host "--- Defender durumu (U6, salt-okuma) ---"
    try {
        $mp = Get-MpComputerStatus -ErrorAction SilentlyContinue
        if ($mp) {
            Write-Host ("  RealTimeProtectionEnabled: {0}" -f $mp.RealTimeProtectionEnabled)
            Write-Host ("  AntivirusEnabled: {0} | AMServiceEnabled: {1} | BehaviorMonitorEnabled: {2}" -f $mp.AntivirusEnabled, $mp.AMServiceEnabled, $mp.BehaviorMonitorEnabled)
            Write-Host ("  NISEnabled: {0} | OnAccessProtectionEnabled: {1}" -f $mp.NISEnabled, $mp.OnAccessProtectionEnabled)
            if ($mp.AntivirusSignatureLastUpdated) { Write-Host ("  Imza son guncelleme: {0}" -f $mp.AntivirusSignatureLastUpdated) }
        } else { Write-Host "  Get-MpComputerStatus: sonuc yok (Defender servisi/module olmayabilir)." }
    } catch { Write-Host "  Defender durumu sorgulanamadi (atlandi)." }
    try {
        $pref = Get-MpPreference -ErrorAction SilentlyContinue
        if ($pref) {
            $asrIds = @($pref.AttackSurfaceReductionRules_Ids | Where-Object { $_ -and ("$_".Trim() -ne '') })
            $asrActs = @($pref.AttackSurfaceReductionRules_Actions | Where-Object { $_ -ne $null })
            Write-Host ("  ASR tanimli kural sayisi: {0}" -f $asrIds.Count)
            if ($asrActs.Count -gt 0) {
                $tally = $asrActs | Group-Object | ForEach-Object { "{0}x{1}" -f $_.Name, $_.Count }
                Write-Host ("  ASR eylem dagilimi (ham deger; 0=Disabled,1=Block,2=Audit): " + ($tally -join ', '))
            }
            Write-Host ("  CFA (Controlled Folder Access): {0} (0=kapali,1=acik,2=audit)" -f $pref.EnableControlledFolderAccess)
            Write-Host ("  Exclusion sayisi (deger yazilmaz): path={0} process={1} ip={2}" -f @($pref.ExclusionPath | Where-Object { $_ }).Count, @($pref.ExclusionProcess | Where-Object { $_ }).Count, @($pref.ExclusionIpAddress | Where-Object { $_ }).Count)
            Write-Host "  Not (U6): Yeni ASR kurallarini once Audit modunda baslat; Block ajanin yazma/indirme islerini kirabilir. Kirilan is icin Defender olayini (or. 1121) ve dar exclusion kaydini incele."
        } else { Write-Host "  Get-MpPreference: sonuc yok." }
    } catch { Write-Host "  ASR/CFA ozeti sorgulanamadi (atlandi)." }

    # --- Z8: Ofis agi gercekleri (proxy/NTP/DNS/MITM-CA/DERP) ---
    Write-Host ""
    Write-Host "--- Ofis agi (Z8, best-effort) ---"
    try {
        foreach ($vn in @('HTTP_PROXY', 'HTTPS_PROXY')) {
            $vv = $null
            foreach ($scope in @('Process', 'User', 'Machine')) {
                try { $t = [Environment]::GetEnvironmentVariable($vn, $scope); if ($t) { $vv = $t; break } } catch {}
            }
            Write-Host ("  {0}: {1} (deger yazilmaz)" -f $vn, $(if ($vv) { 'VAR' } else { 'YOK' }))
        }
        foreach ($vn2 in @('http_proxy', 'https_proxy')) {
            $vv2 = $null
            foreach ($scope2 in @('Process', 'User', 'Machine')) {
                try { $t2 = [Environment]::GetEnvironmentVariable($vn2, $scope2); if ($t2) { $vv2 = $t2; break } } catch {}
            }
            Write-Host ("  {0}: {1} (deger yazilmaz)" -f $vn2, $(if ($vv2) { 'VAR' } else { 'YOK' }))
        }
    } catch { Write-Host "  Proxy env varligi sorgulanamadi (atlandi)." }
    try {
        $ca = $null
        foreach ($scope3 in @('Process', 'User', 'Machine')) {
            try { $t3 = [Environment]::GetEnvironmentVariable('NODE_EXTRA_CA_CERTS', $scope3); if ($t3) { $ca = $t3; break } } catch {}
        }
        Write-Host ("  NODE_EXTRA_CA_CERTS: {0} (deger yazilmaz; ofis MITM CA kullaniliyorsa Node'un bunu gormesi gerekir)" -f $(if ($ca) { 'VAR' } else { 'YOK' }))
    } catch { Write-Host "  NODE_EXTRA_CA_CERTS sorgulanamadi (atlandi)." }
    try {
        $w32 = @(& w32tm /query /status 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
        if ($w32.Count -gt 0) {
            Write-Host "  NTP (w32tm /query /status, ozet):"
            $w32 | Select-Object -First 6 | ForEach-Object { Write-Host ("    " + $_) }
        } else { Write-Host "  NTP (w32tm): cikti yok." }
        Write-Host "  Not: saat kaymasi <2 dk hedeflenir (Z8); servis calismiyorsa cikti bunu soyler, elle 'w32tm /query /status' ile bak."
    } catch { Write-Host "  NTP sorgusu basarisiz (atlandi)." }
    try {
        $dns = @(Resolve-DnsName -Name 'openrouter.ai' -Type A -ErrorAction SilentlyContinue)
        $ips = @($dns | Where-Object { $_.IPAddress } | ForEach-Object { $_.IPAddress })
        if ($ips.Count -gt 0) { Write-Host ("  DNS openrouter.ai: {0} A kaydi, ilk IP {1}" -f $ips.Count, $ips[0]) }
        else { Write-Host "  DNS openrouter.ai: A kaydi bulunamadi (ofis DNS/proxy kurulumunu kontrol et)." }
    } catch { Write-Host "  DNS sorgusu basarisiz (atlandi)." }
    try {
        $tsCmd = Get-Command tailscale -ErrorAction SilentlyContinue
        if (-not $tsCmd) {
            Write-Host "  Tailscale netcheck: tailscale komutu YOK (DERP/UDP durumu bilinmiyor)."
        } else {
            Write-Host ("  Tailscale netcheck: komut VAR ({0}); kisa kosum deneniyor..." -f $tsCmd.Source)
            try {
                $ncRes = Invoke-ProcessWithTimeout -FilePath $tsCmd.Source -Arguments 'netcheck' -TimeoutMs 10000
                if ($ncRes.TimedOut) {
                    Write-Host "    netcheck 10 sn icinde bitmedi (elle: tailscale netcheck)."
                } else {
                    $nc = @(($ncRes.StdOut + "`n" + $ncRes.StdErr) -split "`r?`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
                    if ($nc.Count -gt 0) { $nc | Select-Object -First 8 | ForEach-Object { Write-Host ("    " + $_) } }
                    else { Write-Host "    netcheck cikti vermedi." }
                }
            } catch { Write-Host "    netcheck kosulamadi; elle calistir: tailscale netcheck" }
        }
        Write-Host "  Not (Z8/DERP): UDP blogluysa Tailscale DERP TCP yedegine duser; prefer-derp/relay durumu 'tailscale netcheck' ciktisinda gorulur."
    } catch { Write-Host "  Tailscale netcheck kontrolu basarisiz (atlandi)." }

    Write-Host ""
    Write-Host ("Rapor kaydedildi: " + (Join-Path $logDir 'preflight.log'))
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
} finally {
    Stop-KitTranscript $tr
}
exit 0
