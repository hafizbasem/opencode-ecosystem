"""Harvest live-Chrome discovered invite codes: og:title validate -> TR triple signal -> canonical outbox -> ingest."""

import json, re, sys, time, html, concurrent.futures
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
sys.path.insert(0, str(ROOT / "src"))
from hajjbot import db, ingest, priority, tr_discovery


def _check(code):
    hc, final_url, body, err = tr_discovery._http_get(
        "https://chat.whatsapp.com/" + code, timeout=7.0
    )
    og = re.search(
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        body or "",
        re.I,
    )
    title = og.group(1).strip() if og else ""
    ok_http = (
        (200 <= hc < 400) and bool(title) and not title.lower().startswith("whatsapp")
    )
    return code, hc, title, ok_http


_TR_FOLD = str.maketrans(
    {
        "ç": "c",
        "ğ": "g",
        "ı": "i",
        "i": "i",
        "ö": "o",
        "ş": "s",
        "ü": "u",
        "â": "a",
        "î": "i",
        "û": "u",
        "\u0307": "",
    }
)


# v5.2 Kalite Kapisi: og:title uzerinde TR dil + Islami/Umre/Hac alan kontrolu ve non-TR/spam engeli.
# evaluate_tr_triple_signal tek basina 'SAHABAT PALESTINA' / 'Ferhatcan cok seksi' gibi
# og:title'lari TR sayabiliyor; outbox/DB'ye yazmadan once bu ek semantik kap zorunludur.
_SEMANTIC_BLOCK_RE = re.compile(
    r"(seksi|porn|sex|escort|onlyfans|casino|bahis|viagra|crypto|forex|"
    r"investimento|novas perspetivas|keybanc|yatirim|"
    r"cinta |sahabat |aksi bela|peduli palestina|grup wa|link grup|"
    r"indonesia|bahasa|malaysia|umroh|jual beli)",
    re.I,
)
_TR_TITLE_RE = re.compile(
    r"[çğıöşüÇĞİÖŞÜ]|\b(ve|için|ile|grup|grubu|sohbet|kardeş|kardes|hanım|hanim|bayan|"
    r"bilgi|paylaşım|paylasim|dua|türkiye|turkiye|ilahiyat|imam|hatip|cami|diyanet|"
    r"vakıf|vakfi|dernek|umre|hac|mekke|medine|kuran|kur'an|hatim|mukabele|salavat|"
    r"zikir|tefsir|siyer|hadis|ilmihal|namaz|secde|cemaat|tecvid|hafız|hafiz|meal|"
    r"tasavvuf|risale|kurban|fitre|zekat|sadaka|ramazan|kandil|mevlid|sünnet|sunnet|"
    r"ehli|filistin|kudüs|kudus|ravza|mikat|ihram|tavaf|ziyaret|dini|dinî|resmi)\b",
    re.I,
)
_ISLAMIC_TITLE_RE = re.compile(
    r"(islam|islami|müslüman|musluman|kuran|kur'an|quran|umre|umrah|hac|haj|"
    r"mekke|medine|mecca|medina|hatim|mukabele|cüz|cuz|salavat|salat|zikir|dua|"
    r"tefsir|siyer|hadis|ilmihal|namaz|secde|cemaat|cami|diyanet|ilahiyat|imam|"
    r"hatip|vakıf|vakfi|dernek|tecvid|hafız|hafiz|meal|tasavvuf|risale|kurban|"
    r"fitre|zekat|sadaka|ramazan|kandil|mevlid|sünnet|sunnet|ehli|filistin|kudüs|"
    r"kudus|ravza|mikat|ihram|tavaf|ziyaret|dini|dinî)",
    re.I,
)


def _semantic_ok(title):
    t = html.unescape(str(title or "")).strip()
    if not t or _SEMANTIC_BLOCK_RE.search(t):
        return False
    return bool(_TR_TITLE_RE.search(t) and _ISLAMIC_TITLE_RE.search(t))


def _norm_name(name):
    import unicodedata

    s = (
        unicodedata.normalize("NFKC", str(name or ""))
        .replace("İ", "i")
        .replace("I", "i")
        .casefold()
    )
    s = s.translate(_TR_FOLD)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _load_already_joined_names(conn):
    names = set()
    for r in conn.execute(
        "SELECT name FROM groups WHERE status IN ('joined','joined_readonly','already_member','joined_community') AND COALESCE(name,'') != ''"
    ).fetchall():
        n = _norm_name(r["name"])
        if len(n) >= 4:
            names.add(n)
    csv_p = ROOT / "lists" / "kullanici-gruplari.csv"
    if csv_p.exists():
        import csv

        try:
            with csv_p.open("r", encoding="utf-8", errors="ignore") as f:
                for row in csv.reader(f):
                    if row:
                        n = _norm_name(row[0])
                        if len(n) >= 4 and n not in ("grup adi", "name", "ad"):
                            names.add(n)
        except Exception:
            pass
    return names


def main(codes, source, hint):
    conn = db.connect()
    try:
        src_low = str(source or "").strip().lower()
        is_self_inventory = src_low.startswith("wa-group-info")
        joined_names = _load_already_joined_names(conn)
        dup = ingest.check_known_codes(conn, codes)
        fresh = list(dict.fromkeys(dup.get("new_codes") or []))
        vals = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            for c, hc, title, ok in ex.map(_check, fresh):
                row = {
                    "name": title[:180],
                    "note": (hint or "")[:180],
                    "hint": hint[:180],
                    "lang": "tr",
                    "region": "Turkiye",
                }
                tr = bool(priority.evaluate_tr_triple_signal(row).get("ok"))
                sem = _semantic_ok(title)
                nt = _norm_name(title)
                already_by_name = bool(nt and nt in joined_names)
                vals.append(
                    {
                        "code": c,
                        "http": hc,
                        "title": title[:120],
                        "http_ok": ok,
                        "tr_ok": tr,
                        "semantic_ok": sem,
                        "already_by_name": already_by_name,
                        "self_inventory": is_self_inventory,
                    }
                )
        # v3.0 Alt Plan 2: wa-group-info* veya mevcut 289 uye grup adlariyla eslesenler ASLA pending_check'e dusmez!
        accepted = [
            v
            for v in vals
            if v["http_ok"]
            and v["tr_ok"]
            and v["semantic_ok"]
            and (not v["already_by_name"])
            and (not v["self_inventory"])
        ]
        inventory_only = [
            v
            for v in vals
            if v["http_ok"] and (v["already_by_name"] or v["self_inventory"])
        ]
        if inventory_only:
            now_s = time.strftime("%Y-%m-%dT%H:%M:%S+03:00")
            for v in inventory_only:
                conn.execute(
                    "INSERT OR IGNORE INTO groups(code,url,name,lang,region,source,hint,note,status,found_at,validated_at,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        v["code"],
                        "https://chat.whatsapp.com/" + v["code"],
                        v["title"],
                        "tr",
                        "Turkiye",
                        source,
                        v["title"],
                        "v3_already_member_inventory_shield",
                        "already_member",
                        now_s,
                        now_s,
                        now_s,
                        now_s,
                    ),
                )
            conn.commit()
        ts = time.strftime("%Y%m%d-%H%M%S")
        out = ROOT / "inbox" / "outbox" / ("chrome-yandex-" + ts + ".txt")
        lines = []
        for v in accepted:
            note = (
                (v["title"] + " | " + hint).replace("|", " ").replace("\n", " ")[:180]
            )
            lines.append(
                "tr|"
                + source.replace("|", " ")
                + "|Turkiye|"
                + v["title"][:120].replace("|", " ")
                + "|"
                + note
                + "|"
                + v["code"]
            )
        out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        ing = (
            ingest.ingest_file(conn, str(out), do_validate=False, quiet=True)
            if lines
            else None
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "input": len(codes),
                    "known": dup.get("known_count"),
                    "new": len(fresh),
                    "http_ok": sum(1 for v in vals if v["http_ok"]),
                    "tr_ok": sum(1 for v in vals if v["tr_ok"]),
                    "accepted": len(accepted),
                    "outbox": str(out.relative_to(ROOT)).replace("\\", "/"),
                    "ingest": ing,
                    "details": vals,
                },
                ensure_ascii=False,
            )
        )
    finally:
        conn.close()


if __name__ == "__main__":
    codes = sys.argv[1].split(",")
    main(
        codes,
        sys.argv[2] if len(sys.argv) > 2 else "chrome-yandex",
        sys.argv[3] if len(sys.argv) > 3 else "TR Islami/Umre/Hac",
    )
