# -*- coding: utf-8 -*-
"""Snapshot -> DB Davet Kodu Uzlastirma Modulu (Round 5 EK Bulgu b, v2.18).

Guvenlik Ilkesi:
- YALNIZCA kesin 22-karakter WhatsApp davet kodu kesisimi (`snapshot_codes ∩ DB(pending_check|unchecked)`)
  resmi `core.apply_result(..., status="already_member")` yoluyla isaretlenir.
- Ad benzerligi tek basina ASLA DB'yi degistirmez; kodsuz ad adaylari yalniz
  `name_only_candidates_skipped` icinde bilgilendirme amacli raporlanir.
"""

import json
import os
import re
import unicodedata
from pathlib import Path

from . import config, core, db

INVITE_URL_RE = re.compile(
    r"(?:https?://)?chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{20,24})",
    re.IGNORECASE,
)
RAW_CODE_RE = re.compile(r"^[A-Za-z0-9]{20,24}$")


def default_snapshot_path():
    return config.ROOT / "lists" / "kullanici-gruplari-snapshot.json"


def _fold_name(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    s = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", s)
    s = s.replace("\u0130", "i").replace("I", "i").replace("\u0131", "i").lower()
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^\w\s]+", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def extract_invite_codes_from_text(text):
    """Serbest metinden veya URL'den benzersiz WhatsApp davet kodlarini cikarir."""
    if not text:
        return []
    seen = []
    seen_set = set()
    for m in INVITE_URL_RE.finditer(str(text)):
        c = m.group(1).strip()
        if c and c not in seen_set:
            seen_set.add(c)
            seen.append(c)
    return seen


def extract_invite_codes_from_record(rec):
    """Tek bir snapshot grup kaydindan tum dogrulanmis davet kodlarini cikarir."""
    if not isinstance(rec, dict):
        return []
    found = []
    seen = set()

    def _add(c):
        c = str(c or "").strip()
        if c and RAW_CODE_RE.match(c) and c not in seen:
            seen.add(c)
            found.append(c)

    for key in ("invite_code", "kod", "code"):
        val = rec.get(key)
        if isinstance(val, str):
            for c in extract_invite_codes_from_text(val):
                _add(c)
            _add(val)

    for key in ("invite_codes", "codes"):
        vals = rec.get(key)
        if isinstance(vals, list):
            for v in vals:
                for c in extract_invite_codes_from_text(str(v)):
                    _add(c)
                _add(str(v))

    for key in ("invite_url", "url", "link", "aciklama", "description", "not", "note"):
        val = rec.get(key)
        if isinstance(val, str) and val:
            for c in extract_invite_codes_from_text(val):
                _add(c)

    msgs = rec.get("messages") or rec.get("son_mesajlar")
    if isinstance(msgs, list):
        for m in msgs:
            for c in extract_invite_codes_from_text(str(m)):
                _add(c)

    return found


def enrich_snapshot_with_invite_codes(snapshot_path=None, code_by_name=None, write=False):
    """Snapshot JSON kayitlarina dogrulanmis `invite_code` / `invite_codes` alanlarini ekler (mevcut alanlari bozmaz)."""
    sp = Path(snapshot_path) if snapshot_path else default_snapshot_path()
    if not sp.exists():
        return {"ok": False, "error": f"snapshot bulunamadi: {sp}"}
    data = json.loads(sp.read_text(encoding="utf-8"))
    gruplar = data.get("gruplar") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not isinstance(gruplar, list):
        return {"ok": False, "error": "gecersiz snapshot bicimi (gruplar listesi yok)"}

    folded_map = {}
    if isinstance(code_by_name, dict):
        for k, v in code_by_name.items():
            fk = _fold_name(k)
            if not fk:
                continue
            codes = []
            if isinstance(v, list):
                for item in v:
                    codes.extend(extract_invite_codes_from_text(str(item)))
                    if RAW_CODE_RE.match(str(item).strip()):
                        codes.append(str(item).strip())
            else:
                codes.extend(extract_invite_codes_from_text(str(v)))
                if RAW_CODE_RE.match(str(v).strip()):
                    codes.append(str(v).strip())
            clean = list(dict.fromkeys(codes))
            if clean:
                folded_map[fk] = clean

    updated = 0
    with_code = 0
    for rec in gruplar:
        if not isinstance(rec, dict):
            continue
        codes = extract_invite_codes_from_record(rec)
        if not codes and folded_map:
            for nm_key in ("header_adi", "ad", "name"):
                fn = _fold_name(rec.get(nm_key))
                if fn and fn in folded_map:
                    codes = list(folded_map[fn])
                    break
        if codes:
            with_code += 1
            if rec.get("invite_code") != codes[0] or rec.get("invite_codes") != codes:
                rec["invite_code"] = codes[0]
                rec["invite_codes"] = codes
                rec["invite_url"] = f"https://chat.whatsapp.com/{codes[0]}"
                updated += 1
        else:
            rec.setdefault("invite_code", None)

    if write and updated > 0:
        tmp = sp.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(str(tmp), str(sp))

    return {
        "ok": True,
        "snapshot_path": str(sp),
        "total_records": len(gruplar),
        "records_with_invite_code": with_code,
        "updated_records": updated,
        "written": bool(write and updated > 0),
    }


def reconcile_snapshot_to_db(conn, snapshot_path=None, apply=False, include_unchecked=True):
    """Snapshot'taki KESIN davet kodlarini DB pending_check(/unchecked) ile kesistirip resmi mark yoluyla already_member yapar.

    Ad benzerligi tek basina ASLA isaretlenmez (yalniz bilgi olarak `name_only_candidates_skipped` icinde doner).
    """
    sp = Path(snapshot_path) if snapshot_path else default_snapshot_path()
    if not sp.exists():
        return {"ok": False, "error": f"snapshot bulunamadi: {sp}"}

    data = json.loads(sp.read_text(encoding="utf-8"))
    gruplar = data.get("gruplar") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not isinstance(gruplar, list):
        return {"ok": False, "error": "gecersiz snapshot bicimi"}

    # 1) Snapshot'tan kod haritasi ve kodsuz adlar
    snap_codes = {}  # code -> group_name
    snap_name_only = {}  # folded_name -> raw_name
    for rec in gruplar:
        if not isinstance(rec, dict):
            continue
        nm = str(rec.get("header_adi") or rec.get("ad") or rec.get("name") or "").strip()
        codes = extract_invite_codes_from_record(rec)
        if codes:
            for c in codes:
                snap_codes.setdefault(c, nm)
        else:
            fn = _fold_name(nm)
            if fn and len(fn) >= 6:
                snap_name_only.setdefault(fn, nm)

    # 2) DB adaylari (pending_check [+ unchecked])
    statuses = ("pending_check", "unchecked") if include_unchecked else ("pending_check",)
    ph = ",".join("?" for _ in statuses)
    rows = conn.execute(
        f"SELECT code, status, name FROM groups WHERE status IN ({ph})",
        statuses,
    ).fetchall()
    db_by_code = {r["code"]: dict(r) for r in rows}

    # 3) KESIN KOD KESISIMI (guvenli isaretleme adaylari)
    exact_matches = []
    already_done_in_db = 0
    for code, snap_name in snap_codes.items():
        if code in db_by_code:
            row = db_by_code[code]
            exact_matches.append(
                {
                    "code": code,
                    "db_status": row["status"],
                    "db_name": row["name"] or "",
                    "snapshot_name": snap_name,
                }
            )
        else:
            ex = conn.execute("SELECT status FROM groups WHERE code=?", (code,)).fetchone()
            if ex and ex["status"] in ("joined", "joined_community", "joined_readonly", "already_member"):
                already_done_in_db += 1

    # 4) Kodsuz ad eslesmeleri — GUVENLIK ICIN ASLA ISARETLENMEZ, yalniz raporlanir
    name_only_skipped = []
    if snap_name_only:
        for r in rows:
            if r["code"] in snap_codes:
                continue
            fn = _fold_name(r["name"])
            if fn and fn in snap_name_only:
                name_only_skipped.append(
                    {
                        "code": r["code"],
                        "db_status": r["status"],
                        "db_name": r["name"],
                        "snapshot_name": snap_name_only[fn],
                        "reason": "name_only_no_invite_code_skipped_for_safety",
                    }
                )

    marked = []
    apply_res = None
    if apply and exact_matches:
        last_res = None
        for m in exact_matches:
            # Resmi core.mark_code yolu (tum DB degismezleri, events.jsonl, cooldown temizligi, gunluk cap harcamaz!)
            last_res = core.mark_code(
                conn,
                m["code"],
                "already_member",
                name=m["snapshot_name"] or m["db_name"] or None,
                note="reconcile:snapshot_invite_code",
            )
            marked.append(m["code"])
        apply_res = {
            "applied": len(marked),
            "counts": (last_res or {}).get("counts"),
        }

    return {
        "ok": True,
        "dry_run": not bool(apply),
        "snapshot_path": str(sp),
        "snapshot_total_groups": len(gruplar),
        "snapshot_unique_invite_codes": len(snap_codes),
        "already_member_or_joined_in_db": already_done_in_db,
        "exact_code_matches_count": len(exact_matches),
        "exact_code_matches": exact_matches[:50],
        "marked_count": len(marked),
        "marked_codes": marked[:50],
        "name_only_candidates_skipped_count": len(name_only_skipped),
        "name_only_candidates_skipped": name_only_skipped[:20],
        "safety_policy": "ONLY exact 22-char invite_code intersection is marked via core.mark_code(already_member); name-only matches are NEVER auto-marked.",
        "apply_summary": apply_res,
    }


def auto_reconcile_if_snapshot_changed(conn, snapshot_path=None):
    """SHA-256 tabanli otomatik snapshot->DB uzlastirma kancasi (zero-LLM validate & watchdog heal icin).

    Snapshot dosyasi degismediyse <1 ms icinde `ran: False` doner; degistiyse yalniz KESIN 22-kar
    invite_code kesisimlerini resmi `core.mark_code(..., 'already_member')` yoluyla isaretler.
    """
    import hashlib

    sp = Path(snapshot_path) if snapshot_path else default_snapshot_path()
    if not sp.exists():
        return {"ok": True, "ran": False, "reason": "snapshot_missing"}
    sha = hashlib.sha256(sp.read_bytes()).hexdigest()[:16]
    last_sha = db.get_state(conn, "last_reconciled_snapshot_sha", None)
    if last_sha == sha:
        return {"ok": True, "ran": False, "reason": "snapshot_unchanged", "sha256": sha}
    res = reconcile_snapshot_to_db(conn, snapshot_path=sp, apply=True, include_unchecked=True)
    if res.get("ok"):
        db.set_state(conn, "last_reconciled_snapshot_sha", sha)
        conn.commit()
    return {
        "ok": bool(res.get("ok")),
        "ran": True,
        "sha256": sha,
        "marked_count": int(res.get("marked_count") or 0),
        "exact_code_matches_count": int(res.get("exact_code_matches_count") or 0),
        "name_only_candidates_skipped_count": int(res.get("name_only_candidates_skipped_count") or 0),
    }


def build_code_extraction_plan(conn, snapshot_path=None, max_items=30):
    """Round 10 O4: Snapshot'ta invite_code'u eksik gruplari onceliklendirir (DB pending_check ad-adaylari en uste!)."""
    sp = Path(snapshot_path) if snapshot_path else default_snapshot_path()
    if not sp.exists():
        return {"ok": False, "error": f"snapshot bulunamadi: {sp}"}
    rec = reconcile_snapshot_to_db(conn, snapshot_path=sp, apply=False, include_unchecked=True)
    if not rec.get("ok"):
        return rec
    data = json.loads(sp.read_text(encoding="utf-8"))
    gruplar = data.get("gruplar") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    priority_names = {_fold_name(x.get("snapshot_name") or "") for x in (rec.get("name_only_candidates_skipped") or [])}
    missing = []
    for idx, g in enumerate(gruplar):
        if not isinstance(g, dict):
            continue
        if extract_invite_codes_from_record(g):
            continue
        nm = str(g.get("header_adi") or g.get("ad") or g.get("name") or "").strip()
        if not nm:
            continue
        fn = _fold_name(nm)
        is_db_cand = fn in priority_names
        missing.append(
            {
                "snapshot_index": idx,
                "name": nm,
                "priority": "P0_db_pending_match" if is_db_cand else "P2_inventory_fill",
                "is_db_name_candidate": is_db_cand,
            }
        )
    missing.sort(key=lambda x: (0 if x["is_db_name_candidate"] else 1, x["snapshot_index"]))
    lim = max(1, int(max_items or 30))
    return {
        "ok": True,
        "snapshot_path": str(sp),
        "total_snapshot_groups": len(gruplar),
        "missing_invite_code_count": len(missing),
        "p0_db_candidates_count": sum(1 for x in missing if x["is_db_name_candidate"]),
        "batch_size": min(lim, len(missing)),
        "extraction_expr_source": "browser/wa_lists_flow.js -> buildExtractGroupInviteCodeExpr()",
        "next_batch": missing[:lim],
    }
