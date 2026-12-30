# AJAN ALTYAPI KITI - DPAPI sir deposu (E1, v3.1)
# Windows PowerShell 5.1 ve PowerShell 7 uyumlu, ASCII-only.
# Kayit: ConvertTo-SecureString | ConvertFrom-SecureString (kullaniciya bagli DPAPI) + dar NTFS ACL.
# Okuma: once DPAPI cozmeyi dener; -StrictDpapi verilirse duz-metin dosyalari reddeder;
# varsayilan modda eski duz-metin dosyalar icin acik [UYARI] yazar.

function Test-IsDpapiString {
    param([AllowNull()][string]$Text)
    if (-not $Text) { return $false }
    $t = $Text.Trim()
    if ($t.Length -le 200) { return $false }
    return ($t -match '^01000000[0-9a-fA-F]+$')
}

function ConvertFrom-SecureStringToPlain {
    param([Parameter(Mandatory = $true)][System.Security.SecureString]$Secure)
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

function Test-SecretFileEncrypted {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    try {
        $raw = (Get-Content -LiteralPath $Path -Raw -ErrorAction Stop).Trim()
    } catch {
        return $false
    }
    return (Test-IsDpapiString $raw)
}

function Get-SecretKeyFilePath {
    param(
        [Parameter(Mandatory = $true)][string]$AgentRoot,
        [Parameter(Mandatory = $true)][string]$KeyName
    )
    $secDir = Join-Path $AgentRoot 'secrets'
    if ($KeyName -eq 'OPENROUTER_API_KEY') {
        return (Join-Path $secDir 'openrouter-key.txt')
    }
    $safe = ($KeyName.Trim().ToUpperInvariant() -creplace '[^A-Z0-9_]', '_')
    return (Join-Path $secDir ("env-{0}.txt" -f $safe))
}

function Set-SecretFile {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Value
    )
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    if ($null -eq $Value -or $Value -eq '') {
        Set-Content -LiteralPath $Path -Value '' -Encoding ASCII -NoNewline
        return
    }
    $secure = ConvertTo-SecureString -String $Value -AsPlainText -Force
    $enc = $secure | ConvertFrom-SecureString
    $tmp = $Path + '.tmp.' + $PID
    Set-Content -LiteralPath $tmp -Value $enc -Encoding ASCII -NoNewline
    Move-Item -LiteralPath $tmp -Destination $Path -Force
    # Siki ACL (best-effort): yalniz mevcut kullanici + SYSTEM tam erisim; miras kapalidir.
    try {
        $userSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
        $systemSid = New-Object System.Security.Principal.SecurityIdentifier('S-1-5-18')
        $acl = New-Object System.Security.AccessControl.FileSecurity
        $acl.SetAccessRuleProtection($true, $false)
        $ruleUser = New-Object System.Security.AccessControl.FileSystemAccessRule($userSid, 'FullControl', 'Allow')
        $ruleSystem = New-Object System.Security.AccessControl.FileSystemAccessRule($systemSid, 'FullControl', 'Allow')
        $acl.AddAccessRule($ruleUser)
        $acl.AddAccessRule($ruleSystem)
        Set-Acl -LiteralPath $Path -AclObject $acl -ErrorAction Stop
    } catch {}
}

function Get-SecretFile {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [switch]$StrictDpapi,
        [switch]$Quiet
    )
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $raw = (Get-Content -LiteralPath $Path -Raw -ErrorAction Stop)
    if ($null -eq $raw) { return $null }
    $raw = $raw.Trim()
    if ($raw -eq '') { return $null }
    if (Test-IsDpapiString $raw) {
        try {
            $secure = $raw | ConvertTo-SecureString -ErrorAction Stop
        } catch {
            throw ("DPAPI sir cozulemedi ({0}): dosya farkli kullanici/makine ile sifrelenmis olabilir. Hata: {1}" -f $Path, $_.Exception.Message)
        }
        return (ConvertFrom-SecureStringToPlain $secure)
    }
    if ($StrictDpapi) {
        throw ("Duz-metin sir dosyasi reddedildi (StrictDpapi): {0}" -f $Path)
    }
    if (-not $Quiet) {
        Write-Warning ("Eski duz-metin sir dosyasi okundu (DPAPI ile yeniden sifrelenmeli): {0}" -f $Path)
    }
    return $raw
}

function Import-VaultSecretsToEnv {
    param(
        [Parameter(Mandatory = $true)][string]$AgentRoot,
        [string[]]$KeyNames = @(),
        [switch]$StrictDpapi
    )
    $loaded = @()
    $secDir = Join-Path $AgentRoot 'secrets'
    if (-not (Test-Path -LiteralPath $secDir)) { return $loaded }

    # 1) openrouter-key.txt -> OPENROUTER_API_KEY
    $orFile = Join-Path $secDir 'openrouter-key.txt'
    if (Test-Path -LiteralPath $orFile) {
        try {
            $val = Get-SecretFile -Path $orFile -StrictDpapi:$StrictDpapi -Quiet
            if ($val) {
                [Environment]::SetEnvironmentVariable('OPENROUTER_API_KEY', $val, 'Process')
                $loaded += 'OPENROUTER_API_KEY'
            }
        } catch {}
    }

    # 2) env-<KEY>.txt -> <KEY>
    $envFiles = @(Get-ChildItem -LiteralPath $secDir -Filter 'env-*.txt' -File -ErrorAction SilentlyContinue)
    foreach ($f in $envFiles) {
        $base = [System.IO.Path]::GetFileNameWithoutExtension($f.Name)
        if ($base.Length -le 4) { continue }
        $key = $base.Substring(4).ToUpperInvariant()
        if ($key -cnotmatch '^[A-Z][A-Z0-9_]*$') { continue }
        if ($KeyNames.Count -gt 0 -and ($KeyNames -notcontains $key)) { continue }
        try {
            $val = Get-SecretFile -Path $f.FullName -StrictDpapi:$StrictDpapi -Quiet
            if ($val) {
                [Environment]::SetEnvironmentVariable($key, $val, 'Process')
                if ($loaded -notcontains $key) { $loaded += $key }
            }
        } catch {}
    }
    return $loaded
}
