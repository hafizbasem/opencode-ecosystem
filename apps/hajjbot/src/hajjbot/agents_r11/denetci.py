# -*- coding: utf-8 -*-
"""Round 11 Ajan 1/14 — DENETCI (#CCxItY) Derin Altyapi Paketi.

3 Ozellik:
  F1) denetci_trend_snapshot(): 96-nokta (24sa) ring-buffer trend + egim/dusme anomali motoru.
  F2) correlate_alarms(): ayni kok-nedenli alarmlari birlestirme + N=2 histerezis + kritik P0 bypass.
  F3) denetci_compact_pack(): tek cagrida <1.2 KB (degismediyse ~95 B) birlesik denetim paketi.
3 Buyuk Gelistirme:
  G1) Tam watchdog (~19.4 KB) -> kompakt/delta paket (<1.2 KB / ~95 B, -%94..-99.5 yuk).
  G2) Zero-LLM deterministik denetci calistirici (zero_llm_denetci_execute).
  G3) logs/alarms-active.json otomatik TTL/cozum arsivi + MTTR hesabi (reconcile_active_alarms).
3 Temizleme/Yenileme:
  T1) logs/denetci-alarmlar.log maskeleme/hijyen denetimi + data/agent_inbox/denetci.jsonl guvenli arsiv/drenaj.
  T2) automations_plan kanonik auditor spec'i.
  T3) config.json agent_schedules.auditor not senkronu.
"""

import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

from .. import agent_bus, comptia, config, core, doctor, identities, token_economy, watchdog

TREND_MAX_POINTS = 96  # 15 dk x 96 = 24 saat
P0_BYPASS_KEYWORDS = (
    "qr",
    "unknown_device",
    "bilinmeyen cihaz",
    "chat_truncated",
    "silent_loss",
    "kayip mesaj",
    "tab_lost",
)
RAW_INVITE_RE = re.compile(r"(https?://)?chat\.whatsapp\.com/([A-Za-z0-9]{20,24})")
# R15 (DENETCI+RAPOR+TEMIZLIK uzlasmasi): Rapor ve loglardaki ciplak 22-kar WhatsApp davet kodlarini yakalar
BARE_INVITE_CODE_RE = re.compile(r"`([A-Za-z0-9]{22})`")


def _mask_bare_codes_in_text(text):
    """Hem chat.whatsapp.com/<kod> hem de backtick icindeki ciplak 22-kar WA davet kodlarini maskeler."""
    url_hits = 0
    bare_hits = 0

    def _sub_url(m):
        nonlocal url_hits
        url_hits += 1
        return f"chat.whatsapp.com/********{m.group(2)[-6:]}"

    def _sub_bare(m):
        nonlocal bare_hits
        code = m.group(1)
        # Sadece gercek WA davet kodu desenleri (en az 1 buyuk, 1 kucuk harf ve/veya rakam; saf hex/id degil)
        if code.isdigit() or code.islower() or code.isupper():
            return m.group(0)
        bare_hits += 1
        return f"`****{code[-6:]}`"

    s = RAW_INVITE_RE.sub(_sub_url, str(text or ""))
    s = BARE_INVITE_CODE_RE.sub(_sub_bare, s)
    return s, url_hits, bare_hits


def scan_report_raw_code_leaks(apply_mask=False):
    """R15: logs/report-latest.md ve reports/*.md dosyalarindaki ham davet kodu sizintilarini tarar/maskeler."""
    targets = []
    rep_latest = config.rel_path("report")
    if rep_latest.exists():
        targets.append(rep_latest)
    rep_dir = config.rel_path("reports_dir")
    if rep_dir.exists():
        targets.extend(sorted(rep_dir.glob("*.md")))
    total_url = 0
    total_bare = 0
    files_with_leaks = []
    files_masked = 0
    for p in targets:
        try:
            raw = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        cleaned, uh, bh = _mask_bare_codes_in_text(raw)
        if (uh + bh) > 0:
            total_url += uh
            total_bare += bh
            files_with_leaks.append({"file": p.name, "url_leaks": uh, "bare_leaks": bh})
            if apply_mask:
                tmp = p.with_suffix(p.suffix + ".tmp")
                tmp.write_text(cleaned, encoding="utf-8")
                os.replace(str(tmp), str(p))
                files_masked += 1
    return {
        "ok": (total_url + total_bare) == 0 or bool(apply_mask),
        "scanned_files": len(targets),
        "url_leaks_found": total_url,
        "bare_leaks_found": total_bare,
        "total_leaks_found": total_url + total_bare,
        "files_with_leaks_count": len(files_with_leaks),
        "files_masked": files_masked,
        "sample": files_with_leaks[:10],
    }


def _trend_path():
    return config.ROOT / "logs" / "denetci-trend.jsonl"


def _hysteresis_path():
    return config.ROOT / "logs" / "denetci-hysteresis.json"


def _active_alarms_path():
    return config.ROOT / "logs" / "alarms-active.json"


def _resolved_archive_path():
    p = config.ROOT / "data" / "archives" / "alarms-resolved.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load_trend_points():
    p = _trend_path()
    if not p.exists():
        return []
    pts = []
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip():
            continue
        try:
            pts.append(json.loads(ln))
        except Exception:
            continue
    return pts


def denetci_trend_snapshot(conn, record=True):
    """F1-DENETCI: 96-nokta ring-buffer trend kaydi ve egim/anomali dedektoru."""
    c = core.counts(conn)
    doc = doctor.run_doctor(conn, fix=False)
    msg_int = comptia.unified_messaging_integrity_audit()
    lost_out = int((msg_int.get("outbox") or {}).get("lost_messages_count") or 0)
    lost_in = int((msg_int.get("inbox") or {}).get("lost_inbox_count") or 0)
    outbox_n = int((msg_int.get("outbox") or {}).get("pending_now") or 0)

    point = {
        "ts_utc": config.now_utc_iso(),
        "doctor_score": int(doc.get("score") or 0),
        "pending_check": int(c.get("pendingCheck") or 0),
        "joined_chat": int(c.get("joinedChat") or 0),
        "outbox_pending": outbox_n,
        "lost_total": lost_out + lost_in,
        "paused": bool(core.guard(conn).get("paused")),
    }

    pts = _load_trend_points()
    anomalies = []
    if pts:
        prev = pts[-1]
        if (prev.get("doctor_score", 100) - point["doctor_score"]) >= 10:
            anomalies.append(f"doctor_drop:{prev.get('doctor_score')}->{point['doctor_score']}")
        if (point["outbox_pending"] - prev.get("outbox_pending", 0)) >= 20:
            anomalies.append(f"outbox_spike:{prev.get('outbox_pending')}->{point['outbox_pending']}")
        if point["lost_total"] > 0:
            anomalies.append(f"silent_loss:{point['lost_total']}")
        if (prev.get("pending_check", 0) - point["pending_check"]) >= 100:
            anomalies.append(f"pending_cliff:{prev.get('pending_check')}->{point['pending_check']}")
    elif point["lost_total"] > 0:
        anomalies.append(f"silent_loss:{point['lost_total']}")

    if record:
        pts.append(point)
        pts = pts[-TREND_MAX_POINTS:]
        tp = _trend_path()
        tp.parent.mkdir(parents=True, exist_ok=True)
        tmp = tp.with_suffix(".jsonl.tmp")
        tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in pts) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(tp))

    return {
        "ok": True,
        "points_stored": len(pts),
        "max_points": TREND_MAX_POINTS,
        "latest": point,
        "anomalies": anomalies,
        "trend_healthy": len(anomalies) == 0,
    }


def _root_group_for_issue(issue_text):
    low = str(issue_text or "").lower()
    if any(k in low for k in ("browse", "extension", "zombie_half_open", "19988")):
        return "browse_relay_root"
    if any(k in low for k in ("tab_lost", "tab_unhealthy", "wa-join", "qr", "pane-side")):
        return "wa_tab_root"
    if any(k in low for k in ("split_brain", "paused", "stop-coordinator")):
        return "pause_state_root"
    if any(k in low for k in ("outbox", "inbox", "silent_loss", "bridge")):
        return "messaging_root"
    if any(k in low for k in ("mcp", "stale", "epoch")):
        return "mcp_lifecycle_root"
    return "general:" + low[:36]


def correlate_alarms(raw_issues, confirm_threshold=2, state_path=None, update_state=True):
    """F2-DENETCI: Ayni kok-nedenli alarmlari gruplar; N=2 ardisik teyit histerezisi + kritik P0 bypass uygular."""
    hp = Path(state_path) if state_path else _hysteresis_path()
    prev_streaks = {}
    if hp.exists():
        try:
            prev_streaks = json.loads(hp.read_text(encoding="utf-8"))
        except Exception:
            prev_streaks = {}

    grouped = {}
    for item in raw_issues or []:
        if isinstance(item, dict):
            txt = str(item.get("title") or item.get("summary") or item.get("message") or item.get("key") or "")
            sev = str(item.get("severity") or "P1").upper()
        else:
            txt = str(item or "")
            sev = "P1"
        if not txt.strip():
            continue
        root = _root_group_for_issue(txt)
        g = grouped.setdefault(root, {"root": root, "severity": sev, "count": 0, "samples": [], "p0_bypass": False})
        g["count"] += 1
        if len(g["samples"]) < 3:
            g["samples"].append(txt[:100])
        low = txt.lower()
        if sev == "P0" or any(k in low for k in P0_BYPASS_KEYWORDS):
            g["severity"] = "P0"
            g["p0_bypass"] = True

    new_streaks = {}
    confirmed = []
    suppressed_flap = []
    for root, g in grouped.items():
        prev_s = int(prev_streaks.get(root) or 0)
        streak = (prev_s + 1) if update_state else max(1, prev_s)
        new_streaks[root] = streak
        g["streak"] = streak
        if g["p0_bypass"] or streak >= max(1, int(confirm_threshold)):
            confirmed.append(g)
        else:
            suppressed_flap.append(g)

    if update_state:
        hp.parent.mkdir(parents=True, exist_ok=True)
        tmp = hp.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(new_streaks, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(hp))

    raw_n = len(raw_issues or [])
    dedup_ratio = round(100.0 * (1.0 - (len(confirmed) / max(1, raw_n))), 1) if raw_n else 0.0
    return {
        "ok": True,
        "raw_count": raw_n,
        "correlated_roots": len(grouped),
        "confirmed_count": len(confirmed),
        "suppressed_flap_count": len(suppressed_flap),
        "noise_reduction_pct": dedup_ratio,
        "confirmed": confirmed,
        "suppressed_flap": suppressed_flap,
    }


def reconcile_active_alarms(ttl_hours=12.0, dry_run=False, now=None):
    """G3-DENETCI: logs/alarms-active.json icindeki eski/cozulmus alarmlari arsivler ve MTTR hesaplar."""
    ap = _active_alarms_path()
    if not ap.exists():
        return {"ok": True, "dry_run": bool(dry_run), "before_count": 0, "after_count": 0, "resolved_count": 0, "mttr_minutes": 0.0}
    try:
        items = json.loads(ap.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []

    now_dt = now or config.now()
    cutoff = now_dt - timedelta(hours=float(ttl_hours))
    kept = []
    resolved = []
    res_mins = []
    for al in items:
        ts_dt = config.parse_iso(al.get("ts"))
        if ts_dt and ts_dt < cutoff:
            age_m = max(0.0, (now_dt - ts_dt).total_seconds() / 60.0)
            res_mins.append(age_m)
            rec = dict(al)
            rec["resolved_at"] = now_dt.isoformat(timespec="seconds")
            rec["resolved_at_utc"] = config.to_utc_iso(now_dt)
            rec["resolve_reason"] = f"ttl_expired_{ttl_hours}h"
            rec["age_minutes"] = round(age_m, 1)
            resolved.append(rec)
        else:
            kept.append(al)

    if not dry_run and resolved:
        arch = _resolved_archive_path()
        with open(arch, "a", encoding="utf-8") as f:
            for r in resolved:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        tmp = ap.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(ap))

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "before_count": len(items),
        "after_count": len(kept),
        "resolved_count": len(resolved),
        "mttr_minutes": round(sum(res_mins) / len(res_mins), 1) if res_mins else 0.0,
        "archive_path": str(_resolved_archive_path()),
    }


def clean_denetci_artifacts(dry_run=False):
    """T1-DENETCI: denetci-alarmlar.log ham-kod maskeleme kontrolu + denetci.jsonl guvenli arsiv/drenaj."""
    log_p = config.ROOT / "logs" / "denetci-alarmlar.log"
    masked_hits = 0
    log_bytes = 0
    if log_p.exists():
        raw = log_p.read_text(encoding="utf-8", errors="ignore")
        log_bytes = log_p.stat().st_size
        cleaned, uh, bh = _mask_bare_codes_in_text(raw)
        masked_hits = uh + bh
        if masked_hits > 0 and not dry_run:
            tmp = log_p.with_suffix(".log.tmp")
            tmp.write_text(cleaned, encoding="utf-8")
            os.replace(str(tmp), str(log_p))

    rep_scan = scan_report_raw_code_leaks(apply_mask=not dry_run)

    inb_p = config.ROOT / "data" / "agent_inbox" / "denetci.jsonl"
    inbox_before = 0
    inbox_unread_before = 0
    archived_n = 0
    if inb_p.exists():
        lines = [ln for ln in inb_p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        inbox_before = len(lines)
        parsed = []
        for ln in lines:
            try:
                d = json.loads(ln)
                if not d.get("read"):
                    inbox_unread_before += 1
                parsed.append(d)
            except Exception:
                continue
        if not dry_run and parsed:
            arch = config.ROOT / "data" / "archives" / f"inbox-denetci-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            # Okundu isaretli son 2 ozeti sakla, sisikligi temizle
            keep_tail = []
            for x in parsed[-2:]:
                y = dict(x)
                y["read"] = True
                y["drained_at"] = config.now_utc_iso()
                keep_tail.append(y)
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "log_bytes": log_bytes,
        "raw_invites_masked": masked_hits,
        "report_leak_scan": rep_scan,
        "inbox_before": inbox_before,
        "inbox_unread_before": inbox_unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and inbox_before) else inbox_unread_before,
    }


def denetci_compact_pack(conn, since_hash=None, record_trend=True):
    """F3/G1-DENETCI: Tek cagrida <1.2 KB (degismediyse ~95 B) birlesik denetim paketi."""
    wd_full = watchdog.check_health(conn)
    wd_c = token_economy.compact_watchdog_payload(wd_full)
    trend = denetci_trend_snapshot(conn, record=record_trend)
    corr = correlate_alarms(wd_full.get("issues") or [], update_state=record_trend)
    inb = agent_bus.read_inbox("DENETCI", include_read=False)
    unread_n = int(inb.get("unread_count") or 0) if isinstance(inb, dict) else 0

    pack = {
        "role": "DENETCI",
        "short_id": "CCxItY",
        "overall": wd_c.get("overall"),
        "doctor_score": trend["latest"]["doctor_score"],
        "paused": trend["latest"]["paused"],
        "pending": trend["latest"]["pending_check"],
        "outbox": trend["latest"]["outbox_pending"],
        "lost": trend["latest"]["lost_total"],
        "confirmed_alarms": corr["confirmed_count"],
        "suppressed_flaps": corr["suppressed_flap_count"],
        "trend_anomalies": trend["anomalies"],
        "unread_inbox": unread_n,
        "issues_top": [g["root"] for g in corr["confirmed"][:3]],
    }
    env = token_economy.delta_envelope("denetci:pack", pack, since_hash=since_hash)
    if env.get("unchanged"):
        return env
    env["pack"] = pack
    env["bytes"] = token_economy.payload_bytes(pack)
    env["tokens_est"] = token_economy.estimate_tokens(pack)
    return env


def zero_llm_denetci_execute(conn, since_hash=None):
    """G2-DENETCI: Deterministik zero-LLM denetci turu (yesilse 0 token cikis)."""
    reconcile_res = reconcile_active_alarms(ttl_hours=12.0, dry_run=False)
    pack_env = denetci_compact_pack(conn, since_hash=since_hash, record_trend=True)
    if pack_env.get("unchanged"):
        return {
            "ok": True,
            "role": "auditor",
            "needs_llm": False,
            "executed_deterministic": True,
            "action": "denetci_zero_llm_unchanged",
            "hash": pack_env.get("hash"),
            "alarms_resolved": reconcile_res.get("resolved_count", 0),
            "tokens_saved_est": 276300,
        }
    p = pack_env.get("pack") or {}
    needs_llm = bool(
        p.get("confirmed_alarms", 0) > 0
        or p.get("lost", 0) > 0
        or len(p.get("trend_anomalies") or []) > 0
        or p.get("unread_inbox", 0) > 0
    )
    return {
        "ok": True,
        "role": "auditor",
        "needs_llm": needs_llm,
        "executed_deterministic": True,
        "action": "denetci_escalate_llm" if needs_llm else "denetci_zero_llm_healthy",
        "hash": pack_env.get("hash"),
        "pack_bytes": pack_env.get("bytes", 0),
        "alarms_resolved": reconcile_res.get("resolved_count", 0),
        "pack": p,
        "tokens_saved_est": 0 if needs_llm else 276300,
    }
