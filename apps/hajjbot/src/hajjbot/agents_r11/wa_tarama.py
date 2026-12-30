# -*- coding: utf-8 -*-
"""Round 11 Ajan 9/14 — WA-TARAMA (#TZtvm8) Derin Altyapi Paketi.

3 Ozellik:
  F1) select_incremental_scan_batch(): artimli sohbet checkpoint + verim/yas oncelikli top-25 dilim secici (284->25 = -%91).
  F2) browser/wa_scan_readonly_expr.js: 0 tiklama, 0 gonderim, 0 katilim, 0 navigasyon salt-okunur DOM cikarici.
  F3) ingest_wa_scan_results(): DB+link_registry on-dedupe + score_wa_scan_link kalite puani + outbox + logs/wa-scan-last.json.
3 Buyuk Gelistirme:
  G1) Artimli 25-sohbet dilimleme + <280 B wa_scan_compact_brief().
  G2) zero_llm_wa_scan_gate(): STOP / paused / tab_lease kilitli / <6 saat icinde taranmissa 0 token cikis.
  G3) automations_plan kanonik wa_scan spec'i + never_observed kapanisi.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/wa-tarama.jsonl drenaj (2->0).
  T2) ROLE_CONTRACTS['WA-TARAMA'] yasaklarina grup_katilimi ve liste_degistirme eklenmesi.
  T3) config.json wa_scan not yenilemesi + .gitignore wa_scan_checkpoint.json eklenmesi.
"""

import json
import os
import time
from datetime import timedelta
from pathlib import Path

from .. import config, core, link_registry, tab_lease, token_economy


def _checkpoint_path():
    return config.ROOT / "data" / "wa_scan_checkpoint.json"


def _last_scan_path():
    return config.ROOT / "logs" / "wa-scan-last.json"


def _load_checkpoint():
    p = _checkpoint_path()
    if not p.exists():
        return {"version": 1, "updated_at_utc": None, "chats": {}}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("chats"), dict):
            return d
    except Exception:
        pass
    return {"version": 1, "updated_at_utc": None, "chats": {}}


def _save_checkpoint(cp):
    p = _checkpoint_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    cp["updated_at_utc"] = config.now_utc_iso()
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cp, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(p))


def select_incremental_scan_batch(chat_names=None, batch_size=25):
    """F1-WA-TARAMA: 284 grubu bastan taramak yerine verim+yas oncelikli top-25 artimli dilim secer."""
    t0 = time.perf_counter()
    cp = _load_checkpoint()
    chats_meta = cp.get("chats") or {}

    if chat_names is None:
        sp = config.ROOT / "lists" / "kullanici-gruplari-snapshot.json"
        chat_names = []
        if sp.exists():
            try:
                raw = json.loads(sp.read_text(encoding="utf-8"))
                arr = raw.get("gruplar") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
                for g in arr:
                    if isinstance(g, dict):
                        nm = str(g.get("header_adi") or g.get("ad") or g.get("name") or "").strip()
                        if nm:
                            chat_names.append(nm)
            except Exception:
                pass

    now_dt = config.now()
    scored = []
    for nm in chat_names or []:
        rec = chats_meta.get(nm) or {}
        last_dt = config.parse_iso(rec.get("last_scanned_at"))
        age_hours = round((now_dt - last_dt).total_seconds() / 3600.0, 1) if last_dt else 9999.0
        scans = int(rec.get("scans_count") or 0)
        new_tot = int(rec.get("new_links_total") or 0)
        yield_rate = (new_tot / scans) if scans > 0 else 1.0  # Hic taranmamis sohbetlere kesif onceligi
        # Kendi operasyon kanallarimizi tarama disi tut
        low = nm.lower()
        if any(skip in low for skip in ("hajjbot ·", "opencode ·", "ajanlar konuşuyor", "link")):
            continue
        score = min(age_hours, 240.0) * 0.5 + yield_rate * 40.0 + (30.0 if scans == 0 else 0.0)
        scored.append({"chat": nm, "age_hours": age_hours, "scans": scans, "yield_rate": round(yield_rate, 2), "score": round(score, 1)})

    scored.sort(key=lambda x: (-x["score"], x["chat"]))
    picked = scored[: max(1, int(batch_size))]
    reduction_pct = round(100.0 * (1.0 - (len(picked) / max(1, len(scored)))), 1) if scored else 0.0
    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "total_eligible_chats": len(scored),
        "batch_size": len(picked),
        "scope_reduction_pct": reduction_pct,
        "batch": picked,
    }


def ingest_wa_scan_results(conn, chat_name, extracted_codes, write_outbox=True):
    """F3-WA-TARAMA: Bulunan davet kodlarini on-dedupe + kalite puaniyla outbox'a yazar ve checkpoint/nabiz gunceller."""
    existing = {str(r["code"]) for r in conn.execute("SELECT code FROM groups").fetchall()}
    seen = set()
    fresh_scored = []
    dupes = 0
    for raw_c in extracted_codes or []:
        code = str(raw_c or "").strip()
        if len(code) < 20 or len(code) > 24 or code in seen:
            continue
        seen.add(code)
        if code in existing or (hasattr(link_registry, "is_terminal_blocked") and link_registry.is_terminal_blocked(code)):
            dupes += 1
            continue
        sc = (
            link_registry.score_wa_scan_link({"code": code, "source": "whatsapp-ici", "name": chat_name, "hint": chat_name})
            if hasattr(link_registry, "score_wa_scan_link")
            else {"score": 50}
        )
        fresh_scored.append({"code": code, "score": sc.get("delta", sc.get("score", 50)) if isinstance(sc, dict) else 50})

    outbox_file = None
    if write_outbox and fresh_scored:
        ob_dir = config.ROOT / "inbox" / "outbox"
        ob_dir.mkdir(parents=True, exist_ok=True)
        fname = f"whatsapp-ici__{config.now().strftime('%Y%m%d-%H%M%S')}.txt"
        fp = ob_dir / fname
        lines = [f"https://chat.whatsapp.com/{x['code']} # wa-scan:{chat_name} score={x['score']}" for x in fresh_scored]
        fp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        outbox_file = str(fp)

    # Checkpoint + wa-scan-last.json guncelle (never_observed kapanisi!)
    cp = _load_checkpoint()
    rec = cp["chats"].get(chat_name) or {"scans_count": 0, "links_found_total": 0, "new_links_total": 0}
    rec["scans_count"] = int(rec.get("scans_count") or 0) + 1
    rec["links_found_total"] = int(rec.get("links_found_total") or 0) + len(seen)
    rec["new_links_total"] = int(rec.get("new_links_total") or 0) + len(fresh_scored)
    rec["last_scanned_at"] = config.now_iso()
    cp["chats"][chat_name] = rec
    _save_checkpoint(cp)

    last_rec = {
        "at": config.now_iso(),
        "at_utc": config.now_utc_iso(),
        "chat": str(chat_name),
        "found_unique": len(seen),
        "fresh_written": len(fresh_scored),
        "dupes_skipped": dupes,
        "outbox_file": outbox_file,
    }
    lp = _last_scan_path()
    lp.parent.mkdir(parents=True, exist_ok=True)
    lp.write_text(json.dumps(last_rec, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"ok": True, **last_rec}


def zero_llm_wa_scan_gate(conn, min_interval_hours=6.0):
    """G2-WA-TARAMA: STOP / paused / tab_lease kilitli / 6 saat dolmamissa 0 LLM tokenle cikar."""
    t0 = time.perf_counter()
    avg_tok = 137100
    if (config.ROOT / "STOP-COORDINATOR.txt").exists():
        return {"ok": True, "role": "wa-scan", "needs_llm": False, "action": "skip_stop_coordinator", "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2), "tokens_saved_est": avg_tok}
    if core.guard(conn).get("paused"):
        return {"ok": True, "role": "wa-scan", "needs_llm": False, "action": "skip_paused", "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2), "tokens_saved_est": avg_tok}
    tl = tab_lease.lease_status(conn) if hasattr(tab_lease, "lease_status") else tab_lease.status(conn)
    if tl.get("locked"):
        return {"ok": True, "role": "wa-scan", "needs_llm": False, "action": "skip_tab_lease_busy", "holder": tl.get("owner") or tl.get("holder"), "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2), "tokens_saved_est": avg_tok}
    lp = _last_scan_path()
    if lp.exists():
        try:
            d = json.loads(lp.read_text(encoding="utf-8"))
            dt = config.parse_iso(d.get("at") or d.get("at_utc"))
            if dt and (config.now() - dt) < timedelta(hours=float(min_interval_hours)):
                return {"ok": True, "role": "wa-scan", "needs_llm": False, "action": "skip_interval_not_due", "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2), "tokens_saved_est": avg_tok}
        except Exception:
            pass
    return {"ok": True, "role": "wa-scan", "needs_llm": True, "action": "invoke_wa_scan", "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2), "tokens_saved_est": 0}


def wa_scan_compact_brief(batch_size=25):
    """G1-WA-TARAMA: <280 B kompakt tarama ozeti."""
    sel = select_incremental_scan_batch(batch_size=batch_size)
    cp = _load_checkpoint()
    brief = {
        "role": "WA-TARAMA",
        "short_id": "TZtvm8",
        "eligible_chats": sel["total_eligible_chats"],
        "next_batch": sel["batch_size"],
        "scope_cut_pct": sel["scope_reduction_pct"],
        "tracked_chats": len(cp.get("chats") or {}),
        "readonly_expr": "browser/wa_scan_readonly_expr.js",
    }
    return {"ok": True, "bytes": token_economy.payload_bytes(brief), "brief": brief}


def clean_wa_tarama_artifacts(dry_run=False):
    """T1-WA-TARAMA: data/agent_inbox/wa-tarama.jsonl guvenli arsiv/drenaj."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "wa-tarama.jsonl"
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
            arch = config.ROOT / "data" / "archives" / f"inbox-wa-tarama-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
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
