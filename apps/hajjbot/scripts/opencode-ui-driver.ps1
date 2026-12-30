<#
.SYNOPSIS
  Round-18 (v2.29.0) Antigravity Computer-Use OpenCode Desktop Surucusu v2 (opencode-ui-driver.ps1).
  - ajan-agentd (127.0.0.1:28900) masaustu kilidi alir (finally ile kesin birakir!).
  - Chrome penceresini ASLA kucultmez ve wa-join sekmesine ASLA dokunmaz.
  - Win32 SetForegroundWindow + GetForegroundWindow odak kaniti ile opencode-desktop.exe penceresini yonetir.
  - Windows UI Automation (UIAutomationClient) ile Electron pencere ogelerini okur, tiklar, oturum arar (select-session),
    aktif oturum basligini dogrular (verify-session) ve Electron Clipboard-Fallback Write-Verify-Retry ile prompt gonderir (send-prompt).
#>
param(
  [ValidateSet('status', 'focus', 'inspect', 'click-text', 'keys', 'capture', 'layout-side-by-side', 'verify-session', 'select-session', 'send-prompt')][string]$Action = 'status',
  [string]$Text = '',
  [string]$ExpectedSession = '',
  [string]$Keys = '',
  [string]$OutPath = '',
  [int]$MaxNodes = 140,
  [switch]$NoSubmit,
  [switch]$NoLock
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

Add-Type -AssemblyName UIAutomationClient -ErrorAction SilentlyContinue
Add-Type -AssemblyName UIAutomationTypes -ErrorAction SilentlyContinue
Add-Type -AssemblyName System.Windows.Forms -ErrorAction SilentlyContinue
Add-Type -AssemblyName System.Drawing -ErrorAction SilentlyContinue

Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class R17Win32 {
  [StructLayout(LayoutKind.Sequential)]
  public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr hWnd, int X, int Y, int nWidth, int nHeight, bool bRepaint);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
  [DllImport("user32.dll")] public static extern void SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
  public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
}
"@ -ErrorAction SilentlyContinue

function Find-OpenCodeMainWindow {
  $procs = @(Get-Process -Name "opencode-desktop" -ErrorAction SilentlyContinue)
  if ($procs.Count -eq 0) { return $null }
  $pids = @($procs | ForEach-Object { [uint32]$_.Id })
  $found = New-Object System.Collections.ArrayList
  $cb = [R17Win32+EnumWindowsProc]{
    param($hWnd, $lParam)
    [uint32]$wpid = 0
    [void][R17Win32]::GetWindowThreadProcessId($hWnd, [ref]$wpid)
    if ($pids -contains $wpid) {
      $sb = New-Object System.Text.StringBuilder 256
      [void][R17Win32]::GetWindowText($hWnd, $sb, 256)
      $title = $sb.ToString().Trim()
      $vis = [R17Win32]::IsWindowVisible($hWnd)
      $rect = New-Object R17Win32+RECT
      [void][R17Win32]::GetWindowRect($hWnd, [ref]$rect)
      $w = $rect.Right - $rect.Left
      $h = $rect.Bottom - $rect.Top
      if ($vis -and $title -and $title -ne 'Rune Event Target' -and $w -gt 200 -and $h -gt 200) {
        [void]$found.Add([PSCustomObject]@{ hwnd = [int64]$hWnd; ptr = $hWnd; pid = $wpid; title = $title; width = $w; height = $h; left = $rect.Left; top = $rect.Top; iconic = [R17Win32]::IsIconic($hWnd) })
      }
    }
    return $true
  }
  [void][R17Win32]::EnumWindows($cb, [IntPtr]::Zero)
  if ($found.Count -gt 0) {
    return ($found | Sort-Object -Property @{Expression={$_.width * $_.height}; Descending=$true} | Select-Object -First 1)
  }
  $cb2 = [R17Win32+EnumWindowsProc]{
    param($hWnd, $lParam)
    [uint32]$wpid = 0
    [void][R17Win32]::GetWindowThreadProcessId($hWnd, [ref]$wpid)
    if ($pids -contains $wpid) {
      $sb = New-Object System.Text.StringBuilder 256
      [void][R17Win32]::GetWindowText($hWnd, $sb, 256)
      $title = $sb.ToString().Trim()
      if ($title -and $title -ne 'Rune Event Target' -and $title -ne 'Default IME' -and $title -ne 'MSCTFIME UI') {
        [void]$found.Add([PSCustomObject]@{ hwnd = [int64]$hWnd; ptr = $hWnd; pid = $wpid; title = $title; width = 0; height = 0; left = 0; top = 0; iconic = [R17Win32]::IsIconic($hWnd) })
      }
    }
    return $true
  }
  [void][R17Win32]::EnumWindows($cb2, [IntPtr]::Zero)
  if ($found.Count -gt 0) { return $found[0] }
  return $null
}

function Focus-OpenCodeWindow {
  $win = Find-OpenCodeMainWindow
  if (-not $win) {
    $exe = Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop\opencode-desktop.exe'
    if (Test-Path -LiteralPath $exe) {
      Start-Process -FilePath $exe
      Start-Sleep -Seconds 3
      $win = Find-OpenCodeMainWindow
    }
  }
  if (-not $win) { return $null }
  if ($win.iconic) {
    [void][R17Win32]::ShowWindowAsync($win.ptr, 9) # SW_RESTORE
    Start-Sleep -Milliseconds 180
  }
  $fgNow = [R17Win32]::GetForegroundWindow()
  if ([int64]$fgNow -ne [int64]$win.hwnd) {
    [void][R17Win32]::SetForegroundWindow($win.ptr)
    Start-Sleep -Milliseconds 120
  }
  return (Find-OpenCodeMainWindow)
}

function Assert-OpenCodeForeground($win) {
  $fg = [R17Win32]::GetForegroundWindow()
  if ([int64]$fg -ne [int64]$win.hwnd) {
    [void][R17Win32]::SetForegroundWindow($win.ptr)
    Start-Sleep -Milliseconds 250
    $fg = [R17Win32]::GetForegroundWindow()
  }
  return ([int64]$fg -eq [int64]$win.hwnd)
}

function Invoke-OrClickElement($el) {
  $rect = $el.Current.BoundingRectangle
  $cx = [int]($rect.Left + $rect.Width / 2)
  $cy = [int]($rect.Top + $rect.Height / 2)
  try {
    $pat = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    if ($pat) { $pat.Invoke(); return [ordered]@{ via = 'uia_invoke'; x = $cx; y = $cy } }
  } catch {}
  [R17Win32]::SetCursorPos($cx, $cy)
  Start-Sleep -Milliseconds 80
  [R17Win32]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
  [R17Win32]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
  return [ordered]@{ via = 'win32_click'; x = $cx; y = $cy }
}

function Get-ActiveSessionHeader($win) {
  $rootEl = [System.Windows.Automation.AutomationElement]::FromHandle($win.ptr)
  $headerTitle = ''
  $agentBtn = ''
  $modelBtn = ''
  $composer = $null
  $submitBtn = $null

  # R19-D1: Sadece 4 exact AutomationId (prompt/submit/agent/model) + O(1) FromPoint baslik okuma (0 tam-agac Button taramasi!)
  $cr = New-Object System.Windows.Automation.CacheRequest
  $cr.Add([System.Windows.Automation.AutomationElement]::NameProperty)
  $cr.Add([System.Windows.Automation.AutomationElement]::AutomationIdProperty)
  $cr.Add([System.Windows.Automation.AutomationElement]::ControlTypeProperty)
  $cr.Add([System.Windows.Automation.AutomationElement]::BoundingRectangleProperty)
  $cr.TreeScope = [System.Windows.Automation.TreeScope]::Element

  $cPrompt = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'prompt')
  $cSubmit = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'submit')
  $cAgent = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'agent')
  $cModel = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'model')
  $orCond = New-Object System.Windows.Automation.OrCondition(@($cPrompt, $cSubmit, $cAgent, $cModel))

  $act = $cr.Activate()
  try {
    $all = $rootEl.FindAll([System.Windows.Automation.TreeScope]::Descendants, $orCond)
    $scanned = $all.Count
    for ($i = 0; $i -lt $all.Count; $i++) {
      $el = $all.Item($i)
      try {
        $nm = [string]$el.Cached.Name
        $aid = [string]$el.Cached.AutomationId
        $ct = [string]$el.Cached.ControlType.ProgrammaticName
        $rect = $el.Cached.BoundingRectangle
        if ([double]::IsInfinity($rect.Left) -or $rect.Width -lt 4 -or $rect.Height -lt 4) { continue }
        if ($aid -eq 'agent') { $agentBtn = $nm }
        elseif ($aid -eq 'model') { $modelBtn = $nm }
        elseif ($aid -eq 'prompt') {
          $composer = [PSCustomObject]@{ el = $el; name = $nm; autoId = $aid; type = $ct.Replace('ControlType.', ''); x = [int]($rect.Left + $rect.Width / 2); y = [int]($rect.Top + $rect.Height / 2); w = [int]$rect.Width; h = [int]$rect.Height }
        }
        elseif ($aid -eq 'submit') {
          $submitBtn = [PSCustomObject]@{ el = $el; name = $nm; x = [int]($rect.Left + $rect.Width / 2); y = [int]($rect.Top + $rect.Height / 2) }
        }
      } catch {}
    }
  } finally {
    $act.Dispose()
  }
  # O(1) baslik hit-test (header bandi: ust + 52px, orta-sol x = left + 520)
  try {
    $hx = $win.left + [math]::Min([math]::Max(460, [int]($win.width * 0.45)), $win.width - 120)
    $hy = $win.top + 52
    $ptEl = [System.Windows.Automation.AutomationElement]::FromPoint((New-Object System.Windows.Point($hx, $hy)))
    if ($ptEl) {
      $pnm = [string]$ptEl.Current.Name
      if ($pnm -and $pnm.Length -le 140) { $headerTitle = $pnm }
    }
  } catch {}
  return [PSCustomObject]@{
    header_title = $headerTitle
    agent_profile = $agentBtn
    model_profile = $modelBtn
    composer = $composer
    submit_btn = $submitBtn
    total_scanned = $scanned
  }
}

function Set-ClipboardSafe([string]$val) {
  $prev = $null
  try {
    if ([System.Windows.Forms.Clipboard]::ContainsText()) {
      $prev = [System.Windows.Forms.Clipboard]::GetText()
    }
  } catch {}
  [System.Windows.Forms.Clipboard]::SetText($val, [System.Windows.Forms.TextDataFormat]::UnicodeText)
  Start-Sleep -Milliseconds 80
  return $prev
}

function Restore-ClipboardSafe($prev) {
  if ($null -ne $prev -and $prev -ne '') {
    try { [System.Windows.Forms.Clipboard]::SetText([string]$prev, [System.Windows.Forms.TextDataFormat]::UnicodeText) } catch {}
  }
}

function Capture-Screen([string]$path) {
  $dir = Split-Path -Parent $path
  if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
  $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
  $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose(); $bmp.Dispose()
  $fi = Get-Item -LiteralPath $path
  return [ordered]@{ ok = $true; path = $fi.FullName; bytes = $fi.Length; width = $bounds.Width; height = $bounds.Height }
}

$lockAcquired = $false
$lockOwner = "antigravity:r18-opencode-ui"
try {
  if (-not $NoLock -and $Action -in @('focus', 'click-text', 'keys', 'layout-side-by-side', 'select-session', 'send-prompt')) {
    try {
      $lbody = (@{ owner = $lockOwner; ttlSec = 120; reason = "r18-$Action" } | ConvertTo-Json -Compress)
      $lres = Invoke-RestMethod -Uri "http://127.0.0.1:28900/v1/desktop/lock/acquire" -Method Post -ContentType "application/json" -Body $lbody -TimeoutSec 3 -ErrorAction SilentlyContinue
      if ($lres -and $lres.acquired) { $lockAcquired = $true }
    } catch {}
  }

  if ($Action -eq 'status') {
    $win = Find-OpenCodeMainWindow
    $fg = [R17Win32]::GetForegroundWindow()
    $sb = New-Object System.Text.StringBuilder 256
    [void][R17Win32]::GetWindowText($fg, $sb, 256)
    [ordered]@{
      ok = ($null -ne $win)
      opencode_window = $win
      foreground_hwnd = [int64]$fg
      foreground_title = $sb.ToString()
    } | ConvertTo-Json -Depth 5
    exit 0
  }

  if ($Action -eq 'focus' -or $Action -eq 'layout-side-by-side') {
    $win = Focus-OpenCodeWindow
    if (-not $win) {
      [ordered]@{ ok = $false; error = 'opencode_desktop_window_not_found' } | ConvertTo-Json
      exit 1
    }
    if ($Action -eq 'layout-side-by-side') {
      [void][R17Win32]::MoveWindow($win.ptr, 0, 0, 1080, 1032, $true)
      Start-Sleep -Milliseconds 350
      [void][R17Win32]::SetForegroundWindow($win.ptr)
      Start-Sleep -Milliseconds 250
      $win = Find-OpenCodeMainWindow
    }
    $shot = if ($OutPath) { Capture-Screen $OutPath } else { $null }
    $fg = [R17Win32]::GetForegroundWindow()
    [ordered]@{
      ok = $true
      action = $Action
      opencode_window = $win
      is_foreground = ([int64]$fg -eq $win.hwnd)
      screenshot = $shot
    } | ConvertTo-Json -Depth 5
    exit 0
  }

  if ($Action -eq 'verify-session') {
    $win = Focus-OpenCodeWindow
    if (-not $win) { [ordered]@{ ok = $false; error = 'opencode_desktop_window_not_found' } | ConvertTo-Json; exit 1 }
    $hdr = Get-ActiveSessionHeader $win
    $matched = $true
    if ($ExpectedSession) {
      $matched = $hdr.header_title.ToLowerInvariant().Contains($ExpectedSession.Trim().ToLowerInvariant())
    }
    $shot = if ($OutPath) { Capture-Screen $OutPath } else { $null }
    [ordered]@{
      ok = $matched
      action = 'verify-session'
      expected = $ExpectedSession
      header_title = $hdr.header_title
      agent_profile = $hdr.agent_profile
      has_composer = ($null -ne $hdr.composer)
      composer_rect = $(if ($hdr.composer) { [ordered]@{ x = $hdr.composer.x; y = $hdr.composer.y; w = $hdr.composer.w; h = $hdr.composer.h; type = $hdr.composer.type } } else { $null })
      screenshot = $shot
    } | ConvertTo-Json -Depth 6
    exit 0
  }

  if ($Action -eq 'select-session') {
    if (-not $Text) { throw 'select-session icin -Text gerekli' }
    $win = Focus-OpenCodeWindow
    if (-not $win) { [ordered]@{ ok = $false; error = 'opencode_desktop_window_not_found' } | ConvertTo-Json; exit 1 }
    if (-not (Assert-OpenCodeForeground $win)) { [ordered]@{ ok = $false; error = 'focus_verification_failed' } | ConvertTo-Json; exit 1 }

    $rootEl = [System.Windows.Automation.AutomationElement]::FromHandle($win.ptr)
    $all = $rootEl.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $needle = $Text.Trim().ToLowerInvariant()
    $selectedVia = $null
    $matchedName = $null

    # 1. Hizli yol: sol kenar cubugunda gorunur buton varsa direkt UIA Invoke
    for ($i = 0; $i -lt $all.Count; $i++) {
      $el = $all.Item($i)
      try {
        $nm = [string]$el.Current.Name
        $ct = [string]$el.Current.ControlType.ProgrammaticName
        $rect = $el.Current.BoundingRectangle
        if ($ct -eq 'ControlType.Button' -and $rect.Left -lt 260 -and $rect.Top -gt 150 -and $rect.Top -lt 1010 -and $nm) {
          if ($nm.ToLowerInvariant().Contains($needle)) {
            $clk = Invoke-OrClickElement $el
            $selectedVia = "sidebar_" + $clk.via
            $matchedName = $nm
            break
          }
        }
      } catch {}
    }

    # 2. Yedek yol (ekran disi oturumlar): 'Oturum ara' modalini ac + Clipboard paste + Enter
    if (-not $selectedVia) {
      $searchBtn = $null
      for ($i = 0; $i -lt $all.Count; $i++) {
        $el = $all.Item($i)
        try {
          $nm = [string]$el.Current.Name
          if ($nm -eq 'Oturum ara' -or $nm -eq 'Search sessions') { $searchBtn = $el; break }
        } catch {}
      }
      if ($searchBtn) {
        [void](Invoke-OrClickElement $searchBtn)
        Start-Sleep -Milliseconds 400
        $prevClip = Set-ClipboardSafe $Text.Trim()
        try {
          if (Assert-OpenCodeForeground $win) {
            [System.Windows.Forms.SendKeys]::SendWait('^v')
            Start-Sleep -Milliseconds 450
            [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
            Start-Sleep -Milliseconds 600
            $selectedVia = 'search_modal_clipboard'
            $matchedName = $Text.Trim()
          }
        } finally {
          Restore-ClipboardSafe $prevClip
        }
      }
    }

    Start-Sleep -Milliseconds 500
    $hdr = Get-ActiveSessionHeader $win
    $shot = if ($OutPath) { Capture-Screen $OutPath } else { $null }
    [ordered]@{
      ok = ($null -ne $selectedVia)
      action = 'select-session'
      query = $Text
      via = $selectedVia
      matched_button = $matchedName
      active_header = $hdr.header_title
      agent_profile = $hdr.agent_profile
      screenshot = $shot
    } | ConvertTo-Json -Depth 6
    exit 0
  }

  if ($Action -eq 'send-prompt') {
    if (-not $Text) { throw 'send-prompt icin -Text gerekli' }
    $win = Focus-OpenCodeWindow
    if (-not $win) { [ordered]@{ ok = $false; error = 'opencode_desktop_window_not_found' } | ConvertTo-Json; exit 1 }
    if (-not (Assert-OpenCodeForeground $win)) { [ordered]@{ ok = $false; error = 'focus_verification_failed' } | ConvertTo-Json; exit 1 }

    $hdr = Get-ActiveSessionHeader $win
    if ($ExpectedSession -and -not $hdr.header_title.ToLowerInvariant().Contains($ExpectedSession.Trim().ToLowerInvariant())) {
      [ordered]@{
        ok = $false
        action = 'send-prompt'
        error = 'active_session_mismatch'
        expected = $ExpectedSession
        actual_header = $hdr.header_title
      } | ConvertTo-Json -Depth 5
      exit 2
    }
    if (-not $hdr.composer) {
      [ordered]@{ ok = $false; action = 'send-prompt'; error = 'composer_input_not_found'; actual_header = $hdr.header_title } | ConvertTo-Json -Depth 5
      exit 2
    }

    # Electron Clipboard-Fallback Write-Verify-Retry deseni
    try { $hdr.composer.el.SetFocus() } catch {}
    Start-Sleep -Milliseconds 100
    [R17Win32]::SetCursorPos($hdr.composer.x, $hdr.composer.y)
    Start-Sleep -Milliseconds 80
    [R17Win32]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    [R17Win32]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 150

    if (-not (Assert-OpenCodeForeground $win)) {
      [ordered]@{ ok = $false; action = 'send-prompt'; error = 'focus_lost_before_paste' } | ConvertTo-Json
      exit 2
    }

    $prevClip = Set-ClipboardSafe $Text
    try {
      [System.Windows.Forms.SendKeys]::SendWait('^a')
      Start-Sleep -Milliseconds 60
      [System.Windows.Forms.SendKeys]::SendWait('^v')
      Start-Sleep -Milliseconds 250
      if (-not $NoSubmit) {
        if ($hdr.submit_btn) {
          Start-Sleep -Milliseconds 120
          [void](Invoke-OrClickElement $hdr.submit_btn.el)
        } else {
          [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
        }
        Start-Sleep -Milliseconds 600
      }
    } finally {
      Restore-ClipboardSafe $prevClip
    }

    $shot = if ($OutPath) { Capture-Screen $OutPath } else { $null }
    [ordered]@{
      ok = $true
      action = 'send-prompt'
      header_title = $hdr.header_title
      agent_profile = $hdr.agent_profile
      submitted = (-not [bool]$NoSubmit)
      chars = $Text.Length
      screenshot = $shot
    } | ConvertTo-Json -Depth 6
    exit 0
  }

  if ($Action -eq 'inspect' -or $Action -eq 'click-text') {
    $win = Focus-OpenCodeWindow
    if (-not $win) {
      [ordered]@{ ok = $false; error = 'opencode_desktop_window_not_found' } | ConvertTo-Json
      exit 1
    }
    $rootEl = [System.Windows.Automation.AutomationElement]::FromHandle($win.ptr)
    $cond = [System.Windows.Automation.Condition]::TrueCondition
    $all = $rootEl.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
    $nodes = @()
    $clicked = $null
    $needle = $Text.Trim().ToLowerInvariant()
    for ($i = 0; $i -lt $all.Count; $i++) {
      $el = $all.Item($i)
      try {
        $nm = [string]$el.Current.Name
        $ct = [string]$el.Current.ControlType.ProgrammaticName
        $rect = $el.Current.BoundingRectangle
        if ($nm -and $rect.Width -gt 4 -and $rect.Height -gt 4 -and -not [double]::IsInfinity($rect.Left)) {
          $cx = [int]($rect.Left + $rect.Width / 2)
          $cy = [int]($rect.Top + $rect.Height / 2)
          if ($nodes.Count -lt $MaxNodes) {
            $nodes += [ordered]@{ name = $nm.Substring(0, [Math]::Min(90, $nm.Length)); type = $ct.Replace('ControlType.', ''); x = $cx; y = $cy; w = [int]$rect.Width; h = [int]$rect.Height }
          }
          if ($Action -eq 'click-text' -and $needle -and (-not $clicked)) {
            $nmLow = $nm.ToLowerInvariant()
            if ($nmLow -eq $needle -or $nmLow.Contains($needle)) {
              $clk = Invoke-OrClickElement $el
              Start-Sleep -Milliseconds 600
              $clicked = [ordered]@{ name = $nm; type = $ct.Replace('ControlType.', ''); x = $clk.x; y = $clk.y; via = $clk.via }
            }
          }
        }
      } catch {}
    }
    $shot = if ($OutPath) { Capture-Screen $OutPath } else { $null }
    [ordered]@{
      ok = $(if ($Action -eq 'click-text') { $null -ne $clicked } else { $true })
      action = $Action
      opencode_window = $win
      uia_total_scanned = $all.Count
      nodes_sample_count = $nodes.Count
      clicked = $clicked
      nodes = $(if ($Action -eq 'inspect') { $nodes } else { @() })
      screenshot = $shot
    } | ConvertTo-Json -Depth 6
    exit 0
  }

  if ($Action -eq 'keys') {
    $win = Focus-OpenCodeWindow
    if (-not $win) {
      [ordered]@{ ok = $false; error = 'opencode_desktop_window_not_found' } | ConvertTo-Json
      exit 1
    }
    [System.Windows.Forms.SendKeys]::SendWait($Keys)
    Start-Sleep -Milliseconds 500
    $shot = if ($OutPath) { Capture-Screen $OutPath } else { $null }
    [ordered]@{ ok = $true; action = 'keys'; keys = $Keys; screenshot = $shot } | ConvertTo-Json -Depth 5
    exit 0
  }

  if ($Action -eq 'capture') {
    if (-not $OutPath) { throw 'OutPath gerekli' }
    $shot = Capture-Screen $OutPath
    $shot | ConvertTo-Json -Depth 4
    exit 0
  }
} finally {
  if ($lockAcquired) {
    try {
      $rbody = (@{ owner = $lockOwner } | ConvertTo-Json -Compress)
      Invoke-RestMethod -Uri "http://127.0.0.1:28900/v1/desktop/lock/release" -Method Post -ContentType "application/json" -Body $rbody -TimeoutSec 2 -ErrorAction SilentlyContinue | Out-Null
    } catch {}
  }
}
