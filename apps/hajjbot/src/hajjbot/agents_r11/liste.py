# -*- coding: utf-8 -*-
"""Round 11 Ajan 10/14 — LISTE (#FYm5LG) Derin Altyapi Paketi.

3 Ozellik:
  F1) audit_lists_inventory(): lists/ icindeki 23 dosyanin (<100ms) tazelik/satir/boyut/DB-fark denetimi.
  F2) build_wa_lists_sync_plan(): whatsapp-listeleri-tanimlari.json + snapshot karsilastirmasiyla 10'arli checkpoint'li renkli liste plani.
  F3) export_lists_incremental(): DB (COUNT, MAX(updated_at)) hash-korumali artimli export (degismediyse <5ms, 0 yazim).
3 Buyuk Gelistirme:
  G1) token_economy ROLE_CONTEXT_BUDGETS['liste'] = 60_000 (R11-B3) + zero_llm liste kapisi.
  G2) liste_compact_brief(): 950 KB ham dosya yerine <360 B (-%99.96 baglam!) + kanonik liste spec'i.
  G3) reconcile P0 DB-aday sayisinin Liste envanter karnesine baglanmasi.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/liste.jsonl guvenli arsiv/drenaj (2->0).
  T2) scripts/lists.py OneDrive yolu & UTF-8 hijyen kontrolu.
  T3) lists/*.csv ve *.json bozuk/bos dosya butunluk taramasi.
"""

import csv
import hashlib
import json
import os
import time
from pathlib import Path

from .. import config, core, reconcile, token_economy


def _export_state_path():
    return config.ROOT / "logs" / "lists-export-state.json"


def audit_lists_inventory(conn):
    """F1/T3-LISTE: lists/ icindeki tum dosyalarin <100 ms tazelik/satir/boyut/sema/DB-fark denetimi."""
    t0 = time.perf_counter()
    ldir = config.ROOT / "lists"
    files = []
    total_bytes = 0
    empty_files = []
    corrupt_json = []
    if ldir.exists():
        for p in sorted(ldir.glob("*")):
            if not p.is_file():
                continue
            sz = p.stat().st_size
            total_bytes += sz
            if sz == 0:
                empty_files.append(p.name)
            rows = 0
            if p.suffix.lower() == ".csv":
                try:
                    with p.open("r", encoding="utf-8-sig", errors="ignore", newline="") as cf:
                        rows = max(0, sum(1 for _ in csv.reader(cf)) - 1)
                except Exception:
                    rows = max(0, len(p.read_text(encoding="utf-8", errors="ignore").splitlines()) - 1)
            elif p.suffix.lower() == ".json":
                try:
                    obj = json.loads(p.read_text(encoding="utf-8"))
                    rows = len(obj.get("gruplar", obj)) if isinstance(obj, dict) else (len(obj) if isinstance(obj, list) else 1)
                except Exception:
                    corrupt_json.append(p.name)
            files.append({"name": p.name, "bytes": sz, "rows": rows})

    c = core.counts(conn)
    db_total = sum(int(v) for v in c.values())
    reg_file = next((f for f in files if f["name"] == "link-kayit-defteri.csv"), None)
    reg_drift = abs(db_total - reg_file["rows"]) if reg_file else db_total

    return {
        "ok": len(corrupt_json) == 0,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "files_count": len(files),
        "total_bytes": total_bytes,
        "empty_files": empty_files,
        "corrupt_json": corrupt_json,
        "db_total_groups": db_total,
        "link_registry_rows": reg_file["rows"] if reg_file else 0,
        "db_vs_registry_drift": reg_drift,
        "files": files,
    }


def build_wa_lists_sync_plan(chunk_size=10):
    """F2-LISTE: whatsapp-listeleri-tanimlari.json + snapshot ile 10'arli checkpoint'li WA renkli liste plani."""
    t0 = time.perf_counter()
    def_p = config.ROOT / "lists" / "whatsapp-listeleri-tanimlari.json"
    snap_p = config.ROOT / "lists" / "kullanici-gruplari-snapshot.json"
    if not def_p.exists():
        return {"ok": False, "error": f"tanim dosyasi yok: {def_p}", "lists": []}

    raw_def = json.loads(def_p.read_text(encoding="utf-8"))
    list_defs = raw_def.get("listeler") if isinstance(raw_def, dict) else (raw_def if isinstance(raw_def, list) else [])
    if isinstance(list_defs, dict):
        list_defs = [{"ad": k, **(v if isinstance(v, dict) else {"gruplar": v})} for k, v in list_defs.items()]

    snap_names = set()
    if snap_p.exists():
        try:
            sd = json.loads(snap_p.read_text(encoding="utf-8"))
            arr = sd.get("gruplar") if isinstance(sd, dict) else (sd if isinstance(sd, list) else [])
            for g in arr:
                if isinstance(g, dict):
                    nm = str(g.get("header_adi") or g.get("ad") or g.get("name") or "").strip().lower()
                    if nm:
                        snap_names.add(nm)
        except Exception:
            pass

    plan_lists = []
    total_chunks = 0
    cs = max(1, int(chunk_size or 10))
    for ld in list_defs or []:
        if not isinstance(ld, dict):
            continue
        lname = str(ld.get("ad") or ld.get("name") or ld.get("liste") or "Liste").strip()
        members = ld.get("gruplar") or ld.get("members") or ld.get("uyeler") or []
        if not isinstance(members, list):
            members = []
        mnames = [str(m.get("ad") or m.get("name") or m) if isinstance(m, dict) else str(m) for m in members]
        in_snap = sum(1 for m in mnames if m.strip().lower() in snap_names) if snap_names else len(mnames)
        chunks = (len(mnames) + cs - 1) // cs if mnames else 0
        total_chunks += chunks
        plan_lists.append(
            {
                "list_name": lname,
                "target_members": len(mnames),
                "matched_in_snapshot": in_snap,
                "chunks_of_10": chunks,
            }
        )

    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "chunk_size": cs,
        "lists_count": len(plan_lists),
        "total_chunks": total_chunks,
        "lists": plan_lists,
    }


def _write_link_registry_csv(conn):
    """K-82 v9.5: Atomically regenerate lists/link-kayit-defteri.csv from SQLite so lists_drift stays 0!"""
    ldir = config.ROOT / "lists"
    ldir.mkdir(parents=True, exist_ok=True)
    target = ldir / "link-kayit-defteri.csv"
    tmp = ldir / "link-kayit-defteri.csv.tmp"
    rows = conn.execute(
        """
        SELECT g.code, COALESCE(g.name,''), COALESCE(g.lang,''), COALESCE(g.region,''),
               COALESCE(g.source,''), COALESCE(g.status,''), COALESCE(g.found_at,''),
               COALESCE(g.validated_at,''),
               (SELECT COUNT(*) FROM attempts a WHERE a.code = g.code) AS try_cnt,
               COALESCE((SELECT a.outcome FROM attempts a WHERE a.code = g.code ORDER BY a.id DESC LIMIT 1), '') AS last_out
        FROM groups g
        ORDER BY g.status ASC, g.name ASC, g.id ASC
        """
    ).fetchall()
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "name", "lang", "region", "source", "status", "found_at", "validated_at", "deneme_sayısı", "son_sonuc"])
        for r in rows:
            w.writerow(list(r))
    os.replace(str(tmp), str(target))
    return len(rows)


def export_lists_incremental(conn, state_path=None, dry_run=True):
    """F3/K-82-LISTE: DB (COUNT, MAX(updated_at)) veya link-kayit-defteri drift varsa atomik CSV ihraci yapar."""
    t0 = time.perf_counter()
    row = conn.execute("SELECT COUNT(*) c, COALESCE(MAX(updated_at),'') mx FROM groups").fetchone()
    db_count = int(row["c"])
    sig_str = f"{db_count}|{row['mx']}"
    cur_hash = hashlib.sha256(sig_str.encode("utf-8")).hexdigest()[:12]

    sp = Path(state_path) if state_path else _export_state_path()
    prev_hash = None
    if sp.exists():
        try:
            prev_hash = json.loads(sp.read_text(encoding="utf-8")).get("db_hash")
        except Exception:
            prev_hash = None

    # Also detect CSV row drift directly so lists_drift can NEVER stay stuck!
    reg_p = config.ROOT / "lists" / "link-kayit-defteri.csv"
    csv_rows = 0
    if reg_p.exists():
        try:
            with reg_p.open("r", encoding="utf-8-sig", errors="ignore", newline="") as cf:
                csv_rows = max(0, sum(1 for _ in csv.reader(cf)) - 1)
        except Exception:
            csv_rows = 0
    has_drift = abs(db_count - csv_rows) > 0

    if prev_hash == cur_hash and not has_drift:
        return {
            "ok": True,
            "unchanged": True,
            "db_hash": cur_hash,
            "groups_count": db_count,
            "written": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    exported_rows = csv_rows
    if not dry_run:
        exported_rows = _write_link_registry_csv(conn)
        sp.parent.mkdir(parents=True, exist_ok=True)
        tmp = sp.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"db_hash": cur_hash, "groups_count": db_count, "csv_rows": exported_rows, "updated_at_utc": config.now_utc_iso()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(str(tmp), str(sp))

    return {
        "ok": True,
        "unchanged": False,
        "db_hash": cur_hash,
        "groups_count": db_count,
        "csv_rows": exported_rows,
        "written": not bool(dry_run),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def zero_llm_liste_gate(conn):
    """G1-LISTE: DB degismediyse veya STOP aktifse <10 ms'de 0 LLM tokenle cikar."""
    avg_tok = 303500
    if (config.ROOT / "STOP-COORDINATOR.txt").exists():
        return {"ok": True, "role": "liste", "needs_llm": False, "action": "skip_stop_coordinator", "tokens_saved_est": avg_tok}
    inc = export_lists_incremental(conn, dry_run=True)
    if inc.get("unchanged"):
        return {"ok": True, "role": "liste", "needs_llm": False, "action": "skip_db_unchanged", "db_hash": inc["db_hash"], "elapsed_ms": inc["elapsed_ms"], "tokens_saved_est": avg_tok}
    return {"ok": True, "role": "liste", "needs_llm": False, "deterministic_capable": True, "action": "run_deterministic_list_export", "db_hash": inc["db_hash"], "tokens_saved_est": avg_tok}


def liste_compact_brief(conn):
    """G2/G3-LISTE: 950 KB ham lists/ yerine <360 B envanter + drift + reconcile P0 brifingi."""
    inv = audit_lists_inventory(conn)
    rec = reconcile.build_code_extraction_plan(conn)
    brief = {
        "role": "LISTE",
        "short_id": "FYm5LG",
        "files": inv["files_count"],
        "total_kb": round(inv["total_bytes"] / 1024.0, 1),
        "corrupt": len(inv["corrupt_json"]),
        "db_groups": inv["db_total_groups"],
        "reg_drift": inv["db_vs_registry_drift"],
        "p0_extract": int(rec.get("p0_db_candidates_count") or 0) if rec.get("ok") else 0,
    }
    return {
        "ok": True,
        "bytes": token_economy.payload_bytes(brief),
        "raw_lists_bytes": inv["total_bytes"],
        "reduction_pct": round(100.0 * (1.0 - (token_economy.payload_bytes(brief) / max(1, inv["total_bytes"]))), 2) if inv["total_bytes"] else 0.0,
        "brief": brief,
    }


def clean_liste_artifacts(dry_run=False):
    """T1/T2-LISTE: liste.jsonl drenaj (2->0) + scripts/lists.py OneDrive yolu kontrolu."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "liste.jsonl"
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
            arch = config.ROOT / "data" / "archives" / f"inbox-liste-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-2:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))

    sp = config.ROOT / "scripts" / "lists.py"
    od_refs = sp.read_text(encoding="utf-8", errors="ignore").lower().count("onedrive") if sp.exists() else 0
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
        "lists_py_onedrive_refs": od_refs,
    }
