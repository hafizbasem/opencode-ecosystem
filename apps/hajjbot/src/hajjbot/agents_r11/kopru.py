# -*- coding: utf-8 -*-
"""Round 11 Ajan 3/14 — KOPRU (#wIXyz7) Derin Altyapi Paketi.

3 Ozellik:
  F1) channel_delivery_telemetry(): 8 kanal bazli bekleyen/teslim/hata/deadletter & SLA telemetrisi.
  F2) requeue_deadletter(): dead-letter mesajlarini maskeli onizleme + ledger kaydiyla guvenli yeniden kuyruklama.
  F3) queue_agents_chat_mirror(): 🤖 Ajanlar Konuşuyor (agents_chat) icin imzali, thread_id'li, protected ayna kuyruklayici.
3 Buyuk Gelistirme:
  G1) zero_llm_bridge_gate(): bos outbox + taze inbox / STOP / join kilidi aninda <15 ms, 0 LLM token (481.9K/tur tasarruf).
  G2) plan_fair_dispatch_batch(): alerts(100)->command(90)->agents_chat(75) oncelikli + kanal-basi adil dagitim (max_per_channel).
  G3) kopru_compact_status(): <260 B ultra-kompakt kopru ozeti.
3 Temizleme/Yenileme:
  T1) logs/bridge-dongu.log maskeleme/hijyen + data/agent_inbox/kopru.jsonl guvenli arsiv/drenaj (2->0).
  T2) config.json agent_schedules.comptia_bridge not yenilemesi (CompTIA miras metin temizligi).
  T3) scripts/zero-llm-gate.ps1 ValidateSet 'bridge' eklenmesi + Node harness 7/7 dogrulamasi.
"""

import json
import os
import re
import time
from datetime import timedelta
from pathlib import Path

from .. import comptia, config, identities, tab_lease, token_economy

CHANNEL_PRIORITY = {
    "alerts": 100,
    "command": 90,
    "agents_chat": 75,
    "status": 60,
    "celebrations": 50,
    "research": 40,
    "opencode": 30,
    "staging": 20,
}
RAW_INVITE_RE = re.compile(r"(https?://)?chat\.whatsapp\.com/([A-Za-z0-9]{20,24})")


def _mask_preview(text, limit=90):
    s = RAW_INVITE_RE.sub(lambda m: f"chat.whatsapp.com/********{m.group(2)[-6:]}", str(text or ""))
    return s.replace("\n", " ").strip()[:limit]


def channel_delivery_telemetry(window_hours=24.0):
    """F1-KOPRU: Tum 8 kanal icin bekleyen/teslim/hata/deadletter/yas telemetrisi."""
    now_dt = config.now()
    cutoff = now_dt - timedelta(hours=float(window_hours))
    channels = list(CHANNEL_PRIORITY.keys())
    stats = {
        ch: {
            "priority": CHANNEL_PRIORITY[ch],
            "pending": 0,
            "oldest_pending_min": 0.0,
            "enqueued_window": 0,
            "acked_window": 0,
            "failed_window": 0,
            "deadletter": 0,
            "delivery_rate_pct": 100.0,
        }
        for ch in channels
    }

    outbox = comptia._load(comptia.OUTBOX(), [])
    if isinstance(outbox, list):
        for m in outbox:
            if not isinstance(m, dict):
                continue
            ch = str(m.get("channel") or "status").lower()
            st = stats.setdefault(ch, {"priority": 10, "pending": 0, "oldest_pending_min": 0.0, "enqueued_window": 0, "acked_window": 0, "failed_window": 0, "deadletter": 0, "delivery_rate_pct": 100.0})
            st["pending"] += 1
            dt = config.parse_iso(m.get("created_at"))
            if dt:
                age_m = round(max(0.0, (now_dt - dt).total_seconds() / 60.0), 1)
                if age_m > st["oldest_pending_min"]:
                    st["oldest_pending_min"] = age_m

    dl = comptia._load(comptia.DEADLETTER(), [])
    if isinstance(dl, list):
        for m in dl:
            if not isinstance(m, dict):
                continue
            ch = str(m.get("channel") or "status").lower()
            if ch in stats:
                stats[ch]["deadletter"] += 1

    lp = comptia.LEDGER()
    if lp.exists():
        for ln in lp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                rec = json.loads(ln)
            except Exception:
                continue
            dt = config.parse_iso(rec.get("ts") or rec.get("ts_utc"))
            if dt and dt < cutoff:
                continue
            ch = str(rec.get("channel") or "status").lower()
            if ch not in stats:
                continue
            ev = str(rec.get("event") or "")
            if ev == "enqueued":
                stats[ch]["enqueued_window"] += 1
            elif ev == "acked":
                stats[ch]["acked_window"] += 1
            elif ev in ("send_failed", "deadlettered"):
                stats[ch]["failed_window"] += 1

    for ch, st in stats.items():
        denom = st["acked_window"] + st["failed_window"]
        st["delivery_rate_pct"] = round(100.0 * st["acked_window"] / denom, 1) if denom > 0 else 100.0

    return {
        "ok": True,
        "now_utc": config.now_utc_iso(),
        "window_hours": float(window_hours),
        "total_pending": sum(s["pending"] for s in stats.values()),
        "total_deadletter": sum(s["deadletter"] for s in stats.values()),
        "agents_chat_ready": "agents_chat" in comptia.CHANNEL_CONTRACT,
        "channels": stats,
    }


def requeue_deadletter(msg_id=None, dry_run=True):
    """F2-KOPRU: Dead-letter kuyrugundaki mesajlari maskeli onizleme + ledger kaydiyla yeniden kuyruklar."""
    with comptia._outbox_lock():
        dl = comptia._load(comptia.DEADLETTER(), [])
        if not isinstance(dl, list):
            dl = []
        selected = [m for m in dl if isinstance(m, dict) and (msg_id is None or m.get("id") == msg_id)]
        previews = [
            {"id": m.get("id"), "channel": m.get("channel"), "attempts": m.get("attempts", 0), "preview": _mask_preview(m.get("text"))}
            for m in selected[:20]
        ]
        if dry_run or not selected:
            return {
                "ok": True,
                "dry_run": bool(dry_run),
                "matched_count": len(selected),
                "requeued_count": 0,
                "remaining_deadletter": len(dl),
                "previews": previews,
            }

        sel_ids = {m.get("id") for m in selected}
        outbox = comptia._load(comptia.OUTBOX(), [])
        if not isinstance(outbox, list):
            outbox = []
        existing_ids = {m.get("id") for m in outbox if isinstance(m, dict)}
        requeued = 0
        for m in selected:
            nm = dict(m)
            nm["attempts"] = 0
            nm["requeued_at"] = config.now_iso()
            meta = dict(nm.get("meta") or {})
            meta["requeued_from_deadletter"] = True
            nm["meta"] = meta
            if nm.get("id") not in existing_ids:
                outbox.append(nm)
                requeued += 1
                comptia._append_ledger("requeued_from_deadletter", nm.get("id"), nm.get("channel"), "requeue_deadletter")
        kept_dl = [m for m in dl if not (isinstance(m, dict) and m.get("id") in sel_ids)]
        comptia._save(comptia.OUTBOX(), outbox)
        comptia._save(comptia.DEADLETTER(), kept_dl)
        return {
            "ok": True,
            "dry_run": False,
            "matched_count": len(selected),
            "requeued_count": requeued,
            "remaining_deadletter": len(kept_dl),
            "previews": previews,
        }


def queue_agents_chat_mirror(text, sender_sig, thread_id=None, partner_role=None, meta=None):
    """F3-KOPRU: 🤖 Ajanlar Konuşuyor (agents_chat) kanalina imzali, thread'li, protected ayna kuyruklar."""
    sig = str(sender_sig or "").strip()
    if not identities.SIGNATURE_RE.match(sig):
        raise ValueError(f"Gecersiz ajan imzasi (beklenen [ROL #kisaID]): {sig!r}")
    body = str(text or "").strip()
    if not body:
        raise ValueError("Ayna mesaji bos olamaz")
    prefix = f"{sig}" + (f" [T:{thread_id}]" if thread_id else "")
    full_text = f"{prefix} {body}" if not body.startswith(sig) else body
    m = dict(meta or {})
    m.update(
        {
            "protected": True,
            "agents_chat_mirror": True,
            "thread_id": thread_id,
            "partner_role": partner_role,
            "ts_utc": config.now_utc_iso(),
        }
    )
    res = comptia.queue_message(full_text, kind="agents_chat", channel="agents_chat", meta=m)
    msg_id = res.get("id") or (res.get("queued") or {}).get("id")
    return {
        "ok": bool(msg_id or res.get("ok")),
        "channel": "agents_chat",
        "target_chat": "🤖 Ajanlar Konuşuyor",
        "msg_id": msg_id,
        "thread_id": thread_id,
        "protected": True,
        "queued": res.get("queued") or res,
    }


def plan_fair_dispatch_batch(outbox_items=None, max_per_turn=6, max_per_channel=3):
    """G2-KOPRU: Kanal onceligi + kanal-basi adil kota (alerts/command asla celebrations altinda ezilmez)."""
    items = outbox_items if outbox_items is not None else comptia._load(comptia.OUTBOX(), [])
    if not isinstance(items, list):
        items = []
    buckets = {}
    for idx, m in enumerate(items):
        if not isinstance(m, dict):
            continue
        ch = str(m.get("channel") or "status").lower()
        buckets.setdefault(ch, []).append((idx, m))

    ordered_channels = sorted(buckets.keys(), key=lambda c: (-CHANNEL_PRIORITY.get(c, 10), c))
    batch = []
    per_ch_count = {}
    # 1. gecis: her kanaldan oncelik sirasina gore max_per_channel kadar adil sec
    for ch in ordered_channels:
        for _, m in buckets[ch]:
            if len(batch) >= int(max_per_turn):
                break
            if per_ch_count.get(ch, 0) >= int(max_per_channel):
                break
            batch.append(m)
            per_ch_count[ch] = per_ch_count.get(ch, 0) + 1
        if len(batch) >= int(max_per_turn):
            break

    # 2. gecis: kalan slot varsa yuksek oncelikli artanlari doldur
    if len(batch) < int(max_per_turn):
        picked_ids = {id(x) for x in batch}
        for ch in ordered_channels:
            for _, m in buckets[ch]:
                if len(batch) >= int(max_per_turn):
                    break
                if id(m) not in picked_ids:
                    batch.append(m)
                    picked_ids.add(id(m))
                    per_ch_count[ch] = per_ch_count.get(ch, 0) + 1

    return {
        "ok": True,
        "input_total": len(items),
        "selected_count": len(batch),
        "by_channel": per_ch_count,
        "batch": batch,
    }


def zero_llm_bridge_gate(conn, max_inbox_poll_age_sec=90.0):
    """G1-KOPRU: Bos outbox + taze inbox poll / STOP / join kilidi aninda <15 ms'de 0 LLM tokenle cikar."""
    t0 = time.perf_counter()
    avg_tok = 481900
    if (config.ROOT / "STOP-COORDINATOR.txt").exists():
        return {
            "ok": True,
            "role": "bridge",
            "needs_llm": False,
            "action": "skip_stop_coordinator",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "tokens_saved_est": avg_tok,
        }
    tl = tab_lease.lease_status(conn) if hasattr(tab_lease, "lease_status") else tab_lease.status(conn)
    if tl.get("locked") and str(tl.get("holder") or "").lower() not in ("", "bridge", "kopru"):
        return {
            "ok": True,
            "role": "bridge",
            "needs_llm": False,
            "action": "skip_tab_lease_busy",
            "holder": tl.get("holder"),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "tokens_saved_est": avg_tok,
        }
    outbox = comptia._load(comptia.OUTBOX(), [])
    pending_n = len(outbox) if isinstance(outbox, list) else 0
    bstate = comptia._load(comptia.BRIDGE(), {})
    last_poll = config.parse_iso(bstate.get("last_inbox_poll_at")) if isinstance(bstate, dict) else None
    poll_age = (config.now() - last_poll).total_seconds() if last_poll else 9999.0

    if pending_n == 0 and poll_age < float(max_inbox_poll_age_sec):
        return {
            "ok": True,
            "role": "bridge",
            "needs_llm": False,
            "action": "skip_empty_outbox_fresh_inbox",
            "outbox_pending": 0,
            "inbox_poll_age_sec": round(poll_age, 1),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "tokens_saved_est": avg_tok,
        }
    return {
        "ok": True,
        "role": "bridge",
        "needs_llm": True,
        "action": "invoke_bridge_io",
        "outbox_pending": pending_n,
        "inbox_poll_age_sec": round(poll_age, 1),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "tokens_saved_est": 0,
    }


def kopru_compact_status():
    """G3-KOPRU: <260 B ultra-kompakt kopru ozeti."""
    tel = channel_delivery_telemetry(window_hours=24.0)
    mi = comptia.unified_messaging_integrity_audit()
    compact = {
        "role": "KOPRU",
        "short_id": "wIXyz7",
        "pending": tel["total_pending"],
        "deadletter": tel["total_deadletter"],
        "lost_out": int((mi.get("outbox") or {}).get("lost_messages_count") or 0),
        "lost_in": int((mi.get("inbox") or {}).get("lost_inbox_count") or 0),
        "agents_chat": tel["agents_chat_ready"],
        "by_ch": {k: v["pending"] for k, v in tel["channels"].items() if v["pending"] > 0},
    }
    return {"ok": True, "bytes": token_economy.payload_bytes(compact), "status": compact}


def clean_kopru_artifacts(dry_run=False):
    """T1-KOPRU: bridge-dongu.log maskeleme/hijyen + kopru.jsonl guvenli arsiv/drenaj."""
    lp = config.ROOT / "logs" / "bridge-dongu.log"
    masked = 0
    log_bytes = 0
    if lp.exists():
        raw = lp.read_text(encoding="utf-8", errors="ignore")
        log_bytes = lp.stat().st_size
        hits = RAW_INVITE_RE.findall(raw)
        masked = len(hits)
        if masked > 0 and not dry_run:
            cleaned = RAW_INVITE_RE.sub(lambda m: f"chat.whatsapp.com/********{m.group(2)[-6:]}", raw)
            tmp = lp.with_suffix(".log.tmp")
            tmp.write_text(cleaned, encoding="utf-8")
            os.replace(str(tmp), str(lp))

    inb_p = config.ROOT / "data" / "agent_inbox" / "kopru.jsonl"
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
            arch = config.ROOT / "data" / "archives" / f"inbox-kopru-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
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
        "log_bytes": log_bytes,
        "raw_invites_masked": masked,
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
    }
