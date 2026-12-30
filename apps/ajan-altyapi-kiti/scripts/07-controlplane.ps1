param([switch]$Unattended, [switch]$SkipTask)
. (Join-Path $PSScriptRoot 'lib.ps1')
$kit = Get-KitRoot
$logDir = Join-Path $kit 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$tr = Start-KitTranscript $logDir 'controlplane'
$failed = $false
try {
    Refresh-Path
    $s = Get-Settings
    Write-Host ("=== KONTROL DUZLEMI (ajan-agentd v{0}) - {1} ===" -f (Get-KitVersion), $s.machine.label) -ForegroundColor Cyan
    if (-not $SkipTask -and -not (Test-IsAdmin)) { throw "Bu adim yonetici hakki ister. apply.ps1 uzerinden calistir (yalniz kullanici alani kurulumu icin -SkipTask ver)." }

    if (($s.features.controlPlane -eq $false) -or ($s.controlPlane.enabled -eq $false)) {
        Write-Host "[BILGI] Bu profilde kontrol duzlemi kapali; adim atlandi."
    } else {
        # --- Node.js ---
        $node = Find-Node
        if (-not $node) {
            Write-Host "Node.js LTS kuruluyor (winget OpenJS.NodeJS.LTS)..."
            if (Get-Command winget -ErrorAction SilentlyContinue) {
                & winget install --id OpenJS.NodeJS.LTS -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | ForEach-Object { Write-Host ("  " + $_) }
                Refresh-Path
                $node = Find-Node
            }
        }
        if (-not $node) { throw "Node.js bulunamadi/kurulamadi. Elle: https://nodejs.org (LTS) veya 'winget install OpenJS.NodeJS.LTS'" }
        $nv = (& $node --version 2>&1 | Select-Object -First 1)
        Write-Host ("[OK] Node: {0} ({1})" -f $node, $nv)

        $root = Get-AgentRoot $s
        $cpPort = [int]$s.controlPlane.port
        $taskName = Get-TaskName 'ControlPlane' $s
        foreach ($d in @($root, "$root\bin", "$root\runtime", "$root\secrets", "$root\logs", "$root\state", "$root\artifacts", "$root\tools")) { New-Item -ItemType Directory -Force -Path $d | Out-Null }

        # --- v3.1: Once calisan agentd'yi zarifce durdur (dosyalar kilitli/bozuk kalmasin) ---
        $tokFile = Join-Path $root 'secrets\control-token.txt'
        if (Test-Path -LiteralPath $tokFile) {
            try {
                $existingTok = Get-SecretFile -Path $tokFile -Quiet
                if ($existingTok) {
                    $hdrs = @{ Authorization = ('Bearer ' + $existingTok) }
                    Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/v1/admin/kill" -f $cpPort) -Method Post -Headers $hdrs -ContentType 'application/json' -Body '{"scope":"all"}' -UseBasicParsing -TimeoutSec 2 -ErrorAction SilentlyContinue | Out-Null
                }
            } catch {}
        }
        Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
        $pidFile = Join-Path $root 'state\agentd.pid'
        if (Test-Path -LiteralPath $pidFile) {
            $ap = (Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
            if ($ap -and ($ap -match '^\d+$')) {
                try {
                    $proc = Get-CimInstance Win32_Process -Filter ("ProcessId=" + [int]$ap) -ErrorAction SilentlyContinue
                    if ($proc -and $proc.Name -match '^node(\.exe)?$' -and $proc.CommandLine -like '*agentd.mjs*') {
                        try {
                            $pObj = Get-Process -Id ([int]$ap) -ErrorAction Stop
                            $null = $pObj.WaitForExit(2000)
                            if (-not $pObj.HasExited) { Stop-Process -Id ([int]$ap) -Force -ErrorAction SilentlyContinue }
                        } catch {}
                    }
                } catch {}
            }
        }
        Start-Sleep -Milliseconds 400

        # --- v3.1: Atomik staging kopya (src\test haric; kopya yarida kalirsa mevcut klasor bozulmaz) ---
        $cpDir = Join-Path $root 'control-plane'
        $stageDir = Join-Path $root 'control-plane.staging'
        $prevDir = Join-Path $root 'control-plane.prev'
        if (Test-Path -LiteralPath $stageDir) { Remove-Item -LiteralPath $stageDir -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $stageDir | Out-Null
        $srcDir = Join-Path $kit 'src'
        Get-ChildItem -LiteralPath $srcDir -Force | Where-Object { $_.Name -ne 'test' -and $_.Name -ne 'node_modules' } | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $stageDir -Recurse -Force
        }
        $panelSrc = Join-Path $srcDir 'ui\panel.html'
        if (Test-Path -LiteralPath $panelSrc) { Copy-Item -LiteralPath $panelSrc -Destination (Join-Path $stageDir 'panel.html') -Force }
        if (Test-Path -LiteralPath $prevDir) { Remove-Item -LiteralPath $prevDir -Recurse -Force -ErrorAction SilentlyContinue }
        if (Test-Path -LiteralPath $cpDir) { Move-Item -LiteralPath $cpDir -Destination $prevDir -Force }
        Move-Item -LiteralPath $stageDir -Destination $cpDir -Force
        if (Test-Path -LiteralPath $prevDir) { Remove-Item -LiteralPath $prevDir -Recurse -Force -ErrorAction SilentlyContinue }

        Copy-Item -Path (Join-Path $kit 'runtime\*.ps1') -Destination (Join-Path $root 'runtime') -Force
        $ssSrc = Join-Path $kit 'scripts\secret-store.ps1'
        if (Test-Path -LiteralPath $ssSrc) { Copy-Item -LiteralPath $ssSrc -Destination (Join-Path $root 'runtime\secret-store.ps1') -Force }
        Copy-Item -LiteralPath (Get-SettingsPath) -Destination (Join-Path $root 'settings.json') -Force
        Set-Content -LiteralPath (Join-Path $root 'node-path.txt') -Value $node -Encoding ASCII
        Set-Content -LiteralPath (Join-Path $root 'kit-root.txt') -Value $kit -Encoding ASCII
        $ocFound = Find-OpenCode
        if ($ocFound) { Set-Content -LiteralPath (Join-Path $root 'opencode-path.txt') -Value $ocFound -Encoding ASCII }
        Write-Host ("[OK] Kontrol duzlemi atomik guncellendi (test/ haric): " + $cpDir)

        # --- ajan-mcp ve ajanctl PATH shim'leri (OpenCode mcp.servers.ajan koprusu icin) ---
        $binDir = Join-Path $root 'bin'
        $mcpShim = Join-Path $binDir 'ajan-mcp.cmd'
        $ctlShim = Join-Path $binDir 'ajanctl.cmd'
        $mcpScript = Join-Path $cpDir 'lib\mcp-server.mjs'
        $ctlScript = Join-Path $cpDir 'bin\ajanctl.mjs'
        Set-Content -LiteralPath $mcpShim -Value ("@echo off`r`n`"{0}`" `"{1}`" %*`r`n" -f $node, $mcpScript) -Encoding ASCII
        Set-Content -LiteralPath $ctlShim -Value ("@echo off`r`n`"{0}`" `"{1}`" %*`r`n" -f $node, $ctlScript) -Encoding ASCII
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (-not $userPath) { $userPath = '' }
        $pathParts = @($userPath -split ';' | Where-Object { $_ -and $_.Trim() })
        $hasBin = $false
        foreach ($pp in $pathParts) {
            if ($pp.Trim().TrimEnd('\').Equals($binDir.TrimEnd('\'), [System.StringComparison]::OrdinalIgnoreCase)) { $hasBin = $true; break }
        }
        if (-not $hasBin) {
            $newUserPath = if ($userPath.Trim()) { $userPath.TrimEnd(';') + ';' + $binDir } else { $binDir }
            [Environment]::SetEnvironmentVariable('Path', $newUserPath, 'User')
            Write-Host ("[OK] Kullanici PATH'e eklendi: " + $binDir)
        }
        Refresh-Path
        Write-Host ("[OK] CLI/MCP shim'leri hazir: ajan-mcp, ajanctl (" + $binDir + ")")

        # v3.2: Yeni PC ilk kurulumunda control-plane\lib\mcp-server.mjs mutlak yolunu canli opencode.jsonc icine isle.
        $cfgApply = Join-Path $PSScriptRoot 'config-apply.ps1'
        if (Test-Path -LiteralPath $cfgApply) {
            try { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $cfgApply -Unattended | Out-Null } catch {}
        }

        # v3.2: OpenCode arka plan servisi eski PATH ile acildiysa yeni ajan-mcp/uvx yolunu gormesi icin temizce yenile.
        if (-not $hasBin -and $ocFound) {
            try {
                $ocSvcSt = (& $ocFound service status 2>&1 | Out-String)
                if ($ocSvcSt -match 'running') {
                    Write-Host "OpenCode servisi yeni PATH ile yenileniyor (ajan-mcp/uvx gorunurlugu icin)..." -ForegroundColor DarkGray
                    & $ocFound service stop 2>&1 | Out-Null
                    Start-Sleep -Milliseconds 600
                    & $ocFound service start 2>&1 | Out-Null
                    Write-Host "[OK] OpenCode servisi guncel PATH ile yeniden baslatildi." -ForegroundColor Green
                }
            } catch {}
        }

        # --- API token (DPAPI sifreli) ---
        $tok = Get-SecretFile -Path $tokFile -Quiet
        if ($tok -and -not (Test-SecretFileEncrypted -Path $tokFile)) {
            Write-Host "[UYARI] Eski duz-metin kontrol token'i bulundu; deger korunarak DPAPI ile yeniden sifrelendi (dosya adi ayni)."
            Set-SecretFile -Path $tokFile -Value $tok
        }
        if (-not $tok -or $tok.Length -lt 24) {
            $tok = New-RandomPassword 48
            Set-SecretFile -Path $tokFile -Value $tok
            Write-Host "[OK] Yeni kontrol duzlemi token'i uretildi (DPAPI)."
        } else {
            Write-Host "[OK] Mevcut kontrol duzlemi token'i kullaniliyor (DPAPI)."
        }

        # --- Agent (read) token varsa ve eski duz-metinse DPAPI ile yeniden sifrele ---
        $agentTokFile = Join-Path $root 'secrets\agent-token.txt'
        if (Test-Path -LiteralPath $agentTokFile) {
            if (-not (Test-SecretFileEncrypted -Path $agentTokFile)) {
                $existingAgentTok = Get-SecretFile -Path $agentTokFile -Quiet
                if ($existingAgentTok) {
                    Write-Host "[UYARI] Eski duz-metin agent token'i bulundu; deger korunarak DPAPI ile yeniden sifrelendi."
                    Set-SecretFile -Path $agentTokFile -Value $existingAgentTok
                }
            } else {
                Write-Host "[OK] Mevcut agent (read) token'i DPAPI ile saklaniyor."
            }
        }

        # --- OpenRouter yedek zeka anahtari (DPAPI kasasi; eski HKCU\Environment varsa tasir ve uyarir) ---
        $orKey = [Environment]::GetEnvironmentVariable('OPENROUTER_API_KEY', 'User')
        $orFile = Join-Path $root 'secrets\openrouter-key.txt'
        if ($orKey -and $orKey.Trim()) {
            Set-SecretFile -Path $orFile -Value $orKey.Trim()
            Write-Host "[OK] OpenRouter yedek anahtari DPAPI kasasina alindi."
            Write-Host "[UYARI] OPENROUTER_API_KEY hala duz-metin HKCU\\Environment icinde duruyor; temizlemek icin 'scripts\04-research.ps1 -PurgePlainEnv' calistir." -ForegroundColor Yellow
        } elseif (Test-Path -LiteralPath $orFile) {
            if (-not (Test-SecretFileEncrypted -Path $orFile)) {
                $existingOr = Get-SecretFile -Path $orFile -Quiet
                if ($existingOr) {
                    Write-Host "[UYARI] Eski duz-metin OpenRouter anahtari bulundu; DPAPI ile yeniden sifrelendi."
                    Set-SecretFile -Path $orFile -Value $existingOr
                } else {
                    Write-Host "[BILGI] OPENROUTER_API_KEY tanimli degil; yedek zeka pasif kalir (oncelik OpenCode Go)."
                }
            } else {
                Write-Host "[OK] Mevcut OpenRouter anahtari DPAPI kasasinda saklaniyor."
            }
        } else {
            Write-Host "[BILGI] OPENROUTER_API_KEY tanimli degil; yedek zeka pasif kalir (oncelik OpenCode Go)."
        }

        # --- Zamanlanmis gorev (v3.1: cokmede 1 dk icinde 5 kez otomatik yeniden baslatma; -SkipTask ile kullanici modu) ---
        if ($SkipTask) {
            Write-Host "[BILGI] -SkipTask verildi: yukseltilmis zamanlanmis gorev atlandi; kullanici oturumunda Start-ControlPlane.ps1 ile baslatilabilir." -ForegroundColor Yellow
            $startScript = Join-Path $root 'runtime\Start-ControlPlane.ps1'
            Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass', '-File', $startScript) -WindowStyle Hidden
        } else {
            $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
            $startScript = Join-Path $root 'runtime\Start-ControlPlane.ps1'
            $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}"' -f $startScript)
            $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
            try { $trigger.Delay = 'PT20S' } catch {}
            $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
            $setTask = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -MultipleInstances IgnoreNew -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
            Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $setTask -Force -ErrorAction Stop | Out-Null
            Write-Host ("[OK] Zamanlanmis gorev: {0} (oturum acilinca yukseltilmis, otomatik yeniden baslatma: 5x/1dk)" -f $taskName)
            Start-ScheduledTask -TaskName $taskName
        }

        $healthy = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            try {
                $r = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/health" -f $cpPort) -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
                if ($r.StatusCode -eq 200) { $healthy = $true; break }
            } catch {}
        }
        if ($healthy) {
            Write-Host ("[OK] Kontrol duzlemi saglikli: http://127.0.0.1:{0}/health" -f $cpPort) -ForegroundColor Green
        } else {
            Write-Host ("[UYARI] Kontrol duzlemi 15 sn icinde yanit vermedi. Log: " + (Join-Path $root 'logs\controlplane-start.log')) -ForegroundColor Yellow
        }

        $schedText = ''
        if ($s.controlPlane.schedules) {
            $schedText = (($s.controlPlane.schedules | ForEach-Object { "{0} {1}" -f $_.at, $_.id }) -join ', ')
        }
        if (-not $schedText) { $schedText = 'yok' }

        Write-Host ""
        Write-Host ("--- KONTROL DUZLEMI BILGILERI ({0}) ---" -f $s.machine.label) -ForegroundColor Cyan
        Write-Host ("  Adres      : http://127.0.0.1:{0}  (Panel: /panel | MCP HTTP: POST /mcp)" -f $cpPort)
        Write-Host ("  Token      : {0}  (DPAPI sifreli; API/ajanctl icin; paylasma)" -f $tokFile)
        Write-Host ("  Durum      : ajanctl status  |  ajanctl fleet  |  ajanctl guardian  |  ajanctl audit --verify")
        Write-Host ("  Zamanlanan : {0}" -f $schedText)
        Write-Host ("  Uclar      : /health, /panel, /mcp, /openapi.json, /metrics, /v1/status, /v1/fleet, /v1/guardian, /v1/jobs, /v1/desktop-lock, /v1/artifacts, /v1/search, /v1/ask, /v1/skills, /v1/schedules, /v1/notify, /v1/hooks/<ad>, /v1/cache, /v1/audit, /v1/admin/kill")
    }
} catch {
    Write-Host ("[HATA] " + $_.Exception.Message) -ForegroundColor Red
    $failed = $true
} finally {
    Stop-KitTranscript $tr
    if (-not $Unattended) { Read-Host "Bu pencereyi kapatmak icin Enter" | Out-Null }
}
if ($failed) { exit 1 } else { exit 0 }
