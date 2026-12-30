# -*- coding: utf-8 -*-
"""Verimlilik metrikleri, kaynak 429/captcha rotasyonu ve Join kalite kapisi (Bolum 5e, v2.13).

- agent_runs + attempts uzerinden ajan basina tur suresi, basari/atlama orani ve 429/captcha orani.
- Kaynak/motor bazli 429/captcha blokaj tarihcesi + otomatik soguma (15dk -> 45dk -> 2sa) ve
  saglikli alternatif kaynak onerisi.
- Hac/Umre anahtar kelime kalite kapisi (join-ajani.md (a)) + reddedilen/ertelenen adaylarin
  logs/join-quality-feedback.jsonl uzerinden Arastirma/Liste ajanlariyla paylasimi.
- Gereksiz Join turu onleyici kapi (wa-join QR/recovery beklemesindeyken 2 ms erken cikis).
"""

import json
import re
from datetime import timedelta

from . import config, core, db, tab_lease

SOURCE_HEALTH_KEY = "source_health"
_BACKOFF_MINUTES = (15, 30, 60, 90)
DIVERSIFIED_SOURCES = (
    "whatsapp-ici",
    "tme-web",
    "tr-dir",
    "bing",
    "duckduckgo",
    "ddg_html",
    "yahoo",
    "yandex_tr",
    "brave",
    "mojeek",
    "google",
    "facebook",
    "instagram",
    "youtube",
    "tiktok",
    "t.me",
    "websearch",
)
# Round-22 P1 #9 / F3: 0 joined ureten olu kaynaklar rotasyondan otomatik dusurulur
DEAD_ZERO_JOIN_SOURCES = frozenset({"ecosia", "watmes.com", "startpage"})
CORE_SEARCH_ENGINES = (
    "websearch",
    "google",
    "bing",
    "duckduckgo",
    "ddg_html",
    "yahoo",
    "yandex_tr",
    "brave",
    "mojeek",
)
UNHEALTHY_TAB_STATES = frozenset(
    {
        "missing",
        "absent",
        "closed",
        "blank",
        "blank_or_wrong_url",
        "blank_or_eval_error",
        "eval_error",
        "unhealthy",
        "syncing",
    }
)

# join-ajani.md (a) + cok dilli Hac/Umre cekirdek anahtar kelimeleri
HAJJ_UMRAH_RE = re.compile(
    r"(?:hac|hacc|umre|umrah|hajj|haj|mekke|medine|makkah|madinah|mecca|medina|"
    r"kutsal\s*toprak|kafile|tavaf|haremeyn|haramain|haramayn|ihram|kabe|kaaba|"
    r"umroh|haji|manasik|ziarah|mutawif|muthawif|omra|omrah|pelerinage|хадж|умра|"
    r"حج|عمرة|عمره|مكة|مكه|المدينة|المدينه|الحرمين|مناسك|طواف|زيارة|اعتمار)",
    re.IGNORECASE,
)

# Komple Paket #4: Kesin ilgisiz/spam/webinar engelleme listesi (icinde keyword gecse bile reddedilir!)
OFF_TOPIC_BLOCK_RE = re.compile(
    r"(?:webinar|zoom\s*(?:class|link|meeting)|forex|crypto|bitcoin|btc\b|usdt|trading\s*signal|"
    r"signals?\s*group|betting|casino|gambling|loan\s*offer|dropship|reseller|discount\s*deals?|"
    r"online\s*shopping|movie\s*download|cricket\s*live|pubg|freefire|job\s*alert|internship|"
    r"dating|onlyfans|airdrop|mlm|pyramid|giveaway\s*promo|marketing\s*agency|earn\s*money\s*online)",
    re.IGNORECASE,
)


def _feedback_path():
    return config.ROOT / "logs" / "join-quality-feedback.jsonl"


def check_join_quality_gate(group_row, topic=None):
    """Bir adayın ad+note+hint alanlarinda konu-agnostik kalite kapisi + spam/webinar kontrolu (Round 4 E1)."""
    if not isinstance(group_row, dict):
        return {
            "passed": False,
            "reason": "invalid_row",
            "matched_keywords": [],
            "blocked_keywords": [],
        }
    eff_topic = str(topic or group_row.get("topic") or "hac-umre").strip().lower()
    if eff_topic != "hac-umre":
        from . import topics

        return topics.score_topic_relevance(group_row, topic_slug=eff_topic)

    try:
        from . import priority as _prio_norm

        _norm = _prio_norm.normalize_stylized
    except Exception:
        _norm = lambda x: str(x or "")
    name = str(group_row.get("name") or "")
    hay = _norm(
        " ".join(
            str(group_row.get(k) or "") for k in ("name", "hint", "note", "region")
        )
    )
    blocked = sorted(
        {
            m.group(0).lower()
            for m in OFF_TOPIC_BLOCK_RE.finditer(
                _norm(name + " " + str(group_row.get("hint") or ""))
            )
        }
    )
    if blocked:
        return {
            "passed": False,
            "topic": "hac-umre",
            "code": group_row.get("code"),
            "name": name,
            "matched_keywords": [],
            "blocked_keywords": blocked[:6],
            "recommended_defer_seconds": 86400,
            "reason": "off_topic_blocked:" + blocked[0],
        }
    # Round-23d: adi baska dini gelenege ait gruplar (notta umre gecse bile) reddedilir
    if re.search(
        r"(?:\b(?:ges[ùu]|jesus|christ(?:ian)?|cristo|kilise|church|vatican|sinagog|buddh|hindu|hristiyan)\b)",
        _norm(name),
        re.IGNORECASE,
    ):
        return {
            "passed": False,
            "topic": "hac-umre",
            "code": group_row.get("code"),
            "name": name,
            "matched_keywords": [],
            "blocked_keywords": ["other_religion_name"],
            "recommended_defer_seconds": 86400,
            "reason": "off_topic_other_religion",
        }
    # Round-23: haber/medya kanallari, adi Hac/Umre/Isla mi icermiyorsa notta tek gecen "hac" ile kabul edilmez
    if re.search(
        r"(?:\b(?:son\s+dakika|haber(?:ler)?|gazete|medyascope|news|press)\b|\b[\w-]+\.com\.tr\b)",
        _norm(name),
        re.IGNORECASE,
    ):
        try:
            from . import priority as _prio_news

            _nn = _prio_news.normalize_stylized(name)
            if not (
                _prio_news.TR_HAC_UMRE_NAME_RE.search(_nn)
                or _prio_news.TR_ISLAMIC_NAME_RE.search(_nn)
            ):
                return {
                    "passed": False,
                    "topic": "hac-umre",
                    "code": group_row.get("code"),
                    "name": name,
                    "matched_keywords": [],
                    "blocked_keywords": ["news_media_off_topic"],
                    "recommended_defer_seconds": 86400,
                    "reason": "off_topic_news_media",
                }
        except Exception:
            pass
    matches = sorted({m.group(0).lower() for m in HAJJ_UMRAH_RE.finditer(hay)})
    if not matches:
        try:
            from . import priority as _prio_gate

            ok_tr, tr_rsn = _prio_gate.classify_tr_join_candidate(group_row)
            if ok_tr:
                matches = [tr_rsn]
        except Exception:
            pass
    passed = len(matches) > 0
    outcome_risk = None
    if passed and group_row.get("_outcome_model") is not None:
        from . import outcome_learner

        outcome_risk = outcome_learner.assess_candidate(
            group_row, group_row.get("_outcome_model")
        )
        if outcome_risk.get("recommend_defer"):
            passed = False
            return {
                "passed": False,
                "topic": "hac-umre",
                "code": group_row.get("code"),
                "name": name,
                "matched_keywords": matches[:6],
                "blocked_keywords": [],
                "outcome_risk": outcome_risk,
                "recommended_defer_seconds": 86400
                if outcome_risk.get("likely_already_member")
                else 7200,
                "reason": "outcome_learned:" + outcome_risk["reason"],
            }
    return {
        "passed": passed,
        "topic": "hac-umre",
        "code": group_row.get("code"),
        "name": name,
        "matched_keywords": matches[:6],
        "blocked_keywords": [],
        "outcome_risk": outcome_risk,
        "recommended_defer_seconds": 0 if passed else 3600,
        "reason": "ok" if passed else "no_hajj_umrah_keyword",
    }


def record_quality_feedback(code, name, reason, source="", defer_seconds=3600):
    """Join kalite-kapisi reddi veya katilim engelini Arastirma/Liste ajanlariyla paylasir."""
    p = _feedback_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": config.now_iso(),
        "code_suffix": str(code or "")[-6:],
        "name": str(name or "")[:100],
        "reason": str(reason or "off_topic"),
        "source": str(source or "")[:80],
        "defer_seconds": int(defer_seconds or 0),
    }
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ok": True, "recorded": rec}


def recent_quality_feedback(limit=25):
    p = _feedback_path()
    if not p.exists():
        return {"ok": True, "count": 0, "items": [], "top_rejected_sources": []}
    items = []
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-200:]:
        try:
            items.append(json.loads(ln))
        except Exception:
            continue
    by_src = {}
    for it in items:
        s = it.get("source") or "unknown"
        by_src[s] = by_src.get(s, 0) + 1
    top_src = sorted(
        [{"source": k, "rejections": v} for k, v in by_src.items()],
        key=lambda x: -x["rejections"],
    )[:10]
    return {
        "ok": True,
        "count": len(items),
        "items": items[-int(limit) :],
        "top_rejected_sources": top_src,
    }


def should_skip_join_turn(conn, check_browse=True):
    """Join turu tarayici acmadan once gereksiz bos turlari 2 ms'de keser (Bolum 5e + Round 3 Madde 7)."""
    g = core.guard(conn)
    if not g.get("can_attempt"):
        return {
            "skip": True,
            "reason": g.get("reason") or "guard_blocked",
            "wait_seconds": g.get("wait_seconds", 0),
        }
    tl = tab_lease.status(conn)
    base = tl.get("baseline") or {}
    if base.get("qr_required"):
        return {
            "skip": True,
            "reason": "wa_qr_required",
            "detail": "WhatsApp Web QR girisi bekleniyor; gereksiz join turu atlandi",
        }
    if tl.get("locked") and tl.get("owner") in ("recovery", "duzeltme"):
        return {
            "skip": True,
            "reason": "wa_tab_recovery_in_progress",
            "holder": tl.get("owner"),
            "remaining_seconds": tl.get("remaining_seconds", 0),
        }
    # Round 3 Madde 7: Son 10 dk icinde wa-join sekmesi sagliksiz (eval_error/missing/blank/syncing) gozlendiyse bos tur acma!
    base_state = str(base.get("state") or "").strip().lower()
    obs_dt = (
        config.parse_iso(base.get("observed_at")) if base.get("observed_at") else None
    )
    obs_age_s = max(0, int((config.now() - obs_dt).total_seconds())) if obs_dt else None
    if base_state in UNHEALTHY_TAB_STATES and (obs_age_s is None or obs_age_s <= 600):
        return {
            "skip": True,
            "reason": "wa_tab_unhealthy:" + base_state,
            "detail": f"wa-join sekmesi sagliksiz ({base_state}, {obs_age_s}s once {base.get('last_observer') or '?'} tarafindan gozlendi); gereksiz join turu atlandi",
            "observed_age_seconds": obs_age_s,
            "unhealthy_streak": int(base.get("unhealthy_streak") or 0),
        }
    if check_browse:
        try:
            from . import browse_health

            bh = browse_health.check_relay_health(port=19988, run_cli_status=False)
            if bh.get("state") in (
                "relay_down",
                "zombie_half_open",
                "extension_disconnected_long",
            ):
                return {
                    "skip": True,
                    "reason": "browse_relay_unhealthy:" + str(bh.get("state")),
                    "detail": f"Browse role/eklenti sagliksiz ({bh.get('state')}); join turu once role onarimini beklemeli",
                }
        except Exception:
            pass
    return {"skip": False, "reason": "ready"}


def live_source_quality_stats(conn):
    """Round 3 Madde 7: Canli DB verisinden kaynak/dil bazli join donusum + spam/expired oranlari."""
    rows = conn.execute(
        """SELECT COALESCE(NULLIF(source,''), '?') src,
                  COUNT(*) total,
                  SUM(CASE WHEN status IN ('joined','requested') THEN 1 ELSE 0 END) converted,
                  SUM(CASE WHEN status='joined' THEN 1 ELSE 0 END) joined,
                  SUM(CASE WHEN status='pending_check' THEN 1 ELSE 0 END) pending,
                  SUM(CASE WHEN status IN ('expired','skipped_irrelevant','skipped_community') THEN 1 ELSE 0 END) rejected
           FROM groups GROUP BY src ORDER BY total DESC LIMIT 25"""
    ).fetchall()
    items = []
    low_quality = []
    for r in rows:
        decided = int(r["converted"] or 0) + int(r["rejected"] or 0)
        conv_pct = (
            round(100.0 * int(r["converted"] or 0) / decided, 1)
            if decided > 0
            else None
        )
        rej_pct = (
            round(100.0 * int(r["rejected"] or 0) / decided, 1) if decided > 0 else None
        )
        entry = {
            "source": r["src"],
            "total": int(r["total"] or 0),
            "pending": int(r["pending"] or 0),
            "joined": int(r["joined"] or 0),
            "converted": int(r["converted"] or 0),
            "rejected": int(r["rejected"] or 0),
            "decided": decided,
            "conversion_pct": conv_pct,
            "rejection_pct": rej_pct,
        }
        items.append(entry)
        if decided >= 5 and rej_pct is not None and rej_pct >= 70.0:
            low_quality.append(entry["source"])
    return {
        "ok": True,
        "sources": items,
        "low_quality_sources": low_quality,
    }


def source_diversity_report(conn):
    """Round 3 Madde 8: Arama motoru vs sosyal medya kaynak cesitliligi ve verimlilik verisi."""
    social_tokens = (
        "facebook",
        "instagram",
        "tiktok",
        "youtube",
        "t.me",
        "telegram",
        "twitter",
        "x.com",
        "threads",
        "snapchat",
    )
    rows = conn.execute(
        "SELECT COALESCE(NULLIF(source,''), '?') src, COUNT(*) total, "
        "SUM(CASE WHEN status='joined' THEN 1 ELSE 0 END) joined, "
        "SUM(CASE WHEN status='pending_check' THEN 1 ELSE 0 END) pending "
        "FROM groups GROUP BY src ORDER BY total DESC"
    ).fetchall()
    buckets = {
        "search_engines": {"total": 0, "joined": 0, "pending": 0, "sources": []},
        "social_platforms": {"total": 0, "joined": 0, "pending": 0, "sources": []},
    }
    grand_total = 0
    for r in rows:
        src = str(r["src"])
        s_low = src.lower()
        t = int(r["total"] or 0)
        j = int(r["joined"] or 0)
        p = int(r["pending"] or 0)
        grand_total += t
        key = (
            "social_platforms"
            if any(tok in s_low for tok in social_tokens)
            else "search_engines"
        )
        buckets[key]["total"] += t
        buckets[key]["joined"] += j
        buckets[key]["pending"] += p
        if len(buckets[key]["sources"]) < 12:
            buckets[key]["sources"].append(
                {"source": src, "total": t, "joined": j, "pending": p}
            )
    se_pct = (
        round(100.0 * buckets["search_engines"]["total"] / grand_total, 1)
        if grand_total
        else 0.0
    )
    soc_pct = (
        round(100.0 * buckets["social_platforms"]["total"] / grand_total, 1)
        if grand_total
        else 0.0
    )
    return {
        "ok": True,
        "grand_total": grand_total,
        "search_engines_pct": se_pct,
        "social_platforms_pct": soc_pct,
        "distinct_sources": len(rows),
        "buckets": buckets,
    }


def research_backpressure_status(conn):
    """Round 3 Madde 8 & 9: Kuyruk doymus veya tum arama motorlari 429 duvarindaysa token yakimini durdur/kis."""
    cfg_r = config.CONFIG.get("research") or {}
    sat_cap = int(cfg_r.get("queue_saturation_cap", 800))
    pending = int(
        conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE status='pending_check'"
        ).fetchone()["c"]
        or 0
    )
    sh = get_source_health(conn, candidates=DIVERSIFIED_SOURCES)
    blocked = set(sh.get("blocked_sources") or []) | set(DEAD_ZERO_JOIN_SOURCES)
    blocked_core = sorted(
        (set(sh.get("blocked_sources") or [])) & set(CORE_SEARCH_ENGINES)
    )
    clean_recommended = [s for s in (sh.get("recommended") or []) if s not in blocked]

    recent = conn.execute(
        "SELECT status, COALESCE(summary,'') s FROM agent_runs WHERE agent LIKE 'research-%' ORDER BY id DESC LIMIT 12"
    ).fetchall()
    zero_yield_runs = sum(
        1
        for r in recent
        if (
            "0 kod" in r["s"].lower()
            or "0 yeni" in r["s"].lower()
            or r["status"] == "error"
        )
    )
    zero_yield_pct = round(100.0 * zero_yield_runs / len(recent), 1) if recent else 0.0

    reasons = []
    default_conc = int(cfg_r.get("default_batch_size", 5))
    rec_conc = default_conc
    # Round-21 E7: Kademeli geri-basinc salinim egrisi (>=800->2, 600..799->3, 400..599->4, <400->5)
    t_high = sat_cap
    t_mid = max(200, int(sat_cap * 0.75))
    t_low = max(100, int(sat_cap * 0.50))
    if pending >= t_high:
        reasons.append(f"queue_saturated:{pending}>={t_high}")
        rec_conc = min(rec_conc, 2)
    elif pending >= t_mid:
        reasons.append(f"queue_elevated:{pending}>={t_mid}")
        rec_conc = min(rec_conc, 3)
    elif pending >= t_low:
        rec_conc = min(rec_conc, 4)
    if len(blocked_core) >= 3:
        reasons.append(f"engines_429_wall:{','.join(blocked_core)}")
        rec_conc = min(rec_conc, 1)
    if len(recent) >= 6 and zero_yield_pct >= 80.0:
        reasons.append(f"zero_yield_streak:{zero_yield_pct}%")
        rec_conc = min(rec_conc, 1)

    throttled = len(reasons) > 0
    return {
        "ok": True,
        "throttled": throttled,
        "recommended_concurrency": rec_conc,
        "default_concurrency": default_conc,
        "pending_check": pending,
        "queue_saturation_cap": sat_cap,
        "release_tiers": {
            f">={t_high}": min(default_conc, 2),
            f"{t_mid}..{t_high - 1}": min(default_conc, 3),
            f"{t_low}..{t_mid - 1}": min(default_conc, 4),
            f"<{t_low}": default_conc,
        },
        "blocked_core_engines": blocked_core,
        "clean_recommended_sources": clean_recommended[:6],
        "recent_zero_yield_pct": zero_yield_pct,
        "reasons": reasons,
    }


def _source_health_state_key(topic=None):
    t = str(topic or "").strip().lower()
    if not t or t == "hac-umre":
        return SOURCE_HEALTH_KEY
    return f"{SOURCE_HEALTH_KEY}:{t}"


def record_source_outcome(conn, source, outcome="ok", note="", added=0, topic=None):
    """Arastirma kaynagi/arama motoru sonucunu konu-bazinda (Round 4 E3) veya global kaydeder."""
    src = str(source or "").strip().lower()
    if not src:
        raise ValueError("source bos olamaz")
    out = str(outcome or "ok").strip().lower()
    if out not in ("ok", "429", "captcha", "zero_yield", "error"):
        raise ValueError(f"Gecersiz outcome: {out!r}")

    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    state_key = _source_health_state_key(topic)
    sh = db.get_state(conn, state_key, {}) or {}
    if not isinstance(sh, dict):
        sh = {}
    rec = sh.get(src) or {
        "source": src,
        "ok": 0,
        "rate_429": 0,
        "captcha": 0,
        "zero_yield": 0,
        "error": 0,
        "added_total": 0,
        "consecutive_blocks": 0,
        "cooldown_until": None,
        "last_outcome": None,
        "last_at": None,
    }
    if out == "ok":
        rec["ok"] = int(rec.get("ok", 0)) + 1
        rec["added_total"] = int(rec.get("added_total", 0)) + max(0, int(added or 0))
        rec["consecutive_blocks"] = 0
        rec["cooldown_until"] = None
    elif out == "429":
        rec["rate_429"] = int(rec.get("rate_429", 0)) + 1
        rec["consecutive_blocks"] = min(8, int(rec.get("consecutive_blocks", 0)) + 1)
    elif out == "captcha":
        rec["captcha"] = int(rec.get("captcha", 0)) + 1
        rec["consecutive_blocks"] = min(8, int(rec.get("consecutive_blocks", 0)) + 1)
    elif out == "zero_yield":
        rec["zero_yield"] = int(rec.get("zero_yield", 0)) + 1
    else:
        rec["error"] = int(rec.get("error", 0)) + 1
        rec["consecutive_blocks"] = min(8, int(rec.get("consecutive_blocks", 0)) + 1)

    cb = int(rec.get("consecutive_blocks", 0))
    if cb >= 3:
        idx = min(len(_BACKOFF_MINUTES) - 1, cb - 3)
        rec["cooldown_until"] = (
            now + timedelta(minutes=_BACKOFF_MINUTES[idx])
        ).isoformat(timespec="seconds")

    rec["last_outcome"] = out
    rec["last_at"] = now_s
    if note:
        rec["last_note"] = str(note)[:140]
    sh[src] = rec
    db.set_state(conn, state_key, sh)
    conn.commit()
    return {"ok": True, "topic": topic or "hac-umre", "source_health": rec}


def get_source_health(conn, candidates=None, topic=None):
    """Tum kaynaklarin 429/captcha blokaj durumunu konu-bazinda (E3) ve temiz alternatifleri dondurur."""
    now = config.now()
    state_key = _source_health_state_key(topic)
    sh = db.get_state(conn, state_key, {}) or {}
    if not isinstance(sh, dict):
        sh = {}
    items = []
    blocked = []
    decayed_any = False
    for src, rec in sorted(sh.items()):
        cd = config.parse_iso(rec.get("cooldown_until"))
        in_cd = bool(cd and cd > now)
        # Round 6 A4: 3+ saat soguma bitmis ve taze blokaj almamis kaynaklarda consecutive_blocks otomatik iyilesir (207 takilmasi YOK!)
        last_dt = config.parse_iso(rec.get("last_at"))
        if (
            (not in_cd)
            and int(rec.get("consecutive_blocks") or 0) > 0
            and last_dt
            and (now - last_dt).total_seconds() >= 10800
        ):
            rec["consecutive_blocks"] = 0
            rec["cooldown_until"] = None
            decayed_any = True
        rem_min = round((cd - now).total_seconds() / 60.0, 1) if in_cd else 0.0
        total = (
            int(rec.get("ok", 0))
            + int(rec.get("rate_429", 0))
            + int(rec.get("captcha", 0))
            + int(rec.get("zero_yield", 0))
            + int(rec.get("error", 0))
        )
        block_cnt = int(rec.get("rate_429", 0)) + int(rec.get("captcha", 0))
        entry = {
            **rec,
            "total_calls": total,
            "block_rate_pct": round(100.0 * block_cnt / total, 1) if total else 0.0,
            "in_cooldown": in_cd,
            "cooldown_remaining_min": rem_min,
        }
        items.append(entry)
        if in_cd:
            blocked.append(src)

    # Aday kaynak listesi verilirse (veya varsayilan cesitlendirilmis havuz) sogumada olanlari arkaya at
    cand_list = list(candidates) if candidates else list(DIVERSIFIED_SOURCES)
    scored = []
    for c in cand_list:
        k = str(c).strip().lower()
        r = sh.get(k) or {}
        cd = config.parse_iso(r.get("cooldown_until"))
        in_cd = bool(cd and cd > now)
        blocks = int(r.get("rate_429", 0)) + int(r.get("captcha", 0))
        added = int(r.get("added_total", 0))
        scored.append((1 if in_cd else 0, blocks, -added, k))
    scored.sort()
    recommended = [x[3] for x in scored if x[0] == 0] or [x[3] for x in scored]

    if decayed_any:
        try:
            db.set_state(conn, state_key, sh)
            conn.commit()
        except Exception:
            pass
    return {
        "ok": True,
        "topic": topic or "hac-umre",
        "now": now.isoformat(timespec="seconds"),
        "sources": items,
        "blocked_sources": blocked,
        "recommended": recommended,
    }


def reset_source_health(conn, sources=None, topic=None):
    """Round 6 A4: Zehirlenmis veya eski 429 soguma kayitlarini guvenle sifirlar."""
    state_key = _source_health_state_key(topic)
    sh = db.get_state(conn, state_key, {}) or {}
    if not isinstance(sh, dict):
        sh = {}
    targets = [
        str(s).strip().lower() for s in (sources or list(sh.keys())) if str(s).strip()
    ]
    reset_list = []
    for k in targets:
        if k in sh:
            sh[k]["consecutive_blocks"] = 0
            sh[k]["cooldown_until"] = None
            reset_list.append(k)
    db.set_state(conn, state_key, sh)
    conn.commit()
    return {"ok": True, "topic": topic or "hac-umre", "reset_sources": reset_list}


def cadence_alignment_audit(conn):
    """Round 4 C1: Join kadansi (interval) vs 300sn guard cakismasini ve son skip/deneme oranini olcer."""
    tl_audit = tab_lease.lease_cadence_audit(conn)
    today = config.today_str()
    rows = conn.execute(
        "SELECT status, COUNT(*) c FROM agent_runs WHERE agent='join' AND started_at LIKE ? GROUP BY status",
        (today + "%",),
    ).fetchall()
    by_st = {r["status"]: int(r["c"]) for r in rows}
    attempts_today = int(
        conn.execute(
            "SELECT COUNT(*) c FROM attempts WHERE ts LIKE ?", (today + "%",)
        ).fetchone()["c"]
        or 0
    )
    skipped_today = by_st.get("skipped", 0)
    total_join_runs = sum(by_st.values())
    skip_ratio = (
        round(100.0 * skipped_today / total_join_runs, 1) if total_join_runs else 0.0
    )
    return {
        **tl_audit,
        "today_join_runs": total_join_runs,
        "today_attempts": attempts_today,
        "today_skipped_runs": skipped_today,
        "today_skip_ratio_pct": skip_ratio,
        "by_status": by_st,
    }


def token_cost_efficiency(conn, db_path=None):
    """Komple Paket #8: Son 24 saatteki OpenCode token tuketimi ile yeni grup / katilim basina maliyet metrigi."""
    from . import usage_monitor

    now = config.now()
    cutoff = (now - timedelta(hours=24)).isoformat(timespec="seconds")
    new_groups_24h = int(
        conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE found_at >= ?", (cutoff,)
        ).fetchone()["c"]
        or 0
    )
    joined_24h = int(
        conn.execute(
            "SELECT COUNT(*) c FROM attempts WHERE outcome='joined' AND ts >= ?",
            (cutoff,),
        ).fetchone()["c"]
        or 0
    )
    requested_24h = int(
        conn.execute(
            "SELECT COUNT(*) c FROM attempts WHERE outcome='requested' AND ts >= ?",
            (cutoff,),
        ).fetchone()["c"]
        or 0
    )
    tok_total = 0
    tok_input = 0
    tok_output = 0
    tok_ok = False
    try:
        rep = usage_monitor.build_usage_report(db_path=db_path, update_state=False)
        if rep.get("ok"):
            sums = rep.get("sums") or {}
            tok_total = int(sums.get("total") or 0)
            tok_input = int(sums.get("input") or 0)
            tok_output = int(sums.get("output") or 0)
            tok_ok = True
    except Exception:
        pass
    return {
        "ok": True,
        "window_hours": 24,
        "tokens_available": tok_ok,
        "tokens_total": tok_total,
        "tokens_input": tok_input,
        "tokens_output": tok_output,
        "new_groups_24h": new_groups_24h,
        "joined_24h": joined_24h,
        "requested_24h": requested_24h,
        "tokens_per_new_group": round(tok_total / new_groups_24h)
        if (tok_ok and new_groups_24h > 0)
        else None,
        "tokens_per_successful_join": round(tok_total / (joined_24h + requested_24h))
        if (tok_ok and (joined_24h + requested_24h) > 0)
        else None,
    }


def compute_agent_metrics(conn, recent_limit=60):
    """Bolum 5e: agent_runs tablosundan tur suresi, basari/atlama ve 429/captcha oranlari."""
    rows = conn.execute(
        "SELECT id, agent, started_at, ended_at, status, summary FROM agent_runs ORDER BY id DESC LIMIT 1200"
    ).fetchall()

    by_agent = {}
    recent_research = []
    for r in rows:
        name = r["agent"]
        st = (r["status"] or "unknown").lower()
        summ = (r["summary"] or "").lower()
        dur = None
        if r["started_at"] and r["ended_at"]:
            d0 = config.parse_iso(r["started_at"])
            d1 = config.parse_iso(r["ended_at"])
            if d0 and d1 and d1 >= d0:
                dur = (d1 - d0).total_seconds()
        is_429 = ("429" in summ) or ("rate limit" in summ) or ("too many" in summ)
        is_cap = ("captcha" in summ) or ("recaptcha" in summ) or ("turnstile" in summ)

        if name.startswith("research-") and len(recent_research) < int(recent_limit):
            recent_research.append({"is_429": is_429, "is_cap": is_cap, "status": st})

        b = by_agent.setdefault(
            name,
            {
                "agent": name,
                "total": 0,
                "done": 0,
                "skipped": 0,
                "stale": 0,
                "error": 0,
                "running": 0,
                "hits_429": 0,
                "hits_captcha": 0,
                "_durs": [],
            },
        )
        b["total"] += 1
        if st in ("done", "skipped", "stale", "error", "running"):
            b[st] += 1
        if is_429:
            b["hits_429"] += 1
        if is_cap:
            b["hits_captcha"] += 1
        if dur is not None and dur <= 3600:
            b["_durs"].append(dur)

    per_agent = []
    for name, b in sorted(by_agent.items()):
        durs = sorted(b.pop("_durs"))
        tot = b["total"] or 1
        avg_s = round(sum(durs) / len(durs), 1) if durs else None
        p50_s = round(durs[len(durs) // 2], 1) if durs else None
        p95_s = (
            round(durs[min(len(durs) - 1, int(len(durs) * 0.95))], 1) if durs else None
        )
        p99_s = (
            round(durs[min(len(durs) - 1, int(len(durs) * 0.99))], 1) if durs else None
        )
        b["success_rate_pct"] = round(100.0 * b["done"] / tot, 1)
        b["skip_rate_pct"] = round(100.0 * b["skipped"] / tot, 1)
        b["error_rate_pct"] = round(100.0 * (b["error"] + b["stale"]) / tot, 1)
        b["avg_duration_sec"] = avg_s
        b["p50_duration_sec"] = p50_s
        b["p95_duration_sec"] = p95_s
        b["p99_duration_sec"] = p99_s
        per_agent.append(b)

    rr_n = len(recent_research)
    rr_429 = sum(1 for x in recent_research if x["is_429"])
    rr_cap = sum(1 for x in recent_research if x["is_cap"])
    return {
        "ok": True,
        "now": config.now_iso(),
        "research_window": {
            "recent_runs": rr_n,
            "runs_429": rr_429,
            "rate_429_pct": round(100.0 * rr_429 / rr_n, 1) if rr_n else 0.0,
            "runs_captcha": rr_cap,
            "rate_captcha_pct": round(100.0 * rr_cap / rr_n, 1) if rr_n else 0.0,
        },
        "agents": per_agent,
        "source_health": get_source_health(conn),
        "join_turn_gate": should_skip_join_turn(conn),
        "quality_feedback": recent_quality_feedback(limit=10),
        "token_efficiency": token_cost_efficiency(conn),
    }


# ------------------------------------------------------------------ Round-22 (v2.33.0) F12/F14: Skip Analizi, Modal Analitigi & Canli Huni
def run_skip_breakdown(conn, limit=300):
    """P1 #8 / F14: Son runlardaki skip sebeplerini 5 sinifa (wait/lease/budget/no_work/other) ayirir."""
    rows = conn.execute(
        "SELECT agent, status, COALESCE(summary,'') s FROM agent_runs ORDER BY id DESC LIMIT ?",
        (max(10, int(limit or 300)),),
    ).fetchall()
    total = len(rows)
    skipped = 0
    done = 0
    stale = 0
    error = 0
    buckets = {"wait": 0, "lease": 0, "budget": 0, "no_work": 0, "other": 0}
    join_tot = join_skip = 0
    for r in rows:
        st = str(r["status"] or "").lower()
        ag = str(r["agent"] or "").lower()
        sm = str(r["s"] or "").lower()
        if ag == "join":
            join_tot += 1
        if st == "done":
            done += 1
        elif st == "stale":
            stale += 1
        elif st == "error":
            error += 1
        elif st == "skipped":
            skipped += 1
            if ag == "join":
                join_skip += 1
            if any(k in sm for k in ("wait", "cooldown", "pace", "defer", "interval")):
                buckets["wait"] += 1
            elif any(k in sm for k in ("lease", "busy", "lock", "bridge", "tab")):
                buckets["lease"] += 1
            elif any(
                k in sm for k in ("budget", "quota", "saturat", "backpressure", "cap")
            ):
                buckets["budget"] += 1
            elif any(k in sm for k in ("no_work", "empty", "no_code", "idle", "0 kod")):
                buckets["no_work"] += 1
            else:
                buckets["other"] += 1
    return {
        "ok": True,
        "window_runs": total,
        "done": done,
        "skipped": skipped,
        "stale": stale,
        "error": error,
        "skip_rate_pct": round(100.0 * skipped / max(1, total), 1),
        "join_runs_in_window": join_tot,
        "join_skip_rate_pct": round(100.0 * join_skip / max(1, join_tot), 1)
        if join_tot
        else 0.0,
        "skip_buckets": buckets,
    }


def modal_outcome_analytics(conn, hours=24.0):
    """F14: Deneme basina modal sonuc siniflandirmasi, sohbet-acik orani ve saatlik katilim hizi."""
    now = config.now()
    cutoff = (now - timedelta(hours=max(1.0, float(hours or 24.0)))).isoformat(
        timespec="seconds"
    )
    today_prefix = now.strftime("%Y-%m-%d")

    def _agg(rows):
        by_oc = {}
        durs = []
        for r in rows:
            oc = str(r["outcome"] or "unknown").lower()
            by_oc[oc] = by_oc.get(oc, 0) + 1
            if r["duration_ms"] is not None and int(r["duration_ms"]) > 0:
                durs.append(int(r["duration_ms"]))
        tot = len(rows)
        pos = (
            by_oc.get("joined", 0)
            + by_oc.get("requested", 0)
            + by_oc.get("joined_readonly", 0)
        )
        open_c = by_oc.get("joined", 0)
        return {
            "total": tot,
            "by_outcome": by_oc,
            "positive_count": pos,
            "positive_rate_pct": round(100.0 * pos / max(1, tot), 1) if tot else 0.0,
            "open_chat_joined": open_c,
            "open_chat_share_pct": round(100.0 * open_c / max(1, pos), 1)
            if pos
            else 0.0,
            "avg_duration_ms": round(sum(durs) / len(durs), 1) if durs else 0.0,
        }

    r24 = conn.execute(
        "SELECT outcome, duration_ms FROM attempts WHERE ts >= ?", (cutoff,)
    ).fetchall()
    rtoday = conn.execute(
        "SELECT outcome, duration_ms FROM attempts WHERE ts LIKE ?",
        (today_prefix + "%",),
    ).fetchall()
    rall = conn.execute("SELECT outcome, duration_ms FROM attempts").fetchall()
    return {
        "ok": True,
        "window_hours": float(hours or 24.0),
        "today": _agg(rtoday),
        "last_24h": _agg(r24),
        "all_time": _agg(rall),
    }


def live_funnel_snapshot(conn):
    """Round-22 F12: Web Panel & CLI & MCP icin birlesik canli Katilim & Arastirma Hunisi kokpiti."""
    import time as _t
    from . import (
        browse_health,
        comptia,
        identities,
        priority,
        query_intel,
        validate as val_mod,
    )
    from .agents_r11 import arastirma as ar_mod

    t0 = _t.perf_counter()
    now = config.now()
    cutoff_24h = (now - timedelta(hours=24)).isoformat(timespec="seconds")

    g = core.guard(conn)
    pool = priority.refresh_tr_eligible_pool(conn, limit=30)
    spawn = ar_mod.smart_spawn_budget(conn)
    bp = research_backpressure_status(conn)
    skips = run_skip_breakdown(conn, limit=250)
    modals = modal_outcome_analytics(conn, hours=24.0)
    val_cap = val_mod.recommended_validate_capacity(conn)
    qi = query_intel.closed_loop_rotation_feedback(conn)
    wa_uni = browse_health.unified_chrome_wa_health(run_cli_status=False)
    out_mat = comptia.channels_health_matrix()
    pv = identities.pin_visibility_report()

    new_24h_tot = int(
        conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE found_at >= ?", (cutoff_24h,)
        ).fetchone()["c"]
        or 0
    )
    new_24h_tr = int(
        conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE found_at >= ? AND lower(COALESCE(lang,'')) IN ('tr','az')",
            (cutoff_24h,),
        ).fetchone()["c"]
        or 0
    )
    new_24h_tr_elig = int(
        conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE found_at >= ? AND status='pending_check' AND lower(COALESCE(lang,'')) IN ('tr','az')",
            (cutoff_24h,),
        ).fetchone()["c"]
        or 0
    )

    return {
        "ok": True,
        "version": str(config.CONFIG.get("version") or "2.33.0"),
        "at": now.isoformat(timespec="seconds"),
        "eligible_tr": {
            "count": pool["eligible_count"],
            "starvation_alert": pool["starvation_alert"],
            "target_minimum": pool["target_minimum"],
            "score_band": pool["score_band"],
            "top_candidates": pool["top_candidates"][:6],
        },
        "join_funnel": {
            "can_attempt": g.get("can_attempt"),
            "wait_seconds": g.get("wait_seconds"),
            "used_today": g.get("used"),
            "daily_cap": g.get("cap"),
            "counts": g.get("counts"),
            "modal_analytics": modals,
        },
        "research_funnel": {
            "new_codes_24h_total": new_24h_tot,
            "new_codes_24h_tr": new_24h_tr,
            "new_codes_24h_tr_pending": new_24h_tr_elig,
            "spawn_budget": spawn,
            "backpressure": bp,
            "blocked_engines": qi.get("blocked_engines"),
            "dead_sources_excluded": qi.get("dead_sources_excluded"),
            "clean_engines": qi.get("clean_engines"),
            "pivots_recommended": qi.get("pivots_recommended"),
        },
        "validation": val_cap,
        "skip_breakdown": skips,
        "chrome_wa_unified": wa_uni,
        "outbox_pending": out_mat.get("total_pending", 0),
        "hygiene": {
            "child_sessions": pv.get("child_sessions_total"),
            "protected_pins": pv.get("pinned_count"),
        },
        "elapsed_ms": round((_t.perf_counter() - t0) * 1000.0, 2),
    }
