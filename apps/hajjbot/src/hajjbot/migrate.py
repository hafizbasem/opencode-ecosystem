# -*- coding: utf-8 -*-
"""Legacy JSON (queue.json/state.json) -> SQLite migrasyonu.
Kullanim: python -m hajjbot.migrate [--legacy-dir DIR] [--force]
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from . import config, db, core, research


def migrate(legacy_dir=None, force=False):
    legacy = (
        Path(legacy_dir)
        if legacy_dir
        else (config.ROOT / "data" / "imports" / "legacy-2026-12-16")
    )
    lq = legacy / "queue.json"
    ls = legacy / "state.json"
    q = json.loads(lq.read_text(encoding="utf-8"))
    st = json.loads(ls.read_text(encoding="utf-8"))
    dbp = config.rel_path("db")
    if dbp.exists():
        if not force:
            raise SystemExit(
                "DB zaten var; --force ile silip yeniden olusturun: " + str(dbp)
            )
        for ext in ("", "-wal", "-shm"):
            p = Path(str(dbp) + ext)
            if p.exists():
                p.unlink()
    db.init_db()
    conn = db.connect()
    now_s = config.now_iso()
    links = q.get("links", [])
    for e in links:
        conn.execute(
            "INSERT OR IGNORE INTO groups(code,url,name,lang,region,source,hint,note,status,found_at,validated_at,checked_at,validation_note,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                e.get("code", ""),
                e.get("url") or ("https://chat.whatsapp.com/" + e.get("code", "")),
                e.get("name") or "",
                e.get("lang") or "",
                e.get("region") or "",
                e.get("source") or "",
                e.get("hint") or "",
                e.get("note") or "",
                e.get("status") or "unchecked",
                e.get("foundAt"),
                e.get("validatedAt"),
                e.get("lastCheckedAt"),
                e.get("validationNote"),
                e.get("foundAt") or now_s,
                now_s,
            ),
        )
    lim = st.get("limits") or {}
    cap_date = lim.get("today") or config.today_str()
    auto_today = int(lim.get("autoJoinsToday") or 0)
    if cap_date != config.today_str():
        cap_date = config.today_str()
        auto_today = 0
    db.set_state(conn, "paused", True)
    db.set_state(conn, "paused_at", now_s)
    db.set_state(conn, "cap_date", cap_date)
    db.set_state(conn, "auto_joins_today", auto_today)
    db.set_state(conn, "last_attempt_at", st.get("lastAttemptAt"))
    db.set_state(conn, "last_attempt_code", st.get("lastAttemptCode"))
    db.set_state(conn, "stop_until", lim.get("stopUntil"))
    db.set_state(conn, "schema_version", "2.0.0")
    db.set_state(conn, "migrated_from", str(legacy))
    db.set_state(conn, "research_cursor", 0)
    n = research.ensure_recipes(conn)
    cnts = core.counts(conn)
    total = core.total_groups(conn)
    legacy_counts = Counter(e.get("status") for e in links)
    mismatch = []
    for stt, c in legacy_counts.items():
        dbc = conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE status=?", (stt,)
        ).fetchone()["c"]
        if dbc != c:
            mismatch.append({"status": stt, "legacy": c, "db": dbc})
    core.append_log(
        f"[{now_s}] HajjBot 2.0 migrasyon: {total} grup SQLite'a aktarildi; durumlar birebir={not mismatch}; recipe={n}"
    )
    core.event(
        conn,
        "migration",
        f"Legacy JSON -> SQLite: {total} grup, {n} arastirma recetesi",
        {
            "total": total,
            "legacy_status_counts": dict(legacy_counts),
            "counts": cnts,
            "mismatch": mismatch,
        },
    )
    conn.commit()
    res = {
        "ok": True,
        "db": str(dbp),
        "groups": total,
        "counts": cnts,
        "recipes": n,
        "legacy_status_counts": dict(legacy_counts),
        "mismatch": mismatch,
        "state": {
            "paused": True,
            "cap_date": cap_date,
            "auto_joins_today": auto_today,
            "last_attempt_at": st.get("lastAttemptAt"),
        },
    }
    conn.close()
    return res


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--legacy-dir", default=None)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    r = migrate(a.legacy_dir, a.force)
    print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
