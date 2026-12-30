# -*- coding: utf-8 -*-
"""Bekleyen Davet Linkleri Icin On-Eleme Saglik & Suresi-Dolmus Probu (Round 10 Y3, v2.21).

Amac:
- Join kuyrugundaki (pending_check) eski/supheli davet linklerini 21sn'lik WhatsApp staging turu
  harcamadan ONCE hafif HTTP og:title probuyla test eder.
- Gecici HTTP 429/timeout hatalarinda ASLA yanlislikla expired isaretlemez (fail-safe!).
- Kesin gecersiz/sifirlanmis (og:title bos veya jenerik "WhatsApp Group Invite") kodlari
  --apply modunda status='expired' yaparak Join kuyrugunun taze kalmasini saglar.
"""

import concurrent.futures
import time
from datetime import timedelta

from . import config, core, db, validate


def probe_pending_health(
    conn,
    limit=20,
    min_age_days=0.0,
    topic=None,
    apply=False,
    threads=6,
    probe_fn=None,
):
    """pending_check kodlarini es zamanli HTTP ile yoklar; expired olanlari raporlar (apply=True ise isaretler)."""
    t0 = time.monotonic()
    lim = max(1, min(100, int(limit or 20)))
    now_dt = config.now()
    cutoff_iso = (
        (now_dt - timedelta(days=float(min_age_days))).isoformat(timespec="seconds")
        if float(min_age_days or 0) > 0
        else None
    )

    cols = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
    where = ["status='pending_check'"]
    qargs = []
    if topic and "topic" in cols:
        where.append("topic=?")
        qargs.append(str(topic).strip().lower())
    if cutoff_iso:
        where.append("COALESCE(validated_at, found_at, '') <= ?")
        qargs.append(cutoff_iso)

    # En eski dogrulanmis/bulunmus linkleri once yokla (expire riski en yuksek olanlar!)
    rows = conn.execute(
        "SELECT id, code, name, lang, source, validated_at, found_at FROM groups WHERE "
        + " AND ".join(where)
        + " ORDER BY COALESCE(validated_at, found_at, '') ASC, id ASC LIMIT ?",
        qargs + [lim],
    ).fetchall()
    targets = [dict(r) for r in rows]
    if not targets:
        return {
            "ok": True,
            "dry_run": not bool(apply),
            "probed": 0,
            "alive": 0,
            "expired": 0,
            "transient": 0,
            "applied_expired": 0,
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
            "items": [],
        }

    fn = probe_fn or validate.check_code
    alive_items = []
    expired_items = []
    transient_items = []

    def _run_one(item):
        res = fn(item["code"])
        # Desteklenen bicimler:
        #   1) validate.check_code -> (code, "VALID"|"INVALID"|"TRANSIENT"|"ERR", info)
        #   2) dict -> {"valid": bool, "status": ..., "title": ..., "error": ...}
        #   3) test/mock 3-tuple -> (ok_bool, title, err)
        if isinstance(res, dict):
            st = str(res.get("status") or "").upper()
            if st == "TRANSIENT":
                return item, False, "", str(res.get("error") or "transient")
            return item, bool(res.get("valid") or st == "VALID"), str(res.get("title") or ""), str(res.get("error") or "")
        if isinstance(res, tuple):
            if len(res) >= 2 and isinstance(res[1], str) and res[1].upper() in ("VALID", "INVALID", "TRANSIENT", "ERR"):
                st = res[1].upper()
                info = str(res[2] or "") if len(res) > 2 else ""
                if st == "VALID":
                    # Jenerik bos davet sayfasi kontrolu
                    if info.strip().lower() in ("whatsapp group invite", "whatsapp"):
                        return item, False, info, "generic_og_title"
                    return item, True, info, ""
                if st == "TRANSIENT":
                    return item, False, "", "transient:" + info
                if st == "ERR":
                    return item, False, "", ("transient:" + info) if not any(x in info for x in ("404", "410")) else info
                return item, False, "", info or "invalid"
            ok_b = bool(res[0]) if len(res) > 0 else False
            ttl = str(res[1] or "") if len(res) > 1 else ""
            err = str(res[2] or "") if len(res) > 2 else ""
            return item, ok_b, ttl, err
        return item, False, "", "unknown_probe_result"

    workers = max(1, min(int(threads or 6), len(targets)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for item, is_valid, title, err in ex.map(_run_one, targets):
            err_low = err.lower()
            is_transient = (not is_valid) and (
                err_low.startswith("transient:")
                or any(
                    k in err_low
                    for k in ("429", "timeout", "timed out", "temporar", "connection", "reset", "502", "503", "504", "urlopen")
                )
            )
            entry = {
                "id": item["id"],
                "code": item["code"],
                "old_name": (item.get("name") or "")[:60],
                "probed_title": title[:60],
                "error": err[:100],
            }
            if is_valid:
                entry["health"] = "alive"
                alive_items.append(entry)
            elif is_transient:
                entry["health"] = "transient"
                transient_items.append(entry)
            else:
                entry["health"] = "expired"
                expired_items.append(entry)

    applied_expired = 0
    if apply and expired_items:
        now_s = config.now_iso()
        for it in expired_items:
            cur = conn.execute(
                "UPDATE groups SET status='expired', validation_note='link_health_preprobe_expired', "
                "validated_at=?, updated_at=? WHERE id=? AND status='pending_check'",
                (now_s, now_s, it["id"]),
            )
            applied_expired += int(cur.rowcount or 0)
        core.event(
            conn,
            "link_health_preprobe",
            f"Link saglik probu: {len(targets)} yoklandi, {len(alive_items)} canli, {applied_expired} expired temizlendi, {len(transient_items)} gecici",
            {"probed": len(targets), "alive": len(alive_items), "applied_expired": applied_expired, "transient": len(transient_items)},
        )
        conn.commit()
    elif apply and alive_items:
        now_s = config.now_iso()
        for it in alive_items:
            conn.execute(
                "UPDATE groups SET validated_at=?, updated_at=? WHERE id=? AND status='pending_check'",
                (now_s, now_s, it["id"]),
            )
        conn.commit()

    return {
        "ok": True,
        "dry_run": not bool(apply),
        "now_utc": config.now_utc_iso(),
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        "probed": len(targets),
        "alive": len(alive_items),
        "expired": len(expired_items),
        "transient": len(transient_items),
        "alive_pct": round(100.0 * len(alive_items) / max(1, len(targets)), 1),
        "applied_expired": applied_expired,
        "expired_sample": [{k: v for k, v in x.items() if k != "code"} for x in expired_items[:15]],
        "transient_sample": [{k: v for k, v in x.items() if k != "code"} for x in transient_items[:10]],
    }
