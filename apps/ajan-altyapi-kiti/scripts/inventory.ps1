# AJAN ALTYAPI KITI v3.2 - cihaz/donanim/altyapi envanteri (R4)
# Amac: tek komutla makinenin durumunu JSON olarak dokmak (DR oncesi/sonrasi
# karsilastirma, kurulum kaniti, degisiklik tespiti icin baz cizgisi).
# Cikti: stdout'a JSON (tek basina, baska satir YOK) + istenirse -OutFile'a ayni JSON (UTF-8 BOM'suz).
# BEST-EFFORT SOZLESME: Salt-okunurdur, HICBIR ayari degistirmez ve HICBIR sir degeri yazmaz.

[CmdletBinding()]
param(
    [string]$OutFile = ''
)

$ErrorActionPreference = 'SilentlyContinue'

$libPath = Join-Path $PSScriptRoot 'lib.ps1'
if (Test-Path -LiteralPath $libPath) {
    try { . $libPath; Refresh-Path } catch {}
}

$notes = New-Object System.Collections.Generic.List[object]

function Add-Note {
    param([string]$Section, [string]$Message)
    $script:notes.Add([pscustomobject][ordered]@{ section = $Section; message = $Message })
}

function ConvertTo-Iso {
    param($Value)
    if ($null -eq $Value) { return $null }
    try { return ([DateTime]$Value).ToString('yyyy-MM-ddTHH:mm:ss') } catch { return [string]$Value }
}

function New-SectionError {
    param([string]$Section, [string]$Message)
    Add-Note $Section $Message
    return [ordered]@{ error = $Message }
}

function Get-QuickVersion {
    param([string]$Exe, [string[]]$ArgsList)
    if (-not $Exe) { return $null }
    try {
        $resolved = $Exe
        if (-not (Test-Path -LiteralPath $resolved)) {
            $c = Get-Command $Exe -ErrorAction SilentlyContinue
            if (-not $c) { return $null }
            $resolved = $c.Source
        }
        $out = (& $resolved @ArgsList 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0) { return $null }
        foreach ($ln in ($out -split "`r?`n")) {
            if ($ln.Trim()) { return $ln.Trim() }
        }
    } catch {}
    return $null
}

$computerName = $env:COMPUTERNAME
try { $computerName = [System.Net.Dns]::GetHostName() } catch {}
$userName = $null
try { $userName = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name } catch {}

$inv = [ordered]@{
    schema       = 2
    generatedAt  = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ss')
    computerName = $computerName
    user         = $userName
    hardware     = $null
    os           = $null
    cpu          = $null
    memory       = $null
    bios         = $null
    disks        = $null
    network      = $null
    bitLocker    = $null
    tpm          = $null
    secureBoot   = $null
    tailnet      = $null
    rustDesk     = $null
    tools        = $null
    vault        = $null
    notes        = $null
}

# --- OS + RAM + Hardware (FormFactor, Model, GPU, Battery) ---
try {
    $osWmi = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop
    $csWmi = Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction SilentlyContinue
    $encWmi = Get-CimInstance -ClassName Win32_SystemEnclosure -ErrorAction SilentlyContinue | Select-Object -First 1
    $gpuWmi = @(Get-CimInstance -ClassName Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { ([string]$_.Name).Trim() } | Where-Object { $_ })
    $batWmi = Get-CimInstance -ClassName Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1

    $formFactor = 'unknown'
    if ($encWmi -and $encWmi.ChassisTypes) {
        $ct = @($encWmi.ChassisTypes | ForEach-Object { [int]$_ })
        if ($ct | Where-Object { $_ -in @(8, 9, 10, 11, 14, 30, 31, 32) }) { $formFactor = 'laptop' }
        elseif ($ct | Where-Object { $_ -in @(3, 4, 5, 6, 7, 13, 15, 16, 35) }) { $formFactor = 'desktop' }
    } elseif ($batWmi) {
        $formFactor = 'laptop'
    }

    $batteryObj = [ordered]@{
        present       = [bool]$batWmi
        chargePercent = if ($batWmi -and $null -ne $batWmi.EstimatedChargeRemaining) { [int]$batWmi.EstimatedChargeRemaining } else { $null }
        onAc          = if ($batWmi -and $null -ne $batWmi.BatteryStatus) { ([int]$batWmi.BatteryStatus -eq 2) } else { $null }
    }

    $inv.hardware = [ordered]@{
        manufacturer = if ($csWmi) { ([string]$csWmi.Manufacturer).Trim() } else { $null }
        model        = if ($csWmi) { ([string]$csWmi.Model).Trim() } else { $null }
        formFactor   = $formFactor
        gpus         = $gpuWmi
        battery      = $batteryObj
    }

    $inv.os = [ordered]@{
        caption        = [string]$osWmi.Caption
        version        = [string]$osWmi.Version
        buildNumber    = [string]$osWmi.BuildNumber
        osArchitecture = [string]$osWmi.OSArchitecture
        installDate    = ConvertTo-Iso $osWmi.InstallDate
        lastBootUpTime = ConvertTo-Iso $osWmi.LastBootUpTime
        error          = $null
    }
    $totalBytes = $null
    if ($csWmi -and $csWmi.TotalPhysicalMemory) { $totalBytes = [uint64]$csWmi.TotalPhysicalMemory }
    elseif ($osWmi.TotalVisibleMemorySize) { $totalBytes = [uint64]([uint64]$osWmi.TotalVisibleMemorySize * 1024) }
    $availBytes = $null
    if ($null -ne $osWmi.FreePhysicalMemory) { $availBytes = [uint64]([uint64]$osWmi.FreePhysicalMemory * 1024) }
    if ($null -ne $totalBytes) {
        $inv.memory = [ordered]@{
            totalBytes     = $totalBytes
            availableBytes = $availBytes
            totalGB        = [Math]::Round($totalBytes / 1GB, 2)
            availableGB    = if ($null -ne $availBytes) { [Math]::Round($availBytes / 1GB, 2) } else { $null }
            error          = $null
        }
        if ($null -eq $availBytes) { Add-Note 'memory' 'Kullanilabilir RAM (FreePhysicalMemory) okunamadi; totalBytes var, availableBytes null.' }
    } else {
        $inv.memory = New-SectionError 'memory' 'Win32_ComputerSystem.TotalPhysicalMemory ve Win32_OperatingSystem.TotalVisibleMemorySize bos.'
    }
} catch {
    $msg = "OS/RAM sorgusu basarisiz (Win32_OperatingSystem): $($_.Exception.Message)"
    $inv.os = New-SectionError 'os' $msg
    $inv.memory = $null
    Add-Note 'memory' 'OS sorgusu basarisiz oldugu icin RAM bolumu de null.'
}

# --- CPU (Win32_Processor, ilk soket) ---
try {
    $cpuWmi = Get-CimInstance -ClassName Win32_Processor -ErrorAction Stop | Select-Object -First 1
    if ($cpuWmi) {
        $inv.cpu = [ordered]@{
            name              = ([string]$cpuWmi.Name).Trim()
            manufacturer      = [string]$cpuWmi.Manufacturer
            cores             = if ($null -ne $cpuWmi.NumberOfCores) { [int]$cpuWmi.NumberOfCores } else { $null }
            logicalProcessors = if ($null -ne $cpuWmi.NumberOfLogicalProcessors) { [int]$cpuWmi.NumberOfLogicalProcessors } else { $null }
            maxClockMhz       = if ($null -ne $cpuWmi.MaxClockSpeed) { [int]$cpuWmi.MaxClockSpeed } else { $null }
            socketDesignation = [string]$cpuWmi.SocketDesignation
            error             = $null
        }
    } else {
        $inv.cpu = New-SectionError 'cpu' 'Win32_Processor bos dondu.'
    }
} catch {
    $inv.cpu = New-SectionError 'cpu' ("CPU sorgusu basarisiz (Win32_Processor): {0}" -f $_.Exception.Message)
}

# --- BIOS ---
try {
    $biosWmi = Get-CimInstance -ClassName Win32_BIOS -ErrorAction Stop
    if ($biosWmi) {
        $inv.bios = [ordered]@{
            manufacturer = [string]$biosWmi.Manufacturer
            version      = [string]$biosWmi.SMBIOSBIOSVersion
            serialNumber = [string]$biosWmi.SerialNumber
            releaseDate  = ConvertTo-Iso $biosWmi.ReleaseDate
            error        = $null
        }
    } else {
        $inv.bios = New-SectionError 'bios' 'Win32_BIOS bos dondu.'
    }
} catch {
    $inv.bios = New-SectionError 'bios' ("BIOS sorgusu basarisiz (Win32_BIOS): {0}" -f $_.Exception.Message)
}

# --- Diskler / SMART ---
try {
    $pdList = @(Get-PhysicalDisk -ErrorAction Stop -WarningAction SilentlyContinue)
    $disks = New-Object System.Collections.Generic.List[object]
    foreach ($pd in $pdList) {
        $disks.Add([pscustomobject][ordered]@{
            friendlyName      = [string]$pd.FriendlyName
            mediaType         = [string]$pd.MediaType
            busType           = [string]$pd.BusType
            sizeBytes         = if ($null -ne $pd.Size) { [uint64]$pd.Size } else { $null }
            healthStatus      = [string]$pd.HealthStatus
            operationalStatus = (($pd.OperationalStatus | ForEach-Object { [string]$_ }) -join ',')
            firmwareVersion   = [string]$pd.FirmwareVersion
            serialNumber      = [string]$pd.SerialNumber
        })
    }
    $inv.disks = $disks.ToArray()
    if ($pdList.Count -eq 0) { Add-Note 'disks' 'Get-PhysicalDisk bos liste dondu.' }
} catch {
    $inv.disks = $null
    Add-Note 'disks' ("Get-PhysicalDisk basarisiz: {0}" -f $_.Exception.Message)
}

# --- Aktif Ag Bagdastiricilari (MAC adresleri, WoL icin) ---
try {
    $nics = @(Get-NetAdapter -Physical -ErrorAction Stop | Where-Object { $_.Status -eq 'Up' -and $_.MacAddress })
    $netList = New-Object System.Collections.Generic.List[object]
    foreach ($n in $nics) {
        $netList.Add([pscustomobject][ordered]@{
            name        = [string]$n.Name
            description = [string]$n.InterfaceDescription
            macAddress  = ([string]$n.MacAddress).Replace('-', ':').ToUpperInvariant()
            linkSpeed   = [string]$n.LinkSpeed
        })
    }
    $inv.network = $netList.ToArray()
} catch {
    $inv.network = $null
}

# --- BitLocker ---
$blVolumes = $null
$blSource = $null
$blErr = $null
try {
    if (Get-Command Get-BitLockerVolume -ErrorAction Stop) {
        $rawVols = @(Get-BitLockerVolume -ErrorAction Stop -WarningAction SilentlyContinue)
        if ($rawVols.Count -gt 0) {
            $blSource = 'Get-BitLockerVolume'
            $vols = New-Object System.Collections.Generic.List[object]
            foreach ($v in $rawVols) {
                $vols.Add([pscustomobject][ordered]@{
                    mountPoint       = [string]$v.MountPoint
                    volumeType       = [string]$v.VolumeType
                    protectionStatus = [string]$v.ProtectionStatus
                    encryptionMethod = [string]$v.EncryptionMethod
                    lockStatus       = [string]$v.LockStatus
                    volumeStatus     = [string]$v.VolumeStatus
                })
            }
            $blVolumes = $vols.ToArray()
        } else { $blErr = 'Get-BitLockerVolume bos liste dondu.' }
    } else { $blErr = 'Get-BitLockerVolume cmdleti yok.' }
} catch { $blErr = ("Get-BitLockerVolume basarisiz: {0}" -f $_.Exception.Message) }

if ($null -eq $blVolumes) {
    try {
        $mbe = Get-Command manage-bde -ErrorAction Stop
        $mbeOut = (& $mbe.Source -status 2>$null | Out-String)
        $invIc = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
        if ($mbeOut -and $mbeOut.Trim()) {
            $summaryLines = @()
            foreach ($ln in ($mbeOut -split "`r?`n")) {
                $t = $ln.Trim()
                if (-not $t) { continue }
                if ([regex]::IsMatch($t, 'password', $invIc)) { continue }
                if ([regex]::IsMatch($t, '^Volume |Protection Status|Encryption Method|Percentage Encrypted|Auto Unlock|Lock Status|Koruma Durumu|ifreleme|Kilit Durumu|Yuzde', $invIc)) { $summaryLines += $t }
            }
            if ($summaryLines.Count -gt 0) {
                $blSource = 'manage-bde -status'
                $blVolumes = $summaryLines
                if ($blErr) { Add-Note 'bitLocker' ("Get-BitLockerVolume kullanilamadi ({0}); manage-bde ozetine dusuldu." -f $blErr) }
            } elseif ([regex]::IsMatch($mbeOut, 'ERROR|denied|reddedildi|eris', $invIc)) {
                $blErr = 'manage-bde -status yonetici yetkisi istiyor; yoneticili kosumda tekrar dene.'
            } else {
                $blErr = 'manage-bde -status ciktisindan ozet satiri cikarilamadi.'
            }
        } else { $blErr = 'manage-bde -status bos cikti verdi.' }
    } catch { $blErr = ("manage-bde basarisiz: {0}" -f $_.Exception.Message) }
}

if ($null -ne $blVolumes) {
    $inv.bitLocker = [ordered]@{ source = $blSource; volumesOrSummary = $blVolumes; error = $null }
} else {
    $inv.bitLocker = $null
    Add-Note 'bitLocker' ("BitLocker durumu alinamadi: {0}" -f $blErr)
}

# --- TPM ---
try {
    if (-not (Get-Command Get-Tpm -ErrorAction Stop)) { throw 'Get-Tpm cmdleti yok.' }
    $tpmWmi = Get-Tpm -ErrorAction Stop
    if ($tpmWmi) {
        $inv.tpm = [ordered]@{
            present              = [bool]$tpmWmi.TpmPresent
            ready                = [bool]$tpmWmi.TpmReady
            enabled              = [bool]$tpmWmi.TpmEnabled
            activated            = [bool]$tpmWmi.TpmActivated
            owned                = [bool]$tpmWmi.TpmOwned
            manufacturerIdTxt    = [string]$tpmWmi.ManufacturerIdTxt
            specificationVersion = [string]$tpmWmi.TpmSpecificationVersion
            error                = $null
        }
    } else {
        $inv.tpm = New-SectionError 'tpm' 'Get-Tpm bos dondu.'
    }
} catch {
    $inv.tpm = New-SectionError 'tpm' ("TPM okunamadi (Get-Tpm): {0}" -f $_.Exception.Message)
}

# --- Secure Boot ---
try {
    $sb = Confirm-SecureBootUEFI -ErrorAction Stop
    $inv.secureBoot = [bool]$sb
    if (-not $sb) { Add-Note 'secureBoot' 'Secure Boot kapali gorunuyor.' }
} catch {
    $inv.secureBoot = $null
    Add-Note 'secureBoot' ("Secure Boot okunamadi: {0}" -f $_.Exception.Message)
}

# --- Tailnet IP + MagicDNS + Serve URL'leri ---
try {
    $tsCmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if (-not $tsCmd) {
        $inv.tailnet = [ordered]@{ available = $false; ipv4 = $null; ipv6 = $null; magicDns = $null; serveUrls = @(); error = 'tailscale komutu bulunamadi.' }
        Add-Note 'tailnet' 'tailscale komutu yok; tailnet IP alinamadi.'
    } else {
        $ip4 = $null; $ip6 = $null; $magicDns = $null; $serveUrls = @(); $tsErr = $null
        try { $o4 = (& $tsCmd.Source ip --4 2>$null | Out-String); if ($o4 -and $o4.Trim()) { $ip4 = (@($o4.Trim() -split "`r?`n") | Select-Object -First 1).Trim() } } catch { $tsErr = $_.Exception.Message }
        try { $o6 = (& $tsCmd.Source ip --6 2>$null | Out-String); if ($o6 -and $o6.Trim()) { $ip6 = (@($o6.Trim() -split "`r?`n") | Select-Object -First 1).Trim() } } catch {}
        try {
            $stJson = (& $tsCmd.Source status --json 2>$null | Out-String)
            if ($stJson -and $stJson.Trim()) {
                $stObj = $stJson | ConvertFrom-Json
                if ($stObj -and $stObj.Self -and $stObj.Self.DNSName) { $magicDns = ([string]$stObj.Self.DNSName).TrimEnd('.') }
            }
        } catch {}
        try {
            $svOut = (& $tsCmd.Source serve status 2>$null | Out-String)
            if ($svOut) {
                $invIc = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
                $ms = [regex]::Matches($svOut, 'https://[A-Za-z0-9.-]+\.ts\.net(?::\d+)?(?:/[^\s)]*)?', $invIc)
                foreach ($m in $ms) { $serveUrls += $m.Value.TrimEnd('/') }
                $serveUrls = @($serveUrls | Select-Object -Unique)
            }
        } catch {}
        $inv.tailnet = [ordered]@{ available = $true; ipv4 = $ip4; ipv6 = $ip6; magicDns = $magicDns; serveUrls = $serveUrls; error = $tsErr }
        if (-not $ip4 -and -not $ip6) { Add-Note 'tailnet' 'tailscale ip bos dondu (cihaz bagli olmayabilir).' }
    }
} catch {
    $inv.tailnet = New-SectionError 'tailnet' ("Tailnet sorgusu basarisiz: {0}" -f $_.Exception.Message)
}

# --- RustDesk ID ---
try {
    $rdId = $null; $rdIdSrc = $null; $rdErr = $null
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
        } catch { $rdErr = $_.Exception.Message }
        if ($rdId) { break }
    }
    if ($rdId) {
        $inv.rustDesk = [ordered]@{ id = $rdId; source = $rdIdSrc; error = $null }
    } else {
        $noteMsg = 'RustDesk ID bulunamadi (RustDesk kurulu olmayabilir).'
        if ($rdErr) { $noteMsg = ("RustDesk config okunamadi: {0}" -f $rdErr) }
        $inv.rustDesk = [ordered]@{ id = $null; source = $null; error = $noteMsg }
        Add-Note 'rustDesk' $noteMsg
    }
} catch {
    $inv.rustDesk = New-SectionError 'rustDesk' ("RustDesk ID alinamadi: {0}" -f $_.Exception.Message)
}

# --- Temel Arac Surumleri (v3.2) ---
try {
    $nodeBin = if (Get-Command Find-Node -ErrorAction SilentlyContinue) { Find-Node } else { 'node' }
    $ocBin = if (Get-Command Find-OpenCode -ErrorAction SilentlyContinue) { Find-OpenCode } else { 'opencode' }
    $brBin = if (Get-Command Find-Browse -ErrorAction SilentlyContinue) { Find-Browse } else { 'browse' }
    $chBin = if (Get-Command Find-Chrome -ErrorAction SilentlyContinue) { Find-Chrome } else { $null }
    $chVer = $null
    if ($chBin -and (Test-Path -LiteralPath $chBin)) {
        try { $chVer = (Get-Item -LiteralPath $chBin).VersionInfo.ProductVersion } catch {}
    }
    $uvBin = 'uv'
    $localUv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (-not (Get-Command uv -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath $localUv)) { $uvBin = $localUv }

    $inv.tools = [ordered]@{
        node     = Get-QuickVersion $nodeBin @('-v')
        opencode = Get-QuickVersion $ocBin   @('--version')
        uv       = Get-QuickVersion $uvBin   @('--version')
        browse   = Get-QuickVersion $brBin   @('--version')
        chrome   = $chVer
    }
} catch {
    $inv.tools = $null
}

# --- DPAPI Kasa Durumu (yalniz dosya varligi ve sifreli bool; SIFIR sir degeri) ---
try {
    $agentRoot = Join-Path $env:LOCALAPPDATA 'AjanInfra'
    try {
        if (Get-Command Get-Settings -ErrorAction SilentlyContinue) {
            $s = Get-Settings
            if ($s) { $agentRoot = Get-AgentRoot $s }
        }
    } catch {}
    $secDir = Join-Path $agentRoot 'secrets'
    $vaultItems = [ordered]@{}
    if (Test-Path -LiteralPath $secDir) {
        $secFiles = @(Get-ChildItem -LiteralPath $secDir -File -Filter '*.txt' -ErrorAction SilentlyContinue)
        foreach ($sf in $secFiles) {
            $enc = $false
            if (Get-Command Test-SecretFileEncrypted -ErrorAction SilentlyContinue) {
                $enc = Test-SecretFileEncrypted -Path $sf.FullName
            }
            $vaultItems[$sf.Name] = [ordered]@{ exists = $true; dpapiEncrypted = [bool]$enc }
        }
    }
    $inv.vault = [ordered]@{
        secretsDir = $secDir
        fileCount  = $vaultItems.Count
        files      = $vaultItems
    }
} catch {
    $inv.vault = $null
}

$inv.notes = $notes.ToArray()
$json = $inv | ConvertTo-Json -Depth 6

if ($OutFile) {
    try {
        $outFull = [System.IO.Path]::GetFullPath($OutFile)
        $parent = Split-Path -Parent $outFull
        if ($parent -and -not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        $encNoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($outFull, $json + "`r`n", $encNoBom)
    } catch {
        [Console]::Error.WriteLine(("[HATA] -OutFile yazilamadi ({0}): {1}" -f $OutFile, $_.Exception.Message))
        exit 1
    }
}

Write-Output $json
exit 0
