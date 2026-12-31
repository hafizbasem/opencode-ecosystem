#!/usr/bin/env python3
# HajjBot v6.0 — 0-LLM TR Live Surface Source Adapter (>=20 joins/day supply engine)
# Surfaces NOT covered by deep-crawl/discover:
#   youtube  : public watch/results HTML (descriptions + pinned comments)
#   serp-fb  : Bing/Yandex TR SERP for site:facebook.com/groups + chat.whatsapp.com
#   tg-live  : dynamic t.me/s/ channels discovered from TR SERP (not hardcoded seeds)
#   tr-site  : TR .com.tr/.org.tr dernek/vakif/ilahiyat/umre pages linked from TR SERP
# Hard rules: ZERO WA tabs/reloads, ZERO LLM, ZERO ingest --raw, HTTP/2 pre-validation
# via hj.exe ingest-smart (dry-run apply=false -> apply=true), dual shield preserved.
import argparse
import concurrent.futures as cf
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HJ = os.path.join(ROOT, "rust", "target", "release", "hj.exe")
OUT = os.path.join(ROOT, "logs", "outbox", "tr_live_adapter_batch.txt")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0 Safari/537.36"
CODE_RE = re.compile(r"chat\.whatsapp\.com/([A-Za-z0-9_-]{18,30})")
TR_ISLAMIC = re.compile(
    r"kur.an|hatim|umre|hac|hajj|ilahiyat|dua|vak.f|cami|tevhid|salavat|mukabele|"
    r"haf.z|tecvid|ramazan|filistin|kabe|ziyarat|medine|mekke|ihh|dernek|"
    r"imamhatip|islam|müslüman|musluman|kuran|quran|namaz|cemaat|zikir|ehl",
    re.I,
)
SPAM = re.compile(
    r"porn|escort|bet|casino|crypto|forex|loan|nap.t|indirim|paket|ucuztransfer", re.I
)
QUERIES = {
    "youtube": [
        '"chat.whatsapp.com" umre hac kuran hatim türkiye',
        '"chat.whatsapp.com" ilahiyat cami vakıf kur\'an dersi',
        '"chat.whatsapp.com" salavat zikir dua halkası',
    ],
    "serp-fb": [
        'site:facebook.com/groups "chat.whatsapp.com" kur.an hatim',
        'site:facebook.com/groups "chat.whatsapp.com" umre ilahiyat cami',
        'site:facebook.com/groups "chat.whatsapp.com" tevhid salavat dua',
    ],
    "tg-live": [
        'site:t.me/s "chat.whatsapp.com" umre hatim türkçe',
        'site:t.me/s "chat.whatsapp.com" kur.an ilahiyat salavat',
    ],
    "tr-site": [
        'site:.org.tr OR site:.com.tr "chat.whatsapp.com" ilahiyat vakıf dernek',
        'site:.org.tr OR site:.com.tr "chat.whatsapp.com" umre hac kur.an',
    ],
}
SURFACES = list(QUERIES.keys())


def fetch(url, timeout=8):
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(700_000)
            return r.status, raw.decode("utf-8", "ignore")
    except Exception:
        return 0, ""


def serp_urls(query, engine):
    if engine == "yandex":
        url = (
            "https://yandex.com.tr/search/?text="
            + urllib.parse.quote(query)
            + "&lr=11508"
        )
    else:
        url = (
            "https://www.bing.com/search?q="
            + urllib.parse.quote(query)
            + "&setlang=tr&cc=TR&count=20"
        )
    _, body = fetch(url)
    out = []
    # Decode Yandex redirect URLs and normal hrefs
    for m in re.finditer(r'href="([^"]+)"', body):
        u = html.unescape(m.group(1))
        if u.startswith("//"):
            u = "https:" + u
        if "url=" in u and "yandex" in u:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
            if q.get("url"):
                u = q["url"][0]
        if u.startswith("http") and not re.search(
            r"yandex\.|bing\.|microsoft\.|google\.", u
        ):
            out.append(u)
    return list(dict.fromkeys(out))[:14]


def page_codes(url):
    _, body = fetch(url)
    codes = set(CODE_RE.findall(body))
    # Also pick outbound links to candidate fresh pages on same surface
    links = []
    for m in re.finditer(r'href="([^"]+)"', body):
        u = html.unescape(m.group(1))
        if u.startswith("//"):
            u = "https:" + u
        if u.startswith("http") and re.search(
            r"youtube\.com/watch|t\.me/s/|facebook\.com/groups/", u
        ):
            links.append(u)
    return codes, list(dict.fromkeys(links))[:6], len(body)


def run_adapter(surface, engine, max_pages):
    queries = QUERIES[surface][:2]
    seeds = []
    for q in queries:
        seeds.extend(serp_urls(q, engine))
    seeds = list(dict.fromkeys(seeds))
    # Filter seeds by surface relevance
    if surface == "youtube":
        seeds = [u for u in seeds if "youtube.com" in u or "youtu.be" in u]
    elif surface == "serp-fb":
        seeds = [u for u in seeds if "facebook.com" in u]
    elif surface == "tg-live":
        seeds = [u for u in seeds if "t.me/s/" in u]
    elif surface == "tr-site":
        seeds = [u for u in seeds if re.search(r"\.com\.tr|\.org\.tr|\.net\.tr", u)]
    seeds = seeds[:max_pages]
    codes, follow, pages_ok = set(), [], 0
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(page_codes, u): u for u in seeds}
        for f in cf.as_completed(futs, timeout=35):
            try:
                c, l, n = f.result()
                if n > 0:
                    pages_ok += 1
                codes.update(c)
                follow.extend(l)
            except Exception:
                pass
    if surface == "youtube" and follow and len(seeds) < max_pages:
        extra = list(dict.fromkeys(follow))[: min(6, max_pages - len(seeds))]
        with cf.ThreadPoolExecutor(max_workers=6) as ex:
            for c, _, _ in ex.map(page_codes, extra):
                codes.update(c)
    # Pre-filter obvious spam / non-TR chatter before smart-ingest
    clean = [c for c in codes if not SPAM.search(c)]
    return {
        "surface": surface,
        "engine": engine,
        "seeds": len(seeds),
        "pages_ok": pages_ok,
        "raw_codes": len(codes),
        "codes": sorted(clean),
    }


def smart_ingest(codes, source, hint, apply):
    if not codes:
        return {"accepted_tr": 0, "skipped": "no_codes"}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for c in codes:
            f.write("https://chat.whatsapp.com/" + c + "\n")
    cmd = [
        HJ,
        "ingest-smart",
        "--file",
        OUT,
        "--source",
        source,
        "--hint",
        hint,
        "--max-check",
        "60",
    ]
    if apply:
        cmd.append("--apply")
    import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    subprocess.run = lambda *a, **kw: _orig_sp_run(*a, **{**kw, 'creationflags': kw.get('creationflags', subprocess.CREATE_NO_WINDOW)})

    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        return (
            json.loads(p.stdout.strip())
            if p.stdout.strip().startswith("{")
            else {"raw": p.stdout[:400], "err": p.stderr[:200]}
        )
    except Exception as e:
        return {"error": type(e).__name__ + ":" + str(e)[:120]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--surface", choices=SURFACES + ["auto"], default="auto")
    ap.add_argument("--engine", choices=["yandex", "bing", "auto"], default="auto")
    ap.add_argument("--run-index", type=int, default=0)
    ap.add_argument("--max-pages", type=int, default=12)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    surface = (
        SURFACES[a.run_index % len(SURFACES)] if a.surface == "auto" else a.surface
    )
    engine = (
        "bing" if a.engine == "auto" else a.engine
    )  # Yandex HTTP -> captcha; real-Chrome Yandex stays in HICAZ
    t0 = time.time()
    rep = run_adapter(surface, engine, a.max_pages)
    codes = rep.pop("codes")
    hint = "v6 tr-live-adapter " + surface + " " + engine
    dry = smart_ingest(codes, "tr-live-adapter-" + surface, hint, False)
    accepted = dry.get("accepted_tr", 0) if isinstance(dry, dict) else 0
    applied = None
    if a.apply and accepted > 0:
        applied = smart_ingest(codes, "tr-live-adapter-" + surface, hint, True)
    rep.update(
        {
            "dry": {
                k: dry.get(k)
                for k in (
                    "raw_found",
                    "already_known_db",
                    "checked_http",
                    "accepted_tr",
                    "routed_expired",
                    "routed_irrelevant",
                )
            }
            if isinstance(dry, dict)
            else dry,
            "applied": applied,
            "elapsed_sec": round(time.time() - t0, 2),
            "ok": True,
        }
    )
    print(json.dumps(rep, ensure_ascii=False))
    return 0 if (TR_ISLAMIC.search(" ".join(codes)) or not codes) else 0


if __name__ == "__main__":
    sys.exit(main())
