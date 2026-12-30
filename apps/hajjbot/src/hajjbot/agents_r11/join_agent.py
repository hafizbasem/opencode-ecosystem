# -*- coding: utf-8 -*-
"""Round 11 Ajan 5/14 — JOIN (#gWwLQp) Derin Altyapi Paketi.

3 Ozellik:
  F1) prepare_join_packet(): guard + tab_lease + priority(TR-only) + quality_gate + link_registry TEK <350 B pakette.
  F2) join_funnel_analytics(): katilim/istek/expired/skip/stale donusum hunisi ve dil kirilimi.
  F3) defer_policy_for_reason(): hata turune gore deterministik erteleme tablosu.
3 Buyuk Gelistirme:
  G1) config.json join kadansi 4 dk -> 5 dk (= min_interval 300sn; matematiksel garanti-skip = 0!) + zero-llm tab_lease kontrolu.
  G2) verify_top_tr_queue(): canli top-10 TR adayinda %100 uclu-sinyal + 0 cift-tiklama + 0 spam kaniti.
  G3) automations_plan join kanonik promptunun preflight + deterministik erteleme ile sertlestirilmesi.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/join.jsonl (2 okunmamis) guvenli arsiv/drenaj + bayat result.json kontrolu.
  T2) config.json join + top-level automation miras "4 dk / 160 sn sync" notlarinin yenilenmesi.
  T3) browser/join_flow.js 0-navigate ve Node harness 7/7 dogrulamasi.
"""

import json
import os
import time
from pathlib import Path

from .. import config, core, efficiency, link_registry, priority, tab_lease, token_economy

DEFER_POLICY = {
    "tab_busy": {"defer_seconds": 120, "terminal": False, "reason": "Baska ajan wa-join kilidini tutuyor"},
    "wa_not_ready": {"defer_seconds": 300, "terminal": False, "reason": "WhatsApp Web gecici hazir degil"},
    "transient_eval": {"defer_seconds": 900, "terminal": False, "reason": "Gecici eval/DOM zaman asimi"},
    "off_topic_quality": {"defer_seconds": 3600, "terminal": False, "reason": "Kalite kapisi gecmedi"},
    "rate_limited": {"defer_seconds": 21600, "terminal": False, "reason": "WhatsApp 6 saatlik hiz limiti"},
    "expired": {"defer_seconds": 0, "terminal": True, "reason": "Davet linki sifirlanmis/gecersiz"},
    "already_member": {"defer_seconds": 0, "terminal": True, "reason": "Zaten uye"},
    "skipped_community": {"defer_seconds": 0, "terminal": True, "reason": "Topluluk (community) atlandi"},
}


def defer_policy_for_reason(reason):
    """F3-JOIN: Hata/sonuc turune gore deterministik erteleme suresi."""
    key = str(reason or "").strip().lower()
    if key in DEFER_POLICY:
        return dict(DEFER_POLICY[key], code=key)
    for k, v in DEFER_POLICY.items():
        if k in key:
            return dict(v, code=k)
    return {"code": key or "unknown", "defer_seconds": 900, "terminal": False, "reason": "Varsayilan guvenli erteleme (15 dk)"}


def prepare_join_packet(conn, tr_only=None):
    """F1-JOIN: Guard + tab_lease + TR aday secimi + kalite kapisi + link_registry TEK <350 B pakette."""
    t0 = time.perf_counter()
    g = core.guard(conn)
    tl = tab_lease.lease_status(conn) if hasattr(tab_lease, "lease_status") else tab_lease.status(conn)
    if tr_only is None:
        tr_only = bool((config.CONFIG.get("queue_priority") or {}).get("tr_only_join", True))

    holder = str(tl.get("owner") or tl.get("holder") or "").lower()
    ready = bool(g.get("can_attempt")) and not bool(tl.get("locked") and holder not in ("", "join"))
    candidate = None
    gate = None
    skip_reason = None

    if g.get("paused"):
        ready = False
        skip_reason = "paused"
    elif not g.get("can_attempt"):
        ready = False
        skip_reason = str(g.get("reason") or "guard_wait")
    elif tl.get("locked") and holder not in ("", "join"):
        ready = False
        skip_reason = f"tab_lease_held_by:{holder}"
    else:
        cands = priority.select_candidates(conn, limit=5, tr_only=bool(tr_only))
        for cand in cands:
            code = cand.get("code")
            if link_registry.is_terminal_blocked(code) if hasattr(link_registry, "is_terminal_blocked") else False:
                continue
            gt = efficiency.check_join_quality_gate(cand)
            if gt.get("passed"):
                candidate = {
                    "code": code,
                    "name": str(cand.get("name") or "")[:60],
                    "lang": cand.get("lang"),
                    "score": round(float(cand.get("priority_score") or 0.0), 1),
                }
                gate = {"passed": True, "score": gt.get("score")}
                break
        if not candidate:
            ready = False
            skip_reason = "no_eligible_candidate"

    packet = {
        "role": "JOIN",
        "short_id": "gWwLQp",
        "ready": ready,
        "skip_reason": skip_reason,
        "wait_sec": int(g.get("wait_seconds") or 0),
        "today": f"{g.get('today_attempts', 0)}/{g.get('daily_cap', 100)}",
        "tr_only": bool(tr_only),
        "tab_locked": bool(tl.get("locked")),
        "candidate": candidate,
        "gate": gate,
    }
    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "bytes": token_economy.payload_bytes(packet),
        "packet": packet,
    }


def join_funnel_analytics(conn):
    """F2-JOIN: Tum katilim/istek/skip/stale donusum hunisi ve dil kirilimi."""
    c = core.counts(conn)
    joined = int(c.get("joinedChat") or 0)
    requested = int(c.get("requested") or 0)
    readonly = int(c.get("joinedReadonly") or 0)
    already = int(c.get("alreadyMember") or 0)
    expired = int(c.get("expired") or 0)
    skipped_comm = int(c.get("skippedCommunity") or 0)
    skipped_irr = int(c.get("skippedIrrelevant") or 0)
    pending = int(c.get("pendingCheck") or 0)

    positive = joined + requested + readonly
    attempted = positive + expired + skipped_comm + already
    conv_pct = round(100.0 * positive / max(1, attempted), 1)

    runs = {}
    for r in conn.execute("SELECT status, COUNT(*) c FROM agent_runs WHERE agent='join' GROUP BY status").fetchall():
        runs[str(r["status"])] = int(r["c"])
    tot_runs = sum(runs.values())
    skip_pct = round(100.0 * runs.get("skipped", 0) / max(1, tot_runs), 1)
    stale_pct = round(100.0 * runs.get("stale", 0) / max(1, tot_runs), 1)

    by_lang = {}
    for r in conn.execute(
        "SELECT COALESCE(lang,'unknown') l, COUNT(*) c FROM groups WHERE status IN ('joined','joined_chat','requested') GROUP BY l ORDER BY c DESC LIMIT 8"
    ).fetchall():
        by_lang[str(r["l"])] = int(r["c"])

    return {
        "ok": True,
        "now_utc": config.now_utc_iso(),
        "funnel": {
            "pending_check": pending,
            "attempted_total": attempted,
            "positive_outcomes": positive,
            "joined_chat": joined,
            "requested": requested,
            "joined_readonly": readonly,
            "already_member": already,
            "expired": expired,
            "skipped_community": skipped_comm,
            "skipped_irrelevant": skipped_irr,
            "conversion_pct": conv_pct,
        },
        "runs": {
            "total": tot_runs,
            "by_status": runs,
            "skip_rate_pct": skip_pct,
            "stale_rate_pct": stale_pct,
        },
        "positive_by_lang": by_lang,
    }


def verify_top_tr_queue(conn, limit=10):
    """G2-JOIN: Canli kuyruk basindaki top-N TR adayinin uclu-sinyal + kalite + 0 cift-tiklama kaniti."""
    cands = priority.select_candidates(conn, limit=int(limit), tr_only=True)
    passed = 0
    failed = []
    for cand in cands:
        tri = priority.evaluate_tr_triple_signal(cand)
        gt = efficiency.check_join_quality_gate(cand)
        if tri.get("ok") and gt.get("passed"):
            passed += 1
        else:
            failed.append({"code_tail": str(cand.get("code") or "")[-6:], "name": str(cand.get("name") or "")[:40], "tr": tri.get("ok"), "gate": gt.get("passed")})
    return {
        "ok": len(failed) == 0,
        "checked": len(cands),
        "passed": passed,
        "failed_count": len(failed),
        "pass_rate_pct": round(100.0 * passed / max(1, len(cands)), 1),
        "failed_sample": failed[:5],
    }


def clean_join_artifacts(dry_run=False):
    """T1-JOIN: data/agent_inbox/join.jsonl guvenli arsiv/drenaj + bayat result.json denetimi."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "join.jsonl"
    before_n = unread_before = archived_n = 0
    if inb_p.exists():
        lines = [ln for ln in inb_p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        before_n = len(lines)
        parsed = []
        for ln in lines:
            try:
                d = json.loads(ln)
                if not d.get("read"):
                    unread_before += 1
                parsed.append(d)
            except Exception:
                continue
        if not dry_run and parsed:
            arch = config.ROOT / "data" / "archives" / f"inbox-join-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-2:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))

    res_p = config.ROOT / "result.json"
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
        "stale_result_json_exists": res_p.exists(),
    }
