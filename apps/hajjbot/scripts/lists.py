# -*- coding: utf-8 -*-
"""Kategori/hedef listeleri uretici (salt-okunur DB) — v2.

Kullanim: python scripts\\lists.py
Ciktilar: lists\\ altina CSV/JSON/MD yazar, ozet basar. DB degistirilmez.

Tanimlar:
- gonderilebilir: status IN ('joined','joined_community')
- gonderilebilir-tr-hac-umre: lang tr/az + (bolge Turkiye/Turkiye/TR icerir
  VEYA adinda Turkce hac/umre anahtari: hac|umre|mekke|medine|kutsal topraklar
  VEYA kullanici snapshot kaydinda uyum=dogrudan-hac-umre)
- bekleyen-tr-hac-umre: pending_check + lang tr/az + adinda hac/umre anahtari
  (priority.POSITIVE_RE, yoksa yerel kopya)
- bekleyen-tum-kalite: tum pending_check; anahtarli once, sonra priority skoru
- kullanici snapshot: lists/kullanici-gruplari-snapshot.json (varsa) DB
  listeleriyle birlestirilir; kullanici-only ilgili gruplar kaynak=kullanici,
  cakisanlar tek satir kaynak=hajjbot+kullanici (liste_kaynagi kolonu).
- kullanici-duzenlemeleri: lists/kullanici-duzenlemeleri.json (yoksa sablon
  olusturulur) ekle/cikar her uretimde uygulanir.
- WhatsApp Listeleri tanimlari: lists/whatsapp-listeleri-tanimlari.json/.md
"""

import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "hajjbot.sqlite3"
OUT = ROOT / "lists"
SRC = ROOT / "src"
SNAPSHOT_PATH = OUT / "kullanici-gruplari-snapshot.json"
EDITS_PATH = OUT / "kullanici-duzenlemeleri.json"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

try:
    from hajjbot.priority import POSITIVE_RE, _source_yield_map, is_tr_join_candidate, score_candidate
except Exception:
    POSITIVE_RE = re.compile(
        r"(hac|umre|hajj|umrah|mekke|medine|makkah|madinah|haramain|kaaba|kabe|ravza|"
        r"حج|عمرة|عمره|مكة|المدينة|الحرمين|عمرہ|حجاج|معتمرين|umroh|haji|"
        r"kutsal topraklar|kutsal|tavaf|ihram|haremeyn|zemzem|suudi|arabistan|cidde|jeddah|kafile)",
        re.IGNORECASE,
    )
    score_candidate = None
    _source_yield_map = None
    is_tr_join_candidate = None

try:
    from hajjbot import topics as topics_mod
except Exception:
    topics_mod = None

TR_HAC_RE = re.compile(
    r"(hac|hacı|umre|umra\b|mekke|medine|kutsal\s*topraklar)", re.IGNORECASE
)
TOPIC_TAGS = {
    "umre-turlari": re.compile(
        r"((umre|umrah|umroh).{0,20}(tur|tour|paket|package|travel)"
        r"|(tur|tour|paket|travel).{0,20}(umre|umrah|umroh))",
        re.IGNORECASE,
    ),
    "hac-kafileleri": re.compile(
        r"((hac|hajj|haji|hacı).{0,20}(kafile|kafila|tur|tour|paket|package|organizasyon)|kafile|kafila)",
        re.IGNORECASE,
    ),
    "bireysel-tecrube": re.compile(
        r"(bireysel|tecrübe|tecrube|deneyim|yardımlaşma|yardimlasma|paylaşım|paylasim|sharing|pengalaman|berbagi|mandiri)",
        re.IGNORECASE,
    ),
    "konaklama-vize-dolayli": re.compile(
        r"(otel|hotel|vize|visa|konaklama|accommodation|pension|hostel)", re.IGNORECASE
    ),
    "kutsal-topraklar": re.compile(
        r"(kutsal|mukaddes|haramain|haremeyn|harameyn)", re.IGNORECASE
    ),
    "hac-umre-genel": re.compile(
        r"(hac|umre|umrah|umroh|hajj|haji|hacı|حج|عمرة|عمره)", re.IGNORECASE
    ),
}

BASE_COLS = [
    "kod",
    "ad",
    "dil",
    "bölge",
    "kaynak",
    "liste_kaynagi",
    "durum",
    "bulunma_tarihi",
    "url",
    "doğrulama_tarihi",
]

WA_LIST_DEFS = [
    # (liste adi, kaynak kategori dosyasi, hedef renk, hedef ikon)
    ("TR Hac-Umre", "gonderilebilir-tr-hac-umre.csv", "yeşil", "hilal"),
    ("Türkçe İslami", "gonderilebilir-turkce-toplam.csv", "turkuaz", "cami"),
    ("Arapça Hac-Umre", "gonderilebilir-ar.csv", "altın", "kabe"),
    ("EN UR HI Hac", "gonderilebilir-en.csv", "mavi", "dunya"),
    ("ID MS Hac-Umre", "gonderilebilir-id-ms.csv", "mor", "ucak"),
    ("RU BDT Hac-Umre", "gonderilebilir-ru.csv", "turuncu", "yildiz"),
    ("HajjBot Kanalları", "ic-kanallar (sohbet adlariyla)", "kırmızı", "bot"),
    ("Diğer Hac-Umre", "gonderilebilir-diger.csv", "gri", "diger"),
]

WA_CREATION_STATUS = {
    "TR Hac-Umre": {"olusturuldu": True, "eklenen": 7, "ikon_gercek": "🕌", "not": "7/7 eklendi"},
    "Türkçe İslami": {"olusturuldu": True, "eklenen": 2, "ikon_gercek": "🌘",
                      "eksik_adlar": ["Bala Diyanet Gençlik", "RUANG SHARING UMROH MEDITAMA", "حجاج تكتل بشروا", "حجز فنادق مكة المكرمة والمدينة المنورة بأفضل العروض والأسعار", "مجموعة عبدالله بازهير لسفريات والسياحة وخدمات الحج والعمرة(1)"],
                      "not": "Liste düzenleme ekranı bulunamadı; eksik üyeler picker'da bulunamadı"},
    "Arapça Hac-Umre": {"olusturuldu": True, "eklenen": 1, "ikon_gercek": "🕋",
                        "not": "İlk 600sn penceresinde çoklu işaretleme dialog kapanmasıyla 1 üye eklendi; edit yolu bulunamadığı için kalanlar eklenemedi"},
    "EN UR HI Hac": {"olusturuldu": True, "eklenen": 19, "ikon_gercek": "🌎",
                     "eksik_adlar": ["AR Choudhary Travel & Tours", "Salafi Travel & Hijrah"],
                     "not": "19 üye işaretleme kanıtıyla eklendi; 2 ad picker'da bulunamadı"},
    "ID MS Hac-Umre": {"olusturuldu": True, "eklenen": 1, "ikon_gercek": "✈️",
                       "not": "Ekran kaybı nedeniyle 1 üyeyle oluşturuldu; edit yolu bulunamadı"},
    "RU BDT Hac-Umre": {"olusturuldu": True, "eklenen": 6, "ikon_gercek": "🤩",
                        "eksik_adlar": ["Горящие туры Алматы Астана", "УМРА. 2025."],
                        "not": "Picker'da exact eşleşme yok"},
    "HajjBot Kanalları": {"olusturuldu": True, "eklenen": 5, "ikon_gercek": "🤖",
                          "eksik_adlar": ["HajjBot · Araştırma", "OpenCode · Kullanım"],
                          "not": "Katılımlar ve Durum picker'da bulundu eklendi; Araştırma/OpenCode süre nedeniyle denenemedi"},
    "Diğer Hac-Umre": {"olusturuldu": True, "eklenen": 5, "ikon_gercek": "📌",
                       "eksik_adlar": ["حجوزات فنادق مكة المكرمة🏨", "وكالة بامطرف للسفريات🕋✈️1⃣"],
                       "not": "Picker'da bulunamadı"},
}
WA_TO_CAT = {
    "TR Hac-Umre": "gonderilebilir-tr-hac-umre",
    "Türkçe İslami": "__wa_turkce_islami__",
    "Arapça Hac-Umre": "gonderilebilir-ar",
    "EN UR HI Hac": "gonderilebilir-en",
    "ID MS Hac-Umre": "gonderilebilir-id-ms",
    "RU BDT Hac-Umre": "gonderilebilir-ru",
    "HajjBot Kanalları": "__wa_ic_kanallar__",
    "Diğer Hac-Umre": "gonderilebilir-diger",
}
IC_KANAL_PREFIXES = [
    "LINK",
    "HajjBot · Katılımlar",
    "HajjBot · Durum & Rapor",
    "HajjBot · Uyarı & Watchdog",
    "HajjBot · Komut",
    "HajjBot · Araştırma",
    "OpenCode · Kullanım",
]


def lang_norm(v):
    return (v or "").strip().lower()


def lang_tokens(v):
    return {t for t in re.split(r"[-/,\s]+", lang_norm(v)) if t}


def lang_in(v, targets):
    return lang_norm(v) in targets or bool(lang_tokens(v) & targets)


def snap_lang(v):
    s = lang_norm(v)
    if not s:
        return ""
    for key, val in [
        ("türk", "tr"),
        ("turk", "tr"),
        ("arap", "ar"),
        ("arab", "ar"),
        ("ingiliz", "en"),
        ("english", "en"),
        ("urdu", "ur"),
        ("hint", "hi"),
        ("endonez", "id"),
        ("indones", "id"),
        ("malay", "ms"),
        ("rus", "ru"),
    ]:
        if key in s:
            return val
    return re.split(r"[^a-z\-]+", s)[0][:5]


def norm_name(s):
    return re.sub(r"\s+", " ", (s or "")).strip().casefold()


def is_turkiye_region(region):
    r = lang_norm(region).replace("ü", "u").replace("ı", "i")
    if any(x in r for x in ("turkiye", "turkey", "türk", "turk")):
        return True
    return "tr" in re.split(r"[^a-z]+", r)


def is_tr_hac_eff(row):
    if not lang_in(row.get("lang"), {"tr", "az"}):
        return False
    if (row.get("_uyum") or "").startswith("dogrudan"):
        return True
    return is_turkiye_region(row.get("region")) or bool(
        TR_HAC_RE.search(row.get("name") or "")
    )


def has_keyword(row):
    return bool(POSITIVE_RE.search(row.get("name") or ""))


def topic_tags(row):
    name = row.get("name") or ""
    return [tag for tag, rx in TOPIC_TAGS.items() if rx.search(name)]


def ilgili_uyum(g):
    u = lang_norm(g.get("uyum"))
    return ("dogrudan" in u) or ("dolayli" in u) or ("dolaylı" in u)


def mesaj_ok(g):
    v = g.get("mesaj_atilabilir_tahmini")
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("evet", "true", "1", "yes"):
            return True
        if s in ("hayır", "hayir", "false", "0", "no"):
            return False
    tip = lang_norm(g.get("tip"))
    return not ("kanal" in tip or "duyuru" in tip)


def dil_kategori_label(lang):
    if lang_in(lang, {"tr", "az"}):
        return "turkce"
    if lang_in(lang, {"ar"}):
        return "ar"
    if lang_in(lang, {"en", "ur", "hi"}):
        return "en-ur-hi"
    if lang_in(lang, {"id", "ms"}):
        return "id-ms"
    if lang_in(lang, {"ru"}):
        return "ru"
    return "diger"


def partition_category(row):
    if lang_in(row.get("lang"), {"tr", "az"}):
        return "tr-hac-umre" if is_tr_hac_eff(row) else "turkce-diger"
    if lang_in(row.get("lang"), {"ar"}):
        return "ar"
    if lang_in(row.get("lang"), {"en", "ur", "hi"}):
        return "en-ur-hi"
    if lang_in(row.get("lang"), {"id", "ms"}):
        return "id-ms"
    if lang_in(row.get("lang"), {"ru"}):
        return "ru"
    return "diger"


def base_row(row, extra=None):
    out = {
        "kod": row.get("code") or "",
        "ad": row.get("name") or "",
        "dil": row.get("lang") or "",
        "bölge": row.get("region") or "",
        "kaynak": row.get("source") or "",
        "liste_kaynagi": row.get("liste_kaynagi") or "hajjbot",
        "durum": row.get("status") or "",
        "bulunma_tarihi": row.get("found_at") or "",
        "url": row.get("url") or "",
        "doğrulama_tarihi": row.get("validated_at") or "",
        "konu_etiketleri": ";".join(topic_tags(row)),
    }
    if extra:
        out.update(extra)
    return out


def write_csv(filename, rows, cols):
    path = OUT / filename
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def load_snapshot():
    if not SNAPSHOT_PATH.exists():
        return None, []
    try:
        data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None, []
    if isinstance(data, list):
        return {"gruplar": data}, list(data)
    groups = data.get("gruplar") or data.get("groups") or []
    return data, list(groups)


def ensure_edits_template():
    if EDITS_PATH.exists():
        return
    tpl = {
        "_aciklama": "Kategori adina (gonderilebilir-*.csv adi veya WhatsApp liste adi) grup adi EKLEME/Cikarma. Script her calistirmada uygular. Ornekler _ornek altinda (islenmez).",
        "ekle": {},
        "cikar": {},
        "_ornek": {
            "ekle": {"gonderilebilir-ar": ["Ornek Grup Adi"]},
            "cikar": {"TR Hac-Umre": ["Ornek Grup Adi"]},
        },
    }
    EDITS_PATH.write_text(
        json.dumps(tpl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def load_edits():
    ensure_edits_template()
    try:
        data = json.loads(EDITS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}, {}
    return (data.get("ekle") or {}), (data.get("cikar") or {})


def main(argv=None):
    global DB_PATH, OUT, SNAPSHOT_PATH, EDITS_PATH
    ap = argparse.ArgumentParser(description="HajjBot kategori ve konu-agnostik hedef listeleri uretici")
    ap.add_argument("--db", default=None, help="Opsiyonel SQLite DB yolu (test/alternatif)")
    ap.add_argument("--out", default=None, help="Opsiyonel cikti klasoru (varsayilan lists/)")
    ap.add_argument("--topic", default=None, help="Sadece belirli konu slug icin ekstra odak")
    cli_args, _ = ap.parse_known_args(argv)
    if cli_args.db:
        DB_PATH = Path(cli_args.db)
    if cli_args.out:
        OUT = Path(cli_args.out)
        SNAPSHOT_PATH = OUT / "kullanici-gruplari-snapshot.json"
        EDITS_PATH = OUT / "kullanici-duzenlemeleri.json"

    OUT.mkdir(parents=True, exist_ok=True)
    snap_meta, snap_groups = load_snapshot()
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only=ON")
        cols_info = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
        extra_sel = ""
        for ec in ("topic", "member_count", "last_message_at", "activity_score"):
            if ec in cols_info:
                extra_sel += "," + ec
        raw_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id,code,url,name,lang,region,source,hint,note,status,"
                "found_at,validated_at,checked_at" + extra_sel + " FROM groups ORDER BY lang, name, code"
            )
        ]
        status_counts = dict(Counter(r["status"] for r in raw_rows))

        # --- link kayit defteri icin attempts agregasyonu ---
        att_map = {}
        try:
            for _code, _n in conn.execute("SELECT code, COUNT(*) FROM attempts GROUP BY code"):
                att_map.setdefault(_code or "", {})["n"] = int(_n or 0)
            for _code, _oc in conn.execute(
                "SELECT code, outcome FROM attempts WHERE id IN (SELECT MAX(id) FROM attempts GROUP BY code)"):
                att_map.setdefault(_code or "", {})["son"] = _oc or ""
        except Exception:
            att_map = {}

        def to_record(r):
            return {
                "id": r.get("id"),
                "code": r.get("code") or "",
                "url": r.get("url") or "",
                "name": r.get("name") or "",
                "lang": r.get("lang") or "",
                "region": r.get("region") or "",
                "source": r.get("source") or "",
                "hint": r.get("hint") or "",
                "note": r.get("note") or "",
                "status": r.get("status") or "",
                "found_at": r.get("found_at") or "",
                "validated_at": r.get("validated_at") or "",
                "topic": r.get("topic") or "hac-umre",
                "member_count": r.get("member_count"),
                "last_message_at": r.get("last_message_at"),
                "activity_score": r.get("activity_score") or 0.0,
                "liste_kaynagi": "hajjbot",
                "_uyum": "",
            }

        all_db = [to_record(r) for r in raw_rows]
        sendable_db = [
            r for r in all_db if r["status"] in ("joined", "joined_community")
        ]
        readonly = [r for r in all_db if r["status"] == "joined_readonly"]
        pending = [r for r in all_db if r["status"] == "pending_check"]

        yields = None
        if score_candidate and _source_yield_map:
            try:
                yields = _source_yield_map(conn)
            except Exception:
                yields = None

        def scored(r):
            if not score_candidate:
                return ""
            try:
                return score_candidate(r, source_yields=yields)
            except Exception:
                return ""

        for r in pending:
            r["_score"] = scored(r)
            r["_kw"] = 1 if has_keyword(r) else 0

        def by_lang_name(rs):
            return sorted(
                rs,
                key=lambda r: (
                    lang_norm(r["lang"]),
                    (r["name"] or "").lower(),
                    r["code"] or "",
                ),
            )

        sendable_db = by_lang_name(sendable_db)
        readonly = by_lang_name(readonly)
        unified = list(sendable_db)

        # --- snapshot birlestirme ---
        snap_notes = []
        matched_sendable_ids = set()
        user_only_added = 0
        user_matched = 0
        snap_db_match = {}  # norm_name+idx -> (code,status) bilgi eslesmesi (tum DB)
        db_by_name_any = {}
        for r in all_db:
            db_by_name_any.setdefault(norm_name(r["name"]), []).append(r)
        sendable_by_name = {}
        for r in sendable_db:
            sendable_by_name.setdefault(norm_name(r["name"]), []).append(r)
        snap_name_counts = Counter(
            norm_name(g.get("ad")) for g in snap_groups if g.get("ad")
        )
        for key, cnt in snap_name_counts.items():
            if cnt > 1:
                snap_notes.append(
                    "snapshotta ayni ad "
                    + str(cnt)
                    + " kez: "
                    + key
                    + " (ayirt icin ad+onceki siralama kullanildi; ad+katilimci sayisi snapshotta varsa ondan yararlanilabilir)"
                )
        for key, lst in sendable_by_name.items():
            if len(lst) > 1:
                snap_notes.append(
                    "DB gonderilebilirde ayni ad " + str(len(lst)) + " kez: " + key
                )

        def find_any_db(name):
            lst = db_by_name_any.get(norm_name(name)) or []
            return lst[0] if lst else None

        user_records_by_snap_idx = {}
        for idx, g in enumerate(snap_groups):
            ad = (g.get("ad") or "").strip()
            if not ad:
                continue
            any_db = find_any_db(ad)
            snap_db_match[idx] = (
                (any_db["code"], any_db["status"]) if any_db else ("", "")
            )
            cands = [
                r
                for r in sendable_by_name.get(norm_name(ad), [])
                if id(r) not in matched_sendable_ids
            ]
            if cands:
                rec = cands[0]
                matched_sendable_ids.add(id(rec))
                rec["liste_kaynagi"] = "hajjbot+kullanici"
                user_matched += 1
                user_records_by_snap_idx[idx] = rec
                continue
            if ilgili_uyum(g) and mesaj_ok(g):
                urec = {
                    "id": None,
                    "code": "",
                    "url": "",
                    "name": ad,
                    "lang": snap_lang(g.get("dil")),
                    "region": g.get("bolge") or "",
                    "source": "kullanici",
                    "hint": "",
                    "note": g.get("aciklama") or "",
                    "status": "joined",
                    "found_at": "",
                    "validated_at": g.get("tarama_tarihi") or "",
                    "liste_kaynagi": "kullanici",
                    "_uyum": g.get("uyum") or "",
                    "_desc": g.get("aciklama") or "",
                    "_participants": g.get("katilimci_sayisi"),
                    "_tip": g.get("tip") or "grup",
                }
                unified.append(urec)
                user_records_by_snap_idx[idx] = urec
                user_only_added += 1
            else:
                snap_notes.append(
                    "unifieda alinmadi (ilgisiz veya mesaj atilamaz): " + ad
                )

        unified = by_lang_name(unified)

        # --- kategori listeleri (partition + turkce-toplam) ---
        part_trhac = [r for r in unified if is_tr_hac_eff(r)]
        turkce_list = [r for r in unified if lang_in(r["lang"], {"tr", "az"})]
        part_turkcediger = [
            r
            for r in unified
            if lang_in(r["lang"], {"tr", "az"}) and not is_tr_hac_eff(r)
        ]
        lst_ar = [r for r in unified if lang_in(r["lang"], {"ar"})]
        lst_en = [r for r in unified if lang_in(r["lang"], {"en", "ur", "hi"})]
        lst_idms = [r for r in unified if lang_in(r["lang"], {"id", "ms"})]
        lst_ru = [r for r in unified if lang_in(r["lang"], {"ru"})]
        lst_diger = [
            r
            for r in unified
            if not any(
                lang_in(r["lang"], s)
                for s in (
                    {"tr", "az"},
                    {"ar"},
                    {"en", "ur", "hi"},
                    {"id", "ms"},
                    {"ru"},
                )
            )
        ]
        part_map = {
            "tr-hac-umre": part_trhac,
            "turkce-diger": part_turkcediger,
            "ar": lst_ar,
            "en-ur-hi": lst_en,
            "id-ms": lst_idms,
            "ru": lst_ru,
            "diger": lst_diger,
        }
        PART_ORDER = [
            "tr-hac-umre",
            "turkce-diger",
            "ar",
            "en-ur-hi",
            "id-ms",
            "ru",
            "diger",
        ]

        CAT = {
            "gonderilebilir-tr-hac-umre": part_trhac,
            "gonderilebilir-turkce-toplam": turkce_list,
            "gonderilebilir-ar": lst_ar,
            "gonderilebilir-en": lst_en,
            "gonderilebilir-id-ms": lst_idms,
            "gonderilebilir-ru": lst_ru,
            "gonderilebilir-diger": lst_diger,
        }

        def pool_find(name):
            nn = norm_name(name)
            for r in unified:
                if norm_name(r["name"]) == nn:
                    return r
            for r in all_db:
                if norm_name(r["name"]) == nn:
                    return r
            for g in snap_groups:
                if norm_name(g.get("ad")) == nn:
                    return {
                        "id": None,
                        "code": "",
                        "url": "",
                        "name": (g.get("ad") or "").strip(),
                        "lang": snap_lang(g.get("dil")),
                        "region": g.get("bolge") or "",
                        "source": "kullanici",
                        "hint": "",
                        "note": g.get("aciklama") or "",
                        "status": "joined",
                        "found_at": "",
                        "validated_at": g.get("tarama_tarihi") or "",
                        "liste_kaynagi": "kullanici",
                        "_uyum": g.get("uyum") or "",
                    }
            return {
                "id": None,
                "code": "",
                "url": "",
                "name": (name or "").strip(),
                "lang": "",
                "region": "",
                "source": "kullanici-duzenleme",
                "hint": "",
                "note": "",
                "status": "joined",
                "found_at": "",
                "validated_at": "",
                "liste_kaynagi": "kullanici",
                "_uyum": "",
            }

        def resolve_target(key):
            k = (key or "").strip()
            if k in CAT:
                return ("cat", k)
            if k in WA_TO_CAT:
                v = WA_TO_CAT[k]
                return ("cat", v) if v in CAT else ("wa", k)
            for kk in list(CAT.keys()) + list(WA_TO_CAT.keys()):
                if kk.casefold() == k.casefold():
                    return resolve_target(kk)
            return (None, k)

        def part_list_for(rec):
            return part_map[partition_category(rec)]

        def add_to_cat(cat_ad, rec):
            lst = CAT[cat_ad]
            if any(x is rec for x in lst):
                return
            lst.append(rec)
            if cat_ad == "gonderilebilir-tr-hac-umre":
                if any(x is rec for x in part_turkcediger):
                    part_turkcediger.remove(rec)
                if not any(x is rec for x in part_trhac):
                    part_trhac.append(rec)
            elif cat_ad == "gonderilebilir-turkce-toplam":
                pl = part_list_for(rec)
                if not any(x is rec for x in pl):
                    pl.append(rec)
            # dil kategorileri: CAT listesi == partition listesi (ayni nesne)

        def remove_by_id(lst, rec):
            for i, x in enumerate(lst):
                if x is rec:
                    del lst[i]
                    return True
            return False

        def remove_from_cat(cat_ad, rec):
            remove_by_id(CAT[cat_ad], rec)
            if cat_ad == "gonderilebilir-tr-hac-umre":
                remove_by_id(part_trhac, rec)
                if lang_in(rec["lang"], {"tr", "az"}) and any(
                    x is rec for x in turkce_list
                ):
                    if not any(x is rec for x in part_turkcediger):
                        part_turkcediger.append(rec)
            elif cat_ad == "gonderilebilir-turkce-toplam":
                remove_by_id(part_trhac, rec)
                remove_by_id(part_turkcediger, rec)

        ekle_map, cikar_map = load_edits()
        edit_notes = []
        wa_ekle = {}
        wa_cikar = {}

        for key, names in (ekle_map or {}).items():
            kind, target = resolve_target(key)
            for nm in names or []:
                if kind == "wa":
                    wa_ekle.setdefault(target, []).append(nm)
                elif kind == "cat":
                    rec = pool_find(nm)
                    add_to_cat(target, rec)
                else:
                    edit_notes.append(
                        "ekle bilinmeyen hedef: " + str(key) + " <- " + str(nm)
                    )
        for key, names in (cikar_map or {}).items():
            kind, target = resolve_target(key)
            for nm in names or []:
                if kind == "wa":
                    wa_cikar.setdefault(target, set()).add(norm_name(nm))
                elif kind == "cat":
                    nn = norm_name(nm)
                    recs = [r for r in list(CAT[target]) if norm_name(r["name"]) == nn]
                    if not recs:
                        recs = [r for r in unified if norm_name(r["name"]) == nn]
                    for rec in recs:
                        remove_from_cat(target, rec)
                else:
                    edit_notes.append(
                        "cikar bilinmeyen hedef: " + str(key) + " <- " + str(nm)
                    )

        def score_val(r):
            return r["_score"] if isinstance(r.get("_score"), (int, float)) else -1e9

        # R15 (LISTE+JOIN+TR-HAC uzlasmasi): bekleyen-tr-hac-umre, priority.is_tr_join_candidate uclu sinyali (NFKC + region + note) ile birebir hizali!
        def _is_bek_tr(r):
            if is_tr_join_candidate is not None:
                return bool(is_tr_join_candidate(r))
            return bool(lang_in(r["lang"], {"tr", "az"}) and r["_kw"])

        bek_tr = sorted(
            [r for r in pending if _is_bek_tr(r)],
            key=lambda r: (-score_val(r), (r["name"] or "").lower(), r["code"] or ""),
        )
        bek_tum = sorted(
            pending,
            key=lambda r: (
                -r["_kw"],
                -score_val(r),
                lang_norm(r["lang"]),
                (r["name"] or "").lower(),
                r["code"] or "",
            ),
        )

        def pending_row(r):
            return base_row(
                r, {"oncelik_skoru": r["_score"], "anahtar_var_mi": r["_kw"]}
            )

        # tum: partition listelerinden (duzenlemeler uygulanmis)
        tum_records = []
        seen_ids = set()
        for label in PART_ORDER:
            for r in sorted(
                part_map[label],
                key=lambda x: ((x["name"] or "").lower(), x["code"] or ""),
            ):
                if id(r) in seen_ids:
                    continue
                seen_ids.add(id(r))
                tum_records.append((label, r))
        tum_rows = [base_row(r, {"kategori": label}) for label, r in tum_records]

        def src_counts(rs):
            bot = sum(1 for r in rs if r.get("liste_kaynagi") == "hajjbot")
            kul = sum(
                1 for r in rs if (r.get("liste_kaynagi") or "").startswith("kullanici")
            )
            bir = sum(1 for r in rs if r.get("liste_kaynagi") == "hajjbot+kullanici")
            return bot, kul, bir

        files = [
            (
                "gonderilebilir-tr-hac-umre",
                "gonderilebilir-tr-hac-umre.csv",
                "lang tr/az + gönderilebilir + (bölge Türkiye/Turkiye/TR VEYA adında Türkçe hac/umre anahtarı VEYA kullanıcı snapshotında doğrudan hac-umre)",
                CAT["gonderilebilir-tr-hac-umre"],
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "gonderilebilir-turkce-toplam",
                "gonderilebilir-turkce-toplam.csv",
                "lang tr/az tüm gönderilebilir (tr-hac-umre üst kümesi olabilir)",
                CAT["gonderilebilir-turkce-toplam"],
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "gonderilebilir-ar",
                "gonderilebilir-ar.csv",
                "lang ar gönderilebilir",
                CAT["gonderilebilir-ar"],
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "gonderilebilir-en",
                "gonderilebilir-en.csv",
                "lang en+ur+hi gönderilebilir",
                CAT["gonderilebilir-en"],
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "gonderilebilir-id-ms",
                "gonderilebilir-id-ms.csv",
                "lang id+ms gönderilebilir",
                CAT["gonderilebilir-id-ms"],
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "gonderilebilir-ru",
                "gonderilebilir-ru.csv",
                "lang ru gönderilebilir",
                CAT["gonderilebilir-ru"],
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "gonderilebilir-diger",
                "gonderilebilir-diger.csv",
                "yukarıdaki dil gruplarına girmeyen gönderilebilir (bn/fr/so vb.)",
                CAT["gonderilebilir-diger"],
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "gonderilebilir-tum",
                "gonderilebilir-tum.csv",
                "tüm gönderilebilir (DB+kullanıcı birleşik); kategori kolonu ayrık dil bölmesi",
                [r for _, r in tum_records],
                BASE_COLS + ["kategori", "konu_etiketleri"],
            ),
            (
                "gonderilemez-salt-okunur",
                "gonderilemez-salt-okunur.csv",
                "status=joined_readonly (mesaj gönderilemez)",
                readonly,
                BASE_COLS + ["konu_etiketleri"],
            ),
            (
                "bekleyen-tr-hac-umre",
                "bekleyen-tr-hac-umre.csv",
                "pending_check + lang tr/az + adında hac/umre anahtarı; oncelik_skoru=priority.score_candidate",
                bek_tr,
                BASE_COLS + ["oncelik_skoru", "anahtar_var_mi", "konu_etiketleri"],
            ),
            (
                "bekleyen-tum-kalite",
                "bekleyen-tum-kalite.csv",
                "tüm pending_check; anahtarlı önce, sonra oncelik_skoru desc (anahtarsızlar sonda)",
                bek_tum,
                BASE_COLS + ["oncelik_skoru", "anahtar_var_mi", "konu_etiketleri"],
            ),
        ]

        categories = []
        for ad, dosya, tanim, rs, cols in files:
            if ad == "gonderilebilir-tum":
                out_rows = tum_rows
            elif ad.startswith("bekleyen"):
                out_rows = [pending_row(r) for r in rs]
            else:
                out_rows = [base_row(r) for r in rs]
            write_csv(dosya, out_rows, cols)
            tag_counts = {tag: 0 for tag in TOPIC_TAGS}
            for r in rs:
                for t in topic_tags(r):
                    tag_counts[t] += 1
            bot_n, kul_n, bir_n = src_counts(rs)
            categories.append(
                {
                    "ad": ad,
                    "tanim": tanim,
                    "adet": len(rs),
                    "bot_adet": bot_n,
                    "kullanici_adet": kul_n,
                    "birlesik_adet": bir_n,
                    "dosya": "lists/" + dosya,
                    "konu_etiketleri": tag_counts,
                    "ornekler": [r["name"] for r in rs[:5] if r.get("name")],
                }
            )
            print(
                ad
                + ": "
                + str(len(rs))
                + " (bot:"
                + str(bot_n)
                + " kullanici:"
                + str(kul_n)
                + " birlesik:"
                + str(bir_n)
                + ") -> lists/"
                + dosya
            )

        # --- kullanici-gruplari.csv (tum snapshot gruplari) ---
        kul_rows = []
        for idx, g in enumerate(snap_groups):
            ad = (g.get("ad") or "").strip()
            if not ad:
                continue
            lang = snap_lang(g.get("dil"))
            db_code, db_durum = snap_db_match.get(idx, ("", ""))
            ls = "kullanici"
            rec = user_records_by_snap_idx.get(idx)
            if rec is not None and rec.get("liste_kaynagi") == "hajjbot+kullanici":
                ls = "hajjbot+kullanici"
            kul_rows.append(
                {
                    "ad": ad,
                    "dil": lang,
                    "kategori": dil_kategori_label(lang),
                    "tip": g.get("tip") or "grup",
                    "uyum": g.get("uyum") or "",
                    "mesaj_atilabilir_tahmini": "evet" if mesaj_ok(g) else "hayır",
                    "katilimci_sayisi": g.get("katilimci_sayisi")
                    if g.get("katilimci_sayisi") is not None
                    else "",
                    "aciklama": (g.get("aciklama") or ""),
                    "kaynak": "kullanici",
                    "liste_kaynagi": ls,
                    "db_kod": db_code,
                    "db_durum": db_durum,
                    "tarama_tarihi": g.get("tarama_tarihi") or "",
                }
            )
        kul_cols = [
            "ad",
            "dil",
            "kategori",
            "tip",
            "uyum",
            "mesaj_atilabilir_tahmini",
            "katilimci_sayisi",
            "aciklama",
            "kaynak",
            "liste_kaynagi",
            "db_kod",
            "db_durum",
            "tarama_tarihi",
        ]
        write_csv("kullanici-gruplari.csv", kul_rows, kul_cols)
        uyum_counts = dict(
            Counter((g.get("uyum") or "bilinmiyor") for g in snap_groups)
        )
        categories.append(
            {
                "ad": "kullanici-gruplari",
                "tanim": "snapshotdaki TÜM kullanıcı grupları (ilgili+ilgisiz, uyum kolonuyla); gönderilebilir birleştirmesi ayrıca gonderilebilir-* dosyalarındadır",
                "adet": len(kul_rows),
                "bot_adet": 0,
                "kullanici_adet": len(kul_rows),
                "birlesik_adet": user_matched,
                "dosya": "lists/kullanici-gruplari.csv",
                "konu_etiketleri": {tag: 0 for tag in TOPIC_TAGS},
                "ornekler": [r["ad"] for r in kul_rows[:5] if r.get("ad")],
            }
        )
        print(
            "kullanici-gruplari: "

            + str(len(kul_rows))
            + " -> lists/kullanici-gruplari.csv"
        )
        # --- LINK KAYIT DEFTERI (tum kodlar snapshot) ---
        link_rows = []
        for r in sorted(all_db, key=lambda x: (x["status"], (x["name"] or "").lower(), x["code"] or "")):
            a = att_map.get(r["code"] or "", {})
            link_rows.append({
                "code": r["code"] or "", "name": r["name"] or "", "lang": r["lang"] or "",
                "region": r["region"] or "", "source": r["source"] or "", "status": r["status"] or "",
                "found_at": r["found_at"] or "", "validated_at": r["validated_at"] or "",
                "deneme_sayısı": a.get("n", 0), "son_sonuc": a.get("son", ""),
            })
        write_csv("link-kayit-defteri.csv", link_rows,
                  ["code", "name", "lang", "region", "source", "status", "found_at", "validated_at", "deneme_sayısı", "son_sonuc"])
        categories.append({
            "ad": "link-kayit-defteri",
            "tanim": "tum DB kodlari snapshot (code,name,lang,region,source,status,found_at,validated_at,deneme_sayısı,son_sonuc); deneme_sayısı/son_sonuc attempts tablosundan",
            "adet": len(link_rows), "bot_adet": len(link_rows), "kullanici_adet": 0, "birlesik_adet": 0,
            "dosya": "lists/link-kayit-defteri.csv",
            "konu_etiketleri": {tag: 0 for tag in TOPIC_TAGS},
            "ornekler": [r["name"] for r in link_rows[:5] if r.get("name")],
        })
        print("link-kayit-defteri: " + str(len(link_rows)) + " -> lists/link-kayit-defteri.csv")

        # --- WhatsApp Listeleri tanımları ---
        def names_of(rs):
            return [r["name"] for r in rs if r.get("name")]

        def apply_wa_edits(liste_ad, names):
            out = []
            seen = set()
            for n in names:
                if norm_name(n) in (wa_cikar.get(liste_ad) or set()):
                    continue
                if norm_name(n) in seen:
                    continue
                seen.add(norm_name(n))
                out.append(n)
            for n in wa_ekle.get(liste_ad) or []:
                if norm_name(n) not in seen and norm_name(n) not in (
                    wa_cikar.get(liste_ad) or set()
                ):
                    seen.add(norm_name(n))
                    out.append(n)
            return out

        trhac_ids = {id(r) for r in CAT["gonderilebilir-tr-hac-umre"]}
        turkce_islami_names = [
            r["name"]
            for r in CAT["gonderilebilir-turkce-toplam"]
            if id(r) not in trhac_ids and r.get("name")
        ]
        ic_pool = []
        for g in snap_groups:
            if g.get("ad"):
                ic_pool.append(g.get("ad").strip())
        for r in all_db:
            if r.get("name"):
                ic_pool.append(r["name"].strip())
        ic_names = []
        for pref in IC_KANAL_PREFIXES:
            pn = norm_name(pref)
            for cand in ic_pool:
                cn = norm_name(cand)
                if (
                    cn == pn
                    or cn.startswith(pn + " ")
                    or cn.startswith(pn + "|")
                    or cn.startswith(pn + "·")
                ):
                    if cand not in ic_names:
                        ic_names.append(cand)
                    break

        wa_members = {
            "TR Hac-Umre": names_of(CAT["gonderilebilir-tr-hac-umre"]),
            "Türkçe İslami": turkce_islami_names,
            "Arapça Hac-Umre": names_of(CAT["gonderilebilir-ar"]),
            "EN UR HI Hac": names_of(CAT["gonderilebilir-en"]),
            "ID MS Hac-Umre": names_of(CAT["gonderilebilir-id-ms"]),
            "RU BDT Hac-Umre": names_of(CAT["gonderilebilir-ru"]),
            "HajjBot Kanalları": ic_names,
            "Diğer Hac-Umre": names_of(CAT["gonderilebilir-diger"]),
        }
        wa_listeler = []
        for ad, dosya, renk, ikon in WA_LIST_DEFS:
            members = apply_wa_edits(ad, wa_members.get(ad, []))
            wa_listeler.append(
                {
                    "ad": ad,
                    "renk": renk,
                "ikon": WA_CREATION_STATUS.get(ad, {}).get("ikon_gercek", ikon),
                    "ikon_not": "hedef ikon; WhatsApp oluşturma ekranındaki paletten karşılığı seçilecek",
                    "kaynak_kategori_dosyasi": ("lists/" + dosya)
                    if not dosya.startswith("ic-")
                    else dosya,
                "uye_sayisi": (int(WA_CREATION_STATUS.get(ad, {}).get("eklenen")) if WA_CREATION_STATUS.get(ad, {}).get("olusturuldu") and WA_CREATION_STATUS.get(ad, {}).get("eklenen") is not None else len(members)),
                "hedef_sayi": len(members),
                    "uye_grup_adlari": members,
                "olusturuldu": bool(WA_CREATION_STATUS.get(ad, {}).get("olusturuldu")),
                "eklenemeyen_adlar": WA_CREATION_STATUS.get(ad, {}).get("eksik_adlar", []),
                "durum": ("Oluşturuldu (" + str(WA_CREATION_STATUS.get(ad, {}).get("eklenen", len(members))) + "/" + str(len(members)) + " üye)") if WA_CREATION_STATUS.get(ad, {}).get("olusturuldu") else "Oluşturulmadı",
                    "not": "Henüz üye olunmayan (pending) gruplar WhatsApp'ta sohbet değildir, listeye eklenemez.",
                }
            )
        wa_meta = {
            "aciklama": "WhatsApp Lists (Liste) özellik tanimlari. scripts/lists.py her uretimde yazar; kullanici-duzenlemeleri.json ile uyeler degistirilebilir.",
            "listeler": wa_listeler,
        }
        (OUT / "whatsapp-listeleri-tanimlari.json").write_text(
            json.dumps(wa_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        wa_md = [
            "# WhatsApp İçi Listeler (Tanımlar)",
            "",
            "Kaynak: `scripts/lists.py` her çalıştırmada üretir. Üye adları `lists/whatsapp-listeleri-tanimlari.json` dosyasında tam liste hâlinde.",
            "",
            "**Durum:** Listelerin oluşturma durumu tablodadır (olusturuldu/eklenen sayıları WhatsApp gerçeğidir). Henüz üye olunmayan (pending) gruplar WhatsApp'ta sohbet değildir, hiçbir WA listesine eklenemez.",
            "",
            "| Liste | Renk (hedef) | İkon (hedef) | Hedef üye | Kaynak dosya | Durum |",
            "|---|---|---|---|---|---|",
        ]
        for w in wa_listeler:
            wa_md.append(
                "| "
                + w["ad"]
                + " | "
                + w["renk"]
                + " | "
                + w["ikon"]
                + " | "
                + str(w["uye_sayisi"])
                + " | "
                + w["kaynak_kategori_dosyasi"]
                + " | " + w["durum"] + " |"
            )
        wa_md += [
            "",
            "## Telefonda (WhatsApp uygulaması) ekleme/çıkarma — adım adım",
            "",
            "1. WhatsApp'ı açın, sohbet listesindeki filtre çubuğunda (All / Unread / Favourites / Groups) sağdaki **+ (Yeni liste)** düğmesine dokunun.",
            "2. Liste adı yazın (tablodaki kısa ad), renk ve ikonu paletten seçin (renk için tablodaki hedef renge en yakın ton).",
            "3. Sohbet seçici açılır; her grup için arama kutusuna **tam grup adını** yazın, önerilenler içinden kesin eşleşeni işaretleyin. Bulamadığınız grubu listede kaydırarak bulun.",
            "4. Bitti/Create'e dokunun. Liste filtre çubuğunda görünür.",
            "5. Sonra ekleme: listeyi açın → üstteki liste adı/menü → **Listeyi düzenle (Edit list)** → sohbet ekle/çıkar → Kaydet.",
            "6. Silme: Sohbet listesinde liste adına uzun basın (veya menüden) → Listeyi sil.",
            "",
            "## WhatsApp Web'de ekleme/çıkarma — adım adım",
            "",
            "1. web.whatsapp.com'da sol sohbet listesi filtre çubuğundaki **New list (+)** düğmesine tıklayın.",
            "2. Liste adı + renk/ikon paletinden seçim yapın, sohbetleri arayıp kesin ad eşleşmesiyle işaretleyin, oluşturun.",
            "3. Sonra ekleme/çıkarma: listenin menüsünden (liste adı yanındaki ⋮) **Edit list** → sohbet seçici → Kaydet.",
            "",
            "## Kalıcı düzenleme (bu repoda) — kullanici-duzenlemeleri.json",
            "",
            "`lists/kullanici-duzenlemeleri.json` dosyasını düzenleyin (şablon script tarafından korunarak bırakılır; yoksa yeniden oluşturur):",
            "",
            '- `ekle`: {"<kategori adı veya WhatsApp liste adı>": ["Grup Adı"]} — grup ilgili kategoriye (CSV ve WA tanımına) eklenir.',
            '- `cikar`: {"<kategori adı veya WhatsApp liste adı>": ["Grup Adı"]} — grup ilgili kategoriden (CSV ve WA tanımından) çıkarılır. `gonderilebilir-tr-hac-umre`\'den çıkarmak grubu Türkçe toplamda bırakır; `gonderilebilir-turkce-toplam`\'dan çıkarmak her iki Türkçe dosyasından da çıkarır.',
            "- Sonra `python scripts\\lists.py` çalıştırın; CSV'ler, kategoriler ve bu WA tanımları güncellenir. WhatsApp içindeki liste ile fark varsa, bir sonraki LİSTE turunda WA listesi bu tanımlara göre hizalanır.",
            "",
            "Not: Renk/ikon adları bu dosyada HEDEF olarak kayıtlıdır; WhatsApp paletinde birebir aynı ton/ikon olmayabilir — oluşturma anında paletten birbirinden farklı en yakın karşılık seçilir ve buraya işlenir.",
            "",
        ]
        (OUT / "whatsapp-listeleri.md").write_text("\n".join(wa_md), encoding="utf-8")
        print("whatsapp-listeleri tanimlari yazildi (olusturulan: " + str(sum(1 for w in wa_listeler if w["olusturuldu"])) + "/" + str(len(wa_listeler)) + ")")

        # --- Round 4 E2/E3: Konu-agnostik kategori listeleri (data/topics.json uzerinden) ---
        topic_summaries = []
        if topics_mod is not None:
            try:
                all_topics = topics_mod.list_topics(only_enabled=True)
                if cli_args.topic:
                    ts = topics_mod.normalize_slug(cli_args.topic)
                    all_topics = [t for t in all_topics if t["slug"] == ts] or all_topics
                pool_for_topics = list(unified) + list(pending)
                topic_cols = BASE_COLS + ["konu", "konu_skoru", "uye_sayisi", "aktiflik_skoru", "bonus_sinyaller"]
                for tp in all_topics:
                    slug = tp["slug"]
                    matched_rows = []
                    for r in pool_for_topics:
                        rel = topics_mod.score_topic_relevance(r, topic_slug=slug)
                        if rel["passed"] or (r.get("topic") == slug and slug != "hac-umre"):
                            matched_rows.append((rel, r))
                    matched_rows.sort(
                        key=lambda pair: (
                            0 if pair[1]["status"] in ("joined", "joined_community") else 1,
                            -float(pair[0].get("score_delta") or 0.0),
                            (pair[1]["name"] or "").lower(),
                        )
                    )
                    out_t_rows = [
                        base_row(
                            r,
                            {
                                "konu": slug,
                                "konu_skoru": rel["score_delta"],
                                "uye_sayisi": r.get("member_count") if r.get("member_count") is not None else "",
                                "aktiflik_skoru": rel.get("activity_bonus", 0.0),
                                "bonus_sinyaller": ";".join(b["name"] for b in (rel.get("bonus_signals") or [])),
                            },
                        )
                        for rel, r in matched_rows
                    ]
                    t_file = f"konu-{slug}.csv"
                    write_csv(t_file, out_t_rows, topic_cols)
                    send_cnt = sum(1 for _, r in matched_rows if r["status"] in ("joined", "joined_community"))
                    pend_cnt = sum(1 for _, r in matched_rows if r["status"] == "pending_check")
                    topic_summaries.append(
                        {
                            "slug": slug,
                            "title": tp.get("title") or slug,
                            "dosya": "lists/" + t_file,
                            "toplam": len(out_t_rows),
                            "gonderilebilir": send_cnt,
                            "bekleyen": pend_cnt,
                            "wa_list": tp.get("wa_list") or {},
                        }
                    )
                    print(f"konu-{slug}: toplam={len(out_t_rows)} (gonderilebilir={send_cnt}, bekleyen={pend_cnt}) -> lists/{t_file}")
            except Exception as e:
                print("UYARI konu listeleri uretilemedi: " + str(e))

        expected_db = status_counts.get("joined", 0) + status_counts.get(
            "joined_community", 0
        )
        pre_edit_total = len(sendable_db) + user_only_added
        partition_total = sum(len(part_map[x]) for x in PART_ORDER)
        checks = {
            "db_gonderilebilir": len(sendable_db),
            "joined": status_counts.get("joined", 0),
            "joined_community": status_counts.get("joined_community", 0),
            "db_eslesiyor": len(sendable_db) == expected_db,
            "snapshot_var": snap_meta is not None,
            "snapshot_grup_sayisi": len(snap_groups),
            "kullanici_eslesen_birlesik": user_matched,
            "kullanici_yeni_eklenen_ilgili": user_only_added,
            "birlesik_toplam_duzenleme_oncesi": pre_edit_total,
            "birlesik_formul": "DB gonderilebilir + kullanici yeni eklenen ilgili",
            "formul_eslesiyor": pre_edit_total == len(sendable_db) + user_only_added,
            "ayrik_bolme_toplami_son": partition_total,
            "tum_satir_son": len(tum_rows),
            "bolme_tum_eslesiyor": partition_total == len(tum_rows),
            "requested_bilgi": status_counts.get("requested", 0),
            "joined_readonly": status_counts.get("joined_readonly", 0),
            "pending_check": status_counts.get("pending_check", 0),
            "snapshot_notlari": snap_notes,
            "duzenleme_notlari": edit_notes,
        }
        generated_at = (
            datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        )
        meta = {
            "generated_at": generated_at,
            "db": "data/hajjbot.sqlite3",
            "db_status_counts": status_counts,
            "checks": checks,
            "priority_kullanildi": bool(score_candidate),
            "definitions": {
                "gonderilebilir": "status IN ('joined','joined_community') + snapshotta ilgili kullanici gruplari",
                "gonderilemez": "joined_readonly ayri dosyada; requested uye degildir, mesaj atilamaz",
                "tr_hac_umre_gonderilebilir": "lang tr/az AND (turkiye bolge OR Turkce hac/umre anahtari OR kullanici uyum=dogrudan-hac-umre)",
                "kullanici_birlestirme": "snapshot grubu DB gonderilebilir adiyla eslesirse tek satir liste_kaynagi=hajjbot+kullanici; eslesmez ve ilgili+mesaj atilabilir ise kaynak=kullanici satiri eklenir; ilgisiz/sadece-duyuru gruplar yalniz kullanici-gruplari.csv'de",
                "konu_etiketleri": {k: v.pattern for k, v in TOPIC_TAGS.items()},
            },
            "categories": categories,
            "konu_listeleri": topic_summaries,
            "whatsapp_listeleri": wa_listeler,
        }
        (OUT / "kategoriler.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        md = [
            "# HajjBot Kategori / Hedef Listeleri",
            "",
            "Üretim: "
            + generated_at
            + " · DB: data/hajjbot.sqlite3 (salt-okunur) · Script: scripts/lists.py",
            "",
            "## DB durum sayımları",
            "",
        ]
        for st, n in sorted(status_counts.items(), key=lambda x: -x[1]):
            md.append("- " + st + ": " + str(n))
        md += [
            "",
            "**Doğrulama:** DB gönderilebilir "
            + str(checks["db_gonderilebilir"])
            + " = joined ("
            + str(checks["joined"])
            + ") + "
            "joined_community ("
            + str(checks["joined_community"])
            + ") → "
            + ("EŞLEŞİYOR" if checks["db_eslesiyor"] else "UYUŞMUYOR")
            + "; "
            "birleşik (düzenleme öncesi) "
            + str(pre_edit_total)
            + " = DB + kullanıcıdan yeni eklenen ilgili "
            + str(user_only_added)
            + " → "
            + ("EŞLEŞİYOR" if checks["formul_eslesiyor"] else "UYUŞMUYOR")
            + "; "
            "kullanıcı ile birleşen (çakışma) "
            + str(user_matched)
            + "; snapshot var mı: "
            + (
                "evet (" + str(len(snap_groups)) + " grup)"
                if checks["snapshot_var"]
                else "hayır (WA QR beklemesi — tarama durdu)"
            )
            + ".",
            "",
            "Tanım: gönderilebilir = joined+joined_community (+ snapshotta ilgili kullanıcı grupları; kaynak kolonu `liste_kaynagi`: hajjbot / kullanici / hajjbot+kullanici). "
            "tr-hac-umre = lang tr/az + (bölge Türkiye/Turkiye/TR VEYA adında Türkçe hac/umre anahtarı VEYA kullanıcıda doğrudan hac-umre uyumu). "
            "joined_readonly ayrı dosyada; requested üye değildir, mesaj atılamaz.",
            "Link kayıt defteri: lists/link-kayit-defteri.csv (toplam " + str(len(all_db)) + " kod; deneme sayıları attempts tablosundan; asıl kaynak DB).",
            "",
            "## Kategoriler",
            "",
            "| Kategori | Adet | Bot | Kullanıcı | Birleşik | Dosya | Tanım |",
            "|---|---|---|---|---|---|---|",
        ]
        for c in categories:
            md.append(
                "| "
                + c["ad"]
                + " | "
                + str(c["adet"])
                + " | "
                + str(c["bot_adet"])
                + " | "
                + str(c["kullanici_adet"])
                + " | "
                + str(c["birlesik_adet"])
                + " | "
                + c["dosya"]
                + " | "
                + c["tanim"]
                + " |"
            )
        if topic_summaries:
            md += [
                "",
                "## Konu-Agnostik Listeler (v2.16)",
                "",
                "| Konu | Başlık | Toplam | Gönderilebilir | Bekleyen | Dosya |",
                "|---|---|---:|---:|---:|---|",
            ]
            for ts in topic_summaries:
                md.append(
                    "| "
                    + ts["slug"]
                    + " | "
                    + ts["title"]
                    + " | "
                    + str(ts["toplam"])
                    + " | "
                    + str(ts["gonderilebilir"])
                    + " | "
                    + str(ts["bekleyen"])
                    + " | "
                    + ts["dosya"]
                    + " |"
                )
        md += ["", "## WhatsApp içi listeler", "",
               "Tanımlar: lists/whatsapp-listeleri-tanimlari.json · İnsan okunur: lists/whatsapp-listeleri.md", ""]
        for w in wa_listeler:
            md.append("- " + w["ad"] + " (" + w["renk"] + ", ikon " + w["ikon"] + "): " +
                      ("oluşturuldu, " + str(w["uye_sayisi"]) + "/" + str(w.get("hedef_sayi", w["uye_sayisi"])) + " üye" if w["olusturuldu"] else "oluşturulmadı"))
        md.append("")
        if snap_notes:
            md += ["## Snapshot notları", ""]
            for n in snap_notes[:20]:
                md.append("- " + n)
            md.append("")
        md += ["## Örnekler (her kategoriden ilk 3-5)", ""]
        for c in categories:
            md.append("### " + c["ad"] + " (" + str(c["adet"]) + ") — " + c["dosya"])
            md.append("")
            tags = ", ".join(
                k + ":" + str(v) for k, v in c["konu_etiketleri"].items() if v
            )
            md.append("Konu etiketleri: " + (tags or "yok"))
            md.append("")
            if c["ornekler"]:
                for ex in c["ornekler"]:
                    md.append("- " + ex)
            else:
                md.append("- (kayıt yok)")
            md.append("")
        (OUT / "kategoriler.md").write_text("\n".join(md), encoding="utf-8")

        print(
            "DB gönderilebilir: "
            + str(len(sendable_db))
            + " (joined+joined_community="
            + str(expected_db)
            + ") "
            + ("EŞLEŞİYOR" if checks["db_eslesiyor"] else "UYUŞMUYOR")
        )
        print(
            "birleşik (düzenleme öncesi): "
            + str(pre_edit_total)
            + " = DB + kullanıcı yeni ilgili "
            + str(user_only_added)
            + " ; birleşen çakışma: "
            + str(user_matched)
            + " ; snapshot: "
            + str(checks["snapshot_var"])
        )
        print(
            "bekleyen-tr-hac-umre: "
            + str(len(bek_tr))
            + " (priority kullanıldı: "
            + str(bool(score_candidate))
            + ")"
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
