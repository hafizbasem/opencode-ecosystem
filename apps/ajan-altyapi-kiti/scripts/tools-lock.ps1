# AJAN ALTYAPI KITI - W4: MCP araclar kilidi (tools-lock)
# Kullanim:
#   powershell -File scripts\tools-lock.ps1 -Generate   (lock uret/guncelle)
#   powershell -File scripts\tools-lock.ps1 -Check      (lock ile karsilastir; farkta exit 1)
# Kaynak: ~/.config/opencode/opencode.jsonc (yoksa opencode.json) icindeki mcp.servers.
# Calistirilabilir (local/stdio) sunucularda MCP initialize + tools/list denenir (timeout'lu,
# best-effort). Uzak (url) sunucular listelenir, sondalanmaz. Hassas degerler (apiKey,
# header degerleri, env degerleri) lock'a YAZILMAZ; yalniz var/yok + anahtar adlari yazilir.
# toolsHash: arac adi + aciklama + inputSchema uzerinden sha256 (tanim degisimi = rug-pull
# suphesi; yalniz ad listesi degil, sema degisimi de gorulur). PS 5.1 + 7 uyumlu, ASCII-only.
# lib.ps1'e bagimli degildir; 06-verify.ps1 bu scripti alt surec olarak cagirir.

param(
    [switch]$Generate,
    [switch]$Check,
    [string]$ConfigPath = '',
    [string]$LockPath = '',
    [int]$TimeoutSec = 20,
    [switch]$ProbeRemote
)

$script:KitRoot = Split-Path -Parent $PSScriptRoot
if (-not $LockPath) { $LockPath = Join-Path $script:KitRoot 'tools-lock.json' }
if ($TimeoutSec -lt 1) { $TimeoutSec = 1 }

if ($Generate -and $Check) { Write-Host '[FAIL] -Generate ve -Check ayni anda verilmez'; exit 2 }
if (-not $Generate -and -not $Check) {
    Write-Host 'Kullanim: tools-lock.ps1 -Generate | -Check [-ConfigPath <yol>] [-LockPath <yol>] [-TimeoutSec <sn>]'
    exit 2
}

function Refresh-PathLocal {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $parts = @()
    if ($m) { $parts += $m }
    if ($u) { $parts += $u }
    if ($parts.Count -gt 0) { $env:Path = ($parts -join ';') }
}
Refresh-PathLocal

function Resolve-ConfigPath {
    param([string]$Explicit)
    if ($Explicit) { return $Explicit }
    $dir = Join-Path $env:USERPROFILE '.config\opencode'
    foreach ($n in @('opencode.jsonc', 'opencode.json')) {
        $p = Join-Path $dir $n
        if (Test-Path -LiteralPath $p) { return $p }
    }
    return (Join-Path $dir 'opencode.jsonc')
}

# JSONC temizligi: string disinda // ve /* */ yorumlarini at, sonda kalan virgulleri at.
# Basit karakter taramasi; string kacislari (\" ve \\) gozetilir.
function ConvertFrom-JsoncText {
    param([string]$Text)
    if ($Text.Length -gt 0 -and $Text[0] -eq [char]0xFEFF) { $Text = $Text.Substring(1) }
    $sb = New-Object System.Text.StringBuilder
    $inStr = $false; $esc = $false; $i = 0
    while ($i -lt $Text.Length) {
        $c = [string]$Text[$i]
        if ($inStr) {
            [void]$sb.Append($c)
            if ($esc) { $esc = $false }
            elseif ($c -eq '\') { $esc = $true }
            elseif ($c -eq '"') { $inStr = $false }
            $i++; continue
        }
        if ($c -eq '"') { $inStr = $true; [void]$sb.Append($c); $i++; continue }
        if ($c -eq '/' -and ($i + 1) -lt $Text.Length -and [string]$Text[$i + 1] -eq '/') {
            while ($i -lt $Text.Length -and [string]$Text[$i] -ne "`n") { $i++ }
            continue
        }
        if ($c -eq '/' -and ($i + 1) -lt $Text.Length -and [string]$Text[$i + 1] -eq '*') {
            $i += 2
            while (($i + 1) -lt $Text.Length -and -not ([string]$Text[$i] -eq '*' -and [string]$Text[$i + 1] -eq '/')) { $i++ }
            $i += 2
            if ($i -gt $Text.Length) { $i = $Text.Length }
            continue
        }
        [void]$sb.Append($c); $i++
    }
    # Sondaki virguller (trailing comma): string disinda, sonraki anlamli karakter } veya ] ise virgulu dusur.
    $t = $sb.ToString()
    $sb2 = New-Object System.Text.StringBuilder
    $inStr = $false; $esc = $false; $i = 0
    while ($i -lt $t.Length) {
        $c = [string]$t[$i]
        if ($inStr) {
            [void]$sb2.Append($c)
            if ($esc) { $esc = $false }
            elseif ($c -eq '\') { $esc = $true }
            elseif ($c -eq '"') { $inStr = $false }
            $i++; continue
        }
        if ($c -eq '"') { $inStr = $true; [void]$sb2.Append($c); $i++; continue }
        if ($c -eq ',') {
            $j = $i + 1
            while ($j -lt $t.Length -and ([string]$t[$j]) -match '\s') { $j++ }
            if ($j -lt $t.Length -and (([string]$t[$j]) -eq '}' -or ([string]$t[$j]) -eq ']')) { $i++; continue }
        }
        [void]$sb2.Append($c); $i++
    }
    return $sb2.ToString()
}

function Get-Prop {
    param($Obj, [string]$Name)
    if ($null -eq $Obj) { return $null }
    # OrderedDictionary/hashtable girdileri (probe tarafi) PSObject.Properties ile gelmez.
    if ($Obj -is [System.Collections.IDictionary]) {
        if ($Obj.Contains($Name)) { return $Obj[$Name] }
        return $null
    }
    $p = $Obj.PSObject.Properties[$Name]
    if ($p) { return $p.Value }
    return $null
}

function Test-Prop {
    param($Obj, [string]$Name)
    if ($null -eq $Obj) { return $false }
    if ($Obj -is [System.Collections.IDictionary]) { return [bool]$Obj.Contains($Name) }
    return [bool]$Obj.PSObject.Properties[$Name]
}

function Get-ObjectKeysSorted {
    param($Obj)
    $keys = @()
    if ($null -ne $Obj) {
        if ($Obj -is [System.Collections.IDictionary]) {
            $keys = @($Obj.Keys | ForEach-Object { [string]$_ } | Sort-Object)
        } else {
            $keys = @($Obj.PSObject.Properties | ForEach-Object { [string]$_.Name } | Sort-Object)
        }
    }
    return ,$keys
}

function Redact-CommandArgs {
    param([object[]]$Cmd)
    $out = @()
    $sensitiveNext = $false
    $invIc = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    foreach ($raw in @($Cmd)) {
        $a = [string]$raw
        if ($sensitiveNext) { $out += '***'; $sensitiveNext = $false; continue }
        if ([regex]::IsMatch($a, '^--(api[-_]?key|token|authorization|password|passwd|secret)$', $invIc)) { $out += $a; $sensitiveNext = $true; continue }
        if ([regex]::IsMatch($a, '^--(api[-_]?key|token|authorization|password|passwd|secret)=', $invIc)) { $out += ($a -creplace '=.*', '=***'); continue }
        if (($a -cmatch 'sk-[A-Za-z0-9_-]{8,}|tvly-[A-Za-z0-9_-]{8,}|fc-[A-Za-z0-9_-]{12,}|pplx-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{16,}|01000000[0-9a-fA-F]{192,}') -or [regex]::IsMatch($a, '\b(?:Bearer|Basic)\s+\S+', $invIc)) { $out += '***'; continue }
        $out += $a
    }
    return ,$out
}

function Redact-Url {
    param([string]$Url)
    $invIc = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    $u = $Url
    $u = [regex]::Replace($u, '(://[^/@:]+):[^/@]*@', '$1:***@', $invIc)
    $u = [regex]::Replace($u, '([?&](?:api[-_]?key|token|secret|password|auth)=)[^&]*', '$1***', $invIc)
    return $u
}

function ConvertTo-QuotedArg {
    param([string]$A)
    if ($A -match '[\s"]') { return '"' + ($A -replace '"', '\"') + '"' }
    return $A
}

function Resolve-Executable {
    param([string]$Exe)
    if (-not $Exe) { return $null }
    if ($Exe -match '[\\/:]') {
        if (Test-Path -LiteralPath $Exe) { return $Exe }
        return $null
    }
    # Windows PS 5.1'de Get-Command 'npx' once npx.ps1 dondurebilir; ProcessStartInfo.UseShellExecute=$false
    # .ps1 calistiramaz. Bu yuzden .exe/.cmd/.bat/.com once secilir.
    $all = @(Get-Command $Exe -All -ErrorAction SilentlyContinue | Where-Object { $_.Source })
    foreach ($ext in @('.exe', '.cmd', '.bat', '.com')) {
        $hit = $all | Where-Object { $_.Source.ToLowerInvariant().EndsWith($ext) } | Select-Object -First 1
        if ($hit -and $hit.Source) { return $hit.Source }
    }
    foreach ($extraDir in @(
        (Join-Path $env:USERPROFILE '.local\bin'),
        (Join-Path $env:APPDATA 'npm'),
        (Join-Path $env:ProgramFiles 'nodejs')
    )) {
        foreach ($ext in @('.exe', '.cmd', '.bat')) {
            $cand = Join-Path $extraDir ($Exe + $ext)
            if (Test-Path -LiteralPath $cand) { return $cand }
        }
    }
    $first = $all | Select-Object -First 1
    if ($first -and $first.Source) { return $first.Source }
    return $null
}

function Get-ToolsHash {
    param($Tools)
    $lines = @()
    foreach ($t in @($Tools)) {
        if ($null -eq $t) { continue }
        $name = [string](Get-Prop $t 'name')
        if (-not $name) { continue }
        $desc = [string](Get-Prop $t 'description')
        $schema = ''
        $sv = Get-Prop $t 'inputSchema'
        if ($null -ne $sv) { $schema = ($sv | ConvertTo-Json -Compress -Depth 20) }
        $outSchema = ''
        $osv = Get-Prop $t 'outputSchema'
        if ($null -ne $osv) { $outSchema = ($osv | ConvertTo-Json -Compress -Depth 20) }
        $ann = ''
        $av = Get-Prop $t 'annotations'
        if ($null -ne $av) { $ann = ($av | ConvertTo-Json -Compress -Depth 10) }
        $lines += ($name + "`n" + $desc + "`n" + $schema + "`n" + $outSchema + "`n" + $ann)
    }
    $sorted = @($lines | Sort-Object)
    $text = $sorted -join "`n"
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($text)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { $hashBytes = $sha.ComputeHash($bytes) } finally { $sha.Dispose() }
    return ([System.BitConverter]::ToString($hashBytes) -replace '-', '').ToLowerInvariant()
}

function Truncate-ForLog {
    param([string]$S, [int]$Max = 200)
    $t = (($S -replace '[\r\n]+', ' ').Trim())
    if ($t.Length -gt $Max) { $t = $t.Substring(0, $Max) }
    return $t
}

# MCP stdio sondasi: initialize + notifications/initialized + tools/list gonderir,
# stdin kapatir, ciktiyi timeout icinde okur. Best-effort: hata firlatmaz, Status dondurur.
function Invoke-McpProbe {
    param([string]$ExePath, [object[]]$ArgsList, $EnvObj, [int]$TimeoutMs)
    $result = [pscustomobject]@{ Status = 'error'; Error = ''; Tools = @() }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $argStr = (@($ArgsList) | ForEach-Object { ConvertTo-QuotedArg ([string]$_) }) -join ' '
    $invIc = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    if ([regex]::IsMatch($ExePath, '\.(cmd|bat)$', $invIc)) {
        $psi.FileName = $env:ComSpec
        $psi.Arguments = '/d /c "' + (ConvertTo-QuotedArg $ExePath) + $(if ($argStr) { ' ' + $argStr } else { '' }) + '"'
    } elseif ([regex]::IsMatch($ExePath, '\.ps1$', $invIc)) {
        $psi.FileName = 'powershell.exe'
        $psi.Arguments = '-NoProfile -ExecutionPolicy Bypass -File ' + (ConvertTo-QuotedArg $ExePath) + $(if ($argStr) { ' ' + $argStr } else { '' })
    } else {
        $psi.FileName = $ExePath
        $psi.Arguments = $argStr
    }
    $psi.UseShellExecute = $false
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $script:KitRoot
    if ($null -ne $EnvObj) {
        foreach ($p in @($EnvObj.PSObject.Properties)) {
            # PS 5.1 (.NET Framework): EnvironmentVariables (StringDictionary);
            # PS 7 (.NET Core): Environment (Dictionary). Ikisini de dene.
            $done = $false
            try { $psi.EnvironmentVariables[[string]$p.Name] = [string]$p.Value; $done = $true } catch {}
            if (-not $done) { try { $psi.Environment[[string]$p.Name] = [string]$p.Value } catch {} }
        }
    }
    $proc = $null
    try {
        $proc = New-Object System.Diagnostics.Process
        $proc.StartInfo = $psi
        [void]$proc.Start()
        $errTask = $proc.StandardError.ReadToEndAsync()
        $proc.StandardInput.WriteLine('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"ajan-tools-lock","version":"3.2.0"}}}')
        $proc.StandardInput.WriteLine('{"jsonrpc":"2.0","method":"notifications/initialized"}')
        $proc.StandardInput.WriteLine('{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}')
        $proc.StandardInput.Flush()
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $stdoutLines = New-Object System.Collections.Generic.List[string]
        $gotTools = $false
        $lineTask = $proc.StandardOutput.ReadLineAsync()
        while (-not $gotTools -and $sw.ElapsedMilliseconds -lt $TimeoutMs) {
            $rem = [int][Math]::Max(50, [Math]::Min(250, ($TimeoutMs - $sw.ElapsedMilliseconds)))
            if ($lineTask.Wait($rem)) {
                $ln = $lineTask.Result
                if ($null -eq $ln) { break }
                [void]$stdoutLines.Add($ln)
                $lt = $ln.Trim()
                if ($lt.StartsWith('{') -and $lt -match '"id"\s*:\s*2\b') {
                    $gotTools = $true
                    break
                }
                $lineTask = $proc.StandardOutput.ReadLineAsync()
            }
        }
        try { $proc.StandardInput.Close() } catch {}
        if (-not $gotTools -and $sw.ElapsedMilliseconds -ge $TimeoutMs) {
            $result.Status = 'timeout'
        }
        if (-not $proc.WaitForExit(1500)) {
            try { $proc.Kill() } catch {}
            [void]$proc.WaitForExit(2000)
        }
        $stdout = ($stdoutLines -join "`n")
        $stderr = ''
        try { if ($errTask.Wait(1000)) { $stderr = [string]$errTask.Result } } catch { $stderr = '' }

        $toolsResp = $null; $rpcErr = ''
        foreach ($line in ($stdout -split "`r?`n")) {
            $t = $line.Trim()
            if (-not $t.StartsWith('{')) { continue }
            $msg = $null
            try { $msg = $t | ConvertFrom-Json } catch { continue }
            if ($null -eq $msg) { continue }
            $msgId = Get-Prop $msg 'id'
            $msgErr = Get-Prop $msg 'error'
            if ($null -ne $msgErr -and $null -ne $msgId) { $rpcErr = [string](Get-Prop $msgErr 'message') }
            $idNum = -1
            try { if ($null -ne $msgId) { $idNum = [int]$msgId } } catch { $idNum = -1 }
            if ($idNum -eq 2) {
                $res = Get-Prop $msg 'result'
                if ($null -ne $res) {
                    $tl = Get-Prop $res 'tools'
                    if ($null -ne $tl) { $toolsResp = $tl }
                }
            }
        }
        if ($null -ne $toolsResp) {
            $result.Status = 'ok'
            $result.Tools = @($toolsResp)
        } else {
            if ($result.Status -ne 'timeout') { $result.Status = 'error' }
            $e = $rpcErr
            if (-not $e -and $stderr) { $e = [string](($stderr.Trim() -split "`r?`n") | Select-Object -Last 1) }
            if (-not $e) { $e = 'tools/list yaniti alinamadi' }
            $result.Error = Truncate-ForLog $e
        }
    } catch {
        $result.Status = 'error'
        $result.Error = Truncate-ForLog ([string]$_.Exception.Message)
    } finally {
        if ($null -ne $proc) {
            try { if (-not $proc.HasExited) { $proc.Kill() } } catch {}
            try { $proc.Dispose() } catch {}
        }
    }
    return $result
}

# v3.1: Streamable HTTP MCP (2025-11-25) sondasi (loopback 127.0.0.1/localhost otomatik; uzak URL yalniz -ProbeRemote).
function Invoke-McpHttpProbe {
    param([string]$Url, $HeadersObj, [int]$TimeoutMs)
    $result = [pscustomobject]@{ Status = 'error'; Error = ''; Tools = @() }
    try {
        $reqHeaders = @{
            'Accept' = 'application/json'
            'MCP-Protocol-Version' = '2025-11-25'
        }
        $localToken = $env:AJAN_AGENT_TOKEN
        if (-not $localToken) { $localToken = $env:AJAN_CONTROL_TOKEN }
        if (-not $localToken -and ($Url -match '^https?://(127\.0\.0\.1|localhost)(:|/)')) {
            $ssPath = Join-Path $PSScriptRoot 'secret-store.ps1'
            if (Test-Path -LiteralPath $ssPath) {
                try {
                    . $ssPath
                    $rootName = if ($env:AJAN_AGENT_ROOT_NAME) { $env:AJAN_AGENT_ROOT_NAME } else { 'AjanInfra' }
                    $secDir = Join-Path (Join-Path $env:LOCALAPPDATA $rootName) 'secrets'
                    foreach ($fName in @('agent-token.txt', 'control-token.txt')) {
                        $fp = Join-Path $secDir $fName
                        if (Test-Path -LiteralPath $fp) {
                            $tVal = Get-SecretFile -Path $fp -Quiet
                            if ($tVal) { $localToken = $tVal; break }
                        }
                    }
                } catch {}
            }
        }
        if ($null -ne $HeadersObj) {
            foreach ($p in @($HeadersObj.PSObject.Properties)) {
                $k = [string]$p.Name
                $v = [string]$p.Value
                if ($v -cmatch '\{env:([A-Za-z0-9_]+)\}') {
                    $evName = $Matches[1]
                    $evVal = [Environment]::GetEnvironmentVariable($evName)
                    if (-not $evVal -and $localToken -and ($evName -cmatch 'TOKEN')) { $evVal = $localToken }
                    if ($evVal) { $v = $v -creplace '\{env:[A-Za-z0-9_]+\}', $evVal }
                }
                if ($v -and ($v -notmatch '\{env:')) { $reqHeaders[$k] = $v }
            }
        }
        if (-not $reqHeaders.ContainsKey('Authorization') -and $localToken) {
            $reqHeaders['Authorization'] = ('Bearer ' + $localToken)
        }
        $timeoutSec = [Math]::Max(2, [int][Math]::Ceiling($TimeoutMs / 1000.0))
        $batchBody = '[{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"ajan-tools-lock","version":"3.2.0"}}},{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}]'
        $resp = Invoke-WebRequest -Uri $Url -Method Post -Headers $reqHeaders -ContentType 'application/json' -Body $batchBody -UseBasicParsing -TimeoutSec $timeoutSec -ErrorAction Stop
        $parsed = $resp.Content | ConvertFrom-Json
        $items = @($parsed)
        $toolsResp = $null
        foreach ($msg in $items) {
            $mid = Get-Prop $msg 'id'
            if ($null -ne $mid -and [int]$mid -eq 2) {
                $r = Get-Prop $msg 'result'
                if ($null -ne $r) { $toolsResp = Get-Prop $r 'tools' }
            }
        }
        if ($null -ne $toolsResp) {
            $result.Status = 'ok'
            $result.Tools = @($toolsResp)
        } else {
            $result.Status = 'error'
            $result.Error = 'HTTP tools/list yaniti alinamadi'
        }
    } catch {
        $result.Status = 'error'
        $result.Error = Truncate-ForLog ([string]$_.Exception.Message)
    }
    return $result
}

function Get-McpServers {
    param($Cfg)
    $out = @()
    if ($null -eq $Cfg) { return $out }
    $mcp = Get-Prop $Cfg 'mcp'
    if ($null -eq $mcp) { return $out }
    $map = Get-Prop $mcp 'servers'
    $direct = $false
    if ($null -eq $map) { $map = $mcp; $direct = $true }
    if ($null -eq $map) { return $out }
    foreach ($p in @($map.PSObject.Properties)) {
        if ($direct -and $p.Name -eq 'servers') { continue }
        $v = $p.Value
        # Sunucu tanimi bir nesne olmali; duz degerler (string/sayi) sunucu sayilmaz.
        if ($null -eq $v -or $v -is [string] -or $v -is [bool] -or $v -is [int] -or $v -is [long] -or $v -is [double]) { continue }
        $out += [pscustomobject]@{ Name = [string]$p.Name; Value = $v }
    }
    return $out
}

function Get-ServerEntry {
    param([string]$Name, $Srv, [int]$TimeoutMs)
    # Hassas alanlar: degerler asla alinmaz; yalniz anahtar adlari + var/yok.
    $headers = Get-Prop $Srv 'headers'
    $headerNames = Get-ObjectKeysSorted $headers
    $envObj = Get-Prop $Srv 'environment'
    if ($null -eq $envObj) { $envObj = Get-Prop $Srv 'env' }
    $envKeys = Get-ObjectKeysSorted $envObj
    $hasApiKey = $false
    foreach ($kn in @('apiKey', 'api_key', 'apikey', 'token', 'authorization', 'auth', 'password', 'secret')) {
        if (Test-Prop $Srv $kn) { $hasApiKey = $true }
    }
    $invIc = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase -bor [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    foreach ($hn in @($headerNames)) {
        if ([regex]::IsMatch($hn, 'authorization|api[-_]?key|token', $invIc)) { $hasApiKey = $true }
    }
    $enabled = $true
    $en = Get-Prop $Srv 'enabled'
    if ($null -ne $en) { $enabled = [bool]$en }

    $entry = [ordered]@{}
    $entry['name'] = $Name
    $url = Get-Prop $Srv 'url'
    $cmdRaw = Get-Prop $Srv 'command'
    $probeStatus = ''
    $probeError = ''

    if ($null -ne $url -and [string]$url -ne '') {
        $entry['type'] = 'remote'
        $entry['enabled'] = $enabled
        $entry['url'] = Redact-Url ([string]$url)
        $isLoopbackUrl = ([string]$url -match '^https?://(127\.0\.0\.1|localhost)(:|/)')
        if (-not $enabled) {
            $probeStatus = 'skipped_disabled'
        } elseif ($isLoopbackUrl -or $ProbeRemote) {
            $probe = Invoke-McpHttpProbe -Url ([string]$url) -HeadersObj $headers -TimeoutMs $TimeoutMs
            $probeStatus = [string]$probe.Status
            $probeError = [string]$probe.Error
            if ($probeStatus -eq 'ok') {
                $toolsSorted = @($probe.Tools | Where-Object { [string](Get-Prop $_ 'name') } | Sort-Object { [string](Get-Prop $_ 'name') })
                $entry['tools'] = @($toolsSorted | ForEach-Object { [string](Get-Prop $_ 'name') })
                $entry['toolsHash'] = Get-ToolsHash $toolsSorted
            }
        } else {
            $probeStatus = 'skipped_remote'
        }
    } elseif ($null -ne $cmdRaw) {
        $cmd = @()
        if ($cmdRaw -is [string]) { $cmd = @([string]$cmdRaw) }
        else { $cmd = @($cmdRaw | ForEach-Object { [string]$_ }) }
        $entry['type'] = 'local'
        $entry['enabled'] = $enabled
        if ($cmd.Count -eq 0) {
            $entry['command'] = @()
            $probeStatus = 'no_command'
        } else {
            $entry['command'] = Redact-CommandArgs $cmd
            if (-not $enabled) {
                $probeStatus = 'skipped_disabled'
            } else {
                $exePath = Resolve-Executable $cmd[0]
                if (-not $exePath) {
                    $probeStatus = 'not_found'
                    $probeError = Truncate-ForLog ('calistirilabilir bulunamadi: ' + $cmd[0])
                } else {
                    $rest = @()
                    if ($cmd.Count -gt 1) { $rest = @($cmd[1..($cmd.Count - 1)]) }
                    $probe = Invoke-McpProbe -ExePath $exePath -ArgsList $rest -EnvObj $envObj -TimeoutMs $TimeoutMs
                    $probeStatus = [string]$probe.Status
                    $probeError = [string]$probe.Error
                    if ($probeStatus -eq 'ok') {
                        $toolsSorted = @($probe.Tools | Where-Object { [string](Get-Prop $_ 'name') } | Sort-Object { [string](Get-Prop $_ 'name') })
                        $entry['tools'] = @($toolsSorted | ForEach-Object { [string](Get-Prop $_ 'name') })
                        $entry['toolsHash'] = Get-ToolsHash $toolsSorted
                    }
                }
            }
        }
    } else {
        $entry['type'] = 'unknown'
        $entry['enabled'] = $enabled
        $probeStatus = 'no_command'
    }

    if (-not $entry.Contains('tools')) { $entry['tools'] = @() }
    if (-not $entry.Contains('toolsHash')) { $entry['toolsHash'] = $null }
    $entry['envKeys'] = @($envKeys)
    $entry['headerNames'] = @($headerNames)
    $entry['hasHeaders'] = ($headerNames.Count -gt 0)
    $entry['hasApiKey'] = [bool]$hasApiKey
    $entry['probeStatus'] = $probeStatus
    if ($probeError) { $entry['probeError'] = $probeError }
    return $entry
}

function Get-CurrentServers {
    param([string]$CfgPath, [int]$TimeoutMs)
    $raw = Get-Content -LiteralPath $CfgPath -Raw -Encoding UTF8
    $clean = ConvertFrom-JsoncText $raw
    $cfg = $null
    try { $cfg = $clean | ConvertFrom-Json }
    catch { throw ("config parse edilemedi ({0}): {1}" -f (Split-Path -Leaf $CfgPath), $_.Exception.Message) }
    $list = New-Object System.Collections.ArrayList
    foreach ($s in @(Get-McpServers $cfg)) {
        $e = Get-ServerEntry -Name $s.Name -Srv $s.Value -TimeoutMs $TimeoutMs
        [void]$list.Add($e)
    }
    # Virgullu donus: tek sunuculu listede PS'un pipeline ile diziyi acmasini onler.
    return ,$list
}

function Get-EntryConnection {
    param($Entry)
    if ($null -eq $Entry) { return '' }
    $cmd = Get-Prop $Entry 'command'
    if ($null -ne $cmd) {
        if ($cmd -is [string]) { return ('command:' + $cmd) }
        return ('command:' + (@($cmd) -join ' '))
    }
    $url = Get-Prop $Entry 'url'
    if ($null -ne $url) { return ('url:' + [string]$url) }
    return 'type:' + [string](Get-Prop $Entry 'type')
}

try {
    $cfgPath = Resolve-ConfigPath $ConfigPath
    $cfgExists = Test-Path -LiteralPath $cfgPath

    if ($Generate) {
        if (-not $cfgExists) {
            Write-Host ("[FAIL] opencode config bulunamadi: {0} (once opencode kurulumunu/apply adimini calistir)" -f $cfgPath) -ForegroundColor Red
            exit 1
        }
        Write-Host ("=== TOOLS-LOCK URET (W4) - kaynak: {0} ===" -f $cfgPath) -ForegroundColor Cyan
        $servers = Get-CurrentServers -CfgPath $cfgPath -TimeoutMs ($TimeoutSec * 1000)
        foreach ($e in $servers) {
            $nm = [string]$e['name']; $tp = [string]$e['type']; $ps = [string]$e['probeStatus']
            if ($ps -eq 'ok') {
                Write-Host ("[OK] {0} ({1}): {2} arac, hash {3}" -f $nm, $tp, @($e['tools']).Count, ([string]$e['toolsHash']).Substring(0, [Math]::Min(12, ([string]$e['toolsHash']).Length)))
            } else {
                $pe = [string]$e['probeError']
                Write-Host ("[WARN] {0} ({1}): sondalanamadi ({2}){3} - lock bos arac listesiyle yazildi" -f $nm, $tp, $ps, $(if ($pe) { ': ' + $pe } else { '' })) -ForegroundColor Yellow
            }
        }
        if ($servers.Count -eq 0) {
            Write-Host '[WARN] config icinde mcp.servers yok; lock bos sunucu listesiyle yazildi' -ForegroundColor Yellow
        }
        $lockOrdered = [ordered]@{}
        $lockOrdered['schemaVersion'] = 1
        $lockOrdered['generatedAt'] = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
        $lockOrdered['sourceConfig'] = Split-Path -Leaf $cfgPath
        $lockOrdered['servers'] = $servers
        $json = $lockOrdered | ConvertTo-Json -Depth 20
        $lockDir = Split-Path -Parent $LockPath
        if ($lockDir -and -not (Test-Path -LiteralPath $lockDir)) { New-Item -ItemType Directory -Force -Path $lockDir | Out-Null }
        $tmpPath = $LockPath + '.tmp'
        [System.IO.File]::WriteAllText($tmpPath, $json + "`n", (New-Object System.Text.UTF8Encoding($false)))
        Move-Item -LiteralPath $tmpPath -Destination $LockPath -Force
        Write-Host ("[OK] tools-lock yazildi: {0} ({1} sunucu)" -f $LockPath, $servers.Count) -ForegroundColor Green
        exit 0
    }

    if ($Check) {
        if (-not $cfgExists) {
            Write-Host ("[FAIL] opencode config bulunamadi: {0} (lock karsilastirilamaz)" -f $cfgPath) -ForegroundColor Red
            exit 1
        }
        if (-not (Test-Path -LiteralPath $LockPath)) {
            Write-Host ("[FAIL] tools-lock.json yok: {0} (once tools-lock.ps1 -Generate kos)" -f $LockPath) -ForegroundColor Red
            exit 1
        }
        Write-Host ("=== TOOLS-LOCK KONTROL (W4) - kaynak: {0} ===" -f $cfgPath) -ForegroundColor Cyan
        $lock = Get-Content -LiteralPath $LockPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $lockServers = @()
        $ls = Get-Prop $lock 'servers'
        if ($null -ne $ls) { $lockServers = @($ls) }
        $lockMap = @{}
        foreach ($le in $lockServers) { $lockMap[[string](Get-Prop $le 'name')] = $le }

        $current = Get-CurrentServers -CfgPath $cfgPath -TimeoutMs ($TimeoutSec * 1000)
        $curMap = @{}
        $diffs = @()
        foreach ($ce in $current) {
            $nm = [string]$ce['name']
            $curMap[$nm] = $ce
            if (-not $lockMap.ContainsKey($nm)) {
                $diffs += ("sunucu lock'ta yok (configde yeni): " + $nm)
                continue
            }
            $le = $lockMap[$nm]
            $lockConn = Get-EntryConnection $le
            $curConn = Get-EntryConnection $ce
            if ($lockConn -ne $curConn) {
                $diffs += ("baglanti degisti: {0} (lock: {1} | config: {2})" -f $nm, $lockConn, $curConn)
            }
            $lockTools = @()
            $lt = Get-Prop $le 'tools'
            if ($null -ne $lt) { $lockTools = @($lt | ForEach-Object { [string]$_ }) }
            $curTools = @($ce['tools'] | ForEach-Object { [string]$_ })
            $added = @($curTools | Where-Object { $lockTools -notcontains $_ })
            $removed = @($lockTools | Where-Object { $curTools -notcontains $_ })
            if ($added.Count -gt 0) { $diffs += ("yeni arac eklendi: {0} ({1})" -f $nm, ($added -join ', ')) }
            if ($removed.Count -gt 0) { $diffs += ("arac silindi: {0} ({1})" -f $nm, ($removed -join ', ')) }
            $lockHash = [string](Get-Prop $le 'toolsHash')
            $curHash = [string]$ce['toolsHash']
            if ($lockHash -and $curHash -and $lockHash -ne $curHash) {
                $diffs += ("toolsHash degisti (tanim degisimi/rug-pull suphesi): {0}" -f $nm)
            }
            if ($lockHash -and ([string]$ce['probeStatus']) -ne 'ok') {
                $diffs += ("sondalanamadi, lock ile tam karsilastirilamadi: {0} ({1})" -f $nm, [string]$ce['probeStatus'])
            }
        }
        foreach ($le in $lockServers) {
            $nm = [string](Get-Prop $le 'name')
            if (-not $curMap.ContainsKey($nm)) { $diffs += ("sunucu configde yok (lockta kaldi): " + $nm) }
        }
        if ($diffs.Count -gt 0) {
            foreach ($d in $diffs) { Write-Host ("[FAIL] " + $d) -ForegroundColor Red }
            Write-Host ("[FAIL] tools-lock Check: {0} fark bulundu - nedenini dogrula, bilincli ise tools-lock.ps1 -Generate kos" -f $diffs.Count) -ForegroundColor Red
            exit 1
        }
        Write-Host ("[OK] tools-lock Check: fark yok ({0} sunucu)" -f $current.Count) -ForegroundColor Green
        exit 0
    }
} catch {
    Write-Host ("[FAIL] tools-lock hatasi: " + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
