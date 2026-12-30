param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$env:PYTHONIOENCODING = 'utf-8'
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = (Join-Path $root 'src')
$env:HAJJBOT_ROOT = $root

# Hizli yerel Panel API yolu (ham TcpClient: WinHTTP/HttpWebRequest yukleme maliyeti yok).
# Cift-calisma korumasi (v2.12):
#   - Yalniz istek GONDERILMEDEN onceki baglanti hatasinda, baska kok yanitinda veya HTTP 501 (X-HajjBot-Fallback: 1)
#     durumunda Python CLI'ye dusulur.
#   - Mutating (durum degistiren) komutlarda istek gonderildikten sonra timeout/kopma olursa kor retry YAPILMAZ;
#     {"ok":false,"uncertain":true,...} JSON ciktisi ile exit 3 donulur!
# Devre disi birakmak icin: $env:HAJJBOT_FAST_API = '0'
$fastCmds = @(
  'status', 'tick', 'next', 'claim', 'release', 'defer',
  'watchdog', 'check-codes', 'agent', 'agents',
  'pause', 'resume', 'stop', 'clear-stop', 'comptia', 'channels',
  'automations', 'archive-invalid', 'loop', 'usage', 'sanitize-logs',
  'tab-lease', 'bus', 'fleet', 'identities', 'efficiency', 'sessions',
  'screenshot', 'db-hygiene', 'browse-health', 'mcp-health', 'topics',
  'zero-llm', 'token-economy', 'outcome-model', 'fix-langs', 'layout',
  'control-plane'
)

function Test-IsReadOnlyCli([string[]]$argv) {
  if (-not $argv -or $argv.Count -eq 0) { return $true }
  $c0 = $argv[0].ToLowerInvariant()
  $c1 = if ($argv.Count -ge 2) { $argv[1].ToLowerInvariant() } else { '' }
  if ($c0 -in @('status', 'tick', 'next', 'check-codes', 'agents', 'fleet')) { return $true }
  if ($c0 -eq 'watchdog') { return -not (($argv -contains '--heal') -or ($argv -contains '--rearm')) }
  if ($c0 -eq 'channels') { return ($c1 -eq '' -or $c1 -eq 'list') }
  if ($c0 -eq 'automations') { return ($c1 -eq '' -or $c1 -in @('spec', 'verify')) }
  if ($c0 -eq 'agent') { return ($c1 -in @('list', 'status', 'work-check')) }
  if ($c0 -eq 'loop') { return ($c1 -eq '' -or $c1 -eq 'list') }
  if ($c0 -eq 'tab-lease') { return ($c1 -in @('', 'status', 'cadence-audit', 'wait-budget')) }
  if ($c0 -eq 'bus') { return ($c1 -in @('', 'tail', 'inbox', 'verify', 'migration-status', 'sig-audit')) }
  if ($c0 -eq 'identities') { return ($c1 -in @('', 'list', 'verify-unique', 'contracts', 'pins', 'check-perm')) }
  if ($c0 -eq 'screenshot') { return $true }
  if ($c0 -eq 'mcp-health') { return $true }
  if ($c0 -eq 'token-economy') { return $true }
  if ($c0 -eq 'zero-llm') { return -not ($argv -contains '--execute') }
  if ($c0 -eq 'outcome-model') { return -not ($argv -contains '--train') }
  if ($c0 -eq 'db-hygiene') { return -not ($argv -contains '--prune-apply') }
  if ($c0 -eq 'browse-health') { return -not (($argv -contains '--heal') -or ($argv -contains '--force') -or ($argv -contains '--apply-settings')) }
  if ($c0 -eq 'layout') { return ($c1 -in @('', 'list', 'audit', 'profiles', 'policy')) }
  if ($c0 -eq 'efficiency') { return ($c1 -in @('', 'metrics', 'sources', 'join-gate', 'gate-check', 'backpressure', 'diversity', 'quality', 'cadence', 'validate-capacity')) }
  if ($c0 -eq 'topics') { return ($c1 -in @('', 'list', 'active', 'classify', 'recipes', 'prompt', 'benchmark')) }
  if ($c0 -eq 'sessions') { return ($c1 -eq 'audit' -or ($c1 -in @('cleanup', 'prune-children') -and (-not ($argv -contains '--apply')))) }
  if ($c0 -eq 'usage') { return -not (($argv -contains '--update-state') -or ($argv -contains '--queue')) }
  if ($c0 -eq 'sanitize-logs') { return -not ($argv -contains '--apply') }
  if ($c0 -eq 'fix-langs') { return -not ($argv -contains '--apply') }
  if ($c0 -eq 'archive-invalid') { return -not ($argv -contains '--apply') }
  if ($c0 -eq 'comptia') { return ($c1 -in @('status', 'peek', 'state', 'integrity', 'channel-discipline')) }
  if ($c0 -eq 'control-plane') { return ($c1 -in @('', 'status', 'audit', 'surfaces', 'observe', 'stop-momentum', 'verify-guard')) }
  return $false
}

function ConvertTo-JsonStr([string]$s) {
  if ($null -eq $s) { return '""' }
  $e = $s.Replace('\', '\\').Replace('"', '\"').Replace("`r", '\r').Replace("`n", '\n').Replace("`t", '\t')
  return '"' + $e + '"'
}

if ($env:HAJJBOT_FAST_API -ne '0' -and $Rest -and $Rest.Count -ge 1) {
  $cmd0 = $Rest[0]
  $hasHelp = ($Rest -contains '-h') -or ($Rest -contains '--help')
  $panelHost = '127.0.0.1'
  $panelPort = 8765
  $panelAlive = $false
  if ($env:HAJJBOT_WEB_URL) {
    try {
      $u = [System.Uri]$env:HAJJBOT_WEB_URL
      $panelHost = $u.Host
      $panelPort = $u.Port
      $panelAlive = $true
    } catch { $panelAlive = $false }
  } else {
    $pidFile = Join-Path $root 'logs\web.pid'
    if ([System.IO.File]::Exists($pidFile)) {
      try {
        $wpid = [int]([System.IO.File]::ReadAllText($pidFile).Trim())
        $null = [System.Diagnostics.Process]::GetProcessById($wpid)
        $panelAlive = $true
      } catch { $panelAlive = $false }
    }
  }

  if ($panelAlive -and (-not $hasHelp) -and ($fastCmds -contains $cmd0)) {
    $isMutating = -not (Test-IsReadOnlyCli $Rest)
    $idemKey = [Guid]::NewGuid().ToString('N')
    $tok = $env:HAJJBOT_WEB_TOKEN
    if (-not $tok) {
      $tokFile = Join-Path $root 'data\web.token'
      if ([System.IO.File]::Exists($tokFile)) {
        try { $tok = [System.IO.File]::ReadAllText($tokFile).Trim() } catch { $tok = '' }
      }
    }

    $tcp = $null
    $requestSent = $false
    $statusCode = 0
    $srvRoot = ''
    $hasFallbackHdr = $false
    $respBody = ''
    $rpcErr = ''
    try {
      $jParts = New-Object System.Collections.Generic.List[string]
      foreach ($arg in $Rest) { $jParts.Add((ConvertTo-JsonStr ([string]$arg))) }
      $payload = '{"args":[' + ([string]::Join(',', $jParts)) + ']}'
      $bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($payload)
      $tokHdr = if ($tok) { "X-HajjBot-Token: $tok`r`n" } else { '' }
      # Round-16 S7: Cagiran kontrol duzlemini (ANTIGRAVITY_* her zaman OPENCODE_CLIENT'i ezer!) + PID'i sunucuya ilet
      $callerPlane = ''
      if ($env:HAJJBOT_CALLER_PLANE) {
        $callerPlane = $env:HAJJBOT_CALLER_PLANE.Trim().ToLowerInvariant()
      } elseif ($env:ANTIGRAVITY_AGENT -or $env:ANTIGRAVITY_CONVERSATION_ID -or $env:ANTIGRAVITY_LS_ADDRESS -or $env:AGY_REQUIRE_AUTHENTICATED_UI_BOOTSTRAP) {
        $callerPlane = 'antigravity'
      }
      $planeHdr = if ($callerPlane) { "X-HajjBot-Caller-Plane: $callerPlane`r`n" } else { '' }
      $pidHdr = "X-HajjBot-Caller-Pid: $PID`r`n"
      $reqText = "POST /api/cli HTTP/1.1`r`nHost: ${panelHost}:${panelPort}`r`nContent-Type: application/json; charset=utf-8`r`nIdempotency-Key: ${idemKey}`r`n${tokHdr}${planeHdr}${pidHdr}Content-Length: $($bodyBytes.Length)`r`nConnection: close`r`n`r`n"
      $hdrBytes = [System.Text.Encoding]::ASCII.GetBytes($reqText)

      $tcp = New-Object System.Net.Sockets.TcpClient
      $ar = $tcp.BeginConnect($panelHost, $panelPort, $null, $null)
      if (-not $ar.AsyncWaitHandle.WaitOne(800, $false)) { throw 'connect_timeout' }
      $tcp.EndConnect($ar)
      $tcp.ReceiveTimeout = 8000
      $tcp.SendTimeout = 2000
      $stream = $tcp.GetStream()
      $requestSent = $true
      $stream.Write($hdrBytes, 0, $hdrBytes.Length)
      $stream.Write($bodyBytes, 0, $bodyBytes.Length)
      $stream.Flush()
      $sr = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
      $raw = $sr.ReadToEnd()
      $sr.Dispose()
      $sep = $raw.IndexOf("`r`n`r`n")
      if ($sep -gt 0) {
        $hdrBlock = $raw.Substring(0, $sep)
        $respBody = $raw.Substring($sep + 4)
        $hdrLines = $hdrBlock -split "`r`n"
        if ($hdrLines.Count -gt 0 -and $hdrLines[0] -match '^HTTP/1\.[01]\s+(\d{3})\b') {
          $statusCode = [int]$Matches[1]
        }
        foreach ($hl in $hdrLines) {
          if ($hl -match '^(?i)X-HajjBot-Root:\s*(.+)$') { $srvRoot = $Matches[1].Trim() }
          if ($hl -match '^(?i)X-HajjBot-Fallback:\s*1\b') { $hasFallbackHdr = $true }
        }
      }
    } catch {
      $rpcErr = $_.Exception.Message
    } finally {
      if ($tcp) { try { $tcp.Close() } catch {} }
    }

    $normSrv = $srvRoot.TrimEnd('\', '/').ToLowerInvariant()
    $normLocal = $root.TrimEnd('\', '/').ToLowerInvariant()

    if ($statusCode -eq 200 -and $normSrv -eq $normLocal) {
      Write-Output $respBody
      exit 0
    }

    # Round-16: Sunucu EXECUTION_PLANE_VIOLATION (HTTP 403) donduyse ASLA Python CLI'ye dusme -> exit 42!
    if ($statusCode -eq 403 -and $respBody -like '*EXECUTION_PLANE_VIOLATION*') {
      Write-Output $respBody
      exit 42
    }

    # Guvenli fallback kosullari (sunucu komutu YEREL DB'de calistirmadi):
    # 1) Istek hic gonderilemedi (connect timeout/refused)
    # 2) Sunucu acikca 501 + X-HajjBot-Fallback: 1 dondu (execute_fast desteklemiyor)
    # 3) Panel baska kok dizinde calisiyor (yerel DB'ye dokunmadi)
    # 4) Sunucu 401/403/503 ile istek oncesi reddetti (hic yan etki yok)
    $safeFallback = (-not $requestSent) -or
      ($statusCode -eq 501 -and $hasFallbackHdr) -or
      ($normSrv -ne '' -and $normSrv -ne $normLocal) -or
      ($statusCode -in @(401, 403, 503)) -or
      (-not $isMutating)

    if (-not $safeFallback) {
      # Mutating komut gonderildi ama yanit belirsiz (timeout / kopma / 500): cift calismayi onle!
      $argJson = '[' + ([string]::Join(',', ($Rest | ForEach-Object { ConvertTo-JsonStr ([string]$_) }))) + ']'
      $errJson = '{"ok":false,"uncertain":true,"reason":"panel_rpc_uncertain_after_send","status_code":' + $statusCode + ',"idempotency_key":' + (ConvertTo-JsonStr $idemKey) + ',"error":' + (ConvertTo-JsonStr $rpcErr) + ',"args":' + $argJson + '}'
      Write-Output $errJson
      exit 3
    }
  }
}

$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path -LiteralPath $py)) { $py = 'python' }
& $py -X utf8 -m hajjbot @Rest
exit $LASTEXITCODE
