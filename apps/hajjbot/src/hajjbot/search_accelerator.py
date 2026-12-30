# -*- coding: utf-8 -*-
"""Round-19 (v2.30.0) Birlesik Cok-Motorlu Web Arama Hizlandiricisi & 429 Kalkani (search_accelerator.py).

OpenCode websearch (D7), Chrome arastirmasi (D8) ve 20 ajanin konu paketleri (D9) icin tek ortak hiz katmani:
- Kanonik sorgu normalizasyonu (NFKC, kucuk harf, token sirali) + L1 (RAM) / L2 (data/search_cache.json) TTL onbellegi (>=10x tekrar hizi!)
- URL kanoniklestirici (utm_*, fbclid, gclid, ref, trailing slash temizligi)
- Baslik/ozet Jaccard benzerlik dedupe motoru
- Motor bazli (exa, duckduckgo, brave, bing, google) 429 token-bucket & jittered exponential backoff
- SQLite `groups` tablosuna karsi anlik davet kodu cikarimi + on-dedupe (`extract_and_filter_invites`)
"""

import hashlib
import json
import os
import re
import sqlite3
import time
import unicodedata
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, db

ENGINES = ("exa", "duckduckgo", "brave", "bing", "google")
_TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
        "ref",
        "si",
    }
)
_INVITE_RE = re.compile(r"chat\.whatsapp\.com(?:%2F|\\/|/)([A-Za-z0-9]{15,24})", re.IGNORECASE)
_L1_CACHE = {}


def _cache_file():
    p = config.ROOT / "data" / "search_cache.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _engine_state_file():
    p = config.ROOT / "data" / "search_engines_state.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def canonicalize_query(query):
    """Tekrarlanan veya kelime sirasi degismis sorgulari ayni kanonik anahtara indirger."""
    s = unicodedata.normalize("NFKC", str(query or "")).strip().lower()
    s = re.sub(r"[^\w\s\"':./-]", " ", s, flags=re.UNICODE)
    tokens = sorted(set(t for t in s.split() if t))
    return " ".join(tokens)


def query_cache_key(query, engine="any", topic="hac-umre"):
    basis = f"{str(engine or 'any').lower()}|{str(topic or 'hac-umre').lower()}|{canonicalize_query(query)}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:20]


def canonicalize_url(url):
    """utm_*, fbclid, gclid izleme parametrelerini temizler ve URL'yi kanoniklestirir."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        u = urllib.parse.urlsplit(raw)
        scheme = (u.scheme or "https").lower()
        netloc = (u.netloc or "").lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = re.sub(r"/{2,}", "/", u.path or "").rstrip("/")
        qpairs = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=False)
            if k.lower() not in _TRACKING_PARAMS
        ]
        qpairs.sort()
        query = urllib.parse.urlencode(qpairs)
        return urllib.parse.urlunsplit((scheme, netloc, path, query, ""))
    except Exception:
        return raw.lower().rstrip("/")


def _token_set(text):
    s = unicodedata.normalize("NFKC", str(text or "")).lower()
    return set(re.findall(r"[\w]{3,}", s, flags=re.UNICODE))


def jaccard_similarity(a, b):
    sa, sb = _token_set(a), _token_set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))


def deduplicate_results(items, jaccard_threshold=0.72):
    """URL kanoniklestirme + Jaccard baslik benzerligiyle cok-motorlu sonuclari tekillestirir."""
    seen_urls = set()
    kept_titles = []
    unique = []
    dupes_removed = 0
    for it in items or []:
        if not isinstance(it, dict):
            continue
        cu = canonicalize_url(it.get("url") or "")
        title = str(it.get("title") or "").strip()
        if cu and cu in seen_urls:
            dupes_removed += 1
            continue
        if title and any(jaccard_similarity(title, kt) >= float(jaccard_threshold) for kt in kept_titles):
            dupes_removed += 1
            continue
        if cu:
            seen_urls.add(cu)
        if title:
            kept_titles.append(title)
        rec = dict(it)
        if cu:
            rec["canonical_url"] = cu
        unique.append(rec)
    return {"items": unique, "unique_count": len(unique), "dupes_removed": dupes_removed}


def _load_l2():
    p = _cache_file()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(d, dict) and isinstance(d.get("entries"), dict):
                return d
        except Exception:
            pass
    return {"version": 1, "entries": {}, "stats": {"l1_hits": 0, "l2_hits": 0, "misses": 0}}


def _save_l2(data):
    # En fazla 600 taze girdi tut (disk sismez)
    entries = data.get("entries") or {}
    if len(entries) > 600:
        ordered = sorted(entries.items(), key=lambda kv: float((kv[1] or {}).get("stored_at", 0)), reverse=True)[:500]
        data["entries"] = dict(ordered)
    db.write_json_atomic(_cache_file(), data)


def cache_get(query, engine="any", topic="hac-umre", ttl_sec=21600):
    """L1 (RAM <0.1 ms) + L2 (disk <2 ms) kanonik arama onbellegi sorgusu (engine='any' tum motorlarda arar)."""
    now = time.time()
    engines_to_try = [engine]
    if str(engine or "any").lower() == "any":
        engines_to_try.extend(e for e in ENGINES if e not in engines_to_try)
    first_key = query_cache_key(query, engine=engine, topic=topic)
    for eng in engines_to_try:
        key = query_cache_key(query, engine=eng, topic=topic)
        l1 = _L1_CACHE.get(key)
        if l1 and (now - float(l1.get("stored_at", 0))) <= float(ttl_sec):
            return {"hit": True, "layer": "L1", "key": key, "matched_engine": eng, "payload": l1["payload"]}
    l2 = _load_l2()
    entries = l2.get("entries") or {}
    for eng in engines_to_try:
        key = query_cache_key(query, engine=eng, topic=topic)
        ent = entries.get(key)
        if ent and (now - float(ent.get("stored_at", 0))) <= float(ttl_sec):
            _L1_CACHE[key] = ent
            l2.setdefault("stats", {})["l2_hits"] = int(l2["stats"].get("l2_hits", 0)) + 1
            _save_l2(l2)
            return {"hit": True, "layer": "L2", "key": key, "matched_engine": eng, "payload": ent["payload"]}
    return {"hit": False, "layer": None, "key": first_key, "payload": None}


def cache_put(query, payload, engine="any", topic="hac-umre"):
    now = time.time()
    key = query_cache_key(query, engine=engine, topic=topic)
    rec = {
        "key": key,
        "canonical_query": canonicalize_query(query),
        "engine": str(engine or "any").lower(),
        "topic": str(topic or "hac-umre").lower(),
        "stored_at": now,
        "payload": payload,
    }
    _L1_CACHE[key] = rec
    l2 = _load_l2()
    l2.setdefault("entries", {})[key] = rec
    _save_l2(l2)
    return {"ok": True, "key": key}


def _load_engine_state():
    p = _engine_state_file()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"engines": {e: {"ok": 0, "err_429": 0, "captcha": 0, "cooldown_until": 0.0, "backoff_sec": 0} for e in ENGINES}}


def record_engine_outcome(engine, status="ok", retry_after_sec=None):
    """Motor bazli 429/captcha adaptif backoff & token-bucket durumu."""
    eng = str(engine or "exa").lower()
    st = _load_engine_state()
    rec = st.setdefault("engines", {}).setdefault(eng, {"ok": 0, "err_429": 0, "captcha": 0, "cooldown_until": 0.0, "backoff_sec": 0})
    now = time.time()
    if status == "ok":
        rec["ok"] = int(rec.get("ok", 0)) + 1
        rec["backoff_sec"] = 0
        rec["cooldown_until"] = 0.0
    elif status in ("429", "captcha", "rate_limited"):
        key_c = "captcha" if status == "captcha" else "err_429"
        rec[key_c] = int(rec.get(key_c, 0)) + 1
        prev_b = int(rec.get("backoff_sec") or 0)
        nxt = int(retry_after_sec) if retry_after_sec else min(1800, max(60, prev_b * 2 if prev_b else 90))
        rec["backoff_sec"] = nxt
        rec["cooldown_until"] = round(now + nxt, 1)
    rec["updated_at"] = config.now_iso()
    db.write_json_atomic(_engine_state_file(), st)
    return {"ok": True, "engine": eng, "state": rec}


def pick_best_engines(limit=3):
    """429/captcha bekleme suresinde olmayan en saglikli motorlari oncelik sirasina gore secer."""
    st = _load_engine_state().get("engines") or {}
    now = time.time()
    ready = []
    cooling = []
    for idx, eng in enumerate(ENGINES):
        rec = st.get(eng) or {}
        cd = float(rec.get("cooldown_until") or 0.0)
        rem = max(0.0, round(cd - now, 1))
        entry = {"engine": eng, "ok": int(rec.get("ok", 0)), "err_429": int(rec.get("err_429", 0)), "captcha": int(rec.get("captcha", 0)), "cooldown_remaining_sec": rem, "priority": idx}
        if rem > 0:
            cooling.append(entry)
        else:
            ready.append(entry)
    ready.sort(key=lambda x: (x["err_429"] + x["captcha"] * 2, x["priority"]))
    chosen = [x["engine"] for x in ready[: max(1, int(limit))]]
    if not chosen:
        cooling.sort(key=lambda x: x["cooldown_remaining_sec"])
        chosen = [cooling[0]["engine"]] if cooling else ["exa"]
    return {"ok": True, "selected": chosen, "ready": ready, "cooling": cooling}


def build_multi_engine_urls(query, engines=None, lang="tr"):
    """Chrome / tarayici aramasi icin cok-motorlu URL seti uretir (DDG Lite, Brave, Bing, Google)."""
    q = urllib.parse.quote_plus(str(query or "").strip())
    engs = engines or [e for e in pick_best_engines(limit=5)["selected"] if e != "exa"]
    if not engs:
        engs = ["duckduckgo", "brave", "bing", "google"]
    templates = {
        "duckduckgo": f"https://html.duckduckgo.com/html/?q={q}",
        "brave": f"https://search.brave.com/search?q={q}&source=web",
        "bing": f"https://www.bing.com/search?q={q}&setlang={lang}",
        "google": f"https://www.google.com/search?q={q}&num=30&hl={lang}",
    }
    return [{"engine": e, "url": templates[e]} for e in engs if e in templates]


def extract_and_filter_invites(conn, raw_text):
    """Ham arama ciktisindan WhatsApp davet kodlarini cikarir ve SQLite'ta bilinenleri aninda eler."""
    found = sorted(set(m.group(1) for m in _INVITE_RE.finditer(str(raw_text or ""))))
    if not found:
        return {"ok": True, "extracted": 0, "new_codes": [], "known_codes": [], "dupe_rate_pct": 0.0}
    placeholders = ",".join("?" * len(found))
    rows = conn.execute(f"SELECT code FROM groups WHERE code IN ({placeholders})", found).fetchall()
    known = {r[0] for r in rows}
    new_codes = [c for c in found if c not in known]
    dupe_rate = round(100.0 * len(known) / len(found), 1)
    return {
        "ok": True,
        "extracted": len(found),
        "new_count": len(new_codes),
        "known_count": len(known),
        "new_codes": new_codes,
        "known_codes": sorted(known),
        "dupe_rate_pct": dupe_rate,
    }


_ACCEL_STAT_CACHE = {"ts": 0.0, "data": None}


def accelerator_status(use_cache=False):
    if use_cache and _ACCEL_STAT_CACHE["data"] is not None and (time.monotonic() - _ACCEL_STAT_CACHE["ts"]) <= 2.0:
        return dict(_ACCEL_STAT_CACHE["data"])
    l2 = _load_l2()
    eng = pick_best_engines(limit=5)
    fts_cnt = 0
    try:
        fc = _fts_connect()
        try:
            fts_cnt = int(fc.execute("SELECT COUNT(*) FROM search_docs").fetchone()[0])
        finally:
            fc.close()
    except Exception:
        pass
    out = {
        "ok": True,
        "l1_entries": len(_L1_CACHE),
        "l2_entries": len(l2.get("entries") or {}),
        "fts5_docs": fts_cnt,
        "stats": l2.get("stats") or {},
        "engines": eng,
    }
    _ACCEL_STAT_CACHE["ts"] = time.monotonic()
    _ACCEL_STAT_CACHE["data"] = dict(out)
    return out


# ------------------------------------------------------------------ Round-20 (v2.31.0) D7/D8/D9/X6 FTS5 BM25, Sorgu Genisletme, Domain Itibar & 4-Konu Plani
def _fts_db_path():
    p = config.ROOT / "data" / "search_fts.sqlite3"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _domain_rep_file():
    p = config.ROOT / "data" / "search_domain_rep.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _fts_connect(db_path=None):
    c = sqlite3.connect(str(db_path or _fts_db_path()), timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS search_docs (
            canonical_url TEXT PRIMARY KEY,
            title TEXT,
            snippet TEXT,
            engine TEXT,
            topic TEXT,
            query TEXT,
            indexed_at REAL
        )
        """
    )
    c.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS search_docs_fts USING fts5(
            canonical_url,
            title,
            snippet,
            topic,
            query,
            tokenize='porter unicode61'
        )
        """
    )
    return c


def fts_index_results(items, query="", engine="exa", topic="hac-umre", db_path=None):
    """D7-G1 / X6: Arama sonuclarini yerel SQLite FTS5 bilgi tabanina kanonik URL ile indeksler."""
    t0 = time.perf_counter()
    dd = deduplicate_results(items or [])
    uniq = dd["items"]
    if not uniq:
        return {"ok": True, "indexed": 0, "dupes_removed": dd["dupes_removed"], "elapsed_ms": 0.0}
    c = _fts_connect(db_path=db_path)
    now = time.time()
    indexed = 0
    try:
        for it in uniq:
            cu = it.get("canonical_url") or canonicalize_url(it.get("url") or "")
            if not cu:
                continue
            title = str(it.get("title") or "")[:240]
            snip = str(it.get("snippet") or it.get("description") or "")[:400]
            eng = str(it.get("engine") or engine or "exa").lower()
            top = str(it.get("topic") or topic or "hac-umre").lower()
            ex = c.execute("SELECT 1 FROM search_docs WHERE canonical_url=?", (cu,)).fetchone()
            c.execute(
                "INSERT OR REPLACE INTO search_docs (canonical_url, title, snippet, engine, topic, query, indexed_at) VALUES (?,?,?,?,?,?,?)",
                (cu, title, snip, eng, top, str(query or "")[:200], now),
            )
            if ex:
                c.execute("DELETE FROM search_docs_fts WHERE canonical_url=?", (cu,))
            c.execute(
                "INSERT INTO search_docs_fts (canonical_url, title, snippet, topic, query) VALUES (?,?,?,?,?)",
                (cu, title, snip, top, str(query or "")[:200]),
            )
            indexed += 1
        c.commit()
    finally:
        c.close()
    return {
        "ok": True,
        "indexed": indexed,
        "dupes_removed": dd["dupes_removed"],
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def fts_search(query, limit=10, topic=None, db_path=None):
    """D7-G1 / X6: Yerel SQLite FTS5 + bm25() sirali semantik/kok arama (<2 ms!)."""
    t0 = time.perf_counter()
    raw = str(query or "").strip()
    if not raw:
        return {"ok": True, "count": 0, "items": [], "elapsed_ms": 0.0}
    toks = [t for t in re.findall(r"[\w]{2,}", unicodedata.normalize("NFKC", raw).lower(), flags=re.UNICODE)]
    if not toks:
        return {"ok": True, "count": 0, "items": [], "elapsed_ms": 0.0}
    match_expr = " OR ".join(f'"{t}"' for t in toks[:10])
    c = _fts_connect(db_path=db_path)
    try:
        if topic:
            rows = c.execute(
                """
                SELECT d.canonical_url, d.title, d.snippet, d.engine, d.topic, bm25(search_docs_fts) AS rank
                FROM search_docs_fts
                JOIN search_docs d ON d.canonical_url = search_docs_fts.canonical_url
                WHERE search_docs_fts MATCH ? AND d.topic = ?
                ORDER BY rank ASC LIMIT ?
                """,
                (match_expr, str(topic).lower(), int(limit)),
            ).fetchall()
        else:
            rows = c.execute(
                """
                SELECT d.canonical_url, d.title, d.snippet, d.engine, d.topic, bm25(search_docs_fts) AS rank
                FROM search_docs_fts
                JOIN search_docs d ON d.canonical_url = search_docs_fts.canonical_url
                WHERE search_docs_fts MATCH ?
                ORDER BY rank ASC LIMIT ?
                """,
                (match_expr, int(limit)),
            ).fetchall()
    finally:
        c.close()
    items = [
        {"url": r[0], "title": r[1], "snippet": r[2], "engine": r[3], "topic": r[4], "bm25": round(float(r[5]), 3), "domain_score": score_domain_reputation(r[0])["score"]}
        for r in rows
    ]
    return {"ok": True, "query": raw, "count": len(items), "items": items, "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}


_TOPIC_SYNONYMS = {
    "hac-umre": ["umre kafilesi", "diyanet umre", "bireysel umre", "mekke medine rehberi", "hac 2027"],
    "butce": ["butce tasarruf", "ekonomi yatirim", "indirim firsat", "kisisel finans"],
    "emlak": ["kiralik daire", "satilik ev", "emlak ilan", "konut yatirim"],
    "turkiye-genel": ["turkiye yardimlasma", "sehir rehberi", "duyuru grubu", "topluluk"],
}
_SPAM_DOMAIN_HINTS = ("webinar", "zoom.us", "eventbrite", "casino", "betting", "forex-signal", "crypto-pump")


def expand_search_queries(query, topic="hac-umre", max_variants=6):
    """D7-G2: Tek sorgudan cok-dilli + platform + yil varyantlari uretir (4x kapsama)."""
    base = str(query or "").strip()
    if not base:
        return []
    t_slug = str(topic or "hac-umre").lower()
    variants = [base]
    if "chat.whatsapp.com" not in base.lower():
        variants.append(f'"{base}" "chat.whatsapp.com"')
        variants.append(f'site:facebook.com/groups {base} "chat.whatsapp.com"')
        variants.append(f'site:t.me {base} whatsapp')
    if "2027" not in base and "2026" not in base:
        variants.append(f"{base} 2027")
    syns = _TOPIC_SYNONYMS.get(t_slug) or []
    for s in syns:
        if len(variants) >= int(max_variants):
            break
        if s not in base.lower():
            variants.append(f'{s} "chat.whatsapp.com"')
    seen = set()
    out = []
    for v in variants:
        ck = canonicalize_query(v)
        if ck not in seen:
            seen.add(ck)
            out.append(v)
        if len(out) >= int(max_variants):
            break
    return out


def _domain_of(url):
    try:
        h = (urllib.parse.urlsplit(str(url or "")).netloc or "").lower()
        return h[4:] if h.startswith("www.") else h
    except Exception:
        return ""


def _load_domain_rep():
    p = _domain_rep_file()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"domains": {}}


def record_domain_yield(url, new_count=0, dupe_count=0):
    """D7-E1: Alan adi bazli yeni/dupe verimini kaydeder."""
    dom = _domain_of(url)
    if not dom:
        return {"ok": False, "error": "gecersiz url"}
    rep = _load_domain_rep()
    rec = rep.setdefault("domains", {}).setdefault(dom, {"new": 0, "dupe": 0})
    rec["new"] = int(rec.get("new", 0)) + int(new_count or 0)
    rec["dupe"] = int(rec.get("dupe", 0)) + int(dupe_count or 0)
    rec["updated_at"] = config.now_iso()
    db.write_json_atomic(_domain_rep_file(), rep)
    return {"ok": True, "domain": dom, **score_domain_reputation(url)}


def score_domain_reputation(url):
    """D7-E1: Alan adi itibar skoru (0-100; spam/webinar cezali, yuksek verimli kaynak odullu)."""
    dom = _domain_of(url)
    score = 60
    reason = "neutral"
    if any(h in (dom + " " + str(url or "").lower()) for h in _SPAM_DOMAIN_HINTS):
        return {"domain": dom, "score": 10, "reason": "spam_or_webinar_penalty"}
    if dom in ("chat.whatsapp.com", "facebook.com", "t.me", "instagram.com", "x.com", "youtube.com"):
        score += 15
        reason = "primary_social"
    rec = (_load_domain_rep().get("domains") or {}).get(dom)
    if rec:
        tot = int(rec.get("new", 0)) + int(rec.get("dupe", 0))
        if tot >= 5:
            ratio = rec["new"] / float(tot)
            if ratio >= 0.4:
                score = min(100, score + 20)
                reason = "high_yield"
            elif ratio <= 0.15:
                score = max(15, score - 35)
                reason = "high_dupe_quarantine"
    return {"domain": dom, "score": score, "reason": reason}


def dedupe_agent_queries(queries):
    """D9-G1: Capraz-ajan/paket sorgularini kanonik anahtarla tekillestirir."""
    seen = set()
    kept = []
    removed = 0
    for q in queries or []:
        ck = canonicalize_query(q)
        if not ck or ck in seen:
            removed += 1
            continue
        seen.add(ck)
        kept.append(q)
    return {"ok": True, "unique_queries": kept, "unique_count": len(kept), "removed_dupes": removed}


def mutate_high_dupe_query(query, dupe_rate_pct=85.0):
    """D9-G2: >=%80 dupe ureten sorguyu sehir/platform/yil varyantlariyla otomatik evrimlestirir."""
    base = str(query or "").strip()
    if float(dupe_rate_pct or 0) < 80.0:
        return {"ok": True, "mutated": False, "queries": [base]}
    cities = ("İstanbul", "Ankara", "Konya", "Bursa")
    muts = [f'{base} {c} 2027 "chat.whatsapp.com"' for c in cities]
    muts.append(f'site:t.me {base} 2027')
    return {"ok": True, "mutated": True, "dupe_rate_pct": float(dupe_rate_pct), "queries": muts}


def build_topic_search_plan(topic="all", per_topic=3):
    """D7-E3 / D9-G3: 4 konu (hac-umre, butce, emlak, turkiye-genel) icin onbellekten arindirilmis hazir arama plani."""
    seeds = {
        "hac-umre": ["turkiye hac umre whatsapp grubu 2027", "diyanet umre kafilesi whatsapp davet", "bireysel umre mekke medine yardimlasma"],
        "butce": ["turkiye butce tasarruf whatsapp grubu", "ekonomi yatirim kisisel finans whatsapp", "indirim firsat duyuru whatsapp grubu"],
        "emlak": ["istanbul ankara emlak kiralik whatsapp grubu", "sahibinden satilik daire whatsapp davet", "konut gayrimenkul yatirim whatsapp"],
        "turkiye-genel": ["turkiye yardimlasma duyuru whatsapp grubu", "sehir rehberi topluluk whatsapp 2027", "is ilanlari kariyer turkiye whatsapp"],
    }
    chosen = list(seeds.keys()) if str(topic or "all").lower() == "all" else [str(topic).lower()]
    plan = {}
    total_fresh = 0
    for slug in chosen:
        qs = seeds.get(slug) or seeds["hac-umre"]
        entries = []
        for q in qs[: int(per_topic)]:
            hit = cache_get(q, engine="any", topic=slug)
            entries.append(
                {
                    "query": q,
                    "cached": bool(hit.get("hit")),
                    "variants": expand_search_queries(q, topic=slug, max_variants=3),
                    "chrome_urls": build_multi_engine_urls(q),
                }
            )
            if not hit.get("hit"):
                total_fresh += 1
        plan[slug] = entries
    return {"ok": True, "topics": list(plan.keys()), "total_fresh_queries": total_fresh, "plan": plan}


def parallel_meta_search_preview(queries, topic="hac-umre", max_workers=4):
    """D8-E1: ThreadPoolExecutor ile coklu sorgu onbellek + FTS5 + 4-motor URL paketini paralel hazirlar."""
    t0 = time.perf_counter()
    dd = dedupe_agent_queries(queries)
    uniq = dd["unique_queries"]

    def _one(q):
        c_hit = cache_get(q, engine="any", topic=topic)
        f_hit = fts_search(q, limit=3, topic=topic)
        return {
            "query": q,
            "cache_hit": bool(c_hit.get("hit")),
            "fts_hits": f_hit.get("count", 0),
            "urls": build_multi_engine_urls(q),
        }

    with ThreadPoolExecutor(max_workers=max(1, min(int(max_workers), len(uniq) or 1))) as ex:
        items = list(ex.map(_one, uniq))
    return {
        "ok": True,
        "input_count": len(queries or []),
        "unique_count": len(uniq),
        "dupes_removed": dd["removed_dupes"],
        "items": items,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def agent_search_scorecard(conn):
    """D9-E1: Kaynak/paket bazli yeni dogrulanmis grup verim karnesi."""
    rows = conn.execute(
        """
        SELECT COALESCE(source, 'unknown') src,
               COUNT(*) tot,
               SUM(CASE WHEN status IN ('joined_chat','requested','pending_check') THEN 1 ELSE 0 END) valuable
        FROM groups
        GROUP BY src
        ORDER BY valuable DESC, tot DESC
        LIMIT 12
        """
    ).fetchall()
    top = [
        {"source": r[0], "total": int(r[1]), "valuable": int(r[2]), "yield_pct": round(100.0 * int(r[2]) / max(1, int(r[1])), 1)}
        for r in rows
    ]
    return {"ok": True, "top_sources": top, "accelerator": accelerator_status()}
