"""Round-23 / fresh TR discovery wave — 0-token deterministic, OpenCode plane only.
Yeni yontemler: buyuk 81-il x niyet SERP + Jina mirror + sitemap + grep.app + WP REST + t.me/s/ genisletme.
"""

import concurrent.futures, json, re, sys, time, urllib.parse
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
sys.path.insert(0, str(ROOT / "src"))
from hajjbot import db, ingest, priority, tr_discovery

CODE_RE = re.compile(r"chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{20,24})", re.I)
LOC_RE = re.compile(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", re.I)
HREF_RE = re.compile(r"""(?:href|src|content|url)\s*=\s*["']([^"']+)["']""", re.I)
SITEMAP_DOMAINS = (
    "https://www.whatsappgruplari.com",
    "https://groupsor.link",
    "https://whatsgrouplink.com",
    "https://www.sefernur.com",
    "https://umre.org",
    "https://www.hacumre.org",
    "https://www.umrehac.com",
    "https://kanallarim.com",
    "https://addwats.com",
    "https://justgrouplinks.com",
    "https://allwhatsappgroup.com",
)
WP_SITES = (
    "https://www.sefernur.com",
    "https://umre.org",
    "https://www.umrehac.com",
    "https://www.hacumre.org",
    "https://www.islamveihsan.com",
)
TME_EXTRA = (
    "bireyselumregurubu",
    "umre2026",
    "hac2026",
    "bireyselhac",
    "umrehaberleri",
    "umrekafilesi",
    "umrefirsatlari",
    "haccaigidenler",
    "turkiyedenumre",
    "umrenur",
    "mekkemedineumre",
    "kabeumre",
    "umrevehac",
    "islamiyasanam",
    "kuranislam",
    "duazikir",
    "camiidernek",
    "haciumrehaber",
    "umreteklifleri",
    "hacvakfi",
    "turkceislamigruplari",
    "whatsappumregrubu",
    "umregruplari",
    "hacgruplari",
)
BAD_SUB = (
    "google.com",
    "bing.com",
    "duckduckgo.com",
    "jina.ai",
    ".css",
    ".js",
    ".png",
    ".jpg",
    ".svg",
    "wp-json",
)
GOOD_SUB = (
    "umre",
    "hac",
    "islam",
    "kuran",
    "grup",
    "din",
    "whatsapp",
    "/git/",
    "/group/",
)


def _fetch(url, timeout=8.0):
    try:
        code, final_url, body, err = tr_discovery._http_get(
            url, timeout=timeout, follow_redirects=True
        )
        return code, final_url, body or "", err
    except Exception as e:
        return 0, url, "", str(e)[:120]


def _snippet_near(body, m, fallback=""):
    if not m:
        return fallback[:220]
    a = max(0, m.start() - 220)
    b = min(len(body), m.end() + 220)
    return re.sub(r"\s+", " ", body[a:b])[:440]


def _page_context(body):
    t = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    h = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.I | re.S)
    d = re.search(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)', body, re.I
    )
    return " ".join(
        re.sub(r"<[^>]+>", " ", x or "")
        for x in (
            t.group(1) if t else "",
            h.group(1) if h else "",
            d.group(1) if d else "",
        )
    )[:300]


def _tasks(conn):
    jobs = []
    qplan = tr_discovery.build_tr_discovery_queries(conn, limit=84, apply_guard=False)
    for i, q in enumerate([x["query"] for x in qplan.get("queries", [])]):
        qq = urllib.parse.quote_plus(q)
        if i % 4 == 0:
            jobs.append(
                (
                    "A-jina-bing",
                    "jina:bing",
                    "https://r.jina.ai/http://www.bing.com/search?q=" + qq,
                    q,
                )
            )
        elif i % 4 == 1:
            jobs.append(
                (
                    "A-jina-ddg",
                    "jina:ddg",
                    "https://r.jina.ai/http://html.duckduckgo.com/html/?q=" + qq,
                    q,
                )
            )
        elif i % 4 == 2:
            jobs.append(
                (
                    "A-ddg-p2",
                    "ddg_html_p2",
                    "https://html.duckduckgo.com/html/?q=" + qq + "&s=30",
                    q,
                )
            )
        else:
            jobs.append(
                ("A-mojeek", "mojeek", "https://www.mojeek.com/search?q=" + qq, q)
            )
    for dom in SITEMAP_DOMAINS:
        src = "sitemap:" + dom.split("//")[1]
        jobs.append(("B-sitemap", src, dom + "/sitemap.xml", "TR Islamic/Umre sitemap"))
        jobs.append(
            (
                "B-sitemap",
                src,
                dom + "/sitemap_index.xml",
                "TR Islamic/Umre sitemap index",
            )
        )
    for kw in ("umre", "hac", "islami", "chat.whatsapp.com", "kuran"):
        jobs.append(
            (
                "C-grepapp",
                "grep.app",
                "https://grep.app/api/search?q="
                + urllib.parse.quote_plus("chat.whatsapp.com " + kw),
                kw,
            )
        )
    for site in WP_SITES:
        for kw in ("whatsapp", "umre grubu"):
            jobs.append(
                (
                    "D-wp",
                    "wp:" + site.split("//")[1],
                    site
                    + "/wp-json/wp/v2/search?search="
                    + urllib.parse.quote_plus(kw)
                    + "&per_page=20",
                    kw,
                )
            )
    for slug in TME_EXTRA:
        jobs.append(("E-tme", "tme-web:extra", "https://t.me/s/" + slug, slug))
    return jobs


def _tr_ok(hint, note):
    row = {
        "name": (hint or "")[:160],
        "note": (note or "")[:220],
        "hint": (hint or "")[:160],
        "lang": "tr",
        "region": "Turkiye",
    }
    try:
        return bool(priority.evaluate_tr_triple_signal(row).get("ok"))
    except Exception:
        return False


def _worker(item):
    method, source, url, hint = item
    code, final_url, body, err = _fetch(url)
    hits = []
    for c in tr_discovery.extract_invite_codes_from_html(body + " " + final_url):
        m = CODE_RE.search("chat.whatsapp.com/" + c)
        sn = _snippet_near(body, m, _page_context(body) or hint)
        hits.append((c, sn))
    subs = []
    if body and method in (
        "B-sitemap",
        "A-jina-bing",
        "A-jina-ddg",
        "A-ddg-p2",
        "A-mojeek",
        "D-wp",
    ):
        for lm in LOC_RE.finditer(body):
            lu = lm.group(1).replace("&amp;", "&")
            if any(g in lu.lower() for g in GOOD_SUB):
                subs.append((source, lu, hint))
                if len(subs) >= 8:
                    break
        for hm in HREF_RE.finditer(body):
            hu = hm.group(1).replace("\\/", "/")
            if any(b in hu.lower() for b in BAD_SUB):
                continue
            if any(g in hu.lower() for g in GOOD_SUB):
                subs.append((source, hu, hint))
                if len(subs) >= 8:
                    break
    return method, source, url, code, hits, subs[:8]


def main():
    conn = db.connect()
    t0 = time.perf_counter()
    try:
        jobs = _tasks(conn)
        found = {}
        per_method = {}
        sub_pages = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for method, source, url, hc, hits, subs in ex.map(_worker, jobs):
                st = per_method.setdefault(
                    method, {"urls": 0, "ok": 0, "raw": 0, "429": 0}
                )
                st["urls"] += 1
                if hc == 429:
                    st["429"] += 1
                elif 200 <= hc < 400:
                    st["ok"] += 1
                st["raw"] += len(hits)
                for c, sn in hits:
                    if c not in found:
                        found[c] = {
                            "source": source,
                            "hint": url[:90],
                            "note": sn[:220],
                            "method": method,
                        }
                sub_pages.extend(subs)
                if len(sub_pages) >= 60:
                    sub_pages = sub_pages[:60]
        seen = set()
        sub_jobs = []
        for src, u, hint in sub_pages:
            if u in seen or not u.startswith("http"):
                continue
            seen.add(u)
            sub_jobs.append(("B2-subpage", src, u, hint))
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            for method, source, url, hc, hits, _ in ex.map(_worker, sub_jobs):
                st = per_method.setdefault(
                    method, {"urls": 0, "ok": 0, "raw": 0, "429": 0}
                )
                st["urls"] += 1
                if 200 <= hc < 400:
                    st["ok"] += 1
                st["raw"] += len(hits)
                for c, sn in hits:
                    if c not in found:
                        found[c] = {
                            "source": source,
                            "hint": url[:90],
                            "note": sn[:220],
                            "method": method,
                        }
        dup = ingest.check_known_codes(conn, list(found.keys()))
        known = set(found.keys()) - set(dup.get("new_codes") or [])
        fresh = {c: v for c, v in found.items() if c not in known}
        tr_fresh = {c: v for c, v in fresh.items() if _tr_ok(v["hint"], v["note"])}

        def _validate(item):
            c, v = item
            hc, final_url, body, err = _fetch(
                "https://chat.whatsapp.com/" + c, timeout=7.0
            )
            og = re.search(
                r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
                body,
                re.I,
            )
            og_val = og.group(1).strip() if og else ""
            ok = (
                (200 <= hc < 400)
                and bool(og_val)
                and not og_val.lower().startswith("whatsapp")
            )
            return c, v, ok, og_val[:80], hc

        validated = []
        if tr_fresh:
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
                for c, v, ok, og, hc in ex.map(_validate, tr_fresh.items()):
                    if ok:
                        validated.append((c, v, og, hc))
        ts = time.strftime("%Y%m%d-%H%M%S")
        out_path = ROOT / "inbox" / "outbox" / ("fresh-wave-" + ts + ".txt")
        lines = []
        for c, v, og, hc in validated:
            hint = (
                (v["note"] or v["hint"] or "TR Islami/Umre/Hac")
                .replace("|", " ")
                .replace("\n", " ")[:140]
            )
            lines.append(
                "tr|"
                + v["source"].replace("|", " ")
                + "|Turkiye|"
                + hint
                + "|"
                + og
                + "|"
                + c
            )
        out_path.write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
        )
        ing = (
            ingest.ingest_file(conn, str(out_path), do_validate=False, quiet=True)
            if lines
            else None
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "tasks": len(jobs),
                    "sub_pages": len(sub_jobs),
                    "raw_unique_codes": len(found),
                    "known_dupes": len(known),
                    "fresh_new_codes": len(fresh),
                    "tr_eligible_new": len(tr_fresh),
                    "http_validated_tr": len(validated),
                    "outbox_file": str(out_path.relative_to(ROOT)).replace("\\", "/"),
                    "ingest": ing,
                    "per_method": per_method,
                    "validated_sample": [
                        {"code": c, "source": v["source"], "title": og}
                        for c, v, og, _ in validated[:25]
                    ],
                },
                ensure_ascii=False,
            )
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
