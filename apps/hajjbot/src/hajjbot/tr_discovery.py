# -*- coding: utf-8 -*-
"""Round-22 (v2.33.0) — F3/F4/F13 Cok-Kollu Turkce Islami/Umre/Hac Kesif Motoru (0 LLM Token!).

Cozulen P0/P1 sorunlari:
- P0 #1 (eligible_tr=2 acligi) + P0 #3 (websearch %78.3 429 duvari) + P0 #4 (yeni TR kod ~0):
  1) F3 Motor Rotasyon v2: %50+ 429 ureten motorlari otomatik cooldown'a alir; olu kaynaklari
     (ecosia/watmes.com/startpage) rotasyondan dusurur; Bing, DDG-HTML, Yahoo, Mojeek, Yandex-TR
     ve Chrome browse-engine kollarini dondurur.
  2) F4 Kalici Dizin & Telegram Web Fetch Kolu: Turkce/uluslararasi WhatsApp grup dizinlerinin
     kategori/arama/sayfali URL'lerini ve genel Telegram web onizlemelerini (https://t.me/s/...)
     tarar, 302 yonlendirme + href icinden tam 22-karakter chat.whatsapp.com kodlarini cikarir
     (whatsapp.com/channel/ tek-yonlu kanallari eler, kirpik snippet kullanmaz!).
  3) F13 81-Il Turkiye + 7 Avrupa Diasporasi Turkce Islami/Umre/Hac/Sohbet Sorgu Matrisi:
     statik 6 terim yerine capraz-paket 24s dedupe korumali dinamik sorgular uretir.
  4) r16-strict-v1 tam uyum: write_outbox=True yalniz OpenCode yurutme duzleminden calisir;
     salt-okunur planlama/sorgu uretimi/telemetri her yerden cagrilabilir.
"""

import concurrent.futures
import html as _html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import config, db, efficiency, ingest, priority, query_intel

INVITE_URL_RE = re.compile(
    r"https?://chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{20,24})",
    re.IGNORECASE,
)
INVITE_REL_RE = re.compile(
    r"chat\.whatsapp\.com(?:%2F|\\/|/)(?:invite(?:%2F|\\/|/))?([A-Za-z0-9]{20,24})",
    re.IGNORECASE,
)
HREF_RE = re.compile(r'href=["\'](https?://[^"\'\s<>]{8,260})["\']', re.IGNORECASE)

USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
)

# P1 #9: 0 joined ureten olu kaynaklar rotasyondan cikarilir
DEAD_ZERO_JOIN_SOURCES = frozenset({"ecosia", "watmes.com", "startpage"})

# F13: 81-Il Turkiye + 7 Avrupa Turk Diasporasi sehir/bolge matrisi (en yuksek hac/umre/dini katilim oncelikli)
TR_81_CITIES = (
    "İstanbul", "Ankara", "Konya", "Bursa", "İzmir", "Kayseri", "Gaziantep", "Şanlıurfa",
    "Trabzon", "Erzurum", "Diyarbakır", "Adana", "Antalya", "Samsun", "Kocaeli", "Sakarya",
    "Mersin", "Malatya", "Kahramanmaraş", "Sivas", "Elazığ", "Van", "Eskişehir", "Denizli",
    "Manisa", "Hatay", "Balıkesir", "Afyonkarahisar", "Aksaray", "Amasya", "Aydın", "Batman",
    "Bolu", "Çanakkale", "Çankırı", "Çorum", "Düzce", "Edirne", "Erzincan", "Giresun",
    "Gümüşhane", "Isparta", "Karabük", "Karaman", "Kars", "Kastamonu", "Kırıkkale", "Kırşehir",
    "Kütahya", "Mardin", "Muğla", "Muş", "Nevşehir", "Niğde", "Ordu", "Osmaniye", "Rize",
    "Siirt", "Sinop", "Şırnak", "Tekirdağ", "Tokat", "Uşak", "Yalova", "Yozgat", "Zonguldak",
    "Adıyaman", "Ağrı", "Ardahan", "Artvin", "Bartın", "Bayburt", "Bilecik", "Bingöl",
    "Bitlis", "Burdur", "Hakkari", "Iğdır", "Kilis", "Kırklareli", "Tunceli",
)

TR_DIASPORA_REGIONS = (
    ("DE", "Almanya", "umre grubu almanya diyanet ditib"),
    ("NL", "Hollanda", "umre grubu hollanda hdvd cami"),
    ("FR", "Fransa", "umre grubu fransa ditib cami"),
    ("BE", "Belçika", "umre grubu belcika cami"),
    ("AT", "Avusturya", "umre grubu avusturya atib"),
    ("CH", "İsviçre", "umre grubu isvicre cami"),
    ("GB", "İngiltere", "umre grubu londra turk cami"),
)

# F4: Turkce/Islami/Umre/Hac kategori & arama sayfalari (ana sayfa degil, dinamik arama/kategori + 302 href)
TR_DIRECTORY_SEEDS = (
    # Turkce grup dizinleri (arama & dini/sohbet kategorileri)
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=umre", "hint": "umre grubu turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=hac", "hint": "hac kafilesi turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=islami", "hint": "islami sohbet turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=kuran", "hint": "kuran mukabele turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=turkiye", "hint": "turkiye islami sohbet"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=dua", "hint": "dua zikir turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=ramazan", "hint": "ramazan umre turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=hatim", "hint": "hatim mukabele turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=hadis", "hint": "hadis sohbet turkiye"},
    {"source": "tr-dir:groupsor", "url": "https://groupsor.link/group/search?q=dini", "hint": "dini sohbet turkiye"},
    {"source": "tr-dir:whatsgrouplink", "url": "https://whatsgrouplink.com/turkish-whatsapp-group-links/", "hint": "turkiye whatsapp grubu"},
    {"source": "tr-dir:whatsgrouplink", "url": "https://whatsgrouplink.com/islamic-whatsapp-group-links/", "hint": "islami whatsapp grubu"},
    {"source": "tr-dir:whatsgrouplink", "url": "https://whatsgrouplink.com/umrah-whatsapp-group-links/", "hint": "umre whatsapp grubu"},
    {"source": "tr-dir:whatsappgruplari", "url": "https://www.whatsappgruplari.com/kategori/din/", "hint": "dini islami sohbet turkiye"},
    {"source": "tr-dir:whatsappgruplari", "url": "https://www.whatsappgruplari.com/kategori/din/page/2/", "hint": "dini islami sohbet turkiye"},
    {"source": "tr-dir:whatsappgruplari", "url": "https://www.whatsappgruplari.com/?s=umre", "hint": "umre whatsapp grubu"},
    {"source": "tr-dir:whatsappgruplari", "url": "https://www.whatsappgruplari.com/?s=kuran", "hint": "kuran sohbet grubu"},
    {"source": "tr-dir:kanallarim", "url": "https://kanallarim.com/kategori/din-ve-maneviyat/", "hint": "dini islami sohbet turkiye"},
    {"source": "tr-dir:addwats", "url": "https://addwats.com/kategori/din/", "hint": "dini islami sohbet turkiye"},
    {"source": "tr-dir:sefernur", "url": "https://www.sefernur.com/umre-turlari", "hint": "umre turu turkiye"},
    {"source": "tr-dir:sefernur", "url": "https://www.sefernur.com/hac-turlari", "hint": "hac turu turkiye"},
    {"source": "tr-dir:justgrouplinks", "url": "https://justgrouplinks.com/?s=turkish+islam", "hint": "turkce islami grup"},
    {"source": "tr-dir:justgrouplinks", "url": "https://justgrouplinks.com/?s=umre", "hint": "umre grubu"},
    {"source": "tr-dir:allwhatsappgroup", "url": "https://allwhatsappgroup.com/?s=turkiye", "hint": "turkiye grup"},
    {"source": "tr-dir:allwhatsappgroup", "url": "https://allwhatsappgroup.com/?s=umre", "hint": "umre grup"},
)

# F4: Acik Telegram Web onizleme kanallari (https://t.me/s/<slug> — giris gerektirmez, sifir API 429!)
TR_TME_WEB_CHANNELS = (
    ("tme-web:umre", "https://t.me/s/bireyselumre", "bireysel umre turkiye"),
    ("tme-web:umre", "https://t.me/s/umrerehberi", "umre rehberi turkiye"),
    ("tme-web:umre", "https://t.me/s/hacumre", "hac umre turkiye"),
    ("tme-web:umre", "https://t.me/s/mekkemedine", "mekke medine turkiye"),
    ("tme-web:islami", "https://t.me/s/islamisohbet", "islami sohbet turkiye"),
    ("tme-web:islami", "https://t.me/s/kuranhadis", "kuran hadis turkiye"),
    ("tme-web:islami", "https://t.me/s/duavezikir", "dua zikir turkiye"),
    ("tme-web:islami", "https://t.me/s/diyanethaber", "diyanet hac umre"),
    ("tme-web:islami", "https://t.me/s/kudusbilinci", "kudus islami turkiye"),
    ("tme-web:islami", "https://t.me/s/whatsappgruplaritr", "turkiye whatsapp gruplari"),
)

# F3: Cok-motorlu HTML SERP motorlari (websearch 429 duvarina alternatif; her motor bagimsiz cooldown'da!)
HTML_SERP_ENGINES = (
    ("ddg_html", "https://html.duckduckgo.com/html/?q={q}"),
    ("bing", "https://www.bing.com/search?q={q}&setlang=tr&cc=TR"),
    ("yahoo", "https://search.yahoo.com/search?p={q}&vl=lang_tr"),
    ("mojeek", "https://www.mojeek.com/search?q={q}"),
    ("yandex_tr", "https://yandex.com.tr/search/?text={q}"),
    ("brave", "https://search.brave.com/search?q={q}&country=TR"),
)

TR_DISCOVERY_INTENTS = (
    '"chat.whatsapp.com" "umre" grubu',
    '"chat.whatsapp.com" "bireysel umre"',
    '"chat.whatsapp.com" "hac kafilesi"',
    '"chat.whatsapp.com" "islami sohbet"',
    '"chat.whatsapp.com" "kur\'an" OR "mukabele" grubu',
    '"chat.whatsapp.com" "hadis" OR "tefsir" sohbet',
    '"chat.whatsapp.com" "dua" OR "zikir" grubu',
    '"chat.whatsapp.com" "mekke" "medine" turkiye',
    '"chat.whatsapp.com" "diyanet" umre OR hac',
    '"chat.whatsapp.com" "ramazan umresi" 2026 OR 2027',
    '"chat.whatsapp.com" "cami" OR "dernek" umre',
    '"chat.whatsapp.com" "kudüs" OR "mescid-i aksa" sohbet',
    'site:t.me "chat.whatsapp.com" umre OR hac OR islami',
    'site:facebook.com "chat.whatsapp.com" umre OR hac OR islami sohbet',
    'site:instagram.com "chat.whatsapp.com" umre OR hac OR kuran',
    'site:youtube.com "chat.whatsapp.com" umre OR hac OR sohbet',
    'site:linktr.ee OR site:heylink.me "chat.whatsapp.com" umre OR islami',
    'site:reddit.com "chat.whatsapp.com" umre OR hac OR islam turkiye',
)


def _http_get(url, timeout=9.0, ua_idx=0, follow_redirects=True):
    """Tek HTTP GET: (status_code, final_url, body_str, err_str)."""
    ua = USER_AGENTS[int(ua_idx) % len(USER_AGENTS)]
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.7,en;q=0.5",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            code = int(getattr(resp, "status", 200) or 200)
            final_u = str(resp.geturl() or url)
            raw = resp.read(220000).decode("utf-8", "ignore")
            return code, final_u, raw, ""
    except urllib.error.HTTPError as e:
        return int(e.code or 0), str(getattr(e, "url", url) or url), "", f"HTTP {e.code}"
    except Exception as e:
        return 0, url, "", str(e)[:120]


def extract_invite_codes_from_html(text):
    """HTML/metin icinden tam 20..24 kar chat.whatsapp.com kodlarini (channel degil!) cikarir."""
    if not text:
        return []
    unesc = _html.unescape(str(text))
    found = []
    seen = set()
    for rgx in (INVITE_URL_RE, INVITE_REL_RE):
        for m in rgx.finditer(unesc):
            c = m.group(1).strip()
            if len(c) < 20 or len(c) > 24 or c in seen:
                continue
            # whatsapp.com/channel/ tek-yonlu kanal ID'lerini asla davet kodu sanma!
            ctx_pre = unesc[max(0, m.start() - 32) : m.start()].lower()
            if "channel/" in ctx_pre:
                continue
            seen.add(c)
            found.append(c)
    return found


def build_tr_discovery_queries(conn, limit=18, include_cities=True, include_diaspora=True, apply_guard=False):
    """F13: 81-Il Turkiye + 7 Avrupa Diasporasi + 18 Islami/Umre/Hac niyetinden taze sorgular uretir."""
    from .agents_r11 import arastirma as ar_mod

    # Deterministik saat/gun ofsetiyle her turda farkli illeri dondur
    now_dt = config.now()
    seed_off = (now_dt.timetuple().tm_yday * 24 + now_dt.hour) % len(TR_81_CITIES)

    raw_queries = []
    # 1) Cekirdek Islami + Umre + Hac + sosyal niyetler
    for q in TR_DISCOVERY_INTENTS:
        raw_queries.append({"query": q, "category": "tr_islamic_umre_core", "region": "TR"})

    # 2) 81-Il matrisinden donen taze sehir sorgulari
    if include_cities:
        city_templates = (
            '"chat.whatsapp.com" "{city}" umre grubu',
            '"chat.whatsapp.com" "{city}" islami sohbet OR kuran',
            '"chat.whatsapp.com" "{city}" hac kafilesi OR cami',
        )
        for i in range(12):
            city = TR_81_CITIES[(seed_off + i * 5) % len(TR_81_CITIES)]
            tpl = city_templates[i % len(city_templates)]
            raw_queries.append({"query": tpl.format(city=city), "category": "tr_city81", "region": f"TR:{city}"})

    # 3) Avrupa Turk Diasporasi (DE/NL/FR/BE/AT/CH/GB)
    if include_diaspora:
        for code, cname, qbase in TR_DIASPORA_REGIONS:
            raw_queries.append(
                {"query": f'"chat.whatsapp.com" {qbase}', "category": "tr_diaspora", "region": f"TR,{code}"}
            )

    if apply_guard:
        g = ar_mod.cross_pack_query_guard("tr-discovery", [x["query"] for x in raw_queries], ttl_hours=24.0)
        fresh_set = set(g.get("fresh_queries") or [])
        raw_queries = [x for x in raw_queries if x["query"] in fresh_set]

    return {
        "ok": True,
        "total_pool": len(TR_81_CITIES) * 3 + len(TR_DIASPORA_REGIONS) + len(TR_DISCOVERY_INTENTS),
        "city_offset": seed_off,
        "returned": min(len(raw_queries), int(limit)),
        "queries": raw_queries[: int(limit)],
    }


def build_browse_engine_plan(conn, limit=8):
    """F3: Chrome browse (non-WA tab!) ile calisacak 429'suz motor+sosyal arama tarifleri (KASIF/HICAZ icin)."""
    sh = efficiency.get_source_health(conn)
    blocked = {str(x).lower() for x in (sh.get("blocked_sources") or [])} | set(DEAD_ZERO_JOIN_SOURCES)
    engines = [e for e, _ in HTML_SERP_ENGINES if e not in blocked]
    if not engines:
        engines = ["bing", "ddg_html", "yahoo", "yandex_tr"]
    qres = build_tr_discovery_queries(conn, limit=int(limit), apply_guard=False)
    tasks = []
    for idx, qobj in enumerate(qres["queries"]):
        eng = engines[idx % len(engines)]
        tpl = dict(HTML_SERP_ENGINES).get(eng, HTML_SERP_ENGINES[0][1])
        tasks.append(
            {
                "engine": eng,
                "category": qobj["category"],
                "region": qobj["region"],
                "query": qobj["query"],
                "url": tpl.format(q=urllib.parse.quote_plus(qobj["query"])),
                "tab_group": "tr-research-browse",
            }
        )
    return {
        "ok": True,
        "blocked_and_dead_excluded": sorted(blocked),
        "active_engines": engines,
        "tasks": tasks,
        "wa_rule_note": "Sadece non-WA 'tr-research-browse' sekme grubu; bitince kapat; wa-join sekmesine ASLA dokunma!",
    }


def run_tr_discovery_wave(
    conn,
    arms=("directories", "tme_web", "serp_html"),
    max_dir_urls=10,
    max_tme_urls=6,
    max_serp_queries=6,
    follow_result_pages=4,
    timeout_sec=7.0,
    write_outbox=False,
    record_telemetry=True,
):
    """F3/F4/F13: Cok-kollu, 0-LLM-token deterministik TR Islami/Umre/Hac link kesif dalgasi.

    - write_outbox=True yalniz OpenCode yurutme duzleminden calisir (r16-strict-v1!).
    - Her motor/kaynak icin 429 cooldown + ham/known/new/tr_eligible metrikleri uretir.
    """
    if write_outbox:
        from . import execution_plane

        execution_plane.require_opencode_plane(
            "tr_discovery.write_outbox",
            role="ARASTIRMA",
            detail="Outbox yazimi yalniz OpenCode yurutme duzleminden calisabilir",
        )

    t0 = time.perf_counter()
    arm_set = {str(a).strip().lower() for a in (arms or ()) if str(a).strip()}
    sh = efficiency.get_source_health(conn)
    blocked = {str(x).lower() for x in (sh.get("blocked_sources") or [])} | set(DEAD_ZERO_JOIN_SOURCES)

    urls_to_fetch = []
    if "directories" in arm_set:
        for d in TR_DIRECTORY_SEEDS[: max(1, int(max_dir_urls))]:
            urls_to_fetch.append(("directories", d["source"], d["url"], d["hint"]))
    if "tme_web" in arm_set:
        for src, u, h in TR_TME_WEB_CHANNELS[: max(1, int(max_tme_urls))]:
            urls_to_fetch.append(("tme_web", src, u, h))
    if "serp_html" in arm_set:
        avail_eng = [(e, tpl) for e, tpl in HTML_SERP_ENGINES if e not in blocked]
        if not avail_eng:
            avail_eng = list(HTML_SERP_ENGINES[:3])
        qplan = build_tr_discovery_queries(conn, limit=max(1, int(max_serp_queries)), apply_guard=False)
        for i, qobj in enumerate(qplan["queries"]):
            eng, tpl = avail_eng[i % len(avail_eng)]
            u = tpl.format(q=urllib.parse.quote_plus(qobj["query"]))
            urls_to_fetch.append(("serp_html", eng, u, qobj["query"]))

    per_source = {}
    found_map = {}  # code -> {code, source, hint, page_url}
    follow_candidates = []

    def _worker(idx_item):
        idx, (arm, src, url, hint) = idx_item
        code, final_u, body, err = _http_get(url, timeout=timeout_sec, ua_idx=idx)
        codes = extract_invite_codes_from_html(body)
        # 302 final_url icinde direkt chat.whatsapp.com varsa onu da yakala
        codes.extend(c for c in extract_invite_codes_from_html(final_u) if c not in codes)
        # Dizin/SERP sayfalarindaki ic join/group/turkce sonuc linklerini 2. asama icin topla
        sub_links = []
        if body and arm in ("directories", "serp_html"):
            for hm in HREF_RE.finditer(body):
                hu = _html.unescape(hm.group(1))
                hul = hu.lower()
                if any(bad in hul for bad in ("google.com", "bing.com", "duckduckgo.com", "yahoo.com", "yandex.", "whatsapp.com/channel", "facebook.com/login", "w3.org", ".css", ".js", ".png", ".jpg", ".svg")):
                    continue
                if any(good in hul for good in ("/git/", "/group/", "/join", "whatsapp", "umre", "hac", "islam", "kuran", "sohbet", "din", "manevi", "t.me/s/", "linktr.ee", "heylink.me")):
                    sub_links.append((src, hu, hint))
                    if len(sub_links) >= 6:
                        break
        return arm, src, url, hint, code, err, codes, sub_links

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for arm, src, url, hint, http_code, err, codes, sub_links in ex.map(_worker, enumerate(urls_to_fetch)):
            st = per_source.setdefault(src, {"arm": arm, "fetched": 0, "ok": 0, "rate_429": 0, "errors": 0, "raw_codes": 0})
            st["fetched"] += 1
            if http_code == 429:
                st["rate_429"] += 1
            elif 200 <= http_code < 400:
                st["ok"] += 1
            else:
                st["errors"] += 1
            for c in codes:
                st["raw_codes"] += 1
                if c not in found_map:
                    found_map[c] = {"code": c, "source": src, "hint": hint[:80], "page_url": url[:160]}
            follow_candidates.extend(sub_links)

    # 2. asama: sinirli sayida ic redirect/sonuc sayfasini takip et (href kaniti + 302!)
    seen_sub = set()
    uniq_subs = []
    for src, hu, hint in follow_candidates:
        if hu not in seen_sub:
            seen_sub.add(hu)
            uniq_subs.append((src, hu, hint))
    uniq_subs = uniq_subs[: max(0, int(follow_result_pages))]
    if uniq_subs:
        def _sub_worker(idx_item):
            idx, (src, hu, hint) = idx_item
            hc, fu, body, err = _http_get(hu, timeout=min(6.0, float(timeout_sec)), ua_idx=idx + 1)
            codes = extract_invite_codes_from_html(body)
            codes.extend(c for c in extract_invite_codes_from_html(fu) if c not in codes)
            return src, hu, hint, hc, codes

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            for src, hu, hint, hc, codes in ex.map(_sub_worker, enumerate(uniq_subs)):
                st = per_source.setdefault(src, {"arm": "follow", "fetched": 0, "ok": 0, "rate_429": 0, "errors": 0, "raw_codes": 0})
                st["fetched"] += 1
                if hc == 429:
                    st["rate_429"] += 1
                elif 200 <= hc < 400:
                    st["ok"] += 1
                for c in codes:
                    st["raw_codes"] += 1
                    if c not in found_map:
                        found_map[c] = {"code": c, "source": src, "hint": hint[:80], "page_url": hu[:160]}

    # Aninda on-dedupe (DB + link_registry) — ingest.check_known_codes anahtarlari known_codes/new_codes!
    all_codes = list(found_map.keys())
    chk = ingest.check_known_codes(conn, all_codes) if all_codes else {"known_codes": [], "new_codes": []}
    known_set = set(chk.get("known_codes") or chk.get("known") or [])
    new_list = chk.get("new_codes") or chk.get("new") or []
    new_items = [found_map[c] for c in new_list if c in found_map]

    # Motor 429 / verim telemetrisini kaydet (yalniz write_outbox=True veya record_telemetry=True iken OpenCode icinde)
    outbox_file = None
    if write_outbox and new_items:
        out_dir = config.ROOT / "inbox" / "outbox"
        out_dir.mkdir(parents=True, exist_ok=True)
        ts_tag = config.now().strftime("%Y%m%d-%H%M%S")
        out_p = out_dir / f"tr-discovery__{ts_tag}.txt"
        lines = []
        for it in new_items:
            # Standart kanonik format: lang | source | region | hint | note | code
            src_c = str(it["source"]).replace("|", "/")
            hint_c = str(it["hint"]).replace("|", "/")
            lines.append(f"tr | {src_c} | TR | {hint_c} | tr-discovery | {it['code']}")
        out_p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        outbox_file = str(out_p)

    if record_telemetry and write_outbox:
        for src, st in per_source.items():
            if st["rate_429"] > 0:
                efficiency.record_source_outcome(conn, src, outcome="429", note="tr_discovery_429", added=0)
                query_intel.record_query_outcome(conn, "tr-dizin-fetch", src, found=st["raw_codes"], added=0, dupes=0, outcome="429", commit=False)
            elif st["raw_codes"] > 0:
                added_s = sum(1 for it in new_items if it["source"] == src)
                dupes_s = max(0, st["raw_codes"] - added_s)
                efficiency.record_source_outcome(conn, src, outcome="ok" if added_s > 0 else "zero_yield", added=added_s)
                query_intel.record_query_outcome(conn, "tr-dizin-fetch", src, found=st["raw_codes"], added=added_s, dupes=dupes_s, outcome="ok", commit=False)
        conn.commit()

    return {
        "ok": True,
        "arms": sorted(arm_set),
        "urls_fetched": len(urls_to_fetch) + len(uniq_subs),
        "raw_unique_codes": len(all_codes),
        "known_dupes": len(known_set),
        "new_codes_count": len(new_items),
        "new_codes_sample": [{"code_suffix": it["code"][-6:], "source": it["source"], "hint": it["hint"]} for it in new_items[:12]],
        "outbox_file": outbox_file,
        "per_source": per_source,
        "excluded_blocked_or_dead": sorted(blocked),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
