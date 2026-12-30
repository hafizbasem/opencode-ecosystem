<#
.SYNOPSIS
  HajjBot / BASEMASKA Win32 Ekran Duzeni & Pencere Yoneticisi (Round 8-9, v2.20)
  - Windows 11 DWM gorunmez 7px kenar boslugunu (DWMWA_EXTENDED_FRAME_BOUNDS) otomatik telafi eder (%0 ortusme, %0 bosluk).
  - Cloaked UWP kabuklarini ve windows-mcp-flash katmanlarini otomatik filtreler.
  - 5 sifir-ortusmeli profil destekler: tri-command | ops-split | dev-split | agent-pair | focus-wa.
  - Etkilesimli pencere kontrolleri (Round 9): move | resize | slide | scale | state | swap.
  - Chrome (wa-join) penceresini ASLA Win32-minimize etmez (Chromium occlusion throttling korumasi).
.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\window-manager.ps1 list
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\window-manager.ps1 apply -Profile tri-command -Tidy
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\window-manager.ps1 slide -App opencode -Direction left -Step 120
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\window-manager.ps1 resize -App opencode -Width 960 -Height 540
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\window-manager.ps1 swap -App antigravity -AppB opencode
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\window-manager.ps1 capture-desktop -OutPath C:\COMPUTERUSEAGENT\ajanslar-raporu\masaustu-durum-sonrasi.png
#>
param(
  [Parameter(Position = 0)][ValidateSet('list', 'status', 'apply', 'tidy', 'capture-desktop', 'profiles', 'move', 'resize', 'slide', 'scale', 'state', 'swap', 'scroll')][string]$Action = 'list',
  [ValidateSet('tri-command', 'ops-split', 'dev-split', 'agent-pair', 'focus-wa', 'dual-chrome-ergonomic')][string]$Profile = 'tri-command',
  [switch]$Tidy = $true,
  [string]$FocusApp = '',
  [string]$OutPath = '',
  [string]$App = '',
  [string]$AppB = '',
  [int]$X = -99999,
  [int]$Y = -99999,
  [int]$Width = 0,
  [int]$Height = 0,
  [ValidateSet('left', 'right', 'up', 'down')][string]$Direction = 'right',
  [int]$Step = 120,
  [int]$Ticks = 5,
  [int]$DeltaPct = 0,
  [ValidateSet('minimize', 'maximize', 'restore')][string]$WindowState = 'restore',
  [switch]$Force = $false
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$cs = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

public class HajjBotWinMgr {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left, Top, Right, Bottom; }

    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int maxCount);
    [DllImport("user32.dll")] public static extern int GetWindowTextLength(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
    [DllImport("user32.dll")] public static extern int GetWindowLong(IntPtr hWnd, int nIndex);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, int dx, int dy, uint dwData, UIntPtr dwExtraInfo);
    [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr hWnd, int dwAttribute, out RECT pvAttribute, int cbAttribute);
    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr hWnd, int dwAttribute, out int pvAttribute, int cbAttribute);

    const int DWMWA_EXTENDED_FRAME_BOUNDS = 9;
    const int DWMWA_CLOAKED = 14;
    const int GWL_EXSTYLE = -20;
    const int WS_EX_TOOLWINDOW = 0x00000080;
    const uint SWP_NOACTIVATE = 0x0010;
    const uint SWP_SHOWWINDOW = 0x0040;
    static readonly IntPtr HWND_TOP = IntPtr.Zero;
    static readonly IntPtr HWND_BOTTOM = new IntPtr(1);

    public class WinItem {
        public long hwnd;
        public int pid;
        public string process;
        public string title;
        public bool minimized;
        public bool maximized;
        public bool cloaked;
        public bool is_tool_window;
        public bool is_foreground;
        public int[] rect;
        public int[] visible_rect;
        public int[] dwm_inset;
    }

    public static WinItem Describe(IntPtr h, IntPtr fg) {
        if (h == IntPtr.Zero) return null;
        int len = GetWindowTextLength(h);
        var sb = new StringBuilder(Math.Max(1, len + 2));
        if (len > 0) GetWindowText(h, sb, sb.Capacity);
        uint pid = 0;
        GetWindowThreadProcessId(h, out pid);
        string pName = "";
        try { pName = Process.GetProcessById((int)pid).ProcessName; } catch {}
        RECT wr; GetWindowRect(h, out wr);
        RECT er = wr;
        try {
            RECT tmp;
            if (DwmGetWindowAttribute(h, DWMWA_EXTENDED_FRAME_BOUNDS, out tmp, Marshal.SizeOf(typeof(RECT))) == 0) {
                if (tmp.Right > tmp.Left && tmp.Bottom > tmp.Top) er = tmp;
            }
        } catch {}
        int cloaked = 0;
        try { DwmGetWindowAttribute(h, DWMWA_CLOAKED, out cloaked, sizeof(int)); } catch {}
        int exStyle = GetWindowLong(h, GWL_EXSTYLE);
        return new WinItem {
            hwnd = h.ToInt64(),
            pid = (int)pid,
            process = pName,
            title = sb.ToString().Trim(),
            minimized = IsIconic(h),
            maximized = IsZoomed(h),
            cloaked = (cloaked != 0),
            is_tool_window = ((exStyle & WS_EX_TOOLWINDOW) != 0),
            is_foreground = (h == fg),
            rect = new int[] { wr.Left, wr.Top, wr.Right, wr.Bottom },
            visible_rect = new int[] { er.Left, er.Top, er.Right, er.Bottom },
            dwm_inset = new int[] { er.Left - wr.Left, er.Top - wr.Top, wr.Right - er.Right, wr.Bottom - er.Bottom }
        };
    }

    public static List<WinItem> ListAllVisible() {
        var outL = new List<WinItem>();
        IntPtr fg = GetForegroundWindow();
        EnumWindows((h, l) => {
            if (!IsWindowVisible(h)) return true;
            if (GetWindowTextLength(h) <= 0) return true;
            var it = Describe(h, fg);
            if (it != null && !string.IsNullOrWhiteSpace(it.title)) outL.Add(it);
            return true;
        }, IntPtr.Zero);
        return outL;
    }

    public static WinItem Foreground() {
        IntPtr fg = GetForegroundWindow();
        return Describe(fg, fg);
    }

    public static bool PlaceWithDwmCompensation(long hwndVal, int targetLeft, int targetTop, int targetRight, int targetBottom, bool sendToBack) {
        IntPtr h = new IntPtr(hwndVal);
        // Once minimize veya maximize durumundan cikar ki DWM cerceve dogru olculsun
        if (IsIconic(h) || IsZoomed(h)) {
            ShowWindow(h, 9); // SW_RESTORE
            System.Threading.Thread.Sleep(60);
        }
        RECT wr; GetWindowRect(h, out wr);
        RECT er = wr;
        try {
            RECT tmp;
            if (DwmGetWindowAttribute(h, DWMWA_EXTENDED_FRAME_BOUNDS, out tmp, Marshal.SizeOf(typeof(RECT))) == 0) {
                if (tmp.Right > tmp.Left && tmp.Bottom > tmp.Top) er = tmp;
            }
        } catch {}
        int padL = Math.Max(0, Math.Min(16, er.Left - wr.Left));
        int padT = Math.Max(0, Math.Min(16, er.Top - wr.Top));
        int padR = Math.Max(0, Math.Min(16, wr.Right - er.Right));
        int padB = Math.Max(0, Math.Min(16, wr.Bottom - er.Bottom));
        int x = targetLeft - padL;
        int y = targetTop - padT;
        int w = Math.Max(200, (targetRight - targetLeft) + padL + padR);
        int ht = Math.Max(150, (targetBottom - targetTop) + padT + padB);
        IntPtr z = sendToBack ? HWND_BOTTOM : HWND_TOP;
        return SetWindowPos(h, z, x, y, w, ht, SWP_NOACTIVATE | SWP_SHOWWINDOW);
    }

    public static bool MinimizeWindow(long hwndVal) {
        IntPtr h = new IntPtr(hwndVal);
        if (IsIconic(h)) return true;
        return ShowWindow(h, 6); // SW_MINIMIZE
    }

    public static bool MaximizeWindow(long hwndVal) {
        IntPtr h = new IntPtr(hwndVal);
        return ShowWindow(h, 3); // SW_MAXIMIZE
    }

    public static bool RestoreWindow(long hwndVal) {
        IntPtr h = new IntPtr(hwndVal);
        return ShowWindow(h, 9); // SW_RESTORE
    }

    public static bool FocusWindow(long hwndVal) {
        IntPtr target = new IntPtr(hwndVal);
        if (IsIconic(target)) ShowWindow(target, 9);
        IntPtr fg = GetForegroundWindow();
        uint dummy;
        uint fgT = fg != IntPtr.Zero ? GetWindowThreadProcessId(fg, out dummy) : 0;
        uint curT = GetCurrentThreadId();
        bool attached = false;
        try {
            if (fgT != 0 && fgT != curT) attached = AttachThreadInput(curT, fgT, true);
            BringWindowToTop(target);
            SetForegroundWindow(target);
        } finally {
            if (attached) AttachThreadInput(curT, fgT, false);
        }
        System.Threading.Thread.Sleep(80);
        return GetForegroundWindow() == target;
    }

    public static bool ScrollAt(int x, int y, string direction, int ticks) {
        SetCursorPos(x, y);
        System.Threading.Thread.Sleep(20);
        int n = Math.Max(1, Math.Min(30, ticks));
        string d = (direction ?? "down").ToLowerInvariant();
        uint flag = (d == "left" || d == "right") ? 0x1000u : 0x0800u; // HWHEEL vs WHEEL
        int signedDelta = (d == "up" || d == "right") ? (120 * n) : (-120 * n);
        mouse_event(flag, 0, 0, unchecked((uint)signedDelta), UIntPtr.Zero);
        return true;
    }
}
'@

if (-not ('HajjBotWinMgr' -as [type])) {
  Add-Type -TypeDefinition $cs -Language CSharp | Out-Null
}

$primary = [System.Windows.Forms.Screen]::PrimaryScreen
$wa = $primary.WorkingArea
$workArea = @($wa.X, $wa.Y, $wa.Width, $wa.Height)
$monitors = @([System.Windows.Forms.Screen]::AllScreens | ForEach-Object {
  [ordered]@{
    device = $_.DeviceName
    primary = $_.Primary
    bounds = @($_.Bounds.X, $_.Bounds.Y, $_.Bounds.Width, $_.Bounds.Height)
    work_area = @($_.WorkingArea.X, $_.WorkingArea.Y, $_.WorkingArea.Width, $_.WorkingArea.Height)
  }
})

function Get-FilteredWindows {
  $all = [HajjBotWinMgr]::ListAllVisible()
  $ignoreTitles = @('windows-mcp-flash', 'Program Manager', 'Windows Input Experience', 'Microsoft Text Input Application', 'Default IME', 'MSCTFIME UI')
  $real = @()
  $skipped = 0
  foreach ($w in $all) {
    if ($w.cloaked -or $w.is_tool_window) { $skipped++; continue }
    if ($ignoreTitles -contains $w.title -or $w.title -like '*windows-mcp-flash*') { $skipped++; continue }
    $vr = $w.visible_rect
    if ((-not $w.minimized) -and (($vr[2] - $vr[0]) -lt 80 -or ($vr[3] - $vr[1]) -lt 60)) { $skipped++; continue }
    $real += $w
  }
  return [ordered]@{ windows = $real; filtered_overlays = $skipped }
}

$profilesDef = [ordered]@{
  'tri-command' = @{
    focus_default = 'opencode'
    zones = [ordered]@{
      antigravity = @{ process = 'Antigravity'; frac = @(0.00, 0.00, 0.44, 1.00); never_minimize = $false }
      opencode    = @{ process = 'opencode-desktop'; frac = @(0.44, 0.00, 1.00, 0.52); never_minimize = $false }
      chrome      = @{ process = 'chrome'; title_prefer = 'WhatsApp'; frac = @(0.44, 0.52, 1.00, 1.00); never_minimize = $true }
    }
    minimize = @('WindowsTerminal', 'Taskmgr', 'SystemSettings', 'tailscale-ipn')
    keep_back = @()
  }
  'ops-split' = @{
    focus_default = 'opencode'
    zones = [ordered]@{
      opencode = @{ process = 'opencode-desktop'; frac = @(0.00, 0.00, 0.50, 1.00); never_minimize = $false }
      chrome   = @{ process = 'chrome'; title_prefer = 'WhatsApp'; frac = @(0.50, 0.00, 1.00, 1.00); never_minimize = $true }
    }
    minimize = @('Antigravity', 'WindowsTerminal', 'Taskmgr', 'SystemSettings', 'tailscale-ipn')
    keep_back = @()
  }
  'dev-split' = @{
    focus_default = 'antigravity'
    zones = [ordered]@{
      antigravity = @{ process = 'Antigravity'; frac = @(0.00, 0.00, 0.50, 1.00); never_minimize = $false }
      chrome      = @{ process = 'chrome'; title_prefer = 'WhatsApp'; frac = @(0.50, 0.00, 1.00, 1.00); never_minimize = $true }
    }
    minimize = @('opencode-desktop', 'WindowsTerminal', 'Taskmgr', 'SystemSettings', 'tailscale-ipn')
    keep_back = @()
  }
  'agent-pair' = @{
    focus_default = 'antigravity'
    zones = [ordered]@{
      antigravity = @{ process = 'Antigravity'; frac = @(0.00, 0.00, 0.50, 1.00); never_minimize = $false }
      opencode    = @{ process = 'opencode-desktop'; frac = @(0.50, 0.00, 1.00, 1.00); never_minimize = $false }
    }
    minimize = @('WindowsTerminal', 'Taskmgr', 'SystemSettings', 'tailscale-ipn')
    keep_back = @('chrome')
  }
  'focus-wa' = @{
    focus_default = 'chrome'
    zones = [ordered]@{
      opencode = @{ process = 'opencode-desktop'; frac = @(0.00, 0.00, 0.35, 1.00); never_minimize = $false }
      chrome   = @{ process = 'chrome'; title_prefer = 'WhatsApp'; frac = @(0.35, 0.00, 1.00, 1.00); never_minimize = $true }
    }
    minimize = @('Antigravity', 'WindowsTerminal', 'Taskmgr', 'SystemSettings', 'tailscale-ipn')
    keep_back = @()
  }
  'dual-chrome-ergonomic' = @{
    focus_default = 'opencode-desktop'
    zones = [ordered]@{
      opencode = @{ process = 'opencode-desktop'; frac = @(0.00, 0.00, 0.56, 1.00); never_minimize = $false }
      chrome   = @{ process = 'chrome'; title_prefer = 'WhatsApp'; frac = @(0.56, 0.00, 1.00, 1.00); never_minimize = $true }
    }
    minimize = @('WindowsTerminal', 'Taskmgr', 'SystemSettings', 'tailscale-ipn')
    keep_back = @()
  }
}

if ($Action -eq 'profiles') {
  [ordered]@{ ok = $true; work_area = $workArea; profiles = @($profilesDef.Keys) } | ConvertTo-Json -Depth 4
  exit 0
}

if ($Action -eq 'list' -or $Action -eq 'status') {
  $f = Get-FilteredWindows
  $fg = [HajjBotWinMgr]::Foreground()
  [ordered]@{
    ok = $true
    work_area = $workArea
    monitors = $monitors
    count = $f.windows.Count
    filtered_overlays = $f.filtered_overlays
    foreground = $fg
    windows = $f.windows
  } | ConvertTo-Json -Depth 6
  exit 0
}

if ($Action -eq 'tidy') {
  $f = Get-FilteredWindows
  $stray = @('WindowsTerminal', 'Taskmgr', 'SystemSettings', 'tailscale-ipn')
  $minimized = @()
  foreach ($w in $f.windows) {
    if ($stray -contains $w.process -and (-not $w.minimized)) {
      if ([HajjBotWinMgr]::MinimizeWindow($w.hwnd)) {
        $minimized += "$($w.process):$($w.title)"
      }
    }
  }
  [ordered]@{ ok = $true; action = 'tidy'; minimized_count = $minimized.Count; minimized = $minimized } | ConvertTo-Json -Depth 4
  exit 0
}

if ($Action -eq 'apply') {
  $pDef = $profilesDef[$Profile]
  $f = Get-FilteredWindows
  $wins = $f.windows
  $placed = @()
  $minimized = @()
  $missing = @()
  $usedHwnds = @{}

  # 1) Once minimize listesini indir (chrome ASLA minimize edilmez!)
  $minSet = @()
  if ($Tidy) { $minSet = @($pDef.minimize) }
  foreach ($w in $wins) {
    if ($w.process.ToLowerInvariant() -eq 'chrome') { continue }
    if ($minSet -contains $w.process) {
      if ([HajjBotWinMgr]::MinimizeWindow($w.hwnd)) {
        $minimized += "$($w.process):$($w.title)"
      }
    }
  }

  # 2) Arka planda acik kalacaklar (orn. agent-pair'de chrome minimize edilmeden arka Z-sirada durur)
  foreach ($kbProc in $pDef.keep_back) {
    $kbHit = $wins | Where-Object { $_.process -ieq $kbProc } | Select-Object -First 1
    if ($kbHit) {
      $l = $wa.X + [int]([math]::Round($wa.Width * 0.50))
      $t = $wa.Y
      $r = $wa.X + $wa.Width
      $b = $wa.Y + $wa.Height
      [void][HajjBotWinMgr]::PlaceWithDwmCompensation($kbHit.hwnd, $l, $t, $r, $b, $true)
      $usedHwnds[$kbHit.hwnd] = $true
    }
  }

  # 3) Profildeki her bolgeyi DWM kenar telafisiyle %0 ortusmeyle yerlestir
  $focusHwnd = $null
  $effFocus = if ($FocusApp) { $FocusApp.ToLowerInvariant() } else { [string]$pDef.focus_default }
  foreach ($zKey in $pDef.zones.Keys) {
    $z = $pDef.zones[$zKey]
    $cands = @($wins | Where-Object { $_.process -ieq $z.process -and (-not $usedHwnds.ContainsKey($_.hwnd)) })
    $hit = $null
    if ($z.title_prefer -and $cands.Count -gt 1) {
      $hit = $cands | Where-Object { $_.title -like "*$($z.title_prefer)*" } | Select-Object -First 1
    }
    if (-not $hit) { $hit = $cands | Select-Object -First 1 }
    if (-not $hit) {
      $missing += $zKey
      continue
    }
    $fr = $z.frac
    $l = $wa.X + [int]([math]::Round($wa.Width * $fr[0]))
    $t = $wa.Y + [int]([math]::Round($wa.Height * $fr[1]))
    $r = $wa.X + [int]([math]::Round($wa.Width * $fr[2]))
    $b = $wa.Y + [int]([math]::Round($wa.Height * $fr[3]))
    $okP = [HajjBotWinMgr]::PlaceWithDwmCompensation($hit.hwnd, $l, $t, $r, $b, $false)
    $usedHwnds[$hit.hwnd] = $true
    $placed += [ordered]@{
      zone = $zKey
      process = $hit.process
      title = $hit.title
      hwnd = $hit.hwnd
      target_rect = @($l, $t, $r, $b)
      ok = $okP
    }
    if ($zKey -eq $effFocus) { $focusHwnd = $hit.hwnd }
  }

  # 4) Fazla/kopya Chrome pencereleri varsa (ve WhatsApp degilse) alta indir
  $extraChrome = @($wins | Where-Object { $_.process -ieq 'chrome' -and (-not $usedHwnds.ContainsKey($_.hwnd)) })
  foreach ($ec in $extraChrome) {
    if ($ec.title -notlike '*WhatsApp*') {
      [void][HajjBotWinMgr]::MinimizeWindow($ec.hwnd)
      $minimized += "chrome_extra:$($ec.title)"
    }
  }

  $focusedOk = $false
  if ($focusHwnd) {
    $focusedOk = [HajjBotWinMgr]::FocusWindow($focusHwnd)
  }
  Start-Sleep -Milliseconds 120

  [ordered]@{
    ok = ($placed.Count -gt 0)
    action = 'apply'
    profile = $Profile
    work_area = $workArea
    placed = $placed
    missing_zones = $missing
    minimized = $minimized
    focused_zone = $effFocus
    focused_ok = $focusedOk
  } | ConvertTo-Json -Depth 6
  exit 0
}

if ($Action -eq 'capture-desktop') {
  if (-not $OutPath) {
    $OutPath = Join-Path (Split-Path -Parent $PSScriptRoot) 'logs\desktop-capture.png'
  }
  $parentDir = Split-Path -Parent $OutPath
  if ($parentDir -and (-not (Test-Path -LiteralPath $parentDir))) {
    New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
  }
  $b = $primary.Bounds
  $bmp = New-Object System.Drawing.Bitmap($b.Width, $b.Height)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  try {
    $g.CopyFromScreen($b.X, $b.Y, 0, 0, (New-Object System.Drawing.Size($b.Width, $b.Height)))
    $bmp.Save($OutPath, [System.Drawing.Imaging.ImageFormat]::Png)
  } finally {
    $g.Dispose()
    $bmp.Dispose()
  }
  $fi = Get-Item -LiteralPath $OutPath
  [ordered]@{
    ok = $true
    action = 'capture-desktop'
    path = $fi.FullName
    size_bytes = $fi.Length
    width = $b.Width
    height = $b.Height
  } | ConvertTo-Json -Depth 4
  exit 0
}

function Find-TargetWindow([string]$query, $wins) {
  if (-not $query) { return $null }
  $q = $query.Trim().ToLowerInvariant()
  $aliasMap = @{
    'antigravity' = @{ proc = 'Antigravity'; title = '' }
    'opencode'    = @{ proc = 'opencode-desktop'; title = '' }
    'chrome'      = @{ proc = 'chrome'; title = 'WhatsApp' }
    'whatsapp'    = @{ proc = 'chrome'; title = 'WhatsApp' }
    'wa'          = @{ proc = 'chrome'; title = 'WhatsApp' }
  }
  if ($aliasMap.ContainsKey($q)) {
    $spec = $aliasMap[$q]
    $cands = @($wins | Where-Object { $_.process -ieq $spec.proc })
    if ($spec.title -and $cands.Count -gt 1) {
      $hit = $cands | Where-Object { $_.title -like "*$($spec.title)*" } | Select-Object -First 1
      if ($hit) { return $hit }
    }
    return ($cands | Select-Object -First 1)
  }
  $byProc = $wins | Where-Object { $_.process -ieq $query } | Select-Object -First 1
  if ($byProc) { return $byProc }
  return ($wins | Where-Object { $_.title -like "*$query*" -or $_.process -like "*$query*" } | Select-Object -First 1)
}

function Clamp-RectToWorkArea([int]$l, [int]$t, [int]$r, [int]$b) {
  $minW = 320; $minH = 220
  $w = [math]::Max($minW, [math]::Min($wa.Width, ($r - $l)))
  $h = [math]::Max($minH, [math]::Min($wa.Height, ($b - $t)))
  $nl = [math]::Max($wa.X, [math]::Min(($wa.X + $wa.Width - $w), $l))
  $nt = [math]::Max($wa.Y, [math]::Min(($wa.Y + $wa.Height - $h), $t))
  return @($nl, $nt, ($nl + $w), ($nt + $h))
}

if ($Action -in @('move', 'resize', 'slide', 'scale', 'state', 'swap', 'scroll')) {
  $f = Get-FilteredWindows
  $wins = $f.windows
  $winA = Find-TargetWindow $App $wins
  if (-not $winA) {
    [ordered]@{ ok = $false; action = $Action; error = "Target window not found: $App" } | ConvertTo-Json -Depth 4
    exit 1
  }
  $beforeRect = @($winA.visible_rect[0], $winA.visible_rect[1], $winA.visible_rect[2], $winA.visible_rect[3])
  $curW = [math]::Max(320, ($beforeRect[2] - $beforeRect[0]))
  $curH = [math]::Max(220, ($beforeRect[3] - $beforeRect[1]))

  if ($Action -eq 'scroll') {
    [HajjBotWinMgr]::FocusWindow($winA.hwnd) | Out-Null
    $cx = if ($X -ne -99999) { $X } else { [int]([math]::Round(($beforeRect[0] + $beforeRect[2]) / 2.0)) }
    $cy = if ($Y -ne -99999) { $Y } else { [int]([math]::Round(($beforeRect[1] + $beforeRect[3]) / 2.0)) }
    $okSc = [HajjBotWinMgr]::ScrollAt($cx, $cy, $Direction, $Ticks)
    [ordered]@{
      ok = $okSc
      action = 'scroll'
      app = $App
      direction = $Direction
      ticks = $Ticks
      point = @($cx, $cy)
      process = $winA.process
      title = $winA.title
    } | ConvertTo-Json -Depth 4
    exit 0
  }

  if ($Action -eq 'state') {
    if ($WindowState -eq 'minimize' -and $winA.process -ieq 'chrome' -and (-not $Force)) {
      [ordered]@{
        ok = $false
        action = 'state'
        app = $App
        blocked = 'chrome_never_minimize_policy'
        error = 'Chrome (wa-join) Win32-minimize edilmez (Chromium occlusion throttling korumasi). Zorunluysa -Force kullanin.'
      } | ConvertTo-Json -Depth 4
      exit 1
    }
    $okSt = $false
    if ($WindowState -eq 'minimize') { $okSt = [HajjBotWinMgr]::MinimizeWindow($winA.hwnd) }
    elseif ($WindowState -eq 'maximize') { $okSt = [HajjBotWinMgr]::MaximizeWindow($winA.hwnd) }
    else { $okSt = [HajjBotWinMgr]::RestoreWindow($winA.hwnd) }
    Start-Sleep -Milliseconds 80
    $after = [HajjBotWinMgr]::Describe([IntPtr]$winA.hwnd, [HajjBotWinMgr]::GetForegroundWindow())
    [ordered]@{
      ok = $okSt
      action = 'state'
      app = $App
      window_state = $WindowState
      process = $winA.process
      title = $winA.title
      before_rect = $beforeRect
      after_rect = if ($after) { $after.visible_rect } else { $beforeRect }
      minimized = if ($after) { $after.minimized } else { $false }
      maximized = if ($after) { $after.maximized } else { $false }
    } | ConvertTo-Json -Depth 5
    exit 0
  }

  if ($Action -eq 'swap') {
    $winB = Find-TargetWindow $AppB $wins
    if (-not $winB) {
      [ordered]@{ ok = $false; action = 'swap'; error = "Second target window not found: $AppB" } | ConvertTo-Json -Depth 4
      exit 1
    }
    $rectB = @($winB.visible_rect[0], $winB.visible_rect[1], $winB.visible_rect[2], $winB.visible_rect[3])
    $ok1 = [HajjBotWinMgr]::PlaceWithDwmCompensation($winA.hwnd, $rectB[0], $rectB[1], $rectB[2], $rectB[3], $false)
    $ok2 = [HajjBotWinMgr]::PlaceWithDwmCompensation($winB.hwnd, $beforeRect[0], $beforeRect[1], $beforeRect[2], $beforeRect[3], $false)
    Start-Sleep -Milliseconds 100
    $afterA = [HajjBotWinMgr]::Describe([IntPtr]$winA.hwnd, [HajjBotWinMgr]::GetForegroundWindow())
    $afterB = [HajjBotWinMgr]::Describe([IntPtr]$winB.hwnd, [HajjBotWinMgr]::GetForegroundWindow())
    [ordered]@{
      ok = ($ok1 -and $ok2)
      action = 'swap'
      a = [ordered]@{ app = $App; process = $winA.process; before_rect = $beforeRect; after_rect = if ($afterA) { $afterA.visible_rect } else { $rectB } }
      b = [ordered]@{ app = $AppB; process = $winB.process; before_rect = $rectB; after_rect = if ($afterB) { $afterB.visible_rect } else { $beforeRect } }
    } | ConvertTo-Json -Depth 5
    exit 0
  }

  $tl = $beforeRect[0]; $tt = $beforeRect[1]; $tr = $beforeRect[2]; $tb = $beforeRect[3]
  if ($Action -eq 'move') {
    $nx = if ($X -ne -99999) { $X } else { $beforeRect[0] }
    $ny = if ($Y -ne -99999) { $Y } else { $beforeRect[1] }
    $cl = Clamp-RectToWorkArea $nx $ny ($nx + $curW) ($ny + $curH)
    $tl = $cl[0]; $tt = $cl[1]; $tr = $cl[2]; $tb = $cl[3]
  } elseif ($Action -eq 'resize') {
    $nw = if ($Width -gt 0) { $Width } else { $curW }
    $nh = if ($Height -gt 0) { $Height } else { $curH }
    $cl = Clamp-RectToWorkArea $beforeRect[0] $beforeRect[1] ($beforeRect[0] + $nw) ($beforeRect[1] + $nh)
    $tl = $cl[0]; $tt = $cl[1]; $tr = $cl[2]; $tb = $cl[3]
  } elseif ($Action -eq 'slide') {
    $dx = 0; $dy = 0
    $stPx = [math]::Max(10, $Step)
    if ($Direction -eq 'left') { $dx = -$stPx }
    elseif ($Direction -eq 'right') { $dx = $stPx }
    elseif ($Direction -eq 'up') { $dy = -$stPx }
    elseif ($Direction -eq 'down') { $dy = $stPx }
    $cl = Clamp-RectToWorkArea ($beforeRect[0] + $dx) ($beforeRect[1] + $dy) ($beforeRect[2] + $dx) ($beforeRect[3] + $dy)
    $tl = $cl[0]; $tt = $cl[1]; $tr = $cl[2]; $tb = $cl[3]
  } elseif ($Action -eq 'scale') {
    $pct = [math]::Max(-50, [math]::Min(100, $DeltaPct))
    $factor = 1.0 + ($pct / 100.0)
    $nw = [int]([math]::Round($curW * $factor))
    $nh = [int]([math]::Round($curH * $factor))
    $cx = [int]([math]::Round(($beforeRect[0] + $beforeRect[2]) / 2.0))
    $cy = [int]([math]::Round(($beforeRect[1] + $beforeRect[3]) / 2.0))
    $cl = Clamp-RectToWorkArea ($cx - [int]($nw / 2)) ($cy - [int]($nh / 2)) ($cx + [int]($nw / 2)) ($cy + [int]($nh / 2))
    $tl = $cl[0]; $tt = $cl[1]; $tr = $cl[2]; $tb = $cl[3]
  }

  $okP = [HajjBotWinMgr]::PlaceWithDwmCompensation($winA.hwnd, $tl, $tt, $tr, $tb, $false)
  Start-Sleep -Milliseconds 90
  $after = [HajjBotWinMgr]::Describe([IntPtr]$winA.hwnd, [HajjBotWinMgr]::GetForegroundWindow())
  [ordered]@{
    ok = $okP
    action = $Action
    app = $App
    process = $winA.process
    title = $winA.title
    work_area = $workArea
    before_rect = $beforeRect
    target_rect = @($tl, $tt, $tr, $tb)
    after_rect = if ($after) { $after.visible_rect } else { @($tl, $tt, $tr, $tb) }
  } | ConvertTo-Json -Depth 5
  exit 0
}
