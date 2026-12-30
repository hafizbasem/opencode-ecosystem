# -*- coding: utf-8 -*-
"""Kuyruk Baskisina Gore Dinamik Otomasyon Kadansi Olcekleyici (Round 10 Y8, v2.21).

Ilke:
- Kuyruk doygun / 429 baskisi yuksekken arastirma & bos claim turlarini seyreklestirir (token + 429 tasarrufu).
- Kuyruk rahat ve taze aday varken dogrulama/kopru/join araliklarini daraltir (hiz artisi).
- ASLA pace.min_interval_seconds (300 sn) ve pace.daily_cap (100) guvenlik sinirlarini delmez!
"""

import json
import os

from . import comptia, config, core, db, efficiency


BOUNDS_MINUTES = {
    "join": (5, 15),
    "research": (5, 20),
    "validate": (4, 15),
    "report": (30, 60),
    "comptia_bridge": (1, 4),
    "comptia_chat": (1, 5),
}


def compute_cadence_plan(conn):
    """Canli kuyruk, backpressure, outbox/inbox ve 429 sinyallerinden optimal otomasyon araliklarini hesaplar."""
    g = core.guard(conn)
    cnt = g["counts"]
    bp = efficiency.research_backpressure_status(conn)
    osla = comptia.outbox_sla_stats(paused=bool(g.get("paused")))

    pending = int(cnt.get("pendingCheck") or 0)
    unch_fresh = int(
        conn.execute("SELECT COUNT(*) c FROM groups WHERE status='unchecked' AND validated_at IS NULL").fetchone()["c"]
        or 0
    )
    outbox_n = int(osla.get("outbox_total") or 0)
    inbox_n = int(osla.get("inbox_unanswered") or 0)
    throttled = bool(bp.get("throttled"))
    blocked_eng = len(bp.get("blocked_core_engines") or [])

    cfg = config.CONFIG or {}
    cur_scheds = cfg.get("agent_schedules") or {}

    recs = {}

    # 1) Join (guard min_interval_seconds=300 -> minimum 5 dk!)
    min_join = max(5, int((config.PACE.get("min_interval_seconds") or 300) // 60))
    if g.get("stop_active") or g.get("cap_remaining", 0) <= 0:
        j_iv, j_why = 15, "stop_or_cap_reached"
    elif pending >= 10:
        j_iv, j_why = min_join, "healthy_queue_steady_pace"
    elif pending >= 1:
        j_iv, j_why = max(min_join, 8), "small_queue_conserve_turns"
    else:
        j_iv, j_why = 15, "empty_queue_idle_backoff"
    recs["join"] = {"recommended_minutes": j_iv, "reason": j_why}

    # 2) Research (backpressure + 429 duyarli)
    if throttled and blocked_eng >= 2:
        r_iv, r_why = 20, "high_backpressure_and_429_backoff"
    elif throttled or pending >= 800:
        r_iv, r_why = 12, "queue_saturated_throttle_research"
    elif pending < 150 and blocked_eng == 0:
        r_iv, r_why = 5, "low_queue_clean_engines_accelerate"
    else:
        r_iv, r_why = 8, "balanced_discovery"
    recs["research"] = {"recommended_minutes": r_iv, "reason": r_why}

    # 3) Validate (unchecked_fresh duyarli)
    if unch_fresh >= 30:
        v_iv, v_why = 4, "fresh_unchecked_backlog_accelerate"
    elif unch_fresh > 0:
        v_iv, v_why = 6, "normal_validation"
    else:
        v_iv, v_why = 12, "zero_fresh_unchecked_conserve_tokens"
    recs["validate"] = {"recommended_minutes": v_iv, "reason": v_why}

    # 4) Report
    recs["report"] = {"recommended_minutes": 30 if not g.get("paused") else 60, "reason": "paused_slowdown" if g.get("paused") else "standard_30m"}

    # 5) Bridge & Chat (outbox/inbox baskisina gore)
    if outbox_n >= 5 or inbox_n > 0:
        b_iv, b_why = 1, "active_outbox_or_command_accelerate"
    elif outbox_n > 0:
        b_iv, b_why = 2, "normal_delivery"
    else:
        b_iv, b_why = 3, "idle_outbox_conserve_tokens"
    recs["comptia_bridge"] = {"recommended_minutes": b_iv, "reason": b_why}

    if inbox_n > 0:
        c_iv, c_why = 1, "unanswered_user_command_priority"
    else:
        c_iv, c_why = 4, "empty_command_inbox_backoff"
    recs["comptia_chat"] = {"recommended_minutes": c_iv, "reason": c_why}

    plan_items = []
    changed_count = 0
    for k, r in recs.items():
        lo, hi = BOUNDS_MINUTES.get(k, (1, 60))
        rec_m = max(lo, min(hi, int(r["recommended_minutes"])))
        cur_m = int((cur_scheds.get(k) or {}).get("interval_minutes") or rec_m)
        changed = rec_m != cur_m
        if changed:
            changed_count += 1
        plan_items.append(
            {
                "key": k,
                "current_minutes": cur_m,
                "recommended_minutes": rec_m,
                "changed": changed,
                "reason": r["reason"],
            }
        )

    return {
        "ok": True,
        "now_utc": config.now_utc_iso(),
        "signals": {
            "paused": bool(g.get("paused")),
            "pending_check": pending,
            "unchecked_fresh": unch_fresh,
            "outbox_total": outbox_n,
            "inbox_unanswered": inbox_n,
            "research_throttled": throttled,
            "blocked_engines": blocked_eng,
        },
        "changes_recommended": changed_count,
        "items": plan_items,
    }


def apply_cadence_to_config(conn, dry_run=True):
    """Dinamik kadans onerilerini config.json -> agent_schedules icine guvenle uygular (dry_run varsayilan)."""
    plan = compute_cadence_plan(conn)
    if dry_run or plan["changes_recommended"] == 0:
        return {**plan, "dry_run": bool(dry_run), "applied": 0}
    p = config.ROOT / "config.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    scheds = cfg.setdefault("agent_schedules", {})
    applied = 0
    for it in plan["items"]:
        k = it["key"]
        if it["changed"] and k in scheds and isinstance(scheds[k], dict):
            scheds[k]["interval_minutes"] = int(it["recommended_minutes"])
            applied += 1
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(p))
    config.CONFIG = cfg
    return {**plan, "dry_run": False, "applied": applied}
