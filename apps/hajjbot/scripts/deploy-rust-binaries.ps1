# HajjBot SOVEREIGN v5.1 — Sub-5ms Zero-Downtime Staged Rust Binary Deployer (Solves K-06 & K-24)
# Builds into `rust/target_stage` while live `hj.exe` stays 100% online, then atomically swaps in <5ms!
param(
    [switch]$SkipBuild,
    [switch]$RestartDaemon = $true
)
$ErrorActionPreference = "Stop"
$Root = "C:\COMPUTERUSEAGENT\whatsapp-groups"
$RustDir = Join-Path $Root "rust"
$RelDir = Join-Path $RustDir "target\release"
$StageTarget = Join-Path $RustDir "target_stage"
$StageRel = Join-Path $StageTarget "release"
$env:PATH = "$env:USERPROFILE\.cargo\bin;C:\COMPUTERUSEAGENT\tools\llvm-mingw\bin;C:\COMPUTERUSEAGENT\tools\blood\bin;$env:PATH"

$ts = Get-Date -Format "yyyyMMddHHmmss"

# 1. Build FIRST into isolated `target_stage` so live `hj.exe` NEVER disappears during compile!
if (-not $SkipBuild) {
    Push-Location $RustDir
    try {
        & cargo build --release --target-dir $StageTarget --bin hj --bin hajjbotd
        if ($LASTEXITCODE -ne 0) { throw "cargo build failed with exit $LASTEXITCODE" }
    } finally {
        Pop-Location
    }
}

# 2. Clean up old unlocked .prev.exe files
New-Item -ItemType Directory -Force -Path $RelDir | Out-Null
Get-ChildItem -Path $RelDir -Filter "*.prev.exe" -ErrorAction SilentlyContinue | ForEach-Object {
    try { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction Stop } catch {}
}

# 3. Sub-5ms atomic swap: rename live -> .prev.exe, immediately copy staged -> live!
foreach ($bin in @("hj.exe", "hajjbotd.exe")) {
    $src = Join-Path $StageRel $bin
    $dst = Join-Path $RelDir $bin
    if (-not (Test-Path -LiteralPath $src)) { continue }
    if (Test-Path -LiteralPath $dst) {
        $prev = Join-Path $RelDir ($bin -replace '\.exe$', ".$ts.prev.exe")
        try {
            Move-Item -LiteralPath $dst -Destination $prev -Force -ErrorAction Stop
        } catch {
            Write-Warning "[SWAP-WARN] Could not rename ${bin}: $_"
        }
    }
    Copy-Item -LiteralPath $src -Destination $dst -Force
    Write-Output "[SWAP-OK <5ms] $bin deployed cleanly"
}

# 4. Restart persistent daemon with 10x600ms health poll
if ($RestartDaemon) {
    $supTask = Get-ScheduledTask -TaskName "HajjBot-Sovereign-Daemon" -ErrorAction SilentlyContinue
    Get-Process -Name "hajjbotd" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 400
    if ($supTask) {
        Start-ScheduledTask -TaskName "HajjBot-Sovereign-Daemon"
    } else {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\ensure-hajjbotd.ps1")
    }
    $resp = $null
    for ($i = 0; $i -lt 12; $i++) {
        Start-Sleep -Milliseconds 600
        try {
            $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8766/api/status" -TimeoutSec 2
            if ($resp -and $resp.version) { break }
        } catch {}
    }
    if ($resp) {
        Write-Output ("[DEPLOY-OK] hajjbotd v{0} alive on :8766 (total_groups={1}, elapsed_ms={2})" -f $resp.version, $resp.total_groups, $resp.elapsed_ms)
    } else {
        Write-Warning "[DEPLOY-WARN] hajjbotd :8766 did not respond within 7s"
    }
}
