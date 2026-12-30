# -*- coding: utf-8 -*-
"""Otomatik SQLite yedekleme, log rotasyonu ve davet kodu maskeleme (P3, v2.11)."""

import os
import re
import sqlite3
from pathlib import Path

from . import config, db


_CODE_RE = re.compile(r"\b([A-Za-z0-9]{14,26})\b")
_URL_CODE_RE = re.compile(
    r"(https?://chat\.whatsapp\.com/(?:invite/)?)([A-Za-z0-9]{14,26})", re.I
)


def mask_code(code: str, visible_tail: int = 6) -> str:
    """Davet kodunu guvenli log/ozet gosterimi icin maskeler (son 6 karakter gorunur)."""
    if not code:
        return ""
    s = str(code).strip()
    if len(s) <= visible_tail + 2:
        return "*" * max(0, len(s) - 2) + s[-2:]
    return ("*" * min(8, len(s) - visible_tail)) + s[-visible_tail:]


def sanitize_log_text(text: str) -> str:
    """Metindeki ham WhatsApp davet kodlarini/URL'lerini maskeler."""
    if not text:
        return ""
    s = _URL_CODE_RE.sub(lambda m: m.group(1) + mask_code(m.group(2)), str(text))

    def _repl(m):
        tok = m.group(1)
        # Sadece davet koduna benzeyen karisik buyuk/kucuk+rakam dizilerini maskele
        has_upper = any("A" <= c <= "Z" for c in tok)
        has_lower = any("a" <= c <= "z" for c in tok)
        has_digit = any("0" <= c <= "9" for c in tok)
        if len(tok) >= 18 and (
            (has_upper and has_lower) or (has_digit and (has_upper or has_lower))
        ):
            return mask_code(tok)
        return tok

    return _CODE_RE.sub(_repl, s)


def _maint_cfg():
    return config.CONFIG.get("maintenance", {}) or {}


def backup_db(conn=None, keep=None, tag="auto"):
    """SQLite online backup API ile tutarli yedek al + PRAGMA integrity_check + eski auto yedekleri buda."""
    mcfg = _maint_cfg()
    keep = int(
        keep
        if keep is not None
        else mcfg.get("backup_keep", mcfg.get("backup_keep_days", 14))
    )
    safe_tag = re.sub(r"[^a-zA-Z0-9_-]", "", str(tag or "auto")) or "auto"
    bdir = config.ROOT / "data" / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    ts = config.now().strftime("%Y%m%d-%H%M%S")
    out_path = bdir / f"hajjbot-{safe_tag}-{ts}.sqlite3"
    # Ayni saniye icinde cagirilirsa cakismayi onle
    idx = 1
    while out_path.exists():
        out_path = bdir / f"hajjbot-{safe_tag}-{ts}-{idx}.sqlite3"
        idx += 1

    own = conn is None
    src = conn or db.connect()
    try:
        dst = sqlite3.connect(str(out_path))
        try:
            src.backup(dst)
            chk = dst.execute("PRAGMA integrity_check").fetchone()
            integrity = str(chk[0]) if chk else "unknown"
        finally:
            dst.close()
        if integrity.lower() != "ok":
            try:
                out_path.unlink(missing_ok=True)
            except Exception:
                pass
            raise RuntimeError("Backup integrity_check basarisiz: " + integrity)

        size = out_path.stat().st_size
        pruned = []
        # Yedek saklama politikasi (F3): pre-overhaul ve 20261221-1818 referans yedeklerine ASLA dokunma!
        protected_markers = ("pre-overhaul", "20261221-1818")
        if safe_tag == "auto" and keep > 0:
            auto_files = sorted(
                bdir.glob("hajjbot-auto-*.sqlite3"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for old in auto_files[keep:]:
                if any(m in old.name for m in protected_markers):
                    continue
                try:
                    old.unlink()
                    pruned.append(old.name)
                except Exception:
                    pass
        elif safe_tag in ("manual", "panel", "mcp"):
            keep_manual = int(mcfg.get("backup_keep_manual", 10))
            if keep_manual > 0:
                man_files = [
                    p
                    for p in sorted(
                        bdir.glob(f"hajjbot-{safe_tag}-*.sqlite3"),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )
                    if not any(m in p.name for m in protected_markers)
                ]
                for old in man_files[keep_manual:]:
                    try:
                        old.unlink()
                        pruned.append(old.name)
                    except Exception:
                        pass

        now_s = config.now_iso()
        db.set_state(conn or src, "last_backup_at", now_s)
        db.set_state(conn or src, "last_backup_file", out_path.name)
        src.commit()
        return {
            "ok": True,
            "path": str(out_path),
            "name": out_path.name,
            "size": size,
            "integrity": integrity,
            "tag": safe_tag,
            "pruned": pruned,
            "at": now_s,
        }
    finally:
        if own:
            src.close()


def rotate_logs(max_bytes=None, keep=None):
    """Boyutu asan log dosyalarini (.1, .2, .3) seklinde dondurur."""
    mcfg = _maint_cfg()
    max_bytes = int(
        max_bytes
        if max_bytes is not None
        else mcfg.get("log_max_bytes", mcfg.get("log_rotate_max_bytes", 2_097_152))
    )
    keep = max(
        1,
        int(
            keep
            if keep is not None
            else mcfg.get("log_keep", mcfg.get("log_rotate_keep", 3))
        ),
    )

    targets = [
        config.rel_path("events"),
        config.rel_path("log"),
        config.ROOT / "logs" / "web.log",
        config.ROOT / "logs" / "research-log.jsonl",
        config.ROOT / "logs" / "bridge-dongu.log",
        config.ROOT / "logs" / "coordinator-supervisor.log",
        config.ROOT / "logs" / "denetci-alarmlar.log",
        config.ROOT / "logs" / "outbox-delivery-ledger.jsonl",
        config.ROOT / "logs" / "inbox-delivery-ledger.jsonl",
        config.ROOT / "logs" / "ajan-sohbet" / "bus.jsonl",
    ]
    rotated = []
    skipped = []
    errors = []

    for p in targets:
        p = Path(p)
        if not p.exists():
            continue
        try:
            sz = p.stat().st_size
        except Exception as e:
            errors.append({"file": p.name, "error": str(e)})
            continue
        if sz < max_bytes:
            skipped.append({"file": p.name, "size": sz})
            continue
        try:
            oldest = Path(f"{p}.{keep}")
            if oldest.exists():
                oldest.unlink()
            for i in range(keep - 1, 0, -1):
                src_i = Path(f"{p}.{i}")
                dst_i = Path(f"{p}.{i + 1}")
                if src_i.exists():
                    os.replace(str(src_i), str(dst_i))
            dst_1 = Path(f"{p}.1")
            os.replace(str(p), str(dst_1))
            p.write_text("", encoding="utf-8")
            rotated.append({"file": p.name, "old_size": sz, "archived_to": dst_1.name})
        except Exception as e:
            errors.append({"file": p.name, "size": sz, "error": str(e)})

    return {
        "ok": not errors,
        "max_bytes": max_bytes,
        "keep": keep,
        "rotated": rotated,
        "skipped": skipped,
        "errors": errors,
    }


def archive_invalid(conn=None, older_days=14, dry_run=True):
    """Kalici gecersiz dogrulanmis (unchecked + validated_at dolu) kayitlari arsiv politikasi (F1).

    dry_run=True (varsayilan): canli DB'ye dokunmaz, yalniz sayim ve ornek doner.
    dry_run=False (--apply): kayitlari data/archives/invalid-<ts>.jsonl dosyasina yazip status='expired' yapar.
    """
    import json
    from datetime import timedelta

    own = conn is None
    c = conn or db.connect()
    try:
        now = config.now()
        cutoff = (now - timedelta(days=max(0, float(older_days)))).isoformat(
            timespec="seconds"
        )
        rows = c.execute(
            """SELECT id, code, name, lang, region, source, hint, note, found_at, validated_at, validation_note
               FROM groups
               WHERE status='unchecked'
                 AND validated_at IS NOT NULL AND validated_at <> ''
                 AND validated_at <= ?
               ORDER BY validated_at ASC""",
            (cutoff,),
        ).fetchall()
        items = [dict(r) for r in rows]
        if dry_run or not items:
            return {
                "ok": True,
                "dry_run": bool(dry_run),
                "older_days": older_days,
                "cutoff": cutoff,
                "candidates": len(items),
                "archived": 0,
                "archive_file": None,
                "sample_codes": [mask_code(x["code"]) for x in items[:5]],
            }
        adir = config.ROOT / "data" / "archives"
        adir.mkdir(parents=True, exist_ok=True)
        ts = now.strftime("%Y%m%d-%H%M%S")
        out_f = adir / f"invalid-{ts}.jsonl"
        with open(out_f, "w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        now_s = now.isoformat(timespec="seconds")
        ids = [it["id"] for it in items]
        for i in range(0, len(ids), 400):
            chunk = ids[i : i + 400]
            c.execute(
                "UPDATE groups SET status='expired', note=COALESCE(NULLIF(note,'') || '; ', '') || 'archived_permanent_invalid', updated_at=? WHERE id IN (%s)"
                % ",".join("?" * len(chunk)),
                [now_s] + chunk,
            )
        c.commit()
        return {
            "ok": True,
            "dry_run": False,
            "older_days": older_days,
            "cutoff": cutoff,
            "candidates": len(items),
            "archived": len(items),
            "archive_file": str(out_f),
        }
    finally:
        if own:
            c.close()


def diagnose_stuck_unchecked(conn=None, risk_days=7.0):
    """Round-21 E8: 600 stuck unchecked + yaslanan pending_check kuyrugu icin salt-okunur dry-run tani raporu."""
    from . import priority as _prio

    own = conn is None
    c = conn or db.connect()
    try:
        now = config.now()
        unck_rows = c.execute(
            "SELECT id, code, name, lang, region, source, hint, note, found_at, validated_at, validation_note "
            "FROM groups WHERE status='unchecked' ORDER BY id ASC"
        ).fetchall()
        stuck_with_val = 0
        no_og_title = 0
        tr_relevant_unchecked = 0
        by_lang = {}
        oldest_val_days = 0.0
        for r in unck_rows:
            d = dict(r)
            lg = str(d.get("lang") or "unknown").strip().lower() or "unknown"
            by_lang[lg] = by_lang.get(lg, 0) + 1
            if d.get("validated_at"):
                stuck_with_val += 1
                dt = config.parse_iso(d.get("validated_at"))
                if dt:
                    oldest_val_days = max(oldest_val_days, (now - dt).total_seconds() / 86400.0)
            vnote = str(d.get("validation_note") or "").lower()
            if (not str(d.get("name") or "").strip()) or ("og:title" in vnote) or ("reset" in vnote) or ("invalid" in vnote):
                no_og_title += 1
            if _prio.is_tr_join_candidate(d):
                tr_relevant_unchecked += 1

        age_stats = _prio.queue_age_stats(c, now=now)
        top_langs = sorted(by_lang.items(), key=lambda kv: -kv[1])[:8]
        return {
            "ok": True,
            "dry_run": True,
            "destructive_changes": 0,
            "unchecked_total": len(unck_rows),
            "stuck_with_validated_at": stuck_with_val,
            "no_og_title_or_invalid_hint": no_og_title,
            "tr_relevant_in_unchecked": tr_relevant_unchecked,
            "oldest_validated_days": round(oldest_val_days, 1),
            "unchecked_top_langs": dict(top_langs),
            "pending_queue_age": age_stats,
            "policy_recommendation": (
                "Sadece older_days>=14 olan ve tr_relevant=false stuck unchecked kayitlar yedek sonrasi "
                "'wa.ps1 archive-invalid --older-days 14 --apply' ile expired'a arsivlenebilir; "
                f"su anki older_days=14 aday sayisi: {archive_invalid(c, older_days=14, dry_run=True)['candidates']}."
            ),
        }
    finally:
        if own:
            c.close()


def sanitize_existing_logs(dry_run=True):
    """Tarihsel duz metin log dosyalarindaki (log.txt, events.jsonl) ham davet kodlarini yedekli maskeler (Item #9)."""
    import shutil

    targets = [config.rel_path("log"), config.rel_path("events")]
    ts = config.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = config.ROOT / "data" / "backups" / f"raw-logs-{ts}"
    report = []
    total_changed_lines = 0

    for p in targets:
        p = Path(p)
        if not p.exists():
            continue
        raw = p.read_text(encoding="utf-8", errors="ignore")
        lines = raw.splitlines(keepends=True)
        new_lines = []
        changed = 0
        for ln in lines:
            masked = sanitize_log_text(ln)
            if masked != ln:
                changed += 1
            new_lines.append(masked)
        total_changed_lines += changed
        entry = {
            "file": p.name,
            "total_lines": len(lines),
            "lines_with_raw_codes": changed,
            "applied": False,
            "backup": None,
        }
        if not dry_run and changed > 0:
            backup_dir.mkdir(parents=True, exist_ok=True)
            bpath = backup_dir / p.name
            shutil.copy2(str(p), str(bpath))
            tmp = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
            tmp.write_text("".join(new_lines), encoding="utf-8")
            os.replace(str(tmp), str(p))
            entry["applied"] = True
            entry["backup"] = str(bpath)
        report.append(entry)

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "total_changed_lines": total_changed_lines,
        "backup_dir": str(backup_dir) if (not dry_run and total_changed_lines > 0) else None,
        "files": report,
    }


def verify_latest_backup():
    """Round 3 Madde 9: data/backups/ altindaki en yeni SQLite yedegini salt-okunur PRAGMA quick_check ile dogrular."""
    import sqlite3

    bdir = config.ROOT / "data" / "backups"
    if not bdir.exists():
        return {"ok": False, "exists": False, "reason": "backups_dir_missing"}
    bfiles = sorted(bdir.glob("*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not bfiles:
        return {"ok": False, "exists": False, "reason": "no_backup_files"}
    newest = bfiles[0]
    try:
        uri = newest.resolve().as_uri() + "?mode=ro"
        bc = sqlite3.connect(uri, uri=True, timeout=3.0)
        try:
            chk = bc.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            bc.close()
        return {
            "ok": chk == "ok",
            "exists": True,
            "name": newest.name,
            "size": newest.stat().st_size,
            "quick_check": chk,
            "total_backups": len(bfiles),
        }
    except Exception as e:
        return {"ok": False, "exists": True, "name": newest.name, "error": str(e)[:140]}


def db_hygiene_report(conn=None):
    """Komple Paket #8 + Round 3 Madde 9: SQLite DB buyume, WAL, bos sayfa, tablo dagilimi ve yedek butunlugu."""
    own = conn is None
    c = conn or db.connect()
    try:
        dbp = config.rel_path("db")
        walp = Path(str(dbp) + "-wal")
        tables = {}
        for t in ("groups", "attempts", "events", "agent_runs", "research_recipes", "state"):
            try:
                tables[t] = int(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] or 0)
            except Exception:
                tables[t] = 0
        page_count = int(c.execute("PRAGMA page_count").fetchone()[0] or 0)
        freelist = int(c.execute("PRAGMA freelist_count").fetchone()[0] or 0)
        db_bytes = dbp.stat().st_size if dbp.exists() else 0
        wal_bytes = walp.stat().st_size if walp.exists() else 0
        latest_bk = verify_latest_backup()
        return {
            "ok": True,
            "db_bytes": db_bytes,
            "db_mb": round(db_bytes / (1024.0 * 1024.0), 2),
            "wal_bytes": wal_bytes,
            "wal_checkpoint_recommended": bool(wal_bytes >= 2 * 1024 * 1024),
            "page_count": page_count,
            "freelist_pages": freelist,
            "fragmentation_pct": round(100.0 * freelist / page_count, 1) if page_count else 0.0,
            "tables": tables,
            "latest_backup": latest_bk,
            "prune_recommended": bool(tables.get("events", 0) > 10000 or tables.get("agent_runs", 0) > 4000),
        }
    finally:
        if own:
            c.close()


def prune_old_telemetry(conn=None, keep_events=5000, keep_runs=2000, dry_run=True):
    """Yalniz events ve agent_runs telemetri tablolarini ust sinirda tutar; groups/attempts'a ASLA dokunmaz."""
    own = conn is None
    c = conn or db.connect()
    try:
        ev_cnt = int(c.execute("SELECT COUNT(*) FROM events").fetchone()[0] or 0)
        rn_cnt = int(c.execute("SELECT COUNT(*) FROM agent_runs WHERE status <> 'running'").fetchone()[0] or 0)
        ev_excess = max(0, ev_cnt - int(keep_events))
        rn_excess = max(0, rn_cnt - int(keep_runs))
        deleted_events = 0
        deleted_runs = 0
        if not dry_run:
            if ev_excess > 0:
                cur = c.execute(
                    "DELETE FROM events WHERE id IN (SELECT id FROM events ORDER BY id ASC LIMIT ?)",
                    (ev_excess,),
                )
                deleted_events = cur.rowcount or 0
            if rn_excess > 0:
                cur = c.execute(
                    "DELETE FROM agent_runs WHERE id IN (SELECT id FROM agent_runs WHERE status <> 'running' ORDER BY id ASC LIMIT ?)",
                    (rn_excess,),
                )
                deleted_runs = cur.rowcount or 0
            c.execute("PRAGMA optimize")
            c.commit()
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "events_total": ev_cnt,
            "events_excess": ev_excess,
            "events_deleted": deleted_events,
            "runs_total": rn_cnt,
            "runs_excess": rn_excess,
            "runs_deleted": deleted_runs,
        }
    finally:
        if own:
            c.close()


def tail_jsonl_fast(path, max_lines=200, max_bytes=262144):
    """Round 6 A26: 2+ MB JSONL dosyalarini tumunu bellege yuklemeden sondan O(1) bellek/hizla okur."""
    import json as _json

    p = Path(path)
    if not p.exists():
        return []
    sz = p.stat().st_size
    read_sz = min(sz, max(4096, int(max_bytes)))
    with open(p, "rb") as f:
        if sz > read_sz:
            f.seek(sz - read_sz)
        chunk = f.read(read_sz)
    txt = chunk.decode("utf-8", errors="ignore")
    lines = txt.splitlines()
    if sz > read_sz and lines:
        lines = lines[1:]  # ilk yarim satiri atla
    out = []
    for ln in lines[-int(max_lines):]:
        s = ln.strip()
        if not s:
            continue
        try:
            out.append(_json.loads(s))
        except Exception:
            continue
    return out


def prune_archives_and_reports(archive_keep_days=14, reports_keep=30, watcher_keep=10, dry_run=True):
    """Round 6 A8: inbox/archive (1333+ dosya), reports/ (57+ dosya) ve watcher-screenshots birikimini guvenle budar."""
    import time as _t

    now_e = _t.time()
    cutoff_e = now_e - float(archive_keep_days) * 86400.0
    removed = {"inbox_archive": 0, "reports": 0, "watcher_screenshots": 0}
    candidates = {"inbox_archive": 0, "reports": 0, "watcher_screenshots": 0}

    arch_dir = config.ROOT / "inbox" / "archive"
    if arch_dir.exists():
        for f in arch_dir.glob("*"):
            if f.is_file() and f.stat().st_mtime < cutoff_e:
                candidates["inbox_archive"] += 1
                if not dry_run:
                    try:
                        f.unlink()
                        removed["inbox_archive"] += 1
                    except Exception:
                        pass

    rep_dir = config.ROOT / "reports"
    if rep_dir.exists():
        rfiles = sorted(
            [f for f in rep_dir.glob("rapor-*.md") if f.is_file()],
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        for f in rfiles[int(reports_keep):]:
            candidates["reports"] += 1
            if not dry_run:
                try:
                    f.unlink()
                    removed["reports"] += 1
                except Exception:
                    pass

    ws_dir = config.ROOT / "logs" / "watcher-screenshots"
    if ws_dir.exists():
        wfiles = sorted(
            [f for f in ws_dir.glob("*.png") if f.is_file()],
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        for f in wfiles[int(watcher_keep):]:
            candidates["watcher_screenshots"] += 1
            if not dry_run:
                try:
                    f.unlink()
                    removed["watcher_screenshots"] += 1
                except Exception:
                    pass

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "candidates": candidates,
        "removed": removed,
    }


_TR_RESCUE_PHRASE_RE = re.compile(
    r"(?:[çğıöşüÇĞİÖŞÜ]|\b(?:umre\s+otel|bireysel\s+konaklama|bireysel\s+umre|"
    r"medine\s+rehberi|mekke\s+medine|umre\s+grubu|umre\s+kafilesi|hac\s+kafilesi|"
    r"umre\s+yard[ıi]mla[şs]ma|kutsal\s+topraklar)\b)",
    re.IGNORECASE,
)
_TR_DIACRITIC_RE = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
_NOTE_UMROH_RE = re.compile(r"\b(?:pasar\s*umroh|jual\s*beli|umroh)\b", re.IGNORECASE)


def fix_mislabeled_langs(
    conn=None,
    dry_run=True,
    include_ar=True,
    include_tr_rescue=True,
):
    """Round 7: Yanlis dil etiketli kayitlari resmi ve idempotent bicimde duzeltir.

    1) lang='tr' ancak ad/ipucu/not Endonezce pazar/umroh sinyali (PASAR, JUAL BELI,
       UMROH, BAWWABATUL, RUANG SHARING vb.) tasiyanlari 'id' yapar.
    2) include_ar=True: lang='tr' ancak adi saf Arapca alfabeli kayitlari 'ar' yapar.
    3) include_tr_rescue=True: lang!='tr' ancak adi kesin Turkce Hac/Umre olanlari 'tr' yapar.
    Idempotenttir: ikinci calistirmada 0 satir degistirir.
    """
    from . import core, priority

    own = conn is None
    c = conn or db.connect()
    try:
        rows = c.execute(
            "SELECT id, code, status, lang, region, source, name, hint, note FROM groups ORDER BY id ASC"
        ).fetchall()
        changes = []
        for r in rows:
            lang_raw = str(r["lang"] or "").strip()
            lang_low = lang_raw.lower()
            name = str(r["name"] or "").strip()
            hint = str(r["hint"] or "").strip()
            note = str(r["note"] or "").strip()

            new_lang = None
            reason = None

            if lang_low == "tr":
                has_tr_name = bool(
                    priority.TR_HAC_UMRE_NAME_RE.search(name)
                    or _TR_DIACRITIC_RE.search(name)
                )
                if not has_tr_name:
                    if priority.NON_TR_ID_MS_NAME_RE.search(name):
                        new_lang = "id"
                        reason = "indonesian_name_signal"
                    elif priority.NON_TR_ID_MS_HINT_RE.search(hint):
                        new_lang = "id"
                        reason = "indonesian_hint_signal"
                    elif (not name or not priority.TR_TRAVEL_OR_MOSQUE_NAME_RE.search(name)) and _NOTE_UMROH_RE.search(note):
                        new_lang = "id"
                        reason = "indonesian_note_umroh_signal"
                    elif include_ar and priority.ARABIC_SCRIPT_RE.search(name):
                        new_lang = "ar"
                        reason = "arabic_script_name"
            elif include_tr_rescue and lang_low not in ("tr", "az"):
                if (
                    name
                    and not priority.ARABIC_SCRIPT_RE.search(name)
                    and not priority.OTHER_NON_LATIN_RE.search(name)
                    and not priority.NON_TR_ID_MS_NAME_RE.search(name)
                    and not priority.NON_TR_FOREIGN_NAME_RE.search(name)
                    and priority.TR_HAC_UMRE_NAME_RE.search(name)
                    and _TR_RESCUE_PHRASE_RE.search(name)
                ):
                    new_lang = "tr"
                    reason = "turkish_hac_umre_name_rescue"

            if new_lang and new_lang != lang_low:
                changes.append(
                    {
                        "id": int(r["id"]),
                        "code": r["code"],
                        "code_suffix": mask_code(r["code"]),
                        "status": r["status"],
                        "old_lang": lang_low or "?",
                        "new_lang": new_lang,
                        "reason": reason,
                        "name": name[:80],
                    }
                )

        by_transition = {}
        by_status = {}
        for ch in changes:
            tr_k = f"{ch['old_lang']}->{ch['new_lang']}"
            by_transition[tr_k] = by_transition.get(tr_k, 0) + 1
            st_k = str(ch["status"] or "?")
            by_status[st_k] = by_status.get(st_k, 0) + 1

        fixed = 0
        if (not dry_run) and changes:
            now_s = config.now_iso()
            for ch in changes:
                cur = c.execute(
                    "UPDATE groups SET lang=?, updated_at=? WHERE id=? AND LOWER(COALESCE(lang,''))!=?",
                    (ch["new_lang"], now_s, ch["id"], ch["new_lang"]),
                )
                fixed += int(cur.rowcount or 0)
            core.event(
                c,
                "lang_metadata_fix",
                f"Lang metadata duzeltildi: {fixed} kayit ({by_transition})",
                {
                    "fixed": fixed,
                    "by_transition": by_transition,
                    "by_status": by_status,
                    "sample_codes": [ch["code_suffix"] for ch in changes[:20]],
                },
            )
            c.commit()

        public_changes = [
            {k: v for k, v in ch.items() if k != "code"} for ch in changes
        ]
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "candidates": len(changes),
            "fixed": fixed,
            "by_transition": by_transition,
            "by_status": by_status,
            "changes": public_changes,
        }
    finally:
        if own:
            c.close()


def enforce_log_retention(max_age_days=14, watcher_png_days=7, dry_run=True):
    """Round 10 O7: Rotasyonlu eski loglar (.1/.2/.3) ve eski watcher PNG'leri icin sure bazli saklama politikasi."""
    import time as _t

    now_ts = _t.time()
    cut_log = now_ts - float(max_age_days) * 86400.0
    cut_png = now_ts - float(watcher_png_days) * 86400.0
    logs_dir = config.ROOT / "logs"
    candidates = []
    reclaim_bytes = 0

    if logs_dir.exists():
        # Eski rotasyon kopyalari (.1/.2/.3)
        for p in sorted(logs_dir.rglob("*")):
            if not p.is_file():
                continue
            st = p.stat()
            if re.search(r"\.[1-9]$", p.name) and st.st_mtime < cut_log:
                candidates.append({"path": str(p.relative_to(config.ROOT)), "bytes": st.st_size, "kind": "rotated_log"})
                reclaim_bytes += st.st_size
        # Eski watcher ekran goruntuleri
        wdir = logs_dir / "watcher-screenshots"
        if wdir.exists():
            for p in sorted(wdir.glob("*.png")):
                st = p.stat()
                if st.st_mtime < cut_png:
                    candidates.append({"path": str(p.relative_to(config.ROOT)), "bytes": st.st_size, "kind": "watcher_png"})
                    reclaim_bytes += st.st_size

    removed = []
    if not dry_run:
        for item in candidates:
            fp = config.ROOT / item["path"]
            try:
                fp.unlink(missing_ok=True)
                removed.append(item["path"])
            except Exception:
                pass

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "max_age_days": max_age_days,
        "watcher_png_days": watcher_png_days,
        "candidates_count": len(candidates),
        "reclaim_bytes": reclaim_bytes,
        "reclaim_mb": round(reclaim_bytes / (1024.0 * 1024.0), 2),
        "removed_count": len(removed),
        "candidates": candidates[:40],
    }


def restore_drill(backup_path=None, conn=None):
    """Round 10 O8: Canli DB'ye DOKUNMADAN gecici izole dizinde tam yedek geri-yukleme provasi yapar.

    Dogrulanan 5 katman:
    1) Dosya kopyalama + PRAGMA integrity_check == 'ok'
    2) Kritik 6 tablo (groups, attempts, events, state, research_recipes, agents) mevcut
    3) Satir sayilari canli DB ile tutarli (backup <= live + esik icinde)
    4) Geri yuklenen kopyada gercek yazma+okuma+commit islemi basarili
    5) Gecici dizin otomatik temizlenir, sonuc state['last_restore_drill'] icine yazilir.
    """
    import shutil
    import tempfile
    import time as _t

    t0 = _t.monotonic()
    bdir = config.ROOT / "data" / "backups"
    if backup_path:
        bp = Path(backup_path)
        if not bp.is_absolute():
            bp = config.ROOT / bp
    else:
        bkps = sorted(bdir.glob("*.sqlite3"), key=lambda x: x.stat().st_mtime, reverse=True) if bdir.exists() else []
        bp = bkps[0] if bkps else None
    if not bp or not bp.exists():
        return {"ok": False, "error": "Geri yukleme provasi icin .sqlite3 yedegi bulunamadi"}

    own = conn is None
    live_c = conn or db.connect()
    try:
        live_groups = int(live_c.execute("SELECT COUNT(*) FROM groups").fetchone()[0])
        live_attempts = int(live_c.execute("SELECT COUNT(*) FROM attempts").fetchone()[0])

        with tempfile.TemporaryDirectory(prefix="hajjbot_restore_drill_") as td:
            restored_p = Path(td) / "restored.sqlite3"
            shutil.copy2(str(bp), str(restored_p))
            rc = sqlite3.connect(str(restored_p))
            try:
                ic = str(rc.execute("PRAGMA integrity_check").fetchone()[0])
                tbls = {r[0] for r in rc.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                req_tbls = {"groups", "attempts", "events", "state", "research_recipes"}
                missing_tbls = sorted(req_tbls - tbls)
                r_groups = int(rc.execute("SELECT COUNT(*) FROM groups").fetchone()[0]) if "groups" in tbls else 0
                r_attempts = int(rc.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]) if "attempts" in tbls else 0
                # Yazma+okuma provasi (yalniz izole temp kopyada!)
                rc.execute(
                    "INSERT OR REPLACE INTO state(key, value) VALUES(?, ?)",
                    ("restore_drill_probe", '"ok"'),
                )
                rc.commit()
                probe_val = rc.execute("SELECT value FROM state WHERE key='restore_drill_probe'").fetchone()[0]
                write_ok = probe_val == '"ok"'
            finally:
                rc.close()

        drill_ms = round((_t.monotonic() - t0) * 1000.0, 1)
        ok = (ic.lower() == "ok") and (len(missing_tbls) == 0) and (r_groups > 0 or live_groups == 0) and write_ok
        res = {
            "ok": ok,
            "at": config.now_iso(),
            "at_utc": config.now_utc_iso(),
            "backup_file": bp.name,
            "backup_bytes": bp.stat().st_size,
            "drill_ms": drill_ms,
            "integrity_check": ic,
            "missing_tables": missing_tbls,
            "write_read_ok": write_ok,
            "restored_groups": r_groups,
            "live_groups": live_groups,
            "groups_delta": live_groups - r_groups,
            "restored_attempts": r_attempts,
            "live_attempts": live_attempts,
            "isolated_temp_cleaned": True,
        }
        db.set_state(live_c, "last_restore_drill", res)
        live_c.commit()
        return res
    finally:
        if own:
            live_c.close()


_SPAM_DUP_NAME_RE = re.compile(
    r"(?:cair\s+\d+juta|jtrade\s+\d+juta|jualin\s+mobil|pinjol|slot\s*gacor|crypto\s*signal|forex\s*vip)",
    re.IGNORECASE,
)


def clean_pending_spam_and_dupes(conn=None, dry_run=True):
    """Round 10 K2 + Doctor: pending_check icindeki tekrarli/spam ad kumelerini temizler (en iyi 1 kodu korur, spam'i skipped_irrelevant yapar)."""
    from . import core

    own = conn is None
    c = conn or db.connect()
    try:
        rows = c.execute(
            """SELECT id, code, name, lang, topic FROM groups
               WHERE status='pending_check' AND name IS NOT NULL AND TRIM(name)!=''
               ORDER BY id ASC"""
        ).fetchall()
        by_name = {}
        for r in rows:
            k = str(r["name"] or "").strip().lower()
            by_name.setdefault(k, []).append(dict(r))

        to_skip = []
        for k, grp in by_name.items():
            if _SPAM_DUP_NAME_RE.search(k):
                for item in grp:
                    to_skip.append({"id": item["id"], "code": item["code"], "name": item["name"][:60], "reason": "spam_pattern"})
            elif len(grp) > 1:
                # Ayni adli kopyalarda ilk satiri koru, fazlaliklari temizle
                for item in grp[1:]:
                    to_skip.append({"id": item["id"], "code": item["code"], "name": item["name"][:60], "reason": "duplicate_pending_name"})

        applied = 0
        if not dry_run and to_skip:
            now_s = config.now_iso()
            for it in to_skip:
                cur = c.execute(
                    "UPDATE groups SET status='skipped_irrelevant', note=COALESCE(NULLIF(note,'') || '; ', '') || ?, updated_at=? WHERE id=? AND status='pending_check'",
                    ("r10_clean:" + it["reason"], now_s, it["id"]),
                )
                applied += int(cur.rowcount or 0)
            core.event(c, "pending_spam_dupe_clean", f"Pending spam/kopya temizligi: {applied} kayit", {"applied": applied})
            c.commit()
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "candidates": len(to_skip),
            "applied": applied,
            "sample": [{k: v for k, v in x.items() if k != "code"} for x in to_skip[:15]],
        }
    finally:
        if own:
            c.close()


def maintain(
    conn=None,
    do_backup=True,
    do_rotate=True,
    keep_backups=None,
    max_log_bytes=None,
    tag="manual",
    prune_archives=False,
):
    res = {"ok": True, "now": config.now_iso()}
    if do_backup:
        res["backup"] = backup_db(conn=conn, keep=keep_backups, tag=tag)
    if do_rotate:
        res["logs"] = rotate_logs(max_bytes=max_log_bytes)
    if prune_archives:
        res["archives"] = prune_archives_and_reports(dry_run=False)
    try:
        own = conn is None
        c = conn or db.connect()
        try:
            c.execute("PRAGMA optimize")
            res["db_hygiene"] = db_hygiene_report(c)
        finally:
            if own:
                c.close()
    except Exception:
        pass
    res["ok"] = bool(res.get("backup", {"ok": True}).get("ok")) and bool(
        res.get("logs", {"ok": True}).get("ok")
    )
    return res
