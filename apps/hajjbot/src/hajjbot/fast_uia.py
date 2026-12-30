# -*- coding: utf-8 -*-
"""Round-20 (v2.31.0) In-Process Python IUIAutomation Motoru (fast_uia.py — D1 / X1 / OC-1).

- PowerShell + .NET UIA soguk-baslangicini (~1,421 ms) TAMAMEN SIFIRLAR!
- comtypes + UIAutomationCore.dll (IUIAutomation + CacheRequest + FindAllBuildCache +
  AutomationElementMode_None + InvokePattern) ile OpenCode Desktop Electron arayuzunu
  in-process ~15-55 ms (>25x hiz!) icinde dogrular, inceler ve kontrol eder.
- Guvenlik:
  * Chrome WhatsApp penceresine ASLA dokunmaz / kucultmez.
  * Metin enjeksiyonunda GetForegroundWindow() cift dogrulamasi + Win32 pano yedekle/geri-yukle kullanir.
"""

import ctypes
import ctypes.wintypes as wt
import os
import threading
import time

from . import fast_win32

IS_WINDOWS = os.name == "nt"

# Windows UIA Property & Pattern IDs
UIA_NamePropertyId = 30005
UIA_AutomationIdPropertyId = 30011
UIA_ControlTypePropertyId = 30003
UIA_BoundingRectanglePropertyId = 30001
UIA_IsOffscreenPropertyId = 30022

UIA_ButtonControlTypeId = 50000
UIA_ComboBoxControlTypeId = 50003
UIA_EditControlTypeId = 50004
UIA_MenuItemControlTypeId = 50011
UIA_TabItemControlTypeId = 50019

UIA_InvokePatternId = 10000
UIA_ValuePatternId = 10002

TreeScope_Element = 0x1
TreeScope_Children = 0x2
TreeScope_Descendants = 0x4
TreeScope_Subtree = 0x7

AutomationElementMode_None = 0
AutomationElementMode_Full = 1

_TLS = threading.local()
_UIA_MOD = None
_UIA_MOD_LOCK = threading.Lock()


def _get_uia():
    """Thread-local IUIAutomation singleton (COM STA/MTA uyumlu, <0.2 ms tekrar erisim)."""
    global _UIA_MOD
    if not IS_WINDOWS:
        return None, None
    inst = getattr(_TLS, "uia", None)
    if inst is not None and _UIA_MOD is not None:
        return inst, _UIA_MOD
    import comtypes
    import comtypes.client

    try:
        comtypes.CoInitialize()
    except Exception:
        pass
    with _UIA_MOD_LOCK:
        if _UIA_MOD is None:
            _UIA_MOD = comtypes.client.GetModule("UIAutomationCore.dll")
    uia = comtypes.client.CreateObject(
        "{ff48dba4-60ef-4201-aa87-54103eef594e}",
        interface=_UIA_MOD.IUIAutomation,
    )
    _TLS.uia = uia
    return uia, _UIA_MOD


def _safe_rect(val):
    """UIA BoundingRectangle (tuple/array/RECT) -> [left, top, width, height] veya None."""
    try:
        if hasattr(val, "left") and hasattr(val, "right"):
            w = float(val.right) - float(val.left)
            h = float(val.bottom) - float(val.top)
            if w > 0 and h > 0:
                return [int(val.left), int(val.top), int(w), int(h)]
            return None
        if isinstance(val, (tuple, list)) and len(val) == 4:
            l, t, w, h = [float(x) for x in val]
            if w > 0 and h > 0 and abs(l) < 100000:
                return [int(l), int(t), int(w), int(h)]
    except Exception:
        pass
    return None


def _build_cache_request(uia, include_patterns=False):
    cr = uia.CreateCacheRequest()
    cr.AddProperty(UIA_NamePropertyId)
    cr.AddProperty(UIA_AutomationIdPropertyId)
    cr.AddProperty(UIA_ControlTypePropertyId)
    cr.AddProperty(UIA_BoundingRectanglePropertyId)
    cr.TreeScope = TreeScope_Element
    if include_patterns:
        cr.AddPattern(UIA_InvokePatternId)
        cr.AutomationElementMode = AutomationElementMode_Full
    else:
        cr.AutomationElementMode = AutomationElementMode_None
    return cr


def _or_conditions(uia, conds):
    if not conds:
        return uia.CreateTrueCondition()
    cur = conds[0]
    for nxt in conds[1:]:
        cur = uia.CreateOrCondition(cur, nxt)
    return cur


def _record_uia_latency(op, ms, ok=True):
    try:
        from . import live_telemetry

        live_telemetry.record_latency("uia", ms, op=op, ok=ok)
    except Exception:
        pass


def verify_opencode_fast(include_header=True):
    """D1-G1 / X1: OpenCode Desktop'in prompt/submit/agent/model UIA dugumlerini in-process ~15-55 ms'de dogrular!"""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    win = fast_win32.find_app_window("opencode")
    if not win:
        return {"ok": False, "error": "opencode_window_not_found", "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}
    try:
        uia, _ = _get_uia()
        root = uia.ElementFromHandle(int(win["hwnd"]))
        cr = _build_cache_request(uia, include_patterns=False)
        cond = _or_conditions(
            uia,
            [
                uia.CreatePropertyCondition(UIA_AutomationIdPropertyId, "prompt"),
                uia.CreatePropertyCondition(UIA_AutomationIdPropertyId, "submit"),
                uia.CreatePropertyCondition(UIA_AutomationIdPropertyId, "agent"),
                uia.CreatePropertyCondition(UIA_AutomationIdPropertyId, "model"),
            ],
        )
        arr = root.FindAllBuildCache(TreeScope_Descendants, cond, cr)
        found = {}
        scanned = arr.Length if arr else 0
        for i in range(scanned):
            el = arr.GetElement(i)
            aid = str(el.GetCachedPropertyValue(UIA_AutomationIdPropertyId) or "")
            nm = str(el.GetCachedPropertyValue(UIA_NamePropertyId) or "")
            ct = int(el.GetCachedPropertyValue(UIA_ControlTypePropertyId) or 0)
            rc = _safe_rect(el.GetCachedPropertyValue(UIA_BoundingRectanglePropertyId))
            if aid:
                found[aid] = {
                    "automation_id": aid,
                    "name": nm,
                    "control_type": ct,
                    "rect": rc,
                    "center": [rc[0] + rc[2] // 2, rc[1] + rc[3] // 2] if rc else None,
                }

        header_title = ""
        if include_header and not win.get("iconic"):
            # O(1) header breadcrumb probe (ust + 52px, x = left + 400..540)
            for dx in (420, 500, 360):
                px = int(win["left"] + min(dx, max(200, win["width"] - 140)))
                py = int(win["top"] + 52)
                try:
                    pt = wt.POINT(px, py)
                    hel = uia.ElementFromPoint(pt)
                    if hel:
                        hnm = str(hel.CurrentName or "").strip()
                        if hnm and len(hnm) <= 140 and ("#" in hnm or "[T" in hnm or "Otomasyon" in hnm or "COMPUTERUSEAGENT" in hnm):
                            header_title = hnm
                            break
                except Exception:
                    pass

        ms = round((time.perf_counter() - t0) * 1000, 2)
        _record_uia_latency("verify_opencode_fast", ms, True)
        return {
            "ok": True,
            "via": "comtypes_uia_inprocess",
            "hwnd": win["hwnd"],
            "window_rect": [win["left"], win["top"], win["width"], win["height"]],
            "foreground": bool(win.get("foreground")),
            "header_title": header_title,
            "has_composer": "prompt" in found,
            "has_submit": "submit" in found,
            "agent_profile": (found.get("agent") or {}).get("name", ""),
            "model_profile": (found.get("model") or {}).get("name", ""),
            "controls": found,
            "matched_count": scanned,
            "elapsed_ms": ms,
        }
    except Exception as e:
        ms = round((time.perf_counter() - t0) * 1000, 2)
        _record_uia_latency("verify_opencode_fast", ms, False)
        return {"ok": False, "via": "comtypes_uia_inprocess", "error": str(e)[:220], "elapsed_ms": ms}


def inspect_opencode_surfaces(max_nodes=80):
    """D1-E2: OpenCode Desktop'taki tum aktif buton, giris ve kenar cubugu yuzeylerini tek COM gecisinde haritalar."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    win = fast_win32.find_app_window("opencode")
    if not win:
        return {"ok": False, "error": "opencode_window_not_found"}
    try:
        uia, _ = _get_uia()
        root = uia.ElementFromHandle(int(win["hwnd"]))
        cr = _build_cache_request(uia, include_patterns=False)
        cond = _or_conditions(
            uia,
            [
                uia.CreatePropertyCondition(UIA_ControlTypePropertyId, UIA_ButtonControlTypeId),
                uia.CreatePropertyCondition(UIA_ControlTypePropertyId, UIA_EditControlTypeId),
                uia.CreatePropertyCondition(UIA_ControlTypePropertyId, UIA_ComboBoxControlTypeId),
                uia.CreatePropertyCondition(UIA_ControlTypePropertyId, UIA_TabItemControlTypeId),
            ],
        )
        arr = root.FindAllBuildCache(TreeScope_Descendants, cond, cr)
        total = arr.Length if arr else 0
        sidebar = []
        nav = []
        composer_area = []
        nav_keywords = ("yeni oturum", "ana sayfa", "oturum ara", "otomasyonlar")
        for i in range(total):
            el = arr.GetElement(i)
            nm = str(el.GetCachedPropertyValue(UIA_NamePropertyId) or "").strip()
            aid = str(el.GetCachedPropertyValue(UIA_AutomationIdPropertyId) or "").strip()
            ct = int(el.GetCachedPropertyValue(UIA_ControlTypePropertyId) or 0)
            rc = _safe_rect(el.GetCachedPropertyValue(UIA_BoundingRectanglePropertyId))
            if not rc or (not nm and not aid):
                continue
            item = {"name": nm[:120], "automation_id": aid, "control_type": ct, "rect": rc}
            rel_x = rc[0] - win["left"]
            if aid in ("prompt", "submit", "agent", "model"):
                composer_area.append(item)
            elif rel_x < 340 and any(k in nm.lower() for k in nav_keywords):
                nav.append(item)
            elif rel_x < 340 and ("#" in nm or "[T" in nm):
                sidebar.append(item)
            if len(sidebar) + len(nav) + len(composer_area) >= max_nodes:
                break
        ms = round((time.perf_counter() - t0) * 1000, 2)
        _record_uia_latency("inspect_opencode_surfaces", ms, True)
        return {
            "ok": True,
            "via": "comtypes_uia_inprocess",
            "total_scanned": total,
            "nav_surfaces": nav,
            "sidebar_sessions_count": len(sidebar),
            "sidebar_sessions": sidebar[:30],
            "composer_controls": composer_area,
            "elapsed_ms": ms,
        }
    except Exception as e:
        ms = round((time.perf_counter() - t0) * 1000, 2)
        _record_uia_latency("inspect_opencode_surfaces", ms, False)
        return {"ok": False, "error": str(e)[:220], "elapsed_ms": ms}


def _invoke_or_click(el, rect, uia_mod):
    try:
        pat = el.GetCurrentPattern(UIA_InvokePatternId)
        if pat:
            inv = pat.QueryInterface(uia_mod.IUIAutomationInvokePattern)
            inv.Invoke()
            return "uia_invoke"
    except Exception:
        pass
    if rect:
        cx = int(rect[0] + rect[2] // 2)
        cy = int(rect[1] + rect[3] // 2)
        ctypes.windll.user32.SetCursorPos(cx, cy)
        time.sleep(0.03)
        ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)
        ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)
        return "win32_click"
    return "none"


def open_surface_fast(query, sidebar_only=True):
    """D1-E1 / D1-G3: OpenCode sol panelindeki yuzeyi (Otomasyonlar / Oturum ara / [T3] KOMUTAN vb.) <80 ms'de acar."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    q = str(query or "").strip()
    if not q:
        return {"ok": False, "error": "query gerekli"}
    fast_win32.focus_window("opencode")
    win = fast_win32.find_app_window("opencode")
    if not win:
        return {"ok": False, "error": "opencode_window_not_found"}
    try:
        uia, uia_mod = _get_uia()
        root = uia.ElementFromHandle(int(win["hwnd"]))
        cr = _build_cache_request(uia, include_patterns=True)
        cond = uia.CreatePropertyCondition(UIA_ControlTypePropertyId, UIA_ButtonControlTypeId)
        arr = root.FindAllBuildCache(TreeScope_Descendants, cond, cr)
        ql = q.lower()
        hit_el = None
        hit_nm = ""
        hit_rc = None
        for i in range(arr.Length if arr else 0):
            el = arr.GetElement(i)
            nm = str(el.GetCachedPropertyValue(UIA_NamePropertyId) or "").strip()
            if not nm or ql not in nm.lower():
                continue
            rc = _safe_rect(el.GetCachedPropertyValue(UIA_BoundingRectanglePropertyId))
            if not rc:
                continue
            if sidebar_only and (rc[0] - win["left"]) > 380:
                continue
            hit_el, hit_nm, hit_rc = el, nm, rc
            break
        if hit_el is None:
            ms = round((time.perf_counter() - t0) * 1000, 2)
            _record_uia_latency("open_surface_fast", ms, False)
            return {"ok": False, "query": q, "error": f"yuzey/oturum bulunamadi: {q}", "elapsed_ms": ms}
        via = _invoke_or_click(hit_el, hit_rc, uia_mod)
        time.sleep(0.12)
        ms = round((time.perf_counter() - t0) * 1000, 2)
        _record_uia_latency("open_surface_fast", ms, True)
        return {
            "ok": True,
            "query": q,
            "matched": hit_nm,
            "via": via,
            "rect": hit_rc,
            "elapsed_ms": ms,
        }
    except Exception as e:
        ms = round((time.perf_counter() - t0) * 1000, 2)
        _record_uia_latency("open_surface_fast", ms, False)
        return {"ok": False, "query": q, "error": str(e)[:220], "elapsed_ms": ms}


def select_session_fast(session_query):
    """D1-G3: Sol panelden ajan oturumunu secer ve composer/ajan profilini hemen dogrular."""
    sel = open_surface_fast(session_query, sidebar_only=True)
    if not sel.get("ok"):
        return sel
    time.sleep(0.18)
    ver = verify_opencode_fast(include_header=True)
    return {
        "ok": bool(sel["ok"] and ver.get("ok")),
        "selected": sel.get("matched"),
        "via": sel.get("via"),
        "has_composer": ver.get("has_composer"),
        "agent_profile": ver.get("agent_profile"),
        "model_profile": ver.get("model_profile"),
        "header_title": ver.get("header_title"),
        "elapsed_ms": round(float(sel.get("elapsed_ms", 0)) + float(ver.get("elapsed_ms", 0)), 2),
    }


def _set_clipboard_unicode(text):
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    k32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    k32.GlobalAlloc.restype = wt.HGLOBAL
    k32.GlobalLock.argtypes = [wt.HGLOBAL]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalUnlock.argtypes = [wt.HGLOBAL]
    u32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
    u32.SetClipboardData.restype = wt.HANDLE
    data = (str(text) + "\x00").encode("utf-16-le")
    if not u32.OpenClipboard(0):
        return False
    try:
        u32.EmptyClipboard()
        hmem = k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not hmem:
            return False
        ptr = k32.GlobalLock(hmem)
        ctypes.memmove(ptr, data, len(data))
        k32.GlobalUnlock(hmem)
        u32.SetClipboardData(CF_UNICODETEXT, hmem)
        return True
    finally:
        u32.CloseClipboard()


def _get_clipboard_unicode():
    CF_UNICODETEXT = 13
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    u32.GetClipboardData.argtypes = [wt.UINT]
    u32.GetClipboardData.restype = wt.HANDLE
    k32.GlobalLock.argtypes = [wt.HGLOBAL]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalUnlock.argtypes = [wt.HGLOBAL]
    if not u32.OpenClipboard(0):
        return None
    try:
        h = u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        ptr = k32.GlobalLock(h)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()


def send_prompt_fast(text, session_query=None, submit=True):
    """D1-G2: Sifir-kayip in-process UIA + GetForegroundWindow cift kilitli + pano korumali OpenCode prompt gonderici."""
    if not IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    t0 = time.perf_counter()
    msg = str(text or "").strip()
    if not msg:
        return {"ok": False, "error": "text bos olamaz"}
    if session_query:
        sres = select_session_fast(session_query)
        if not sres.get("ok"):
            return sres
    foc = fast_win32.focus_window("opencode")
    if not foc.get("is_foreground"):
        return {"ok": False, "error": "opencode_foreground_lock_failed", "focus": foc}
    ver = verify_opencode_fast(include_header=True)
    comp = (ver.get("controls") or {}).get("prompt")
    if not comp or not comp.get("center"):
        return {"ok": False, "error": "composer_prompt_not_found", "verify": ver}

    # Composer'a tikla, pano yedekle, Ctrl+V yapistir, submit/Enter gonder, panoyu geri yukle
    u32 = ctypes.windll.user32
    cx, cy = comp["center"]
    u32.SetCursorPos(int(cx), int(cy))
    time.sleep(0.03)
    u32.mouse_event(0x0002, 0, 0, 0, 0)
    u32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.05)

    # Yazmadan hemen once odak son kontrolu (G1/G2 korumasi!)
    if int(u32.GetForegroundWindow() or 0) != int(foc["hwnd"]):
        return {"ok": False, "error": "foreground_changed_before_paste"}

    old_clip = _get_clipboard_unicode()
    try:
        if not _set_clipboard_unicode(msg):
            return {"ok": False, "error": "clipboard_set_failed"}
        # Ctrl+V
        u32.keybd_event(0x11, 0, 0, 0)
        u32.keybd_event(0x56, 0, 0, 0)
        u32.keybd_event(0x56, 0, 2, 0)
        u32.keybd_event(0x11, 0, 2, 0)
        time.sleep(0.14)
        submitted = False
        if submit:
            # Enter ile gonder (veya submit butonu varsa tikla)
            u32.keybd_event(0x0D, 0, 0, 0)
            u32.keybd_event(0x0D, 0, 2, 0)
            submitted = True
            time.sleep(0.08)
    finally:
        if old_clip is not None:
            try:
                _set_clipboard_unicode(old_clip)
            except Exception:
                pass

    ms = round((time.perf_counter() - t0) * 1000, 2)
    _record_uia_latency("send_prompt_fast", ms, True)
    return {
        "ok": True,
        "via": "comtypes_uia_fast_paste",
        "chars": len(msg),
        "submitted": submitted,
        "agent_profile": ver.get("agent_profile"),
        "header_title": ver.get("header_title"),
        "elapsed_ms": ms,
    }
