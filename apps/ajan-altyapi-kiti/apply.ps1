[CmdletBinding()]
param(
    # Profil adi: profiles\<ad>.json (orn. work, personal). BASLAT.cmd sorar; elle: -Profile personal
    [string]$Profile = '',
    # Profildeki degerleri gecici ezmek icin: -Set machine.label=EV,whatsapp.mode=draft
    [string[]]$Set = @(),
    # Adimlar: preflight, config, research, connectivity, opencode, tools, controlplane, system, verify, pair
    [string[]]$Steps = @('all'),
    [switch]$Unattended,
    [switch]$NoPause
)

$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'scripts\lib.ps1')

$kit = Get-KitRoot
$order = @('preflight', 'config', 'research', 'connectivity', 'opencode', 'tools', 'controlplane', 'system', 'verify', 'pair')
$adminSteps = @('connectivity', 'opencode', 'controlplane', 'system')
$map = @{
    'preflight'    = 'scripts\00-preflight.ps1'
    'config'       = 'scripts\config-apply.ps1'
    'research'     = 'scripts\04-research.ps1'
    'connectivity' = 'scripts\01-connectivity.ps1'
    'opencode'     = 'scripts\02-opencode.ps1'
    'tools'        = 'scripts\03-tools.ps1'
    'controlplane' = 'scripts\07-controlplane.ps1'
    'system'       = 'scripts\05-system.ps1'
    'verify'       = 'scripts\06-verify.ps1'
    'pair'         = 'pair.ps1'
}

if (-not $Profile) {
    if ($env:AJAN_PROFILE) {
        $Profile = $env:AJAN_PROFILE
    } else {
        $hostDet = Find-ProfileForHost
        if ($hostDet.Matched) {
            $Profile = $hostDet.Profile
            Write-Host ("[CIHAZ TANINDI] {0} -> otomatik profil: {1} ({2})" -f $hostDet.HostName, $Profile, $hostDet.Label) -ForegroundColor Green
        } else {
            $Profile = $hostDet.SuggestedProfile
            Write-Host ("[YENI CIHAZ ALGILANDI] Bu PC ({0}) henuz kayitli degil -> onerilen profil: {1}" -f $hostDet.HostName, $Profile) -ForegroundColor Yellow
            Write-Host ("  Bu cihazi kalici tanitmak icin: .\scripts\enroll-device.ps1 -Profile {0} -MaxAccess" -f $Profile) -ForegroundColor Yellow
        }
    }
}
$Profile = $Profile.Trim()

# --- Z9: Kit OneDrive altindaysa once yerel kopyaya gec ---
# OneDrive senkron kilidi / akilli-sync stub dosyalari kurulumu bozabilir.
# Kit %LOCALAPPDATA%\AjanKit-src\<profil> altina kopyalanir ve islem oradan yeniden baslatilir.
# AJAN_KIT_LOCAL=1 bayragi sonsuz donguyu onler. BASLAT.cmd'ye dokunulmaz; bu adim apply.ps1 icindedir.
if ($env:AJAN_KIT_LOCAL -ne '1') {
    $kitFull = [System.IO.Path]::GetFullPath($kit).TrimEnd('\')
    $oneDriveRoots = @()
    foreach ($od in @($env:OneDrive, (Join-Path $env:USERPROFILE 'OneDrive'))) {
        if ($od -and ($oneDriveRoots -notcontains $od)) { $oneDriveRoots += $od }
    }
    $underOneDrive = $false
    foreach ($od in $oneDriveRoots) {
        $odFull = [System.IO.Path]::GetFullPath($od).TrimEnd('\')
        if ($kitFull.Equals($odFull, [System.StringComparison]::OrdinalIgnoreCase) -or
            $kitFull.StartsWith($odFull + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
            $underOneDrive = $true
            break
        }
    }
    if ($underOneDrive) {
        $safeProfile = 'default'
        if ($Profile -cmatch '^[A-Za-z0-9_-]+$') { $safeProfile = $Profile }
        $localKit = Join-Path (Join-Path $env:LOCALAPPDATA 'AjanKit-src') $safeProfile
        $localFull = [System.IO.Path]::GetFullPath($localKit).TrimEnd('\')
        $localApply = Join-Path $localKit 'apply.ps1'
        if ($localFull.StartsWith($kitFull + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
            Write-Host "[Z9][UYARI] Yerel kopya hedefi kitin icinde; OneDrive adimi atlaniyor: $localKit" -ForegroundColor Yellow
        } else {
            Write-Host "[Z9] Kit OneDrive altinda algilandi; temiz yerel kopyaya (mirror) geciliyor: $localKit" -ForegroundColor Yellow
            New-Item -ItemType Directory -Force -Path $localKit | Out-Null
            $excludeNames = @('.git', 'logs', 'backups', 'secrets', 'AjanYedek', 'node_modules')
            $prevEap = $ErrorActionPreference
            try {
                $ErrorActionPreference = 'Stop'
                $rc = Get-Command robocopy.exe -ErrorAction SilentlyContinue
                if ($rc) {
                    $rcArgs = @($kitFull, $localFull, '/MIR', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:2', '/W:1', '/XD') + $excludeNames
                    & $rc.Source @rcArgs | Out-Null
                    if ($LASTEXITCODE -ge 8) { throw ("robocopy hata kodu: " + $LASTEXITCODE) }
                } else {
                    Get-ChildItem -LiteralPath $kit -Force |
                        Where-Object { $excludeNames -notcontains $_.Name } |
                        ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $localKit -Recurse -Force }
                }
            } catch {
                $ErrorActionPreference = $prevEap
                Write-Host ("[HATA] Yerel kopya basarisiz: " + $_.Exception.Message) -ForegroundColor Red
                exit 1
            }
            $ErrorActionPreference = $prevEap
            if (-not (Test-Path -LiteralPath $localApply)) {
                Write-Host "[HATA] Yerel kopyada apply.ps1 bulunamadi: $localApply" -ForegroundColor Red
                exit 1
            }
            $env:AJAN_KIT_LOCAL = '1'
            $env:AJAN_PROFILE = $Profile
            $relaunch = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $localApply + '"'), '-Profile', $Profile)
            if ($Set.Count -gt 0) { $relaunch += '-Set'; $relaunch += ($Set -join ',') }
            if ($Steps.Count -gt 0) { $relaunch += '-Steps'; $relaunch += ($Steps -join ',') }
            if ($Unattended) { $relaunch += '-Unattended' }
            if ($NoPause) { $relaunch += '-NoPause' }
            Write-Host "[Z9] Islem yerel kopyadan yeniden baslatiliyor..." -ForegroundColor Yellow
            $child = Start-Process -FilePath 'powershell.exe' -ArgumentList $relaunch -Wait -PassThru
            exit $child.ExitCode
        }
    }
}

# --- Profili render et (node varsa) ---
$node = Find-Node
if ($node) {
    $renderArgs = @((Join-Path $kit 'src\bin\ajanctl.mjs'), 'render', '--profile', $Profile)
    foreach ($pair in $Set) {
        foreach ($kv in ($pair -split '[,;]')) {
            $kv = $kv.Trim()
            if ($kv) { $renderArgs += @('--set', $kv) }
        }
    }
    Write-Host ("Profil render ediliyor: {0} (node {1})" -f $Profile, $node) -ForegroundColor DarkGray
    & $node @renderArgs 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[HATA] Profil render edilemedi. 'node src\bin\ajanctl.mjs doctor' ile kontrol et." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "[UYARI] Node bulunamadi; onceden render edilmis 'rendered\<profil>' klasoru kullanilacak." -ForegroundColor Yellow
}

$settingsPath = Join-Path $kit ("rendered\{0}\runtime\settings.json" -f $Profile)
if (-not (Test-Path -LiteralPath $settingsPath)) {
    Write-Host ("[HATA] settings.json yok: {0}" -f $settingsPath) -ForegroundColor Red
    Write-Host "Node.js gerekli: 'winget install OpenJS.NodeJS.LTS' veya baska makinede render edilmis rendered\<profil> klasorunu kopyala." -ForegroundColor Yellow
    exit 1
}
$env:AJAN_SETTINGS_PATH = $settingsPath
$env:AJAN_KIT_ROOT = $kit
$env:AJAN_PROFILE = $Profile
$settings = Get-Settings

$list = @()
foreach ($s in $Steps) {
    foreach ($x in ($s -split ',')) {
        $x = $x.Trim().ToLower()
        if (-not $x) { continue }
        if ($x -eq 'all') { foreach ($o in $order) { $list += $o } }
        elseif ($map.ContainsKey($x)) { $list += $x }
        else { Write-Host "[UYARI] Bilinmeyen adim: $x" -ForegroundColor Yellow }
    }
}
$list = @($list | Select-Object -Unique)

$kitVersion = Get-KitVersion
Write-Host ""
Write-Host ("=== AJAN ALTYAPI KITI v{0}  |  profil: {1}  |  makine: {2} ({3}) ===" -f $kitVersion, $settings.profile, $settings.machine.label, $settings.machine.displayName) -ForegroundColor Cyan
Write-Host ("Adimlar: " + ($list -join ', '))
if (Test-IsAdmin) {
    Write-Host "[NOT] Bu pencere yonetici olarak acik. 'tools' adimi Chrome'u yonetici olarak acabilir." -ForegroundColor Yellow
    Write-Host "      Kiti normal (yonetici olmayan) pencereden calistir; yonetici adimlari UAC ile ayri acilir." -ForegroundColor Yellow
} else {
    Write-Host "[NOT] Yonetici gerektiren adimlar (connectivity, opencode, controlplane, system) icin UAC penceresi acilacak." -ForegroundColor Yellow
}

$logs = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$failed = @()
$i = 0

foreach ($step in $list) {
    $i++
    Write-Host ""
    Write-Host ("========== [{0}/{1}] {2} ==========" -f $i, $list.Count, $step.ToUpper()) -ForegroundColor Cyan
    $scriptPath = Join-Path $PSScriptRoot $map[$step]
    if (-not (Test-Path -LiteralPath $scriptPath)) {
        Write-Host ("[HATA] script yok: " + $scriptPath) -ForegroundColor Red
        $failed += $step
        continue
    }

    $isAdminStep = ($adminSteps -contains $step)
    if ($isAdminStep -and -not (Test-IsAdmin)) {
        # v3.1: Farkli UAC yonetici oturumunda ortam degiskenleri kaybolmasin diye profil/settings yolu acikca tasinir.
        $q = { param([string]$v) "'" + ($v -replace "'", "''") + "'" }
        $unattPart = if ($Unattended) { ' -Unattended' } else { '' }
        $elevCmd = ('$env:AJAN_PROFILE={0}; $env:AJAN_SETTINGS_PATH={1}; $env:AJAN_KIT_ROOT={2}; & {3}{4}; exit $LASTEXITCODE' -f
            (& $q $Profile), (& $q $settingsPath), (& $q $kit), (& $q $scriptPath), $unattPart)
        $encoded = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($elevCmd))
        $argLine = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded)
        try {
            Write-Host "Yonetici penceresi aciliyor (UAC'de Evet'e bas)..." -ForegroundColor Yellow
            $p = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $argLine -PassThru -Wait -ErrorAction Stop
            $code = $p.ExitCode
        } catch {
            Write-Host ("[HATA] Yonetici pencere acilmadi: " + $_.Exception.Message) -ForegroundColor Red
            $code = 1
        }
    } else {
        # v3.2: | Tee-Object kullanma - alt script kalici daemon (orn. opencode service / agentd) baslattiginda
        # stdout pipe acik kalir ve apply.ps1 sonsuza kadar kilitlenir. Her adim kendi transcript logunu yazar.
        $stepArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $scriptPath)
        if ($Unattended) { $stepArgs += '-Unattended' }
        & powershell.exe @stepArgs
        $code = $LASTEXITCODE
    }

    if ($code -ne 0) {
        Write-Host ("[HATA] Adim basarisiz: {0} (cikis kodu {1})" -f $step, $code) -ForegroundColor Red
        $failed += $step
    } else {
        Write-Host ("[OK] {0} tamamlandi." -f $step) -ForegroundColor Green
    }

    if (-not $Unattended -and -not $NoPause -and $i -lt $list.Count) {
        Read-Host "Devam etmek icin Enter" | Out-Null
    }
}

Write-Host ""
if ($failed.Count -gt 0) {
    Write-Host ("Basarisiz adimlar: " + ($failed -join ', ')) -ForegroundColor Red
    exit 1
}
Write-Host ("Tum adimlar tamamlandi ({0})." -f $settings.machine.label) -ForegroundColor Green
exit 0
