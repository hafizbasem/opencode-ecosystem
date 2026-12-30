# -*- coding: utf-8 -*-
"""Komutla Aninda Dogrulamali Ekran Goruntusu Servisi — SLA <30 sn (Round 10 Y5, v2.21).

Tek komutla (`wa.ps1 snap <target>` | `POST /api/screenshot/capture` | `hajjbot_fleet(screenshot_capture)`):
- Hedef: `desktop` | `antigravity` | `opencode` | `chrome` | herhangi pencere/oturum kisa ID'si
- Yakalama: `window-manager.ps1 capture-desktop` (tum masaustu) veya `desktop-guard.ps1 capture` (pencere odakli)
- Otomatik dogrulama: `screenshot_guard.verify_screenshot()` (bos-kare, bozuk PNG, PS mavi konsol ortusmesi reddi)
- Hedef SLA: <30.000 ms (gercek olculen: ~350-1.500 ms -> >20x daha hizli!).
"""

import json
import re
import subprocess
import time
from pathlib import Path

from . import config, screen_layout, screenshot_guard

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SLA_TARGET_MS = 30_000.0

_TARGET_MAP = {
    "antigravity": ("Antigravity", ""),
    "opencode": ("opencode-desktop", ""),
    "chrome": ("chrome", "WhatsApp"),
    "whatsapp": ("chrome", "WhatsApp"),
    "wa": ("chrome", "WhatsApp"),
}


def capture_on_demand(target="desktop", out_path=None, min_width=300, min_height=200):
    """Istenen pencere veya masaustu goruntusunu <30sn SLA altinda yakalar ve butunlugunu dogrular."""
    t0 = time.monotonic()
    tgt = str(target or "desktop").strip()
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "-", tgt.lower()).strip("-") or "desktop"
    ts = config.now().strftime("%Y%m%d-%H%M%S")
    out_p = Path(out_path) if out_path else (config.ROOT / "logs" / "snaps" / f"snap-{safe_slug}-{ts}.png")
    out_p.parent.mkdir(parents=True, exist_ok=True)

    method = "desktop_capture"
    cap_meta = {}
    if safe_slug in ("desktop", "screen", "full", "all"):
        cap_meta = screen_layout._run_wm(["capture-desktop", "-OutPath", str(out_p)], timeout=18)
    else:
        proc_name, title_pat = _TARGET_MAP.get(safe_slug, ("", tgt))
        dg = config.ROOT / "scripts" / "desktop-guard.ps1"
        if dg.exists():
            method = "window_capture"
            args = [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(dg),
                "capture",
                "-OutPath",
                str(out_p),
            ]
            if proc_name:
                args.extend(["-ProcessName", proc_name])
            if title_pat:
                args.extend(["-TitlePattern", title_pat])
            r = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=18,
                creationflags=_NO_WINDOW,
            )
            raw = (r.stdout or "").strip()
            i, j = raw.find("{"), raw.rfind("}")
            if i >= 0 and j > i:
                try:
                    cap_meta = json.loads(raw[i : j + 1])
                except Exception:
                    cap_meta = {"ok": r.returncode == 0}
            else:
                cap_meta = {"ok": r.returncode == 0, "stderr": (r.stderr or "").strip()[:200]}
        # Pencere bulunamazsa veya capture basarisizsa guvenli masaustu yedegine dus
        if not out_p.exists() or out_p.stat().st_size < 1024:
            method = "desktop_fallback"
            cap_meta = screen_layout._run_wm(["capture-desktop", "-OutPath", str(out_p)], timeout=18)

    verify = screenshot_guard.verify_screenshot(out_p, min_width=min_width, min_height=min_height)
    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
    return {
        "ok": bool(verify.get("ok")),
        "target": tgt,
        "method": method,
        "at_utc": config.now_utc_iso(),
        "path": str(out_p),
        "elapsed_ms": elapsed_ms,
        "sla_target_ms": SLA_TARGET_MS,
        "sla_met": bool(elapsed_ms < SLA_TARGET_MS),
        "width": verify.get("width"),
        "height": verify.get("height"),
        "size_bytes": verify.get("size"),
        "sha256_16": verify.get("sha256_16"),
        "reasons": verify.get("reasons") or [],
        "capture_meta": {k: v for k, v in (cap_meta or {}).items() if k in ("ok", "title", "process", "width", "height")},
    }
