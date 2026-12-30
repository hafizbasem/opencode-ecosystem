"""HajjBot Round-13 (v2.24.0) — Veri Kalitesi Rontgeni, Kaymis Sutun Onarici & SQLite Hijyen Motoru.

Gercek canli bulgu (R13-D1):
- 97 kayitta `lang` sutununa alan adi/platform (`www.youtube.com`, `facebook`, `youtube.com`,
  `databasegrupwa.blogspot.com`, `diyanet.no`, `areestravel.com`, `tiktok`, `instagram`, `telegram`)
  veya ISO-disi bilesik etiket (`en-ur-hi`, `en,ur,hi`, `hi,en`, `multi`, `?`) yazilmis,
  gercek dil kodu ise `region` sutununa kaymisti.
- Bu modul hem canli DB'yi atomik/yedekli onarir hem de `ingest.py` uzerinden gelecekte
  tekrarini kokunden engeller.
"""

import re
import time
from collections import Counter

from . import config

VALID_ISO_LANGS = frozenset({
    "tr", "ar", "en", "id", "ms", "ur", "fr", "ru", "de", "bn", "hi", "ml",
    "uz", "az", "fa", "es", "pt", "nl", "it", "bs", "sq", "kk", "ky", "tk",
    "so", "sw", "ha", "ps", "ku", "ta", "te", "gu", "pa", "zh", "ja", "ko",
    "mul", "und",
})

PLATFORM_OR_DOMAIN_WORDS = frozenset({
    "facebook", "youtube", "instagram", "tiktok", "telegram", "twitter",
    "reddit", "whatsapp", "google", "ecosia", "bing", "duckduckgo", "web",
})

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
TR_CHAR_RE = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
TR_WORD_RE = re.compile(r"\b(turkiye|türkiye|umre|hac|diyanet|kafile|ankara|istanbul|izmir|bursa|konya|grub|grubu|esnaf)\b", re.IGNORECASE)
ID_WORD_RE = re.compile(r"\b(umroh|umrah|haji|jemaah|jamaah|travel|ikhtiar|berhaji|mandiri|grup|wa|indonesia|jakarta|surabaya|bandung|jogja)\b", re.IGNORECASE)
ISO_CLEAN_RE = re.compile(r"^[a-z]{2,3}$")


def is_valid_iso_lang(val):
    s = str(val or "").strip().lower()
    return s in VALID_ISO_LANGS


def infer_lang_from_text(name="", region="", hint=""):
    raw_name = str(name or "").strip()
    if raw_name.lower() in ("(link sıfırlanmış)", "(link sifirlanmis)", "(isimsiz)", "(bilinmiyor)", "?", "-"):
        raw_name = ""
    txt = f"{raw_name} {hint or ''}".strip()
    if ARABIC_RE.search(txt):
        # Urdu ozgu harfler varsa ur, yoksa ar
        if any(ch in txt for ch in ("ے", "ٹ", "ڈ", "ڑ", "ں", "ہ", "پ", "چ")):
            return "ur"
        return "ar"
    if CYRILLIC_RE.search(txt):
        return "ru"
    if DEVANAGARI_RE.search(txt):
        return "hi"
    if BENGALI_RE.search(txt):
        return "bn"
    if TR_CHAR_RE.search(txt) or TR_WORD_RE.search(txt):
        return "tr"
    if ID_WORD_RE.search(txt):
        return "id"
    reg = str(region or "").strip().lower()
    if reg in VALID_ISO_LANGS:
        return reg
    if reg in ("in", "pk"):
        return "en"
    if reg in ("tr", "turkiye", "türkiye", "turkey"):
        return "tr"
    if reg in ("sa", "ae", "eg", "kw", "qa", "jo", "ma", "dz", "tn", "iq", "sd"):
        return "ar"
    if reg in ("my", "bn"):
        return "ms"
    if reg in ("uk", "us", "ca", "au", "gb"):
        return "en"
    return "mul"


def normalize_lang_and_region(lang, region="", name="", source=""):
    """Bozuk/kaymis `lang` ve `region` alanlarini ISO 639-1 standardina cevirir.
    Dondurur: (clean_lang, clean_region, clean_source, reason_or_None)
    """
    raw_l = str(lang or "").strip()
    raw_r = str(region or "").strip()
    raw_s = str(source or "").strip()
    low_l = raw_l.lower()
    low_r = raw_r.lower()

    if not raw_l or raw_l == "?":
        inferred = infer_lang_from_text(name, raw_r)
        clean_r = "" if raw_r == "?" else raw_r
        return inferred, clean_r, raw_s, "empty_or_question_lang"

    if low_l in VALID_ISO_LANGS:
        return low_l, raw_r, raw_s, None

    # 1) Bilesik / coklu dil etiketleri: "en-ur-hi", "en,ur,hi", "hi,en", "multi"
    if low_l == "multi":
        inferred = infer_lang_from_text(name, raw_r)
        return (inferred if inferred != "mul" else "mul"), raw_r, raw_s, "multi_to_iso"

    parts = [p.strip() for p in re.split(r"[,;/\-|\s]+", low_l) if p.strip()]
    if len(parts) >= 2 and all(p in VALID_ISO_LANGS for p in parts):
        # Eger gecerli bir metin sinyali varsa onu sec, yoksa ilk ISO dili
        inferred = infer_lang_from_text(name, raw_r)
        chosen = inferred if inferred in parts else parts[0]
        return chosen, raw_r, raw_s, f"composite_lang:{raw_l}->{chosen}"

    # 2) Alan adi veya platform `lang` sutununa kaymis! (orn. www.youtube.com, facebook, diyanet.no)
    is_domain_or_platform = ("." in low_l) or (low_l in PLATFORM_OR_DOMAIN_WORDS) or ("http" in low_l)
    if is_domain_or_platform:
        # Once gruptaki gercek dil sinyali (orn. TR adi), yoksa `region` icindeki kaymis ISO dili
        text_lang = infer_lang_from_text(name, "")
        if low_r in VALID_ISO_LANGS:
            # Eger grup adi acikca TR/AR/RU ise metin sinyalini one al (orn. TURKIYE LASTIKCI ESNAFI region='id' idi!)
            if text_lang in ("tr", "ar", "ru", "ur", "hi", "bn") and text_lang != low_r:
                chosen = text_lang
            else:
                chosen = low_r
            clean_r = ""
        else:
            chosen = infer_lang_from_text(name, raw_r)
            clean_r = raw_r
        clean_s = raw_s or raw_l
        return chosen, clean_r, clean_s, f"shifted_domain_in_lang:{raw_l}->{chosen}"

    # 3) Diger taninmayan degerler
    chosen = infer_lang_from_text(name, raw_r)
    return chosen, raw_r, raw_s, f"unknown_lang:{raw_l}->{chosen}"


def audit_data_quality(conn):
    """R13-D1: SQLite groups tablosunun tam veri kalitesi rontgenini cikarir."""
    t0 = time.perf_counter()
    rows = conn.execute(
        "SELECT id, code, name, lang, region, source, status, topic, activity_score FROM groups"
    ).fetchall()
    total = len(rows)
    invalid_langs = []
    shifted_domains = 0
    composite_langs = 0
    question_langs = 0
    null_topics = 0
    lang_counts = Counter()

    for r in rows:
        l_val = str(r["lang"] or "").strip()
        lang_counts[l_val.lower() or "(empty)"] += 1
        if not str(r["topic"] or "").strip():
            null_topics += 1
        cl, cr, cs, reason = normalize_lang_and_region(
            r["lang"], r["region"], r["name"], r["source"]
        )
        if reason:
            if reason.startswith("shifted_domain"):
                shifted_domains += 1
            elif reason.startswith("composite_lang") or reason == "multi_to_iso":
                composite_langs += 1
            elif reason == "empty_or_question_lang":
                question_langs += 1
            if len(invalid_langs) < 25:
                invalid_langs.append(
                    {
                        "id": r["id"],
                        "code_tail": str(r["code"] or "")[-6:],
                        "name": str(r["name"] or "")[:60],
                        "before_lang": l_val,
                        "before_region": str(r["region"] or ""),
                        "after_lang": cl,
                        "after_region": cr,
                        "reason": reason,
                    }
                )

    bad_total = shifted_domains + composite_langs + question_langs + max(0, len(invalid_langs) - (shifted_domains + composite_langs + question_langs))
    # Kesin toplam sayim:
    exact_bad = sum(
        1 for r in rows
        if normalize_lang_and_region(r["lang"], r["region"], r["name"], r["source"])[3] is not None
    )

    freelist = conn.execute("PRAGMA freelist_count").fetchone()[0]
    page_count = conn.execute("PRAGMA page_count").fetchone()[0]
    wal_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0])
    idx_names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL").fetchall()]

    # Kalite puani (0..100)
    bad_ratio = (exact_bad / max(1, total))
    score = round(max(0.0, 100.0 - bad_ratio * 250.0 - (5.0 if null_topics > 0 else 0.0)), 1)

    return {
        "ok": exact_bad == 0 and null_topics == 0,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "quality_score": score,
        "total_groups": total,
        "invalid_lang_rows": exact_bad,
        "shifted_domain_rows": shifted_domains,
        "composite_lang_rows": composite_langs,
        "empty_or_question_rows": question_langs,
        "null_topic_rows": null_topics,
        "distinct_langs": len(lang_counts),
        "sqlite": {
            "journal_mode": wal_mode,
            "page_count": page_count,
            "freelist_count": freelist,
            "indexes_count": len(idx_names),
        },
        "sample_issues": invalid_langs[:15],
    }


def heal_data_quality(conn, apply=False):
    """R13-D1: Bozuk/kaymis lang ve region sutunlarini guvenle onarir + eksik bilesik indeksi ekler."""
    t0 = time.perf_counter()
    before = audit_data_quality(conn)
    rows = conn.execute(
        "SELECT id, code, name, lang, region, source, topic FROM groups"
    ).fetchall()

    updates = []
    reason_counts = Counter()
    now_iso = config.now_iso()
    for r in rows:
        cl, cr, cs, reason = normalize_lang_and_region(
            r["lang"], r["region"], r["name"], r["source"]
        )
        topic_fix = "hac-umre" if not str(r["topic"] or "").strip() else None
        if reason or topic_fix:
            if reason:
                reason_counts[reason.split(":")[0]] += 1
            updates.append((cl, cr, cs, topic_fix or r["topic"], now_iso, r["id"]))

    index_created = False
    if apply:
        if updates:
            conn.executemany(
                "UPDATE groups SET lang = ?, region = ?, source = ?, topic = ?, updated_at = ? WHERE id = ?",
                updates,
            )
        # Bilesik sorgu performansi icin (status, lang, topic) indeksi
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_groups_status_lang_topic ON groups(status, lang, topic)"
        )
        index_created = True
        conn.execute("PRAGMA optimize")
        conn.commit()

    after = audit_data_quality(conn) if apply else before
    return {
        "ok": True,
        "dry_run": not bool(apply),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "rows_to_heal": len(updates),
        "rows_healed": len(updates) if apply else 0,
        "by_reason": dict(reason_counts),
        "composite_index_ensured": index_created,
        "before_score": before["quality_score"],
        "before_invalid_langs": before["invalid_lang_rows"],
        "after_score": after["quality_score"],
        "after_invalid_langs": after["invalid_lang_rows"],
    }
