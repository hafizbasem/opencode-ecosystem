# -*- coding: utf-8 -*-
"""Canli Ekran & Tarayici Izleme Motoru (Round 9 Track A + Bulgu F6, v2.20).

Tek hafif cagrida (<2 KB JSON) uc katmani birlestirir:
1. Win32 Ekran Duzeni Denetimi (cleanliness_score, overlap, chrome_window_count, foreground).
2. OpenCode Browse 0.5.1 `snapshot --delta --within "#pane-side"` (sekme acmaz/yenilemez!).
3. Opsiyonel masaustu gorsel degisim orani (PNG sparse scanline diff — harici kutuphanesiz <60 ms).
"""

import hashlib
import json
import os
import struct
import subprocess
import time
import zlib
from pathlib import Path

from . import browse_health, config, screen_layout

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _watch_state_path():
    p = config.ROOT / "logs" / "live_screen_watch.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _fast_png_grid_signature(path, grid_x=24, grid_y=16):
    """PNG dosyasindan cok hizli (<40ms) 24x16 nicemlenmis renk imzasi uretir (degisim orani olcumu icin)."""
    p = Path(path)
    if not p.exists():
        return None
    raw = p.read_bytes()
    if len(raw) < 33 or raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        return None
    w, h, bd, ct = struct.unpack(">IIBB", raw[16:26])
    bpp = {2: 3, 6: 4, 0: 1, 4: 2}.get(ct, 0)
    if bd != 8 or bpp == 0 or w < 16 or h < 16:
        return None
    pos = 8
    idat = bytearray()
    while pos + 8 <= len(raw):
        clen, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        pos += 8
        if ctype == b"IDAT":
            idat.extend(raw[pos : pos + clen])
        elif ctype == b"IEND":
            break
        pos += clen + 4
    try:
        dec = zlib.decompress(bytes(idat))
    except Exception:
        return None
    stride = 1 + w * bpp
    if len(dec) < stride * h:
        return None
    step_x = max(1, w // grid_x)
    step_y = max(1, h // grid_y)
    cells = []
    for y in range(0, h, step_y):
        row_off = y * stride + 1
        for x in range(0, w, step_x):
            px = row_off + x * bpp
            if bpp >= 3:
                cells.append((dec[px] >> 4, dec[px + 1] >> 4, dec[px + 2] >> 4))
            else:
                cells.append((dec[px] >> 4,))
    return {
        "width": int(w),
        "height": int(h),
        "sha256_16": hashlib.sha256(raw).hexdigest()[:16],
        "cells": cells,
    }


def compare_png_change_ratio(path_a, path_b):
    """Iki PNG arasindaki degisim yuzdesini (0.0 .. 100.0) saf stdlib ile hesaplar."""
    sa = _fast_png_grid_signature(path_a)
    sb = _fast_png_grid_signature(path_b)
    if not sa or not sb:
        return {"ok": False, "error": "png_parse_failed", "change_pct": None}
    if sa["sha256_16"] == sb["sha256_16"]:
        return {"ok": True, "identical": True, "change_pct": 0.0, "samples": len(sa["cells"])}
    ca, cb = sa["cells"], sb["cells"]
    n = min(len(ca), len(cb))
    if n == 0:
        return {"ok": False, "error": "empty_grid", "change_pct": None}
    diff = sum(1 for i in range(n) if ca[i] != cb[i])
    pct = round(100.0 * diff / float(n), 2)
    return {
        "ok": True,
        "identical": False,
        "change_pct": pct,
        "changed_cells": diff,
        "samples": n,
        "sha_a": sa["sha256_16"],
        "sha_b": sb["sha256_16"],
    }


def browse_delta_probe(tab_id=None, within="#pane-side", max_items=25, timeout=10):
    """OpenCode Browse 0.5.1 `snapshot <tab> --delta` ile salt-okunur WA DOM degisim probu (ASLA yeni sekme acmaz)."""
    exe = browse_health.find_browse_exe()
    if not exe:
        return {"ok": False, "available": False, "reason": "browse_exe_not_found"}
    # Mevcut wa-join sekmesini tabs.json'dan bul (ekstra subprocess yok); bulamazsa `tabs list` ile oku
    tid = tab_id
    if not tid:
        try:
            tabs_p = Path.home() / ".local" / "share" / "browse" / "relays" / "19988" / "tabs.json"
            if tabs_p.exists():
                td = json.loads(tabs_p.read_text(encoding="utf-8", errors="ignore"))
                for t in (td.get("tabs") if isinstance(td, dict) else (td if isinstance(td, list) else [])):
                    if isinstance(t, dict) and "whatsapp" in str(t.get("url") or "").lower():
                        tid = t.get("tab") or t.get("tabId") or t.get("id")
                        break
        except Exception:
            pass
    if not tid:
        try:
            rl = subprocess.run(
                [str(exe), "tabs", "list"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=6,
                creationflags=_NO_WINDOW,
            )
            td = json.loads((rl.stdout or "{}").strip() or "{}")
            for t in (td.get("tabs") or []):
                if isinstance(t, dict) and "whatsapp" in str(t.get("url") or "").lower():
                    tid = t.get("tab") or t.get("tabId") or t.get("id")
                    break
        except Exception:
            pass
    if not tid:
        return {"ok": False, "available": True, "reason": "wa_tab_not_found"}
    args = [str(exe), "snapshot", str(tid), "--delta", "--within", str(within)]
    t0 = time.monotonic()
    try:
        r = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=int(timeout),
            creationflags=_NO_WINDOW,
        )
        ms = round((time.monotonic() - t0) * 1000.0, 1)
        out = (r.stdout or "").strip()
        lines = [ln for ln in out.splitlines() if ln.strip()][: max(5, int(max_items or 25))]
        delta_hash = hashlib.sha256(out.encode("utf-8", errors="ignore")).hexdigest()[:12]
        return {
            "ok": r.returncode == 0,
            "available": True,
            "tab_id": tid,
            "elapsed_ms": ms,
            "delta_lines": len(lines),
            "delta_bytes": len(out.encode("utf-8", errors="ignore")),
            "delta_hash": delta_hash,
            "sample": lines[:4],
        }
    except Exception as e:
        return {"ok": False, "available": True, "error": str(e)[:140]}


def live_monitor_tick(include_browser=True, capture_diff=False, baseline_path=None):
    """Tek hafif izleme turu: Win32 layout + Browse 0.5.1 delta + opsiyonel PNG diff (<2 KB JSON)."""
    t0 = time.monotonic()
    audit = screen_layout.audit_live_desktop()
    fg = audit.get("foreground") or {}
    layout_compact = {
        "ok": bool(audit.get("ok")),
        "score": audit.get("cleanliness_score"),
        "active_windows": audit.get("active_window_count"),
        "chrome_windows": audit.get("chrome_window_count"),
        "overlaps": audit.get("overlapping_pairs_count"),
        "stray_clutter": audit.get("stray_clutter_count"),
        "wa_present": audit.get("wa_chrome_present"),
        "wa_minimized": audit.get("wa_chrome_minimized"),
        "foreground": f"{fg.get('process', '')}:{str(fg.get('title', ''))[:40]}" if fg else "",
    }

    b_probe = browse_delta_probe() if include_browser else {"ok": True, "skipped": True}

    diff_res = None
    if capture_diff:
        base_p = Path(baseline_path) if baseline_path else (config.ROOT / "logs" / "live_watch_baseline.png")
        cur_p = config.ROOT / "logs" / "live_watch_current.png"
        cap = screen_layout._run_wm(["capture-desktop", "-OutPath", str(cur_p)], timeout=15)
        if cap.get("ok") and cur_p.exists():
            if not base_p.exists():
                base_p.write_bytes(cur_p.read_bytes())
                diff_res = {"ok": True, "baseline_initialized": True, "change_pct": 0.0, "path": str(base_p)}
            else:
                diff_res = compare_png_change_ratio(base_p, cur_p)
                diff_res["baseline"] = str(base_p)
                # Yeni baz olarak guncelle
                base_p.write_bytes(cur_p.read_bytes())

    # Durum siniflandirmasi
    status = "clean"
    if not layout_compact["ok"]:
        status = "layout_drift"
    elif include_browser and b_probe.get("available") and not b_probe.get("ok"):
        status = "browse_warn"
    elif diff_res and (diff_res.get("change_pct") or 0.0) >= 5.0:
        status = "visual_change"

    tick = {
        "ok": True,
        "at": config.now_iso(),
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        "status": status,
        "layout": layout_compact,
        "browse_delta": b_probe,
        "visual_diff": diff_res,
    }

    # Son 30 izleme kaydini atomik kaydet
    sp = _watch_state_path()
    history = []
    if sp.exists():
        try:
            loaded = json.loads(sp.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []
    history.append(tick)
    history = history[-30:]
    tmp = sp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(sp))
    tick["history_len"] = len(history)
    return tick


def read_watch_history(limit=10):
    sp = _watch_state_path()
    if not sp.exists():
        return {"ok": True, "count": 0, "items": []}
    try:
        items = json.loads(sp.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []
    return {"ok": True, "count": len(items), "items": items[-int(limit) :]}
