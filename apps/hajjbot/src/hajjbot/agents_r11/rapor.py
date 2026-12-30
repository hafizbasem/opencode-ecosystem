# -*- coding: utf-8 -*-
"""Round 11 Ajan 11/14 — RAPOR (#WkZb1G) Derin Altyapi Paketi.

3 Ozellik:
  F1) compute_report_delta(): onceki anlik goruntuye (logs/report-prev-snapshot.json) gore 3 satirlik degisim kutusu.
  F2) multi_topic_executive_breakdown(): hac-umre / butce / emlak / turkiye-genel yonetici kirilimi.
  F3) prune_old_reports(keep=30): eski reports/rapor-*.md dosyalarini data/archives/reports/ altina guvenli arsivleme.
3 Buyuk Gelistirme:
  G1) zero_llm report delta-skip: DB degismediyse 0 disk yazimi + 0 LLM tokeni (~110 B, <15ms).
  G2) verify_report_masked(): raporlarda ham 22-kar davet kodu sizmasi olmadigini dogrulayan/maskeleyen kapı.
  G3) rapor_compact_brief(): <320 B delta + konu kirilimli kompakt rapor ozeti.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/rapor.jsonl drenaj (2->0) + reports/ envanter taramasi.
  T2) logs/report-latest.md ham davet kodu denetimi.
  T3) config.json agent_schedules.report not yenilemesi.
"""

import json
import os
import re
import shutil
import time
from pathlib import Path

from .. import config, core, token_economy, topics

RAW_INVITE_RE = re.compile(r"(https?://)?chat\.whatsapp\.com/([A-Za-z0-9]{20,24})")


def _prev_snap_path():
    return config.ROOT / "logs" / "report-prev-snapshot.json"


def compute_report_delta(conn, save_snapshot=True):
    """F1-RAPOR: Onceki rapor anlik goruntusune gore +joined/+requested/+-pending farklari."""
    t0 = time.perf_counter()
    c = core.counts(conn)
    cur = {
        "total": sum(int(v) for v in c.values()),
        "joinedChat": int(c.get("joinedChat") or 0),
        "requested": int(c.get("requested") or 0),
        "pendingCheck": int(c.get("pendingCheck") or 0),
        "unchecked": int(c.get("unchecked") or 0),
        "expired": int(c.get("expired") or 0),
        "skippedIrrelevant": int(c.get("skippedIrrelevant") or 0),
    }
    sp = _prev_snap_path()
    prev = None
    if sp.exists():
        try:
            prev = json.loads(sp.read_text(encoding="utf-8")).get("counts")
        except Exception:
            prev = None

    deltas = {k: (cur[k] - int(prev.get(k, cur[k]))) if isinstance(prev, dict) else 0 for k in cur}
    unchanged = isinstance(prev, dict) and all(v == 0 for v in deltas.values())

    def _fmt(v):
        return f"+{v}" if v > 0 else str(v)

    delta_box = (
        f"Son Turdan Bu Yana Değişim ({config.now().strftime('%H:%M')}):\n"
        f"- Katılım: {cur['joinedChat']} ({_fmt(deltas['joinedChat'])}) | İstek: {cur['requested']} ({_fmt(deltas['requested'])})\n"
        f"- Kuyruk: {cur['pendingCheck']} ({_fmt(deltas['pendingCheck'])}) | Toplam: {cur['total']} ({_fmt(deltas['total'])})"
    )

    if save_snapshot:
        sp.parent.mkdir(parents=True, exist_ok=True)
        tmp = sp.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"ts_utc": config.now_utc_iso(), "counts": cur}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(str(tmp), str(sp))

    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "unchanged": unchanged,
        "counts": cur,
        "deltas": deltas,
        "delta_box": delta_box,
    }


def multi_topic_executive_breakdown(conn):
    """F2-RAPOR: Tum konularin (hac-umre/butce/emlak/turkiye-genel) tek-bakis yonetici kirilimi."""
    dash = topics.topic_yield_dashboard(conn)
    rows = []
    for t in (dash.get("topics") or []):
        rows.append(
            {
                "slug": t.get("slug"),
                "active": bool(t.get("active")),
                "total": int(t.get("total") or 0),
                "pending": int(t.get("pending_check") or 0),
                "joined": int(t.get("joined") or 0),
                "valid_rate_pct": float(t.get("valid_rate_pct") or 0.0),
            }
        )
    return {
        "ok": True,
        "active_topic": dash.get("active_topic"),
        "topics_count": len(rows),
        "topics": rows,
    }


def prune_old_reports(keep=30, dry_run=True):
    """F3-RAPOR: reports/rapor-*.md dosyalarinda son N=30 raporu korur, eskileri arsivler."""
    rdir = config.ROOT / "reports"
    if not rdir.exists():
        return {"ok": True, "dry_run": bool(dry_run), "total_reports": 0, "archived_count": 0, "kept_count": 0}
    files = sorted(rdir.glob("rapor-*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    keep_n = max(1, int(keep or 30))
    to_archive = files[keep_n:]
    archived = []
    if not dry_run and to_archive:
        adir = config.ROOT / "data" / "archives" / "reports"
        adir.mkdir(parents=True, exist_ok=True)
        for p in to_archive:
            dst = adir / p.name
            shutil.move(str(p), str(dst))
            archived.append(p.name)
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "total_reports": len(files),
        "kept_count": min(len(files), keep_n),
        "archive_candidates": len(to_archive),
        "archived_count": len(archived),
    }


def verify_report_masked(text, sanitize=False):
    """G2-RAPOR: Raporlarda ham 22-karakter davet kodu sizmasini tespit eder / maskeler."""
    raw = str(text or "")
    hits = RAW_INVITE_RE.findall(raw)
    cleaned = RAW_INVITE_RE.sub(lambda m: f"chat.whatsapp.com/********{m.group(2)[-6:]}", raw) if (sanitize and hits) else raw
    return {
        "ok": len(hits) == 0,
        "raw_invite_hits": len(hits),
        "sanitized": bool(sanitize and hits),
        "text": cleaned,
    }


def rapor_compact_brief(conn, since_hash=None):
    """G3-RAPOR: <320 B (degismediyse ~110 B) delta + cok-konulu kompakt rapor brifingi."""
    d = compute_report_delta(conn, save_snapshot=False)
    tb = multi_topic_executive_breakdown(conn)
    brief = {
        "role": "RAPOR",
        "short_id": "WkZb1G",
        "total": d["counts"]["total"],
        "joined": d["counts"]["joinedChat"],
        "pending": d["counts"]["pendingCheck"],
        "delta_joined": d["deltas"]["joinedChat"],
        "delta_pending": d["deltas"]["pendingCheck"],
        "topics": {t["slug"]: t["total"] for t in tb["topics"]},
    }
    env = token_economy.delta_envelope("rapor:brief", brief, since_hash=since_hash)
    if env.get("unchanged"):
        return env
    env["brief"] = brief
    env["bytes"] = token_economy.payload_bytes(brief)
    return env


def clean_rapor_artifacts(dry_run=False):
    """T1/T2-RAPOR: rapor.jsonl drenaj + reports/ envanteri + report-latest.md maskeleme kontrolu."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "rapor.jsonl"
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
            arch = config.ROOT / "data" / "archives" / f"inbox-rapor-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-2:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))

    rep_p = config.ROOT / "logs" / "report-latest.md"
    raw_hits = 0
    if rep_p.exists():
        vm = verify_report_masked(rep_p.read_text(encoding="utf-8", errors="ignore"), sanitize=False)
        raw_hits = vm["raw_invite_hits"]

    pr = prune_old_reports(keep=30, dry_run=True)
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
        "report_latest_raw_invites": raw_hits,
        "reports_total": pr["total_reports"],
        "reports_archive_candidates": pr["archive_candidates"],
    }
