# -*- coding: utf-8 -*-
"""Round 11 Ajan 6/14 — VALIDATE (#GSba3n) Derin Altyapi Paketi.

3 Ozellik:
  F1) diagnose_unchecked_pool(): 600 unchecked kuyrugunun adli rontgeni (fresh / backoff / due / quarantined / stuck).
  F2) adaptive_429_shield(): gercek HTTP 429 oranina gore is parcacigi ve bekleme suresi otomatik kiskaci.
  F3) validate_compact_summary(): <280 B kompakt dogrulama + link-health oneri ozeti.
3 Buyuk Gelistirme:
  G1) gc_validate_retry_state(): artik unchecked olmayan kodlari state.validate_retry_state icinden temizleyen cop toplayici.
  G2) prefilter_outbox_codes(): HTTP istegi atmadan once DB + link_registry terminal kontrolu ile bos HTTP elemeleri.
  G3) %100 zero-LLM deterministik validate + <300 B cikti (700.8K / 20.02x butce ihlalini 0 tokene indirir).
3 Temizleme/Yenileme:
  T1) Canli validate_retry_state GC (yedekli).
  T2) data/agent_inbox/validate.jsonl (2 okunmamis) guvenli arsiv/drenaj + inbox/outbox bos dosya denetimi.
  T3) config.json agent_schedules.validate eski "(3 dk)" notunun 6 dk + zero-LLM olarak yenilenmesi.
"""

import json
import os
import time
from pathlib import Path

from .. import config, db, link_registry, token_economy, validate


def diagnose_unchecked_pool(conn):
    """F1-VALIDATE (R11-B11): unchecked kayitlarinin neden taze/donmus oldugunu kova kova rontgenler."""
    t0 = time.perf_counter()
    now_dt = config.now()
    retry_map = db.get_state(conn, "validate_retry_state", {}) or {}
    if not isinstance(retry_map, dict):
        retry_map = {}

    rows = conn.execute(
        "SELECT id, code, name, validated_at, validation_note, found_at FROM groups WHERE status='unchecked'"
    ).fetchall()

    buckets = {
        "fresh_unvalidated": 0,
        "backoff_due_now": 0,
        "in_backoff_waiting": 0,
        "quarantined": 0,
        "validated_at_stuck_invalid": 0,
    }
    by_note = {}
    for r in rows:
        code = str(r["code"] or "")
        val_at = r["validated_at"]
        note = str(r["validation_note"] or "").strip() or "(none)"
        by_note[note[:40]] = by_note.get(note[:40], 0) + 1
        rs = retry_map.get(code)
        if isinstance(rs, dict):
            next_at = config.parse_iso(rs.get("next_retry_at"))
            if int(rs.get("attempts") or 0) >= validate.MAX_TRANSIENT_RETRIES and next_at and next_at > now_dt:
                buckets["quarantined"] += 1
            elif next_at and next_at > now_dt:
                buckets["in_backoff_waiting"] += 1
            else:
                buckets["backoff_due_now"] += 1
        elif not val_at:
            buckets["fresh_unvalidated"] += 1
        else:
            buckets["validated_at_stuck_invalid"] += 1

    top_notes = sorted(by_note.items(), key=lambda x: -x[1])[:6]
    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "total_unchecked": len(rows),
        "retry_state_entries": len(retry_map),
        "buckets": buckets,
        "top_validation_notes": top_notes,
        "recommend_link_health_preprobe": buckets["fresh_unvalidated"] == 0 and buckets["backoff_due_now"] == 0,
    }


def adaptive_429_shield(rate_429_count, total_probed, base_threads=12):
    """F2-VALIDATE: HTTP 429 oranina gore dinamik eszamanlilik ve bekleme kalkani."""
    tot = max(1, int(total_probed or 0))
    r429 = max(0, int(rate_429_count or 0))
    ratio = r429 / tot
    base = max(1, int(base_threads or 12))
    if ratio >= 0.40 or r429 >= 15:
        return {"mode": "shield_hard", "threads": 1, "delay_sec": 3.0, "cooldown_sec": 900, "ratio_429": round(ratio, 3)}
    if ratio >= 0.15 or r429 >= 5:
        return {"mode": "shield_medium", "threads": max(2, base // 4), "delay_sec": 1.2, "cooldown_sec": 300, "ratio_429": round(ratio, 3)}
    if r429 > 0:
        return {"mode": "shield_light", "threads": max(4, base // 2), "delay_sec": 0.4, "cooldown_sec": 60, "ratio_429": round(ratio, 3)}
    return {"mode": "full_speed", "threads": base, "delay_sec": 0.0, "cooldown_sec": 0, "ratio_429": 0.0}


def gc_validate_retry_state(conn, dry_run=False):
    """G1-VALIDATE: Artik unchecked olmayan kodlarin olu validate_retry_state kayitlarini temizler."""
    raw = db.get_state(conn, "validate_retry_state", {}) or {}
    if not isinstance(raw, dict):
        return {"ok": True, "dry_run": bool(dry_run), "before_entries": 0, "after_entries": 0, "removed": 0, "bytes_before": 0, "bytes_after": 0}
    bytes_before = len(json.dumps(raw, ensure_ascii=False).encode("utf-8"))
    unchecked_codes = {
        str(r["code"]) for r in conn.execute("SELECT code FROM groups WHERE status='unchecked'").fetchall()
    }
    kept = {k: v for k, v in raw.items() if k in unchecked_codes}
    removed = len(raw) - len(kept)
    bytes_after = len(json.dumps(kept, ensure_ascii=False).encode("utf-8"))
    if not dry_run and removed > 0:
        db.set_state(conn, "validate_retry_state", kept)
        conn.commit()
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "before_entries": len(raw),
        "after_entries": len(kept),
        "removed": removed,
        "bytes_before": bytes_before,
        "bytes_after": bytes_after,
    }


def prefilter_outbox_codes(conn, codes):
    """G2-VALIDATE: HTTP istegi atmadan once DB + link_registry terminal kontrolu ile bos istekleri eler."""
    clean = []
    seen = set()
    skipped_db = 0
    skipped_registry = 0
    existing = {str(r["code"]) for r in conn.execute("SELECT code FROM groups").fetchall()}
    for c in codes or []:
        code = str(c or "").strip()
        if not code or code in seen:
            continue
        seen.add(code)
        if code in existing:
            skipped_db += 1
            continue
        if hasattr(link_registry, "is_terminal_blocked") and link_registry.is_terminal_blocked(code):
            skipped_registry += 1
            continue
        clean.append(code)
    return {
        "ok": True,
        "input_unique": len(seen),
        "eligible_for_http": len(clean),
        "skipped_in_db": skipped_db,
        "skipped_registry_terminal": skipped_registry,
        "http_calls_saved": skipped_db + skipped_registry,
        "eligible_codes": clean,
    }


def validate_compact_summary(conn):
    """F3-VALIDATE: <280 B kompakt dogrulama ozeti."""
    diag = diagnose_unchecked_pool(conn)
    cap = validate.recommended_validate_capacity(conn)
    ob_dir = config.ROOT / "inbox" / "outbox"
    ob_files = len([p for p in ob_dir.glob("*") if p.is_file()]) if ob_dir.exists() else 0
    summary = {
        "role": "VALIDATE",
        "short_id": "GSba3n",
        "outbox_files": ob_files,
        "unchecked": diag["total_unchecked"],
        "fresh": diag["buckets"]["fresh_unvalidated"],
        "due": diag["buckets"]["backoff_due_now"],
        "stuck_invalid": diag["buckets"]["validated_at_stuck_invalid"],
        "mode": cap.get("mode"),
        "preprobe_rec": diag["recommend_link_health_preprobe"],
    }
    return {
        "ok": True,
        "bytes": token_economy.payload_bytes(summary),
        "summary": summary,
        "diagnose": diag,
    }


def clean_validate_artifacts(dry_run=False):
    """T2-VALIDATE: validate.jsonl guvenli arsiv/drenaj + inbox/outbox bos dosya denetimi."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "validate.jsonl"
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
            arch = config.ROOT / "data" / "archives" / f"inbox-validate-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-2:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))

    ob_dir = config.ROOT / "inbox" / "outbox"
    empty_files = []
    if ob_dir.exists():
        for p in ob_dir.glob("*"):
            if p.is_file() and p.stat().st_size == 0:
                empty_files.append(p.name)
                if not dry_run:
                    p.unlink(missing_ok=True)
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
        "empty_outbox_files_removed": len(empty_files),
    }
