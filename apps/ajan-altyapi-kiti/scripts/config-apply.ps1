param([switch]$Unattended)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'config'
$failed = $false
try {
    $s = Get-Settings
    Write-Host ("=== OPENCODE YAPILANDIRMASI (profil: {0} / {1}) ===" -f $s.profile, $s.machine.label) -ForegroundColor Cyan
    $src = Join-Path $kit ("rendered\{0}\opencode" -f $s.profile)
    if (-not (Test-Path -LiteralPath $src)) { throw ("Render edilmis yapilandirma yok: " + $src) }
    $dst = Join-Path $env:USERPROFILE '.config\opencode'
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'

    # v3.2: Yedekler .config\opencode icine degil %LOCALAPPDATA%\<agentRootName>\backups\opencode-<stamp> altina alinir.
    $agentRoot = Get-AgentRoot $s
    $backupDir = Join-Path $agentRoot ("backups\opencode-" + $stamp)
    $backedUp = 0

    # Eski surumlerden .config\opencode icinde kalmis *.bak-* dosyalarini ve eski tek-dosya guardian.mjs'yi yedek klasorune tasi.
    $legacyBaks = @(Get-ChildItem -LiteralPath $dst -Recurse -File -Filter '*.bak-*' -ErrorAction SilentlyContinue)
    foreach ($lb in $legacyBaks) {
        $relBak = $lb.FullName.Substring($dst.Length).TrimStart('\')
        $bakDst = Join-Path $backupDir (Join-Path 'legacy-baks' $relBak)
        $bp = Split-Path -Parent $bakDst
        if ($bp) { New-Item -ItemType Directory -Force -Path $bp | Out-Null }
        Move-Item -LiteralPath $lb.FullName -Destination $bakDst -Force
        $backedUp++
    }
    $legacyGuardFile = Join-Path $dst 'plugins\ajan-guardian.mjs'
    if (Test-Path -LiteralPath $legacyGuardFile -PathType Leaf) {
        $bakG = Join-Path $backupDir 'legacy-baks\plugins\ajan-guardian.mjs'
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $bakG) | Out-Null
        Move-Item -LiteralPath $legacyGuardFile -Destination $bakG -Force
        $backedUp++
    }

    $existingJson = Join-Path $dst 'opencode.json'
    if (Test-Path -LiteralPath $existingJson) {
        New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
        Copy-Item -LiteralPath $existingJson -Destination (Join-Path $backupDir 'opencode.json') -Force
        $backedUp++
        Write-Host ("[NOT] Mevcut opencode.json yedeklendi: " + (Join-Path $backupDir 'opencode.json')) -ForegroundColor DarkGray
    }

    $files = @(Get-ChildItem -LiteralPath $src -Recurse -File -ErrorAction Stop)
    foreach ($f in $files) {
        $rel = $f.FullName.Substring($src.Length).TrimStart('\')
        $target = Join-Path $dst $rel
        $parent = Split-Path -Parent $target
        if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        if (Test-Path -LiteralPath $target) {
            $bakTarget = Join-Path $backupDir $rel
            $bakParent = Split-Path -Parent $bakTarget
            if ($bakParent) { New-Item -ItemType Directory -Force -Path $bakParent | Out-Null }
            Copy-Item -LiteralPath $target -Destination $bakTarget -Force
            $backedUp++
        }
        Copy-Item -LiteralPath $f.FullName -Destination $target -Force
        Write-Host ("[OK] " + $rel)
    }
    Write-Host ("Toplam {0} dosya kopyalandi: {1}" -f $files.Count, $dst)
    # v3.2: OpenCode Desktop eski PATH ile acilsa bile windows (uvx) ve ajan (mcp-server.mjs) MCP sunucularinin
    # kesin baglanmasi icin hedef opencode.jsonc icinde makineye ozel mutlak ikili yollarini cozumle.
    $liveCfg = Join-Path $dst 'opencode.jsonc'
    if (Test-Path -LiteralPath $liveCfg) {
        try {
            Refresh-Path
            $cfgText = Get-Content -LiteralPath $liveCfg -Raw -Encoding UTF8
            $patched = $false
            # 1) uvx.exe mutlak yolu
            $uvxPath = $null
            $uvxCmd = Get-Command uvx -ErrorAction SilentlyContinue
            if ($uvxCmd -and $uvxCmd.Source) { $uvxPath = $uvxCmd.Source }
            if (-not $uvxPath) {
                $localUvx = Join-Path $env:USERPROFILE '.local\bin\uvx.exe'
                if (Test-Path -LiteralPath $localUvx) { $uvxPath = $localUvx }
            }
            if (-not $uvxPath) {
                $wgUvx = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages') -Filter 'uvx.exe' -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($wgUvx) { $uvxPath = $wgUvx.FullName }
            }
            if ($uvxPath -and (Test-Path -LiteralPath $uvxPath)) {
                $uvxJson = ($uvxPath -replace '\\', '\\')
                $nextText = $cfgText -creplace '"command": \[\s*"uvx",', ('"command": [' + "`n          " + '"' + $uvxJson + '",')
                if ($nextText -ne $cfgText) { $cfgText = $nextText; $patched = $true; Write-Host ("[OK] opencode.jsonc uvx mutlak yolu islendi: " + $uvxPath) -ForegroundColor DarkGray }
            }
            # 2) ajan MCP -> dogrudan node.exe + control-plane\lib\mcp-server.mjs (cmd.exe ve PATH bagimsiz)
            $nodeBin = Find-Node
            $mcpEntry = Join-Path $agentRoot 'control-plane\lib\mcp-server.mjs'
            if ($nodeBin -and (Test-Path -LiteralPath $mcpEntry)) {
                $nodeJson = ($nodeBin -replace '\\', '\\')
                $mcpJson = ($mcpEntry -replace '\\', '\\')
                $nextText = $cfgText -creplace '"command": \[\s*"ajan-mcp"\s*\]', ('"command": [' + "`n          " + '"' + $nodeJson + '",' + "`n          " + '"' + $mcpJson + '"' + "`n        ]")
                if ($nextText -ne $cfgText) { $cfgText = $nextText; $patched = $true; Write-Host ("[OK] opencode.jsonc ajan MCP mutlak yolu islendi: node + mcp-server.mjs") -ForegroundColor DarkGray }
            }
            # 3) OpenCode v2.6.6+ & windows-mcp@0.9.1 (2026-07-28 protokolu) el sikisma uyumu
            if ($cfgText -cmatch '"windows":\s*\{\s*"type":\s*"local",\s*"command":' -and $cfgText -cnotmatch '"windows":\s*\{\s*"type":\s*"local",\s*"protocol":') {
                $nextText = $cfgText -creplace '("windows":\s*\{\s*"type":\s*"local",)', ('$1' + "`n        " + '"protocol": "2026-07-28",')
                if ($nextText -ne $cfgText) { $cfgText = $nextText; $patched = $true; Write-Host "[OK] opencode.jsonc windows MCP protocol=2026-07-28 islendi" -ForegroundColor DarkGray }
            }
            if ($patched) {
                $encNoBom = New-Object System.Text.UTF8Encoding($false)
                [System.IO.File]::WriteAllText($liveCfg, $cfgText, $encNoBom)
            }
        } catch {
            Write-Host ("[UYARI] opencode.jsonc mutlak yol cozumu atlandi: " + $_.Exception.Message) -ForegroundColor Yellow
        }
    }
    if ($backedUp -gt 0) {
        Write-Host ("[OK] Onceki {0} dosya temizce yedeklendi (live klasoru kirletmeden): {1}" -f $backedUp, $backupDir) -ForegroundColor DarkGray
    }
    $ocBin = Find-OpenCode
    if ($ocBin) {
        try {
            & $ocBin reload 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) { Write-Host "[OK] OpenCode canli yapilandirmasi yenilendi (opencode reload)." -ForegroundColor Green }
        } catch {}
    }
    Write-Host "Yapilandirma tamam. OpenCode config degisikliklerini canli yukler."
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
    $failed = $true
} finally {
    Stop-KitTranscript $tr
}
if ($failed) { exit 1 } else { exit 0 }
