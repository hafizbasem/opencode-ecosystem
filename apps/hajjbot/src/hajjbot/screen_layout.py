# -*- coding: utf-8 -*-
"""Masaustu Ekran Duzeni, Ortusme Denetimi ve Odak Disiplini Motoru (Round 8, v2.19).

Cozulen kok sorunlar (masaustu-durum-oncesi.png & antigravity-simdi3.png):
1. 11 adet ic ice yigilmis Chrome penceresi (10'u 1280x900 New Tab / about:blank zombisi).
2. Antigravity, tam-ekran gomulu OpenCode, basibos WindowsTerminal/Taskmgr/Settings ortusmesi.
3. Windows 11 DWM gorunmez 7px kenar boslugu + windows-mcp-flash katman pencere kirliligi.
4. Chrome'un Win32-minimize edilince Chromium occlusion throttling ile WA JS timerlarini yavaslatmasi.
"""

import json
import subprocess
from pathlib import Path

from . import config

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# 5 kanonik, matematiksel olarak %0 ortusmeli yerlesim profili (calisma alani oranlari: [x0, y0, x1, y1])
LAYOUT_PROFILES = {
    "tri-command": {
        "title": "3-Bolge Komuta Merkezi (Antigravity + OpenCode + Chrome WA, %0 ortusme)",
        "description": "Uc ana uygulama ayni anda ekranda gorunur; hicbiri digerinin ustune binmez.",
        "focus_default": "opencode",
        "zones": {
            "antigravity": {
                "process": "Antigravity",
                "frac": [0.00, 0.00, 0.44, 1.00],
                "never_minimize": False,
            },
            "opencode": {
                "process": "opencode-desktop",
                "frac": [0.44, 0.00, 1.00, 0.52],
                "never_minimize": False,
            },
            "chrome": {
                "process": "chrome",
                "title_prefer": "WhatsApp",
                "frac": [0.44, 0.52, 1.00, 1.00],
                "never_minimize": True,
            },
        },
        "minimize_processes": ["WindowsTerminal", "Taskmgr", "SystemSettings", "tailscale-ipn"],
    },
    "ops-split": {
        "title": "Operasyon Ikili Bolme (Sol OpenCode %50 | Sag Chrome WA %50)",
        "description": "Gunluk 7/24 izleme ve koordinasyon icin tam ikiye bolunmus temiz duzen.",
        "focus_default": "opencode",
        "zones": {
            "opencode": {
                "process": "opencode-desktop",
                "frac": [0.00, 0.00, 0.50, 1.00],
                "never_minimize": False,
            },
            "chrome": {
                "process": "chrome",
                "title_prefer": "WhatsApp",
                "frac": [0.50, 0.00, 1.00, 1.00],
                "never_minimize": True,
            },
        },
        "minimize_processes": ["Antigravity", "WindowsTerminal", "Taskmgr", "SystemSettings", "tailscale-ipn"],
    },
    "dev-split": {
        "title": "Gelistirme Ikili Bolme (Sol Antigravity %50 | Sag Chrome WA %50)",
        "description": "Altyapi kodlama + canli WhatsApp/Panel dogrulamasi icin %0 ortusmeli duzen.",
        "focus_default": "antigravity",
        "zones": {
            "antigravity": {
                "process": "Antigravity",
                "frac": [0.00, 0.00, 0.50, 1.00],
                "never_minimize": False,
            },
            "chrome": {
                "process": "chrome",
                "title_prefer": "WhatsApp",
                "frac": [0.50, 0.00, 1.00, 1.00],
                "never_minimize": True,
            },
        },
        "minimize_processes": ["opencode-desktop", "WindowsTerminal", "Taskmgr", "SystemSettings", "tailscale-ipn"],
    },
    "agent-pair": {
        "title": "Ajan Cifti (Sol Antigravity %50 | Sag OpenCode %50, Chrome arka planda acik)",
        "description": "Iki AI arayuzu yan yana; Chrome minimize EDILMEZ (occlusion throttling onlenir).",
        "focus_default": "antigravity",
        "zones": {
            "antigravity": {
                "process": "Antigravity",
                "frac": [0.00, 0.00, 0.50, 1.00],
                "never_minimize": False,
            },
            "opencode": {
                "process": "opencode-desktop",
                "frac": [0.50, 0.00, 1.00, 1.00],
                "never_minimize": False,
            },
        },
        "keep_unminimized_back": ["chrome"],
        "minimize_processes": ["WindowsTerminal", "Taskmgr", "SystemSettings", "tailscale-ipn"],
    },
    "focus-wa": {
        "title": "WhatsApp Genis Odak (Sol OpenCode %35 | Sag Chrome WA %65)",
        "description": "QR/telefon kodu girisi, grup listeleri veya manuel handoff icin genis WA ekrani.",
        "focus_default": "chrome",
        "zones": {
            "opencode": {
                "process": "opencode-desktop",
                "frac": [0.00, 0.00, 0.35, 1.00],
                "never_minimize": False,
            },
            "chrome": {
                "process": "chrome",
                "title_prefer": "WhatsApp",
                "frac": [0.35, 0.00, 1.00, 1.00],
                "never_minimize": True,
            },
        },
        "minimize_processes": ["Antigravity", "WindowsTerminal", "Taskmgr", "SystemSettings", "tailscale-ipn"],
    },
}

FOCUS_POLICY = {
    "single_foreground_owner": True,
    "never_minimize_processes": ["chrome"],
    "background_only_roles": [
        "join",
        "bridge",
        "research",
        "validate",
        "report",
        "wa_scan",
        "auditor",
        "supervisor",
        "opencode_usage",
    ],
    "foreground_allowed_triggers": [
        "user_action",
        "browse_handoff_qr_or_2fa",
        "explicit_gui_op_with_desktop_lock",
        "layout_apply",
    ],
    "stray_clutter_processes": [
        "WindowsTerminal",
        "Taskmgr",
        "SystemSettings",
        "tailscale-ipn",
        "powershell",
        "cmd",
    ],
    "ignored_overlay_titles": [
        "windows-mcp-flash",
        "Program Manager",
        "Windows Input Experience",
        "Microsoft Text Input Application",
        "Default IME",
        "MSCTFIME UI",
    ],
    "max_chrome_windows_healthy": 1,
    "rules": [
        "F1: Arka plan ajanlari (join/bridge/research/validate/report/wa_scan/auditor) ASLA on plan odagi calmayacak; yalniz OpenCode Browse CDP + hajjbot_* MCP kullanir.",
        "F2: Ayni anda yalniz TEK bir GUI akisi odak/kilit sahibi olur (ajan_desktop_lock + Windows-MCP ControlStatus).",
        "F3: Chrome (wa-join) penceresi ASLA Win32-minimize edilmez; minimize etmek Chromium occlusion throttling ile WA JS zamanlayicilarini dondurur.",
        "F4: Chrome en fazla 1 temiz pencere + 1 kalici wa-join sekmesi (--id wa-join --keepOpen --keepVisible) tutar; New Tab / about:blank zombi pencereleri yasaktir.",
        "F5: Tum yerlesimler Windows 11 DWM gorunmez kenar (DWMWA_EXTENDED_FRAME_BOUNDS) telafisiyle %0 ortusme ile uygulanir.",
    ],
}

_ZOMBIE_CHROME_TITLES = ("new tab - google chrome", "about:blank - google chrome", "untitled - google chrome")

# Round 9 Track A: Gorev / Senaryo -> Kanonik Ekran Profili Yonlendirme Matrisi
SCENARIO_ROUTING = {
    "full_supervision": {
        "profile": "tri-command",
        "when": "Kodlama + OpenCode koordinasyon + canli WhatsApp Web es zamanli izleme",
        "focus": "opencode",
    },
    "coordinator_ops": {
        "profile": "ops-split",
        "when": "7/24 gunluk filo izleme, otomasyon & WhatsApp kopru takibi",
        "focus": "opencode",
    },
    "coding_and_debug": {
        "profile": "dev-split",
        "when": "Antigravity kod gelistirme + canli WhatsApp/Web Panel dogrulama",
        "focus": "antigravity",
    },
    "dual_agent_collab": {
        "profile": "agent-pair",
        "when": "Antigravity <-> OpenCode yan yana is birligi (Chrome arka Z-sirada minimize edilmeden acik)",
        "focus": "antigravity",
    },
    "qr_or_list_handoff": {
        "profile": "focus-wa",
        "when": "QR/telefon kodu baglantisi, grup olusturma veya manuel WhatsApp mudahalesi",
        "focus": "chrome",
    },
}


def recommend_profile_for_scenario(scenario="full_supervision"):
    """Round 9 Track A: Kullanici/ajan gorev senaryosuna gore en uygun %0-ortusmeli ekran profilini doner."""
    key = str(scenario or "full_supervision").strip().lower()
    if key in SCENARIO_ROUTING:
        rec = SCENARIO_ROUTING[key]
        return {"ok": True, "scenario": key, **rec, "spec": LAYOUT_PROFILES[rec["profile"]]}
    # Gevsek anahtar eslestirme
    if any(w in key for w in ("qr", "login", "2fa", "handoff", "list")):
        return recommend_profile_for_scenario("qr_or_list_handoff")
    if any(w in key for w in ("code", "kod", "debug", "dev", "test")):
        return recommend_profile_for_scenario("coding_and_debug")
    if any(w in key for w in ("pair", "dual", "collab", "iki")):
        return recommend_profile_for_scenario("dual_agent_collab")
    if any(w in key for w in ("ops", "monitor", "izle", "koord")):
        return recommend_profile_for_scenario("coordinator_ops")
    return recommend_profile_for_scenario("full_supervision")


def clamp_window_rect(rect, work_area=(0, 0, 1920, 1032), min_w=320, min_h=220):
    """Round 9 Track A: Pencere dikdortgenini [L, T, R, B] calisma alani icine guvenle hapseder."""
    wx, wy, ww, wh = [int(v) for v in work_area]
    l, t, r, b = [int(v) for v in rect]
    w = max(int(min_w), min(ww, r - l))
    h = max(int(min_h), min(wh, b - t))
    nl = max(wx, min(wx + ww - w, l))
    nt = max(wy, min(wy + wh - h, t))
    return [nl, nt, nl + w, nt + h]


def compute_slide_rect(rect, direction="right", step=120, work_area=(0, 0, 1920, 1032)):
    """Round 9 Track A: Pencereyi verilen yone (left/right/up/down) adim kadar kaydirir, ekran disina tasmaz."""
    d = str(direction or "right").strip().lower()
    st = max(10, int(step or 120))
    dx = -st if d == "left" else (st if d == "right" else 0)
    dy = -st if d == "up" else (st if d == "down" else 0)
    l, t, r, b = [int(v) for v in rect]
    return clamp_window_rect([l + dx, t + dy, r + dx, b + dy], work_area=work_area)


def compute_scaled_rect(rect, delta_pct=15, work_area=(0, 0, 1920, 1032)):
    """Round 9 Track A: Pencereyi merkezden yuzdesel olarak buyutur (+%) veya kucultur (-%)."""
    l, t, r, b = [int(v) for v in rect]
    cur_w = max(320, r - l)
    cur_h = max(220, b - t)
    pct = max(-50, min(100, int(delta_pct or 0)))
    fac = 1.0 + (pct / 100.0)
    nw = int(round(cur_w * fac))
    nh = int(round(cur_h * fac))
    cx = (l + r) // 2
    cy = (t + b) // 2
    return clamp_window_rect([cx - nw // 2, cy - nh // 2, cx + nw // 2, cy + nh // 2], work_area=work_area)


def get_profiles_spec():
    """Config varsa ozellestirilmis profilleri, yoksa yerlesik 5 kanonik profili doner."""
    cfg_sl = (config.CONFIG.get("screen_layout") or {})
    default_prof = str(cfg_sl.get("default_profile") or "tri-command")
    return {
        "ok": True,
        "default_profile": default_prof if default_prof in LAYOUT_PROFILES else "tri-command",
        "profiles": LAYOUT_PROFILES,
        "focus_policy": FOCUS_POLICY,
    }


def compute_profile_rects(profile_name="tri-command", work_area=(0, 0, 1920, 1032), gap_px=0):
    """Verilen profil + monitor calisma alani icin kesin piksel dikdortgenlerini [L, T, R, B] hesaplar."""
    prof = LAYOUT_PROFILES.get(profile_name)
    if not prof:
        raise ValueError(f"Bilinmeyen ekran profili: {profile_name} (gecerli: {', '.join(LAYOUT_PROFILES)})")
    wx, wy, ww, wh = [int(v) for v in work_area]
    gap = max(0, int(gap_px or 0))
    rects = {}
    for zone_key, z in (prof.get("zones") or {}).items():
        fx0, fy0, fx1, fy1 = z["frac"]
        left = wx + int(round(ww * fx0))
        top = wy + int(round(wh * fy0))
        right = wx + int(round(ww * fx1))
        bottom = wy + int(round(wh * fy1))
        if gap > 0:
            if fx0 > 0:
                left += gap // 2
            if fx1 < 1:
                right -= gap - (gap // 2)
            if fy0 > 0:
                top += gap // 2
            if fy1 < 1:
                bottom -= gap - (gap // 2)
        rects[zone_key] = {
            "zone": zone_key,
            "process": z["process"],
            "title_prefer": z.get("title_prefer"),
            "never_minimize": bool(z.get("never_minimize", False)),
            "rect": [left, top, right, bottom],
            "width": max(1, right - left),
            "height": max(1, bottom - top),
        }
    return {
        "ok": True,
        "profile": profile_name,
        "title": prof["title"],
        "work_area": [wx, wy, ww, wh],
        "focus_default": prof.get("focus_default"),
        "zones": rects,
        "minimize_processes": list(prof.get("minimize_processes") or []),
        "keep_unminimized_back": list(prof.get("keep_unminimized_back") or []),
    }


def _rect_intersection_area(r1, r2):
    """Iki [L, T, R, B] dikdortgenin kesisim alani (piksel^2)."""
    ix0 = max(int(r1[0]), int(r2[0]))
    iy0 = max(int(r1[1]), int(r2[1]))
    ix1 = min(int(r1[2]), int(r2[2]))
    iy1 = min(int(r1[3]), int(r2[3]))
    if ix1 <= ix0 or iy1 <= iy0:
        return 0
    return (ix1 - ix0) * (iy1 - iy0)


def _rect_area(r):
    return max(0, int(r[2]) - int(r[0])) * max(0, int(r[3]) - int(r[1]))


def _clamp_rect(r, work_area):
    wx, wy, ww, wh = work_area
    return [
        max(wx, min(wx + ww, int(r[0]))),
        max(wy, min(wy + wh, int(r[1]))),
        max(wx, min(wx + ww, int(r[2]))),
        max(wy, min(wy + wh, int(r[3]))),
    ]


def filter_real_windows(windows):
    """windows-mcp-flash katmanlarini, Program Manager'i ve gorunmez/sifir-alan pencereleri ayiklar."""
    ignored_lower = {t.lower() for t in FOCUS_POLICY["ignored_overlay_titles"]}
    real = []
    filtered_overlays = 0
    for w in windows or []:
        if not isinstance(w, dict):
            continue
        title = str(w.get("title") or "").strip()
        proc = str(w.get("process") or "").strip()
        if not title or title.lower() in ignored_lower or "windows-mcp-flash" in title.lower():
            filtered_overlays += 1
            continue
        if w.get("cloaked"):
            filtered_overlays += 1
            continue
        rect = w.get("visible_rect") or w.get("rect")
        if not isinstance(rect, (list, tuple)) or len(rect) != 4:
            continue
        width = int(rect[2]) - int(rect[0])
        height = int(rect[3]) - int(rect[1])
        if (not w.get("minimized")) and (width < 80 or height < 60):
            filtered_overlays += 1
            continue
        item = dict(w)
        item["process"] = proc
        item["title"] = title
        item["effective_rect"] = [int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])]
        real.append(item)
    return real, filtered_overlays


def audit_desktop_windows(windows, work_area=(0, 0, 1920, 1032)):
    """Canli veya test pencere listesinde ic ice ortusme, Chrome pencere sismesi ve temizlik skoru (0-100) hesaplar."""
    wx, wy, ww, wh = [int(v) for v in work_area]
    wa_area = max(1, ww * wh)
    real, overlays_filtered = filter_real_windows(windows)
    active = [w for w in real if not w.get("minimized")]

    stray_set = {p.lower() for p in FOCUS_POLICY["stray_clutter_processes"]}
    chrome_all = [w for w in real if w["process"].lower() == "chrome"]
    chrome_active = [w for w in active if w["process"].lower() == "chrome"]
    zombie_chrome = [
        w for w in chrome_all if w["title"].lower() in _ZOMBIE_CHROME_TITLES
    ]
    wa_chrome = [w for w in chrome_all if "whatsapp" in w["title"].lower()]
    stray_active = [w for w in active if w["process"].lower() in stray_set]

    # Ikili ortusme analizi (DWM gorunur kenarlari uzerinden, <= 12px kenar toleransiyla)
    overlapping_pairs = []
    total_overlap_px = 0
    max_pair_overlap_pct = 0.0
    for i in range(len(active)):
        r1 = _clamp_rect(active[i]["effective_rect"], work_area)
        a1 = max(1, _rect_area(r1))
        for j in range(i + 1, len(active)):
            r2 = _clamp_rect(active[j]["effective_rect"], work_area)
            a2 = max(1, _rect_area(r2))
            ov = _rect_intersection_area(r1, r2)
            # 12px'lik ince Win11 golge/kenar degmeleri gercek ortusme sayilmaz
            if ov <= 12 * max(ww, wh):
                continue
            pct_smaller = round(100.0 * ov / float(min(a1, a2)), 1)
            if pct_smaller < 2.0:
                continue
            total_overlap_px += ov
            if pct_smaller > max_pair_overlap_pct:
                max_pair_overlap_pct = pct_smaller
            overlapping_pairs.append(
                {
                    "a": f"{active[i]['process']}:{active[i]['title'][:36]}",
                    "b": f"{active[j]['process']}:{active[j]['title'][:36]}",
                    "overlap_px": ov,
                    "overlap_pct_smaller": pct_smaller,
                }
            )

    overlap_pct_work_area = round(min(100.0, 100.0 * total_overlap_px / float(wa_area)), 1)
    wa_minimized = bool(wa_chrome and all(w.get("minimized") for w in wa_chrome))

    # Temizlik skoru (0..100)
    score = 100
    if len(chrome_all) > 1:
        score -= min(35, (len(chrome_all) - 1) * 8)
    if zombie_chrome:
        score -= min(25, len(zombie_chrome) * 5)
    if overlapping_pairs:
        score -= min(30, len(overlapping_pairs) * 6)
    if stray_active:
        score -= min(15, len(stray_active) * 5)
    if wa_minimized:
        score -= 10
    score = max(0, score)

    recs = []
    if len(chrome_all) > 1 or zombie_chrome:
        recs.append(
            f"Chrome pencere sismesi: {len(chrome_all)} pencere ({len(zombie_chrome)} New Tab/about:blank zombisi) -> scripts\\chrome-clean-start.ps1 ile tek temiz wa-join penceresine inin."
        )
    if overlapping_pairs:
        recs.append(
            f"{len(overlapping_pairs)} pencere cifti ic ice gecmis (en yuksek %{max_pair_overlap_pct}) -> wa.ps1 layout apply tri-command (veya dev-split / ops-split) uygulayin."
        )
    if stray_active:
        recs.append(
            f"{len(stray_active)} yardimci/terminal penceresi acik ({', '.join(w['process'] for w in stray_active[:4])}) -> wa.ps1 layout tidy ile alta alin."
        )
    if wa_minimized:
        recs.append(
            "WhatsApp Chrome penceresi minimize edilmis (occlusion throttling riski!) -> gorunur bir bolgeye yerlestirin."
        )

    return {
        "ok": score >= 80 and len(overlapping_pairs) == 0 and len(chrome_all) <= 1,
        "cleanliness_score": score,
        "work_area": [wx, wy, ww, wh],
        "real_window_count": len(real),
        "active_window_count": len(active),
        "filtered_overlays_count": overlays_filtered,
        "chrome_window_count": len(chrome_all),
        "chrome_active_count": len(chrome_active),
        "zombie_chrome_count": len(zombie_chrome),
        "wa_chrome_present": len(wa_chrome) > 0,
        "wa_chrome_minimized": wa_minimized,
        "stray_clutter_count": len(stray_active),
        "stray_clutter_processes": [w["process"] for w in stray_active],
        "overlapping_pairs_count": len(overlapping_pairs),
        "overlapping_pairs": overlapping_pairs[:12],
        "overlap_pct_work_area": overlap_pct_work_area,
        "max_pair_overlap_pct": max_pair_overlap_pct,
        "recommendations": recs,
    }


def _wm_script():
    return config.ROOT / "scripts" / "window-manager.ps1"


def _run_wm(args, timeout=20):
    ps = _wm_script()
    if not ps.exists():
        return {"ok": False, "error": f"window-manager.ps1 bulunamadi: {ps}"}
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps)] + [str(a) for a in args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=int(timeout),
        creationflags=_NO_WINDOW,
    )
    raw = (r.stdout or "").strip()
    i, j = raw.find("{"), raw.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(raw[i : j + 1])
        except Exception:
            pass
    return {
        "ok": r.returncode == 0,
        "returncode": r.returncode,
        "stdout": raw[:300],
        "stderr": (r.stderr or "").strip()[:300],
    }


def list_live_windows():
    return _run_wm(["list"], timeout=15)


def audit_live_desktop():
    snap = list_live_windows()
    if not snap.get("ok"):
        return snap
    wa = snap.get("work_area") or [0, 0, 1920, 1032]
    rep = audit_desktop_windows(snap.get("windows") or [], work_area=tuple(wa))
    rep["foreground"] = snap.get("foreground")
    rep["monitors"] = snap.get("monitors") or []
    return rep


def apply_live_profile(profile_name="tri-command", tidy=True, focus_app=None):
    if profile_name not in LAYOUT_PROFILES:
        return {"ok": False, "error": f"Bilinmeyen profil: {profile_name}", "available": list(LAYOUT_PROFILES)}
    args = ["apply", "-Profile", profile_name]
    if tidy:
        args.append("-Tidy")
    if focus_app:
        args.extend(["-FocusApp", str(focus_app)])
    res = _run_wm(args, timeout=25)
    try:
        res["post_audit"] = audit_live_desktop()
    except Exception:
        pass
    return res


def tidy_live_desktop():
    res = _run_wm(["tidy"], timeout=20)
    try:
        res["post_audit"] = audit_live_desktop()
    except Exception:
        pass
    return res


def move_window(app, x=None, y=None):
    """Round 9 Track A: Pencereyi DWM telafili olarak (x, y) koordinatina tasir (WorkArea sinirli)."""
    args = ["move", "-App", str(app)]
    if x is not None:
        args.extend(["-X", str(int(x))])
    if y is not None:
        args.extend(["-Y", str(int(y))])
    return _run_wm(args, timeout=15)


def resize_window(app, width=None, height=None):
    """Round 9 Track A: Pencereyi DWM telafili olarak (width x height) boyutlandirir."""
    args = ["resize", "-App", str(app)]
    if width is not None:
        args.extend(["-Width", str(int(width))])
    if height is not None:
        args.extend(["-Height", str(int(height))])
    return _run_wm(args, timeout=15)


def slide_window(app, direction="right", step=120):
    """Round 9 Track A: Pencereyi left|right|up|down yonunde Step piksel kaydirir."""
    d = str(direction or "right").strip().lower()
    if d not in ("left", "right", "up", "down"):
        return {"ok": False, "error": f"Gecersiz yon: {d} (left|right|up|down)"}
    return _run_wm(["slide", "-App", str(app), "-Direction", d, "-Step", str(max(10, int(step or 120)))], timeout=15)


def scale_window(app, delta_pct=15):
    """Round 9 Track A: Pencereyi yuzde cinsinden buyutur (+%) veya kucultur (-%)."""
    return _run_wm(["scale", "-App", str(app), "-DeltaPct", str(int(delta_pct or 0))], timeout=15)


def set_window_state(app, state="restore", force=False):
    """Round 9 Track A: Pencereyi minimize/maximize/restore eder (Chrome minimize varsayilan engelli!)."""
    st = str(state or "restore").strip().lower()
    if st not in ("minimize", "maximize", "restore"):
        return {"ok": False, "error": f"Gecersiz durum: {st} (minimize|maximize|restore)"}
    if st == "minimize" and str(app or "").strip().lower() in ("chrome", "whatsapp", "wa") and not force:
        return {
            "ok": False,
            "blocked": "chrome_never_minimize_policy",
            "error": "Chrome (wa-join) Win32-minimize edilmez (Chromium occlusion throttling korumasi).",
        }
    args = ["state", "-App", str(app), "-WindowState", st]
    if force:
        args.append("-Force")
    return _run_wm(args, timeout=15)


def swap_windows(app_a, app_b):
    """Round 9 Track A: Iki pencerenin ekrandaki bolgelerini (rect) DWM telafili takas eder."""
    return _run_wm(["swap", "-App", str(app_a), "-AppB", str(app_b)], timeout=15)
