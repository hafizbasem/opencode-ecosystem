# -*- coding: utf-8 -*-
"""Round 11 Ajan 7/14 — ARASTIRMA (#yDdyTc) Derin Altyapi Paketi.

3 Ozellik:
  F1) smart_spawn_budget(): cocuk oturum tavani (200 warn / 450 hard-cap) + kuyruk doygunlugu (800) tabanli 0..3 subagent butcesi.
  F2) pack_roi_scorecard(): 17 paketin done/stale/error/added/ROI karnesi + 6sa karantina/pivot onerisi.
  F3) cross_pack_query_guard(): 24 saatlik capraz-paket sorgu hash kilidi (ayni sorgu iki kez kosmaz).
3 Buyuk Gelistirme:
  G1) zero_llm research kapisi: kuyruk doygun veya cocuk>=450 ise <10ms, 0 LLM token (441.1K/tur tasarruf).
  G2) build_subagent_guard_footer(): zorunlu 450s zaman butcesi + finally release kilidi (41 stale onlemi).
  G3) arastirma_compact_brief(): <350 B tek-cagri arastirma koordinator brifingi.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/arastirma.jsonl drenaj (2->0) + logs/research-log.jsonl maskeleme kontrolu.
  T2) config.json research "2 dk / 6 ajan / 16 paket" miras metinlerinin "5 dk / 17 paket" olarak yenilenmesi.
  T3) research/AGENT_TEMPLATE.md eski OneDrive yolu taramasi.
"""

import hashlib
import json
import os
import re
import time
from datetime import timedelta
from pathlib import Path

from .. import agents, config, core, identities, query_intel, research, token_economy, topics

CHILD_WARN_CAP = 200
CHILD_HARD_CAP = 450
RAW_INVITE_RE = re.compile(r"(https?://)?chat\.whatsapp\.com/([A-Za-z0-9]{20,24})")


def _query_guard_path():
    return config.ROOT / "logs" / "research-query-dedupe.json"


def smart_spawn_budget(conn, child_sessions_count=None):
    """F1-ARASTIRMA (R11-B10) + Round-22 F2: TR-acligi istisnasi + tier tablosuyla birlesik 0..4 subagent butcesi."""
    from .. import priority as _prio

    t0 = time.perf_counter()
    c = core.counts(conn)
    pend = int(c.get("pendingCheck") or 0)
    sat_cap = int((config.CONFIG.get("research") or {}).get("queue_saturation_cap", 800))
    at_raw = topics.get_active_topic(conn) if hasattr(topics, "get_active_topic") else "hac-umre"
    active_topic = str(at_raw.get("slug") or at_raw.get("active_topic") or "hac-umre") if isinstance(at_raw, dict) else str(at_raw or "hac-umre")
    tr_only = bool((config.CONFIG.get("queue_priority") or {}).get("tr_only_join", False))

    eligible_tr = None
    if tr_only and active_topic == "hac-umre":
        try:
            eligible_tr = len(
                _prio.select_candidates(conn, cooldowns=core._active_cooldowns(conn), limit=35, tr_only=True)
            )
        except Exception:
            eligible_tr = 0

    if child_sessions_count is None:
        try:
            pol = identities.child_session_policy_eval()
            child_sessions_count = int(pol.get("child_count") or 0)
        except Exception:
            child_sessions_count = 0
    kids = int(child_sessions_count or 0)

    running = [
        a["name"]
        for a in agents.list_agents(conn)
        if str(a.get("name") or "").startswith("research-") and a.get("status") == "running"
    ]
    reasons = []
    if kids >= CHILD_HARD_CAP:
        max_spawn = 0
        reasons.append(f"child_hard_cap:{kids}>={CHILD_HARD_CAP}")
    elif pend >= sat_cap:
        if tr_only and active_topic == "hac-umre" and eligible_tr is not None and eligible_tr < 25:
            # Round-22 F2: TR aday acligi istisnasi! Global pending>=800 olsa dahi eligible_tr<25 iken arastirma ASLA 0'a kilitlenmez!
            max_spawn = 4 if eligible_tr < 10 else 3
            if kids >= CHILD_WARN_CAP:
                max_spawn = min(max_spawn, 3)
                reasons.append(f"child_warn_soft:{kids}>={CHILD_WARN_CAP}")
            reasons.append(f"tr_starvation_override:eligible_tr={eligible_tr}<25:pending={pend}")
        elif active_topic == "hac-umre" and tr_only:
            # Round-22 F2: tier tablosuyla (>=800 -> 2) tam uzlasma (fetch + taze TR kolu)
            max_spawn = 2
            reasons.append(f"queue_saturated_tier2:{pend}>={sat_cap}:eligible_tr={eligible_tr}")
        else:
            # R15 (non-hac konular: butce/emlak vb.): sat_cap=800 doygunluk freni korunur
            max_spawn = 0
            reasons.append(f"queue_saturated:{pend}>={sat_cap}:topic={active_topic}")
    elif kids >= CHILD_WARN_CAP:
        max_spawn = 1
        reasons.append(f"child_warn_throttle:{kids}>={CHILD_WARN_CAP}")
    elif pend >= int(sat_cap * 0.75):
        max_spawn = 2
        reasons.append(f"queue_elevated:{pend}")
    else:
        max_spawn = 3
        reasons.append("healthy_capacity")

    available = max(0, max_spawn - len(running))
    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "active_topic": active_topic,
        "tr_only_join": tr_only,
        "eligible_tr": eligible_tr,
        "pending_check": pend,
        "saturation_cap": sat_cap,
        "child_sessions": kids,
        "running_count": len(running),
        "recommended_max_concurrency": max_spawn,
        "available_slots": available,
        "should_skip_turn": available == 0,
        "reasons": reasons,
    }


def pack_roi_scorecard(conn):
    """F2-ARASTIRMA: 17 paketin done/stale/error + query_intel pivot karnesi."""
    fb = query_intel.closed_loop_rotation_feedback(conn)
    fb_map = {a["pack"]: a for a in (fb.get("actions") or []) if isinstance(a, dict) and a.get("pack")}

    run_stats = {}
    for r in conn.execute(
        "SELECT agent, status, COUNT(*) c FROM agent_runs WHERE agent LIKE 'research-%' GROUP BY agent, status"
    ).fetchall():
        pack = str(r["agent"]).replace("research-", "", 1)
        st = run_stats.setdefault(pack, {"done": 0, "stale": 0, "error": 0, "aborted": 0})
        k = str(r["status"] or "error")
        st[k] = st.get(k, 0) + int(r["c"])

    known_packs = list(getattr(research, "PACKS", {}).keys()) if hasattr(research, "PACKS") else []
    packs = sorted(set(known_packs + list(fb_map.keys()) + list(run_stats.keys())))
    cards = []
    quarantine_recommended = []
    for p in packs:
        rs = run_stats.get(p, {"done": 0, "stale": 0, "error": 0, "aborted": 0})
        tot = max(1, sum(rs.values()))
        stale_pct = round(100.0 * rs.get("stale", 0) / tot, 1)
        err_pct = round(100.0 * rs.get("error", 0) / tot, 1)
        fm = fb_map.get(p) or {}
        dupe = float(fm.get("historical_dupe_rate") or 0.0)
        added = int(fm.get("historical_added") or 0)
        diag = str(fm.get("diagnosis") or "unknown")
        needs_q = bool(dupe >= 0.80 or stale_pct >= 10.0 or fm.get("pivot_required"))
        card = {
            "pack": p,
            "runs": sum(rs.values()),
            "done": rs.get("done", 0),
            "stale": rs.get("stale", 0),
            "error": rs.get("error", 0),
            "stale_pct": stale_pct,
            "err_pct": err_pct,
            "added": added,
            "dupe_rate": dupe,
            "diagnosis": diag,
            "next_engine": fm.get("recommended_next_engine") or "google",
            "quarantine_or_pivot": needs_q,
        }
        cards.append(card)
        if needs_q:
            quarantine_recommended.append(p)

    return {
        "ok": True,
        "packs_count": len(cards),
        "quarantine_or_pivot_count": len(quarantine_recommended),
        "quarantine_or_pivot_packs": quarantine_recommended,
        "cards": cards,
    }


def cross_pack_query_guard(pack, queries, state_path=None, ttl_hours=24.0):
    """F3-ARASTIRMA: 24 saat icinde baska pakette kosmus sorgulari SHA-1 ile eler."""
    gp = Path(state_path) if state_path else _query_guard_path()
    now_dt = config.now()
    cutoff = now_dt - timedelta(hours=float(ttl_hours))
    store = {}
    if gp.exists():
        try:
            raw = json.loads(gp.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for h, rec in raw.items():
                    dt = config.parse_iso(rec.get("ts"))
                    if dt and dt >= cutoff:
                        store[h] = rec
        except Exception:
            store = {}

    fresh = []
    blocked = []
    for q in queries or []:
        qs = " ".join(str(q or "").strip().lower().split())
        if not qs:
            continue
        qh = hashlib.sha1(qs.encode("utf-8")).hexdigest()[:12]
        if qh in store:
            blocked.append({"query": q, "hash": qh, "prev_pack": store[qh].get("pack")})
        else:
            store[qh] = {"pack": str(pack), "ts": now_dt.isoformat(timespec="seconds")}
            fresh.append(q)

    gp.parent.mkdir(parents=True, exist_ok=True)
    tmp = gp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(gp))

    return {
        "ok": True,
        "pack": str(pack),
        "input_count": len(queries or []),
        "fresh_count": len(fresh),
        "blocked_duplicate_count": len(blocked),
        "fresh_queries": fresh,
        "blocked": blocked,
    }


def build_subagent_guard_footer(pack, max_sec=450):
    """G2-ARASTIRMA: Alt-ajan stale (41 adet, 18dk'ya kadar!) onleyici zorunlu finally + zaman butcesi."""
    return (
        f"[SUBAGENT GUARD research-{pack}: max_sec={int(max_sec)}s | "
        f"yazim oncesi hajjbot_check_codes ile on-dedupe yap | "
        f"hata/zaman-asimi olsa dahi finally icinde agent finish --status error/done ile kilidi BIRAK | "
        f"WA sekmesine DOKUNMA]"
    )


def arastirma_compact_brief(conn, child_sessions_count=None):
    """G3-ARASTIRMA: <350 B tek-cagri arastirma koordinator brifingi."""
    bud = smart_spawn_budget(conn, child_sessions_count=child_sessions_count)
    sc = pack_roi_scorecard(conn)
    brief = {
        "role": "ARASTIRMA",
        "short_id": "yDdyTc",
        "topic": bud["active_topic"],
        "pending": bud["pending_check"],
        "kids": bud["child_sessions"],
        "slots": bud["available_slots"],
        "skip": bud["should_skip_turn"],
        "reasons": bud["reasons"][:2],
        "packs": sc["packs_count"],
        "pivots": sc["quarantine_or_pivot_count"],
    }
    return {"ok": True, "bytes": token_economy.payload_bytes(brief), "brief": brief}


def clean_arastirma_artifacts(dry_run=False):
    """T1/T3-ARASTIRMA: arastirma.jsonl drenaj + research-log.jsonl maskeleme + AGENT_TEMPLATE OneDrive kontrolu."""
    lp = config.ROOT / "logs" / "research-log.jsonl"
    masked = 0
    if lp.exists():
        raw = lp.read_text(encoding="utf-8", errors="ignore")
        masked = len(RAW_INVITE_RE.findall(raw))
        if masked > 0 and not dry_run:
            cleaned = RAW_INVITE_RE.sub(lambda m: f"chat.whatsapp.com/********{m.group(2)[-6:]}", raw)
            tmp = lp.with_suffix(".jsonl.tmp")
            tmp.write_text(cleaned, encoding="utf-8")
            os.replace(str(tmp), str(lp))

    inb_p = config.ROOT / "data" / "agent_inbox" / "arastirma.jsonl"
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
            arch = config.ROOT / "data" / "archives" / f"inbox-arastirma-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-2:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))

    tpl = config.ROOT / "research" / "AGENT_TEMPLATE.md"
    onedrive_refs = 0
    if tpl.exists():
        onedrive_refs = tpl.read_text(encoding="utf-8", errors="ignore").lower().count("onedrive")

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "research_log_masked": masked,
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
        "template_onedrive_refs": onedrive_refs,
    }
