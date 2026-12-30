# -*- coding: utf-8 -*-
"""Sabit Saatli Gunluk Tek-Sayfa Yonetici Ozeti Otomasyonu (Round 10 Y6, v2.21).

Amac:
- Her gun sabit saatte (varsayilan 21:00 +03:00) Durum & Rapor kanalina (`status`)
  tek sayfalik net ozet uretir: bugunku join/istek, konu verimi, 24s token/butce, alarmlar, yedek/drill.
- Idempotent: state['last_daily_digest_date'] ile ayni gun icinde ikinci kez kuyruklamaz (--force haric).
- `meta.protected = True` ile isaretlenir -> auto_periodic status yenilemesi ASLA ezmez!
"""

from . import comptia, config, core, db, token_economy, topics, watchdog


def build_daily_digest(conn, now=None):
    """Tek sayfalik gunluk ozet (hem yapilandirilmis JSON hem ~750 B Markdown metin)."""
    now_dt = now or config.now()
    today = config.today_str(now_dt)
    g = core.guard(conn)
    cnt = g["counts"]
    wd = watchdog.check_health(conn)
    tdash = topics.topic_yield_dashboard(conn)
    comp = token_economy.session_compaction_plan(hours=24)

    trow = conn.execute(
        "SELECT COUNT(*) tot, "
        "SUM(CASE WHEN outcome='joined' THEN 1 ELSE 0 END) j, "
        "SUM(CASE WHEN outcome='requested' THEN 1 ELSE 0 END) r, "
        "SUM(CASE WHEN outcome='expired' THEN 1 ELSE 0 END) e "
        "FROM attempts WHERE substr(ts,1,10)=?",
        (today,),
    ).fetchone()
    t_tot = int((trow["tot"] if trow else 0) or 0)
    t_j = int((trow["j"] if trow else 0) or 0)
    t_r = int((trow["r"] if trow else 0) or 0)
    t_e = int((trow["e"] if trow else 0) or 0)

    topic_bits = [
        f"{t['slug']}:{t['pending_check']}p/{t['joined']}j"
        for t in (tdash.get("topics") or [])[:5]
    ]
    drill = db.get_state(conn, "last_restore_drill", None) or {}
    drill_txt = f"OK ({drill.get('drill_ms')}ms)" if drill.get("ok") else "henuz yok"

    lines = [
        f"📋 HajjBot Günlük Özet — {today} ({now_dt.strftime('%H:%M')})",
        f"• Durum: {'DURAKLATILDI' if g['paused'] else 'AKTİF'} | Watchdog: {wd.get('overall')} ({len(wd.get('issues') or [])} bulgu)",
        f"• Bugün Join: +{t_j} sohbet açık, +{t_r} istek, {t_e} expired (toplam {t_tot} deneme | cap {g['used']}/{g['cap']})",
        f"• Toplam Havuz: {g['total_groups']} grup | {cnt['joinedChat']} açık | {cnt['requested']} istek | {cnt['pendingCheck']} bekleyen",
        f"• Konu Verimi: {' | '.join(topic_bits) or '-'}",
        f"• Token/Bağlam: {comp.get('over_budget_count', '?')}/{comp.get('total_audited', '?')} bütçe üstü (ort. {comp.get('avg_per_turn_before_K', '?')}K/tur)",
        f"• Mesaj Bütünlüğü: kayıp={((wd.get('outbox_integrity') or {}).get('lost_messages_count', 0))} | Restore Provası: {drill_txt}",
    ]
    text = "\n".join(lines)
    return {
        "ok": True,
        "date": today,
        "at": now_dt.isoformat(timespec="seconds"),
        "at_utc": config.now_utc_iso(),
        "bytes": len(text.encode("utf-8")),
        "today_attempts": {"total": t_tot, "joined": t_j, "requested": t_r, "expired": t_e},
        "counts": cnt,
        "watchdog_overall": wd.get("overall"),
        "issues_count": len(wd.get("issues") or []),
        "text": text,
    }


def maybe_queue_daily_digest(conn, target_hour=21, force=False, now=None):
    """Sabit saatte (varsayilan 21:00) gunluk ozeti Durum grubuna idempotent olarak kuyruklar."""
    now_dt = now or config.now()
    today = config.today_str(now_dt)
    last_date = db.get_state(conn, "last_daily_digest_date", None)
    if (not force) and last_date == today:
        return {"ok": True, "queued": False, "reason": "already_sent_today", "date": today}
    if (not force) and now_dt.hour < int(target_hour):
        return {
            "ok": True,
            "queued": False,
            "reason": f"before_target_hour:{now_dt.hour}<{int(target_hour)}",
            "date": today,
            "target_hour": int(target_hour),
        }
    dig = build_daily_digest(conn, now=now_dt)
    item = comptia.queue_message(
        dig["text"],
        kind="daily_report",
        channel="status",
        meta={"protected": True, "daily_digest_date": today},
    )
    if item:
        db.set_state(conn, "last_daily_digest_date", today)
        conn.commit()
    return {
        "ok": bool(item),
        "queued": bool(item),
        "date": today,
        "message_id": (item or {}).get("id"),
        "digest": dig,
    }
