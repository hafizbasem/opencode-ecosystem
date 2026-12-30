# -*- coding: utf-8 -*-
"""Markdown rapor uretimi (konsol + logs/report-latest.md + reports/rapor-*.md)."""

from collections import Counter
from pathlib import Path
from . import config, db, core, research


def _fmt_pending_since(checked_at):
    d = config.parse_iso(checked_at)
    if not d:
        return "?"
    sec = (config.now() - d).total_seconds()
    if sec < 0:
        sec = 0
    h = sec / 3600.0
    if h < 1:
        return f"{int(sec // 60)} dk"
    if h < 48:
        return f"{h:.1f} sa"
    return f"{h / 24:.1f} gun"


def mask_code(code):
    """R15 (RAPOR+TEMIZLIK+KOORDINATOR uzlasmasi): Ham 22-kar WhatsApp davet kodlarini ****son6 biciminde maskeler."""
    s = str(code or "").strip()
    if len(s) >= 12 and not s.startswith("****"):
        return "****" + s[-6:]
    return s


def _prune_old_reports(reports_dir, keep=30):
    """reports/ altinda en guncel keep raporu birakir, eskileri data/archives/reports/ altina tasir."""
    if not reports_dir.exists() or int(keep or 0) <= 0:
        return []
    files = sorted(reports_dir.glob("rapor-*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    if len(files) <= int(keep):
        return []
    arch_dir = config.ROOT / "data" / "archives" / "reports"
    arch_dir.mkdir(parents=True, exist_ok=True)
    moved = []
    for old in files[int(keep):]:
        dst = arch_dir / old.name
        try:
            old.replace(dst)
            moved.append(old.name)
        except Exception:
            pass
    return moved


def build_markdown(conn, write=False, history=False, mask_codes=True, reports_keep=30):
    g = core.guard(conn)
    cnt = g["counts"]
    now_s = g["now"]
    today = config.today_str()
    L = []
    A = L.append
    A(f"# 📊 HajjBot 2.9 - Tam Rapor ({now_s})")
    A("")
    A("## Kontrol / Limit Durumu")
    A(
        f"- Durum: **{'DURDURULDU (paused)' if g['paused'] else 'AKTİF'}**"
        + (f" — paused_at: {g['paused_at']}" if g["paused"] else "")
    )
    A(
        f"- Stop (ban/limit molasi): {g['stop_until'] or 'yok'}"
        + (" ⚠️ AKTİF" if g["stop_active"] else "")
    )
    A(
        f"- Gunluk otomatik katilim/istek: **{g['used']}/{g['cap']}** (kalan: {g['cap_remaining']}) | Aralik: {g['interval_seconds']} sn"
    )
    A(
        f"- Son deneme: {g['last_attempt_at'] or '—'} ({g['last_attempt_code'] or '—'}) | Sonraki uygun an: {g['next_eligible_at'] or 'şimdi'} | Guard: `{g['reason']}` can_attempt={g['can_attempt']}"
    )
    A(f"- Toplam kayit: **{g['total_groups']}**")
    A("")
    A("## Durum Sayimlari")
    A("| Durum | Anahtar | Adet |")
    A("|---|---|---:|")
    for k, v in cnt.items():
        A(f"| {k} | `{core.COUNT_KEYS[k]}` | {v} |")
    A("")
    # today attempts
    today_rows = conn.execute(
        "SELECT outcome, COUNT(*) n, COALESCE(SUM(counted),0) c FROM attempts WHERE substr(ts,1,10)=? GROUP BY outcome ORDER BY n DESC",
        (today,),
    ).fetchall()
    A(f"## Bugün ({today}) — Deneme Sonuclari")
    if today_rows:
        A("| Sonuc | Adet | Cap'e sayilan |")
        A("|---|---:|---:|")
        for r in today_rows:
            A(f"| `{r['outcome']}` | {r['n']} | {r['c']} |")
        tot_today = sum(r["n"] for r in today_rows)
        cnt_today = sum(r["c"] for r in today_rows)
        A(f"| **Toplam** | **{tot_today}** | **{cnt_today}** |")
    else:
        A(
            "- (Bugun henuz deneme kaydi yok; migration oncesi sayac `auto_joins_today` state'ten gelir.)"
        )
    A("")
    # all-time attempts table
    all_rows = conn.execute(
        "SELECT outcome, COUNT(*) n, COALESCE(SUM(counted),0) c FROM attempts GROUP BY outcome ORDER BY n DESC"
    ).fetchall()
    if all_rows:
        A("## Deneme Gecmisi (SQLite attempts — migration sonrasi)")
        A("| Sonuc | Adet | Cap'e sayilan |")
        A("|---|---:|---:|")
        for r in all_rows:
            A(f"| `{r['outcome']}` | {r['n']} | {r['c']} |")
        A("")
    _mc = mask_code if mask_codes else (lambda c: str(c or ""))
    A("## Son 10 Deneme")
    last = conn.execute(
        "SELECT a.ts, a.outcome, a.name, a.code, COALESCE(g.lang,'') lang, a.kind, a.duration_ms, a.detail FROM attempts a LEFT JOIN groups g ON g.code=a.code ORDER BY a.id DESC LIMIT 10"
    ).fetchall()
    if last:
        for r in last:
            A(
                f"- `{r['ts']}` **{r['outcome']}** — {r['name'] or '(isimsiz)'} (`{_mc(r['code'])}`)"
                + (f" · {r['duration_ms']} ms" if r["duration_ms"] else "")
            )
    else:
        A("- (kayit yok)")
    A("")
    # joined
    joined = conn.execute(
        "SELECT * FROM groups WHERE status='joined' ORDER BY COALESCE(checked_at,'') ASC, id ASC"
    ).fetchall()
    A(f"## ✅ Sohbet Edilebilir Katilinan Gruplar ({len(joined)})")
    by_lang = Counter(r["lang"] or "?" for r in joined)
    A("**Dil dagilimi:** " + " · ".join(f"{k}: {v}" for k, v in by_lang.most_common()))
    for r in joined:
        A(
            f"- [{r['lang'] or '?'}] {r['name'] or '(isimsiz)'} — `{_mc(r['code'])}`"
            + (f" · {r['region']}" if r["region"] else "")
            + (f" · katilim: {(r['checked_at'] or '')[:16]}" if r["checked_at"] else "")
        )
    A("")
    # katilim kaydi (kronolojik, tek tek)
    hist = conn.execute(
        "SELECT * FROM groups WHERE status IN ('joined','requested','joined_readonly','already_member','joined_community') ORDER BY COALESCE(checked_at,'') DESC, id DESC"
    ).fetchall()
    A(f"## 🗓️ Katılım Kaydı — tek tek, yeniden eskiye ({len(hist)} kayıt)")
    A("| Tarih / Saat | Durum | Grup | Dil | Bölge | Kaynak | Kod |")
    A("|---|---|---|---|---|---|---|")
    for r in hist:
        ts = (r["checked_at"] or "")[:16].replace(
            "T", " "
        ) or "15 Ara (ilk tur, saat yok)"
        A(
            f"| {ts} | `{r['status']}` | {r['name'] or '(isimsiz)'} | {r['lang'] or '?'} | {r['region'] or ''} | {r['source'] or ''} | `{_mc(r['code'])}` |"
        )
    A("")
    # requested
    req = conn.execute(
        "SELECT * FROM groups WHERE status='requested' ORDER BY COALESCE(checked_at,'') ASC, id ASC"
    ).fetchall()
    A(f"## ⏳ Katilim Istegi Gonderilenler — Admin Onayi Bekleyen ({len(req)})")
    if req:
        A("| Dil | Grup | Bolge | Istek zamani | Bekliyor | Kaynak | Kod |")
        A("|---|---|---|---|---|---|---|")
        for r in req:
            A(
                f"| {r['lang'] or '?'} | {r['name'] or '(isimsiz)'} | {r['region'] or ''} | {(r['checked_at'] or '?')[:16]} | {_fmt_pending_since(r['checked_at'])} | {r['source'] or ''} | `{_mc(r['code'])}` |"
            )
    A("")
    # other final states
    for stt, title in [
        ("joined_readonly", "📢 Salt-okunur katilinanlar"),
        ("already_member", "👤 Zaten uye olunanlar"),
        ("joined_community", "👥 Katilinan topluluklar (community)"),
    ]:
        rows = conn.execute(
            "SELECT * FROM groups WHERE status=? ORDER BY id ASC", (stt,)
        ).fetchall()
        if rows:
            A(f"## {title} ({len(rows)})")
            for r in rows:
                A(f"- [{r['lang'] or '?'}] {r['name'] or '(isimsiz)'} — `{_mc(r['code'])}`")
            A("")
    # skipped communities / expired
    for stt, title in [
        ("skipped_community", "🚫 Atlanan topluluklar (community, cap harcamaz)"),
        ("expired", "❌ Gecersiz / sifirlanmis davetler"),
    ]:
        rows = conn.execute(
            "SELECT * FROM groups WHERE status=? ORDER BY id ASC", (stt,)
        ).fetchall()
        A(f"## {title} ({len(rows)})")
        if rows:
            for r in rows:
                A(f"- [{r['lang'] or '?'}] {r['name'] or '(isimsiz)'} — `{_mc(r['code'])}`")
        A("")
    # pending queue
    pend_lang = conn.execute(
        "SELECT lang, COUNT(*) n FROM groups WHERE status='pending_check' GROUP BY lang ORDER BY n DESC"
    ).fetchall()
    A(f"## 🔎 Kuyruk: Dogrulanmis Bekleyen Adaylar ({cnt['pendingCheck']})")
    A(
        "**Dile gore:** "
        + (" · ".join(f"{r['lang'] or '?'}: {r['n']}" for r in pend_lang) or "—")
    )
    A(f"- Dogrulanmamis/gecersiz aday (unchecked): **{cnt['unchecked']}**")
    nxt = core.next_candidates(conn, 5)
    if nxt:
        A("- Siradaki 5 aday:")
        for n in nxt:
            A(f"  - [{n['lang']}] {n['name'] or '(isim yok)'} — `{_mc(n['code'])}`")
    A("")
    # sources
    srcs = conn.execute(
        "SELECT source, COUNT(*) n FROM groups GROUP BY source ORDER BY n DESC LIMIT 12"
    ).fetchall()
    A("## Kaynak Dagilimi (ilk 12)")
    A(" · ".join(f"{r['source'] or '?'}: {r['n']}" for r in srcs))
    A("")
    # research
    rs = research.research_stats(conn)
    A("## Arastirma Motoru")
    A(
        f"- Recipe: {rs['total_recipes']} sorgu | toplam kullanim: {rs['total_uses']} | cursor: {rs['cursor']} | son parti: {(rs['last_batch'] or {}).get('batch_id', '—')}"
    )
    for p in rs["packs"]:
        A(
            f"  - `{p['pack']}` — {p['title']} · {p['recipes']} sorgu · {p['uses']} kez kullanildi · son: {p['last_used_at'] or '—'}"
        )
    A("")
    # events
    evs = conn.execute(
        "SELECT ts, type, message FROM events ORDER BY id DESC LIMIT 8"
    ).fetchall()
    if evs:
        A("## Son Olaylar")
        for e in evs:
            A(f"- `{e['ts']}` **{e['type']}** — {e['message'][:160]}")
        A("")
    md = "\n".join(L)
    if write:
        rp = config.rel_path("report")
        rp.write_text(md, encoding="utf-8")
        if history:
            rdir = config.rel_path("reports_dir")
            hp = rdir / f"rapor-{config.now().strftime('%Y%m%d-%H%M%S')}.md"
            hp.write_text(md, encoding="utf-8")
            _prune_old_reports(rdir, keep=reports_keep)
    return md


def build_compact_summary(conn, write=False, history=False):
    """Round 9 Track C + Bulgu F3: 57 KB ham rapor yerine ~450 B (-%99.1 token) ozet doner; write=True ise tam .md diske yazilir."""
    report_path = None
    full_bytes = 0
    if write:
        md = build_markdown(conn, write=True, history=history)
        full_bytes = len(md.encode("utf-8", errors="ignore"))
        report_path = str(config.rel_path("report"))
    g = core.guard(conn)
    cnt = g["counts"]
    today = config.today_str()
    trow = conn.execute(
        "SELECT COUNT(*) n, COALESCE(SUM(counted),0) c FROM attempts WHERE substr(ts,1,10)=?",
        (today,),
    ).fetchone()
    today_n = int(trow["n"] if trow else 0)
    today_c = int(trow["c"] if trow else 0)
    nxt = core.next_candidates(conn, 3)
    return {
        "ok": True,
        "compact": True,
        "at": g["now"],
        "paused": bool(g["paused"]),
        "guard": g["reason"],
        "cap": f"{g['used']}/{g['cap']}",
        "counts": {
            "joinedChat": cnt.get("joinedChat", 0),
            "requested": cnt.get("requested", 0),
            "pendingCheck": cnt.get("pendingCheck", 0),
            "unchecked": cnt.get("unchecked", 0),
            "expired": cnt.get("expired", 0),
            "total": g["total_groups"],
        },
        "today_attempts": today_n,
        "today_counted": today_c,
        "next3": [mask_code(x["code"]) for x in nxt],
        "report_path": report_path,
        "full_report_bytes": full_bytes,
    }
