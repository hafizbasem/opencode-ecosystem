# -*- coding: utf-8 -*-
"""Inbox dosyalarini kuyruga alma + otomatik dogrulama.

Kanounik satir formati (6+ alan, '|' ile ayrilir):
  lang|source|region|hint|note|code1,code2,code3
Son alan kod listesidir; aradaki fazla '|' karakterleri note icine katilir.
--raw modunda dosyadaki tum chat.whatsapp.com/CODE ve 14-24 karakterlik kodlar cikarilir.
"""

import re
from pathlib import Path
from . import config, db, core, validate

CODE_RE = re.compile(r"[A-Za-z0-9]{14,24}")
CODE_IN_TEXT_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z0-9]{14,24})(?![A-Za-z0-9])")


def _valid_code(c):
    return bool(re.fullmatch(r"[A-Za-z0-9]{14,24}", c))


def extract_codes(text):
    """Serbest metin veya URL blogundan benzersiz WhatsApp davet kodlarini cikarir (D1 tek kaynak)."""
    if not text:
        return []
    s = str(text)
    found = []
    seen = set()
    # 1) Oncelik: acik chat.whatsapp.com/(invite/)?CODE URL'leri
    for m in re.finditer(
        r"chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{14,24})", s, re.IGNORECASE
    ):
        c = m.group(1)
        if _valid_code(c) and c not in seen:
            seen.add(c)
            found.append(c)
    # 2) URL disindaki saf kod listeleri (karisik buyuk/kucuk veya rakam iceren 18-24 kar kodlar)
    for m in CODE_IN_TEXT_RE.finditer(s):
        c = m.group(1)
        if c in seen or len(c) < 18:
            continue
        has_u = any("A" <= ch <= "Z" for ch in c)
        has_l = any("a" <= ch <= "z" for ch in c)
        has_d = any("0" <= ch <= "9" for ch in c)
        if (has_u and has_l) or (has_d and (has_u or has_l)):
            seen.add(c)
            found.append(c)
    return found


def check_known_codes(conn, codes):
    """Arastirma ajanlari icin yazma/dogrulama oncesi hizli dedupe kontrolu."""
    cleaned = []
    seen = set()
    invalid = []
    for raw in codes or []:
        for tok in re.split(r"[\s,;]+", str(raw or "")):
            tok = tok.strip()
            if not tok:
                continue
            m = re.search(r"chat\.whatsapp\.com/([A-Za-z0-9]{14,24})", tok)
            if m:
                tok = m.group(1)
            if not _valid_code(tok):
                invalid.append(tok[:40])
                continue
            if tok not in seen:
                seen.add(tok)
                cleaned.append(tok)
    if not cleaned:
        return {
            "ok": True,
            "total": 0,
            "known_count": 0,
            "new_count": 0,
            "dupe_rate": 0.0,
            "new_codes": [],
            "known_codes": [],
            "invalid": invalid,
        }
    known = set()
    for i in range(0, len(cleaned), 400):
        chunk = cleaned[i : i + 400]
        q = "SELECT code FROM groups WHERE code IN (%s)" % ",".join("?" * len(chunk))
        for r in conn.execute(q, chunk).fetchall():
            known.add(r["code"])
    # Round 9 Track C: Link Kayit Defteri'ndeki (lists/link-kayit-defteri.csv) kodlari da on-dedupe kapsamina al
    known_in_registry = set()
    try:
        from . import link_registry

        reg = link_registry.load_registry()
        if reg:
            for c in cleaned:
                if c in reg:
                    known_in_registry.add(c)
                    known.add(c)
    except Exception:
        pass
    new_codes = [c for c in cleaned if c not in known]
    known_codes = [c for c in cleaned if c in known]
    dupe_rate = round(len(known_codes) / float(len(cleaned)), 3)
    return {
        "ok": True,
        "total": len(cleaned),
        "known_count": len(known_codes),
        "known_in_registry_count": len(known_in_registry),
        "new_count": len(new_codes),
        "dupe_rate": dupe_rate,
        "new_codes": new_codes,
        "known_codes": known_codes,
        "invalid": invalid,
    }


def _record_pack_yield(conn, filename, added, dupes, promoted, now_s):
    """Outbox dosya adindan (research-<pack>__<run>.txt) paket verimini ve olu recipe kolonlarini guncelle."""
    m = re.match(r"^research-([a-z0-9-]+)__\d+\.txt$", str(filename or ""), re.IGNORECASE)
    if not m:
        return
    pack = m.group(1).lower()
    total = added + dupes
    dupe_rate = round(dupes / float(total), 3) if total > 0 else 0.0
    status = "empty" if total == 0 else ("high_dupe" if (total >= 5 and dupe_rate >= 0.80) else "ok")
    try:
        # research_recipes.last_status / last_found kolonlarini canlandir
        row = conn.execute(
            "SELECT seq FROM research_recipes WHERE pack=? ORDER BY COALESCE(last_used_at,'') DESC, seq ASC LIMIT 1",
            (pack,),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE research_recipes SET last_status=?, last_found=? WHERE seq=?",
                (status, int(added), row["seq"]),
            )
    except Exception:
        pass
    ymap = db.get_state(conn, "research_yield", {}) or {}
    if not isinstance(ymap, dict):
        ymap = {}
    cur = ymap.get(pack) or {"files": 0, "added": 0, "dupes": 0, "promoted": 0}
    cur["files"] = int(cur.get("files", 0)) + 1
    cur["added"] = int(cur.get("added", 0)) + int(added)
    cur["dupes"] = int(cur.get("dupes", 0)) + int(dupes)
    cur["promoted"] = int(cur.get("promoted", 0)) + int(promoted or 0)
    tot_all = cur["added"] + cur["dupes"]
    cur["dupe_rate"] = round(cur["dupes"] / float(tot_all), 3) if tot_all else 0.0
    cur["last_at"] = now_s
    cur["last_status"] = status
    ymap[pack] = cur
    db.set_state(conn, "research_yield", ymap)
    if status == "high_dupe":
        core.event(
            conn,
            "high_dupe_rate",
            f"Yuksek dupe orani ({pack}): {dupes}/{total} dupe (%{round(dupe_rate*100)}), yeni={added}",
            {"pack": pack, "file": filename, "added": added, "dupes": dupes, "dupe_rate": dupe_rate},
        )


def parse_canonical(line):
    """Kanounik (lang|source|region|hint|note|codes) VE URL-ilk (URL|name|lang|region|source|hint)
    satirlarini kayipsiz cozumler (R22 F15: ajan ciktilari sessizce dusmez!).
    """
    raw_line = str(line or "").strip()
    if not raw_line:
        return None
    fields = [f.strip() for f in raw_line.split("|")]

    def _extract_field_codes(text):
        found = []
        seen = set()
        for m in re.finditer(
            r"chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{14,24})",
            str(text or ""),
            re.IGNORECASE,
        ):
            c = m.group(1)
            if _valid_code(c) and c not in seen:
                seen.add(c)
                found.append(c)
        for tok in re.split(r"[,\s]+", str(text or "")):
            tok = tok.strip()
            if tok and _valid_code(tok) and tok not in seen:
                seen.add(tok)
                found.append(tok)
        return found

    lang = source = region = hint = note = ""
    codes = []

    if len(fields) >= 6:
        # 1) Standart kanonik format: lang|source|region|hint|note|code1,code2
        tail_codes = _extract_field_codes(fields[-1])
        head_url_codes = re.findall(
            r"chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{14,24})",
            fields[0],
            re.IGNORECASE,
        )
        head_url_codes = [c for c in head_url_codes if _valid_code(c)]
        if tail_codes and not head_url_codes:
            lang, source, region, hint = fields[0], fields[1], fields[2], fields[3]
            note = "|".join(fields[4:-1]).strip()
            codes = tail_codes
        elif head_url_codes or (_valid_code(fields[0]) and not tail_codes):
            # 2) URL-ilk ajan formati: URL | name/hint | lang | region | source | note/hint
            codes = head_url_codes or [fields[0]]
            name_or_hint = fields[1]
            lang = fields[2]
            region = fields[3]
            source = fields[4]
            extra_note = "|".join(fields[5:]).strip()
            hint = name_or_hint or extra_note
            note = extra_note if (name_or_hint and extra_note != name_or_hint) else name_or_hint
        else:
            # 3) Herhangi bir alanda chat.whatsapp.com/CODE varsa asla sessizce dusurme!
            any_url_codes = re.findall(
                r"chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{14,24})",
                raw_line,
                re.IGNORECASE,
            )
            codes = list(dict.fromkeys(c for c in any_url_codes if _valid_code(c)))
            if not codes:
                return None
            lang = fields[2] if len(fields[2]) <= 5 else (fields[0] if len(fields[0]) <= 5 else "tr")
            region = fields[3] if len(fields) > 3 else ""
            source = fields[4] if len(fields) > 4 else "inbox"
            hint = fields[1] or (fields[5] if len(fields) > 5 else "")
            note = "|".join(fields[5:]).strip()
    else:
        # 4) Kisa satirlar: dogrudan chat.whatsapp.com/CODE (veya URL|...) iceriyorsa kurtar
        any_url_codes = re.findall(
            r"chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{14,24})",
            raw_line,
            re.IGNORECASE,
        )
        codes = list(dict.fromkeys(c for c in any_url_codes if _valid_code(c)))
        if not codes:
            return None
        hint = fields[1] if len(fields) > 1 else ""
        lang = fields[2] if len(fields) > 2 else ""
        region = fields[3] if len(fields) > 3 else ""
        source = fields[4] if len(fields) > 4 else "inbox"
        note = hint

    if not codes:
        return None
    # R13-D1: Kaymis alan adi/platform sutunlarini (orn. lang='youtube.com') ingeste girmeden temizle
    try:
        from . import data_quality

        if lang and not data_quality.is_valid_iso_lang(lang):
            lang, region, source, _ = data_quality.normalize_lang_and_region(
                lang, region, name=hint, source=source
            )
    except Exception:
        pass
    return {
        "lang": lang,
        "source": source or "inbox",
        "region": region,
        "hint": hint,
        "note": note,
        "codes": codes,
    }


def ingest_file(
    conn,
    path,
    raw=False,
    lang=None,
    source=None,
    region=None,
    hint=None,
    do_validate=True,
    quiet=False,
    topic=None,
):
    p = Path(path)
    if not p.is_absolute():
        p = config.ROOT / p
    text = p.read_text(encoding="utf-8", errors="ignore")
    now_s = config.now_iso()
    entries = []  # (lang, source, region, hint, note, code)
    bad = 0
    if raw:
        codes = list(dict.fromkeys(CODE_IN_TEXT_RE.findall(text)))
        # chat.whatsapp.com/CODE kaliplarini onceliklendir
        preferred = re.findall(r"chat\.whatsapp\.com/([A-Za-z0-9]{14,24})", text)
        ordered = list(dict.fromkeys(preferred + codes))
        for c in ordered:
            entries.append(
                (lang or "", source or "raw-file", region or "", hint or p.name, "", c)
            )
    else:
        for line in [
            l.strip()
            for l in text.splitlines()
            if l.strip() and not l.strip().startswith("#")
        ]:
            parsed = parse_canonical(line)
            if not parsed:
                bad += 1
                continue
            for c in parsed["codes"]:
                entries.append(
                    (
                        parsed["lang"],
                        parsed["source"],
                        parsed["region"],
                        parsed["hint"],
                        parsed["note"],
                        c,
                    )
                )

    cols = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
    has_topic_col = "topic" in cols
    eff_topic = str(topic or "hac-umre").strip().lower()
    if topic is None and has_topic_col:
        try:
            from . import topics as topics_mod

            eff_topic = str(topics_mod.get_active_topic(conn)["slug"]).strip().lower()
        except Exception:
            eff_topic = "hac-umre"
    existing = {r["code"] for r in conn.execute("SELECT code FROM groups").fetchall()}
    added_codes = []
    inventory_added = 0
    dupes = 0
    for lg, src, reg, hn, nt, c in entries:
        if not _valid_code(c):
            bad += 1
            continue
        if c in existing:
            dupes += 1
            continue
        existing.add(c)
        # v3.0 Alt Plan 2: wa-group-info* kaynakli kendi-davet kodlari ASLA unchecked/pending_check olmaz -> already_member envanteri!
        init_status = "already_member" if str(src or "").strip().lower().startswith("wa-group-info") else "unchecked"
        if has_topic_col:
            conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    c,
                    "https://chat.whatsapp.com/" + c,
                    "",
                    lg,
                    reg,
                    src,
                    hn,
                    nt[:300],
                    init_status,
                    eff_topic,
                    now_s,
                    now_s,
                    now_s,
                ),
            )
        else:
            conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,hint,note,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    c,
                    "https://chat.whatsapp.com/" + c,
                    "",
                    lg,
                    reg,
                    src,
                    hn,
                    nt[:300],
                    init_status,
                    now_s,
                    now_s,
                    now_s,
                ),
            )
        if init_status == "unchecked":
            added_codes.append(c)
        else:
            inventory_added += 1
    conn.commit()
    total = core.total_groups(conn)
    unchecked = conn.execute(
        "SELECT COUNT(*) c FROM groups WHERE status='unchecked'"
    ).fetchone()["c"]
    core.append_log(
        f"[{now_s}] Toplu ekleme ({p.name}): +{len(added_codes)} aday, {dupes} dupe, {bad} gecersiz. Toplam {total} link; unchecked={unchecked}"
    )
    core.event(
        conn,
        "ingest",
        f"Toplu ekleme ({p.name}): +{len(added_codes)} aday, {dupes} dupe, {bad} gecersiz",
        {
            "file": str(p),
            "added": len(added_codes),
            "dupes": dupes,
            "bad": bad,
            "raw": raw,
        },
    )
    conn.commit()
    summary = {
        "ok": True,
        "file": str(p),
        "added": len(added_codes),
        "inventory_added": inventory_added,
        "dupes": dupes,
        "bad": bad,
        "total": total,
        "new_codes": added_codes,
        "validated": None,
    }
    if do_validate and added_codes:
        # sadece bu partide eklenen ve hala unchecked olan kodlari dogrula
        res = validate.validate_and_apply(conn, codes=added_codes, quiet=quiet)
        summary["validated"] = {
            "total": res["total"],
            "valid": res["valid"],
            "promoted": res["promoted"],
        }
        summary["valid"] = res["valid"]
        summary["promoted"] = res["promoted"]
    _record_pack_yield(
        conn, p.name, len(added_codes), dupes, summary.get("promoted") or 0, now_s
    )
    conn.commit()
    return summary


def process_outbox(
    conn, outbox_dir=None, archive_dir=None, min_age_seconds=3, quiet=True
):
    """Ajan outbox klasorundeki yeni/degismis kanonik dosyalari ice al, dogrula, arsivle.
    Donus: {ok, processed:[{file, sha, added, dupes, bad, valid, promoted}], skipped:[...], total_added, total_valid, total_promoted}
    """
    import hashlib
    import shutil
    import time

    outbox = Path(outbox_dir) if outbox_dir else (config.ROOT / "inbox" / "outbox")
    archive = Path(archive_dir) if archive_dir else (config.ROOT / "inbox" / "archive")
    outbox.mkdir(parents=True, exist_ok=True)
    archive.mkdir(parents=True, exist_ok=True)
    ingested = db.get_state(conn, "ingested_files", {}) or {}
    processed, skipped = [], []
    now_ts = time.time()
    for f in sorted(outbox.glob("*.txt")):
        if not f.is_file():
            continue
        try:
            data = f.read_bytes()
        except Exception as e:
            skipped.append({"file": f.name, "why": "read_error: " + str(e)[:80]})
            continue
        sha = hashlib.sha256(data).hexdigest()[:16]
        if ingested.get(f.name) == sha:
            # zaten islenmis ayni icerik: arsive tasi
            try:
                shutil.move(str(f), str(archive / f.name))
            except Exception:
                pass
            skipped.append({"file": f.name, "why": "already_ingested"})
            continue
        age = now_ts - f.stat().st_mtime
        if age < min_age_seconds:
            skipped.append({"file": f.name, "why": f"too_fresh ({age:.1f} sn)"})
            continue
        try:
            r = ingest_file(conn, f, do_validate=True, quiet=quiet)
        except Exception as e:
            skipped.append({"file": f.name, "why": "ingest_error: " + str(e)[:100]})
            continue
        if r["added"] == 0 and r["bad"] > 0:
            core.event(
                conn,
                "ingest_format_warning",
                f"Outbox dosyasi {f.name}: +{r['added']} eklendi ama {r['bad']} gecersiz satir (format uyarisi)",
                {"file": f.name, "added": r["added"], "bad": r["bad"], "dupes": r["dupes"]},
            )
        ingested[f.name] = sha
        processed.append(
            {
                "file": f.name,
                "sha": sha,
                "added": r["added"],
                "dupes": r["dupes"],
                "bad": r["bad"],
                "valid": r.get("valid"),
                "promoted": r.get("promoted"),
            }
        )
        try:
            shutil.move(str(f), str(archive / f.name))
        except Exception:
            pass
    db.set_state(conn, "ingested_files", ingested)
    conn.commit()
    tot_added = sum(x["added"] for x in processed)
    tot_valid = sum((x.get("valid") or 0) for x in processed)
    tot_prom = sum((x.get("promoted") or 0) for x in processed)
    if processed:
        core.event(
            conn,
            "outbox_ingest",
            f"Outbox'tan {len(processed)} dosya ice alindi: +{tot_added} aday, {tot_valid} gecerli, {tot_prom} kuyruga alindi",
            {"processed": processed, "skipped": skipped},
        )
        conn.commit()
    return {
        "ok": True,
        "processed": processed,
        "skipped": skipped,
        "total_added": tot_added,
        "total_valid": tot_valid,
        "total_promoted": tot_prom,
    }
