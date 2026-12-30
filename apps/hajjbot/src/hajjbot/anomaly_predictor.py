"""HajjBot Round-13 (v2.24.0) — Ongorucu Anomali, Kuyruk Yaslanma, Disk & Token Kapasite Motoru.

Reaktif esiklerin otesine gecer:
1) Kuyruk Tukenme & Davet Sifirlanma (Yaslanma) Riski: global + TR-only gunluk cap/interval pisti
2) Denetci 96-Nokta Trend Lineer Regresyonu (egim sapmasi)
3) Disk & Yedek Kapasite Pisti (data/, logs/, backups/, watcher-screenshots/)
4) Token Kota Pisti (Once vs Round-11/12 Sonrasi Simulasyon Carpani)
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config, core, fleet_intel, priority
from .agents_r11 import izleme


def _parse_iso_age_days(iso_str, now_ts):
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (now_ts - dt.timestamp()) / 86400.0)
    except Exception:
        return None


def _linear_slope(values):
    """En kucuk kareler (OLS) lineer egimi hesaplar."""
    n = len(values)
    if n < 3:
        return 0.0
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(values) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, values))
    den = sum((x - mx) ** 2 for x in xs)
    return round(num / den, 4) if den > 0 else 0.0


def _dir_size_mb(p):
    if not p.exists():
        return 0.0
    tot = 0
    for f in p.rglob("*"):
        if f.is_file():
            try:
                tot += f.stat().st_size
            except Exception:
                pass
    return round(tot / (1024 * 1024), 2)


def predict_fleet_anomalies(conn, db_path=None):
    """R13-F3: 4 eksenli proaktif anomali ve kapasite ongorusu uretir."""
    t0 = time.perf_counter()
    now_ts = time.time()
    guard_cfg = config.CONFIG.get("guard") or {}
    daily_cap = max(1, int(guard_cfg.get("daily_cap") or 100))
    min_iv = max(60, int(guard_cfg.get("min_interval_seconds") or 300))
    max_per_day_by_iv = int(86400 // min_iv)
    effective_daily = min(daily_cap, max_per_day_by_iv)

    # 1) Kuyruk Pisti & Yaslanma (Expiration Risk)
    pending_rows = conn.execute(
        "SELECT code, name, lang, region, found_at, validated_at, topic FROM groups WHERE status = 'pending_check'"
    ).fetchall()
    total_pending = len(pending_rows)
    tr_pending = 0
    age_buckets = {"lt_24h": 0, "d1_3": 0, "d3_7": 0, "gt_7d_risk": 0, "unknown": 0}
    for r in pending_rows:
        d = dict(r)
        if priority.evaluate_tr_triple_signal(d).get("ok"):
            tr_pending += 1
        age_d = _parse_iso_age_days(r["validated_at"] or r["found_at"], now_ts)
        if age_d is None:
            age_buckets["unknown"] += 1
        elif age_d < 1.0:
            age_buckets["lt_24h"] += 1
        elif age_d < 3.0:
            age_buckets["d1_3"] += 1
        elif age_d < 7.0:
            age_buckets["d3_7"] += 1
        else:
            age_buckets["gt_7d_risk"] += 1

    queue_forecast = {
        "total_pending": total_pending,
        "tr_triple_signal_pending": tr_pending,
        "effective_daily_throughput": effective_daily,
        "global_runway_days": round(total_pending / max(1, effective_daily), 2),
        "tr_runway_hours": round((tr_pending * min_iv) / 3600.0, 2),
        "age_buckets": age_buckets,
        "aging_risk_pct": round(100.0 * age_buckets["gt_7d_risk"] / max(1, total_pending), 1),
    }

    # 2) Denetci Trend Lineer Regresyonu
    trend_p = config.ROOT / "logs" / "denetci-trend.jsonl"
    doctor_vals, outbox_vals, pending_vals = [], [], []
    if trend_p.exists():
        try:
            for ln in trend_p.read_text(encoding="utf-8", errors="ignore").splitlines()[-96:]:
                if not ln.strip():
                    continue
                rec = json.loads(ln)
                if rec.get("doctor_score") is not None:
                    doctor_vals.append(float(rec["doctor_score"]))
                if rec.get("outbox_pending") is not None:
                    outbox_vals.append(float(rec["outbox_pending"]))
                if rec.get("pending") is not None:
                    pending_vals.append(float(rec["pending"]))
        except Exception:
            pass

    doc_slope = _linear_slope(doctor_vals)
    out_slope = _linear_slope(outbox_vals)
    trend_forecast = {
        "points_analyzed": max(len(doctor_vals), len(outbox_vals)),
        "doctor_slope": doc_slope,
        "outbox_slope": out_slope,
        "doctor_degrading": doc_slope < -0.5,
        "outbox_growing_fast": out_slope > 1.5,
    }

    # 3) Disk & Kapasite
    disk_forecast = {
        "sqlite_mb": round((config.ROOT / "data" / "hajjbot.sqlite3").stat().st_size / (1024 * 1024), 2) if (config.ROOT / "data" / "hajjbot.sqlite3").exists() else 0.0,
        "backups_mb": _dir_size_mb(config.ROOT / "data" / "backups"),
        "logs_mb": _dir_size_mb(config.ROOT / "logs"),
        "lists_mb": _dir_size_mb(config.ROOT / "lists"),
        "watcher_screenshots_mb": _dir_size_mb(config.ROOT / "logs" / "watcher-screenshots"),
    }
    disk_forecast["total_tracked_mb"] = round(
        disk_forecast["sqlite_mb"] + disk_forecast["backups_mb"] + disk_forecast["logs_mb"] + disk_forecast["lists_mb"],
        2,
    )

    # 4) Token Kota Pisti (Once vs Round-11/12 Simulasyonu)
    fc = izleme.burn_rate_forecast(db_path=db_path)
    sim = fleet_intel.token_savings_simulator(conn, hours=24, db_path=db_path)
    before_m = float(sim.get("before_total_M") or 0.0)
    after_m = float(sim.get("projected_after_M") or 0.0)
    life_mult = round(before_m / max(0.01, after_m), 2) if before_m > 0 else 1.0
    token_forecast = {
        "live_burn_24h_M_per_hour": fc.get("burn_24h_M_h") or round(before_m / 24.0, 2),
        "live_24h_M": before_m,
        "projected_post_r12_24h_M": after_m,
        "projected_reduction_pct": sim.get("projected_reduction_pct", 0.0),
        "quota_life_extension_multiplier": life_mult,
    }

    # Proaktif risk uyarilari
    warnings = []
    if tr_pending < 15:
        warnings.append(f"TR uclu-sinyal kuyrugu dusuk ({tr_pending} aday ~ {queue_forecast['tr_runway_hours']} saat); TR-HAC acilinca oncelikli beslenmeli.")
    if queue_forecast["aging_risk_pct"] >= 25.0:
        warnings.append(f"Yaslanma riski: pending_check %{queue_forecast['aging_risk_pct']} >7 gun; link-health on-probu onerilir.")
    if trend_forecast["doctor_degrading"]:
        warnings.append(f"Doctor skoru dusus egiliminde (slope={doc_slope}).")
    if disk_forecast["backups_mb"] > 250.0:
        warnings.append(f"Yedek klasoru buyuyor ({disk_forecast['backups_mb']} MB); wa.ps1 backup-retention --apply onerilir.")

    return {
        "ok": True,
        "version": str(config.CONFIG.get("version") or ""),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "risk_level": "high" if len(warnings) >= 3 else ("medium" if warnings else "low"),
        "warnings": warnings,
        "queue": queue_forecast,
        "trend": trend_forecast,
        "disk": disk_forecast,
        "token_runway": token_forecast,
    }
