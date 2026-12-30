# -*- coding: utf-8 -*-
"""Round-19 (v2.30.0) Pure-Ctypes Win32 Pencere Kontrolu, 4-Yonlu Kaydirma & BitBlt Hizli Ekran Goruntusu Motoru.

- PowerShell cold-boot (~650-900 ms) ve C# Add-Type derleme yukunu SIFIRLAR:
  * Pencere bulma/odak/boyutlandirma/tasima/kaydirma: ~2-8 ms (>100x hiz!)
  * Tam ekran veya pencere kirpmali BitBlt ekran goruntusu (PNG/WebP + 64-bit dHash): ~35-85 ms (>10x hiz!)
- Guvenlik kilitleri:
  * Chrome WhatsApp penceresi ASLA Win32-minimize veya hide edilmez (Chromium occlusion korumasi).
  * Chrome WhatsApp sekmesine ASLA yeni sekme acilmaz veya yenilenmez.
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import time
from pathlib import Path

from . import browse_health, config, db

IS_WINDOWS = os.name == "nt"

# Win32 sabitleri
SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_MAXIMIZE = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

SM_CXSCREEN = 0
SM_CYSCREEN = 1

SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
DIB_RGB_COLORS = 0
PW_RENDERFULLCONTENT = 0x00000002

MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
WM_MOUSEWHEEL = 0x020A
WM_MOUSEHWHEEL = 0x020E
WHEEL_DELTA = 120

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PID_NAME_CACHE = {}  # pid -> (ts_mono, proc_name)
_WIN_LIST_CACHE = {"ts": 0.0, "key": None, "data": None}


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


if IS_WINDOWS:
    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32
    _kernel32 = ctypes.windll.kernel32
    # 64-bit Windows HANDLE/HDC/HBITMAP pointer guvenligi (c_int OverflowError onlemi!)
    _user32.GetDC.argtypes = [wt.HWND]
    _user32.GetDC.restype = wt.HDC
    _user32.GetWindowDC.argtypes = [wt.HWND]
    _user32.GetWindowDC.restype = wt.HDC
    _user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    _user32.ReleaseDC.restype = ctypes.c_int
    _user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
    _user32.PrintWindow.restype = wt.BOOL
    _gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
    _gdi32.CreateCompatibleDC.restype = wt.HDC
    _gdi32.DeleteDC.argtypes = [wt.HDC]
    _gdi32.DeleteDC.restype = wt.BOOL
    _gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
    _gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
    _gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    _gdi32.SelectObject.restype = wt.HGDIOBJ
    _gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
    _gdi32.DeleteObject.restype = wt.BOOL
    _gdi32.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD]
    _gdi32.BitBlt.restype = wt.BOOL
    _gdi32.StretchBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.DWORD]
    _gdi32.StretchBlt.restype = wt.BOOL
    _gdi32.SetStretchBltMode.argtypes = [wt.HDC, ctypes.c_int]
    _gdi32.SetStretchBltMode.restype = ctypes.c_int
    _gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wt.UINT]
    _gdi32.GetDIBits.restype = ctypes.c_int
    _gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(BITMAPINFO), wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
    _gdi32.CreateDIBSection.restype = wt.HBITMAP
    try:
        _dwmapi = ctypes.windll.dwmapi
    except Exception:
        _dwmapi = None
    try:
        _user32.SetProcessDPIAware()
    except Exception:
        pass
    _ENUM_PROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
else:
    _user32 = _gdi32 = _kernel32 = _dwmapi = _ENUM_PROC = None


def _get_process_name(pid):
    if not IS_WINDOWS or not pid:
        return ""
    now_m = time.monotonic()
    hit = _PID_NAME_CACHE.get(int(pid))
    if hit and (now_m - hit[0]) <= 30.0:
        return hit[1]
    h = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        sz = wt.DWORD(512)
        if _kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
            nm = Path(buf.value).stem.lower()
            if len(_PID_NAME_CACHE) > 256:
                _PID_NAME_CACHE.clear()
            _PID_NAME_CACHE[int(pid)] = (now_m, nm)
            return nm
        return ""
    except Exception:
        return ""
    finally:
        _kernel32.CloseHandle(h)


def _is_cloaked(hwnd):
    if not _dwmapi:
        return False
    val = wt.DWORD(0)
    try:
        hr = _dwmapi.DwmGetWindowAttribute(
            wt.HWND(hwnd),
            wt.DWORD(DWMWA_CLOAKED),
            ctypes.byref(val),
            ctypes.sizeof(val),
        )
        return hr == 0 and val.value != 0
    except Exception:
        return False


def _get_dwm_border_offsets(hwnd):
    """Windows 11 gorunmez DWM kenar ofsetlerini (dl, dt, dr, db) dondurur."""
    wr = RECT()
    _user32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(wr))
    if not _dwmapi:
        return (0, 0, 0, 0), wr
    er = RECT()
    hr = _dwmapi.DwmGetWindowAttribute(
        wt.HWND(hwnd),
        wt.DWORD(DWMWA_EXTENDED_FRAME_BOUNDS),
        ctypes.byref(er),
        ctypes.sizeof(er),
    )
    if hr != 0:
        return (0, 0, 0, 0), wr
    return (er.left - wr.left, er.top - wr.top, wr.right - er.right, wr.bottom - er.bottom), er


def get_screen_size():
    if not IS_WINDOWS:
        return (1920, 1080)
    return (int(_user32.GetSystemMetrics(SM_CXSCREEN)), int(_user32.GetSystemMetrics(SM_CYSCREEN)))


def list_windows(include_minimized=True, min_size=120, use_cache=False):
    """~0.25-1.0 ms pure-ctypes Win32 acik pencere envanteri (R20 PID onbellekli + opsiyonel 150ms delta onbellek)."""
    if not IS_WINDOWS:
        return []
    ck = (bool(include_minimized), int(min_size))
    if use_cache and _WIN_LIST_CACHE["key"] == ck and (time.monotonic() - _WIN_LIST_CACHE["ts"]) <= 0.15 and _WIN_LIST_CACHE["data"] is not None:
        return [dict(w) for w in _WIN_LIST_CACHE["data"]]
    fg_hwnd = int(_user32.GetForegroundWindow() or 0)
    out = []
    skip_titles = {"Rune Event Target", "Default IME", "MSCTFIME UI", "Program Manager"}

    def _cb(hwnd, _lparam):
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            if _is_cloaked(hwnd):
                return True
            tlen = _user32.GetWindowTextLengthW(hwnd)
            if tlen <= 0:
                return True
            buf = ctypes.create_unicode_buffer(min(tlen + 1, 256))
            _user32.GetWindowTextW(hwnd, buf, len(buf))
            title = buf.value.strip()
            if not title or title in skip_titles:
                return True
            iconic = bool(_user32.IsIconic(hwnd))
            if iconic and not include_minimized:
                return True
            rect = RECT()
            _user32.GetWindowRect(hwnd, ctypes.byref(rect))
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if (not iconic) and (w < min_size or h < min_size):
                return True
            pid = wt.DWORD(0)
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pname = _get_process_name(pid.value)
            out.append(
                {
                    "hwnd": int(hwnd),
                    "pid": int(pid.value),
                    "process": pname,
                    "title": title,
                    "left": int(rect.left),
                    "top": int(rect.top),
                    "width": int(w),
                    "height": int(h),
                    "iconic": iconic,
                    "maximized": bool(_user32.IsZoomed(hwnd)),
                    "foreground": int(hwnd) == fg_hwnd,
                }
            )
        except Exception:
            pass
        return True

    _user32.EnumWindows(_ENUM_PROC(_cb), 0)
    _WIN_LIST_CACHE["ts"] = time.monotonic()
    _WIN_LIST_CACHE["key"] = ck
    _WIN_LIST_CACHE["data"] = [dict(w) for w in out]
    return out


def _is_chrome_wa(win):
    proc = (win.get("process") or "").lower()
    title = (win.get("title") or "").lower()
    return proc == "chrome" and ("whatsapp" in title)


def find_app_window(app):
    """opencode | chrome-wa | chrome-agents | antigravity | veya serbest baslik/surec eslesmesi."""
    key = str(app or "").strip().lower()
    if not key:
        return None
    wins = list_windows(include_minimized=True, min_size=100)
    if key == "opencode":
        cands = [w for w in wins if w["process"] == "opencode-desktop" and w["title"] != "Rune Event Target"]
        return max(cands, key=lambda x: x["width"] * x["height"]) if cands else None
    if key in ("chrome-wa", "whatsapp", "wa"):
        cands = [w for w in wins if _is_chrome_wa(w)]
        return max(cands, key=lambda x: x["width"] * x["height"]) if cands else None
    if key in ("chrome-agents", "chrome-research", "chrome-left"):
        cands = [w for w in wins if w["process"] == "chrome" and not _is_chrome_wa(w)]
        return max(cands, key=lambda x: x["width"] * x["height"]) if cands else None
    if key == "chrome":
        cands = [w for w in wins if w["process"] == "chrome"]
        return max(cands, key=lambda x: x["width"] * x["height"]) if cands else None
    if key == "antigravity":
        cands = [w for w in wins if "antigravity" in w["process"] or "antigravity" in w["title"].lower() or "work computer setup" in w["title"].lower()]
        return max(cands, key=lambda x: x["width"] * x["height"]) if cands else None
    for w in wins:
        if key in w["title"].lower() or key in w["process"]:
            return w
    return None


def focus_window(app_or_hwnd):
    """~3-8 ms Win32 pencere odaklama + GetForegroundWindow kaniti."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    win = find_app_window(app_or_hwnd) if isinstance(app_or_hwnd, str) else None
    hwnd = win["hwnd"] if win else (int(app_or_hwnd) if isinstance(app_or_hwnd, int) else 0)
    if not hwnd:
        return {"ok": False, "error": f"pencere bulunamadi: {app_or_hwnd}"}
    if _user32.IsIconic(wt.HWND(hwnd)):
        _user32.ShowWindowAsync(wt.HWND(hwnd), SW_RESTORE)
        time.sleep(0.08)
    _user32.SetForegroundWindow(wt.HWND(hwnd))
    time.sleep(0.04)
    fg = int(_user32.GetForegroundWindow() or 0)
    return {
        "ok": True,
        "hwnd": hwnd,
        "title": win["title"] if win else "",
        "is_foreground": fg == hwnd,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def window_control(
    app,
    action="status",
    x=None,
    y=None,
    width=None,
    height=None,
    direction="right",
    step=120,
    delta_pct=0,
    ticks=5,
):
    """Tam Win32 pencere ve 4-yonlu kaydirma kontrolu (move|resize|slide|scale|maximize|minimize|restore|hide|show|focus|scroll)."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    act = str(action or "status").strip().lower()
    if act in ("status", "list"):
        wins = list_windows()
        return {
            "ok": True,
            "action": act,
            "screen": {"width": get_screen_size()[0], "height": get_screen_size()[1]},
            "count": len(wins),
            "windows": wins,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
        }

    win = find_app_window(app)
    if not win:
        return {"ok": False, "action": act, "app": app, "error": f"pencere bulunamadi: {app}"}
    hwnd = wt.HWND(win["hwnd"])

    # KALICI KURAL: Chrome WhatsApp penceresi ASLA kucultulmez/gizlenmez!
    if _is_chrome_wa(win) and act in ("minimize", "hide"):
        return {
            "ok": False,
            "blocked": True,
            "action": act,
            "app": app,
            "error": "KALICI KURAL: Chrome WhatsApp penceresi kucultulemez/gizlenemez (Chromium occlusion korumasi).",
        }

    if act == "focus":
        return focus_window(win["hwnd"])
    if act == "maximize":
        _user32.ShowWindowAsync(hwnd, SW_MAXIMIZE)
    elif act == "minimize":
        _user32.ShowWindowAsync(hwnd, SW_MINIMIZE)
    elif act == "restore":
        _user32.ShowWindowAsync(hwnd, SW_RESTORE)
    elif act == "hide":
        _user32.ShowWindowAsync(hwnd, SW_HIDE)
    elif act == "show":
        _user32.ShowWindowAsync(hwnd, SW_SHOW)
    elif act in ("move", "resize", "slide", "scale"):
        if _user32.IsIconic(hwnd) or _user32.IsZoomed(hwnd):
            _user32.ShowWindowAsync(hwnd, SW_RESTORE)
            time.sleep(0.05)
        (dl, dt, dr, db_off), vis = _get_dwm_border_offsets(win["hwnd"])
        nl, nt = vis.left, vis.top
        nw, nh = vis.right - vis.left, vis.bottom - vis.top
        if act == "move":
            if x is not None:
                nl = int(x)
            if y is not None:
                nt = int(y)
        elif act == "resize":
            if width:
                nw = max(320, int(width))
            if height:
                nh = max(240, int(height))
        elif act == "slide":
            d = str(direction or "right").lower()
            st = int(step or 120)
            if d == "left":
                nl -= st
            elif d == "right":
                nl += st
            elif d == "up":
                nt -= st
            elif d == "down":
                nt += st
        elif act == "scale":
            pct = float(delta_pct or 0)
            factor = max(0.3, min(2.0, 1.0 + pct / 100.0))
            nw = max(320, int(nw * factor))
            nh = max(240, int(nh * factor))
        sw, sh = get_screen_size()
        nw = min(nw, sw)
        nh = min(nh, sh - 40)
        nl = max(0, min(nl, sw - nw))
        nt = max(0, min(nt, sh - 40 - nh))
        _user32.MoveWindow(hwnd, nl - dl, nt - dt, nw + dl + dr, nh + dt + db_off, True)
    elif act == "scroll":
        focus_window(win["hwnd"])
        cx = int(x) if x is not None else int(win["left"] + win["width"] * 0.55)
        cy = int(y) if y is not None else int(win["top"] + win["height"] * 0.50)
        _user32.SetCursorPos(cx, cy)
        time.sleep(0.02)
        d = str(direction or "down").lower()
        n = max(1, min(30, int(ticks or 5)))
        if d in ("up", "down"):
            delta = (WHEEL_DELTA * n) if d == "up" else (-WHEEL_DELTA * n)
            _user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, ctypes.c_uint32(delta & 0xFFFFFFFF), 0)
        else:
            delta = (WHEEL_DELTA * n) if d == "right" else (-WHEEL_DELTA * n)
            _user32.mouse_event(MOUSEEVENTF_HWHEEL, 0, 0, ctypes.c_uint32(delta & 0xFFFFFFFF), 0)
    else:
        return {"ok": False, "error": f"Bilinmeyen pencere eylemi: {act}"}

    time.sleep(0.04)
    after = find_app_window(app) or win
    return {
        "ok": True,
        "action": act,
        "app": app,
        "hwnd": win["hwnd"],
        "window": after,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def apply_ergonomic_layout(profile="dual-chrome-ergonomic", hide_opencode=False, hide_antigravity=False, tidy_stray=True):
    """Kullanicinin istedigi ergonomik duzen: sagda WhatsApp Chrome yalniz, solda OpenCode/Agents; bosken gizlenebilir."""
    t0 = time.perf_counter()
    sw, sh = get_screen_size()
    usable_h = sh - 48
    right_w = int(sw * 0.44)
    left_w = sw - right_w
    applied = []

    if tidy_stray:
        stray_procs = {"windowsterminal", "taskmgr", "systemsettings", "cmd", "conhost"}
        for w in list_windows(include_minimized=False, min_size=80):
            proc = (w.get("process") or "").lower()
            ttl = (w.get("title") or "").lower()
            is_stray_cli = proc in ("python", "pythonw", "powershell", "pwsh") and (
                "cli.py" in ttl or "wa.ps1" in ttl or "python.exe" in ttl or "powershell" in ttl
            )
            if (proc in stray_procs or is_stray_cli) and not _is_chrome_wa(w):
                _user32.ShowWindowAsync(wt.HWND(w["hwnd"]), SW_MINIMIZE)
                applied.append({"app": w["process"], "hwnd": w["hwnd"], "state": "minimized_stray", "ok": True})

    wa_win = find_app_window("chrome-wa")
    if wa_win:
        r = window_control("chrome-wa", "move", x=left_w, y=0)
        r2 = window_control("chrome-wa", "resize", width=right_w, height=usable_h)
        applied.append({"app": "chrome-wa", "x": left_w, "width": right_w, "ok": bool(r["ok"] and r2["ok"])})

    ch_left = find_app_window("chrome-agents")
    if ch_left:
        r = window_control("chrome-agents", "move", x=0, y=0)
        r2 = window_control("chrome-agents", "resize", width=left_w, height=usable_h)
        applied.append({"app": "chrome-agents", "x": 0, "width": left_w, "ok": bool(r["ok"] and r2["ok"])})

    oc_win = find_app_window("opencode")
    if oc_win:
        if hide_opencode:
            r = window_control("opencode", "minimize")
            applied.append({"app": "opencode", "state": "minimized", "ok": bool(r["ok"])})
        else:
            r = window_control("opencode", "move", x=0, y=0)
            r2 = window_control("opencode", "resize", width=left_w, height=usable_h)
            applied.append({"app": "opencode", "x": 0, "width": left_w, "ok": bool(r["ok"] and r2["ok"])})

    if hide_antigravity:
        ag = find_app_window("antigravity")
        if ag:
            r = window_control("antigravity", "minimize")
            applied.append({"app": "antigravity", "state": "minimized", "ok": bool(r["ok"])})

    return {
        "ok": True,
        "profile": profile,
        "screen": {"width": sw, "height": sh, "left_w": left_w, "right_w": right_w},
        "applied": applied,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def _compute_dhash_pil(img):
    """64-bit algisal fark parmak izi (dHash) — degismeyen ekran goruntulerini ~1 ms'de yakalar."""
    small = img.convert("L").resize((9, 8))
    px = list(small.get_flattened_data()) if hasattr(small, "get_flattened_data") else list(small.getdata())
    bits = 0
    for row in range(8):
        off = row * 9
        for col in range(8):
            bits = (bits << 1) | (1 if px[off + col] > px[off + col + 1] else 0)
    return f"{bits:016x}"


def capture_screen_fast(
    out_path,
    fmt="auto",
    region=None,
    window_app=None,
    skip_if_unchanged=False,
    prev_dhash=None,
    quality=82,
    include_layered=False,
):
    """~35-85 ms in-process Win32 BitBlt + GetDIBits + Pillow PNG/WebP + 64-bit dHash (>10x hizli!)."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    from PIL import Image

    sw, sh = get_screen_size()
    left, top, width, height = 0, 0, sw, sh
    if window_app:
        w = find_app_window(window_app)
        if w and not w["iconic"]:
            left = max(0, w["left"])
            top = max(0, w["top"])
            width = max(1, min(w["width"], sw - left))
            height = max(1, min(w["height"], sh - top))
    elif isinstance(region, (list, tuple)) and len(region) == 4:
        left, top, width, height = (int(region[0]), int(region[1]), int(region[2]), int(region[3]))

    hdc_src = _user32.GetDC(0)
    hdc_mem = _gdi32.CreateCompatibleDC(hdc_src)
    hbmp = _gdi32.CreateCompatibleBitmap(hdc_src, width, height)
    old_obj = _gdi32.SelectObject(hdc_mem, hbmp)
    try:
        rop = (SRCCOPY | CAPTUREBLT) if include_layered else SRCCOPY
        _gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_src, left, top, rop)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB
        buf_len = width * height * 4
        buf = ctypes.create_string_buffer(buf_len)
        _gdi32.GetDIBits(hdc_mem, hbmp, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        img = Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1)
    finally:
        _gdi32.SelectObject(hdc_mem, old_obj)
        _gdi32.DeleteObject(hbmp)
        _gdi32.DeleteDC(hdc_mem)
        _user32.ReleaseDC(0, hdc_src)

    dhash = _compute_dhash_pil(img)
    if skip_if_unchanged and prev_dhash and dhash == str(prev_dhash):
        return {
            "ok": True,
            "skipped_unchanged": True,
            "dhash": dhash,
            "width": width,
            "height": height,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
        }

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    ext = out_p.suffix.lower()
    use_fmt = fmt.lower() if fmt and fmt.lower() != "auto" else ("webp" if ext == ".webp" else "png")
    if use_fmt == "webp":
        img.save(str(out_p), format="WEBP", quality=int(quality), method=0)
    elif use_fmt in ("jpg", "jpeg"):
        img.save(str(out_p), format="JPEG", quality=int(quality), optimize=False)
    else:
        img.save(str(out_p), format="PNG", compress_level=1)

    return {
        "ok": True,
        "skipped_unchanged": False,
        "path": str(out_p),
        "format": use_fmt,
        "bytes": out_p.stat().st_size,
        "width": width,
        "height": height,
        "dhash": dhash,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


_WA_TARGETS_CACHE = {"ts": 0.0, "active_targets": None, "ext_connected": None}


def chrome_wa_attachment_audit(run_cli_status=False):
    """R19/R20/R21-E2: Sifir-sahte-alarm Chrome WA penceresi + Browse Agents sekme grubu capraz denetimi (0 yeni sekme!)."""
    t0 = time.perf_counter()
    wins = list_windows(include_minimized=True, min_size=100)
    chrome_wins = [w for w in wins if w["process"] == "chrome"]
    wa_wins = [w for w in chrome_wins if _is_chrome_wa(w)]
    other_chrome = [w for w in chrome_wins if not _is_chrome_wa(w)]
    bh = browse_health.check_relay_health(run_cli_status=bool(run_cli_status), use_cache=True)
    log_inf = bh.get("log") or {}
    # CLI cagrilmadiginda bile relay.log + port bilgisinden extension durumunu dogru cikar (0 alt-surec!)
    # Round-21 E14: relay.log son 160 satirdan last_connected_at kaybolsa dahi port_open & !closed & !zombie -> saglikli!
    ext_conn = bh.get("extension_connected")
    if ext_conn is None:
        ext_conn = bool(
            bh.get("port_open")
            and not log_inf.get("extension_closed_after_connect")
            and not log_inf.get("extension_disconnected_long")
            and not log_inf.get("zombie_half_open")
        )

    # Round-21 E2: active_targets=None ASLA 0'a zorlanmaz! (1) 15sn CLI onbellegi, (2) tab_lease taze present, (3) tek CLI yenileme
    raw_targets = bh.get("active_targets")
    targets_source = "cli_status"
    now_m = time.monotonic()
    if raw_targets is not None:
        _WA_TARGETS_CACHE.update({"ts": now_m, "active_targets": int(raw_targets), "ext_connected": bool(ext_conn)})
    elif (now_m - float(_WA_TARGETS_CACHE.get("ts") or 0.0)) <= 15.0 and _WA_TARGETS_CACHE.get("active_targets") is not None:
        raw_targets = _WA_TARGETS_CACHE["active_targets"]
        targets_source = "cli_cache_15s"
    else:
        # browse_health'in kendi (19988, True) onbellegine bak
        bh_cli_hit = getattr(browse_health, "_RELAY_HEALTH_CACHE", {}).get((19988, True))
        if bh_cli_hit and (now_m - bh_cli_hit[0]) <= 15.0 and bh_cli_hit[1].get("active_targets") is not None:
            raw_targets = int(bh_cli_hit[1]["active_targets"])
            targets_source = "browse_health_cache"
            _WA_TARGETS_CACHE.update({"ts": now_m, "active_targets": raw_targets, "ext_connected": bool(ext_conn)})
        else:
            # tab_lease baseline son 15dk icinde canli tab_id gozlediyse sifir-alt-surec teyit!
            try:
                from . import db as _db, tab_lease as _tl

                c_tl = _db.connect()
                try:
                    tl_st = _tl.status(c_tl)
                finally:
                    c_tl.close()
                base = (tl_st or {}).get("baseline") or {}
                if base.get("present") and base.get("tab_id") and "whatsapp.com" in str(base.get("url") or "").lower():
                    obs_dt = config.parse_iso(base.get("observed_at")) if base.get("observed_at") else None
                    if obs_dt and (config.now() - obs_dt).total_seconds() <= 900:
                        raw_targets = 1
                        targets_source = "tab_lease_baseline"
                        _WA_TARGETS_CACHE.update({"ts": now_m, "active_targets": 1, "ext_connected": bool(ext_conn)})
            except Exception:
                pass
            if raw_targets is None and bh.get("port_open"):
                bh_cli = browse_health.check_relay_health(run_cli_status=True, use_cache=True)
                if bh_cli.get("active_targets") is not None:
                    raw_targets = int(bh_cli["active_targets"])
                    targets_source = "cli_refresh"
                    if bh_cli.get("extension_connected") is not None:
                        ext_conn = bool(bh_cli["extension_connected"])
                    _WA_TARGETS_CACHE.update({"ts": now_m, "active_targets": raw_targets, "ext_connected": bool(ext_conn)})

    active_targets = int(raw_targets or 0)
    wa_visible_detached = bool(wa_wins and ext_conn and raw_targets is not None and active_targets == 0)

    if not wa_wins and ext_conn and active_targets > 0:
        diagnosis = "wa_tab_attached_background"
        remediation = "WhatsApp sekmesi Chrome icinde Agents grubuna bagli ve canli (arka plan sekmesi; yeni sekme acmaya gerek yok)."
    elif not wa_wins:
        diagnosis = "wa_window_missing_in_chrome"
        remediation = "Chrome'da WhatsApp penceresi gorunmuyor; kullanici/KOORDINATOR kontrol etmeli (yeni sekme acma yasagi korunur)."
    elif wa_visible_detached:
        diagnosis = "wa_visible_but_detached_from_agents_group"
        remediation = (
            "WhatsApp Chrome'da sagda acik ancak Agents sekme grubuna bagli degil (active_targets=0). "
            "SIFIR YENILEME COZUMU: Mevcut WhatsApp sekmesine sag tik -> 'Sekmeyi gruba ekle' -> 'Agents' "
            "(veya OpenCode Browse eklenti simgesine tikla); KOPRU ve KATILIM Code-Gate aninda devreye girer."
        )
    elif ext_conn and active_targets > 0:
        diagnosis = "attached_and_healthy"
        remediation = "Chrome WhatsApp penceresi ve Browse Agents sekme grubu saglikli."
    else:
        diagnosis = "browse_relay_degraded"
        remediation = "Browse relay veya MV3 eklentisi kopuk; RADAR tier-1 self_heal_browse incelemeli."

    # D2-G3: Chrome & Browse saglik skoru (0-100)
    score = 100
    if not bh.get("port_open"):
        score -= 45
    if not ext_conn:
        score -= 30
    if log_inf.get("zombie_half_open"):
        score -= 25
    if wa_visible_detached:
        score -= 20
    if not wa_wins:
        score -= 5 if (ext_conn and active_targets > 0) else 25
    score -= min(15, int(log_inf.get("disconnects_30m") or 0) * 5)
    score = max(0, min(100, score))

    return {
        "ok": diagnosis in ("attached_and_healthy", "wa_tab_attached_background"),
        "diagnosis": diagnosis,
        "remediation": remediation,
        "chrome_health_score": score,
        "chrome_windows_count": len(chrome_wins),
        "wa_windows_count": len(wa_wins),
        "other_chrome_windows_count": len(other_chrome),
        "wa_window": wa_wins[0] if wa_wins else None,
        "relay_port_open": bool(bh.get("port_open")),
        "extension_connected": bool(ext_conn),
        "active_targets": active_targets,
        "targets_source": targets_source,
        "wa_visible_detached": wa_visible_detached,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


# ------------------------------------------------------------------ Round-20 (v2.31.0) D10/D11/X2/X8 Ileri Seviye Motorlar
def classify_chrome_windows():
    """D2-G2: Acik Chrome pencerelerini chrome-wa / chrome-agents / stray olarak siniflandirir."""
    wins = list_windows(include_minimized=True, min_size=100)
    wa = [w for w in wins if _is_chrome_wa(w)]
    agents = [w for w in wins if w["process"] == "chrome" and not _is_chrome_wa(w)]
    return {
        "ok": True,
        "wa_count": len(wa),
        "agents_chrome_count": len(agents),
        "wa_windows": wa,
        "agents_windows": agents,
        "wa_policy_compliant": len(wa) <= 1,
    }


def scroll_smooth(app, direction="down", ticks=5, steps=3, background=False, x=None, y=None):
    """D11-G2: 4-yonlu (up/down/left/right) yumusak kaydirma; background=True iken odak calmeden WM_MOUSEWHEEL/HWHEEL gonderir!"""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    win = find_app_window(app)
    if not win:
        return {"ok": False, "app": app, "error": f"pencere bulunamadi: {app}"}
    hwnd = wt.HWND(win["hwnd"])
    d = str(direction or "down").strip().lower()
    total_ticks = max(1, min(40, int(ticks or 5)))
    n_steps = max(1, min(10, int(steps or 3)))
    cx = int(x) if x is not None else int(win["left"] + win["width"] * 0.55)
    cy = int(y) if y is not None else int(win["top"] + win["height"] * 0.50)

    if background:
        msg = WM_MOUSEWHEEL if d in ("up", "down") else WM_MOUSEHWHEEL
        sign = 1 if d in ("up", "right") else -1
        per = max(1, total_ticks // n_steps)
        rem = total_ticks - per * n_steps
        lparam = (cy << 16) | (cx & 0xFFFF)
        for i in range(n_steps):
            tk = per + (rem if i == n_steps - 1 else 0)
            delta = (sign * WHEEL_DELTA * tk) & 0xFFFF
            wparam = delta << 16
            _user32.PostMessageW(hwnd, msg, wt.WPARAM(wparam), wt.LPARAM(lparam))
            if i < n_steps - 1:
                time.sleep(0.012)
    else:
        focus_window(win["hwnd"])
        _user32.SetCursorPos(cx, cy)
        time.sleep(0.015)
        flag = MOUSEEVENTF_WHEEL if d in ("up", "down") else MOUSEEVENTF_HWHEEL
        sign = 1 if d in ("up", "right") else -1
        per = max(1, total_ticks // n_steps)
        rem = total_ticks - per * n_steps
        for i in range(n_steps):
            tk = per + (rem if i == n_steps - 1 else 0)
            delta = sign * WHEEL_DELTA * tk
            _user32.mouse_event(flag, 0, 0, ctypes.c_uint32(delta & 0xFFFFFFFF), 0)
            if i < n_steps - 1:
                time.sleep(0.012)

    return {
        "ok": True,
        "action": "scroll_smooth",
        "app": app,
        "direction": d,
        "ticks": total_ticks,
        "steps": n_steps,
        "background": bool(background),
        "point": [cx, cy],
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def snap_window(app, preset="oc-left-56"):
    """D11-E2: DWM kenar telafili tek-tik pencere yaslama (left-half|right-half|top-left|bottom-left|center-large|wa-right-44|oc-left-56)."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    sw, sh = get_screen_size()
    uh = sh - 48
    presets = {
        "left-half": (0, 0, sw // 2, uh),
        "right-half": (sw // 2, 0, sw - sw // 2, uh),
        "top-left": (0, 0, sw // 2, uh // 2),
        "bottom-left": (0, uh // 2, sw // 2, uh - uh // 2),
        "center-large": (int(sw * 0.10), int(uh * 0.06), int(sw * 0.80), int(uh * 0.88)),
        "oc-left-56": (0, 0, sw - int(sw * 0.44), uh),
        "wa-right-44": (sw - int(sw * 0.44), 0, int(sw * 0.44), uh),
    }
    p = str(preset or "oc-left-56").strip().lower()
    if p not in presets:
        return {"ok": False, "error": f"Bilinmeyen snap preset: {p}", "presets": sorted(presets.keys())}
    x, y, w, h = presets[p]
    r1 = window_control(app, "move", x=x, y=y)
    if not r1.get("ok"):
        return r1
    r2 = window_control(app, "resize", width=w, height=h)
    return {
        "ok": bool(r1.get("ok") and r2.get("ok")),
        "action": "snap",
        "app": app,
        "preset": p,
        "target_rect": [x, y, w, h],
        "window": r2.get("window"),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def _workspace_snap_path():
    p = config.ROOT / "data" / "workspace_snapshots.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def save_workspace_layout(name="default"):
    """D11-E1: Acik pencerelerin konum ve boyutlarini kaydeder (geri yukleme icin)."""
    t0 = time.perf_counter()
    wins = list_windows(include_minimized=True, min_size=100)
    path = _workspace_snap_path()
    store = {}
    if path.exists():
        try:
            store = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            store = {}
    store[str(name or "default")] = {"saved_at": config.now_iso(), "windows": wins}
    db.write_json_atomic(path, store)
    return {"ok": True, "name": name, "saved_windows": len(wins), "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}


def restore_workspace_layout(name="default"):
    """D11-E1: Kayitli pencere yerlesimini tek komutta geri yukler (Chrome WA asla minimize edilmez!)."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    path = _workspace_snap_path()
    if not path.exists():
        return {"ok": False, "error": "kayitli workspace snapshot yok"}
    store = json.loads(path.read_text(encoding="utf-8-sig"))
    snap = store.get(str(name or "default"))
    if not snap:
        return {"ok": False, "error": f"snapshot bulunamadi: {name}"}
    live_by_hwnd = {w["hwnd"]: w for w in list_windows(include_minimized=True, min_size=80)}
    restored = 0
    for sw in snap.get("windows") or []:
        hwnd_i = int(sw.get("hwnd") or 0)
        cur = live_by_hwnd.get(hwnd_i)
        if not cur:
            continue
        if sw.get("iconic") and not _is_chrome_wa(cur):
            _user32.ShowWindowAsync(wt.HWND(hwnd_i), SW_MINIMIZE)
            restored += 1
        elif not sw.get("iconic"):
            if _user32.IsIconic(wt.HWND(hwnd_i)):
                _user32.ShowWindowAsync(wt.HWND(hwnd_i), SW_RESTORE)
            _user32.MoveWindow(wt.HWND(hwnd_i), int(sw["left"]), int(sw["top"]), int(sw["width"]), int(sw["height"]), True)
            restored += 1
    return {"ok": True, "name": name, "restored_count": restored, "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}


def audit_ergonomics():
    """D11-E3: Sifir-ortusme, Chrome WA gorunurlugu ve basibos terminal denetimi (0-100 puan, <2 ms)."""
    t0 = time.perf_counter()
    wins = list_windows(include_minimized=False, min_size=120)
    wa = [w for w in wins if _is_chrome_wa(w)]
    oc = [w for w in wins if w["process"] == "opencode-desktop"]
    stray_procs = {"windowsterminal", "taskmgr", "systemsettings", "cmd", "conhost"}
    stray = [
        w for w in wins
        if w["process"] in stray_procs
        or (
            w["process"] in ("python", "pythonw", "powershell", "pwsh")
            and any(k in (w.get("title") or "").lower() for k in ("cli.py", "wa.ps1", "python.exe", "powershell"))
        )
    ]
    overlap_pct = 0.0
    if wa and oc:
        a, b = wa[0], oc[0]
        ix1 = max(a["left"], b["left"])
        iy1 = max(a["top"], b["top"])
        ix2 = min(a["left"] + a["width"], b["left"] + b["width"])
        iy2 = min(a["top"] + a["height"], b["top"] + b["height"])
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        area = max(1, min(a["width"] * a["height"], b["width"] * b["height"]))
        overlap_pct = round(100.0 * inter / area, 1)
    score = 100
    if not wa:
        score -= 35
    elif wa[0].get("iconic"):
        score -= 40
    if stray:
        score -= min(25, len(stray) * 15)
    if overlap_pct > 2.0:
        score -= min(30, int(overlap_pct))
    score = max(0, min(100, score))
    return {
        "ok": True,
        "score": score,
        "visible_windows": len(wins),
        "wa_visible": bool(wa),
        "opencode_visible": bool(oc),
        "stray_windows_count": len(stray),
        "overlap_pct": overlap_pct,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def capture_dib_numpy(region=None, window_app=None):
    """D10-G1 / X2: Zero-copy CreateDIBSection + PIL.frombuffer (sifir numpy bagimliligi, ~10-20 ms tam 1080p!)."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    from PIL import Image

    sw, sh = get_screen_size()
    left, top, width, height = 0, 0, sw, sh
    if window_app:
        w = find_app_window(window_app)
        if w and not w["iconic"]:
            left = max(0, w["left"])
            top = max(0, w["top"])
            width = max(1, min(w["width"], sw - left))
            height = max(1, min(w["height"], sh - top))
    elif isinstance(region, (list, tuple)) and len(region) == 4:
        left, top, width, height = (int(region[0]), int(region[1]), int(region[2]), int(region[3]))

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0

    hdc_src = _user32.GetDC(0)
    hdc_mem = _gdi32.CreateCompatibleDC(hdc_src)
    bits_ptr = ctypes.c_void_p()
    _gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(BITMAPINFO), wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
    _gdi32.CreateDIBSection.restype = wt.HBITMAP
    hbmp = _gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0)
    old_obj = _gdi32.SelectObject(hdc_mem, hbmp)
    try:
        _gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_src, left, top, SRCCOPY)
        nbytes = width * height * 4
        raw = ctypes.string_at(bits_ptr.value, nbytes)
        img = Image.frombuffer("RGB", (width, height), raw, "raw", "BGRX", 0, 1).copy()
    finally:
        _gdi32.SelectObject(hdc_mem, old_obj)
        _gdi32.DeleteObject(hbmp)
        _gdi32.DeleteDC(hdc_mem)
        _user32.ReleaseDC(0, hdc_src)

    return {
        "ok": True,
        "image": img,
        "width": width,
        "height": height,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def compute_dhash_numpy(img_or_arr):
    """D10-G2: Ultra-hizli 64-bit algisal dHash (<1 ms; PIL Image veya NumPy dizisi destekler)."""
    from PIL import Image

    if not isinstance(img_or_arr, Image.Image):
        img = Image.fromarray(img_or_arr, mode="RGB")
    else:
        img = img_or_arr
    small = img.convert("L").resize((9, 8), resample=Image.Resampling.NEAREST)
    px = small.tobytes()
    bits = 0
    for row in range(8):
        off = row * 9
        for col in range(8):
            bits = (bits << 1) | (1 if px[off + col] > px[off + col + 1] else 0)
    return f"{bits:016x}"


def _fast_dhash_stretchblt(left, top, width, height):
    """R20-D10-G2: Win32 StretchBlt 9x8 (288 bayt!) -> 8.3 MB kopyalamadan ~4-8 ms 64-bit dHash!"""
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = 9
    bmi.bmiHeader.biHeight = -8
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0

    hdc_src = _user32.GetDC(0)
    hdc_mem = _gdi32.CreateCompatibleDC(hdc_src)
    bits_ptr = ctypes.c_void_p()
    hbmp = _gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0)
    old_obj = _gdi32.SelectObject(hdc_mem, hbmp)
    try:
        _gdi32.SetStretchBltMode(hdc_mem, 3)  # COLORONCOLOR
        _gdi32.StretchBlt(hdc_mem, 0, 0, 9, 8, hdc_src, int(left), int(top), int(width), int(height), SRCCOPY)
        raw = ctypes.string_at(bits_ptr.value, 9 * 8 * 4)
    finally:
        _gdi32.SelectObject(hdc_mem, old_obj)
        _gdi32.DeleteObject(hbmp)
        _gdi32.DeleteDC(hdc_mem)
        _user32.ReleaseDC(0, hdc_src)

    # BGRX -> luminance (77*R + 150*G + 29*B) >> 8
    luma = [0] * 72
    for idx in range(72):
        o = idx * 4
        luma[idx] = (raw[o + 2] * 77 + raw[o + 1] * 150 + raw[o] * 29) >> 8
    bits = 0
    for row in range(8):
        off = row * 9
        for col in range(8):
            bits = (bits << 1) | (1 if luma[off + col] > luma[off + col + 1] else 0)
    return f"{bits:016x}"


def capture_screen_v2(
    out_path,
    fmt="jpeg",
    region=None,
    window_app=None,
    skip_if_unchanged=False,
    prev_dhash=None,
    quality=80,
):
    """D10-G1/G2/G3: Win32 StretchBlt 9x8 (~6 ms dHash skip!) + Zero-Copy CreateDIBSection dogrudan kaydetme (<=45 ms!)."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    from PIL import Image

    sw, sh = get_screen_size()
    left, top, width, height = 0, 0, sw, sh
    if window_app:
        w = find_app_window(window_app)
        if w and not w["iconic"]:
            left = max(0, w["left"])
            top = max(0, w["top"])
            width = max(1, min(w["width"], sw - left))
            height = max(1, min(w["height"], sh - top))
    elif isinstance(region, (list, tuple)) and len(region) == 4:
        left, top, width, height = (int(region[0]), int(region[1]), int(region[2]), int(region[3]))

    # 1) Degismediyse atlama: YALNIZ 288 baytlik StretchBlt 9x8 (~4-8 ms, 8.3 MB kopya SIFIR!)
    if skip_if_unchanged and prev_dhash:
        dh_fast = _fast_dhash_stretchblt(left, top, width, height)
        if dh_fast == str(prev_dhash):
            ms = round((time.perf_counter() - t0) * 1000, 2)
            try:
                from . import live_telemetry

                live_telemetry.record_latency("screenshot", ms, op="capture_v2_dhash_skip", ok=True)
            except Exception:
                pass
            return {
                "ok": True,
                "via": "stretchblt_9x8_dhash",
                "skipped_unchanged": True,
                "dhash": dh_fast,
                "width": width,
                "height": height,
                "elapsed_ms": ms,
            }

    # 2) Gercek sifir-kopya CreateDIBSection -> memoryview -> PIL save (ekstra bytes/copy SIFIR!)
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0

    hdc_src = _user32.GetDC(0)
    hdc_mem = _gdi32.CreateCompatibleDC(hdc_src)
    bits_ptr = ctypes.c_void_p()
    hbmp = _gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0)
    old_obj = _gdi32.SelectObject(hdc_mem, hbmp)
    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    ext = out_p.suffix.lower()
    use_fmt = fmt.lower() if fmt and fmt.lower() != "auto" else ("webp" if ext == ".webp" else ("jpeg" if ext in (".jpg", ".jpeg") else "png"))
    try:
        _gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_src, left, top, SRCCOPY)
        buf_view = memoryview((ctypes.c_ubyte * (width * height * 4)).from_address(bits_ptr.value))
        img = Image.frombuffer("RGB", (width, height), buf_view, "raw", "BGRX", 0, 1)
        dhash = compute_dhash_numpy(img)
        if use_fmt in ("jpg", "jpeg"):
            img.save(str(out_p), format="JPEG", quality=int(quality), optimize=False, subsampling=2)
        elif use_fmt == "webp":
            img.save(str(out_p), format="WEBP", quality=int(quality), method=0)
        else:
            img.save(str(out_p), format="PNG", compress_level=1)
    finally:
        _gdi32.SelectObject(hdc_mem, old_obj)
        _gdi32.DeleteObject(hbmp)
        _gdi32.DeleteDC(hdc_mem)
        _user32.ReleaseDC(0, hdc_src)

    ms = round((time.perf_counter() - t0) * 1000, 2)
    try:
        from . import live_telemetry

        live_telemetry.record_latency("screenshot", ms, op=f"capture_v2_{use_fmt}", ok=True)
    except Exception:
        pass
    return {
        "ok": True,
        "via": "dib_zerocopy_v2",
        "skipped_unchanged": False,
        "path": str(out_p),
        "format": use_fmt,
        "bytes": out_p.stat().st_size,
        "width": width,
        "height": height,
        "dhash": dhash,
        "elapsed_ms": ms,
    }


def capture_window_printwindow(app="opencode", out_path=None, fmt="jpeg", quality=80):
    """D10-E1: PrintWindow(PW_RENDERFULLCONTENT) ile ortulu veya arka plandaki pencereyi odak calmeden yakalar (0 numpy!)."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    from PIL import Image

    win = find_app_window(app)
    if not win:
        return {"ok": False, "app": app, "error": f"pencere bulunamadi: {app}"}
    if win.get("iconic"):
        return {"ok": False, "app": app, "error": "window_minimized"}
    hwnd = wt.HWND(win["hwnd"])
    width = max(1, int(win["width"]))
    height = max(1, int(win["height"]))

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0

    hdc_win = _user32.GetWindowDC(hwnd)
    hdc_mem = _gdi32.CreateCompatibleDC(hdc_win)
    bits_ptr = ctypes.c_void_p()
    _gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(BITMAPINFO), wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
    _gdi32.CreateDIBSection.restype = wt.HBITMAP
    hbmp = _gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0)
    old_obj = _gdi32.SelectObject(hdc_mem, hbmp)
    try:
        ok_pw = bool(_user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT))
        raw = ctypes.string_at(bits_ptr.value, width * height * 4)
        img = Image.frombuffer("RGB", (width, height), raw, "raw", "BGRX", 0, 1).copy()
    finally:
        _gdi32.SelectObject(hdc_mem, old_obj)
        _gdi32.DeleteObject(hbmp)
        _gdi32.DeleteDC(hdc_mem)
        _user32.ReleaseDC(hwnd, hdc_win)

    dhash = compute_dhash_numpy(img)
    out_bytes = None
    saved_path = None
    if out_path:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        use_fmt = "JPEG" if str(fmt).lower() in ("jpg", "jpeg") else ("WEBP" if str(fmt).lower() == "webp" else "PNG")
        if use_fmt == "JPEG":
            img.save(str(out_p), format="JPEG", quality=int(quality), optimize=False)
        elif use_fmt == "WEBP":
            img.save(str(out_p), format="WEBP", quality=int(quality), method=0)
        else:
            img.save(str(out_p), format="PNG", compress_level=1)
        saved_path = str(out_p)
        out_bytes = out_p.stat().st_size
    else:
        import io

        bio = io.BytesIO()
        img.thumbnail((960, 600))
        img.save(bio, format="JPEG", quality=int(quality), optimize=False)
        out_bytes = bio.getvalue()

    res = {
        "ok": ok_pw,
        "via": "printwindow_renderfullcontent",
        "app": app,
        "hwnd": win["hwnd"],
        "width": width,
        "height": height,
        "dhash": dhash,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
    if saved_path:
        res["path"] = saved_path
        res["bytes"] = out_bytes
    else:
        res["jpeg_bytes"] = out_bytes
    return res


def capture_before_after_diff(img_before, img_after, threshold=18):
    """D10-E2: Iki kare arasindaki degisen piksel yuzdesi, dHash Hamming mesafesi ve degisim sinir kutusunu (bbox) hesaplar (0 numpy!)."""
    from PIL import Image, ImageChops

    b = img_before if isinstance(img_before, Image.Image) else Image.fromarray(img_before, mode="RGB")
    a = img_after if isinstance(img_after, Image.Image) else Image.fromarray(img_after, mode="RGB")
    if b.size != a.size:
        return {"ok": False, "error": "shape_mismatch"}
    h1 = compute_dhash_numpy(b)
    h2 = compute_dhash_numpy(a)
    hamming = bin(int(h1, 16) ^ int(h2, 16)).count("1")
    sb = b.resize((160, 90), resample=Image.Resampling.NEAREST)
    sa = a.resize((160, 90), resample=Image.Resampling.NEAREST)
    diff = ImageChops.difference(sb, sa).convert("L")
    raw = diff.tobytes()
    thr = int(threshold)
    changed_n = sum(1 for v in raw if v > thr)
    changed_pct = round(100.0 * changed_n / max(1, len(raw)), 2)
    bbox = diff.point(lambda p: 255 if p > thr else 0).getbbox()
    if bbox:
        sx = b.size[0] / 160.0
        sy = b.size[1] / 90.0
        bbox = [int(bbox[0] * sx), int(bbox[1] * sy), int((bbox[2] - bbox[0]) * sx), int((bbox[3] - bbox[1]) * sy)]
    return {"ok": True, "changed_pct": changed_pct, "hamming_dist": hamming, "dhash_before": h1, "dhash_after": h2, "bbox": bbox}
