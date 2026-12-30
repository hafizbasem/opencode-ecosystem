# AJAN ALTYAPI KITI - Pester testleri (J2)
# Kapsam: scripts\lib.ps1 yardimcilari (Get-TaskName, Get-SettingsPath, Get-KitRoot,
#         Get-AgentRoot) + kitin tum .ps1 dosyalarinin parse edilebilirligi.
#
# Calistirma (kit kokunden):
#   powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-Pester -Path .\tests\pester -PassThru"
# Not: Bu dosya Pester 3.4 (Windows kutu surumu) ve Pester 5.x ile uyumlu yazildi;
#      bu yuzden "Should -Be" yerine kucuk Assert yardimcilari kullanilir (throw = test fail).
#      Taze makinede onerilen: Install-Module Pester -MinimumVersion 5.0 -Force (bu test kurulum yapmaz).

function Assert-Equal {
    param($Expected, $Actual, [string]$Name = 'deger')
    if ($Expected -ne $Actual) {
        throw ("ASSERT FAIL [{0}]: beklenen='{1}' gelen='{2}'" -f $Name, $Expected, $Actual)
    }
}

function Assert-True {
    param($Condition, [string]$Name = 'kosul')
    if (-not $Condition) { throw ("ASSERT FAIL [{0}]: kosul saglanmadi" -f $Name) }
}

Describe 'AJAN ALTYAPI KITI (Pester)' {

    Context 'scripts\lib.ps1 yardimcilari' {

        BeforeEach {
            $script:TestKitRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
            . (Join-Path $script:TestKitRoot 'scripts\lib.ps1')
            Remove-Item Env:AJAN_SETTINGS_PATH -ErrorAction SilentlyContinue
            Remove-Item Env:AJAN_PROFILE -ErrorAction SilentlyContinue
        }

        AfterEach {
            Remove-Item Env:AJAN_SETTINGS_PATH -ErrorAction SilentlyContinue
            Remove-Item Env:AJAN_PROFILE -ErrorAction SilentlyContinue
        }

        It 'Get-KitRoot kit kokunu dondurur' {
            Assert-Equal $script:TestKitRoot (Get-KitRoot) 'Get-KitRoot'
        }

        It 'Get-SettingsPath varsayilan profilde work/settings.json yolunu dondurur' {
            $expected = Join-Path $script:TestKitRoot 'rendered\work\runtime\settings.json'
            Assert-Equal $expected (Get-SettingsPath) 'Get-SettingsPath(work)'
        }

        It 'Get-SettingsPath AJAN_PROFILE=personal ise personal yolunu dondurur' {
            $env:AJAN_PROFILE = 'personal'
            $expected = Join-Path $script:TestKitRoot 'rendered\personal\runtime\settings.json'
            Assert-Equal $expected (Get-SettingsPath) 'Get-SettingsPath(personal)'
        }

        It 'Get-SettingsPath AJAN_SETTINGS_PATH tanimliysa aynen onu dondurur (profilu ezer)' {
            $env:AJAN_PROFILE = 'personal'
            $env:AJAN_SETTINGS_PATH = 'C:\tmp\ozel-settings.json'
            Assert-Equal 'C:\tmp\ozel-settings.json' (Get-SettingsPath) 'Get-SettingsPath(env-override)'
        }

        It 'Get-TaskName "{prefix}-{suffix}" biciminde gorev adi uretir' {
            $mock = [pscustomobject]@{ taskPrefix = 'AjanInfra' }
            Assert-Equal 'AjanInfra-Watchdog' (Get-TaskName -Suffix 'Watchdog' -Settings $mock) 'Get-TaskName(Watchdog)'
            Assert-Equal 'AjanInfra-ControlPlane' (Get-TaskName -Suffix 'ControlPlane' -Settings $mock) 'Get-TaskName(ControlPlane)'
        }

        It 'Get-TaskName ozel prefix ile de calisir' {
            $mock = [pscustomobject]@{ taskPrefix = 'TestPrefix' }
            Assert-Equal 'TestPrefix-Chrome' (Get-TaskName -Suffix 'Chrome' -Settings $mock) 'Get-TaskName(custom)'
        }

        It 'Get-AgentRoot %LOCALAPPDATA%\<agentRootName> yolunu dondurur' {
            $mock = [pscustomobject]@{ agentRootName = 'TestRoot' }
            $expected = Join-Path $env:LOCALAPPDATA 'TestRoot'
            Assert-Equal $expected (Get-AgentRoot -Settings $mock) 'Get-AgentRoot'
        }

        It 'Get-KitVersion kok VERSION dosyasi ile birebir eslesir' {
            $verFile = (Get-Content -LiteralPath (Join-Path $script:TestKitRoot 'VERSION') -Raw).Trim()
            Assert-Equal $verFile (Get-KitVersion) 'Get-KitVersion'
        }

        It 'New-RandomPassword modulo bias olmadan tam uzunlukta alfanumerik parola uretir' {
            $p = New-RandomPassword 48
            Assert-Equal 48 $p.Length 'parola uzunlugu'
            Assert-True ($p -cmatch '^[A-Za-z0-9]{48}$') 'alfanumerik bicim'
        }

        It 'Invoke-ProcessWithTimeout hizli komutu yakalar ve yavas komutu zaman asiminda keser' {
            $ok = Invoke-ProcessWithTimeout -FilePath 'cmd.exe' -Arguments '/c echo AJAN-OK' -TimeoutMs 5000
            Assert-Equal $false $ok.TimedOut 'hizli komut zaman asimi olmamali'
            Assert-Equal 0 $ok.ExitCode 'cikis 0'
            Assert-True ($ok.StdOut -match 'AJAN-OK') 'stdout icerigi'

            $slow = Invoke-ProcessWithTimeout -FilePath 'powershell.exe' -Arguments '-NoProfile -Command Start-Sleep -Seconds 5' -TimeoutMs 300
            Assert-Equal $true $slow.TimedOut 'yavas komut kesilmeli'
        }
    }

    Context 'Tum ps1 dosyalari parse edilebilir olmali' {

        BeforeEach {
            $script:TestKitRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
        }

        It 'Kitin tum .ps1 dosyalari parser hatasiz acilir' {
            $files = @(Get-ChildItem -LiteralPath $script:TestKitRoot -Recurse -Filter '*.ps1' -File |
                Where-Object { $_.FullName -notlike '*\.git\*' })
            Assert-True ($files.Count -ge 10) ("ps1 sayisi >= 10 (gelen: {0})" -f $files.Count)

            $bad = @()
            foreach ($f in $files) {
                $tokens = $null
                $errors = $null
                [void][System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors)
                if ($errors -and $errors.Count -gt 0) {
                    $bad += ("{0}: {1}" -f $f.FullName, (($errors | ForEach-Object { $_.Message }) -join '; '))
                }
            }
            if ($bad.Count -gt 0) {
                throw ("PARSE HATASI ({0} dosya):`n{1}" -f $bad.Count, ($bad -join "`n"))
            }
        }

        It 'Kitin tum .ps1 dosyalari saf ASCII (PS 5.1 uyumlu) olmali' {
            $files = @(Get-ChildItem -LiteralPath $script:TestKitRoot -Recurse -Filter '*.ps1' -File |
                Where-Object { $_.FullName -notlike '*\.git\*' })
            $nonAscii = @()
            foreach ($f in $files) {
                $bytes = [System.IO.File]::ReadAllBytes($f.FullName)
                $count = @($bytes | Where-Object { $_ -gt 127 }).Count
                if ($count -gt 0) {
                    $nonAscii += ("{0}: {1} byte" -f $f.Name, $count)
                }
            }
            if ($nonAscii.Count -gt 0) {
                throw ("ASCII IHLALI ({0} dosya): {1}" -f $nonAscii.Count, ($nonAscii -join ', '))
            }
        }

        It 'Zorunlu runtime baslatici betikleri (OpenCode, ControlPlane, Watchdog) mevcut olmali' {
            foreach ($name in @('Start-OpenCodeElevated.ps1', 'Start-ControlPlane.ps1', 'agent-watchdog.ps1')) {
                $p = Join-Path $script:TestKitRoot ('runtime\' + $name)
                Assert-True (Test-Path -LiteralPath $p) ('runtime/' + $name)
            }
        }

        It 'pair.ps1 Aralik 2026 eslestirme parametrelerini (-Tailscale, -ConfigureServe, -Url, -Local, -Unattended) tanimlamali' {
            $pairPath = Join-Path $script:TestKitRoot 'pair.ps1'
            $cmd = Get-Command $pairPath -ErrorAction Stop
            foreach ($pName in @('Tailscale', 'ConfigureServe', 'Url', 'Local', 'Unattended')) {
                Assert-True ($cmd.Parameters.ContainsKey($pName)) ('pair.ps1 -' + $pName)
            }
        }
    }

    Context 'scripts\secret-store.ps1 DPAPI dongusu (E1)' {

        BeforeEach {
            $script:TestKitRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
            . (Join-Path $script:TestKitRoot 'scripts\secret-store.ps1')
        }

        It 'Set-SecretFile DPAPI ile sifreler (duz metin yazmaz) ve Get-SecretFile aynen cozer' {
            $tmpDir = Join-Path $env:TEMP ('ajan-pester-dpapi-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
            $secFile = Join-Path $tmpDir 'test-secret.txt'
            $plain = 'AjanSecretTestValue-2026-XYZ9876543210'
            try {
                Set-SecretFile -Path $secFile -Value $plain
                $raw = (Get-Content -LiteralPath $secFile -Raw).Trim()
                Assert-True ($raw -notlike "*$plain*") 'dosya duz metin icermemeli'
                Assert-True (Test-SecretFileEncrypted -Path $secFile) 'DPAPI bicimi dogrulanmali'
                $decoded = Get-SecretFile -Path $secFile
                Assert-Equal $plain $decoded 'DPAPI roundtrip'
            } finally {
                Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
            }
        }

        It 'v3.1: Get-SecretFile -StrictDpapi duz-metni reddeder; Import-VaultSecretsToEnv DPAPI kasasini surec ortamina yukler' {
            $tmpDir = Join-Path $env:TEMP ('ajan-pester-vault-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
            $plainFile = Join-Path $tmpDir 'plain.txt'
            $prevExa = [Environment]::GetEnvironmentVariable('EXA_API_KEY', 'Process')
            try {
                New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
                Set-Content -LiteralPath $plainFile -Value 'duz-metin-sir-123456' -Encoding ASCII
                $threw = $false
                try { Get-SecretFile -Path $plainFile -StrictDpapi -Quiet | Out-Null } catch { $threw = $true }
                Assert-True $threw 'StrictDpapi duz-metin dosyayi reddetmeli'

                $orPath = Get-SecretKeyFilePath -AgentRoot $tmpDir -KeyName 'OPENROUTER_API_KEY'
                $exaPath = Get-SecretKeyFilePath -AgentRoot $tmpDir -KeyName 'EXA_API_KEY'
                Assert-True ($orPath.EndsWith('secrets\openrouter-key.txt')) 'OPENROUTER_API_KEY yolu'
                Assert-True ($exaPath.EndsWith('secrets\env-EXA_API_KEY.txt')) 'EXA_API_KEY yolu'

                Set-SecretFile -Path $exaPath -Value 'exa-dpapi-vault-test-key'
                [Environment]::SetEnvironmentVariable('EXA_API_KEY', $null, 'Process')
                $loaded = @(Import-VaultSecretsToEnv -AgentRoot $tmpDir -KeyNames @('EXA_API_KEY') -StrictDpapi)
                Assert-True ($loaded -contains 'EXA_API_KEY') 'EXA_API_KEY kasadan yuklenmeli'
                Assert-Equal 'exa-dpapi-vault-test-key' ([Environment]::GetEnvironmentVariable('EXA_API_KEY', 'Process')) 'process env degeri'
            } finally {
                [Environment]::SetEnvironmentVariable('EXA_API_KEY', $prevExa, 'Process')
                Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
            }
        }

        It 'v3.1: 01-connectivity/03-tools/05-system/tools-lock yeni guvenlik parametrelerini tasimali' {
            $c1 = Get-Command (Join-Path $script:TestKitRoot 'scripts\01-connectivity.ps1') -ErrorAction Stop
            Assert-True ($c1.Parameters.ContainsKey('AllowDirectOpenCodePort')) '01-connectivity -AllowDirectOpenCodePort'

            $c3 = Get-Command (Join-Path $script:TestKitRoot 'scripts\03-tools.ps1') -ErrorAction Stop
            Assert-True ($c3.Parameters.ContainsKey('AllowRemoteScript')) '03-tools -AllowRemoteScript'

            $c5 = Get-Command (Join-Path $script:TestKitRoot 'scripts\05-system.ps1') -ErrorAction Stop
            Assert-True ($c5.Parameters.ContainsKey('EnableAutologon')) '05-system -EnableAutologon'

            $ct = Get-Command (Join-Path $script:TestKitRoot 'scripts\tools-lock.ps1') -ErrorAction Stop
            Assert-True ($ct.Parameters.ContainsKey('ProbeRemote')) 'tools-lock -ProbeRemote'

            $ce = Get-Command (Join-Path $script:TestKitRoot 'scripts\enroll-device.ps1') -ErrorAction Stop
            foreach ($ep in @('Profile', 'Label', 'Base', 'MaxAccess', 'SkipRender')) {
                Assert-True ($ce.Parameters.ContainsKey($ep)) ('enroll-device -' + $ep)
            }
        }

        It 'v3.1: Find-ProfileForHost bu sahsi base cihazi personal olarak tanir, bilinmeyen is PC icin work onerir' {
            . (Join-Path $script:TestKitRoot 'scripts\lib.ps1')
            $here = Find-ProfileForHost -HostName $env:COMPUTERNAME
            Assert-True $here.Matched 'mevcut PC eslesmeli'
            Assert-Equal 'personal' $here.Profile 'mevcut PC personal profiline eslesmeli'

            $other = Find-ProfileForHost -HostName 'BILINMEYEN-OFIS-PC'
            Assert-Equal $false $other.Matched 'yeni PC henuz eslesmemeli'
            Assert-Equal 'work' $other.SuggestedProfile 'yeni PC icin bos work profili onerilmeli'
        }

        It 'v3.2: pair.ps1 -IncludePanel -SyncProfile, export-kit.ps1 ve versions-lock.ps1 BOM-suz UTF-8 uretir' {
            $cp = Get-Command (Join-Path $script:TestKitRoot 'pair.ps1')
            Assert-True ($cp.Parameters.ContainsKey('IncludePanel')) 'pair -IncludePanel'
            Assert-True ($cp.Parameters.ContainsKey('SyncProfile')) 'pair -SyncProfile'
            Assert-True ($cp.Parameters.ContainsKey('QrImage')) 'pair -QrImage'

            $ex = Get-Command (Join-Path $script:TestKitRoot 'scripts\export-kit.ps1')
            Assert-True ($ex.Parameters.ContainsKey('OutDir')) 'export-kit -OutDir'
            Assert-True ($ex.Parameters.ContainsKey('Zip')) 'export-kit -Zip'

            $tmpLock = Join-Path ([System.IO.Path]::GetTempPath()) ('ajan-vlock-' + [guid]::NewGuid().ToString('N') + '.json')
            try {
                $vlScript = Join-Path $script:TestKitRoot 'scripts\versions-lock.ps1'
                & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $vlScript -Generate -SkipWinget -LockPath $tmpLock | Out-Null
                Assert-Equal 0 $LASTEXITCODE 'versions-lock -Generate basarili olmali'
                $bytes = [System.IO.File]::ReadAllBytes($tmpLock)
                $hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
                Assert-Equal $false $hasBom 'versions-lock UTF-8 BOM-suz olmali'
                $parsed = (Get-Content -LiteralPath $tmpLock -Raw -Encoding UTF8) | ConvertFrom-Json
                Assert-True ($null -ne $parsed.components.node) 'node surumu bulunmali'
                Assert-True ($null -eq $parsed.components.bun) 'kullanilmayan bun alani olmamali'
            } finally {
                Remove-Item -LiteralPath $tmpLock -Force -ErrorAction SilentlyContinue
            }
        }
    }
}
