# HajjBot / BASEMASKA Masaustu Odak, Kilit ve Uzun-Metin Devir Yardimcisi (G1/G2/G3/G7/G8/G10)
# - Gorev cubugu koordinat ezberi OLMADAN Win32 EnumWindows ile gercek pencere bulur/odaklar (G1/G10)
# - Dinamik sohbet basligina takilmadan ProcessName + TitlePattern ile odak kaniti (GetForegroundWindow) uretir (G3)
# - 1500+ karakterlik uzun metinleri logs/handoffs/*.md dosyasina yazip tek satirlik dosya referansi dondurur (G7)
# - Layer 1 (ajan_desktop_lock) + on plan penceresi durumunu tek JSON'da gosterir (G8)
#
# Kullanim:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\desktop-guard.ps1 list
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\desktop-guard.ps1 verify-focus -ProcessName Antigravity
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\desktop-guard.ps1 focus -ProcessName chrome -TitlePattern "WhatsApp"
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\desktop-guard.ps1 handoff -Name devir -Content "..."
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\desktop-guard.ps1 lock-status
param(
  [Parameter(Position = 0)][ValidateSet('list', 'verify-focus', 'focus', 'capture', 'capture-batch', 'handoff', 'lock-status', 'wait-lock')][string]$Action = 'list',
  [string]$ProcessName = '',
  [string]$TitlePattern = '',
  [string]$OutPath = '',
  [string]$SpecFile = '',
  [int]$MaxLockSeconds = 90,
  [string]$Name = 'handoff',
  [string]$Content = '',
  [string]$File = '',
  [int]$MaxInline = 1500,
  [int]$WaitSeconds = 30
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$root = Split-Path -Parent $PSScriptRoot

$cs = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

public class DesktopGuardWin32 {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left, Top, Right, Bottom; }

    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int maxCount);
    [DllImport("user32.dll")] public static extern int GetWindowTextLength(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
    [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();

    public class WinInfo {
        public long hwnd;
        public int pid;
        public string process;
        public string title;
        public bool minimized;
        public bool is_foreground;
        public int[] rect;
    }

    public static WinInfo Describe(IntPtr hWnd, IntPtr fg) {
        if (hWnd == IntPtr.Zero) return null;
        int len = GetWindowTextLength(hWnd);
        var sb = new StringBuilder(Math.Max(1, len + 2));
        if (len > 0) GetWindowText(hWnd, sb, sb.Capacity);
        uint pid = 0;
        GetWindowThreadProcessId(hWnd, out pid);
        string procName = "";
        try { procName = Process.GetProcessById((int)pid).ProcessName; } catch {}
        RECT r;
        GetWindowRect(hWnd, out r);
        return new WinInfo {
            hwnd = hWnd.ToInt64(),
            pid = (int)pid,
            process = procName,
            title = sb.ToString(),
            minimized = IsIconic(hWnd),
            is_foreground = (hWnd == fg),
            rect = new int[] { r.Left, r.Top, r.Right, r.Bottom }
        };
    }

    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr hWnd, int dwAttribute, out int pvAttribute, int cbAttribute);
    const int DWMWA_CLOAKED = 14;

    public static List<WinInfo> ListVisible() {
        var list = new List<WinInfo>();
        IntPtr fg = GetForegroundWindow();
        EnumWindows((h, l) => {
            if (!IsWindowVisible(h)) return true;
            int cloaked = 0;
            try { DwmGetWindowAttribute(h, DWMWA_CLOAKED, out cloaked, sizeof(int)); } catch {}
            if (cloaked != 0) return true;
            int len = GetWindowTextLength(h);
            if (len <= 0) return true;
            var w = Describe(h, fg);
            if (w != null && !string.IsNullOrWhiteSpace(w.title)) {
                string tl = w.title.Trim().ToLowerInvariant();
                if (tl.Contains("windows-mcp-flash") || tl == "program manager" || tl == "windows input experience") return true;
                list.Add(w);
            }
            return true;
        }, IntPtr.Zero);
        return list;
    }

    public static WinInfo Foreground() {
        IntPtr fg = GetForegroundWindow();
        return Describe(fg, fg);
    }

    public static bool FocusWindow(long hwndVal) {
        IntPtr target = new IntPtr(hwndVal);
        if (IsIconic(target)) ShowWindow(target, 9); // SW_RESTORE
        IntPtr fg = GetForegroundWindow();
        uint dummy;
        uint fgThread = fg != IntPtr.Zero ? GetWindowThreadProcessId(fg, out dummy) : 0;
        uint curThread = GetCurrentThreadId();
        bool attached = false;
        try {
            if (fgThread != 0 && fgThread != curThread) {
                attached = AttachThreadInput(curThread, fgThread, true);
            }
            BringWindowToTop(target);
            SetForegroundWindow(target);
        } finally {
            if (attached) AttachThreadInput(curThread, fgThread, false);
        }
        var deadline = DateTime.UtcNow.AddMilliseconds(1000);
        while (DateTime.UtcNow < deadline) {
            if (GetForegroundWindow() == target) return true;
            System.Threading.Thread.Sleep(50);
        }
        return GetForegroundWindow() == target;
    }
}
'@

if (-not ('DesktopGuardWin32' -as [type])) {
  Add-Type -TypeDefinition $cs -Language CSharp | Out-Null
}

function Test-WindowMatch($w, [string]$proc, [string]$titlePat) {
  if ($null -eq $w) { return $false }
  if ($proc -and ($w.process -notmatch ('^' + [regex]::Escape($proc) + '$') -and $w.process -notlike "*$proc*")) {
    return $false
  }
  if ($titlePat -and ($w.title -notmatch $titlePat)) {
    return $false
  }
  return $true
}

if ($Action -eq 'list') {
  $fg = [DesktopGuardWin32]::Foreground()
  $wins = [DesktopGuardWin32]::ListVisible()
  [ordered]@{
    ok = $true
    count = $wins.Count
    foreground = $fg
    windows = $wins
  } | ConvertTo-Json -Depth 5
  exit 0
}

if ($Action -eq 'verify-focus') {
  $fg = [DesktopGuardWin32]::Foreground()
  $matched = Test-WindowMatch $fg $ProcessName $TitlePattern
  [ordered]@{
    ok = $matched
    matched = $matched
    expected = [ordered]@{ process = $ProcessName; title_pattern = $TitlePattern }
    foreground = $fg
  } | ConvertTo-Json -Depth 5
  if (-not $matched) { exit 2 }
  exit 0
}

if ($Action -eq 'focus') {
  if (-not $ProcessName -and -not $TitlePattern) {
    Write-Output (@{ ok = $false; error = 'En az bir kriter zorunlu: -ProcessName veya -TitlePattern' } | ConvertTo-Json -Compress)
    exit 1
  }
  $wins = [DesktopGuardWin32]::ListVisible()
  $hit = $wins | Where-Object { Test-WindowMatch $_ $ProcessName $TitlePattern } | Select-Object -First 1
  if (-not $hit) {
    Write-Output ([ordered]@{
      ok = $false
      reason = 'window_not_found'
      expected = [ordered]@{ process = $ProcessName; title_pattern = $TitlePattern }
      visible_processes = @($wins | Select-Object -ExpandProperty process -Unique)
    } | ConvertTo-Json -Depth 4)
    exit 1
  }
  $focused = [DesktopGuardWin32]::FocusWindow($hit.hwnd)
  $fgAfter = [DesktopGuardWin32]::Foreground()
  $verified = ($focused -and $fgAfter -and $fgAfter.hwnd -eq $hit.hwnd)
  [ordered]@{
    ok = $verified
    verified_foreground = $verified
    target = $hit
    foreground = $fgAfter
  } | ConvertTo-Json -Depth 5
  if (-not $verified) { exit 2 }
  exit 0
}

if ($Action -eq 'capture') {
  # Komple Paket #3/#6 + Round 3 Madde 4: Win32 cift odak dogrulamali + hizli (~100 ms) yakalama + bos-kare/PS-konsol ortusme kontrolu
  $swCap = [Diagnostics.Stopwatch]::StartNew()
  $wins = [DesktopGuardWin32]::ListVisible()
  $hit = $wins | Where-Object { Test-WindowMatch $_ $ProcessName $TitlePattern } | Select-Object -First 1
  if (-not $hit) {
    Write-Output ([ordered]@{ ok = $false; reason = 'window_not_found'; expected = @{ process = $ProcessName; title_pattern = $TitlePattern } } | ConvertTo-Json -Depth 4)
    exit 1
  }
  $focused = [DesktopGuardWin32]::FocusWindow($hit.hwnd)
  Start-Sleep -Milliseconds 120
  $fgBefore = [DesktopGuardWin32]::Foreground()
  $verified = ($focused -and $fgBefore -and $fgBefore.hwnd -eq $hit.hwnd)
  if (-not $verified) {
    Write-Output ([ordered]@{ ok = $false; reason = 'foreground_verification_failed'; target = $hit; foreground = $fgBefore } | ConvertTo-Json -Depth 5)
    exit 2
  }
  $r = $fgBefore.rect
  $w = [Math]::Max(1, $r[2] - $r[0])
  $h = [Math]::Max(1, $r[3] - $r[1])
  if ($w -lt 100 -or $h -lt 80) {
    Write-Output ([ordered]@{ ok = $false; reason = 'window_bounds_too_small'; width = $w; height = $h } | ConvertTo-Json -Depth 4)
    exit 3
  }
  Add-Type -AssemblyName System.Drawing
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  try {
    $g.CopyFromScreen($r[0], $r[1], 0, 0, (New-Object System.Drawing.Size($w, $h)))
    # Cekim sonrasi odak yeniden dogrulama: yakalama aninda araya baska pencere (orn. mavi PowerShell) girdi mi?
    $fgPost = [DesktopGuardWin32]::Foreground()
    $stillFg = ($fgPost -and $fgPost.hwnd -eq $hit.hwnd)
    # Bos/tek-renk kare + PowerShell mavi konsol ortusme kontrolu (25 ornek nokta)
    $colors = New-Object System.Collections.Generic.HashSet[int]
    $psBluePts = 0
    for ($yi = 1; $yi -le 5; $yi++) {
      for ($xi = 1; $xi -le 5; $xi++) {
        $px = [Math]::Min($w - 1, [int]($w * $xi / 6.0))
        $py = [Math]::Min($h - 1, [int]($h * $yi / 6.0))
        $c = $bmp.GetPixel($px, $py)
        [void]$colors.Add($c.ToArgb())
        if ($c.R -le 15 -and $c.G -ge 20 -and $c.G -le 55 -and $c.B -ge 65 -and $c.B -le 115) { $psBluePts++ }
      }
    }
    $targetFile = $OutPath
    if (-not $targetFile) {
      $dirCap = Join-Path $root 'logs\captures'
      New-Item -ItemType Directory -Force -Path $dirCap | Out-Null
      $targetFile = Join-Path $dirCap ("cap-" + (Get-Date).ToString('yyyyMMdd-HHmmss') + ".png")
    } else {
      $parentDir = Split-Path -Parent $targetFile
      if ($parentDir) { New-Item -ItemType Directory -Force -Path $parentDir | Out-Null }
    }
    $tmpImg = "$targetFile.tmp.png"
    $bmp.Save($tmpImg, [System.Drawing.Imaging.ImageFormat]::Png)
    Move-Item -LiteralPath $tmpImg -Destination $targetFile -Force
    $swCap.Stop()
    $isBlank = ($colors.Count -le 2)
    $psOccluded = ($psBluePts -ge 13)
    $capOk = ($stillFg -and (-not $isBlank) -and (-not $psOccluded))
    [ordered]@{
      ok = $capOk
      verified_foreground_before = $true
      verified_foreground_after = $stillFg
      path = $targetFile
      width = $w
      height = $h
      size_bytes = (Get-Item -LiteralPath $targetFile).Length
      unique_sample_colors = $colors.Count
      is_blank = $isBlank
      powershell_occlusion = $psOccluded
      elapsed_ms = [int]$swCap.ElapsedMilliseconds
      window = $fgBefore
    } | ConvertTo-Json -Depth 5
    if (-not $capOk) { exit 4 }
    exit 0
  } finally {
    $g.Dispose()
    $bmp.Dispose()
  }
}

if ($Action -eq 'capture-batch') {
  # Round 4 B1: Tek <=90 sn sinirli kilit altinda coklu pencere hizli yakalama + baslik/boyut/PS-ortusme dogrulamasi
  if (-not $SpecFile -or -not (Test-Path -LiteralPath $SpecFile)) {
    Write-Output ([ordered]@{ ok = $false; reason = 'spec_file_missing'; spec_file = $SpecFile } | ConvertTo-Json -Compress)
    exit 1
  }
  $swBatch = [Diagnostics.Stopwatch]::StartNew()
  $targets = (Get-Content -LiteralPath $SpecFile -Raw -Encoding UTF8) | ConvertFrom-Json
  if ($targets -isnot [System.Array]) { $targets = @($targets) }
  Add-Type -AssemblyName System.Drawing
  $results = @()
  $okCount = 0
  $budgetExceeded = $false

  foreach ($t in $targets) {
    if ($swBatch.Elapsed.TotalSeconds -ge [Math]::Max(5, $MaxLockSeconds)) {
      $budgetExceeded = $true
      $results += [ordered]@{ name = [string]$t.name; ok = $false; reason = 'lock_budget_exceeded' }
      continue
    }
    $swItem = [Diagnostics.Stopwatch]::StartNew()
    $pName = [string]$t.process
    $tPat = [string]$t.title_pattern
    $outFile = [string]$t.out_path
    $wins = [DesktopGuardWin32]::ListVisible()
    $hit = $wins | Where-Object { Test-WindowMatch $_ $pName $tPat } | Select-Object -First 1
    if (-not $hit) {
      $results += [ordered]@{ name = [string]$t.name; ok = $false; reason = 'window_not_found'; process = $pName; title_pattern = $tPat }
      continue
    }
    $focused = [DesktopGuardWin32]::FocusWindow($hit.hwnd)
    Start-Sleep -Milliseconds 100
    $fgBefore = [DesktopGuardWin32]::Foreground()
    if (-not ($focused -and $fgBefore -and $fgBefore.hwnd -eq $hit.hwnd)) {
      $results += [ordered]@{ name = [string]$t.name; ok = $false; reason = 'foreground_verification_failed'; foreground_title = if ($fgBefore) { $fgBefore.title } else { '' } }
      continue
    }
    $r = $fgBefore.rect
    $w = [Math]::Max(1, $r[2] - $r[0])
    $h = [Math]::Max(1, $r[3] - $r[1])
    if ($w -lt 100 -or $h -lt 80) {
      $results += [ordered]@{ name = [string]$t.name; ok = $false; reason = 'window_bounds_too_small'; width = $w; height = $h }
      continue
    }
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    try {
      $g.CopyFromScreen($r[0], $r[1], 0, 0, (New-Object System.Drawing.Size($w, $h)))
      $fgPost = [DesktopGuardWin32]::Foreground()
      $stillFg = ($fgPost -and $fgPost.hwnd -eq $hit.hwnd)
      $colors = New-Object System.Collections.Generic.HashSet[int]
      $psBluePts = 0
      for ($yi = 1; $yi -le 5; $yi++) {
        for ($xi = 1; $xi -le 5; $xi++) {
          $px = [Math]::Min($w - 1, [int]($w * $xi / 6.0))
          $py = [Math]::Min($h - 1, [int]($h * $yi / 6.0))
          $c = $bmp.GetPixel($px, $py)
          [void]$colors.Add($c.ToArgb())
          if ($c.R -le 15 -and $c.G -ge 20 -and $c.G -le 55 -and $c.B -ge 65 -and $c.B -le 115) { $psBluePts++ }
        }
      }
      if (-not $outFile) {
        $dirCap = Join-Path $root 'logs\captures'
        New-Item -ItemType Directory -Force -Path $dirCap | Out-Null
        $safeN = ([string]$t.name -replace '[^A-Za-z0-9_.-]', '_')
        if (-not $safeN) { $safeN = 'cap' }
        $outFile = Join-Path $dirCap ("$safeN-" + (Get-Date).ToString('yyyyMMdd-HHmmss') + ".png")
      } else {
        $parentDir = Split-Path -Parent $outFile
        if ($parentDir) { New-Item -ItemType Directory -Force -Path $parentDir | Out-Null }
      }
      $tmpImg = "$outFile.tmp.png"
      $bmp.Save($tmpImg, [System.Drawing.Imaging.ImageFormat]::Png)
      Move-Item -LiteralPath $tmpImg -Destination $outFile -Force
      $swItem.Stop()
      $isBlank = ($colors.Count -le 2)
      $psOccluded = ($psBluePts -ge 13)
      $itemOk = ($stillFg -and (-not $isBlank) -and (-not $psOccluded))
      if ($itemOk) { $okCount++ }
      $results += [ordered]@{
        name = [string]$t.name
        ok = $itemOk
        path = $outFile
        width = $w
        height = $h
        size_bytes = (Get-Item -LiteralPath $outFile).Length
        verified_foreground_after = $stillFg
        is_blank = $isBlank
        powershell_occlusion = $psOccluded
        title = $fgBefore.title
        elapsed_ms = [int]$swItem.ElapsedMilliseconds
      }
    } finally {
      $g.Dispose()
      $bmp.Dispose()
    }
  }
  $swBatch.Stop()
  [ordered]@{
    ok = ($okCount -eq $targets.Count -and (-not $budgetExceeded))
    total = $targets.Count
    captured_ok = $okCount
    budget_exceeded = $budgetExceeded
    max_lock_seconds = $MaxLockSeconds
    elapsed_ms = [int]$swBatch.ElapsedMilliseconds
    results = $results
  } | ConvertTo-Json -Depth 6
  if ($okCount -ne $targets.Count -or $budgetExceeded) { exit 4 }
  exit 0
}

if ($Action -eq 'handoff') {
  $txt = $Content
  if (-not $txt -and $File -and (Test-Path -LiteralPath $File)) {
    $txt = Get-Content -LiteralPath $File -Raw -Encoding UTF8
  }
  if ($null -eq $txt) { $txt = '' }
  $chars = $txt.Length
  if ($chars -le $MaxInline) {
    [ordered]@{
      ok = $true
      mode = 'inline'
      chars = $chars
      max_inline = $MaxInline
      text = $txt
    } | ConvertTo-Json -Depth 4
    exit 0
  }
  $safeName = ($Name -replace '[^A-Za-z0-9_.-]', '_')
  if (-not $safeName) { $safeName = 'handoff' }
  $dir = Join-Path $root 'logs\handoffs'
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  $ts = (Get-Date).ToString('yyyyMMdd-HHmmss')
  $outPath = Join-Path $dir ("$safeName-$ts.md")
  $tmpPath = "$outPath.tmp"
  [System.IO.File]::WriteAllText($tmpPath, $txt, (New-Object System.Text.UTF8Encoding($false)))
  Move-Item -LiteralPath $tmpPath -Destination $outPath -Force
  $sha = [System.BitConverter]::ToString(([System.Security.Cryptography.SHA256]::Create()).ComputeHash([System.Text.Encoding]::UTF8.GetBytes($txt))).Replace('-', '').ToLowerInvariant().Substring(0, 8)
  $shortPrompt = "Uzun icerik dosyaya kaydedildi ($chars kar, sha256:$sha). Lutfen oku ve uygula: $outPath"
  [ordered]@{
    ok = $true
    mode = 'file_reference'
    chars = $chars
    max_inline = $MaxInline
    sha256_8 = $sha
    path = $outPath
    short_prompt = $shortPrompt
  } | ConvertTo-Json -Depth 4
  exit 0
}

if ($Action -eq 'lock-status' -or $Action -eq 'wait-lock') {
  $lockPath = if ($env:AJAN_DESKTOP_LOCK_FILE) { $env:AJAN_DESKTOP_LOCK_FILE } else { Join-Path $env:LOCALAPPDATA 'AjanInfra\state\desktop-lock.json' }
  function Read-Layer1Lock([string]$lp) {
    $l1 = [ordered]@{ file = $lp; exists = $false; locked = $false; owner = $null; held_sec = 0; remaining_sec = 0; long_hold_warning = $false; blocks_interactive = $false }
    if (Test-Path -LiteralPath $lp) {
      $l1.exists = $true
      try {
        $rec = (Get-Content -LiteralPath $lp -Raw -Encoding UTF8) | ConvertFrom-Json
        $expMs = if ($rec.expiresAt -is [double] -or $rec.expiresAt -is [int64] -or $rec.expiresAt -is [int]) { [int64]$rec.expiresAt } else { [DateTimeOffset]::Parse([string]$rec.expiresAt).ToUnixTimeMilliseconds() }
        $nowMs = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
        $rem = [Math]::Max(0, [int][Math]::Ceiling(($expMs - $nowMs) / 1000.0))
        $held = 0
        if ($rec.acquiredAt) {
          try { $held = [Math]::Max(0, [int][Math]::Floor(($nowMs - [DateTimeOffset]::Parse([string]$rec.acquiredAt).ToUnixTimeMilliseconds()) / 1000.0)) } catch {}
        }
        $live = ($rem -gt 0 -and [bool]$rec.owner)
        $l1.locked = $live
        $l1.owner = if ($live) { [string]$rec.owner } else { $null }
        $l1.held_sec = if ($live) { $held } else { 0 }
        $l1.remaining_sec = $rem
        $l1.long_hold_warning = ($live -and ($held -gt 300 -or $rem -gt 300))
        $l1.blocks_interactive = ($live -and ([string]$rec.owner).StartsWith('agentd:'))
      } catch {
        $l1.parse_error = $_.Exception.Message
      }
    }
    return $l1
  }
  if ($Action -eq 'wait-lock') {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $l1 = Read-Layer1Lock $lockPath
    while ($l1.locked -and $sw.Elapsed.TotalSeconds -lt $WaitSeconds) {
      Start-Sleep -Seconds 2
      $l1 = Read-Layer1Lock $lockPath
    }
    $sw.Stop()
    [ordered]@{
      ok = (-not $l1.locked)
      waited_sec = [Math]::Round($sw.Elapsed.TotalSeconds, 1)
      max_wait_sec = $WaitSeconds
      layer1_ajan_desktop_lock = $l1
    } | ConvertTo-Json -Depth 5
    if ($l1.locked) { exit 2 }
    exit 0
  }
  $layer1 = Read-Layer1Lock $lockPath
  $fg = [DesktopGuardWin32]::Foreground()
  [ordered]@{
    ok = $true
    layer1_ajan_desktop_lock = $layer1
    ttl_discipline = [ordered]@{
      recommended_ttl_sec = 180
      screenshot_ttl_sec = 90
      heartbeat_interval_sec = 90
      long_hold_threshold_sec = 300
      note = 'Masasutu kilidi >5 dk tutulmamali (ekran goruntulerinde <=90 sn); desktop-guard.ps1 capture ~100 ms icinde odak dogrulamali yakalar.'
    }
    layer2_windows_mcp_protocol = [ordered]@{
      check_tool = 'windows_ControlStatus()'
      reset_stale_ai = 'windows_ControlStatus(release=True)'
      idle_timeout_seconds = 10
      call_lease_timeout_seconds = 30
      direct_gated_tools = @('Click', 'Type', 'Scroll', 'Move', 'Shortcut', 'MultiSelect', 'MultiEdit', 'App(switch|resize)')
      ungated_in_relaxed = @('Snapshot', 'Screenshot', 'PowerShell', 'Wait', 'WaitFor', 'FileSystem', 'Registry', 'Process(list)', 'Clipboard(get)', 'ControlStatus')
    }
    single_ownership_order = @(
      '0. Sifir-GUI onceligi: hajjbot_* veya browse_* MCP kullan (iki kilide de dokunmaz)',
      '1. Katman 1 (Ajan<->Ajan): ajan_desktop_lock(action="acquire", owner="opencode:operator", ttlSec=180)',
      '2. Katman 2 (Insan<->AI): windows_ControlStatus() -> state=="user" ise wait_seconds+1 bekle; state=="ai" takiliysa ControlStatus(release=True) ile ready yap',
      '3. Odak & yuzey dogrula: App(mode="switch") donus metni veya desktop-guard.ps1 focus/verify-focus + taze Snapshot/Screenshot',
      '4. finally: windows_ControlStatus(release=True) + ajan_desktop_lock(action="release", owner="opencode:operator")'
    )
    foreground = $fg
  } | ConvertTo-Json -Depth 6
  exit 0
}
