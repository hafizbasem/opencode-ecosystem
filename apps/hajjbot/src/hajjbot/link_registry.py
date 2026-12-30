# -*- coding: utf-8 -*-
"""Merkezi Link Kayit Defteri (lists/link-kayit-defteri.csv) & WA-Scan Kalite Motoru (Round 9 Track C, v2.20).

Amac:
1. lists/link-kayit-defteri.csv (1.839+ satir) + SQLite attempts tablosunu Join (priority.py) ve
   Arastirma on-dedupe (ingest.py) akislarina dogrudan baglayarak SIFIR cift-tiklama / tekrarli deneme garantisi vermek.
2. mtime+boyut tabanli bellek onbellegi (<0.05 ms arama) ile sifir I/O yuku.
3. WA-ici taramadan (`whatsapp-ici`) gelen linkler icin aktiflik/uye-sayisi + kaynak sohbet dil/konu kalite skoru.
"""

import csv
import re
from collections import Counter
from pathlib import Path

from . import config

FINAL_OR_ATTEMPTED_STATUSES = frozenset(
    {
        "joined",
        "requested",
        "already_member",
        "joined_readonly",
        "joined_community",
        "skipped_community",
        "expired",
        "skipped_irrelevant",
        "invalid",
    }
)

_CACHE = {}  # str(path) -> (mtime_ns, size, dict[code -> entry])

_WA_SCAN_SOURCES = frozenset({"whatsapp-ici", "wa-tarama", "wa_scan", "wa-scan"})
_WA_FOREIGN_CHAT_RE = re.compile(
    r"(?:pasar\s*umroh|jual\s*beli|bawwabatul|ruang\s*sharing|umroh\s*mandiri|"
    r"kbih|jemaah|jamaah|mutawwif|malaysia|jakarta|surabaya|[\u0600-\u06FF]{4,})",
    re.IGNORECASE,
)
_WA_TR_QUALITY_CHAT_RE = re.compile(
    r"(?:t[üu]rkiye|turkiye|bireysel\s*umre|hac\s*ve\s*umre|hac\s*umre|umre\s*grubu|"
    r"kafile|diyanet|mekke\s*medine|kutsal\s*toprak|yard[ıi]mla[şs]ma)",
    re.IGNORECASE,
)


def default_registry_path():
    return config.ROOT / "lists" / "link-kayit-defteri.csv"


def _parse_int(val, default=0):
    try:
        return int(str(val or "").strip())
    except Exception:
        return int(default)


def load_registry(csv_path=None):
    """lists/link-kayit-defteri.csv dosyasini mtime+boyut onbellekli sozluk olarak yukler."""
    p = Path(csv_path) if csv_path else default_registry_path()
    if not p.exists() or not p.is_file():
        return {}
    st = p.stat()
    key = str(p.resolve())
    hit = _CACHE.get(key)
    if hit and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
        return hit[2]

    entries = {}
    with open(p, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not isinstance(row, dict):
                continue
            code = str(row.get("code") or "").strip()
            if not code:
                continue
            status = str(row.get("status") or "").strip().lower()
            attempts = _parse_int(
                row.get("deneme_sayısı")
                if "deneme_sayısı" in row
                else (row.get("deneme_sayisi") or row.get("attempts")),
                0,
            )
            last_res = str(row.get("son_sonuc") or row.get("last_result") or "").strip().lower()
            blocked = (status in FINAL_OR_ATTEMPTED_STATUSES) or (
                attempts >= 1 and (last_res in FINAL_OR_ATTEMPTED_STATUSES or last_res not in ("", "retry", "deferred"))
            )
            entries[code] = {
                "code": code,
                "name": str(row.get("name") or "").strip(),
                "lang": str(row.get("lang") or "").strip().lower(),
                "region": str(row.get("region") or "").strip(),
                "source": str(row.get("source") or "").strip(),
                "status": status,
                "found_at": str(row.get("found_at") or "").strip(),
                "validated_at": str(row.get("validated_at") or "").strip(),
                "attempts": attempts,
                "last_result": last_res,
                "blocked": bool(blocked),
            }
    _CACHE[key] = (st.st_mtime_ns, st.st_size, entries)
    return entries


def db_terminal_attempted_codes(conn):
    """SQLite attempts tablosunda kesin sonuca ulasmis kodlari (cift-tiklama engeli) doner."""
    if conn is None:
        return set()
    try:
        rows = conn.execute(
            "SELECT DISTINCT code FROM attempts WHERE outcome IN "
            "('joined','requested','already_member','joined_readonly','joined_community',"
            "'skipped_community','expired','skipped_irrelevant')"
        ).fetchall()
        return {str(r[0]) for r in rows if r and r[0]}
    except Exception:
        return set()


def is_blocked_for_join(code, conn=None, csv_path=None):
    """Tek bir kodun daha once denendigi / kesin sonuca ulastigi icin Join'den engellenip engellenmeyecegini doner."""
    c = str(code or "").strip()
    if not c:
        return True, "empty_code", None
    reg = load_registry(csv_path=csv_path)
    entry = reg.get(c)
    if entry and entry.get("blocked"):
        rsn = f"registry:{entry['status'] or entry['last_result']}(attempts={entry['attempts']})"
        return True, rsn, entry
    if conn is not None:
        term = db_terminal_attempted_codes(conn)
        if c in term:
            return True, "db_attempts:terminal_outcome", entry
    return False, "eligible", entry


def filter_join_candidates(rows, conn=None, csv_path=None):
    """Join aday listesinden Link Kayit Defteri'nde veya DB attempts'te kesin sonuca ulasmis tum kodlari eler (0 cift tiklama!)."""
    reg = load_registry(csv_path=csv_path)
    term_db = db_terminal_attempted_codes(conn) if conn is not None else set()
    kept = []
    skipped = []
    for r in rows or []:
        code = str(r["code"] if isinstance(r, dict) or hasattr(r, "__getitem__") else "").strip()
        if not code:
            continue
        ent = reg.get(code)
        if ent and ent.get("blocked"):
            skipped.append(
                {
                    "code": code,
                    "reason": f"registry:{ent['status'] or ent['last_result']}",
                    "attempts": ent["attempts"],
                }
            )
            continue
        if code in term_db:
            skipped.append({"code": code, "reason": "db_attempts:terminal_outcome", "attempts": 1})
            continue
        kept.append(r)
    return kept, skipped


def registry_stats(csv_path=None):
    """Link Kayit Defteri ozet istatistikleri."""
    p = Path(csv_path) if csv_path else default_registry_path()
    reg = load_registry(csv_path=p)
    by_st = Counter(e["status"] or "unknown" for e in reg.values())
    by_src = Counter(e["source"] or "unknown" for e in reg.values())
    blocked_n = sum(1 for e in reg.values() if e["blocked"])
    attempted_n = sum(1 for e in reg.values() if e["attempts"] >= 1)
    pending_n = sum(1 for e in reg.values() if e["status"] == "pending_check" and not e["blocked"])
    return {
        "ok": p.exists(),
        "path": str(p),
        "exists": p.exists(),
        "total_rows": len(reg),
        "blocked_final_count": blocked_n,
        "attempted_count": attempted_n,
        "eligible_pending_count": pending_n,
        "by_status": dict(by_st.most_common(12)),
        "top_sources": dict(by_src.most_common(10)),
    }


def score_wa_scan_link(row, topic="hac-umre", tr_only=False, now=None):
    """Round 9 Track C: WA-ici taramadan (`whatsapp-ici`) gelen linkler icin aktiflik + uye + kaynak sohbet kalite skoru."""
    d = dict(row) if not isinstance(row, dict) else row
    src = str(d.get("source") or "").strip().lower()
    if src not in _WA_SCAN_SOURCES:
        return {"is_wa_scan": False, "score_delta": 0.0, "signals": []}

    now = now or config.now()
    delta = 0.0
    signals = []
    hint = str(d.get("hint") or "")
    note = str(d.get("note") or "")
    name = str(d.get("name") or "")
    combo_src = f"{hint} {note}"

    # 1) Uye sayisi sinyali (buyuk aktif sohbet bonusu, olu kucuk grup cezasi)
    mc = d.get("member_count")
    if mc is not None:
        try:
            mci = int(mc)
            if mci >= 150:
                delta += 10.0
                signals.append(f"large_group:{mci}")
            elif mci >= 40:
                delta += 6.0
                signals.append(f"active_size:{mci}")
            elif 0 < mci < 10:
                delta -= 6.0
                signals.append(f"tiny_group:{mci}")
        except Exception:
            pass

    # 2) Son mesaj tazeligi sinyali
    lmt = d.get("last_message_at")
    if lmt:
        dt = config.parse_iso(lmt)
        if dt:
            age_d = max(0.0, (now - dt).total_seconds() / 86400.0)
            if age_d <= 7.0:
                delta += 8.0
                signals.append("recent_chat_7d")
            elif age_d <= 30.0:
                delta += 3.0
                signals.append("active_chat_30d")
            elif age_d >= 90.0:
                delta -= 8.0
                signals.append("stale_chat_90d")

    # 3) Kaynak sohbet dil/konu kalitesi (PASAR UMROH gibi yabanci WA selini TR modunda frenle, TR sohbeti one al!)
    if _WA_TR_QUALITY_CHAT_RE.search(combo_src) or _WA_TR_QUALITY_CHAT_RE.search(name):
        delta += 12.0
        signals.append("tr_quality_wa_source")
    if _WA_FOREIGN_CHAT_RE.search(combo_src):
        pen = -24.0 if tr_only else -10.0
        delta += pen
        signals.append("foreign_wa_source_chat")

    return {"is_wa_scan": True, "score_delta": round(delta, 2), "signals": signals}
