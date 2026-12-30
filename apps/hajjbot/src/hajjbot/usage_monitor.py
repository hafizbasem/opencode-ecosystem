# -*- coding: utf-8 -*-
"""Saatlik OpenCode token/Go kullanimi izleme ve v6 sablon render (Item #11).

- Birincil kaynak: salt-okunur opencode.db (session_message) — tarayici/dashboard parse kirilganligi yok.
- Anchor drift duzeltmesi: weekly/monthly reset ISO tarihlerinden deterministik kalan sure hesabi
  (gecmisse ileri yuvarlar; scrape metnine bagimli kalmaz).
- Tek sablon kaynagi: logs/opencode-usage-template.md (v6: bos satir, ayirici, bullet ve [ref=..] YASAK).
"""

import json
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, db, opencode_client


def fmt_tokens(n):
    n = float(n or 0)
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(int(n))


def _to_ms(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return int(v / 1000) if v > 1e14 else (int(v) if v > 1e12 else int(v * 1000))
    s = str(v).strip()
    if s.isdigit():
        n = int(s)
        return n // 1000 if n > 1e14 else (n if n > 1e12 else n * 1000)
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return 0


def query_token_sums(db_path=None):
    """Salt-okunur opencode.db uzerinden toplam, 5sa, 7g, 30g token toplamlarini hesaplar."""
    dbp = Path(db_path) if db_path else opencode_client.find_opencode_db()
    if not dbp or not dbp.exists():
        return {"ok": False, "error": "opencode.db bulunamadi", "sums": {}, "parts": {}}
    uri = dbp.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3.0)
    now_ms = int(time.time() * 1000)
    cuts = {
        "last5h": now_ms - 5 * 3600 * 1000,
        "last7d": now_ms - 7 * 86400 * 1000,
        "last30d": now_ms - 30 * 86400 * 1000,
    }
    sums = {"total": 0, "last5h": 0, "last7d": 0, "last30d": 0}
    parts = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    try:
        for tv, data in conn.execute("SELECT time_created, data FROM session_message"):
            if not data:
                continue
            try:
                d = json.loads(data)
            except Exception:
                continue
            tok = d.get("tokens") or {}
            cache = tok.get("cache") or {}
            vals = {
                "input": int(tok.get("input") or 0),
                "output": int(tok.get("output") or 0),
                "reasoning": int(tok.get("reasoning") or 0),
                "cache_read": int(cache.get("read") or 0),
                "cache_write": int(cache.get("write") or 0),
            }
            tot = sum(vals.values())
            if tot <= 0:
                continue
            sums["total"] += tot
            for k, v in vals.items():
                parts[k] += v
            tms = _to_ms(tv)
            for w, cut in cuts.items():
                if tms and tms >= cut:
                    sums[w] += tot
    finally:
        conn.close()
    return {"ok": True, "db": str(dbp), "sums": sums, "parts": parts}


def _advance_anchor(iso_str, step_days, now_utc):
    """Gecmis reset ISO capalarini kayma olmadan ileri tasir (anchor drift duzeltmesi)."""
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        while dt <= now_utc:
            dt += timedelta(days=step_days)
        return dt
    except Exception:
        return None


def _fmt_remaining(target_dt, now_utc):
    if not target_dt:
        return "-"
    sec = max(0, int((target_dt - now_utc).total_seconds()))
    days, rem = divmod(sec, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days > 0:
        return f"{days}g {hours}sa"
    if hours > 0:
        return f"{hours}sa {mins}dk"
    return f"{mins}dk"


def _fmt_tr_date(dt):
    if not dt:
        return "-"
    months = (
        "",
        "Oca",
        "Şub",
        "Mar",
        "Nis",
        "May",
        "Haz",
        "Tem",
        "Ağu",
        "Eyl",
        "Eki",
        "Kas",
        "Ara",
    )
    loc = dt.astimezone(config.TZ)
    return f"{loc.day} {months[loc.month]} {loc.year}"


def build_usage_report(state_override=None, db_path=None, update_state=False):
    """DB-birincil OpenCode kullanim ozeti + v6 sablon uyumlu cok-satirli WhatsApp metni."""
    state_path = config.ROOT / "logs" / "opencode-usage-state.json"
    st = {}
    if state_path.exists():
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            st = {}
    if isinstance(state_override, dict):
        st.update(state_override)

    q = query_token_sums(db_path=db_path)
    if not q["ok"]:
        return q
    sums = q["sums"]
    now_loc = config.now()
    now_utc = now_loc.astimezone(timezone.utc)

    weekly_dt = _advance_anchor(st.get("weekly_reset_iso"), 7, now_utc)
    monthly_dt = _advance_anchor(st.get("monthly_reset_iso"), 30, now_utc)
    if weekly_dt:
        st["weekly_reset_iso"] = weekly_dt.isoformat().replace("+00:00", "Z")
    if monthly_dt:
        st["monthly_reset_iso"] = monthly_dt.isoformat().replace("+00:00", "Z")

    total = int(sums["total"])
    block = total // 10_000_000
    next_thresh = (block + 1) * 10_000_000

    p5 = st.get("go_5h_pct")
    pw = st.get("go_weekly_pct")
    pm = st.get("go_monthly_pct")
    w_rem = _fmt_remaining(weekly_dt, now_utc) if weekly_dt else (st.get("weekly_reset_text") or "-")
    m_rem = _fmt_remaining(monthly_dt, now_utc) if monthly_dt else (st.get("monthly_reset_text") or "-")
    renews = _fmt_tr_date(monthly_dt) if monthly_dt else (st.get("renews_text") or "-")

    # v6 sablon kurallari: bos satir YOK, ayirici cizgi YOK, bullet YOK, [ref=..] YOK
    lines = [
        "*📊 OpenCode Kullanım Özeti*",
        f"🕐 {now_loc.strftime('%d.%m.%Y %H:%M')}",
        f"🔢 Toplam: {fmt_tokens(total)}",
        f"📈 Son 5 saat: {fmt_tokens(sums['last5h'])}",
        f"📆 Son 7 gün: {fmt_tokens(sums['last7d'])}",
        f"🗓️ Son 30 gün: {fmt_tokens(sums['last30d'])}",
        "*🚀 Go Pencereleri*",
        f"5 saatlik: %{p5 if p5 is not None else '-'}",
        f"Haftalık: %{pw if pw is not None else '-'} (kalan {w_rem})",
        f"Aylık: %{pm if pm is not None else '-'} (kalan {m_rem})",
        f"Yenileme: {renews}",
        f"🔔 Eşik: {block}×10M aşıldı",
        f"Sonraki: {fmt_tokens(next_thresh)}",
    ]
    # Guvenlik sanitizasyonu: ham snapshot ref'leri veya bos satir asla gecmesin
    clean_lines = [
        re.sub(r"\[ref=[^\]]+\]", "", ln).strip()
        for ln in lines
        if ln and ln.strip()
    ]
    text = "\n".join(clean_lines)

    if update_state:
        st["last_total"] = total
        st["last_block"] = block
        st["updated_at"] = now_utc.isoformat().replace("+00:00", "Z")
        db.write_json_atomic(state_path, st)

    return {
        "ok": True,
        "now": config.now_iso(),
        "sums": sums,
        "parts": q["parts"],
        "block_10m": block,
        "next_threshold": next_thresh,
        "weekly_remaining": w_rem,
        "monthly_remaining": m_rem,
        "renews": renews,
        "template_version": "v6",
        "line_count": len(clean_lines),
        "text": text,
    }
