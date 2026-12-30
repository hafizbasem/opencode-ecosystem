# -*- coding: utf-8 -*-
"""Round-20 (v2.31.0) Canli Izleme & Uygulama Kontrolu 6 Buyuk Ozellik Motoru (live_telemetry.py — D12 M1..M6 / X9).

- M1: Halka tamponlu gecikme yuzdelikleri (p50 / p95 / p99) + Z-skoru (|z|>3.0) anomali yakalayici
- M2: Canli gorsel degisim & kare izleyici (CreateDIBSection + NumPy ROI piksel farki + dHash Hamming)
- M4: Gercek-zamanli SSE telemetri cerceve ureticisi (/api/stream/r20)
- M5: Otomatik kok-neden tani & oncelikli kurtarma oneri motoru (diagnose_live_bottlenecks)
- M6: Birlesik OpenCode uygulama & ajan yasam-nabzi kontrol paneli (opencode_app_control_panel)
"""

import collections
import math
import threading
import time

from . import config, core, fast_win32, identities, opencode_client

_LOCK = threading.Lock()
_CATEGORIES = ("uia", "screenshot", "win32", "db", "search", "api", "agent", "chrome")
_WINDOWS = {c: collections.deque(maxlen=500) for c in _CATEGORIES}
_ANOMALIES = collections.deque(maxlen=80)
_LAST_VISUAL = {}  # target -> {"arr_small": ndarray, "dhash": str, "ts": float}


def record_latency(category, ms, op="", ok=True):
    """M1: Her alt sistemin gecikmesini kaydedip kayan Z-skoru (|z|>3.0) anomalilerini aninda yakalar."""
    cat = str(category or "api").strip().lower()
    val = round(float(ms), 2)
    is_anom = False
    z_score = 0.0
    with _LOCK:
        dq = _WINDOWS.setdefault(cat, collections.deque(maxlen=500))
        if len(dq) >= 15:
            vals = [x[0] for x in dq]
            mean = sum(vals) / len(vals)
            var = sum((v - mean) ** 2 for v in vals) / len(vals)
            std = math.sqrt(var)
            eff_std = max(std, max(1.0, mean * 0.1))
            z_score = round((val - mean) / eff_std, 2)
            if abs(z_score) > 3.0 and val > mean * 1.5:
                is_anom = True
                _ANOMALIES.append(
                    {
                        "at": config.now_iso(),
                        "category": cat,
                        "op": str(op or ""),
                        "ms": val,
                        "mean_ms": round(mean, 2),
                        "z_score": z_score,
                    }
                )
        dq.append((val, bool(ok), time.time(), str(op or "")))
    return {"recorded": True, "category": cat, "ms": val, "anomaly": is_anom, "z_score": z_score}


def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 2)


def telemetry_snapshot():
    """M1: Tum kategoriler icin p50 / p95 / p99, hata orani ve Z-skoru anomali ozeti."""
    with _LOCK:
        cats = {}
        total_samples = 0
        for cat, dq in _WINDOWS.items():
            if not dq:
                cats[cat] = {"count": 0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "error_rate_pct": 0.0}
                continue
            vals = sorted(x[0] for x in dq)
            errs = sum(1 for x in dq if not x[1])
            total_samples += len(vals)
            cats[cat] = {
                "count": len(vals),
                "p50_ms": _percentile(vals, 50),
                "p95_ms": _percentile(vals, 95),
                "p99_ms": _percentile(vals, 99),
                "last_ms": round(dq[-1][0], 2),
                "last_op": dq[-1][3],
                "error_rate_pct": round(100.0 * errs / len(vals), 1),
            }
        anoms = list(_ANOMALIES)[-20:]
    return {
        "ok": True,
        "at": config.now_iso(),
        "total_samples": total_samples,
        "anomalies_count": len(anoms),
        "recent_anomalies": anoms,
        "categories": cats,
    }


def _hamming_hex64(h1, h2):
    if not h1 or not h2:
        return 0
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except Exception:
        return 0


def live_visual_watch(target="desktop", window_app=None):
    """M2: Zero-copy CreateDIBSection + PIL ile odak calmeden canli gorsel degisim (changed_pct + dHash Hamming) olcer (0 numpy!)."""
    t0 = time.perf_counter()
    if not fast_win32.IS_WINDOWS:
        return {"ok": False, "error": "windows_only"}
    from PIL import Image, ImageChops

    key = str(window_app or target or "desktop").lower()
    cap = fast_win32.capture_dib_numpy(window_app=window_app)
    if not cap.get("ok"):
        return cap
    img = cap["image"]
    w, h = img.size
    dhash = fast_win32.compute_dhash_numpy(img)
    small = img.resize((96, 54), resample=Image.Resampling.NEAREST).convert("L")

    prev = _LAST_VISUAL.get(key)
    changed_pct = 0.0
    hamming = 0
    changed = False
    if prev is not None and prev["small"].size == small.size:
        diff_raw = ImageChops.difference(small, prev["small"]).tobytes()
        changed_n = sum(1 for v in diff_raw if v > 18)
        changed_pct = round(100.0 * changed_n / max(1, len(diff_raw)), 2)
        hamming = _hamming_hex64(prev["dhash"], dhash)
        changed = bool(changed_pct >= 0.4 or hamming >= 2)
    _LAST_VISUAL[key] = {"small": small, "dhash": dhash, "ts": time.time()}
    ms = round((time.perf_counter() - t0) * 1000, 2)
    record_latency("screenshot", ms, op="live_visual_watch", ok=True)
    return {
        "ok": True,
        "at": config.now_iso(),
        "target": key,
        "width": int(w),
        "height": int(h),
        "dhash": dhash,
        "hamming_dist": hamming,
        "changed_pct": changed_pct,
        "changed": changed,
        "elapsed_ms": ms,
    }


def diagnose_live_bottlenecks(conn):
    """M5: Tum canli sinyalleri (WA Agents, 64 outbox, 600 stuck unchecked, 282 cocuk oturum, Go kota, ergonomi, anomali) korele edip oncelikli aksiyon uretir."""
    t0 = time.perf_counter()
    from . import comptia, token_economy

    findings = []
    g = core.guard(conn)
    cnts = g.get("counts") or {}
    wa = fast_win32.chrome_wa_attachment_audit(run_cli_status=False) if fast_win32.IS_WINDOWS else {"diagnosis": "non_windows"}
    ergo = fast_win32.audit_ergonomics() if fast_win32.IS_WINDOWS else {"score": 100}
    ob = comptia.channels_health_matrix()
    te = telemetry_snapshot()

    if wa.get("wa_visible_detached"):
        findings.append(
            {
                "id": "WA_DETACHED_FROM_AGENTS",
                "severity": "P0",
                "title": "Chrome WhatsApp gorunur ama Browse Agents grubuna bagli degil",
                "evidence": f"wa_windows={wa.get('wa_windows_count')}, active_targets={wa.get('active_targets')}",
                "action": "Mevcut WhatsApp sekmesine sag tik -> 'Sekmeyi gruba ekle' -> 'Agents' (0 yenileme!).",
            }
        )
    pend_ob = int(ob.get("total_pending") or 0)
    if pend_ob >= 20:
        op_pend = int(((ob.get("channels") or {}).get("opencode") or {}).get("pending") or 0)
        findings.append(
            {
                "id": "OUTBOX_BACKLOG",
                "severity": "P1",
                "title": f"8-kanal outbox birikmesi ({pend_ob} mesaj; opencode={op_pend})",
                "evidence": f"total_pending={pend_ob}, deadletter={ob.get('deadletter_count', 0)}",
                "action": "Agents baglaninca KOPRU oncelikli alerts/command'i once teslim eder; opencode coalesce onerilir.",
            }
        )
    unchk = int(cnts.get("unchecked") or 0)
    if unchk >= 100:
        findings.append(
            {
                "id": "UNCHECKED_STUCK_POOL",
                "severity": "P1",
                "title": f"{unchk} adet unchecked kaydi (cogunlugu validated_at_stuck_invalid)",
                "evidence": f"unchecked={unchk}, pendingCheck={cnts.get('pendingCheck', 0)}",
                "action": "VALIDATE #GSba3n uzerinden archive-invalid kuru-kosu inceleyip kalici bozuklari arsivleyin.",
            }
        )
    if int(ergo.get("score") or 100) < 85:
        findings.append(
            {
                "id": "DESKTOP_ERGONOMICS",
                "severity": "P2",
                "title": f"Masaustu ergonomi puani dusuk ({ergo.get('score')}/100)",
                "evidence": f"stray={ergo.get('stray_windows_count')}, overlap_pct={ergo.get('overlap_pct')}",
                "action": "fast_win32.apply_ergonomic_layout(tidy_stray=True) ile sifir-ortusme duzenini uygula.",
            }
        )
    if te.get("anomalies_count", 0) > 0:
        findings.append(
            {
                "id": "LATENCY_ANOMALIES",
                "severity": "P2",
                "title": f"{te['anomalies_count']} adet Z-skoru gecikme anomalisi tespit edildi",
                "evidence": str(te["recent_anomalies"][-1]),
                "action": "GET /api/live/telemetry ile p95/p99 dagilimini inceleyin.",
            }
        )
    try:
        go_w = token_economy.latest_go_weekly_pct()
        if go_w is not None and go_w >= 75:
            findings.append(
                {
                    "id": "GO_QUOTA_BRAKE",
                    "severity": "P1",
                    "title": f"Go haftalik kota freni aktif (%{go_w})",
                    "evidence": f"go_weekly_pct={go_w}, threshold=75",
                    "action": "15/19 Native Code-Mode (0 token) otomasyonlari koruyun; yalniz kisa net istemler gonderin.",
                }
            )
    except Exception:
        pass

    ms = round((time.perf_counter() - t0) * 1000, 2)
    record_latency("api", ms, op="diagnose_live_bottlenecks", ok=True)
    return {
        "ok": True,
        "at": config.now_iso(),
        "findings_count": len(findings),
        "p0_count": sum(1 for f in findings if f["severity"] == "P0"),
        "p1_count": sum(1 for f in findings if f["severity"] == "P1"),
        "ergonomics_score": ergo.get("score", 100),
        "findings": findings,
        "elapsed_ms": ms,
    }


def opencode_app_control_panel(conn, include_uia=False):
    """M6: OpenCode Desktop uygulamasi, 20 oturum, 19 otomasyon (15 Code-Mode), ergonomi ve p50/p95/p99 tek <25 ms kontrol kokpitinde."""
    t0 = time.perf_counter()
    g = core.guard(conn)
    reg = identities.load_registry(auto_seed=True)
    sids = [m["session_id"] for m in (reg.get("agents") or {}).values() if m.get("session_id")]
    batch = opencode_client.read_sessions_batch(sids, max_steps=3)
    autos = opencode_client.list_automations_fast()
    oc_win = fast_win32.find_app_window("opencode") if fast_win32.IS_WINDOWS else None
    ergo = fast_win32.audit_ergonomics() if fast_win32.IS_WINDOWS else {"score": 100}
    wa = fast_win32.chrome_wa_attachment_audit(run_cli_status=False) if fast_win32.IS_WINDOWS else {"diagnosis": "non_windows"}
    uia_info = None
    if include_uia and fast_win32.IS_WINDOWS:
        from . import fast_uia

        uia_info = fast_uia.verify_opencode_fast(include_header=True)
    ms = round((time.perf_counter() - t0) * 1000, 2)
    record_latency("api", ms, op="opencode_app_control_panel", ok=True)
    return {
        "ok": True,
        "at": config.now_iso(),
        "elapsed_ms": ms,
        "opencode_window": oc_win,
        "uia": uia_info,
        "ergonomics": ergo,
        "chrome_wa": {"diagnosis": wa.get("diagnosis"), "wa_visible_detached": wa.get("wa_visible_detached"), "chrome_health_score": wa.get("chrome_health_score")},
        "fleet": {
            "sessions_total": len(sids),
            "sessions_live": sum(1 for v in batch.values() if v.get("ok")),
            "busy_count": sum(1 for v in batch.values() if v.get("busy")),
            "automations_total": autos.get("count", 0),
            "automations_active": autos.get("active_count", 0),
            "code_mode_count": autos.get("code_mode_count", 0),
        },
        "queue": {"total": g.get("total_groups"), "counts": g.get("counts"), "paused": g.get("paused")},
        "telemetry": telemetry_snapshot(),
    }


def build_r20_sse_frame(conn):
    """M4: /api/stream/r20 gercek-zamanli SSE cercevesi (<1.5 KB)."""
    panel = opencode_app_control_panel(conn, include_uia=False)
    return {
        "ok": True,
        "at": panel["at"],
        "elapsed_ms": panel["elapsed_ms"],
        "fleet": panel["fleet"],
        "queue": panel["queue"],
        "ergonomics_score": (panel.get("ergonomics") or {}).get("score", 100),
        "chrome_wa": panel["chrome_wa"],
        "anomalies_count": (panel.get("telemetry") or {}).get("anomalies_count", 0),
        "p50_api_ms": (((panel.get("telemetry") or {}).get("categories") or {}).get("api") or {}).get("p50_ms", 0.0),
    }
