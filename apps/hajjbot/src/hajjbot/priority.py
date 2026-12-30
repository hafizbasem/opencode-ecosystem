# -*- coding: utf-8 -*-
"""Kuyruk onceliklendirme motoru (P1, v2.11).

pending_check adaylarini su boyutlara gore skorlar:
1. Dil onceligi (config.json -> queue_priority.lang_weights)
2. Tazelik (son 24s / 72s / 7g icinde dogrulanmis/bulunmus linkler daha az expired verir)
3. Ilgililik & sohbet acikligi ipucu (Hac/Umre anahtar kelimeleri +, topluluk/kanal/duyuru -)
4. Kaynak tarihsel basari verimi (source bazli joined+requested orani)
5. Dil cesitliligi (tek partide ayni dilden ust uste en fazla max_same_lang_per_batch)
"""

import html as _html
import json
import os
import re
import time
import unicodedata
from . import config

_LEXICON_CACHE = None


def _load_shared_lexicon():
    global _LEXICON_CACHE
    if _LEXICON_CACHE is not None:
        return _LEXICON_CACHE
    lex_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "config",
        "tr_classifier_lexicon.json",
    )
    try:
        with open(lex_path, "r", encoding="utf-8") as f:
            _LEXICON_CACHE = json.load(f)
    except Exception:
        _LEXICON_CACHE = None
    return _LEXICON_CACHE


def _strip_wa_ui_noise_py(text):
    s = _html.unescape(str(text or ""))
    low = s.lower()
    for marker in (
        "click here for group info",
        "click here for contact info",
        "tap here for group info",
        "grup bilgisi için dokunun",
        "grup bilgisi icin dokunun",
        "grup bilgisi için tıklayın",
        "grup bilgisi icin tiklayin",
        "click here for group i",
    ):
        pos = low.find(marker)
        if pos >= 0:
            s = s[:pos]
            break
    return s.strip()


def _fold_tr_unified(text):
    cleaned = _strip_wa_ui_noise_py(text)
    nfkc = unicodedata.normalize("NFKC", cleaned)
    out = []
    prev_space = True
    trans = {
        "İ": "i", "I": "i", "ı": "i", "î": "i", "Î": "i",
        "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g",
        "ö": "o", "Ö": "o", "ş": "s", "Ş": "s",
        "ü": "u", "Ü": "u", "û": "u", "Û": "u",
        "â": "a", "Â": "a",
    }
    for ch in nfkc:
        if ch in ("\u0307", "'", "’", "`", "´"):
            continue
        if ch in trans:
            c = trans[ch]
        elif ch.isalnum():
            c = ch.lower()[0]
        else:
            c = " "
        if c == " ":
            if not prev_space:
                out.append(" ")
                prev_space = True
        else:
            out.append(c)
            prev_space = False
    if out and out[-1] == " ":
        out.pop()
    return "".join(out)


def _has_foreign_non_latin_script_py(text):
    cyr = ara = oth = 0
    for ch in str(text or ""):
        cp = ord(ch)
        if 0x0400 <= cp <= 0x04FF:
            cyr += 1
        elif (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F) or (0x08A0 <= cp <= 0x08FF):
            ara += 1
        elif (0x0900 <= cp <= 0x09FF) or (0x0D00 <= cp <= 0x0D7F) or (0x4E00 <= cp <= 0x9FFF):
            oth += 1
    if cyr >= 2:
        return "cyrillic_script"
    if ara >= 3:
        return "arabic_urdu_script"
    if oth >= 2:
        return "other_non_latin_script"
    return None

_YIELD_CACHE = {}  # db_key -> (data_version, monotonic_ts, map)

DEFAULT_LANG_WEIGHTS = {
    "tr": 30,
    "ar": 22,
    "en": 18,
    "id": 12,
    "ur": 12,
    "fr": 10,
    "ru": 10,
    "bn": 8,
    "hi": 8,
    "ms": 8,
    "ml": 8,
    "mul": 10,
}

POSITIVE_RE = re.compile(
    r"(hac|umre|hajj|umrah|mekke|medine|makkah|madinah|haramain|kaaba|kabe|ravza|"
    r"حج|عمرة|عمره|مكة|المدينة|الحرمين|عمرہ|حجاج|معتمرين|umroh|haji|"
    r"kutsal topraklar|kutsal|tavaf|ihram|haremeyn|zemzem|suudi|arabistan|cidde|jeddah|kafile)",
    re.IGNORECASE,
)
NEGATIVE_RE = re.compile(
    r"(community|topluluk|announcement|duyuru|broadcast|channel|kanal|"
    r"only\s*admins|news\s*update|promo|discount|shop|store|betting|crypto|forex)",
    re.IGNORECASE,
)

# Round 7: TR-only claim filtresi (ad sinyali lang alanindan BAGIMSIZ degerlendirilir!)
ARABIC_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]{3,}")
OTHER_NON_LATIN_RE = re.compile(
    r"[\u0400-\u04FF\u0900-\u09FF\u0980-\u09FF\u0D00-\u0D7F\u4E00-\u9FFF]{3,}"
)
NON_TR_ID_MS_NAME_RE = re.compile(
    r"\b(?:pasar|jual\s*beli|umroh|jemaah|jamaah|jama['’]?ah|kbih|manasik|ruang\s*sharing|"
    r"bawwabatul|pakej|mutawwif|syahab\s*trans|tasreh\s*raudhah|sofwah\s*tour|"
    r"andalusia\s*ipoh|ipoh|selangor|malaysia|jakarta|surabaya|bandung|jogja|"
    r"pesantren|ustadz|berkah|murah|wisata|layanan|mandiri|pengalaman|berbagi|"
    r"rombongan|keberangkatan)\b",
    re.IGNORECASE,
)
NON_TR_ID_MS_HINT_RE = re.compile(
    r"\b(?:pasar\s*umroh|jual\s*beli|bawwabatul|ruang\s*sharing|umroh\s*mandiri|kbih)\b",
    re.IGNORECASE,
)
NON_TR_FOREIGN_NAME_RE = re.compile(
    r"(?:\bsessions?\s+arabe\b|[àá]\s+medine\b|\bann[eé]e\s+scolaire\b|\bvente\s+et\s+r[eé]parations?\b|"
    r"\btetor\b|\bshqip|\bluaneshat\b|\blahore\b|\bkhandwa\b|\bjamshedpur\b|\bkarachi\b|\bislamabad\b|"
    r"\bmumbai\b|\bdelhi\b|\bosun\b|\bedeland\b|\bsecurity\s+shifts\b|\bannouncements?\b|"
    r"\binfo\s+ticket\b|\bvisit\s+tour\s+global\b|\blight\s+agency\b|\bmoraa\b|"
    r"\bhajj\s+training\b|\bsupport\s+group\b|\bconfirmed\s+hajj\b|\bpilgrims?\b)",
    re.IGNORECASE,
)
TR_OFF_TOPIC_NOISE_RE = re.compile(
    r"(?:\bsatran[çc]\b|\b[öo]tv\b|\bara[çc]\s+al[ıi]m\b|\bayakkab[ıi]c|\bjandarma\b|\buzman\s+erba[şs]\b|"
    r"\bodt[üu]\b|\bfrekans\b|\bmaarif\s+s[öo]yle[şs]i|\blastik[çc]i\b|\bbal[ıi]k[çc][ıi]l[ıi]k\b|"
    r"\bs[ıi]layolu\b|\bsilayolu\b|\bart[ıi]k\s+de[ğg]il\b|\bturg[öo]n\b|\bduyuru\s+20\d\d\b|"
    r"\bwebinar\b|\bmove\s+abroad\b|\bfree\s+webinar\b|\bforex\b|\bkripto\b|\bcrypto\b|\bbahis\b|"
    r"\bson\s+dakika\b|\bmedyascope\b|\bgazete\b|\bges[ùu]\b|\bjesus\b|\bhristiyan\b|\bkilise\b)",
    re.IGNORECASE,
)
TR_REGION_RE = re.compile(
    r"(?:^|[\s,;/|()-])(?:tr|t[üu]rkiye|turkiye|turkey|az|azerbaycan)(?:$|[\s,;/|()-])",
    re.IGNORECASE,
)
TR_HAC_UMRE_NAME_RE = re.compile(
    r"(?:\bhac(?:c|ı|ca|da|dan|ta|tan|lar|ılar)?\b|\bumre(?:ci|ye|si|nin|de|den|ler|leri)?\b|"
    r"\bumrapro\b|\bmekke\b|\bmedine\b|kutsal\s*toprak|\bkafile(?:si|leri)?\b|\btavaf\b|"
    r"\bharemeyn\b|\bharameyn\b|\bdiyanet\b|\bhicaz\b|\bkabe\b|\bihram\b|\bzemzem\b|\bravza\b|\bnusuk\b)",
    re.IGNORECASE,
)
# Round-21 E4 + Round-22 F16: Turkce / Turkiye Islami gruplar (dogrudan veya dolayli Islami/Umre/Hac baglantili)
TR_ISLAMIC_NAME_RE = re.compile(
    r"(?:\bislam[iîı]?(?:yet)?\b|\b[kg]ur['’]?an(?:[ıi]|a|da)?\b|\bhad(?:is|ees)(?:ler|i)?\b|\btefsir\b|"
    r"\bdua(?:lar|sı|si)?\b|\bzikir(?:ler)?\b|\bnamaz\b|\bm[üu]ft[üu]l[üu][ğg][üu]?\b|"
    r"\btasavvuf\b|\bramazan\b|\bkandil\b|\bmevlid\b|\bvaaz\b|\bfetva\b|\bmedrese\b|"
    r"\bhaf[ıi]z(?:l[ıi]k)?\b|\bakaid\b|\bf[ıi]k[ıi]h\b|\bsiyer\b|\bilim\s*(?:meclisi|sohbet|halkas[ıi]|grubu)?\b|"
    r"\bhatim\b|\bmukabele\b|\bmeal\b|\bmesci[dt]\b|\bkud[üu]s\b|\baksa\b|\bsalavat\b|"
    r"\btevhid\b|\behli\s*s[üu]nnet\b|\bcamii?\b|\bin[şs]allah\b|\bpeygamber\b|\bsahabe\b|"
    r"\bayet(?:ler|i)?\b|\bdin[iî]\b|\bilahi(?:ler)?\b|\btecvid\b|\brisale\b|\b[üu]mmet\b|"
    r"\btesbih\b|\besma\b|\boru[çc]\b|\ballah\b|\bresul\b|\bmuhammed\b|\bm[üu]sl[üu]man\b|"
    r"\bsecde\b|\bs[üu]nnet\b|\bfetih\b|\byasin\b|\bc[üu]z\b|"
    r"\bmanevi(?:yat)?\b|\b(?:3|[üu][çc])\s*aylar\b|\bbesmele\b|\bsure\b|\bezber[i]?\b|\bdirili[şs]\b|\bgen[çc]\s*ofis\b|"
    r"\bhasbihal\b|\bhakka\b|\bfilistin\b|\bgazze\b|\bbirr\b|\bhilal(?:in)?\b|\bvak[ıi]f(?:lar)?\b|"
    r"\bhay[ıi]r\b|\binfak\b|\bsadaka\b|\bzekat\b|\bkurban\b|\biftar\b|\bsahur\b|\bezan\b|"
    r"\bimam\s*hatip\b|\bilahiyat\b|\bilmihal\b|\bensar\b|\bmuhacir\b|\bsemerkand\b|\bmenzil\b|"
    r"\bismaila[ğg]a\b|\bihh\b|\bt[üu]gva\b|\birfan\b|\bhikmet\b|\bhidayet\b|\bbereket\b|\brahmet\b|\btakva\b|\btevbe\b)",
    re.IGNORECASE,
)
# Round-21 E4: Sohbete acik grup oncelik ipuclari (tercih: sohbete acik gruplar one, duyuru/kapalilar da katilabilir!)
OPEN_CHAT_BONUS_RE = re.compile(
    r"(?:\bsohbet\b|\byard[ıi]mla[şs]ma\b|\bsoru\b|\bcevap\b|\bpayla[şs][ıi]m\b|\btart[ıi][şs]ma\b|"
    r"\bbireysel\b|\brehber[i]?\b|\bkafile(?:si)?\b|\bdan[ıi][şs]ma\b|\btecr[üu]be\b|\bdeneyim\b|"
    r"\bmuhabbet\b|\bdayan[ıi][şs]ma\b|\bbilgi\s*al[ıi][şs]veri[şs])",
    re.IGNORECASE,
)
TR_DIASPORA_UMRAH_RE = re.compile(
    r"(?:\bumrah\b|\bhajj\b|\bumre\b|\bhac\b)", re.IGNORECASE
)
TR_STRONG_CUE_RE = re.compile(
    r"(?:[çğıöşüÇĞİÖŞÜ]|\b(?:umre|bireysel|otel|konaklama|rehberi?|grubu|gurubu|kafile(?:si)?|"
    r"turizm|t[üu]rkiye|turkiye|diyanet|hicaz|kutsal|yard[ıi]mla[şs]ma|mekke|ve|yolculuk|camii?|"
    r"sohbet|in[şs]allah|k[ıi][şs]\s+umresi|m[üu]ft[üu]l[üu][ğg][üu]?|kandil|mevlid|mukabele|hatim)\b)",
    re.IGNORECASE,
)
TR_TRAVEL_OR_MOSQUE_NAME_RE = re.compile(
    r"(?:\bturizm\b|\bseyahat\b|\brezervasyon\b|\bcamii?\b|\byolculuk\b|\bbireysel\b|\brehber[i]?\b|\botel\b|\bkonaklama\b|\bvize(?:ci)?\b|\btransfer\b)",
    re.IGNORECASE,
)
TR_NOTE_HAC_RE = re.compile(
    r"(?:\bhac\b|\bhacı\b|\bumre\b|\bmekke\b|\bmedine\b|\bkafile\b|\bramazan\s+umre)",
    re.IGNORECASE,
)


NON_TR_FOREIGN_REGION_RE = re.compile(
    r"(?:indonesia|malaysia|pakistan|india|bangladesh|nigeria|egypt|misir|mısır|morocco|"
    r"algeria|france|senegal|russia|dagestan|chechnya|uzbekistan|kazakhstan|somalia|kenya)",
    re.IGNORECASE,
)


# Round-23: stilize/konfuzabl Unicode (matematiksel fraktur, small-caps, circled) normalizasyonu.
# NFKC bunlari cozmez; regex \\b sinirlari ve TR Islami/Hac anahtarlari icin Latin karsiligi uretir.
def normalize_stylized(text):
    src = unicodedata.normalize("NFKC", str(text or ""))
    out = []
    for ch in src:
        cp = ord(ch)
        if (
            (0x0250 <= cp <= 0x02AF)
            or (0x1D00 <= cp <= 0x1D7FF)
            or (0x24B6 <= cp <= 0x24E9)
            or (0x1E00 <= cp <= 0x1EFF)
        ):
            nm = unicodedata.name(ch, "")
            tok = nm.split()[-1]
            if len(tok) == 1 and tok.isascii() and tok.isalpha():
                out.append(tok.lower() if "SMALL" in nm else tok)
                continue
        out.append(ch)
    res = "".join(c for c in "".join(out) if unicodedata.category(c) != "Mn")
    # Bitisik CamelCase/TR buyuk harf gecislerinde +1 bosluk: AyetlerIsigindaIslam -> Ayetler Isiginda Islam
    return re.sub(r"(?<=[a-zçğıöşü])(?=[A-ZÇĞİÖŞÜ])", " ", res)


def evaluate_tr_triple_signal(row):
    """v6.0 Unified Parity Engine (K-29): 100% identical to Rust `hajjbot-lexicon` via `config/tr_classifier_lexicon.json`."""
    d = dict(row) if not isinstance(row, dict) else row
    name = _html.unescape(str(d.get("name") or "")).strip()
    lang = str(d.get("lang") or "").strip().lower()
    region = str(d.get("region") or "").strip()
    hint = _html.unescape(str(d.get("hint") or "")).strip()
    note = _html.unescape(str(d.get("note") or "")).strip()

    lex = _load_shared_lexicon()
    if lex:
        signals = {"name": "neutral", "lang": lang or "missing", "region": region or "missing"}
        script_kind = _has_foreign_non_latin_script_py(name)
        if script_kind:
            signals["name"] = f"negative_{script_kind}"
            return {"ok": False, "score": -100.0, "reason": f"Non-Turkish script blocked: {script_kind}", "signals": signals}

        name_norm = _fold_tr_unified(name)
        name_padded = f" {name_norm} "
        combined_norm = _fold_tr_unified(f"{name} {hint} {note}")
        combined_padded = f" {combined_norm} "
        has_tr_chars = any(c in "çÇğĞıİöÖşŞüÜ" for c in name)
        strong_spam = {
            "forex", "kripto", "crypto", "bitcoin", "binance", "bahis", "casino",
            "kumar", "webinar", "airdrop", "onlyfans", "escort", "porno",
            "sciparadigm", "arbitrase",
        }
        for bad in lex.get("spam_and_secular_blocklist", []):
            pat = f" {bad} "
            hit_name = (pat in name_padded) or (len(bad) >= 6 and bad in name_norm)
            hit_strong = (bad in strong_spam) and (pat in combined_padded)
            if hit_name or hit_strong:
                signals["name"] = f"spam:{bad}"
                return {"ok": False, "score": -100.0, "reason": f"Spam/off-topic blocked: {bad}", "signals": signals}

        for foreign in lex.get("foreign_blocklist", []):
            pat = f" {foreign} "
            if ((pat in name_padded) or (len(foreign) >= 6 and foreign in name_norm)) and not has_tr_chars:
                signals["name"] = f"foreign:{foreign}"
                return {"ok": False, "score": -80.0, "reason": f"Foreign non-TR signal: {foreign}", "signals": signals}

        tokens = name_norm.split()
        token_set = set(tokens)
        score = 0.0
        domain_hits = 0
        for phrase, weight in lex.get("primary_phrases", []):
            if f" {phrase} " in name_padded:
                score += float(weight)
                domain_hits += 1
        for stem, weight, allow_prefix in lex.get("primary_stems", []):
            if (stem in token_set) or (allow_prefix and any(t.startswith(stem) for t in tokens)):
                score += float(weight)
                domain_hits += 1
        if domain_hits > 0:
            for term, weight in lex.get("supporting_terms", []):
                if (term in token_set) or (len(term) >= 5 and any(t.startswith(term) for t in tokens)):
                    score += float(weight)

        tr_hits = 0
        if has_tr_chars:
            score += 18.0
            tr_hits += 1
        # K-55 & K-56 FIX: NEVER grant tr_hits from hardcoded lang='tr' OR English 'islamic'!
        if "islami" in token_set:
            score += 10.0
            tr_hits += 1
        for tm in lex.get("tr_markers", []):
            if (tm in token_set) or (len(tm) >= 5 and tm != "islami" and any(t.startswith(tm) for t in tokens)):
                score += 10.0
                tr_hits += 1
        if tr_hits > 0 and lang in ("tr", "az"):
            score += 6.0

        min_score = float(lex.get("min_score", 18.0))
        ok = (tr_hits > 0) and (domain_hits > 0) and (score >= min_score)
        if domain_hits > 0:
            signals["name"] = "positive_tr_islamic"
        reason = (
            f"TR+Islamic UNIFIED MATCH (score={score:.1f}, domain={domain_hits}, tr={tr_hits})"
            if ok
            else ("No Islamic/Umre/Hac term in group title" if domain_hits == 0 else ("Non-Turkish signal" if tr_hits == 0 else f"Low composite score ({score:.1f} < {min_score:.1f})"))
        )
        return {"ok": ok, "score": round(score, 1), "reason": reason, "signals": signals}

    # Fallback if lexicon file unavailable
    name = unicodedata.normalize("NFKC", name).strip()
    lang = unicodedata.normalize("NFKC", str(d.get("lang") or "")).strip().lower()
    region = unicodedata.normalize("NFKC", str(d.get("region") or "")).strip()
    hint = unicodedata.normalize("NFKC", str(d.get("hint") or "")).strip()
    note = unicodedata.normalize("NFKC", str(d.get("note") or "")).strip()

    name_norm = normalize_stylized(name)
    note_hint_norm = normalize_stylized(f"{note} {hint}")
    has_tr_hac_name = bool(TR_HAC_UMRE_NAME_RE.search(name_norm))
    has_tr_islamic_name = bool(TR_ISLAMIC_NAME_RE.search(name_norm))
    has_tr_cue = bool(TR_STRONG_CUE_RE.search(name_norm))
    has_tr_note_cue = bool(
        TR_STRONG_CUE_RE.search(note_hint_norm)
        and TR_NOTE_HAC_RE.search(note_hint_norm)
    )
    has_tr_lang = lang in ("tr", "az")
    has_tr_region = bool(TR_REGION_RE.search(region))
    has_foreign_region = bool(NON_TR_FOREIGN_REGION_RE.search(region))

    signals = {
        "name": "positive_tr_hac"
        if has_tr_hac_name
        else ("positive_tr_islamic" if has_tr_islamic_name else "neutral"),
        "lang": "tr" if has_tr_lang else (lang or "missing"),
        "region": "tr"
        if has_tr_region
        else ("foreign" if has_foreign_region else (region or "missing")),
    }
    score = 0
    if has_tr_hac_name:
        score += 50
    elif has_tr_islamic_name:
        score += 42
    if has_tr_cue:
        score += 20
    if has_tr_lang:
        score += 20
    if has_tr_region:
        score += 20
    if has_foreign_region and not (
        (has_tr_hac_name or has_tr_islamic_name) and has_tr_cue
    ):
        score -= 60

    # Kesin negatif ad/alfabe kapilari (lang='tr' olsa dahi red!)
    if ARABIC_SCRIPT_RE.search(name):
        signals["name"] = "negative_arabic_script"
        return {
            "ok": False,
            "score": -100,
            "reason": "non_tr_arabic_script",
            "signals": signals,
        }
    if OTHER_NON_LATIN_RE.search(name):
        signals["name"] = "negative_foreign_script"
        return {
            "ok": False,
            "score": -100,
            "reason": "non_tr_foreign_script",
            "signals": signals,
        }
    if NON_TR_ID_MS_NAME_RE.search(name):
        signals["name"] = "negative_id_ms_name"
        return {
            "ok": False,
            "score": -100,
            "reason": "non_tr_id_ms_name",
            "signals": signals,
        }
    if NON_TR_ID_MS_HINT_RE.search(hint) and not has_tr_hac_name:
        signals["name"] = "negative_id_ms_hint"
        return {
            "ok": False,
            "score": -80,
            "reason": "non_tr_id_ms_hint",
            "signals": signals,
        }
    if NON_TR_ID_MS_NAME_RE.search(note) and not has_tr_hac_name:
        signals["name"] = "negative_id_ms_note"
        return {
            "ok": False,
            "score": -85,
            "reason": "non_tr_id_ms_note",
            "signals": signals,
        }
    if NON_TR_FOREIGN_NAME_RE.search(name):
        signals["name"] = "negative_foreign_name"
        return {
            "ok": False,
            "score": -90,
            "reason": "non_tr_foreign_name",
            "signals": signals,
        }
    if has_foreign_region and not (has_tr_hac_name and has_tr_cue):
        return {
            "ok": False,
            "score": score,
            "reason": "non_tr_foreign_region",
            "signals": signals,
        }
    if TR_OFF_TOPIC_NOISE_RE.search(name_norm) and not (
        has_tr_hac_name or has_tr_islamic_name
    ):
        signals["name"] = "negative_off_topic_noise"
        return {
            "ok": False,
            "score": -70,
            "reason": "tr_off_topic_noise",
            "signals": signals,
        }

    # Round-21 E4: Avrupa/diaspora Turkce Umre/Hac gruplari (orn. 'Umrah Kommendes Jahr İnşallah' + notta 'kış umresi')
    if (
        TR_DIASPORA_UMRAH_RE.search(name)
        and has_tr_cue
        and has_tr_note_cue
        and not has_foreign_region
    ):
        return {
            "ok": True,
            "score": max(score, 65),
            "reason": "tr_diaspora_hac_umre",
            "signals": signals,
        }

    if not (
        has_tr_lang
        or has_tr_region
        or has_tr_hac_name
        or (has_tr_islamic_name and has_tr_cue)
    ):
        return {
            "ok": False,
            "score": score,
            "reason": "not_tr_origin",
            "signals": signals,
        }

    if has_tr_hac_name:
        if (not has_tr_lang) and (not has_tr_region):
            if not has_tr_cue:
                return {
                    "ok": False,
                    "score": score,
                    "reason": "weak_non_tr_name_cue",
                    "signals": signals,
                }
        return {"ok": True, "score": score, "reason": "tr_hac_name", "signals": signals}

    if has_tr_islamic_name and (
        has_tr_lang
        or has_tr_region
        or (
            has_tr_cue
            and lang not in ("en", "fr", "ru", "ar", "id", "ur", "bn", "hi", "ms", "ml")
        )
    ):
        return {
            "ok": True,
            "score": score,
            "reason": "tr_islamic_name",
            "signals": signals,
        }

    if (has_tr_lang or has_tr_region) and TR_TRAVEL_OR_MOSQUE_NAME_RE.search(name):
        if TR_NOTE_HAC_RE.search(f"{note} {hint}") and not NON_TR_ID_MS_NAME_RE.search(
            note
        ):
            return {
                "ok": True,
                "score": score + 15,
                "reason": "tr_travel_with_hac_note",
                "signals": signals,
            }

    # Round-22 F1: region='umre grubu' / TR notta 'umre/hac' + Turkce ad ipucu (orn. Bireyselciler icin) kurtarma
    if has_tr_lang and (
        TR_HAC_UMRE_NAME_RE.search(region) or TR_NOTE_HAC_RE.search(f"{region} {note}")
    ):
        if (
            has_tr_cue
            and not NON_TR_ID_MS_NAME_RE.search(f"{name_norm} {note_hint_norm}")
            and not TR_OFF_TOPIC_NOISE_RE.search(name_norm)
        ):
            return {
                "ok": True,
                "score": max(score, 58),
                "reason": "tr_region_umre_note",
                "signals": signals,
            }
    return {
        "ok": False,
        "score": score,
        "reason": "no_tr_hac_signal",
        "signals": signals,
    }


def classify_tr_join_candidate(row):
    """Round 7 + Round 10 K2: Bir adayin TR-only Join uygunlugunu ad+dil+bolge uclu sinyaliyle (ok, reason) doner."""
    res = evaluate_tr_triple_signal(row)
    return bool(res["ok"]), str(res["reason"])


def is_tr_join_candidate(row):
    """Round 7: TR-only Join claim filtresi icin boolean kisayol."""
    ok, _ = classify_tr_join_candidate(row)
    return ok


def _cfg():
    raw = config.CONFIG.get("queue_priority") or {}
    return {
        "enabled": raw.get("enabled", True),
        "block_off_topic": raw.get("block_off_topic", True),
        "tr_only_join": bool(raw.get("tr_only_join", False)),
        "lang_weights": raw.get("lang_weights") or DEFAULT_LANG_WEIGHTS,
        "max_same_lang_per_batch": int(raw.get("max_same_lang_per_batch", 3)),
        "stale_penalty_days": float(raw.get("stale_penalty_days", 14)),
        "expire_risk_days": float(raw.get("expire_risk_days", 7)),
    }


def queue_age_stats(conn, now=None):
    """pending_check kuyrugunun yas dagilimi ve expire risk metrikleri (F2)."""
    now = now or config.now()
    cfg = _cfg()
    risk_d = cfg["expire_risk_days"]
    stale_d = cfg["stale_penalty_days"]
    rows = conn.execute(
        "SELECT found_at, validated_at FROM groups WHERE status='pending_check'"
    ).fetchall()
    ages = []
    gt_risk = 0
    gt_stale = 0
    for r in rows:
        ts = r["validated_at"] or r["found_at"]
        dt = config.parse_iso(ts)
        if not dt:
            continue
        days = max(0.0, (now - dt).total_seconds() / 86400.0)
        ages.append(days)
        if days >= risk_d:
            gt_risk += 1
        if days >= stale_d:
            gt_stale += 1
    ages.sort()
    total = len(rows)
    oldest = round(ages[-1], 1) if ages else 0.0
    median = round(ages[len(ages) // 2], 1) if ages else 0.0
    stale_ratio = round(gt_risk / float(total), 3) if total else 0.0
    return {
        "total": total,
        "measured": len(ages),
        "oldest_days": oldest,
        "median_days": median,
        "expire_risk_days": risk_d,
        "stale_penalty_days": stale_d,
        "age_gt_risk": gt_risk,
        "age_gt_stale": gt_stale,
        "stale_ratio": stale_ratio,
        "alarm": bool(
            gt_stale >= 50 or oldest >= stale_d or (total >= 50 and stale_ratio >= 0.40)
        ),
    }


def _source_yield_map(conn):
    """Her kaynak icin tarihsel basari orani (0.0 .. 1.0) — PRAGMA data_version + 30sn onbellekli."""
    try:
        drow = conn.execute("PRAGMA database_list").fetchone()
        db_k = str(drow[2] or "") if drow else ""
        dv = int(conn.execute("PRAGMA data_version").fetchone()[0])
    except Exception:
        db_k, dv = "", -1
    now_m = time.monotonic()
    hit = _YIELD_CACHE.get(db_k)
    if hit and hit[0] == dv and (now_m - hit[1]) < 30.0:
        return hit[2]
    out = {}
    rows = conn.execute(
        "SELECT source, "
        "SUM(CASE WHEN status IN ('joined','requested') THEN 1 ELSE 0 END) ok_n, "
        "SUM(CASE WHEN status IN ('joined','requested','joined_readonly','skipped_community','expired','skipped_irrelevant','already_member','joined_community') THEN 1 ELSE 0 END) tot_n "
        "FROM groups WHERE source IS NOT NULL AND source <> '' GROUP BY source"
    ).fetchall()
    for r in rows:
        tot = int(r["tot_n"] or 0)
        if tot >= 3:
            out[r["source"]] = float(r["ok_n"] or 0) / float(tot)
    if db_k:
        _YIELD_CACHE[db_k] = (dv, now_m, out)
    return out


def score_candidate(
    row, now=None, source_yields=None, cfg=None, topic=None, outcome_model=None
):
    """Tek bir pending_check satiri icin konu-agnostik + sonuc-ogrenmeli oncelik skoru (Round 4 E1/E2/E3 + Round 5 Madde 4)."""
    now = now or config.now()
    cfg = cfg or _cfg()
    row_dict = dict(row) if not isinstance(row, dict) else row
    lang_weights = cfg["lang_weights"]
    lang = (row_dict.get("lang") or "").strip().lower()
    score = float(lang_weights.get(lang, 5))

    # Tazelik (validated_at veya found_at) — Round-22 F1/P1#6 guclendirilmis tazelik ayrismasi
    ref_ts = row_dict.get("validated_at") or row_dict.get("found_at")
    dt = config.parse_iso(ref_ts)
    if dt:
        age_h = max(0.0, (now - dt).total_seconds() / 3600.0)
        stale_h = float(cfg.get("stale_penalty_days", 14)) * 24.0
        if age_h <= 24:
            score += 30.0
        elif age_h <= 72:
            score += 18.0
        elif age_h <= 168:
            score += 8.0
        elif age_h >= stale_h * 2:
            score -= 18.0
        elif age_h >= stale_h:
            score -= 12.0
        else:
            score -= 6.0  # 7..14 gun yaslanma cezasi (taze TR adaylar her zaman onde!)

    # Konu-agnostik ilgililik + bonus sinyaller (butce indirim/fiyat, emlak sahibinden vb.) + E3 aktiflik/boyut
    name_txt = (row_dict.get("name") or "").strip()
    hint_txt = (row_dict.get("hint") or "").strip()
    combo = f"{name_txt} {hint_txt}"
    if name_txt:
        score += 4.0  # og:title dogrulanmis gercek isim bonusu

    eff_topic = str(topic or row_dict.get("topic") or "hac-umre").strip().lower()
    if eff_topic == "hac-umre":
        is_tr_islamic_hit = bool(
            name_txt
            and TR_ISLAMIC_NAME_RE.search(name_txt)
            and (lang in ("tr", "az") or TR_STRONG_CUE_RE.search(name_txt))
        )
        if name_txt and POSITIVE_RE.search(name_txt):
            score += 14.0
            if lang in ("tr", "az"):
                score += 16.0  # TR hac/umre bonusu (kalite onceligi)
        elif is_tr_islamic_hit:
            score += 14.0
            if lang in ("tr", "az"):
                score += 14.0  # Round-21 E4: TR Islami grup bonusu
        elif POSITIVE_RE.search(combo):
            score += 3.0  # anahtar yalniz arama ipucunda: zayif kanit
        elif name_txt:
            score -= 20.0  # adinda hac/umre/islami anahtari yok: ilgisiz olma ihtimali yuksek
        # Round-21 E4: Sohbete acik grup tercihi (+12 bonus); duyuru/kapali TR Islami/Umre/Hac gruplari yumusak ceza (-8) alir ama elenmez!
        if name_txt and OPEN_CHAT_BONUS_RE.search(name_txt):
            score += 12.0
        if NEGATIVE_RE.search(name_txt):
            if (lang in ("tr", "az") or TR_STRONG_CUE_RE.search(name_txt)) and (
                POSITIVE_RE.search(name_txt) or is_tr_islamic_hit
            ):
                score -= 8.0
            else:
                score -= 22.0
        # E3 + Round 10 Y4: Hac/Umre gruplarinda katilimci sayisi + son mesaj aktifligi + mesaj frekansi bonusu
        try:
            from . import topics as topics_mod

            act = topics_mod.compute_activity_score(
                member_count=row_dict.get("member_count"),
                last_message_at=row_dict.get("last_message_at"),
                messages_per_day=row_dict.get("messages_per_day"),
                now=now,
            )
            score += act["activity_bonus"]
            if (
                row_dict.get("activity_score") is not None
                and act["activity_bonus"] == 0.0
            ):
                score += max(
                    -10.0, min(18.0, float(row_dict.get("activity_score") or 0.0))
                )
        except Exception:
            pass
    else:
        from . import topics as topics_mod

        rel = topics_mod.score_topic_relevance(row_dict, topic_slug=eff_topic, now=now)
        score += float(rel.get("score_delta", 0.0))

    # Kaynak verimi
    if source_yields:
        sy = source_yields.get(row_dict.get("source") or "")
        if sy is not None:
            score += round(sy * 15.0, 2)

    # Round 9 Track C: WA-ici tarama (`whatsapp-ici`) link kalite/aktiflik sinyali
    try:
        from . import link_registry

        wq = link_registry.score_wa_scan_link(
            row_dict,
            topic=eff_topic,
            tr_only=bool(cfg.get("tr_only_join", False)),
            now=now,
        )
        if wq["is_wa_scan"]:
            score += float(wq["score_delta"])
    except Exception:
        pass

    # Round 5 Madde 4: Sonuc-ogrenmeli readonly/already_member/eski-sezon risk cezasi
    if outcome_model is not None:
        from . import outcome_learner

        oa = outcome_learner.assess_candidate(row_dict, outcome_model)
        score += float(oa.get("score_delta", 0.0))

    return round(score, 2)


def select_candidates(
    conn, cooldowns=None, limit=6, include_score=False, topic=None, tr_only=None
):
    """pending_check adaylarini aktif/verilen konuya gore onceliklendirerek sec (cooldown'dakileri atlar)."""
    limit = max(1, int(limit or 6))
    cooldowns = cooldowns or {}
    cfg = _cfg()
    eff_tr_only = cfg["tr_only_join"] if tr_only is None else bool(tr_only)
    from . import topics as topics_mod

    active_slug = (
        str(topic or topics_mod.get_active_topic(conn)["slug"]).strip().lower()
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
    sel_cols = "id,code,name,lang,region,source,hint,note,found_at,validated_at"
    if "topic" in cols:
        sel_cols += ",topic,member_count,last_message_at,activity_score"

    tr_sql_filter = ""
    if topic is not None and "topic" in cols:
        rows = conn.execute(
            f"SELECT {sel_cols} FROM groups WHERE status='pending_check' AND topic=?{tr_sql_filter} ORDER BY id ASC",
            (active_slug,),
        ).fetchall()
    elif active_slug != "hac-umre" and "topic" in cols:
        rows = conn.execute(
            f"SELECT {sel_cols} FROM groups WHERE status='pending_check' AND topic=?{tr_sql_filter} ORDER BY id ASC",
            (active_slug,),
        ).fetchall()
    elif "topic" in cols:
        rows = conn.execute(
            f"SELECT {sel_cols} FROM groups WHERE status='pending_check' AND (topic='hac-umre' OR topic IS NULL OR topic=''){tr_sql_filter} ORDER BY id ASC"
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT {sel_cols} FROM groups WHERE status='pending_check'{tr_sql_filter} ORDER BY id ASC"
        ).fetchall()
    avail = [r for r in rows if r["code"] not in cooldowns]
    # Round 9 Track C: Merkezi Link Kayit Defteri + DB attempts cift-tiklama onleme filtresi (0 duplicate click!)
    try:
        from . import link_registry

        avail, _reg_skipped = link_registry.filter_join_candidates(avail, conn=conn)
    except Exception:
        pass
    # v6.0 K-29 + K-38: Rust<->Python exact parity + known member name shield
    if eff_tr_only and active_slug == "hac-umre":
        known_norms = set()
        for mrow in conn.execute(
            "SELECT name FROM groups WHERE status IN ('joined','joined_readonly','already_member','joined_community','requested') AND COALESCE(name,'')!=''"
        ).fetchall():
            fn = _fold_tr_unified(mrow[0])
            if len(fn) >= 4:
                known_norms.add(fn)
        csv_p = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "lists",
            "kullanici-gruplari.csv",
        )
        if os.path.exists(csv_p):
            try:
                with open(csv_p, "r", encoding="utf-8", errors="ignore") as cf:
                    for i, line in enumerate(cf):
                        if i == 0:
                            continue
                        first = line.split(",")[0].strip().strip('"')
                        fn = _fold_tr_unified(first)
                        if len(fn) >= 4:
                            known_norms.add(fn)
            except Exception:
                pass
        avail = [
            r for r in avail
            if is_tr_join_candidate(r)
            and not str(r["source"] or "").strip().lower().startswith("wa-group-info")
            and _fold_tr_unified(r["name"]) not in known_norms
        ]
    elif cfg.get("block_off_topic", True):
        from . import efficiency

        filtered = []
        for r in avail:
            nm = str(r["name"] or "")
            ht = str(r["hint"] or "")
            if active_slug == "hac-umre":
                if efficiency.OFF_TOPIC_BLOCK_RE.search(nm + " " + ht):
                    continue
            else:
                rel = topics_mod.score_topic_relevance(dict(r), topic_slug=active_slug)
                if rel.get("blocked_keywords"):
                    continue
            filtered.append(r)
        avail = filtered
    if not avail:
        return []
    if not cfg["enabled"]:
        picked = avail[:limit]
        return [
            {
                k: r[k]
                for k in ("code", "name", "lang", "region", "source", "hint", "note")
            }
            for r in picked
        ]

    now = config.now()
    sy = _source_yield_map(conn)
    from . import outcome_learner

    om = outcome_learner.load_outcome_model(conn)
    om["_name_set"] = set(om.get("known_member_names") or [])
    scored = []
    for r in avail:
        sc = score_candidate(
            r, now=now, source_yields=sy, cfg=cfg, topic=active_slug, outcome_model=om
        )
        scored.append((sc, -int(r["id"]), r))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)

    # Dil cesitliligi + Round 6 A9/A30 tekrarli grup adi onleme (ayni ada sahip ikinci kod ayni partiye girmez!)
    cap_lang = max(1, cfg["max_same_lang_per_batch"])
    chosen = []
    overflow = []
    lang_counts = {}
    seen_names = set()
    for sc, _neg_id, r in scored:
        nm_key = (r["name"] or "").strip().lower()
        if nm_key and len(nm_key) >= 5 and nm_key in seen_names:
            continue
        lg = (r["lang"] or "?").strip().lower() or "?"
        if lang_counts.get(lg, 0) < cap_lang:
            chosen.append((sc, r))
            lang_counts[lg] = lang_counts.get(lg, 0) + 1
            if nm_key:
                seen_names.add(nm_key)
            if len(chosen) >= limit:
                break
        else:
            overflow.append((sc, r))
    if len(chosen) < limit:
        for sc, r in overflow:
            nm_key = (r["name"] or "").strip().lower()
            if nm_key and len(nm_key) >= 5 and nm_key in seen_names:
                continue
            chosen.append((sc, r))
            if nm_key:
                seen_names.add(nm_key)
            if len(chosen) >= limit:
                break

    out = []
    for sc, r in chosen:
        item = {
            "code": r["code"],
            "name": r["name"],
            "lang": r["lang"],
            "region": r["region"],
            "source": r["source"],
            "hint": r["hint"],
            "note": r["note"],
        }
        if include_score:
            item["priority_score"] = sc
        out.append(item)
    return out


def dedupe_pending_names_audit(conn):
    """Round 6 A9: pending_check icinde ayni grup adina isaret eden tekrarli davet kodlarini raporlar."""
    rows = conn.execute(
        """SELECT LOWER(TRIM(name)) nkey, COUNT(*) cnt, GROUP_CONCAT(code, ',') codes
           FROM groups
           WHERE status='pending_check' AND name IS NOT NULL AND TRIM(name)!=''
           GROUP BY nkey
           HAVING cnt > 1
           ORDER BY cnt DESC LIMIT 30"""
    ).fetchall()
    clusters = [
        {
            "name_lower": r["nkey"],
            "count": int(r["cnt"]),
            "codes": str(r["codes"] or "").split(","),
        }
        for r in rows
    ]
    return {
        "ok": True,
        "duplicate_clusters_count": len(clusters),
        "extra_duplicate_codes": sum(max(0, c["count"] - 1) for c in clusters),
        "clusters": clusters,
    }


# ------------------------------------------------------------------ Round-20 (v2.31.0) D4/D5/D6 Hizli Envanter, Portfoy, ETA & Turkce Bulanik Arama
def group_inventory_fast(conn):
    """D4-G3: 1,928 kaydi durum, dil ve konu bazinda tek geciste <5 ms'de ozetler."""
    import time as _t

    t0 = _t.perf_counter()
    by_status = {
        r[0]: int(r[1])
        for r in conn.execute(
            "SELECT status, COUNT(*) FROM groups GROUP BY status"
        ).fetchall()
    }
    by_lang = {
        str(r[0] or "unknown"): int(r[1])
        for r in conn.execute(
            "SELECT COALESCE(NULLIF(TRIM(lang),''),'unknown'), COUNT(*) FROM groups GROUP BY 1 ORDER BY 2 DESC LIMIT 12"
        ).fetchall()
    }
    cols = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
    by_topic = {}
    if "topic" in cols:
        by_topic = {
            str(r[0] or "hac-umre"): int(r[1])
            for r in conn.execute(
                "SELECT COALESCE(NULLIF(TRIM(topic),''),'hac-umre'), COUNT(*) FROM groups GROUP BY 1"
            ).fetchall()
        }
    return {
        "ok": True,
        "total": sum(by_status.values()),
        "by_status": by_status,
        "by_lang": by_lang,
        "by_topic": by_topic,
        "elapsed_ms": round((_t.perf_counter() - t0) * 1000, 2),
    }


def score_group_portfolio(conn, limit=12):
    """D4-E1: En yuksek kaliteli katilinacak TR gruplari + yas/risk ozeti."""
    cands = select_candidates(conn, limit=int(limit), include_score=True, tr_only=True)
    age = queue_age_stats(conn)
    return {
        "ok": True,
        "top_tr_candidates": cands,
        "top_count": len(cands),
        "queue_age": age,
    }


def join_eta_forecast(conn):
    """D5-E3: 300sn/100-cap pacing kurali altinda TR ve toplam pendingCheck tuketim tahmini."""
    tr_cands = select_candidates(conn, limit=500, include_score=False, tr_only=True)
    all_pending = int(
        conn.execute(
            "SELECT COUNT(*) FROM groups WHERE status='pending_check'"
        ).fetchone()[0]
    )
    interval = int(config.PACE.get("min_interval_seconds", 300) or 300)
    cap = int(config.PACE.get("daily_cap", 100) or 100)
    tr_n = len(tr_cands)
    return {
        "ok": True,
        "tr_eligible_count": tr_n,
        "total_pending_check": all_pending,
        "min_interval_seconds": interval,
        "daily_cap": cap,
        "tr_eta_hours": round((tr_n * interval) / 3600.0, 2),
        "tr_eta_days_by_cap": round(tr_n / float(max(1, cap)), 2),
        "all_eta_days_by_cap": round(all_pending / float(max(1, cap)), 2),
    }


def _fold_tr(s):
    tbl = str.maketrans("İIıŞşĞğÜüÖöÇç", "iiissgguuoocc")
    return str(s or "").translate(tbl).lower()


_FUZZY_IDX_CACHE = {}


def fuzzy_group_search(conn, query, limit=20, status=None):
    """D6-G3 / D6-E2: Turkce karakter duyarsiz (İ/ı/ş/ğ/ü/ö/ç katlamali) PRAGMA data_version onbellekli milisaniye grup aramasi (<2 ms!)."""
    import time as _t
    from . import db as _db

    t0 = _t.perf_counter()
    q_fold = _fold_tr(query).strip()
    toks = [t for t in q_fold.split() if t]
    if not toks:
        return {"ok": True, "count": 0, "items": [], "elapsed_ms": 0.0}
    ck = (_db._db_key(conn), _db.data_version(conn))
    idx = _FUZZY_IDX_CACHE.get(ck)
    if idx is None:
        rows = conn.execute(
            "SELECT code, name, status, lang, region, source, note FROM groups"
        ).fetchall()
        idx = [
            (
                _fold_tr(
                    f"{r['name'] or ''} {r['region'] or ''} {r['note'] or ''} {r['code'] or ''}"
                ),
                dict(r),
            )
            for r in rows
        ]
        if len(_FUZZY_IDX_CACHE) > 4:
            _FUZZY_IDX_CACHE.clear()
        _FUZZY_IDX_CACHE[ck] = idx
    st_f = str(status) if status else None
    scored = []
    for hay, rd in idx:
        if st_f and rd.get("status") != st_f:
            continue
        hits = sum(1 for tk in toks if tk in hay)
        if hits == 0:
            continue
        sc = (
            hits * 10
            + (15 if q_fold in hay else 0)
            + (5 if (rd.get("lang") or "").lower() == "tr" else 0)
        )
        scored.append((sc, rd))
    scored.sort(key=lambda x: x[0], reverse=True)
    items = [x[1] for x in scored[: int(limit)]]
    return {
        "ok": True,
        "query": query,
        "count": len(items),
        "items": items,
        "elapsed_ms": round((_t.perf_counter() - t0) * 1000, 2),
    }


# ------------------------------------------------------------------ Round-22 (v2.33.0) F1: TR Eligible Havuz Tazeleyici & Dil Kenar Vaka Analizi
def refresh_tr_eligible_pool(conn, limit=30):
    """F1: pending_check icinden TR-eligible havuzu topluca yeniden skorlar, skor bandini ve acil ihtiyac durumunu raporlar."""
    import time as _t
    from . import core as _core

    t0 = _t.perf_counter()
    cands = select_candidates(
        conn,
        cooldowns=_core._active_cooldowns(conn),
        limit=max(1, int(limit)),
        include_score=True,
        tr_only=True,
    )
    scores = sorted(float(c.get("priority_score") or 0.0) for c in cands)
    band = {
        "min": round(scores[0], 1) if scores else 0.0,
        "median": round(scores[len(scores) // 2], 1) if scores else 0.0,
        "max": round(scores[-1], 1) if scores else 0.0,
    }
    age = queue_age_stats(conn)
    starving = len(cands) < 15
    return {
        "ok": True,
        "eligible_count": len(cands),
        "starvation_alert": starving,
        "target_minimum": 15,
        "score_band": band,
        "queue_age": age,
        "top_candidates": [
            {
                "code_suffix": str(c.get("code") or "")[-6:],
                "name": c.get("name"),
                "lang": c.get("lang"),
                "region": c.get("region"),
                "score": c.get("priority_score"),
            }
            for c in cands[:12]
        ],
        "elapsed_ms": round((_t.perf_counter() - t0) * 1000.0, 2),
    }


def diagnose_tr_lang_edges(conn):
    """P2 #17 / F1: Dil dagilimi (TR vs diger pozitifler) ve diaspora/kenar vaka analizi."""
    pos_rows = conn.execute(
        "SELECT COALESCE(NULLIF(LOWER(TRIM(lang)),''),'?') lg, COUNT(*) c "
        "FROM groups WHERE status IN ('joined','requested','joined_readonly') GROUP BY lg ORDER BY c DESC"
    ).fetchall()
    pos_by_lang = {r["lg"]: int(r["c"]) for r in pos_rows}
    pos_tot = sum(pos_by_lang.values())
    tr_pos = pos_by_lang.get("tr", 0) + pos_by_lang.get("az", 0)

    pend = conn.execute(
        "SELECT id, code, name, lang, region, hint, note FROM groups WHERE status='pending_check'"
    ).fetchall()
    diaspora_edges = []
    tr_rescued = []
    for r in pend:
        d = dict(r)
        ev = evaluate_tr_triple_signal(d)
        if ev.get("ok"):
            if ev.get("reason") == "tr_diaspora_hac_umre":
                diaspora_edges.append(
                    {
                        "id": d["id"],
                        "lang": d["lang"],
                        "region": d["region"],
                        "name": d["name"],
                    }
                )
            elif ev.get("reason") == "tr_region_umre_note":
                tr_rescued.append(
                    {
                        "id": d["id"],
                        "lang": d["lang"],
                        "region": d["region"],
                        "name": d["name"],
                    }
                )
    return {
        "ok": True,
        "positive_total": pos_tot,
        "positive_tr_count": tr_pos,
        "positive_tr_pct": round(100.0 * tr_pos / max(1, pos_tot), 1),
        "positive_by_lang": pos_by_lang,
        "diaspora_edge_count": len(diaspora_edges),
        "diaspora_edges": diaspora_edges[:10],
        "tr_region_rescued_count": len(tr_rescued),
        "tr_region_rescued": tr_rescued[:10],
    }
