# AJAN ALTYAPI KITI - Cihaz Tanitma ve Cift-PC Filo Esleme (v3.1)
# Amac: Bu PC'nin donanim/OS/hostname/MAC/Tailscale bilgilerini (SIFIR SIR!) okuyup
#       profiles\<profil>.json dosyasina yazar, karsi profilin fleet.peers kaydini
#       cift yonlu gunceller ve `ajanctl render --all` ile tum sablonlari uretir.
#
# Kullanim:
#   .\scripts\enroll-device.ps1 -Profile personal -Base -MaxAccess   # Sahsi base laptop
#   .\scripts\enroll-device.ps1 -Profile work -MaxAccess             # Diger is PC'sine tasininca
#   .\scripts\enroll-device.ps1                                      # Otomatik bos profili onerir
# Windows PowerShell 5.1 ve PowerShell 7 uyumlu, ASCII-only.

[CmdletBinding()]
param(
    [ValidateSet('', 'personal', 'work')]
    [string]$Profile = '',
    [string]$Label = '',
    [string]$DisplayName = '',
    [switch]$Base,
    [switch]$MaxAccess,
    [switch]$SkipRender
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lib.ps1')
Refresh-Path

$kit = Get-KitRoot
$hostName = $env:COMPUTERNAME
if (-not $hostName) { $hostName = [System.Net.Dns]::GetHostName() }

# 1) Profil belirleme (verilmediyse mevcut hostname eslesmesi veya bos profil)
$det = Find-ProfileForHost -HostName $hostName
if (-not $Profile) {
    if ($det.Matched) {
        $Profile = $det.Profile
        Write-Host ("[CIHAZ TANINDI] {0} zaten '{1}' profiline kayitli; bilgiler guncelleniyor." -f $hostName, $Profile) -ForegroundColor Cyan
    } elseif ($det.Unclaimed.Count -gt 0) {
        $Profile = $det.Unclaimed[0]
        Write-Host ("[YENI CIHAZ] {0} icin sahiplenilmemis profil secildi: '{1}'." -f $hostName, $Profile) -ForegroundColor Yellow
    } else {
        $Profile = 'work'
        Write-Host ("[UYARI] Tum profiller dolu gorunuyor; varsayilan '{0}' secildi (-Profile personal|work verebilirsin)." -f $Profile) -ForegroundColor Yellow
    }
}

$profFile = Join-Path $kit ("profiles\{0}.json" -f $Profile)
$otherProfile = if ($Profile -eq 'personal') { 'work' } else { 'personal' }
$otherFile = Join-Path $kit ("profiles\{0}.json" -f $otherProfile)
if (-not (Test-Path -LiteralPath $profFile)) {
    throw ("Profil dosyasi bulunamadi: " + $profFile)
}

# 2) Gercek cihaz ozelliklerini topla (SIFIR SIR: parola/token/anahtar okunmaz)
$os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
$cs = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue
$cpu = Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | Select-Object -First 1
$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { $_.Name } | Where-Object { $_ })
$bat = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
$formFactor = if ($bat) { 'laptop' } else { 'desktop' }

$modelTxt = ''
if ($cs) { $modelTxt = (($cs.Manufacturer + ' ' + $cs.Model).Trim() -replace '\s+', ' ') }
$osEdition = ''
$isRdpCapable = $false
if ($os) {
    $cap = ([string]$os.Caption).Replace('Microsoft ', '').Trim()
    $osEdition = ("{0} (Build {1})" -f $cap, $os.BuildNumber)
    if ($cap -match 'Pro|Enterprise|Education') { $isRdpCapable = $true }
}
$cpuTxt = ''
if ($cpu) {
    $cpuName = ([string]$cpu.Name).Trim() -replace '\s+', ' '
    $cpuTxt = ("{0} ({1}C/{2}T)" -f $cpuName, $cpu.NumberOfCores, $cpu.NumberOfLogicalProcessors)
}
$ramGb = 0
if ($os -and $os.TotalVisibleMemorySize) {
    $ramGb = [math]::Round(($os.TotalVisibleMemorySize / 1MB), 1)
}
$gpuTxt = ($gpus -join ' / ')

# Aktif NIC MAC adresi (Ethernet oncelikli, yoksa Wi-Fi)
$macAddr = ''
try {
    $nics = @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' -and $_.MacAddress })
    $eth = $nics | Where-Object { $_.Name -match 'Ethernet|LAN' -or $_.InterfaceDescription -match 'Ethernet|Gigabit' } | Select-Object -First 1
    $pick = if ($eth) { $eth } else { $nics | Select-Object -First 1 }
    if ($pick -and $pick.MacAddress) {
        $macAddr = ([string]$pick.MacAddress).Trim().ToUpperInvariant().Replace('-', ':')
    }
} catch {}

# Chrome surumu (>=144 ise chrome-devtools-autoconnect hazir)
$chromeMajor = 0
$chromeExe = Find-Chrome
if ($chromeExe) {
    try {
        $cver = (Get-Item -LiteralPath $chromeExe).VersionInfo.ProductVersion
        if ($cver -match '^(\d+)\.') { $chromeMajor = [int]$Matches[1] }
    } catch {}
}

# Tailscale MagicDNS (oturum aciksa otomatik yakalanir; yoksa bos kalir)
$tsHost = ''
if (Get-Command tailscale -ErrorAction SilentlyContinue) {
    try {
        $tsRaw = (& tailscale status --json 2>$null | Out-String)
        if ($tsRaw -and $tsRaw.Trim()) {
            $tsObj = $tsRaw | ConvertFrom-Json
            if ($tsObj.Self -and $tsObj.Self.DNSName) {
                $tsHost = ([string]$tsObj.Self.DNSName).Trim().TrimEnd('.')
            }
        }
    } catch {}
}

# Zaman dilimi (IANA)
$ianaTz = 'Europe/Istanbul'
try {
    $tzId = (Get-TimeZone -ErrorAction SilentlyContinue).Id
    if ($tzId -and $tzId -ne 'Turkey Standard Time') {
        if ($tzId -match 'UTC') { $ianaTz = 'UTC' }
    }
} catch {}

# Etiket ve gorunen ad
if (-not $Label) {
    $cleanHost = ($hostName.Trim().ToUpperInvariant() -creplace '[^A-Z0-9_-]', '')
    if ($cleanHost.Length -ge 2 -and $cleanHost.Length -le 20) { $Label = $cleanHost }
    else { $Label = if ($Profile -eq 'personal') { 'KISISEL' } else { 'OFIS' } }
} else {
    $Label = ($Label.Trim().ToUpperInvariant() -creplace '[^A-Z0-9_-]', '')
}
$effectiveBase = [bool]($Base -or ($Profile -eq 'personal' -and $rawObj.machine -and $rawObj.machine.isBase -eq $true))
if (-not $DisplayName) {
    $roleText = if ($Profile -eq 'personal') {
        if ($effectiveBase) { 'Sahsi Base ' + $(if ($formFactor -eq 'laptop') { 'Laptop' } else { 'PC' }) }
        else { 'Sahsi ' + $(if ($formFactor -eq 'laptop') { 'Laptop' } else { 'Bilgisayar' }) }
    } else {
        'Ofis ' + $(if ($formFactor -eq 'laptop') { 'Laptop' } else { 'Bilgisayari' })
    }
    $DisplayName = if ($modelTxt) { "{0} ({1} - {2})" -f $Label, $roleText, $modelTxt } else { "{0} ({1})" -f $Label, $roleText }
}

# 3) Mevcut profil JSON'unu oku ve zamanlamalari/ozel alanlari koruyarak guncelle
$rawObj = Get-Content -LiteralPath $profFile -Raw -Encoding UTF8 | ConvertFrom-Json
$existingSchedules = @()
if ($rawObj.controlPlane -and $rawObj.controlPlane.schedules) {
    $existingSchedules = @($rawObj.controlPlane.schedules)
    foreach ($sc in $existingSchedules) {
        if (-not $sc.PSObject.Properties['tz']) {
            $sc | Add-Member -NotePropertyName 'tz' -NotePropertyValue $ianaTz -Force
        }
    }
}

# Karsi profil bilgisi (fleet.peers cift yonlu baglanti icin)
$otherPeerLabel = if ($otherProfile -eq 'work') { 'OFIS' } else { 'KISISEL' }
$otherTsHost = ''
$otherHostName = ''
if (Test-Path -LiteralPath $otherFile) {
    try {
        $otherObj = Get-Content -LiteralPath $otherFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($otherObj.machine) {
            if ($otherObj.machine.label) { $otherPeerLabel = [string]$otherObj.machine.label }
            if ($otherObj.machine.tailscaleHost) { $otherTsHost = [string]$otherObj.machine.tailscaleHost }
            if ($otherObj.machine.hostname) { $otherHostName = [string]$otherObj.machine.hostname }
        }
    } catch {}
}

$peerEntry = [ordered]@{
    id    = $otherProfile
    label = $otherPeerLabel
    role  = $otherProfile
}
if ($otherTsHost) {
    $peerEntry['opencodeUrl'] = ("https://{0}" -f $otherTsHost)
    $peerEntry['controlPlaneUrl'] = ("https://{0}:8443" -f $otherTsHost)
    $peerEntry['notes'] = ("Otomatik eslenen filo esi ({0})" -f $otherHostName)
} elseif ($otherHostName) {
    $peerEntry['notes'] = ("Kayitli filo esi ({0}) - Tailscale oturumu acilip enroll tekrar kosulunca URL dolar" -f $otherHostName)
} else {
    $peerEntry['notes'] = ("Henuz kayitli degil - kiti o PC'ye tasiyip 'scripts\enroll-device.ps1 -Profile {0}' calistir" -f $otherProfile)
}

$machineBlock = [ordered]@{
    label       = $Label
    role        = $Profile
    displayName = $DisplayName
    hostname    = $hostName
    formFactor  = $formFactor
    isBase      = [bool]($Base -or ($Profile -eq 'personal' -and $rawObj.machine -and $rawObj.machine.isBase -eq $true))
}
if ($modelTxt) { $machineBlock['model'] = $modelTxt }
if ($osEdition) { $machineBlock['osEdition'] = $osEdition }
if ($cpuTxt) { $machineBlock['cpu'] = $cpuTxt }
if ($ramGb -gt 0) { $machineBlock['ramGb'] = $ramGb }
if ($gpuTxt) { $machineBlock['gpu'] = $gpuTxt }
if ($tsHost) { $machineBlock['tailscaleHost'] = $tsHost }
$machineBlock['enrolledAt'] = (Get-Date -Format 'yyyy-MM-dd')

$updated = [ordered]@{
    profile = $Profile
    machine = $machineBlock
}

if ($MaxAccess) {
    $updated['opencode'] = [ordered]@{
        permissionMode = 'max'
    }
    $updated['whatsapp'] = [ordered]@{
        enabled = $true
        mode    = 'auto'
    }
    $updated['desktop'] = [ordered]@{
        provider          = 'windows-mcp'
        version           = '0.9.1'
        pythonVersion     = '3.14'
        screenshotScale   = 0.75
        maxImageSize      = '1280x720'
        preferUiaSnapshot = $true
        coordinateLock    = $true
        excludeTools      = @()
    }
    $updated['browser'] = [ordered]@{
        engine   = 'browse'
        tabGroup = 'Agents'
        webmcp   = $true
        fallback = $(if ($chromeMajor -ge 144) { 'chrome-devtools-autoconnect' } else { 'none' })
    }
}

$accessBlock = [ordered]@{
    tailscale = $true
    rustdesk  = $true
    ssh       = $true
    rdp       = [bool]$isRdpCapable
}
if ($macAddr) {
    $accessBlock['wakeOnLan'] = [ordered]@{
        enabled    = $false
        macAddress = $macAddr
        broadcast  = '255.255.255.255'
        port       = 9
    }
}
$updated['access'] = $accessBlock
$updated['fleet'] = [ordered]@{
    peers = @($peerEntry)
}
$updated['controlPlane'] = [ordered]@{
    attachToService = $true
    stateBackend    = 'auto'
    schedules       = $existingSchedules
}
$updated['paths'] = [ordered]@{
    reportDir = ("C:\Users\Public\Documents\{0}-Raporlari" -f $Label)
}

function Write-PrettyJsonFile {
    param([string]$FilePath, $Obj)
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    $rawJson = ($Obj | ConvertTo-Json -Depth 12) + "`n"
    $nodeBin = Find-Node
    if ($nodeBin) {
        try {
            $tmpIn = $FilePath + '.psjson.' + $PID
            [System.IO.File]::WriteAllText($tmpIn, $rawJson, $utf8NoBom)
            # v3.2: Node dogrudan hedef dosyaya UTF-8 yazar (PS 5.1 stdout codepage mojibake'ini tamamen onler).
            & $nodeBin --input-type=module -e "import fs from 'node:fs'; const d = JSON.parse(fs.readFileSync(process.argv[1],'utf8')); fs.writeFileSync(process.argv[2], JSON.stringify(d, null, 2) + '\n', 'utf8');" $tmpIn $FilePath 2>$null
            Remove-Item -LiteralPath $tmpIn -Force -ErrorAction SilentlyContinue
            if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $FilePath)) {
                return
            }
        } catch {}
    }
    [System.IO.File]::WriteAllText($FilePath, $rawJson, $utf8NoBom)
}

Write-PrettyJsonFile -FilePath $profFile -Obj $updated
Write-Host ("[OK] Profil guncellendi: {0}" -f $profFile) -ForegroundColor Green

# 4) Karsi profilin fleet.peers kaydini da bu cihazla otomatik guncelle (cift yonlu filo!)
if (Test-Path -LiteralPath $otherFile) {
    try {
        $otherJson = Get-Content -LiteralPath $otherFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $selfPeer = [ordered]@{
            id    = $Profile
            label = $Label
            role  = $Profile
        }
        if ($tsHost) {
            $selfPeer['opencodeUrl'] = ("https://{0}" -f $tsHost)
            $selfPeer['controlPlaneUrl'] = ("https://{0}:8443" -f $tsHost)
            $selfPeer['notes'] = ("Otomatik eslenen filo esi ({0})" -f $hostName)
        } else {
            $selfPeer['notes'] = ("Kayitli filo esi ({0}, {1}) - Tailscale Serve acilinca URL otomatik dolar" -f $hostName, $formFactor)
        }
        $otherPeers = @()
        if ($otherJson.fleet -and $otherJson.fleet.peers) {
            foreach ($p in @($otherJson.fleet.peers)) {
                if ($p.id -ne $Profile) { $otherPeers += $p }
            }
        }
        $otherPeers += [pscustomobject]$selfPeer
        if (-not $otherJson.PSObject.Properties['fleet']) {
            $otherJson | Add-Member -NotePropertyName 'fleet' -NotePropertyValue ([pscustomobject]@{ peers = $otherPeers }) -Force
        } else {
            $otherJson.fleet = [pscustomobject]@{ peers = $otherPeers }
        }
        Write-PrettyJsonFile -FilePath $otherFile -Obj $otherJson
        Write-Host ("[OK] Karsi profilin filo eslemesi guncellendi: {0} -> peer {1} ({2})" -f $otherProfile, $Label, $hostName) -ForegroundColor Green
    } catch {
        Write-Host ("[UYARI] Karsi profil filo guncellemesi atlandi: " + $_.Exception.Message) -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "=== KAYDEDILEN CIHAZ OZETI ===" -ForegroundColor Cyan
Write-Host ("  Profil     : {0} (Base={1}, MaxAccess={2})" -f $Profile, $machineBlock['isBase'], [bool]$MaxAccess)
Write-Host ("  Hostname   : {0} | Etiket: {1} | Bicim: {2}" -f $hostName, $Label, $formFactor)
Write-Host ("  Donanim    : {0} | {1} | {2} GB RAM | {3}" -f $modelTxt, $cpuTxt, $ramGb, $gpuTxt)
Write-Host ("  OS / RDP   : {0} | RDP={1} (Home surumde GUI yedegi RustDesk)" -f $osEdition, $isRdpCapable)
Write-Host ("  Ag / Chrome: MAC={0} | Tailscale={1} | Chrome={2}" -f $(if ($macAddr) { $macAddr } else { 'yok' }), $(if ($tsHost) { $tsHost } else { 'henuz bagli degil' }), $(if ($chromeMajor -gt 0) { $chromeMajor } else { 'yok' }))

# 5) Profilleri render et + dogrula
if (-not $SkipRender) {
    $node = Find-Node
    if ($node) {
        Write-Host ""
        Write-Host "Tum profiller render ediliyor ve dogrulaniyor..." -ForegroundColor Cyan
        & $node (Join-Path $kit 'src\bin\ajanctl.mjs') render --all | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "ajanctl render --all basarisiz oldu." }
        & $node (Join-Path $kit 'src\bin\ajanctl.mjs') doctor | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "ajanctl doctor basarisiz oldu." }
        Write-Host "[OK] work ve personal profilleri render edildi ve sema dogrulamasindan gecti." -ForegroundColor Green
    } else {
        Write-Host "[UYARI] Node bulunamadi; render atlandi." -ForegroundColor Yellow
    }
}

exit 0
