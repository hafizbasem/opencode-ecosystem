# -*- coding: utf-8 -*-
"""Arastirma motoru: 10 dil/tema paketi, deterministik recipe uretimi, round-robin batch alma, agent prompt uretimi."""

from pathlib import Path
from urllib.parse import quote
from . import config, db

PACKS = {
    "tr-hac-umre": {
        "title": "Turkce Islami / Umre / Hac odakli (TR + diyaspora, dogrudan/dolayli, sohbet dahil)",
        "lang": "tr",
        "hl": "tr",
        "languages": "Turkce (tr), Azerbaycan (az)",
        "region_hint": "TR, AZ, DE, NL, FR, BE, AT, CH",
        "terms": [
            "umre whatsapp grubu",
            "hac whatsapp grubu",
            "umre 2026 whatsapp grubu",
            "umre 2027 whatsapp grubu",
            "hac 2026 kafile whatsapp",
            "hac 2027 whatsapp grubu",
            "kutsal topraklar whatsapp grubu",
            "mekke medine turu whatsapp",
            "umre vizesi grubu",
            "umre tur sirketi whatsapp",
            "bireysel umre tecrube paylasimi",
            "umre otel tavsiye grubu",
            "kutsal topraklara gidenler",
            "umreye gidecekler whatsapp",
            "hac organizasyonu whatsapp grubu",
            "medine mekke otelleri grubu",
            "islami sohbet whatsapp grubu",
            "kuran mukabele whatsapp grubu",
            "hadis tefsir sohbet grubu",
            "dua zikir whatsapp grubu turkiye",
            "kudus mescidi aksa whatsapp grubu",
            "ramazan umresi diyanet whatsapp",
        ],
        "sites": [
            "facebook.com",
            "instagram.com",
            "youtube.com",
            "tiktok.com",
            "x.com",
            "threads.net",
            "t.me",
            "linktr.ee",
            "heylink.me",
        ],
        "websearch_terms": [
            "umre whatsapp grubu linki",
            "hac kafilesi whatsapp grubu turkiye",
            "islami sohbet kuran whatsapp grubu",
            "bireysel umre yardimlasma whatsapp",
        ],
        "file": "agent-tr-hac-umre.txt",
        "methods": "DERIN COK-KOLLU TR ARAMA (R22): 1) wa.ps1 tr-discovery run --write-outbox (dizin+t.me/s/+SERP 0-token href+302), 2) Chrome browse non-WA sekme grubunda Bing/DDG/Yahoo/Yandex-TR/Brave/Facebook/Instagram/YouTube aramasi (websearch 429 duvarini ve ecosia/startpage/watmes olu kaynaklarini ATLA!), 3) 81-il + Avrupa diasporasi TR Islami/Umre/Hac/Sohbet sorgulari. wa-join WhatsApp sekmesine ASLA dokunma, ikinci WA sekmesi acma. SADECE Turkce/Turkiye Islami/Umre/Hac (tercihen sohbete acik). Outbox'a yazmadan once hajjbot_check_codes ile on-dedupe sart.",
    },
    "tr-balkan": {
        "title": "Turkce + Balkan/Avrupa diasporasi",
        "lang": "tr",
        "hl": "tr",
        "languages": "Turkce (tr), Azerbaycan (az), Bosnakca (bs), Arnavutca (sq), Almanca (de), Isvecce (sv)",
        "region_hint": "TR, AZ, BA, AL, DE, SE",
        "terms": [
            "umre grubu",
            "umre whatsapp grubu",
            "hac kafilesi",
            "umreye gidenler",
            "umre 2027",
            "hac 2027",
            "umre grubuna katıl",
            "kutsal topraklar",
            "umrah whatsapp gruppe",
            "umre whatsapp groep",
            "umreye gidecekler",
            "hac grubu",
        ],
        "sites": [
            "t.me",
            "instagram.com",
            "facebook.com",
            "youtube.com",
            "x.com",
            "tiktok.com",
            "threads.net",
        ],
        "websearch_terms": [
            "umre grubu whatsapp linki",
            "hac kafilesi whatsapp grubu",
            "umreye gidenler whatsapp grubu",
            "umrah whatsapp gruppe beitreten",
        ],
        "file": "agent-tr.txt",
        "methods": "Google (hl=tr; site:t.me, instagram.com, facebook.com, youtube.com, x.com, tiktok.com, threads.net; arada &tbs=qdr:m tazelik filtresi) + websearch araci. Yedek: Yandex, Brave, Startpage.",
    },
    "ar-gulf": {
        "title": "Arapca (Korfez, Misir, Magrip, Yemen)",
        "lang": "ar",
        "hl": "ar",
        "languages": "Arapca (ar)",
        "region_hint": "SA, AE, KW, EG, DZ, MA, YE, IQ",
        "terms": [
            "حملة حج",
            "حملة عمرة",
            "حج 1448",
            "عمرة 1448",
            "حج 2027",
            "عمرة 2027",
            "رحلات حج",
            "حجوزات حج",
            "بعثة حج",
            "مجموعة واتساب حج",
            "قروب واتس حج",
            "عروض العمرة",
            "فنادق مكة",
            "حجاج الجزائر",
            "حملة حج 2027",
        ],
        "sites": [
            "t.me",
            "x.com",
            "facebook.com",
            "instagram.com",
            "youtube.com",
            "tiktok.com",
            "snapchat.com",
        ],
        "websearch_terms": [
            "مجموعة واتساب حج 1448",
            "قروب حج وعمرة واتساب",
            "عمرة 2027 مجموعة واتساب",
        ],
        "file": "agent-ar.txt",
        "methods": "Google (hl=ar; site:x.com, t.me, facebook.com, instagram.com, youtube.com, tiktok.com, snapchat.com) + websearch araci. X/Twitter sonuclarinda kod '…' ile kesilirse durum sayfasini kendi sekmesinde ac ve tam kodu al.",
    },
    "id-malay": {
        "title": "Endonezce + Malayca",
        "lang": "id",
        "hl": "id",
        "languages": "Endonezce (id), Malayca (ms)",
        "region_hint": "ID, MY, BN, SG",
        "terms": [
            "grup whatsapp umroh",
            "grup wa umroh",
            "umroh mandiri",
            "jamaah umroh 2027",
            "umroh 2027",
            "haji 2027",
            "biaya umroh",
            "tiket umroh",
            "grup haji",
            "umrah malaysia",
            "kumpulan whatsapp umrah",
            "grup umroh terbaru",
            "umroh november 2027",
        ],
        "sites": [
            "t.me",
            "instagram.com",
            "facebook.com",
            "tiktok.com",
            "youtube.com",
            "threads.net",
        ],
        "websearch_terms": [
            "grup whatsapp umroh 2027",
            "grup wa umroh mandiri",
            "kumpulan whatsapp umrah malaysia",
        ],
        "file": "agent-id.txt",
        "methods": "Google (hl=id; site:t.me, instagram.com, facebook.com, tiktok.com, youtube.com, threads.net) + websearch araci.",
    },
    "en-ur-hi": {
        "title": "Ingilizce + Urduca + Hintce (Hindistan/Pakistan/diaspora)",
        "lang": "en",
        "hl": "en",
        "languages": "Ingilizce (en), Urduca (ur), Hintce (hi)",
        "region_hint": "IN, PK, UK, US, CA, AU, ZA",
        "terms": [
            "hajj 2027 whatsapp group",
            "umrah group link",
            "hajj group link",
            "hajj pilgrims group",
            "umrah 2027 group",
            "hajj 2027 group link",
            "umrah whatsapp group link",
            "حج عمرہ واٹس ایپ گروپ",
            "حج گروپ",
            "हज उमरा व्हाट्सएप ग्रुप",
            "हज यात्री ग्रुप",
            "hajj group link 2027",
        ],
        "sites": [
            "facebook.com",
            "instagram.com",
            "youtube.com",
            "x.com",
            "scribd.com",
            "blogspot.com",
            "wordpress.com",
            "telegram.me",
        ],
        "websearch_terms": [
            "hajj 2027 whatsapp group link",
            "umrah group link whatsapp",
            "hajj pilgrims whatsapp group urdu",
        ],
        "file": "agent-en.txt",
        "methods": "Google (hl=en; site:facebook.com, instagram.com, youtube.com, x.com, scribd.com, blogspot.com, wordpress.com, telegram.me) + websearch araci.",
    },
    "ru-cis": {
        "title": "Rusca + BDT (Kazak/Kirgiz/Ozbek/Tacik)",
        "lang": "ru",
        "hl": "ru",
        "languages": "Rusca (ru), Kazakca (kk), Kirgizca (ky), Ozbekce (uz), Tacikce (tg)",
        "region_hint": "RU, KZ, KG, UZ, TJ",
        "terms": [
            "умра группа ватсап",
            "хадж группа",
            "умра 2027",
            "хадж 2027",
            "паломники умра",
            "умра группа",
            "хадж туры",
            "умра из россии",
            "умра ватсап",
            "хадж ватсап группа",
        ],
        "sites": [
            "vk.com",
            "ok.ru",
            "t.me",
            "instagram.com",
            "facebook.com",
            "youtube.com",
            "tiktok.com",
        ],
        "websearch_terms": [
            "умра группа ватсап 2027",
            "хадж группа ватсап",
            "умра 2027 ватсап группа",
        ],
        "file": "agent-ru.txt",
        "methods": "Google (hl=ru; site:vk.com, ok.ru, t.me, instagram.com, facebook.com, youtube.com, tiktok.com) + websearch araci; Yandex denenebilir.",
    },
    "fr-afrique": {
        "title": "Fransizca + Bati/Dogu Afrika dilleri",
        "lang": "fr",
        "hl": "fr",
        "languages": "Fransizca (fr), Hausa (ha), Somalice (so), Svahili (sw)",
        "region_hint": "FR, BE, CH, SN, ML, CI, CM, NG, SO, KE",
        "terms": [
            "groupe whatsapp omra",
            "groupe whatsapp hajj",
            "pèlerinage hajj groupe",
            "omra 2027",
            "hajj 2027",
            "umrah whatsapp group hausa",
            "hajji group",
            "umrah group somali",
            "hajj group kiswahili",
            "omra groupe whatsapp",
            "groupe whatsapp pèlerins",
        ],
        "sites": [
            "facebook.com",
            "instagram.com",
            "tiktok.com",
            "youtube.com",
            "t.me",
            "x.com",
        ],
        "websearch_terms": [
            "groupe whatsapp omra 2027",
            "groupe whatsapp hajj pèlerins",
            "umrah whatsapp group hausa",
        ],
        "file": "agent-fr.txt",
        "methods": "Google (hl=fr; site:facebook.com, instagram.com, tiktok.com, youtube.com, t.me, x.com) + websearch araci (Fransizca, Hausa, Somali, Svahili terimleri).",
    },
    "bn-southasia": {
        "title": "Bengalce + Guney Asya dilleri",
        "lang": "bn",
        "hl": "bn",
        "languages": "Bengalce (bn), Malayalam (ml), Tamil (ta), Telugu (te), Nepalce (ne), Sinhala (si)",
        "region_hint": "BD, IN, LK, NP",
        "terms": [
            "হজ্জ উমরাহ হোয়াটসঅ্যাপ গ্রুপ",
            "হজ গমনের গ্রুপ",
            "উমরাহ ২০২৭",
            "হজ ২০২৭",
            "ഹജ്ജ് ഉംറ വാട്സാപ്പ് ഗ്രൂപ്പ്",
            "ஹஜ் உம்ரா வாட்ஸ்அப் குழு",
            "హజ్ ఉమ్రా వాట్సాప్ గ్రూప్",
            "हज उमरा व्हाट्सएप समूह",
            "hajj umrah whatsapp group bangladesh",
            "hajj whatsapp group kerala",
            "hajj group tamilnadu",
        ],
        "sites": ["facebook.com", "youtube.com", "t.me", "instagram.com", "x.com"],
        "websearch_terms": [
            "হজ্জ উমরাহ হোয়াটসঅ্যাপ গ্রুপ",
            "hajj umrah whatsapp group bangladesh",
            "হজ গমনের গ্রুপ",
        ],
        "file": "agent-bnhi.txt",
        "methods": "Google (hl=bn/hi; site:facebook.com, youtube.com, t.me, instagram.com, x.com) + websearch araci (Bengalce, Malayalam, Tamil, Telugu, Nepalce).",
    },
    "eu-diaspora": {
        "title": "Bati/Kuzey/Guney Avrupa dilleri",
        "lang": "de",
        "hl": "de",
        "languages": "Almanca (de), Felemenkce (nl), Isvecce (sv), Norvecce (no), Danca (da), Fince (fi), Ispanyolca (es), Italyanca (it), Portekizce (pt), Lehce (pl)",
        "region_hint": "DE, NL, SE, NO, DK, FI, ES, IT, PT, PL",
        "terms": [
            "umrah whatsapp gruppe",
            "hadsch gruppe",
            "umra gruppe",
            "umrah whatsapp groep",
            "hajj groep",
            "umrah whatsapp grupp",
            "grupo whatsapp umrah",
            "grupo whatsapp hajj",
            "gruppo whatsapp umrah",
            "gruppo whatsapp hajj",
            "grupa whatsapp umrah",
            "umrah 2027",
            "hajj 2027",
        ],
        "sites": [
            "facebook.com",
            "instagram.com",
            "youtube.com",
            "tiktok.com",
            "x.com",
            "t.me",
        ],
        "websearch_terms": [
            "umrah whatsapp gruppe beitreten",
            "grupo whatsapp umrah 2027",
            "gruppo whatsapp umrah",
        ],
        "file": "agent-eu.txt",
        "methods": "Google (hl=de; site:facebook.com, instagram.com, youtube.com, tiktok.com, x.com, t.me) + websearch araci.",
    },
    "cross-platform": {
        "title": "Platformlar arasi toplu link avi",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli (en agirlikli)",
        "region_hint": "global",
        "terms": [
            "hajj group links",
            "umrah whatsapp group links",
            "hajj whatsapp group link",
            "umrah group links 2027",
            "hajj 2027 group links",
            "umrah whatsapp link in bio",
            "hajj group link list",
        ],
        "sites": [
            "threads.net",
            "x.com",
            "tiktok.com",
            "linkedin.com",
            "scribd.com",
            "issuu.com",
            "docs.google.com",
            "notion.site",
            "linktr.ee",
            "bio.link",
            "beacons.ai",
            "taplink.cc",
            "heylink.me",
            "telegra.ph",
            "medium.com",
        ],
        "websearch_terms": [
            "hajj whatsapp group links list",
            "umrah whatsapp group links list 2027",
            "umrah link in bio whatsapp",
        ],
        "file": "agent-cross.txt",
        "methods": "Google (hl=en; site:threads.net, x.com, tiktok.com, linkedin.com, scribd.com, issuu.com, docs.google.com, notion.site, linktr.ee, bio.link, beacons.ai, taplink.cc, heylink.me, telegra.ph, medium.com) + websearch araci.",
    },
    "engines-alt": {
        "title": "Alternatif kanal: websearch araci",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli",
        "region_hint": "global",
        "terms": [],
        "sites": [],
        "websearch_terms": [
            "chat.whatsapp.com hajj 2027",
            "chat.whatsapp.com umrah 2027",
            "chat.whatsapp.com umroh 2027",
            "chat.whatsapp.com umre 2027",
            "chat.whatsapp.com عمرة 2027",
            "chat.whatsapp.com حج 2027",
            "chat.whatsapp.com умра 2027",
            "chat.whatsapp.com omra 2027",
        ],
        "file": "agent-alt.txt",
        "methods": "websearch araci ile farkli dil ve varyasyonlarda 'chat.whatsapp.com' sorgulari (tarayici captcha'sindan bagimsiz yedek kanal).",
    },
    "social-radar": {
        "title": "Sosyal Medya Radarı (Instagram · Facebook · TikTok · X · YouTube · Threads)",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli (tr, ar, id, en, ur, ru, fr, de, bn)",
        "region_hint": "global",
        "terms": [
            "hajj 2027",
            "umrah 2027",
            "umre 2027",
            "umroh 2027",
            "عمرة 2027",
            "حج 2027",
            "umrah group link",
            "hajj group link",
            "omra 2027",
            "умра 2027",
            "link in bio umrah whatsapp",
            "linktree hajj whatsapp",
        ],
        "sites": [
            "instagram.com",
            "facebook.com",
            "tiktok.com",
            "x.com",
            "youtube.com",
            "threads.net",
            "snapchat.com",
            "t.me",
        ],
        "websearch_terms": [
            'site:instagram.com "chat.whatsapp.com" umrah 2027',
            'site:facebook.com "chat.whatsapp.com" hajj 2027',
            'site:tiktok.com "chat.whatsapp.com" umroh',
            'site:x.com "chat.whatsapp.com" عمرة 2027',
            'site:youtube.com "chat.whatsapp.com" hajj group',
            'site:threads.net "chat.whatsapp.com" umrah',
        ],
        "file": "agent-social.txt",
        "methods": "Sosyal medya odakli: Google site:instagram.com, facebook.com, tiktok.com, x.com, youtube.com, threads.net, snapchat.com, t.me + websearch (site: sorgulari). Post/reel/video aciklamalari, profil biyografileri, link-in-bio sayfalari ve yorumlardaki linkler; kesik kodlari post sayfasini acarak tamamla; son 1-2 ayin gonderilerini tercih et.",
    },
    "instagram-hajj": {
        "title": "Instagram Uzmanı (post/reel/biyografi)",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli (tr, ar, id, en, ur, ru, fr)",
        "region_hint": "global",
        "terms": [
            "hajj 2027",
            "umrah 2027",
            "umre 2027",
            "umroh 2027",
            "umroh mandiri",
            "umrah group",
            "hajj group",
            "عمرة 2027",
            "حج 2027",
            "umre grubu",
            "hajj 2026",
            "umrah 2026",
        ],
        "sites": ["instagram.com"],
        "websearch_terms": [
            'site:instagram.com "chat.whatsapp.com" hajj 2027',
            'site:instagram.com "chat.whatsapp.com" umrah',
            'site:instagram.com "chat.whatsapp.com" umroh',
            'site:instagram.com "chat.whatsapp.com" umre',
            'site:instagram.com "chat.whatsapp.com" عمرة',
        ],
        "file": "agent-instagram.txt",
        "methods": "Sadece Instagram: Google site:instagram.com sorgulari + websearch site:instagram.com; post/reel aciklamalari, profil biyografisi ve link-in-bio sayfalarindaki chat.whatsapp.com linkleri. Kesik kodlari post sayfasinda tamamla.",
    },
    "facebook-hajj": {
        "title": "Facebook Uzmanı (grup gonderileri/sayfalar)",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli (tr, ar, id, en, ur, hi, bn)",
        "region_hint": "global",
        "terms": [
            "hajj group",
            "umrah group",
            "hajj 2027",
            "umrah 2027",
            "umre grubu",
            "umre 2027",
            "umroh 2027",
            "grup umroh",
            "हज यात्री ग्रुप",
            "حج 2027",
            "حج گروپ",
            "হজ্জ উমরাহ গ্রুপ",
        ],
        "sites": ["facebook.com"],
        "websearch_terms": [
            'site:facebook.com "chat.whatsapp.com" hajj 2027',
            'site:facebook.com "chat.whatsapp.com" umrah group',
            'site:facebook.com "chat.whatsapp.com" umroh 2027',
            'site:facebook.com "chat.whatsapp.com" umre grubu',
            'site:facebook.com "chat.whatsapp.com" حج',
        ],
        "file": "agent-facebook.txt",
        "methods": "Sadece Facebook: Google site:facebook.com + websearch site:facebook.com; grup gonderileri, sayfa postlari ve video aciklamalarindaki linkler. Paylasim linklerindeki chat.whatsapp.com kodlarini topla.",
    },
    "tiktok-hajj": {
        "title": "TikTok Uzmanı (bio/video aciklamalari)",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli (id, ms, tr, ar, en, ur)",
        "region_hint": "global",
        "terms": [
            "umroh",
            "umrah",
            "umroh mandiri",
            "hajj 2027",
            "umrah 2027",
            "umre 2027",
            "umre grubu",
            "hajj group",
            "حج 2027",
            "عمرة 2027",
            "hajj 2026",
            "umroh 2026",
        ],
        "sites": ["tiktok.com"],
        "websearch_terms": [
            'site:tiktok.com "chat.whatsapp.com" umroh',
            'site:tiktok.com "chat.whatsapp.com" umrah',
            'site:tiktok.com "chat.whatsapp.com" hajj',
            'site:tiktok.com "chat.whatsapp.com" umre',
            'site:tiktok.com "chat.whatsapp.com" حج',
        ],
        "file": "agent-tiktok.txt",
        "methods": "Sadece TikTok: Google site:tiktok.com + websearch site:tiktok.com; video aciklamalari ve profil biyografilerindeki chat.whatsapp.com linkleri; kesik kodlari video sayfasinda tamamla.",
    },
    "x-youtube-hajj": {
        "title": "X + YouTube Uzmani",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli (tr, ar, en, id, ur, ru)",
        "region_hint": "global",
        "terms": [
            "hajj 2027",
            "umrah 2027",
            "umre 2027",
            "umroh 2027",
            "hajj group link",
            "umrah group link",
            "حج 2027",
            "عمرة 2027",
            "умра 2027",
            "hajj 2026",
            "umrah 2026",
        ],
        "sites": ["x.com", "youtube.com"],
        "websearch_terms": [
            'site:x.com "chat.whatsapp.com" hajj 2027',
            'site:x.com "chat.whatsapp.com" umrah',
            'site:youtube.com "chat.whatsapp.com" hajj',
            'site:youtube.com "chat.whatsapp.com" umrah',
            'site:x.com "chat.whatsapp.com" عمرة',
        ],
        "file": "agent-xyoutube.txt",
        "methods": "Sadece X/Twitter ve YouTube: site:x.com, site:youtube.com + websearch. X'te kesik kodlari durum sayfasini acip tamamla; YouTube video aciklamalari ve topluluk gonderilerindeki linkleri tara.",
    },
    "telegram-threads-hajj": {
        "title": "Telegram + Threads + Snapchat Uzmani",
        "lang": "mul",
        "hl": "en",
        "languages": "Cok dilli (ru, tr, ar, id, en)",
        "region_hint": "global",
        "terms": [
            "hajj 2027",
            "umrah 2027",
            "umre 2027",
            "umroh 2027",
            "умра 2027",
            "хадж 2027",
            "حج 2027",
            "عمرة 2027",
            "umrah group",
            "hajj group",
            "umre grubu",
            "umroh mandiri",
        ],
        "sites": ["t.me", "threads.net", "snapchat.com"],
        "websearch_terms": [
            'site:t.me "chat.whatsapp.com" hajj 2027',
            'site:t.me "chat.whatsapp.com" умра 2027',
            'site:threads.net "chat.whatsapp.com" umrah',
            'site:threads.net "chat.whatsapp.com" hajj',
            'site:snapchat.com "chat.whatsapp.com" hajj',
        ],
        "file": "agent-telegram.txt",
        "methods": "Sadece Telegram, Threads ve Snapchat: site:t.me (kanal postlari), site:threads.net, site:snapchat.com + websearch; kanal/gonderi aciklamalarindaki linkleri topla.",
    },
}

SOCIAL_SITES = {
    "instagram.com",
    "facebook.com",
    "tiktok.com",
    "x.com",
    "youtube.com",
    "threads.net",
    "snapchat.com",
    "t.me",
}


def build_recipes():
    per_pack = {}
    for pack, p in PACKS.items():
        items = []
        terms = p.get("terms") or []
        sites = p.get("sites") or []
        if sites and terms:
            n = max(len(terms), len(sites))
            for i in range(n):
                term = terms[i % len(terms)]
                site = sites[i % len(sites)]
                fresh = i % 3 == 1
                items.append(
                    {
                        "engine": "google",
                        "site": site,
                        "query": f'site:{site} "chat.whatsapp.com" {term}',
                        "params": "fresh" if fresh else "",
                    }
                )
            for j, term in enumerate(terms[:3]):
                items.append(
                    {
                        "engine": "google",
                        "site": "",
                        "query": f'"chat.whatsapp.com" {term}',
                        "params": "fresh" if j == 1 else "",
                    }
                )
            # Sosyal medya dalgasi: her paket icin ekstra sosyal platform + websearch site: sorgulari
            social = [s for s in sites if s in SOCIAL_SITES]
            if social:
                for i in range(min(len(terms), 8)):
                    term = terms[i]
                    site = social[(i + 1) % len(social)]
                    items.append(
                        {
                            "engine": "google",
                            "site": site,
                            "query": f'site:{site} "chat.whatsapp.com" {term}',
                            "params": "fresh" if i % 2 == 0 else "",
                        }
                    )
                for i in range(min(3, len(terms))):
                    site = social[i % len(social)]
                    items.append(
                        {
                            "engine": "websearch",
                            "site": site,
                            "query": f'site:{site} "chat.whatsapp.com" {terms[i]}',
                            "params": "",
                        }
                    )
        for term in p.get("websearch_terms", []):
            q = (
                term
                if ("chat.whatsapp.com" in term or term.startswith("site:"))
                else f'"chat.whatsapp.com" {term}'
            )
            items.append(
                {
                    "engine": "websearch",
                    "site": "",
                    "query": q,
                    "params": "",
                }
            )
        for idx, it in enumerate(items):
            it.update(
                {
                    "pack": pack,
                    "lang": p["lang"],
                    "hl": p["hl"],
                    "id": f"{pack}-{idx:02d}",
                }
            )
            per_pack.setdefault(pack, []).append(it)
    ordered = []
    maxlen = max(len(v) for v in per_pack.values()) if per_pack else 0
    for i in range(maxlen):
        for pack in PACKS:
            arr = per_pack.get(pack, [])
            if i < len(arr):
                it = dict(arr[i])
                it["seq"] = len(ordered)
                ordered.append(it)
    return ordered


def ensure_recipes(conn):
    # seq PRIMARY KEY oldugu icin INSERT OR IGNORE, paket ekleme/cikarma
    # gibi seq kaymalarinda yeni receteleri sessizce atlar (sayi senkronu
    # bozulur). Bu yuzden id bazli tam senkron: stale satirlari sil,
    # mevcutlari gecici negatif seq ile tasi, final seq'e ata, eksikleri
    # ekle. uses/last_* istatistikleri id uzerinden korunur; tum degisiklik
    # tek commit ile atomik uygulanir.
    built = build_recipes()
    by_id = {r["id"]: r for r in built}
    existing_ids = {row[0] for row in conn.execute("SELECT id FROM research_recipes")}
    stale_ids = existing_ids - set(by_id)
    if stale_ids:
        conn.executemany(
            "DELETE FROM research_recipes WHERE id=?",
            [(i,) for i in stale_ids],
        )
    for rid in existing_ids & set(by_id):
        r = by_id[rid]
        conn.execute(
            "UPDATE research_recipes SET seq=?,pack=?,lang=?,hl=?,engine=?,site=?,query=?,params=? WHERE id=?",
            (
                -1 - r["seq"],
                r["pack"],
                r["lang"],
                r["hl"],
                r["engine"],
                r["site"],
                r["query"],
                r["params"],
                rid,
            ),
        )
    for r in built:
        if r["id"] in existing_ids:
            conn.execute(
                "UPDATE research_recipes SET seq=? WHERE id=?",
                (r["seq"], r["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO research_recipes(seq,id,pack,lang,hl,engine,site,query,params) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    r["seq"],
                    r["id"],
                    r["pack"],
                    r["lang"],
                    r["hl"],
                    r["engine"],
                    r["site"],
                    r["query"],
                    r["params"],
                ),
            )
    conn.commit()
    return conn.execute("SELECT COUNT(*) c FROM research_recipes").fetchone()["c"]


def google_url(hl, query, fresh=False):
    u = "https://www.google.com/search?q=" + quote(query) + "&num=30&hl=" + hl
    if fresh:
        u += "&tbs=qdr:m"
    return u


def take_batch(conn, count=None, pack=None):
    ensure_recipes(conn)
    count = int(count or config.CONFIG["research"].get("default_batch_size", 5))
    now_s = config.now_iso()
    batch_id = config.now().strftime("%Y%m%d-%H%M%S")

    # Komple Paket #4: 429/captcha sogumasindaki motorlari (orn. google) otomatik arka plana alip temiz motorlara (websearch vb.) dondur
    blocked_engines = set()
    try:
        from . import efficiency

        sh = efficiency.get_source_health(conn)
        blocked_engines = {str(x).lower() for x in (sh.get("blocked_sources") or [])}
    except Exception:
        blocked_engines = set()

    if pack:
        if pack not in PACKS:
            raise ValueError(f"Bilinmeyen paket: {pack}. Gecerli: {', '.join(PACKS)}")
        rows_all = conn.execute(
            "SELECT seq, engine FROM research_recipes WHERE pack=? ORDER BY seq", (pack,)
        ).fetchall()
        seqs = [r["seq"] for r in rows_all]
        eng_by_seq = {r["seq"]: str(r["engine"] or "").lower() for r in rows_all}
        if not seqs:
            return {
                "ok": True,
                "batch_id": batch_id,
                "count": 0,
                "items": [],
                "save_file": f"inbox/batch-{batch_id}.txt",
                "pack": pack,
            }
        key = "research_cursor:" + pack
        cursor = int(db.get_state(conn, key, 0) or 0) % len(seqs)
        ordered = [seqs[(cursor + k) % len(seqs)] for k in range(len(seqs))]
        if blocked_engines:
            clean = [sq for sq in ordered if eng_by_seq.get(sq) not in blocked_engines]
            dirty = [sq for sq in ordered if eng_by_seq.get(sq) in blocked_engines]
            chosen_seqs = (clean + dirty)[: min(count, len(seqs))]
        else:
            chosen_seqs = ordered[: min(count, len(seqs))]
        db.set_state(conn, key, (cursor + len(chosen_seqs)) % len(seqs))
    else:
        rows_all = conn.execute(
            "SELECT seq, engine FROM research_recipes ORDER BY seq"
        ).fetchall()
        seqs = [r["seq"] for r in rows_all]
        eng_by_seq = {r["seq"]: str(r["engine"] or "").lower() for r in rows_all}
        if not seqs:
            return {
                "ok": True,
                "batch_id": batch_id,
                "count": 0,
                "items": [],
                "save_file": f"inbox/batch-{batch_id}.txt",
                "pack": None,
            }
        cursor = int(db.get_state(conn, "research_cursor", 0) or 0) % len(seqs)
        ordered = [seqs[(cursor + k) % len(seqs)] for k in range(len(seqs))]
        if blocked_engines:
            clean = [sq for sq in ordered if eng_by_seq.get(sq) not in blocked_engines]
            dirty = [sq for sq in ordered if eng_by_seq.get(sq) in blocked_engines]
            chosen_seqs = (clean + dirty)[: min(count, len(seqs))]
        else:
            chosen_seqs = ordered[: min(count, len(seqs))]
        db.set_state(conn, "research_cursor", (cursor + len(chosen_seqs)) % len(seqs))
    items = []
    ids = []
    for sq in chosen_seqs:
        r = conn.execute("SELECT * FROM research_recipes WHERE seq=?", (sq,)).fetchone()
        fresh = "fresh" in (r["params"] or "")
        pk = PACKS.get(r["pack"], {})
        region = pk.get("region_hint", "")
        item = {
            "seq": r["seq"],
            "id": r["id"],
            "pack": r["pack"],
            "lang": r["lang"],
            "hl": r["hl"],
            "engine": r["engine"],
            "site": r["site"] or "",
            "fresh": fresh,
            "query": r["query"],
            "region": region,
            "line_prefix": f"{r['lang']}|{r['engine']}{('-' + r['site']) if r['site'] else ''}|{region}|{r['query']}|{batch_id}|",
        }
        if r["engine"] == "google":
            item["url"] = google_url(r["hl"], r["query"], fresh)
        else:
            item["url"] = None
            item["instruction"] = "websearch araci ile ara: " + r["query"]
        items.append(item)
        ids.append(r["id"])
        conn.execute(
            "UPDATE research_recipes SET uses=uses+1, last_used_at=? WHERE seq=?",
            (now_s, sq),
        )
    save_file = f"inbox/batch-{batch_id}.txt"
    db.set_state(
        conn,
        "last_research_batch",
        {"batch_id": batch_id, "pack": pack, "ids": ids, "ts": now_s},
    )
    conn.commit()
    try:
        with open(config.rel_path("research_log"), "a", encoding="utf-8") as f:
            import json

            f.write(
                json.dumps(
                    {"ts": now_s, "batch_id": batch_id, "pack": pack, "ids": ids},
                    ensure_ascii=False,
                )
                + "\n"
            )
    except Exception:
        pass
    core_event_safe(
        conn,
        "research_take",
        f"Arastirma partisi alindi: {batch_id} ({len(items)} sorgu)",
        {"batch_id": batch_id, "pack": pack, "ids": ids, "save_file": save_file},
    )
    conn.commit()
    return {
        "ok": True,
        "batch_id": batch_id,
        "pack": pack,
        "count": len(items),
        "save_file": save_file,
        "blocked_engines_avoided": sorted(blocked_engines),
        "items": items,
    }


def core_event_safe(conn, type_, message, data=None):
    # dongusel importu onlemek icin gec yukleme
    from . import core

    core.event(conn, type_, message, data)


def research_stats(conn):
    ensure_recipes(conn)
    rows = conn.execute(
        "SELECT pack, COUNT(*) n, COALESCE(SUM(uses),0) u, MAX(last_used_at) last FROM research_recipes GROUP BY pack ORDER BY pack"
    ).fetchall()
    total = conn.execute(
        "SELECT COUNT(*) c, COALESCE(SUM(uses),0) u FROM research_recipes"
    ).fetchone()
    out = {
        "total_recipes": total["c"],
        "total_uses": total["u"],
        "cursor": db.get_state(conn, "research_cursor", 0),
        "last_batch": db.get_state(conn, "last_research_batch"),
        "packs": [
            {
                "pack": r["pack"],
                "title": PACKS.get(r["pack"], {}).get("title", r["pack"]),
                "recipes": r["n"],
                "uses": r["u"],
                "last_used_at": r["last"],
                "language": PACKS.get(r["pack"], {}).get("languages", ""),
                "file": PACKS.get(r["pack"], {}).get("file", r["pack"] + ".txt"),
            }
            for r in rows
        ],
    }
    return out


def render_agent_prompt(pack, outbox_file=None, agent_name=None, token=None, conn=None, compact=False):
    if pack not in PACKS:
        raise ValueError(f"Bilinmeyen paket: {pack}. Gecerli: {', '.join(PACKS)}")
    p = PACKS[pack]
    inbox_dir = str(config.rel_path("inbox"))
    if outbox_file:
        of = Path(outbox_file)
        out_file = str(of if of.is_absolute() else (config.ROOT / of))
    else:
        out_file = str(config.rel_path("inbox") / p["file"])

    # Round 5 Madde 8: Prefix-cache dostu kompakt mod (-%70+ token, tum 19 pakette birebir ayni statik on-ek!)
    if compact:
        from . import efficiency, token_economy

        static_rules = (
            "ROL: HajjBot arastirma alt-ajani (can_touch_wa_tab=False, can_heal=False, max_turn=240s).\n"
            "KURALLAR (DEGISMEZ ON-EK, R22):\n"
            "1) KAPSAM (TR-ONLY): SADECE Turkce/Turkiye Islami (Kur'an, hatim, mukabele, ayet, hadis, tefsir, dua, zikir, salavat, sohbet, cami, diyanet, dini) VEYA Umre VEYA Hac gruplari (dogrudan/dolayli). Turkce Islami/Kuran/ayet/dua gruplarini SAKIN ELEME!\n"
            "2) MOTOR ROTASYONU: `websearch` sogumadaysa (429) ATLA! Once `wa.ps1 tr-discovery run --write-outbox` + Chrome non-WA `tr-research-browse` sekmesinde Google (`site:facebook.com`, `site:youtube.com`, kuran/dua/umre/hac) + TR dini dizinler (`whatsappgruplari.com/kategori/din/`, `kanallarim.com/kategori/din/`, `addwats.com/kategori/din/`) kullan; ecosia/startpage/watmes KULLANMA.\n"
            "3) WA/wa-join/kullanici sekmelerine ASLA dokunma; yeni non-WA sekme acarsan <=1 sekme acip is bitince kapat.\n"
            "4) Outbox'a yazmadan once `hajjbot_check_codes` / `wa.ps1 check-codes` ile on-dedupe yap; whatsapp.com/channel/, spam/webinar/forex/yabanci-dil ele.\n"
            "5) Cikti kanonik satir: `dil|kaynak|bolge|site|ipucu|KOD1,KOD2` (URL-ilk format da kayipsiz desteklenir; kod yoksa bos dosya).\n"
            "6) FINALLY: mutlaka `wa.ps1 agent finish <ajan> --token <t> --status done|error --summary '<N kod>'` cagir; kisa 1-2 satir ozet ver."
        )
        own_c = conn is None
        c = conn or db.connect()
        rotated_terms = []
        try:
            from . import query_intel

            sh = efficiency.get_source_health(c)
            bp = efficiency.research_backpressure_status(c)
            rot = query_intel.select_rotated_recipes(c, pack, limit=6, consume=True)
            rotated_terms = [
                f"{r['query']}" + (f" ({r['engine']})" if r.get("engine") else "")
                for r in rot
                if r.get("query")
            ]
        except Exception:
            sh = efficiency.get_source_health(c)
            bp = efficiency.research_backpressure_status(c)
        finally:
            if own_c:
                c.close()
        blocked = sh.get("blocked_sources") or []
        clean_rec = [s for s in (sh.get("recommended") or []) if s not in blocked][:5]
        terms_short = ", ".join(rotated_terms[:6] if rotated_terms else (p.get("terms") or [])[:6])
        ws_short = " | ".join((p.get("websearch_terms") or [])[:4])
        dyn_lines = [
            f"PAKET: {pack} ({p['title']}) | Dil: {p['languages']} | Bolge: {p['region_hint']}",
            f"SITELER: {', '.join(p.get('sites') or ['websearch'])}",
            f"TERIMLER: {terms_short}",
            f"WEBSEARCH: {ws_short}",
            f"SOGUMA(ATLA): {', '.join(blocked) if blocked else 'yok'} | TEMIZ: {', '.join(clean_rec)}",
            f"GERI-BASINC: {'AKTIF(TR-aclikta 1 non-WA browse sekmesi SERBEST, websearch 429 atla)' if bp.get('throttled') else 'normal'}",
            f"OUTBOX: {out_file}",
        ]
        if agent_name and token:
            dyn_lines.append(f"AJAN: {agent_name} | TOKEN: {token}")
        return token_economy.build_cache_friendly_prompt(static_rules, "\n".join(dyn_lines))["prompt"]

    tpl_path = config.rel_path("agent_prompt")
    tpl = tpl_path.read_text(encoding="utf-8")
    terms = "\n".join(
        "  - " + t for t in (p.get("terms") or []) + p.get("websearch_terms", [])
    )
    sites = (
        "\n".join("  - " + s for s in (p.get("sites") or []))
        or "  - (site kisitlamasi yok; websearch araci)"
    )
    repl = {
        "{PACK}": pack,
        "{PACK_TITLE}": p["title"],
        "{LANGUAGES}": p["languages"],
        "{OUT_FILE}": out_file,
        "{INBOX_DIR}": inbox_dir,
        "{TERMS}": terms,
        "{SITES}": sites,
        "{METHODS}": p["methods"],
        "{REGION_HINT}": p["region_hint"],
        "{WEBSEARCH_TERMS}": ", ".join(p.get("websearch_terms", [])),
    }
    for k, v in repl.items():
        tpl = tpl.replace(k, v)

    # Round 3 Madde 8: Canli 429/captcha soguma, temiz alternatif kaynaklar ve join kalite geri bildirimini dogrudan prompt'a enjekte et!
    try:
        from . import efficiency

        own_c = conn is None
        c = conn or db.connect()
        try:
            sh = efficiency.get_source_health(c)
            bp = efficiency.research_backpressure_status(c)
            qfb = efficiency.recent_quality_feedback(limit=5)
        finally:
            if own_c:
                c.close()
        blocked = sh.get("blocked_sources") or []
        clean_rec = [s for s in (sh.get("recommended") or []) if s not in blocked][:6]
        bad_q = [x["source"] for x in (qfb.get("top_rejected_sources") or [])[:4]]
        live_lines = ["\n\n## CANLI KAYNAK SAGLIGI & ROTASYON (OTOMATIK ENJEKSIYON, v2.15)"]
        if blocked:
            live_lines.append(
                "- **SOGUMADA (429/CAPTCHA) — BU MOTORLARI ATLA:** " + ", ".join(blocked)
            )
        else:
            live_lines.append("- Sogumada olan motor yok; tum kaynaklar acik.")
        if clean_rec:
            live_lines.append(
                "- **ONCELIKLI TEMIZ KAYNAKLAR (MOTOR + SOSYAL):** " + ", ".join(clean_rec)
            )
        if bad_q:
            live_lines.append(
                "- **YUKSEK SPAM/ILGISIZ REDDI VEREN KAYNAKLAR (DIKKAT):** " + ", ".join(bad_q)
            )
        if bp.get("throttled"):
            live_lines.append(
                f"- **KUYRUK/429 GERI-BASINCI AKTIF** ({'; '.join(bp.get('reasons') or [])}): "
                "Chrome'da yeni sekme ACMA, yalniz hizli ve taze 1-2 alternatif kaynak dene, 0 kod ise kisa ozetle bitir."
            )
        tpl = tpl + "\n".join(live_lines)
    except Exception:
        pass

    if agent_name and token:
        wa = str(config.ROOT / "scripts" / "wa.ps1")
        footer = (
            "\n\n## AJAN KAYDI (ZORUNLU)\n"
            f"- Ajan adi: `{agent_name}` · token: `{token}`\n"
            f'- Calisirken en az bir kez ve bitirince: `& "{wa}" agent hb {agent_name} --token {token} --task "kisa durum"`\n'
            f'- Bitirince (cikti dosyasini yazdiktan SONRA): `& "{wa}" agent finish {agent_name} --token {token} --status done --summary "<N kod, M gecerli>"`\n'
            f'- Hata olursa: `& "{wa}" agent finish {agent_name} --token {token} --status error --summary "<kisa hata>"`\n'
            "- Ciktiyi SADECE sana verilen outbox dosyasina yaz; eski `inbox\\agent-*.txt` dosyalarina yazma.\n"
        )
        tpl = tpl + footer
    return tpl


def render_topic_agent_prompt(topic_slug, outbox_file=None, agent_name=None, token=None, conn=None):
    """Round 4 E1/E2: Herhangi bir kayitli konu (turkiye-genel, butce, emlak veya ozel konu) icin hazir arastirma ajani promptu uretir."""
    from . import efficiency, topics

    t = topics.get_topic(topic_slug)
    if not t:
        raise ValueError(f"Kayitli konu bulunamadi: {topic_slug!r}")
    built = topics.build_topic_recipes(t["slug"])
    of = outbox_file or str(config.ROOT / "inbox" / "outbox" / f"topic-{t['slug']}.txt")
    terms_txt = "\n".join("  - " + x for x in (t.get("search_terms") or []))
    sites_txt = "\n".join("  - " + x for x in (t.get("sites") or []))
    bonus_txt = ", ".join(b["name"] for b in (t.get("bonus_signals") or [])) or "standart"

    own_c = conn is None
    c = conn or db.connect()
    try:
        sh = efficiency.get_source_health(c, topic=t["slug"])
        bp = efficiency.research_backpressure_status(c)
    finally:
        if own_c:
            c.close()

    blocked = sh.get("blocked_sources") or []
    clean_rec = [s for s in (sh.get("recommended") or []) if s not in blocked][:6]

    lines = [
        f"Sen HajjBot konu-agnostik arastirma ajanisin. Aktif konu: **{t['title']}** (`{t['slug']}`).",
        f"Aciklama: {t.get('description') or '-'}",
        f"Diller: {', '.join(t.get('languages') or ['tr'])} | Bolgeler: {', '.join(t.get('regions') or ['Türkiye'])}",
        "",
        "## ARAMA TERIMLERI",
        terms_txt,
        "",
        "## ONCELIKLI SITELER / KANALLAR",
        sites_txt,
        "",
        "## KONU KALITE KAPISI & BONUS SINYALLER",
        f"- Zorunlu anahtar deseni: `{t['positive_pattern'][:180]}`",
        f"- Bonus sinyaller: {bonus_txt}",
        f"- Haric tutulanlar: `{t.get('exclude_pattern') or 'global spam'}`",
        "",
        "## CANLI KAYNAK SAGLIGI & ROTASYON (KONU-BAZLI, v2.16)",
        f"- Sogumada (429/captcha) — ATLA: {', '.join(blocked) if blocked else 'yok'}",
        f"- Oncelikli temiz kaynaklar: {', '.join(clean_rec)}",
        f"- Geri-basinc: {'AKTIF (yeni Chrome sekmesi ACMA, yalniz websearch)' if bp.get('throttled') else 'normal'}",
        "",
        "## CALISMA KURALLARI",
        "- ONCE `websearch` kullan; toplam non-WA sekme >=4 ise Chrome sekmesi ACMA; WA sekmesine ASLA dokunma.",
        "- Outbox'a yazmadan once `wa.ps1 check-codes` ile on-dedupe yap.",
        f"- Cikti dosyasi: `{of}` — kanonik satir: `{(t.get('languages') or ['tr'])[0]}|kaynak|{(t.get('regions') or ['Türkiye'])[0]}|site|ipucu|KOD1,KOD2`",
        f"- Dinamik uretilen recete sayisi: {built['count']} adet.",
    ]
    if agent_name and token:
        wa = str(config.ROOT / "scripts" / "wa.ps1")
        lines += [
            "",
            "## AJAN KAYDI (ZORUNLU)",
            f"- Ajan: `{agent_name}` · token: `{token}`",
            f'- Bitirince: `& "{wa}" agent finish {agent_name} --token {token} --status done --summary "<N kod, M gecerli>"`',
        ]
    return "\n".join(lines) + "\n"


def claim_research_batch(
    conn,
    max_slots=None,
    priority_packs=("tr-hac-umre", "tr-balkan"),
    compact=True,
    write_prompt_files=True,
    inline_prompts=False,
    note="claim-batch",
    lease=None,
):
    """Round 5 EK: Tek cagrilik Claim + Spawn Tur Birlestirme (Arastirma Koordinatoru #1 token surucusu icin -%98 baglam!).

    Tek bir <1.2 KB JSON ciktisi ile:
    1) STOP-COORDINATOR.txt + bus inbox okunmamis sayisini denetler,
    2) Dinamik geri-basinc (recommended_concurrency) sinirini uygular,
    3) Oncelikli paketlerden (tr-hac-umre, tr-balkan) baslayarak musait paketleri kilitler,
    4) Her paket icin KV-cache dostu kompakt promptu (-%81) logs/prompts/<pack>.md dosyasina yazar
       (ve SHA-256 ozetini doner — boylece 6 x 7.7 KB = 46 KB prompt Koordinator baglamina ASLA girmez!).
    """
    import hashlib
    from . import agent_bus, agents as agents_mod, efficiency

    stop_file = config.ROOT / "STOP-COORDINATOR.txt"
    if stop_file.exists():
        return {
            "ok": True,
            "stopped": True,
            "reason": "stop_coordinator_active",
            "claimed_count": 0,
            "items": [],
        }

    inbox_unread = 0
    try:
        inbox_unread = int((agent_bus.read_inbox("ARASTIRMA", limit=10) or {}).get("unread_count") or 0)
    except Exception:
        pass

    bp = efficiency.research_backpressure_status(conn)
    rec_cap = max(1, int(bp.get("recommended_concurrency") or 1))
    try:
        from .agents_r11 import arastirma as _ar_mod

        sb = _ar_mod.smart_spawn_budget(conn)
        if sb.get("ok") and int(sb.get("recommended_max_concurrency") or 0) > rec_cap:
            rec_cap = int(sb["recommended_max_concurrency"])
    except Exception:
        pass
    req_slots = int(max_slots) if max_slots is not None else rec_cap
    slot_cap = max(1, min(req_slots, rec_cap))

    # Mevcut calisan research-* sayisi
    agents_mod.ensure_agents(conn)
    now = config.now()
    running_now = 0
    for r in conn.execute("SELECT key FROM state WHERE key LIKE 'agent_lock:research-%'").fetchall():
        lk = db.get_state(conn, r["key"], None)
        if lk and not agents_mod._lease_expired(lk, now):
            running_now += 1
    free_slots = max(0, slot_cap - running_now)

    if free_slots <= 0:
        return {
            "ok": True,
            "stopped": False,
            "reason": "research_backpressure_throttled" if bp.get("throttled") else "slots_full",
            "running_now": running_now,
            "slot_cap": slot_cap,
            "throttled": bool(bp.get("throttled")),
            "inbox_unread": inbox_unread,
            "claimed_count": 0,
            "items": [],
        }

    claimed_raw = []
    # 1) Once oncelikli paketleri dene (orn. tr-hac-umre, tr-balkan) — research_policy'ye tam uyumlu!
    pol = agents_mod.get_research_policy(conn)
    allowed_set = set(pol.get("allowed_packs") or [])
    for pk in (priority_packs or ()):
        if len(claimed_raw) >= free_slots:
            break
        if pk not in PACKS:
            continue
        if allowed_set and pk not in allowed_set:
            continue
        ag_name = "research-" + pk
        res = agents_mod.acquire(
            conn,
            ag_name,
            lease,
            note=note or "claim-batch",
            task=f"araştırma: {pk}",
        )
        if res.get("claimed"):
            run_id = res["run_id"]
            outbox = f"inbox/outbox/{ag_name}__{run_id}.txt"
            res.update(
                {
                    "pack": pk,
                    "agent": ag_name,
                    "outbox_file": outbox,
                    "outbox_abs": str(config.ROOT / outbox),
                }
            )
            claimed_raw.append(res)

    # 2) Kalan bos slotlari round-robin doldur
    while len(claimed_raw) < free_slots:
        nxt = agents_mod.next_research_agent(
            conn, note=note or "claim-batch", lease=lease, enforce_backpressure=True
        )
        if not nxt.get("claimed"):
            break
        claimed_raw.append(nxt)

    prompts_dir = config.ROOT / "logs" / "prompts"
    if write_prompt_files and claimed_raw:
        prompts_dir.mkdir(parents=True, exist_ok=True)

    items = []
    total_prompt_chars = 0
    for c in claimed_raw:
        pk = c["pack"]
        ag_name = c["agent"]
        tok = c["token"]
        ob = c["outbox_file"]
        ptxt = render_agent_prompt(
            pk, outbox_file=ob, agent_name=ag_name, token=tok, conn=conn, compact=bool(compact)
        )
        psha = hashlib.sha256(ptxt.encode("utf-8", errors="ignore")).hexdigest()[:12]
        total_prompt_chars += len(ptxt)
        pfile = None
        if write_prompt_files:
            pf = prompts_dir / f"{pk}.md"
            pf.write_text(ptxt, encoding="utf-8")
            pfile = str(pf)
        entry = {
            "pack": pk,
            "agent": ag_name,
            "token": tok,
            "run_id": c.get("run_id"),
            "outbox_file": ob,
            "prompt_file": pfile,
            "prompt_sha256": psha,
            "prompt_chars": len(ptxt),
        }
        if inline_prompts:
            entry["prompt"] = ptxt
        items.append(entry)

    return {
        "ok": True,
        "stopped": False,
        "compact": bool(compact),
        "running_now": running_now,
        "slot_cap": slot_cap,
        "throttled": bool(bp.get("throttled")),
        "blocked_engines": bp.get("blocked_core_engines") or [],
        "inbox_unread": inbox_unread,
        "claimed_count": len(items),
        "total_prompt_chars_written": total_prompt_chars,
        "items": items,
    }

