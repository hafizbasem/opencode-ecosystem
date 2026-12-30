# -*- coding: utf-8 -*-
"""wa-join tek-sahip sekme mutex, lease, bekleme kuyrugu ve sekme-ID sapma alarmi (Bolum 5c, v2.13).

- Tek sahip: ayni anda yalniz 1 ajan (join / bridge / recovery / wa_scan / liste) wa-join sekmesine dokunabilir.
- Claim token = tab sahibi uyumu: join run_lock aktifken onun token'i dogal sekme sahibi sayilir.
- 60 sn'yi asan turlarda token-fenced heartbeat ile kira yenilenir.
- Sekme ID degisimi (orn. 1587440335 -> 1587441896) veya wa-join kaybi gozlemlenince
  otomatik tab_ownership_violation olayi + Denetci/Koordinator alarmi uretilir.
"""

import secrets
from datetime import timedelta

from . import agent_bus, agents, config, core, db

LEASE_KEY = "wa_tab_lease"
QUEUE_KEY = "wa_tab_queue"
BASELINE_KEY = "wa_tab_baseline"
FAIRNESS_KEY = "wa_tab_fairness"

OWNER_PRIORITIES = {
    "join": 100,
    "recovery": 95,
    "duzeltme": 95,
    "bridge": 80,
    "kopru": 80,
    "wa_scan": 40,
    "wa-tarama": 40,
    "liste": 30,
    "list": 30,
}
AGING_BOOST_PER_MIN = 15
AGING_MAX_BOOST = 80
MAX_CONSECUTIVE_JOIN_BEFORE_YIELD = 2
STARVATION_YIELD_WAIT_SEC = 45


def _norm_owner(owner):
    s = str(owner or "").strip().lower()
    if not s:
        raise ValueError("Sekme sahibi (owner) bos olamaz")
    return s


def _expired(rec, now):
    if not isinstance(rec, dict) or not rec.get("expires_at"):
        return True
    exp = config.parse_iso(rec.get("expires_at"))
    return (exp is None) or (exp <= now)


def _prune_queue(q, now):
    out = []
    seen = set()
    for item in q or []:
        if not isinstance(item, dict) or not item.get("owner"):
            continue
        own = _norm_owner(item.get("owner"))
        if own in seen:
            continue
        ts = config.parse_iso(item.get("enqueued_at"))
        wait_s = max(0.0, (now - ts).total_seconds()) if ts else 0.0
        # 15 dk eski kuyruk girdilerini dusur
        if ts and wait_s > 900:
            continue
        seen.add(own)
        base_prio = int(item.get("priority", OWNER_PRIORITIES.get(own, 50)))
        aging_boost = min(AGING_MAX_BOOST, int(wait_s / 60.0) * AGING_BOOST_PER_MIN)
        enriched = dict(item)
        enriched["owner"] = own
        enriched["priority"] = base_prio
        enriched["wait_seconds"] = round(wait_s, 1)
        enriched["effective_priority"] = base_prio + aging_boost
        out.append(enriched)
    out.sort(key=lambda x: (-int(x.get("effective_priority", 50)), str(x.get("enqueued_at") or "")))
    return out


def _active_run_lock(conn, now):
    lk = db.get_state(conn, "run_lock", None)
    if lk and not _expired(lk, now):
        return lk
    return None


def status(conn):
    """wa-join sekme kilidi, kuyrugu, tab baseline ve aktif join run_lock iliskisini dondurur."""
    now = config.now()
    rec = db.get_state(conn, LEASE_KEY, None)
    active = bool(rec and not _expired(rec, now))
    rem = 0
    if active:
        exp = config.parse_iso(rec.get("expires_at"))
        rem = max(0, int((exp - now).total_seconds())) if exp else 0

    run_lk = _active_run_lock(conn, now)
    if not active and run_lk:
        # Claim token = tab sahibi (join-ajani.md (d)3)
        exp = config.parse_iso(run_lk.get("expires_at"))
        r_rem = max(0, int((exp - now).total_seconds())) if exp else 0
        rec = {
            "owner": "join",
            "token": run_lk.get("token"),
            "inherited_from": "run_lock",
            "acquired_at": run_lk.get("started_at"),
            "expires_at": run_lk.get("expires_at"),
            "purpose": run_lk.get("note") or "join run_lock",
            "tab_id": (db.get_state(conn, BASELINE_KEY, {}) or {}).get("tab_id"),
        }
        active = True
        rem = r_rem

    q = _prune_queue(db.get_state(conn, QUEUE_KEY, []), now)
    base = db.get_state(conn, BASELINE_KEY, {}) or {}
    return {
        "ok": True,
        "now": now.isoformat(timespec="seconds"),
        "group": (config.CONFIG.get("tabs") or {}).get("whatsapp_group", "wa-join"),
        "locked": active,
        "owner": rec.get("owner") if active else None,
        "token": rec.get("token") if active else None,
        "inherited_from": rec.get("inherited_from") if active else None,
        "purpose": rec.get("purpose") if active else None,
        "tab_id": rec.get("tab_id") if active else base.get("tab_id"),
        "expires_at": rec.get("expires_at") if active else None,
        "remaining_seconds": rem,
        "queue_length": len(q),
        "queue": q,
        "baseline": base,
    }


def acquire(
    conn,
    owner,
    token=None,
    lease_seconds=120,
    purpose="",
    tab_id=None,
    priority=None,
    enqueue_if_busy=True,
):
    """wa-join tek-sahip sekme kirasi al (doluysa oncelikli bekleme kuyruguna girer)."""
    from . import execution_plane

    own = _norm_owner(owner)
    execution_plane.require_opencode_plane(f"tab_lease.acquire:{own}", role=own.upper(), detail=purpose)
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    lease_s = max(15, min(600, int(lease_seconds or 120)))
    # Round-22 F6: Bridge max-hold adalet tavani (<=50sn) — KOPRU asla JOIN penceresini 114sn+ bloklayamaz!
    if own == "bridge":
        lease_s = min(lease_s, 50)
    prio = int(priority if priority is not None else OWNER_PRIORITIES.get(own, 50))

    # 1) Aktif join run_lock kontrolu: join disindaki ajanlar join aktifken sekme alamaz
    run_lk = _active_run_lock(conn, now)
    if run_lk and own not in ("join", "recovery"):
        q = _prune_queue(db.get_state(conn, QUEUE_KEY, []), now)
        pos = None
        if enqueue_if_busy:
            q = [x for x in q if x.get("owner") != own]
            q.append({"owner": own, "priority": prio, "purpose": str(purpose)[:120], "enqueued_at": now_s})
            q = _prune_queue(q, now)
            db.set_state(conn, QUEUE_KEY, q)
            conn.commit()
            pos = next((i + 1 for i, x in enumerate(q) if x.get("owner") == own), len(q))
        exp = config.parse_iso(run_lk.get("expires_at"))
        rem = max(1, int((exp - now).total_seconds())) if exp else 60
        return {
            "ok": True,
            "acquired": False,
            "reason": "join_run_lock_active",
            "holder": "join",
            "remaining_seconds": rem,
            "queued": bool(enqueue_if_busy),
            "queue_position": pos,
        }

    # 2) Mevcut wa_tab_lease kontrolu
    cur = db.get_state(conn, LEASE_KEY, None)
    if cur and not _expired(cur, now):
        same_owner = cur.get("owner") == own and (not token or cur.get("token") == token)
        if not same_owner:
            # Round 6 K4: Yuksek oncelikli ajan (orn. join=100) daha dusuk sahibine (bridge/liste/wa_scan) kibar yield sinyali birakir!
            holder_prio = int(cur.get("priority") or OWNER_PRIORITIES.get(str(cur.get("owner") or ""), 50))
            if prio > holder_prio and cur.get("yield_requested_by") != own:
                cur["yield_requested_by"] = own
                cur["yield_requested_at"] = now_s
                db.set_state(conn, LEASE_KEY, cur)
            q = _prune_queue(db.get_state(conn, QUEUE_KEY, []), now)
            pos = None
            if enqueue_if_busy:
                q = [x for x in q if x.get("owner") != own]
                q.append({"owner": own, "priority": prio, "purpose": str(purpose)[:120], "enqueued_at": now_s})
                q = _prune_queue(q, now)
                db.set_state(conn, QUEUE_KEY, q)
                pos = next((i + 1 for i, x in enumerate(q) if x.get("owner") == own), len(q))
            conn.commit()
            exp = config.parse_iso(cur.get("expires_at"))
            rem = max(1, int((exp - now).total_seconds())) if exp else 30
            return {
                "ok": True,
                "acquired": False,
                "reason": "tab_busy",
                "holder": cur.get("owner"),
                "remaining_seconds": rem,
                "yield_signaled": bool(prio > holder_prio),
                "queued": bool(enqueue_if_busy),
                "queue_position": pos,
            }

    # 2b) Round 5 Madde 3 — Oncelik Adaleti + Anti-Starvation Yaslanma Kapisi:
    # - Kuyrukta daha yuksek etkin oncelikli bir bekleyen varken dusuk oncelikli cagri one gecemez!
    # - Join art arda >=2 kira aldiysa ve bridge/liste >=45 sn bekliyorsa 1 tur yol verir (aclik = 0!).
    q_now = _prune_queue(db.get_state(conn, QUEUE_KEY, []), now)
    other_waiters = [x for x in q_now if x.get("owner") != own]
    if other_waiters and own != "recovery":
        caller_in_q = next((x for x in q_now if x.get("owner") == own), None)
        caller_eff = int(caller_in_q.get("effective_priority", prio)) if caller_in_q else prio
        top_w = other_waiters[0]
        top_eff = int(top_w.get("effective_priority", 0))
        if top_eff > caller_eff:
            pos = None
            if enqueue_if_busy:
                q2 = [x for x in q_now if x.get("owner") != own]
                q2.append({"owner": own, "priority": prio, "purpose": str(purpose)[:120], "enqueued_at": now_s})
                q2 = _prune_queue(q2, now)
                db.set_state(conn, QUEUE_KEY, q2)
                conn.commit()
                pos = next((i + 1 for i, x in enumerate(q2) if x.get("owner") == own), len(q2))
            return {
                "ok": True,
                "acquired": False,
                "reason": "higher_priority_waiting",
                "waiting_owner": top_w.get("owner"),
                "waiting_effective_priority": top_eff,
                "caller_effective_priority": caller_eff,
                "queued": bool(enqueue_if_busy),
                "queue_position": pos,
            }
        fair = db.get_state(conn, FAIRNESS_KEY, {}) or {}
        if own == "join" and fair.get("last_owner") == "join" and int(fair.get("consecutive_grants") or 0) >= MAX_CONSECUTIVE_JOIN_BEFORE_YIELD:
            starving = next((w for w in other_waiters if float(w.get("wait_seconds") or 0) >= STARVATION_YIELD_WAIT_SEC), None)
            if starving:
                return {
                    "ok": True,
                    "acquired": False,
                    "reason": "fairness_yield_to_starving_waiter",
                    "yield_to": starving.get("owner"),
                    "waiter_seconds": starving.get("wait_seconds"),
                    "consecutive_join_grants": int(fair.get("consecutive_grants") or 0),
                }

    # 3) Kirayi atomik yaz ve kuyruktan cikar
    tok = str(token or (run_lk.get("token") if (run_lk and own == "join") else "") or secrets.token_hex(6))
    exp_s = (now + timedelta(seconds=lease_s)).isoformat(timespec="seconds")
    rec = {
        "owner": own,
        "token": tok,
        "priority": prio,
        "purpose": str(purpose or own)[:140],
        "tab_id": tab_id if tab_id is not None else (cur or {}).get("tab_id"),
        "acquired_at": (cur.get("acquired_at") if (cur and cur.get("owner") == own and not _expired(cur, now)) else now_s),
        "heartbeat_at": now_s,
        "expires_at": exp_s,
        "lease_seconds": lease_s,
    }
    db.set_state(conn, LEASE_KEY, rec)
    fair = db.get_state(conn, FAIRNESS_KEY, {}) or {}
    consec = (int(fair.get("consecutive_grants") or 0) + 1) if fair.get("last_owner") == own else 1
    totals = dict(fair.get("total_grants") or {})
    totals[own] = int(totals.get(own, 0)) + 1
    db.set_state(conn, FAIRNESS_KEY, {"last_owner": own, "consecutive_grants": consec, "total_grants": totals, "updated_at": now_s})
    q = [x for x in _prune_queue(db.get_state(conn, QUEUE_KEY, []), now) if x.get("owner") != own]
    db.set_state(conn, QUEUE_KEY, q)
    conn.commit()
    return {
        "ok": True,
        "acquired": True,
        "owner": own,
        "token": tok,
        "expires_at": exp_s,
        "lease_seconds": lease_s,
        "queue_remaining": len(q),
        "consecutive_grants": consec,
    }


def try_acquire(
    conn,
    owner,
    token=None,
    lease_seconds=120,
    purpose="",
    tab_id=None,
    priority=None,
):
    """Fail-fast tek-sahip sekme kirasi (Round 3 Madde 2): doluysa ASLA sessiz kuyruga girmez; acquired=True zorunlu sozlesme."""
    res = acquire(
        conn,
        owner=owner,
        token=token,
        lease_seconds=lease_seconds,
        purpose=purpose,
        tab_id=tab_id,
        priority=priority,
        enqueue_if_busy=False,
    )
    res["mode"] = "fail_fast"
    res["must_check_acquired"] = True
    return res


def try_acquire_atomic(
    owner,
    token=None,
    lease_seconds=120,
    purpose="",
    tab_id=None,
    priority=None,
):
    """Round 6 K4: Cok-islemcik / cok-surec yarisinda BEGIN IMMEDIATE ile kesin tek-sahip fail-fast sekme kirasi."""
    ac = db.connect_autocommit()
    try:
        ac.execute("BEGIN IMMEDIATE")
        try:
            res = try_acquire(
                ac,
                owner=owner,
                token=token,
                lease_seconds=lease_seconds,
                purpose=purpose,
                tab_id=tab_id,
                priority=priority,
            )
            if ac.in_transaction:
                ac.execute("COMMIT")
            return res
        except Exception:
            try:
                if ac.in_transaction:
                    ac.execute("ROLLBACK")
            except Exception:
                pass
            raise
    finally:
        ac.close()


def should_skip_wa_turn(conn, owner):
    """Round 6 K4: Bridge idle_skip desenini tum WA sekmesi sahiplerine (bridge/liste/wa_scan/join) genellestirir."""
    own = _norm_owner(owner)
    if (config.ROOT / "STOP-COORDINATOR.txt").exists() and own != "recovery":
        return {"skip": True, "owner": own, "reason": "stop_coordinator_active"}
    tl = status(conn)
    base = tl.get("baseline") or {}
    if base.get("qr_required") and own != "recovery":
        return {"skip": True, "owner": own, "reason": "wa_qr_required"}
    if own == "join":
        from . import efficiency

        return {"owner": own, **efficiency.should_skip_join_turn(conn, check_browse=False)}
    if own == "bridge":
        from . import comptia

        out = comptia._load(comptia.OUTBOX(), [])
        out_n = len(out) if isinstance(out, list) else 0
        if tl.get("locked") and tl.get("owner") == "join":
            return {"skip": True, "owner": own, "reason": "join_holds_wa_tab", "outbox_count": out_n}
        # Komut kanali yoklamasi icin 0 outbox'ta dahi periyodik kosabilir; ancak hic outbox yoksa ve yakin zamanda tarandiysa idle_skip!
        last_p = config.ROOT / "logs" / "comptia_bridge_last.json"
        if out_n == 0 and last_p.exists():
            import time as _t

            age_s = _t.time() - last_p.stat().st_mtime
            if age_s < 110:
                return {"skip": True, "owner": own, "reason": "idle_skip_empty_outbox_recent_poll", "age_seconds": round(age_s, 1)}
        return {"skip": False, "owner": own, "reason": "ready", "outbox_count": out_n}
    if own in ("liste", "wa_scan"):
        if tl.get("locked") and tl.get("owner") in ("join", "recovery"):
            return {"skip": True, "owner": own, "reason": f"higher_priority_holder:{tl.get('owner')}"}
        if any(w.get("owner") == "join" for w in (tl.get("queue") or [])):
            return {"skip": True, "owner": own, "reason": "join_waiting_in_queue"}
        return {"skip": False, "owner": own, "reason": "ready"}
    return {"skip": False, "owner": own, "reason": "ready"}


def heartbeat(conn, owner, token, lease_seconds=120, tab_id=None, tab_state=None, tab_url=None):
    """60 sn'yi asan turlarda token-fenced kira uzatma + opsiyonel sekme saglik heartbeat'i (Round 3 Madde 2)."""
    own = _norm_owner(owner)
    if not token:
        return {"ok": False, "reason": "token_required"}
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    cur = db.get_state(conn, LEASE_KEY, None)
    if not cur or _expired(cur, now):
        return {"ok": False, "reason": "no_active_lease"}
    if cur.get("owner") != own or cur.get("token") != str(token):
        return {
            "ok": False,
            "reason": "token_mismatch",
            "holder": cur.get("owner"),
        }
    lease_s = max(15, min(600, int(lease_seconds or cur.get("lease_seconds") or 120)))
    if own == "bridge":
        lease_s = min(lease_s, 50)
    cur["heartbeat_at"] = now_s
    cur["expires_at"] = (now + timedelta(seconds=lease_s)).isoformat(timespec="seconds")
    if tab_id is not None:
        cur["tab_id"] = tab_id
    db.set_state(conn, LEASE_KEY, cur)

    # Sekme saglik heartbeat'i: saglikli gozlemde (tab_state='ok') eski eval_error / qr bayragini temizle
    if tab_state:
        st_low = str(tab_state).strip().lower()
        base = db.get_state(conn, BASELINE_KEY, {}) or {}
        if not isinstance(base, dict):
            base = {}
        base["state"] = st_low
        base["observed_at"] = now_s
        base["last_observer"] = own
        base["last_healthy_at"] = now_s if st_low == "ok" else base.get("last_healthy_at")
        if tab_id is not None:
            base["tab_id"] = tab_id
            base["present"] = True
        if tab_url:
            base["url"] = str(tab_url)[:160]
        if st_low == "ok":
            base["qr_required"] = False
            base["unhealthy_streak"] = 0
        db.set_state(conn, BASELINE_KEY, base)

    conn.commit()
    q_now = _prune_queue(db.get_state(conn, QUEUE_KEY, []), now)
    own_prio = int(cur.get("priority") or OWNER_PRIORITIES.get(own, 50))
    hi_waiter = next((w for w in q_now if w.get("owner") != own and int(w.get("effective_priority", 0)) > own_prio), None)
    yield_to = cur.get("yield_requested_by") or (hi_waiter.get("owner") if hi_waiter else None)
    # Round-22 F6: Bridge tutarken JOIN penceresi hazirsa (can_attempt=True) nazikce hemen yol ver!
    if own == "bridge" and not yield_to:
        try:
            g_now = core.guard(conn)
            if g_now.get("can_attempt") and int((g_now.get("counts") or {}).get("pendingCheck") or 0) > 0:
                yield_to = "join_window_ready"
        except Exception:
            pass
    return {
        "ok": True,
        "owner": own,
        "token": cur["token"],
        "expires_at": cur["expires_at"],
        "tab_state": tab_state,
        "should_yield": bool(yield_to and yield_to != own),
        "yield_to": yield_to if (yield_to and yield_to != own) else None,
    }


def release(conn, owner, token=None, force=False):
    """wa-join sekme kirasini serbest birak; siradaki bekleyeni bildir."""
    own = _norm_owner(owner)
    now = config.now()
    cur = db.get_state(conn, LEASE_KEY, None)
    if not cur:
        return {"ok": True, "released": False, "reason": "not_locked"}
    if not force:
        if cur.get("owner") != own:
            return {"ok": False, "released": False, "reason": "not_owner", "holder": cur.get("owner")}
        if token and cur.get("token") != str(token):
            return {"ok": False, "released": False, "reason": "token_mismatch"}
    db.set_state(conn, LEASE_KEY, None)
    q = _prune_queue(db.get_state(conn, QUEUE_KEY, []), now)
    db.set_state(conn, QUEUE_KEY, q)
    conn.commit()
    return {
        "ok": True,
        "released": True,
        "previous_owner": cur.get("owner"),
        "next_waiting": q[0] if q else None,
    }


def observe_tab(conn, tab_id=None, url="", state_hint="ok", observer="bridge", authorized_change=False, notify=True):
    """wa-join tab ID degisimi / kaybi / QR ekrani gozlemini kaydeder; ihlalde otomatik alarm uretir (Bolum 5c)."""
    now_s = config.now_iso()
    base = db.get_state(conn, BASELINE_KEY, {}) or {}
    if not isinstance(base, dict):
        base = {}
    prev_id = base.get("tab_id")
    cur_lease = db.get_state(conn, LEASE_KEY, None)
    cur_holder = cur_lease.get("owner") if (cur_lease and not _expired(cur_lease, config.now())) else None

    st_low = str(state_hint or "").strip().lower()
    violation = None
    if tab_id is None and prev_id is not None:
        violation = {
            "kind": "tab_lost",
            "detail": f"wa-join sekmesi kayboldu (onceki tab={prev_id}, gozlemci={observer}, holder={cur_holder or 'yok'}) — yeni sekme acilmadi, Koordinator bilgilendiriliyor",
        }
    elif tab_id is None and st_low in ("missing", "absent", "closed"):
        violation = {
            "kind": "tab_missing",
            "detail": f"wa-join sekmesi bulunamadi (gozlemci={observer}, holder={cur_holder or 'yok'}) — yeni sekme acilmadi, Koordinator bilgilendiriliyor",
        }
    elif st_low in ("blank", "blank_or_wrong_url", "blank_or_eval_error", "eval_error", "unhealthy"):
        violation = {
            "kind": "tab_unhealthy",
            "detail": f"wa-join sekmesi sagliksiz ({st_low}; tab={tab_id}, url={str(url or '')[:80]}, gozlemci={observer}) — sekme yenilenmedi, Koordinator mudahalesi bekleniyor",
        }
    elif (
        tab_id is not None
        and prev_id is not None
        and str(tab_id) != str(prev_id)
        and not authorized_change
        and cur_holder not in ("recovery", "duzeltme")
    ):
        violation = {
            "kind": "tab_id_changed",
            "detail": f"wa-join sekme ID degisti: {prev_id} -> {tab_id} (izinsiz degisim/yeniden olusma; gozlemci={observer}, holder={cur_holder or 'yok'})",
        }

    # QR veya wa_not_ready durumunu baseline'a yaz (gereksiz join turlarini engellemek icin, Bolum 5e)
    qr_needed = st_low in ("qr", "login", "login_required")
    if violation is None and qr_needed:
        violation = {
            "kind": "wa_qr_required",
            "detail": f"wa-join sekmesi QR/giris ekraninda (tab={tab_id}, gozlemci={observer}) — yeni sekme/yenileme yapilmadi, kullanici/Koordinator bekleniyor",
        }
    is_id_change = bool(violation and violation.get("kind") == "tab_id_changed")
    is_healthy_obs = bool(violation is None and st_low == "ok" and tab_id is not None)
    unhealthy_streak = 0 if is_healthy_obs else (int(base.get("unhealthy_streak") or 0) + (1 if violation else 0))
    base.update(
        {
            "tab_id": tab_id if tab_id is not None else prev_id,
            "present": tab_id is not None,
            "url": str(url or base.get("url") or "")[:160],
            "state": str(state_hint or ("ok" if tab_id is not None else "missing")),
            "qr_required": qr_needed,
            "last_observer": str(observer),
            "observed_at": now_s,
            "last_healthy_at": now_s if is_healthy_obs else base.get("last_healthy_at"),
            "previous_tab_id": prev_id if (tab_id is not None and str(tab_id) != str(prev_id)) else base.get("previous_tab_id"),
            "tab_id_drift_count": int(base.get("tab_id_drift_count") or 0) + (1 if is_id_change else 0),
            "unhealthy_streak": unhealthy_streak,
            "drift_count": int(base.get("drift_count") or 0) + (1 if violation else 0),
        }
    )
    db.set_state(conn, BASELINE_KEY, base)

    alarm_res = None
    if violation:
        core.event(conn, "tab_ownership_violation", violation["detail"], {"observer": observer, "prev_tab": prev_id, "new_tab": tab_id, "kind": violation["kind"]})
        if notify:
            alarm_res = agent_bus.route_alarm(
                conn,
                source_role="DENETCI",
                source_session_id="ses_d63a02f6effeU79vfp0SCCxItY",
                title=f"wa-join sekme sahiplik ihlali ({violation['kind']})",
                evidence=violation["detail"],
                recommendation="Koordinator tek sahip (recovery) ile wa-join sekmesini dogrulamali; diger WA ajanlari beklemeli.",
                severity="P0",
                cooldown_minutes=15,
                nudge_coordinator=False,
                queue_wa_alert=False,
            )
    conn.commit()
    return {
        "ok": True,
        "violation": violation,
        "alarm": alarm_res,
        "baseline": base,
    }


def wait_budget_plan(owner):
    """Round 4 B3/C1: Rol bazli lease TTL ve bekleme butcesi sozlesmesi (cakisma/gereksiz skip onleme)."""
    own = _norm_owner(owner)
    budgets = {
        "join": {"lease_seconds": 420, "wait_budget_seconds": int((config.PACE or {}).get("join_wait_budget_seconds", 65)), "heartbeat_every_sec": 60, "fail_fast_if_over_budget": True},
        "bridge": {"lease_seconds": 90, "wait_budget_seconds": 15, "heartbeat_every_sec": 35, "fail_fast_if_over_budget": True},
        "kopru": {"lease_seconds": 90, "wait_budget_seconds": 15, "heartbeat_every_sec": 35, "fail_fast_if_over_budget": True},
        "recovery": {"lease_seconds": 180, "wait_budget_seconds": 30, "heartbeat_every_sec": 45, "fail_fast_if_over_budget": True},
        "wa_scan": {"lease_seconds": 180, "wait_budget_seconds": 0, "heartbeat_every_sec": 50, "fail_fast_if_over_budget": True},
    }
    return {"ok": True, "owner": own, **(budgets.get(own) or {"lease_seconds": 120, "wait_budget_seconds": 0, "heartbeat_every_sec": 45, "fail_fast_if_over_budget": True})}


def lease_cadence_audit(conn):
    """Round 4 B3/C1: Join kadansi, 300sn guard, lease TTL ve bekleme butcesi tutarlilik denetimi."""
    cfg = config.CONFIG or {}
    pace = cfg.get("pace") or {}
    scheds = cfg.get("agent_schedules") or {}
    min_iv = int(pace.get("min_interval_seconds", 300))
    join_iv_m = int((scheds.get("join") or {}).get("interval_minutes", 4))
    join_iv_s = join_iv_m * 60
    join_lease = int(pace.get("lock_lease_seconds", 420))
    wait_budget = int(pace.get("join_wait_budget_seconds", 65))
    shortfall = max(0, min_iv - join_iv_s)
    cadence_clash = bool(shortfall > wait_budget)
    st = status(conn)
    return {
        "ok": not cadence_clash,
        "min_interval_seconds": min_iv,
        "join_interval_minutes": join_iv_m,
        "join_interval_seconds": join_iv_s,
        "join_wait_budget_seconds": wait_budget,
        "join_lease_seconds": join_lease,
        "shortfall_seconds": shortfall,
        "cadence_clash": cadence_clash,
        "recommendation": (
            f"Join kadansi ({join_iv_m}dk={join_iv_s}s) ile guard ({min_iv}s) arasinda {shortfall}s fark var "
            f"(bekleme butcesi {wait_budget}s). Kadansi {max(1, (min_iv + 59) // 60)} dk yapin veya wait_budget>={shortfall + 5}s kullanin."
            if cadence_clash
            else "OK: Join kadansi, guard ve bekleme butcesi uyumlu."
        ),
        "active_lease": {"locked": st["locked"], "owner": st["owner"], "remaining_seconds": st["remaining_seconds"]},
        "baseline_state": (st.get("baseline") or {}).get("state"),
    }
