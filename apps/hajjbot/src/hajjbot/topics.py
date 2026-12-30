# -*- coding: utf-8 -*-
"""Konu-agnostik grup kesfi kayit defteri, skorlama ve paket ureticisi (Round 4 E1/E2/E3, v2.16).

Tasarim ilkeleri:
- Yeni konu eklemek KOD DEGISIKLIGI degil, data/topics.json uzerinde kayit girisidir (wa.ps1 topics add).
- Varsayilan aktif konu 'hac-umre'dir -> tum mevcut 1800+ grup, 17 paket ve 59 test %100 geriye uyumludur.
- Konu konu, tek tek ilerleme: state['active_topic'] ile aktif kesif/katilim konusu degistirilir.
- Hazir konular:
    1) hac-umre      : Hac & Umre (cok dilli, mevcut 17 paket)
    2) turkiye-genel : Turkiye geneli sehir/topluluk/yardimlasma/etkinlik gruplari
    3) butce         : Butce, indirim, firsat, aktuel, kupon, ikinci el (fiyat/indirim bonus sinyalleri!)
    4) emlak         : Emlak, kiralik/satilik, konut, arsa, ev arkadasi, yatirim
- E3 Grup aktiflik/boyut sinyalleri: WA ici taramadan gelen member_count + last_message_at skora katilir.
"""

import json
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

from . import config, db

ACTIVE_TOPIC_KEY = "active_topic"
DEFAULT_TOPIC = "hac-umre"

# Global spam/dolandiricilik kara listesi (her konuda engellenir; konu ozelinde 'allow_terms' ile istisna acilabilir)
GLOBAL_SPAM_RE = re.compile(
    r"(?:webinar|zoom\s*(?:class|link|meeting)|forex|crypto|bitcoin|btc\b|usdt|trading\s*signal|"
    r"signals?\s*group|betting|casino|gambling|loan\s*offer|movie\s*download|cricket\s*live|"
    r"pubg|freefire|dating|onlyfans|airdrop|mlm|pyramid|earn\s*money\s*online|bahis|kumar|iddaa)",
    re.IGNORECASE,
)

BUILTIN_TOPICS = {
    "hac-umre": {
        "slug": "hac-umre",
        "title": "Hac & Umre Grupları",
        "description": "Çok dilli Hac, Umre, Mekke, Medine, kafile ve rehberlik WhatsApp grupları",
        "enabled": True,
        "priority": 100,
        "languages": ["tr", "ar", "en", "id", "ur", "fr", "ru", "bn", "hi", "ms"],
        "regions": ["Türkiye", "Suudi Arabistan", "Global"],
        "positive_pattern": (
            r"(?:hac|hacc|hacı|umre|umrah|hajj|haj|mekke|medine|makkah|madinah|mecca|medina|"
            r"kutsal\s*toprak|kafile|tavaf|haremeyn|haramain|haramayn|ihram|kabe|kaaba|ravza|"
            r"umroh|haji|manasik|ziarah|mutawif|muthawif|omra|omrah|pelerinage|хадж|умра|"
            r"حج|عمرة|عمره|مكة|مكه|المدينة|المدينه|الحرمين|مناسك|طواف|زيارة|اعتمار)"
        ),
        "bonus_signals": [
            {"name": "tr_hac_umre", "pattern": r"(?:umre\s*kafilesi|hac\s*kafilesi|bireysel\s*umre|diyanet)", "weight": 10.0},
            {"name": "fresh_season", "pattern": r"(?:2026|2027|1447|1448|ramazan|şevval)", "weight": 6.0},
        ],
        "exclude_pattern": r"(?:dropship|reseller|discount\s*deals?|online\s*shopping|job\s*alert|internship|marketing\s*agency)",
        "search_terms": [
            "umre grubu whatsapp",
            "hac 2027 whatsapp grubu",
            "bireysel umre yardımlaşma",
            "mekke medine rehber grubu",
        ],
        "sites": ["instagram.com", "facebook.com", "youtube.com", "tiktok.com", "t.me"],
        "wa_list": {"name": "TR Hac-Umre", "color": "yeşil", "icon": "🕌"},
    },
    "turkiye-genel": {
        "slug": "turkiye-genel",
        "title": "Türkiye Geneli Topluluklar",
        "description": "Türkiye şehir/ilçe dayanışma, etkinlik, kültür, kampüs, seyahat ve genel sohbet grupları",
        "enabled": True,
        "priority": 80,
        "languages": ["tr"],
        "regions": ["Türkiye", "İstanbul", "Ankara", "İzmir", "Bursa", "Antalya"],
        "positive_pattern": (
            r"(?:türkiye|turkiye|istanbul|ankara|izmir|bursa|antalya|adana|konya|gaziantep|kayseri|"
            r"trabzon|samsun|eskişehir|mersin|kocaeli|sakarya|diyarbakır|şanlıurfa|belediye|mahalle|"
            r"şehir|ilçe|dayanışma|yardımlaşma|etkinlik|duyuru|topluluk|sohbet\s*grubu|kampüs|üniversite|"
            r"gezgin|seyahat\s*tr|komşu|hemşehri)"
        ),
        "bonus_signals": [
            {"name": "tr_city_community", "pattern": r"(?:yardımlaşma|dayanışma|etkinlik|duyuru|mahalle|hemşehri)", "weight": 8.0},
            {"name": "major_city", "pattern": r"(?:istanbul|ankara|izmir|bursa|antalya|konya)", "weight": 5.0},
        ],
        "exclude_pattern": r"(?:escort|sex|porno|18\+|bahis|iddaa|kumar|kripto\s*sinyal)",
        "search_terms": [
            "istanbul yardımlaşma whatsapp grubu",
            "ankara etkinlik duyuru whatsapp grubu",
            "türkiye sohbet topluluk whatsapp linki",
            "izmir dayanışma whatsapp grubu",
            "üniversite kampüs whatsapp grubu türkiye",
            "türkiye seyahat gezgin whatsapp grubu",
        ],
        "sites": ["facebook.com", "instagram.com", "x.com", "t.me", "youtube.com", "reddit.com"],
        "wa_list": {"name": "Türkiye Geneli", "color": "kırmızı", "icon": "🇹🇷"},
    },
    "butce": {
        "slug": "butce",
        "title": "Bütçe, İndirim, Fırsat & İkinci El",
        "description": "Ucuzluk, indirim, kampanya, aktüel market, kupon, fırsat, spot ve ikinci el grupları",
        "enabled": True,
        "priority": 90,
        "languages": ["tr"],
        "regions": ["Türkiye"],
        "positive_pattern": (
            r"(?:bütçe|butce|indirim|indirimli|fırsat|firsat|kampanya|ucuz|ucuzluk|aktüel|aktuel|"
            r"bim\b|a101|şok\s*market|migros\s*indirim|kupon|kod\s*paylaşım|sıcak\s*fırsat|sicak\s*firsat|"
            r"ikinci\s*el|2\.\s*el|letgo|dolap|gardrops|spot\s*eşya|outlet|toptan|ucuz\s*alışveriş|"
            r"tasarruf|ekonomi|fiyat\s*alarm|fiyat\s*takip|bedava|ücretsiz\s*ürün|promosyon|kelepır|kelepir)"
        ),
        "bonus_signals": [
            {"name": "price_discount_marker", "pattern": r"(?:%\s*\d{1,2}|\b\d+\s*(?:tl|₺)|sıcak\s*fırsat|kelepir|şok\s*fiyat|dip\s*fiyat)", "weight": 12.0},
            {"name": "secondhand_budget", "pattern": r"(?:ikinci\s*el|2\.\s*el|spot|outlet|toptan|tasarruf|bütçe)", "weight": 8.0},
            {"name": "retail_deals", "pattern": r"(?:aktüel|kupon|kampanya|bim|a101|migros|amazon\s*fırsat|trendyol\s*indirim)", "weight": 7.0},
        ],
        "exclude_pattern": r"(?:kripto\s*sinyal|forex|bahis|kumar|iddaa|ponzi|saadet\s*zinciri)",
        "search_terms": [
            "indirim fırsat whatsapp grubu",
            "sıcak fırsatlar kupon whatsapp grubu",
            "aktüel ürünler bim a101 whatsapp grubu",
            "ikinci el eşya alım satım whatsapp grubu",
            "ucuz alışveriş kampanya whatsapp linki",
            "spot outlet toptan ucuzluk whatsapp grubu",
            "tasarruf bütçe indirim takip whatsapp",
        ],
        "sites": ["instagram.com", "facebook.com", "t.me", "tiktok.com", "x.com", "youtube.com"],
        "wa_list": {"name": "Bütçe & Fırsat", "color": "turuncu", "icon": "💰"},
    },
    "emlak": {
        "slug": "emlak",
        "title": "Emlak, Kiralık/Satılık & Yatırım",
        "description": "Sahibinden kiralık/satılık daire, arsa, konut, ev arkadaşı, gayrimenkul ve emlak yatırım grupları",
        "enabled": True,
        "priority": 85,
        "languages": ["tr"],
        "regions": ["Türkiye"],
        "positive_pattern": (
            r"(?:emlak|gayrimenkul|kiralık|kiralik|satılık|satilik|daire|konut|arsa|tarla|villa|"
            r"dükkan|dukkan|ofis\s*kiralık|ev\s*arkadaşı|ev\s*arkadasi|sahibinden|tapu|kat\s*karşılığı|"
            r"kentsel\s*dönüşüm|kira\s*ilan|emlakçı|emlakci|portföy|portfoy|inşaat\s*proje|yatırımlık\s*arsa)"
        ),
        "bonus_signals": [
            {"name": "owner_direct", "pattern": r"(?:sahibinden|komisyonsuz|acil\s*satılık|acil\s*kiralık|kelepir\s*arsa)", "weight": 11.0},
            {"name": "housing_specs", "pattern": r"(?:1\+1|2\+1|3\+1|4\+1|m2|metrekare|dönüm|imarlı|müstakil)", "weight": 7.0},
        ],
        "exclude_pattern": r"(?:forex|kripto|bahis|kumar|escort)",
        "search_terms": [
            "sahibinden kiralık daire whatsapp grubu",
            "emlak satılık arsa yatırım whatsapp grubu",
            "istanbul kiralık ev arkadaşı whatsapp grubu",
            "emlakçılar portföy paylaşım whatsapp grubu",
            "ankara izmir emlak ilanları whatsapp grubu",
            "kelepir arsa tarla satılık whatsapp linki",
        ],
        "sites": ["facebook.com", "instagram.com", "x.com", "t.me", "youtube.com"],
        "wa_list": {"name": "Emlak & Konut", "color": "mavi", "icon": "🏠"},
    },
}


def _topics_path():
    return config.ROOT / "data" / "topics.json"


def normalize_slug(slug):
    s = str(slug or "").strip().lower()
    s = (
        s.replace("ı", "i")
        .replace("ğ", "g")
        .replace("ü", "u")
        .replace("ş", "s")
        .replace("ö", "o")
        .replace("ç", "c")
    )
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if not s:
        raise ValueError("Konu slug bos olamaz")
    return s


def load_registry(auto_seed=True):
    """data/topics.json kayit defterini yukler; yoksa yerlesik 4 konuyla atomik olusturur."""
    p = _topics_path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("topics"), dict):
                # Eksik yerlesik konulari bozmadan ekle
                changed = False
                for k, v in BUILTIN_TOPICS.items():
                    if k not in data["topics"]:
                        data["topics"][k] = dict(v)
                        changed = True
                if changed and auto_seed:
                    data["updated_at"] = config.now_iso()
                    db.write_json_atomic(p, data)
                return data
        except Exception:
            pass
    seeded = {
        "version": 1,
        "default_topic": DEFAULT_TOPIC,
        "updated_at": config.now_iso(),
        "topics": {k: dict(v) for k, v in BUILTIN_TOPICS.items()},
    }
    if auto_seed:
        db.write_json_atomic(p, seeded)
    return seeded


def list_topics(only_enabled=False):
    reg = load_registry(auto_seed=True)
    items = list((reg.get("topics") or {}).values())
    if only_enabled:
        items = [t for t in items if t.get("enabled", True)]
    items.sort(key=lambda x: (-int(x.get("priority", 50)), str(x.get("slug") or "")))
    return items


def get_topic(slug):
    reg = load_registry(auto_seed=True)
    sk = normalize_slug(slug)
    return (reg.get("topics") or {}).get(sk)


def get_active_topic(conn=None):
    """Aktif kesif/katilim konusunu dondurur (varsayilan 'hac-umre')."""
    slug = DEFAULT_TOPIC
    if conn is not None:
        try:
            v = db.get_state(conn, ACTIVE_TOPIC_KEY, None)
            if v and get_topic(v):
                slug = normalize_slug(v)
        except Exception:
            pass
    return get_topic(slug) or dict(BUILTIN_TOPICS[DEFAULT_TOPIC])


def set_active_topic(conn, slug):
    """Aktif konuyu degistirir (konu konu, tek tek ilerleme modeli)."""
    t = get_topic(slug)
    if not t:
        raise ValueError(f"Kayitli konu bulunamadi: {slug!r}. Once 'topics add' ile kaydedin.")
    if not t.get("enabled", True):
        raise ValueError(f"Konu devre disi: {t['slug']!r}")
    db.set_state(conn, ACTIVE_TOPIC_KEY, t["slug"])
    conn.commit()
    return {"ok": True, "active_topic": t["slug"], "topic": t}


def register_topic(spec):
    """KOD DEGISIKLIGI OLMADAN yeni konu kaydeder veya gunceller (data/topics.json)."""
    if not isinstance(spec, dict):
        raise ValueError("Konu tanimi dict olmalidir")
    slug = normalize_slug(spec.get("slug") or spec.get("title") or "")
    title = str(spec.get("title") or slug).strip()
    pos_pat = str(spec.get("positive_pattern") or "").strip()
    terms = [str(x).strip() for x in (spec.get("search_terms") or spec.get("terms") or []) if str(x).strip()]
    pos_kw_list = [str(x).strip() for x in (spec.get("positive_keywords") or []) if str(x).strip()]
    if not pos_pat and pos_kw_list:
        pos_pat = "(?:" + "|".join(re.escape(k) for k in pos_kw_list) + ")"
    if not pos_pat:
        raise ValueError("positive_pattern veya positive_keywords en az 1 anahtar icermelidir")
    # Regex gecerliligini kayittan once dogrula
    re.compile(pos_pat, re.IGNORECASE)
    exc_pat = str(spec.get("exclude_pattern") or "").strip()
    if exc_pat:
        re.compile(exc_pat, re.IGNORECASE)

    bonus_signals = []
    for bs in spec.get("bonus_signals") or []:
        if not isinstance(bs, dict) or not bs.get("pattern"):
            continue
        re.compile(str(bs["pattern"]), re.IGNORECASE)
        bonus_signals.append(
            {
                "name": str(bs.get("name") or "signal")[:40],
                "pattern": str(bs["pattern"]),
                "weight": float(bs.get("weight", 5.0)),
            }
        )

    entry = {
        "slug": slug,
        "title": title,
        "description": str(spec.get("description") or "").strip(),
        "enabled": bool(spec.get("enabled", True)),
        "priority": int(spec.get("priority", 70)),
        "languages": [str(x).strip().lower() for x in (spec.get("languages") or ["tr"]) if str(x).strip()],
        "regions": [str(x).strip() for x in (spec.get("regions") or ["Türkiye"]) if str(x).strip()],
        "positive_pattern": pos_pat,
        "bonus_signals": bonus_signals,
        "exclude_pattern": exc_pat,
        "search_terms": terms or [f"{title} whatsapp grubu"],
        "sites": [str(x).strip() for x in (spec.get("sites") or ["facebook.com", "instagram.com", "t.me", "x.com", "youtube.com"]) if str(x).strip()],
        "wa_list": spec.get("wa_list") or {"name": title[:28], "color": "gri", "icon": "📌"},
        "updated_at": config.now_iso(),
    }
    reg = load_registry(auto_seed=True)
    reg.setdefault("topics", {})[slug] = entry
    reg["updated_at"] = config.now_iso()
    db.write_json_atomic(_topics_path(), reg)
    return {"ok": True, "slug": slug, "topic": entry, "total_topics": len(reg["topics"])}


def compute_activity_score(member_count=None, last_message_at=None, messages_per_day=None, now=None):
    """E3 + Round 10 Y4: WA ici taramadan gelen uye sayisi, son mesaj tazeligi ve mesaj frekansini kalite skoruna cevirir."""
    now = now or config.now()
    bonus = 0.0
    signals = []
    if member_count is not None:
        try:
            mc = int(member_count)
            if mc >= 500:
                bonus += 12.0
                signals.append(f"size_large:{mc}")
            elif mc >= 50:
                bonus += 8.0
                signals.append(f"size_healthy:{mc}")
            elif mc >= 15:
                bonus += 3.0
                signals.append(f"size_medium:{mc}")
            elif mc >= 0:
                bonus -= 5.0
                signals.append(f"size_tiny:{mc}")
        except Exception:
            pass
    if last_message_at:
        dt = config.parse_iso(str(last_message_at))
        if dt:
            age_h = max(0.0, (now - dt).total_seconds() / 3600.0)
            if age_h <= 24:
                bonus += 10.0
                signals.append("active_24h")
            elif age_h <= 168:
                bonus += 5.0
                signals.append("active_7d")
            elif age_h <= 720:
                bonus += 1.0
                signals.append("active_30d")
            else:
                bonus -= 8.0
                signals.append(f"dormant_{int(age_h // 24)}d")
    if messages_per_day is not None:
        try:
            mpd = float(messages_per_day)
            if mpd >= 20.0:
                bonus += 8.0
                signals.append(f"freq_high:{mpd:.1f}/d")
            elif mpd >= 5.0:
                bonus += 5.0
                signals.append(f"freq_active:{mpd:.1f}/d")
            elif mpd >= 1.0:
                bonus += 2.0
                signals.append(f"freq_steady:{mpd:.1f}/d")
            elif mpd < 0.1:
                bonus -= 4.0
                signals.append(f"freq_silent:{mpd:.2f}/d")
        except Exception:
            pass
    return {"activity_bonus": round(bonus, 2), "signals": signals}


def score_topic_relevance(group_row, topic_slug=None, now=None):
    """Konu-agnostik kalite kapisi + bonus sinyal + aktiflik skorlamasi (Round 4 E1/E2/E3)."""
    if not isinstance(group_row, dict):
        return {"passed": False, "reason": "invalid_row", "topic": topic_slug or DEFAULT_TOPIC, "score_delta": -20.0}
    slug = normalize_slug(topic_slug or group_row.get("topic") or DEFAULT_TOPIC)
    t = get_topic(slug) or dict(BUILTIN_TOPICS[DEFAULT_TOPIC])

    name = str(group_row.get("name") or "")
    hint = str(group_row.get("hint") or "")
    note = str(group_row.get("note") or "")
    region = str(group_row.get("region") or "")
    primary_txt = f"{name} {hint}".strip()
    full_txt = f"{name} {hint} {note} {region}".strip()

    # 1) Global spam + konu-ozel haric tutma
    blocked = sorted({m.group(0).lower() for m in GLOBAL_SPAM_RE.finditer(primary_txt)})
    exc_pat = t.get("exclude_pattern") or ""
    if exc_pat:
        try:
            exc_re = re.compile(exc_pat, re.IGNORECASE)
            blocked = sorted(set(blocked) | {m.group(0).lower() for m in exc_re.finditer(primary_txt)})
        except Exception:
            pass
    if blocked:
        return {
            "passed": False,
            "topic": t["slug"],
            "code": group_row.get("code"),
            "name": name,
            "matched_keywords": [],
            "bonus_signals": [],
            "blocked_keywords": blocked[:6],
            "score_delta": -30.0,
            "recommended_defer_seconds": 86400,
            "reason": "off_topic_blocked:" + blocked[0],
        }

    # 2) Konu cekirdek anahtar kelimeleri
    pos_re = re.compile(t["positive_pattern"], re.IGNORECASE)
    name_matches = sorted({m.group(0).lower() for m in pos_re.finditer(name)})
    all_matches = sorted({m.group(0).lower() for m in pos_re.finditer(full_txt)})
    passed = len(all_matches) > 0

    score_delta = 0.0
    if name_matches:
        score_delta += 14.0
    elif all_matches:
        score_delta += 4.0
    elif name:
        score_delta -= 20.0

    # 3) Konuya ozel bonus sinyaller (orn. butce icin indirim/fiyat/%XX, emlak icin sahibinden/m2)
    matched_bonuses = []
    for bs in t.get("bonus_signals") or []:
        try:
            if re.search(bs["pattern"], full_txt, re.IGNORECASE):
                w = float(bs.get("weight", 5.0))
                score_delta += w
                matched_bonuses.append({"name": bs["name"], "weight": w})
        except Exception:
            pass

    # 4) E3 Grup aktiflik/boyut sinyalleri
    act = compute_activity_score(
        member_count=group_row.get("member_count"),
        last_message_at=group_row.get("last_message_at"),
        now=now,
    )
    score_delta += act["activity_bonus"]

    return {
        "passed": passed,
        "topic": t["slug"],
        "code": group_row.get("code"),
        "name": name,
        "matched_keywords": all_matches[:8],
        "bonus_signals": matched_bonuses,
        "activity_signals": act["signals"],
        "activity_bonus": act["activity_bonus"],
        "blocked_keywords": [],
        "score_delta": round(score_delta, 2),
        "recommended_defer_seconds": 0 if passed else 3600,
        "reason": "ok" if passed else f"no_topic_keyword:{t['slug']}",
    }


def classify_group_topics(group_row):
    """Bir grubun kayitli tum konulardan hangilerine uydugunu (cok-etiketli) siniflandirir."""
    hits = []
    for t in list_topics(only_enabled=True):
        res = score_topic_relevance(group_row, topic_slug=t["slug"])
        if res["passed"]:
            hits.append(
                {
                    "topic": t["slug"],
                    "title": t["title"],
                    "score_delta": res["score_delta"],
                    "matched_keywords": res["matched_keywords"][:4],
                    "bonus_signals": [b["name"] for b in res["bonus_signals"]],
                }
            )
    hits.sort(key=lambda x: -x["score_delta"])
    return hits


def build_topic_recipes(topic_slug):
    """Herhangi bir kayitli konu icin arama motoru + sosyal medya recetelerini dinamik uretir (kod degisikligi yok!)."""
    t = get_topic(topic_slug)
    if not t:
        raise ValueError(f"Bilinmeyen konu: {topic_slug!r}")
    slug = t["slug"]
    lang = (t.get("languages") or ["tr"])[0]
    hl = lang
    terms = list(t.get("search_terms") or [f"{t['title']} whatsapp grubu"])
    sites = list(t.get("sites") or ["facebook.com", "instagram.com", "t.me"])
    region = (t.get("regions") or ["Türkiye"])[0]

    recipes = []
    idx = 0
    for term in terms:
        # 1) websearch oncelikli (CDP sekme firtinasi acmaz)
        recipes.append(
            {
                "id": f"topic-{slug}-{idx:02d}",
                "topic": slug,
                "pack": f"topic-{slug}",
                "lang": lang,
                "hl": hl,
                "engine": "websearch",
                "site": "",
                "query": f'"chat.whatsapp.com" {term}',
                "params": "",
                "region": region,
            }
        )
        idx += 1
        # 2) sosyal medya site: sorgulari
        site = sites[(idx - 1) % len(sites)]
        recipes.append(
            {
                "id": f"topic-{slug}-{idx:02d}",
                "topic": slug,
                "pack": f"topic-{slug}",
                "lang": lang,
                "hl": hl,
                "engine": "websearch",
                "site": site,
                "query": f'site:{site} "chat.whatsapp.com" {term}',
                "params": "fresh",
                "region": region,
            }
        )
        idx += 1
        # 3) tarayici/motor yedegi
        q_full = f'site:{site} "chat.whatsapp.com" {term}'
        recipes.append(
            {
                "id": f"topic-{slug}-{idx:02d}",
                "topic": slug,
                "pack": f"topic-{slug}",
                "lang": lang,
                "hl": hl,
                "engine": "google",
                "site": site,
                "query": q_full,
                "params": "fresh",
                "url": "https://www.google.com/search?q=" + quote(q_full) + "&num=30&hl=" + hl + "&tbs=qdr:m",
                "region": region,
            }
        )
        idx += 1
    return {
        "ok": True,
        "topic": slug,
        "title": t["title"],
        "count": len(recipes),
        "recipes": recipes,
    }


def update_group_activity(conn, code, member_count=None, last_message_at=None, topic=None):
    """E3: WA ici taramadan gelen katilimci sayisi / son mesaj zamanini ve aktiflik skorunu DB'ye isler."""
    row = conn.execute("SELECT code, member_count, last_message_at, topic FROM groups WHERE code=?", (code,)).fetchone()
    if not row:
        return {"ok": False, "error": f"Grup bulunamadi: {code}"}
    mc = member_count if member_count is not None else row["member_count"]
    lma = last_message_at if last_message_at is not None else row["last_message_at"]
    tp = normalize_slug(topic) if topic else (row["topic"] or DEFAULT_TOPIC)
    act = compute_activity_score(member_count=mc, last_message_at=lma)
    now_s = config.now_iso()
    conn.execute(
        "UPDATE groups SET member_count=?, last_message_at=?, activity_score=?, topic=?, updated_at=? WHERE code=?",
        (mc, lma, act["activity_bonus"], tp, now_s, code),
    )
    conn.commit()
    return {
        "ok": True,
        "code": code,
        "topic": tp,
        "member_count": mc,
        "last_message_at": lma,
        "activity_score": act["activity_bonus"],
        "signals": act["signals"],
    }


def evaluate_topic_readiness(conn):
    """Round 5 Madde 9: Tum kayitli konular icin canli DB eslesmesi, recete sayisi, izole source_health ve verim olcumu."""
    from . import efficiency

    all_t = list_topics(only_enabled=True)
    active_slug = get_active_topic(conn)["slug"]
    rows = conn.execute(
        "SELECT code, name, lang, region, source, hint, note, status FROM groups WHERE status IN ('joined','joined_community','pending_check','requested')"
    ).fetchall()
    row_dicts = [dict(r) for r in rows]

    report = []
    for t in all_t:
        slug = t["slug"]
        rec = build_topic_recipes(slug)
        sh = efficiency.get_source_health(conn, topic=slug)
        matched_joined = 0
        matched_pending = 0
        bonus_hits = 0
        for rd in row_dicts:
            rel = score_topic_relevance(rd, topic_slug=slug)
            if rel["passed"]:
                if rd["status"] in ("joined", "joined_community"):
                    matched_joined += 1
                else:
                    matched_pending += 1
                if rel.get("bonus_signals"):
                    bonus_hits += 1
        report.append(
            {
                "slug": slug,
                "title": t["title"],
                "active": slug == active_slug,
                "recipes_count": rec["count"],
                "db_matched_joined": matched_joined,
                "db_matched_pending": matched_pending,
                "bonus_signal_hits": bonus_hits,
                "source_health_key": f"source_health:{slug}" if slug != "hac-umre" else "source_health",
                "blocked_sources": sh.get("blocked_sources") or [],
                "clean_recommended": (sh.get("recommended") or [])[:5],
                "ready": rec["count"] >= 3 and len(sh.get("recommended") or []) >= 1,
            }
        )
    return {
        "ok": all(x["ready"] for x in report),
        "active_topic": active_slug,
        "topics_count": len(report),
        "topics": report,
    }


def topic_yield_dashboard(conn):
    """Round 10 Y1: Konu basina gercek DB verim panosu (toplam, pending, joined, requested, dogrulama orani)."""
    all_t = list_topics(only_enabled=True)
    active_slug = get_active_topic(conn)["slug"]
    cols = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
    by_topic = {}
    if "topic" in cols:
        for r in conn.execute(
            "SELECT COALESCE(NULLIF(LOWER(TRIM(topic)),''), 'hac-umre') tp, status, COUNT(*) n FROM groups GROUP BY tp, status"
        ).fetchall():
            ent = by_topic.setdefault(r["tp"], {"total": 0, "pending_check": 0, "joined": 0, "requested": 0, "expired": 0, "unchecked": 0})
            st = str(r["status"] or "")
            n = int(r["n"] or 0)
            ent["total"] += n
            if st in ent:
                ent[st] += n
    items = []
    for t in all_t:
        sl = t["slug"]
        d = by_topic.get(sl) or {"total": 0, "pending_check": 0, "joined": 0, "requested": 0, "expired": 0, "unchecked": 0}
        valid_tot = d["pending_check"] + d["joined"] + d["requested"]
        val_rate = round(100.0 * valid_tot / max(1, d["total"]), 1) if d["total"] else 0.0
        items.append(
            {
                "slug": sl,
                "title": t["title"],
                "active": sl == active_slug,
                "priority": t.get("priority", 50),
                **d,
                "valid_rate_pct": val_rate,
            }
        )
    return {
        "ok": True,
        "now_utc": config.now_utc_iso(),
        "active_topic": active_slug,
        "topics": items,
    }


def topic_discovery_calendar(conn, now=None):
    """Round 10 Y1: Konu basina gunluk rotasyon kesif takvimi (hac-umre / butce / emlak / turkiye-genel)."""
    now_dt = now or config.now()
    all_t = list_topics(only_enabled=True)
    slugs = [t["slug"] for t in all_t]
    active_slug = get_active_topic(conn)["slug"]
    # Sabit gunluk 4 zaman dilimi (00-06, 06-12, 12-18, 18-24) -> sirali konu rotasyonu
    slots = [
        {"window": "06:00-12:00", "slot_index": 0},
        {"window": "12:00-16:00", "slot_index": 1},
        {"window": "16:00-20:00", "slot_index": 2},
        {"window": "20:00-06:00", "slot_index": 3},
    ]
    h = now_dt.hour
    cur_slot = 0 if 6 <= h < 12 else (1 if 12 <= h < 16 else (2 if 16 <= h < 20 else 3))
    schedule = []
    for sl_meta in slots:
        idx = sl_meta["slot_index"]
        tp_slug = slugs[idx % len(slugs)] if slugs else DEFAULT_TOPIC
        schedule.append(
            {
                "window": sl_meta["window"],
                "topic": tp_slug,
                "is_current_slot": idx == cur_slot,
                "switch_cmd": f"wa.ps1 topics use {tp_slug}",
            }
        )
    cur_idx = slugs.index(active_slug) if active_slug in slugs else 0
    next_slug = slugs[(cur_idx + 1) % len(slugs)] if slugs else DEFAULT_TOPIC
    return {
        "ok": True,
        "now": now_dt.isoformat(timespec="seconds"),
        "active_topic": active_slug,
        "scheduled_now": schedule[cur_slot]["topic"] if schedule else active_slug,
        "next_rotation_topic": next_slug,
        "schedule": schedule,
        "dashboard": topic_yield_dashboard(conn),
    }


def rotate_to_next_topic(conn):
    """Round 10 Y1: Tek komutla aktif konuyu takvimdeki siradaki etkin konuya dondurur."""
    cal = topic_discovery_calendar(conn)
    nxt = cal["next_rotation_topic"]
    res = set_active_topic(conn, nxt)
    return {**res, "previous_topic": cal["active_topic"], "calendar": topic_discovery_calendar(conn)}
