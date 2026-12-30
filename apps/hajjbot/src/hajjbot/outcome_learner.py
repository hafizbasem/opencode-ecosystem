# -*- coding: utf-8 -*-
"""Sonuc-Ogrenmeli Join Kalite Kapisi (Round 5 Madde 4 & 10, v2.17).

Canli 'joined_readonly', 'already_member', 'skipped_community' ve 'expired' sonuclarindan
otomatik desen cikararak join kuyrugunun 5 dakikalik degerli slotlarini korur:
1) Salt-okunur / duyuru / eski-yil tuzagi (ornek canli bulgular: 'TICKETS GROUP FARE', 'VIDEOS',
   'حج١٤٤٣', 'حج ١٤٤٣ه', 'only admins', 'broadcast', 'duyuru kanali') -> ceza + uyari.
2) Cift 'already_member' / zaten-uye grup adi baskilama: kullanicinin halihazirda uye oldugu
   grup adiyla ayni normalize ada sahip yeni davet linkini (kopya link) otomatik yakalar!
3) Kaynak bazli gercek donusum ogrenmesi (readonly/expired orani >=%60 olan kaynaklara negatif agirlik).
"""

import re
import unicodedata
from collections import Counter

from . import config, db

MODEL_STATE_KEY = "outcome_learner_model"

# Canli joined_readonly / duyuru gruplarindan cikarilan yuksek-isabetli sinyaller
READONLY_TRAP_RE = re.compile(
    r"(?:\b(?:videos?|broadcast|announcements?|updates?\s*only|only\s*admins?|news\s*channel|"
    r"tickets?\s*group\s*fare|group\s*fare|fare\s*updates?|alert\s*channel|duyuru\s*kanal[ıi]|"
    r"sadece\s*y[öo]netici|ilan\s*kanal[ıi])\b|أخبار|إعلانات\s*فقط|فيديوهات)",
    re.IGNORECASE,
)

# 2026+ yilinda 3+ yil eski sezon/Hicri yil tuzaklari (canli ornek: 'حج١٤٤٣', 'حج ١٤٤٣ه')
STALE_SEASON_RE = re.compile(
    r"(?:(?:1440|1441|1442|1443|1444|١٤٤٠|١٤٤١|١٤٤٢|١٤٤٣|١٤٤٤)\s*ه?|\b(?:2019|2020|2021|2022|2023)\b)",
    re.IGNORECASE,
)

_TOKEN_RE = re.compile(r"[^\W\d_]{4,}", re.UNICODE)
_STOP_TOKENS = frozenset(
    {
        "hajj", "umrah", "umre", "umroh", "haji", "group", "whatsapp", "travel", "tours", "tour",
        "makkah", "madinah", "mekke", "medine", "grup", "grubu", "turkiye", "türkiye",
        "العمرة", "عمرة", "الحج", "مكة", "المدينة", "حملة", "قافلة", "للسفريات", "والعمرة",
    }
)


def norm_group_name(name):
    """Unicode / emoji / bosluk / noktalama bagimsiz kesin grup adi normalizasyonu."""
    s = unicodedata.normalize("NFKC", str(name or ""))
    s = s.replace("\u0130", "i").replace("I", "i").replace("\u0131", "i").lower()
    # Arapca hareke / tatwil + emoji/sembolleri at, harf+rakam koru
    s = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", s)
    s = re.sub(r"[^\w\s]+", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def compute_outcome_model(conn):
    """DB'deki canli sonuclardan (salt-okunur) ogrenilmis desen modelini hesaplar."""
    rows = conn.execute(
        "SELECT code, name, source, status FROM groups WHERE status IN "
        "('joined','joined_community','joined_readonly','already_member','skipped_community','expired')"
    ).fetchall()

    member_names = set()
    readonly_tokens = Counter()
    joined_tokens = Counter()
    src_stats = {}

    for r in rows:
        st = r["status"] or ""
        nm = r["name"] or ""
        src = (r["source"] or "").strip().lower() or "?"
        ss = src_stats.setdefault(src, {"joined": 0, "readonly": 0, "already": 0, "expired": 0, "community": 0})
        nn = norm_group_name(nm)

        if st in ("joined", "joined_community", "joined_readonly", "already_member") and len(nn) >= 5:
            member_names.add(nn)

        toks = {t.lower() for t in _TOKEN_RE.findall(nm) if t.lower() not in _STOP_TOKENS}
        if st == "joined":
            ss["joined"] += 1
            for t in toks:
                joined_tokens[t] += 1
        elif st == "joined_readonly":
            ss["readonly"] += 1
            for t in toks:
                readonly_tokens[t] += 1
        elif st == "already_member":
            ss["already"] += 1
        elif st == "expired":
            ss["expired"] += 1
        elif st == "skipped_community":
            ss["community"] += 1

    # Yalniz readonly'de >=2 kez gorulup normal 'joined'da gorulmeyen veya >=2x baskin tokenleri ogren
    learned_readonly_tokens = []
    for tok, rcnt in readonly_tokens.most_common(40):
        jcnt = joined_tokens.get(tok, 0)
        if rcnt >= 2 and rcnt > jcnt * 1.5:
            learned_readonly_tokens.append({"token": tok, "readonly_hits": rcnt, "joined_hits": jcnt})

    # Kaynak bazli ceza/odul haritasi
    source_penalties = {}
    for src, ss in src_stats.items():
        tot = sum(ss.values())
        if tot < 3:
            continue
        bad = ss["readonly"] + ss["expired"] + ss["community"]
        bad_rate = bad / tot
        if bad_rate >= 0.60:
            source_penalties[src] = round(-12.0 * bad_rate, 1)
        elif ss["joined"] / tot >= 0.50:
            source_penalties[src] = round(6.0 * (ss["joined"] / tot), 1)

    return {
        "updated_at": config.now_iso(),
        "known_member_names_count": len(member_names),
        "known_member_names": sorted(member_names),
        "learned_readonly_tokens": learned_readonly_tokens[:20],
        "source_adjustments": source_penalties,
        "sample_counts": {
            "joined": sum(v["joined"] for v in src_stats.values()),
            "joined_readonly": sum(v["readonly"] for v in src_stats.values()),
            "already_member": sum(v["already"] for v in src_stats.values()),
            "expired": sum(v["expired"] for v in src_stats.values()),
            "skipped_community": sum(v["community"] for v in src_stats.values()),
        },
    }


def train_outcome_model(conn):
    """Modeli egitir ve DB state['outcome_learner_model'] icine kaydeder."""
    m = compute_outcome_model(conn)
    db.set_state(conn, MODEL_STATE_KEY, m)
    conn.commit()
    return {"ok": True, **{k: v for k, v in m.items() if k != "known_member_names"}, "known_member_names_count": m["known_member_names_count"]}


def load_outcome_model(conn):
    """Mevcut modeli okur; yoksa canli hesaplar (salt-okunur DB ile de uyumludur)."""
    try:
        cached = db.get_state(conn, MODEL_STATE_KEY, None)
        if isinstance(cached, dict) and "known_member_names" in cached:
            return cached
    except Exception:
        pass
    return compute_outcome_model(conn)


def assess_candidate(row, model=None):
    """Bir adayi ogrenilmis readonly/already_member/stale-season risklerine gore degerlendirir."""
    model = model or {}
    name = str(row.get("name") or "")
    hint = str(row.get("hint") or "")
    note = str(row.get("note") or "")
    src = str(row.get("source") or "").strip().lower()
    blob = f"{name} {hint} {note}"
    nn = norm_group_name(name)

    flags = []
    score_delta = 0.0
    likely_already = False
    likely_readonly = False
    likely_stale = False

    # 1) Kopya already_member / zaten uye grup adi tespiti
    known_names = model.get("_name_set")
    if known_names is None:
        known_names = set(model.get("known_member_names") or [])
    if len(nn) >= 5 and nn in known_names:
        likely_already = True
        flags.append("duplicate_already_member_name")
        score_delta -= 35.0

    # 2) Statik + ogrenilmis readonly/duyuru tuzaklari
    if READONLY_TRAP_RE.search(blob):
        likely_readonly = True
        flags.append("readonly_trap_pattern")
        score_delta -= 22.0

    learned_toks = [x["token"] for x in (model.get("learned_readonly_tokens") or []) if isinstance(x, dict)]
    if learned_toks:
        low_blob = blob.lower()
        hits = [t for t in learned_toks if t in low_blob]
        if hits:
            likely_readonly = True
            flags.append("learned_readonly_token:" + ",".join(hits[:2]))
            score_delta -= 14.0

    # 3) Eski Hicri/Miladi sezon tuzagi (orn. 1443 / 2022)
    if STALE_SEASON_RE.search(name):
        likely_stale = True
        flags.append("stale_season_year")
        score_delta -= 18.0

    # 4) Kaynak gecmis agirligi
    src_adj = float((model.get("source_adjustments") or {}).get(src, 0.0))
    if src_adj:
        score_delta += src_adj
        flags.append(f"source_outcome_adj:{src_adj:+.1f}")

    recommend_defer = bool(likely_already or (likely_readonly and likely_stale))
    return {
        "score_delta": round(score_delta, 2),
        "flags": flags,
        "likely_already_member": likely_already,
        "likely_readonly": likely_readonly,
        "likely_stale_season": likely_stale,
        "recommend_defer": recommend_defer,
        "reason": flags[0] if flags else "clean",
    }
