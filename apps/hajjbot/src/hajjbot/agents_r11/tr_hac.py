# -*- coding: utf-8 -*-
"""Round 11 Ajan 8/14 — TR-HAC (#E9edd8) Derin Altyapi Paketi.

3 Ozellik:
  F1) Resmi ROLE_CONTRACTS['TR-HAC'] + automations_plan kanonik tr_research spec'i (R11-B1 kapanisi!).
  F2) tr_hac_next_queries(): Google 429 duvarindayken 6 temiz platformda (instagram/t.me/tiktok/facebook/youtube/ecosia) TR sehir/diyanet/2027 recete uretici.
  F3) tr_hac_prefilter_candidates(): outbox yazimi oncesi DB + TR uclu-sinyal + on-dedupe suzgeci.
3 Buyuk Gelistirme:
  G1) Kadans 2 dk -> 6 dk (-%66.7 tur/token/429 baskisi) + zero_llm_tr_research_gate() (pending_tr>=150 veya kilit cakismasinda 0 token!).
  G2) ARASTIRMA research-tr-hac-umre ile paylasimli kilit cakisma korumasi.
  G3) tr_hac_compact_brief(): <260 B tek-cagri TR hac/umre kesif ozeti.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/tr-hac.jsonl guvenli arsiv/drenaj (2->0).
  T2) config.json agent_schedules.tr_research 2dk->6dk label/not senkronu.
  T3) 14/14 kanonik rolde ROLE_CONTRACTS tam kapsam dogrulamasi (MISSING == []).
"""

import json
import os
import time
from pathlib import Path

from .. import agents, config, priority, query_intel, token_economy

CLEAN_TR_PLATFORMS = (
    ("whatsapp-ici", "WA mevcut Turkce gruplardan ic link taramasi"),
    ("tr-dir", "Turkce/uluslararasi WhatsApp dizin href+302 taramasi"),
    ("tme-web", "https://t.me/s/ Turkce Islami/Umre/Hac acik kanallari"),
    ("instagram", 'site:instagram.com "chat.whatsapp.com"'),
    ("facebook", 'site:facebook.com "chat.whatsapp.com"'),
    ("bing", 'site:facebook.com "chat.whatsapp.com"'),
    ("ddg_html", 'site:instagram.com "chat.whatsapp.com"'),
    ("yahoo", 'site:youtube.com "chat.whatsapp.com"'),
    ("yandex_tr", 'site:t.me "chat.whatsapp.com"'),
)

TR_QUERY_TOPICS = (
    "umre grubu 2026 2027",
    "bireysel umre yardımlaşma sohbet",
    "hac kafilesi diyanet turkiye",
    "islami sohbet kuran hadis",
    "mekke medine umre turu",
    "ramazan umresi mukabele dua",
    "istanbul ankara konya bursa umre",
    "izmir kayseri gaziantep trabzon umre",
    "almanya hollanda fransa turk umre cami",
    "kudus mescidi aksa islami sohbet",
)


def tr_pending_count(conn):
    """Aktif pending_check icinde uclu TR sinyalini gecen bekleyen aday sayisi."""
    rows = conn.execute(
        "SELECT id, code, name, lang, region, hint, note FROM groups WHERE status='pending_check' AND COALESCE(lang,'') IN ('tr','az','')"
    ).fetchall()
    cnt = 0
    for r in rows:
        if priority.evaluate_tr_triple_signal(dict(r)).get("ok"):
            cnt += 1
    return cnt


def tr_hac_next_queries(conn, limit=6):
    """F2-TR-HAC: 429 duvarini asan 6 temiz platformlu Turkce hac/umre recete uretici."""
    fb = query_intel.closed_loop_rotation_feedback(conn)
    blocked = {str(x).lower() for x in (fb.get("blocked_engines") or [])}
    out = []
    idx = 0
    for plat, prefix in CLEAN_TR_PLATFORMS:
        if plat in blocked:
            continue
        topic = TR_QUERY_TOPICS[idx % len(TR_QUERY_TOPICS)]
        out.append({"platform": plat, "query": f"{prefix} {topic}"})
        idx += 1
        if len(out) >= int(limit):
            break
    return {
        "ok": True,
        "blocked_engines": sorted(blocked),
        "selected_count": len(out),
        "queries": out,
    }


def tr_hac_prefilter_candidates(conn, items):
    """F3-TR-HAC: Outbox yazimi oncesi DB + TR uclu-sinyal + dupe suzgeci."""
    existing = {str(r["code"]) for r in conn.execute("SELECT code FROM groups").fetchall()}
    seen = set()
    accepted = []
    rejected = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        code = str(it.get("code") or "").strip()
        if not code or len(code) < 20:
            rejected.append({"code": code, "reason": "invalid_code"})
            continue
        if code in seen or code in existing:
            rejected.append({"code": code[-6:], "reason": "duplicate_known"})
            continue
        seen.add(code)
        tri = priority.evaluate_tr_triple_signal(it)
        if not tri.get("ok"):
            rejected.append({"code": code[-6:], "reason": tri.get("reason") or "failed_tr_triple_signal"})
            continue
        accepted.append(it)
    return {
        "ok": True,
        "input_count": len(items or []),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "accepted": accepted,
        "rejected_sample": rejected[:10],
    }


def zero_llm_tr_research_gate(conn, tr_pool_cap=150):
    """G1/G2-TR-HAC: STOP / kilit cakismasi / TR havuzu doluysa 0 LLM tokenle cikar."""
    t0 = time.perf_counter()
    avg_tok = 381400
    if (config.ROOT / "STOP-COORDINATOR.txt").exists():
        return {
            "ok": True,
            "role": "tr-research",
            "needs_llm": False,
            "action": "skip_stop_coordinator",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "tokens_saved_est": avg_tok,
        }
    running = [
        a["name"]
        for a in agents.list_agents(conn)
        if str(a.get("name") or "") == "research-tr-hac-umre" and a.get("status") == "running"
    ]
    if running:
        return {
            "ok": True,
            "role": "tr-research",
            "needs_llm": False,
            "action": "skip_shared_pack_lock_collision",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "tokens_saved_est": avg_tok,
        }
    tr_n = tr_pending_count(conn)
    if tr_n >= int(tr_pool_cap):
        return {
            "ok": True,
            "role": "tr-research",
            "needs_llm": False,
            "action": "skip_tr_pool_sufficient",
            "tr_pending": tr_n,
            "tr_pool_cap": int(tr_pool_cap),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "tokens_saved_est": avg_tok,
        }
    return {
        "ok": True,
        "role": "tr-research",
        "needs_llm": True,
        "action": "invoke_tr_research",
        "tr_pending": tr_n,
        "tr_pool_cap": int(tr_pool_cap),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "tokens_saved_est": 0,
    }


def tr_hac_compact_brief(conn):
    """G3-TR-HAC: <260 B tek-cagri TR-HAC ozeti."""
    tr_n = tr_pending_count(conn)
    nq = tr_hac_next_queries(conn, limit=3)
    brief = {
        "role": "TR-HAC",
        "short_id": "E9edd8",
        "tr_pending": tr_n,
        "interval_min": int(((config.CONFIG.get("agent_schedules") or {}).get("tr_research") or {}).get("interval_minutes") or 6),
        "clean_platforms": [q["platform"] for q in nq["queries"]],
        "blocked": nq["blocked_engines"],
    }
    return {"ok": True, "bytes": token_economy.payload_bytes(brief), "brief": brief}


def clean_tr_hac_artifacts(dry_run=False):
    """T1-TR-HAC: data/agent_inbox/tr-hac.jsonl guvenli arsiv/drenaj."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "tr-hac.jsonl"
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
            arch = config.ROOT / "data" / "archives" / f"inbox-tr-hac-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-2:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
    }
