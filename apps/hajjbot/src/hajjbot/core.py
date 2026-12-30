# -*- coding: utf-8 -*-
"""Cekirdek is mantigi: guard/tick, aday secimi, sonuc uygulama, atlama, duraklatma, gunluk cap."""

import hashlib
import json
import secrets
from datetime import timedelta
from . import config, db

COUNT_KEYS = {
    "joinedChat": "joined",
    "requested": "requested",
    "joinedCommunity": "joined_community",
    "skippedCommunity": "skipped_community",
    "expired": "expired",
    "pendingCheck": "pending_check",
    "unchecked": "unchecked",
    "rateLimited": "rate_limited",
    "joinedReadonly": "joined_readonly",
    "skippedIrrelevant": "skipped_irrelevant",
    "alreadyMember": "already_member",
}
COUNTED = ("joined", "requested")
TOUCH = (
    "joined",
    "requested",
    "joined_readonly",
    "already_member",
    "joined_unknown",
    "joined_community",
    "rate_limited",
)
SKIPS = ("skipped_community", "skipped_irrelevant")
ALL_STATUSES = set(COUNT_KEYS.values()) | {"joined_unknown"}


# ---------------------------------------------------------------- sayim / log
def counts(conn):
    by_status = {
        r["status"]: r["c"]
        for r in conn.execute(
            "SELECT status, COUNT(*) c FROM groups GROUP BY status"
        ).fetchall()
    }
    return {key: int(by_status.get(st, 0)) for key, st in COUNT_KEYS.items()}


def total_groups(conn):
    return conn.execute("SELECT COUNT(*) c FROM groups").fetchone()["c"]


def _maybe_mask_file_log(text):
    try:
        mcfg = config.CONFIG.get("maintenance", {}) or {}
        if mcfg.get("mask_file_logs", True):
            from . import maintenance

            return maintenance.sanitize_log_text(text)
    except Exception:
        pass
    return text


def append_log(text):
    p = config.rel_path("log")
    with open(p, "a", encoding="utf-8") as f:
        f.write(_maybe_mask_file_log(text).rstrip("\n") + "\n")


def event(conn, type_, message, data=None):
    ts = config.now_iso()
    payload = data or {}
    # SQLite events tablosu API sorgulari icin tam veriyi korur; duz metin log dosyasi maskelenir (F3).
    conn.execute(
        "INSERT INTO events(ts,type,message,data) VALUES(?,?,?,?)",
        (ts, type_, message, json.dumps(payload, ensure_ascii=False)),
    )
    try:
        raw_line = json.dumps(
            {"ts": ts, "type": type_, "message": message, "data": payload},
            ensure_ascii=False,
        )
        with open(config.rel_path("events"), "a", encoding="utf-8") as f:
            f.write(_maybe_mask_file_log(raw_line) + "\n")
    except Exception:
        pass


def log_result(conn, code, status, name):
    line = f"[{config.now_iso()}] {code} -> {status} — {name or '(isimsiz)'}"
    append_log(line)
    return line


# ---------------------------------------------------------------- kod erteleme (retry cooldown)
def _active_cooldowns(conn, now=None):
    now = now or config.now()
    raw = db.get_state(conn, "code_cooldowns", {}) or {}
    out = {}
    if isinstance(raw, dict):
        for code, info in raw.items():
            if not isinstance(info, dict):
                continue
            until = config.parse_iso(info.get("until"))
            if until and until > now:
                out[code] = info
    return out


def add_cooldown(conn, code, seconds=600, note=""):
    now = config.now()
    seconds = max(30, int(seconds))
    until = (now + timedelta(seconds=seconds)).isoformat(timespec="seconds")
    cd = _active_cooldowns(conn, now)
    prev = cd.get(code) or {}
    cd[code] = {
        "until": until,
        "note": note or "",
        "count": int(prev.get("count", 0)) + 1,
    }
    db.set_state(conn, "code_cooldowns", cd)
    append_log(
        f"[{now.isoformat(timespec='seconds')}] DEFER {code} {seconds} sn — {note or ''}"
    )
    event(
        conn,
        "defer",
        f"{code} {seconds} sn ertelendi: {note or ''}",
        {"code": code, "until": until, "seconds": seconds, "count": cd[code]["count"]},
    )
    conn.commit()
    return {
        "ok": True,
        "deferred": True,
        "code": code,
        "until": until,
        "seconds": seconds,
        "repeats": cd[code]["count"],
    }


def _clear_cooldown(conn, code):
    cd = db.get_state(conn, "code_cooldowns", {}) or {}
    if isinstance(cd, dict) and code in cd:
        cd.pop(code, None)
        db.set_state(conn, "code_cooldowns", cd)


# ---------------------------------------------------------------- gunluk cap
def rollover(conn, now=None):
    today = config.today_str(now)
    if db.get_state(conn, "cap_date") == today:
        return False
    db.set_state(conn, "cap_date", today)
    db.set_state(conn, "auto_joins_today", 0)
    event(
        conn,
        "day_rollover",
        f"Gun degisti: otomatik sayac sifirlandi (cap={config.PACE['daily_cap']})",
    )
    conn.commit()
    # Gunluk otomatik yedek + log rotasyonu (best-effort, rollover'i hic bozmaz)
    try:
        from . import maintenance

        mcfg = config.CONFIG.get("maintenance", {}) or {}
        if mcfg.get("auto_backup_on_rollover", True):
            maintenance.backup_db(conn, tag="auto")
        maintenance.rotate_logs()
    except Exception:
        pass
    return True


# ---------------------------------------------------------------- tek-ucus kilidi
def _load_lock(conn, now=None):
    now = now or config.now()
    lock = db.get_state(conn, "run_lock", None)
    if not lock:
        return None
    exp = config.parse_iso(lock.get("expires_at"))
    if not exp or exp <= now:
        db.set_state(conn, "run_lock", None)
        conn.commit()
        return None
    return lock


def _lock_public(lock, now=None):
    if not lock:
        return {"active": False}
    now = now or config.now()
    exp = config.parse_iso(lock.get("expires_at"))
    return {
        "active": True,
        "token": lock.get("token"),
        "acquired_at": lock.get("acquired_at"),
        "expires_at": lock.get("expires_at"),
        "codes": lock.get("codes", []),
        "note": lock.get("note", ""),
        "remaining_seconds": max(0, int((exp - now).total_seconds())) if exp else 0,
    }


def claim_run(note=""):
    """Join ajani tek-ucus kilidi: guard + agents.acquire('join')."""
    from . import agents, execution_plane

    execution_plane.require_opencode_plane("core.claim_run", role="JOIN", detail=note or "join claim")
    config.reload_if_changed()
    conn = db.connect()
    try:
        agents.ensure_agents(conn)
        g = guard(conn)
        now = config.now()
        if not g["can_attempt"]:
            out = dict(g)
            out["claimed"] = False
            out["agent"] = "join"
            return out
        lease = int(config.PACE.get("lock_lease_seconds", 420))
        codes = g.get("next_codes", [])
        # Round-22 F7: Claim secim seffafligi (ilk 5 adayin skor siralamasi + secilme gerekcesi)
        selection_rationale = []
        try:
            scored_top = priority.select_candidates(
                conn, cooldowns=_active_cooldowns(conn, now), limit=5, include_score=True
            )
            for rank_i, cand in enumerate(scored_top, 1):
                selection_rationale.append(
                    {
                        "rank": rank_i,
                        "code_suffix": str(cand.get("code") or "")[-6:],
                        "name": str(cand.get("name") or "")[:60],
                        "lang": cand.get("lang"),
                        "region": cand.get("region"),
                        "score": cand.get("priority_score"),
                    }
                )
        except Exception:
            pass
        res = agents.acquire(
            conn,
            "join",
            lease,
            note=note or "join agent",
            extra={"codes": [c["code"] for c in codes], "selection_rationale": selection_rationale},
            task="katılım denemesi",
        )
        if not res.get("claimed"):
            if res.get("reason") == "busy":
                rl = db.get_state(conn, "run_lock", None)
                pub = _lock_public(rl, now) if rl else {"active": False}
                return {
                    "claimed": False,
                    "reason": "busy",
                    "agent": "join",
                    "now": res.get("now"),
                    "lock": pub,
                    "busy_seconds": res.get("busy_seconds", 0),
                }
            return {
                "claimed": False,
                "reason": res.get("reason"),
                "agent": "join",
                "now": config.now_iso(),
            }
        now_s = config.now_iso()
        top_txt = (
            f"top={selection_rationale[0]['name']}({selection_rationale[0]['score']})"
            if selection_rationale
            else "top=none"
        )
        append_log(
            f"[{now_s}] CLAIM {res['token']} ({len(codes)} kod, kira {lease} sn, {top_txt}) [ajan: join, run#{res['run_id']}]"
        )
        try:
            record_event(
                conn,
                "claim_selection",
                f"JOIN claim #{res['run_id']}: {top_txt} (havuz={len(selection_rationale)})",
                {"run_id": res["run_id"], "top_candidates": selection_rationale},
            )
        except Exception:
            pass
        conn.commit()
        out = dict(g)
        out.update(
            {
                "claimed": True,
                "agent": "join",
                "token": res["token"],
                "run_id": res["run_id"],
                "lease_until": res["lease_until"],
                "lease_seconds": res["lease_seconds"],
                "selection_rationale": selection_rationale,
                "lock": _lock_public(db.get_state(conn, "run_lock", None), now),
            }
        )
        return out
    finally:
        conn.close()


def release_run(conn=None, note="", defer_code=None, defer_seconds=600):
    """Join ajaninin tur kilidini birak (apply zaten birakir; retry/bos turda acikca cagir).
    defer_code verilirse kod retry firtinasindan cikmasi icin cooldown'a alinir."""
    from . import agents

    own = conn is None
    conn = conn or db.connect()
    try:
        deferred = None
        if defer_code:
            deferred = add_cooldown(conn, defer_code, defer_seconds, note or "retry")
        lock = db.get_state(conn, "run_lock", None)
        alock = db.get_state(conn, "agent_lock:join", None)
        if not lock and not alock:
            return {
                "ok": True,
                "released": False,
                "reason": "no_lock",
                "deferred": deferred,
            }
        token = (lock or {}).get("token") or (alock or {}).get("token")
        agents.ensure_agents(conn)
        agents.finish_agent(
            conn,
            "join",
            token=token,
            status="skipped",
            summary="release: " + (note or "release"),
            force=True,
        )
        conn.commit()
        return {"ok": True, "released": True, "token": token, "deferred": deferred}
    finally:
        if own:
            conn.close()


# ---------------------------------------------------------------- guard / tick
_GUARD_CACHE = {}


def guard(conn):
    import time as _t

    config.reload_if_changed()
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    db_k = db._db_key(conn)
    dv = db.data_version(conn)
    ck = (db_k, dv, now_s[:19])
    hit = _GUARD_CACHE.get(ck)
    if hit and (_t.monotonic() - hit[0]) <= 1.2:
        return dict(hit[1])
    rollover(conn, now)
    lock = _load_lock(conn, now)
    cap = int(config.PACE["daily_cap"])
    used = int(db.get_state(conn, "auto_joins_today", 0) or 0)
    paused = bool(db.get_state(conn, "paused", False))
    stop_until = db.get_state(conn, "stop_until", None)
    last_at = db.get_state(conn, "last_attempt_at", None)
    interval = int(config.PACE["min_interval_seconds"])
    next_elig = None
    wait = 0
    ld = config.parse_iso(last_at)
    if ld:
        ne = ld + timedelta(seconds=interval)
        next_elig = ne.isoformat(timespec="seconds")
        wait = max(0, int((ne - now).total_seconds()))
    sd = config.parse_iso(stop_until)
    stop_active = bool(sd and sd > now)
    can = True
    reason = "ok"
    if paused:
        can, reason = False, "paused"
    elif stop_active:
        can, reason = False, "stop_until"
    elif used >= cap:
        can, reason = False, "cap_reached"
    elif wait > 0:
        can, reason = False, "wait"
    codes = next_candidates(conn, config.PACE["max_codes_per_run"]) if can else []
    res = {
        "now": now_s,
        "paused": paused,
        "paused_at": db.get_state(conn, "paused_at"),
        "stop_until": stop_until,
        "stop_active": stop_active,
        "cap": cap,
        "used": used,
        "cap_remaining": max(0, cap - used),
        "last_attempt_at": last_at,
        "last_attempt_code": db.get_state(conn, "last_attempt_code"),
        "interval_seconds": interval,
        "next_eligible_at": next_elig,
        "wait_seconds": wait,
        "can_attempt": can,
        "reason": reason,
        "next_codes": codes,
        "cooldown_count": len(_active_cooldowns(conn, now)),
        "lock": _lock_public(lock, now),
        "counts": counts(conn),
        "total_groups": total_groups(conn),
    }
    if len(_GUARD_CACHE) > 8:
        _GUARD_CACHE.clear()
    _GUARD_CACHE[(db_k, db.data_version(conn), now_s[:19])] = (_t.monotonic(), dict(res))
    return res


# ---------------------------------------------------------------- adaylar (R19-E2: PRAGMA data_version sifir-bayat okuma onbellegi)
_NEXT_CAND_CACHE = {}


def next_candidates(conn, limit=None, include_score=False, tr_only=None):
    import time as _t
    from . import priority

    limit = int(limit or config.PACE["max_codes_per_run"])
    tr_flag = (
        bool(tr_only)
        if tr_only is not None
        else bool((config.CONFIG.get("queue_priority") or {}).get("tr_only_join", False))
    )
    now = config.now()
    cd = _active_cooldowns(conn, now)
    db_path_k = db._db_key(conn)
    dv = db.data_version(conn)
    cd_key = tuple(sorted(cd.keys()))
    ckey = (db_path_k, dv, limit, bool(include_score), tr_flag, cd_key)
    hit = _NEXT_CAND_CACHE.get(ckey)
    now_mono = _t.monotonic()
    if hit and (now_mono - hit[0]) <= 2.0:
        return [dict(r) for r in hit[1]]
    rows = priority.select_candidates(
        conn, cooldowns=cd, limit=limit, include_score=include_score, tr_only=tr_only
    )
    if len(_NEXT_CAND_CACHE) > 32:
        _NEXT_CAND_CACHE.clear()
    _NEXT_CAND_CACHE[ckey] = (now_mono, [dict(r) for r in rows])
    return rows


# ---------------------------------------------------------------- sonuc uygula
def apply_result(conn, res, source="result.json", token=None, strict_token=False):
    from . import execution_plane

    execution_plane.require_opencode_plane("core.apply_result", role="JOIN", detail=source)
    config.reload_if_changed()
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    rollover(conn, now)
    kind = res.get("kind", "auto")
    updates = res.get("updates") or []
    if not isinstance(updates, list) or not updates:
        raise ValueError("result.json icinde 'updates' listesi bos")
    sig = hashlib.sha256(
        json.dumps({"updates": updates}, ensure_ascii=False, sort_keys=True).encode(
            "utf-8"
        )
    ).hexdigest()[:16]
    applied = db.get_state(conn, "applied_hashes", []) or []
    if sig in applied:
        raise ValueError(
            f"Bu sonuc zaten uygulanmis (duplicate apply engellendi): {sig}"
        )
    lock = db.get_state(conn, "run_lock", None)
    eff_token = (token or res.get("token") or "").strip() or None
    strict_mode = bool(strict_token or config.PACE.get("strict_token_fencing", False))
    if lock and lock.get("token"):
        if eff_token and eff_token != lock.get("token"):
            raise ValueError(
                f"Token uyusmazligi (token fencing): verilen={eff_token} aktif_kilit={lock.get('token')}"
            )
        if not eff_token and strict_mode:
            raise ValueError(
                "Aktif kilit varken apply icin token zorunlu (--token veya result.json.token)"
            )
    lock_codes = set(lock.get("codes", [])) if lock else set()
    outside_lock = []
    if lock_codes:
        bad = [
            str(u.get("code", "")).strip()
            for u in updates
            if str(u.get("code", "")).strip() not in lock_codes
        ]
        if bad:
            raise ValueError(
                "Kilit kapsami disi kod(lar): "
                + ", ".join(bad)
                + " — bu turun claim kodlariyla eslesmiyor; result.json reddedildi"
            )
    lines = []
    attempted = 0
    counted_any = 0
    for u in updates:
        code = str(u.get("code", "")).strip()
        status = str(u.get("status", "")).strip()
        if not code or status not in ALL_STATUSES:
            raise ValueError(f"Gecersiz update: {u!r}")
        name = (u.get("name") or "").strip()
        note = u.get("note")
        row = conn.execute("SELECT * FROM groups WHERE code=?", (code,)).fetchone()
        if row is not None and row["status"] == status:
            lines.append(f"[{now_s}] {code} -> {status} (zaten bu durumda; atlandi)")
            continue
        if row is None:
            cur_name = name
            conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,hint,note,status,found_at,checked_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    code,
                    "https://chat.whatsapp.com/" + code,
                    cur_name,
                    u.get("lang", ""),
                    u.get("region", ""),
                    u.get("source", "manual"),
                    u.get("hint", ""),
                    note or "",
                    status,
                    now_s,
                    now_s,
                    now_s,
                    now_s,
                ),
            )
        else:
            cur_name = name or row["name"]
            new_note = row["note"] if note is None else note
            conn.execute(
                "UPDATE groups SET status=?, name=?, note=?, checked_at=?, updated_at=? WHERE code=?",
                (status, cur_name, new_note, now_s, now_s, code),
            )
        _clear_cooldown(conn, code)
        line = log_result(conn, code, status, cur_name)
        lines.append(line)
        event(
            conn,
            "update",
            line,
            {"code": code, "status": status, "name": cur_name, "source": source},
        )
        flag = u.get("attempt")
        if flag is None:
            flag = status not in SKIPS and status != "expired"
        if flag:
            attempted += 1
            counted = 1 if status in COUNTED else 0
            counted_any += counted
            dur = u.get("duration_ms")
            conn.execute(
                "INSERT INTO attempts(ts,code,name,kind,outcome,counted,duration_ms,detail) VALUES(?,?,?,?,?,?,?,?)",
                (
                    now_s,
                    code,
                    cur_name,
                    kind,
                    status,
                    counted,
                    dur,
                    json.dumps(
                        {"note": note or "", "source": source}, ensure_ascii=False
                    ),
                ),
            )
            if status == "rate_limited":
                cd = int(config.PACE["rate_limit_cooldown_hours"])
                su = (now + timedelta(hours=cd)).isoformat(timespec="seconds")
                db.set_state(conn, "stop_until", su)
                event(
                    conn,
                    "rate_limited",
                    f"LIMIT/BAN SINYALI: {code} -> stop_until={su}",
                    {"code": code, "stop_until": su},
                )
                append_log(
                    f"[{now_s}] !!! RATE LIMIT/BAN SINYALI: {code}; stopUntil={su}; otomatik denemeler durduruldu."
                )
            if status in TOUCH:
                db.set_state(conn, "last_attempt_at", now_s)
                db.set_state(conn, "last_attempt_code", code)
            if counted:
                used = int(db.get_state(conn, "auto_joins_today", 0) or 0)
                db.set_state(conn, "auto_joins_today", used + 1)
    if counted_any:
        event(
            conn,
            "attempt_counted",
            f"{counted_any} katilim/istek sayildi",
            {
                "counted": counted_any,
                "cap_used": db.get_state(conn, "auto_joins_today", 0),
            },
        )
    extra = res.get("log")
    if extra:
        append_log(f"[{now_s}] {extra}")
    applied.append(sig)
    db.set_state(conn, "applied_hashes", applied[-50:])
    released = None
    lock2 = db.get_state(conn, "run_lock", None)
    if lock2:
        released = lock2.get("token")
    from . import agents

    try:
        agents.ensure_agents(conn)
        agents.finish_agent(
            conn,
            "join",
            token=eff_token,
            status="done",
            summary=f"{attempted} deneme, {counted_any} cap'e sayildi, {len(lines)} guncelleme",
            force=(eff_token is None),
        )
    except Exception:
        db.set_state(conn, "run_lock", None)
        db.set_state(conn, "agent_lock:join", None)
    conn.commit()
    g = guard(conn)
    return {
        "ok": True,
        "token_fencing_warning": bool(lock and lock.get("token") and not eff_token),
        "lines": lines,
        "attempted": attempted,
        "signature": sig,
        "lock_released": released,
        "outside_lock": outside_lock,
        "counts": g["counts"],
        "guard": {
            k: g[k]
            for k in (
                "now",
                "used",
                "cap",
                "cap_remaining",
                "stop_until",
                "can_attempt",
                "reason",
                "last_attempt_at",
                "next_eligible_at",
                "wait_seconds",
            )
        },
        "result_path": source,
    }


# ---------------------------------------------------------------- atla / isaretle
def skip_codes(
    conn, codes, note="alakasiz bulundu (Hac/Umre disi)", status="skipped_irrelevant"
):
    now_s = config.now_iso()
    done, skipped = [], []
    for code in codes:
        row = conn.execute(
            "SELECT name,status FROM groups WHERE code=?", (code,)
        ).fetchone()
        if not row:
            skipped.append({"code": code, "why": "not_found"})
            continue
        if row["status"] not in ("pending_check", "unchecked"):
            skipped.append({"code": code, "why": "already:" + row["status"]})
            continue
        conn.execute(
            "UPDATE groups SET status=?, note=?, checked_at=?, updated_at=? WHERE code=?",
            (status, note, now_s, now_s, code),
        )
        _clear_cooldown(conn, code)
        line = log_result(conn, code, status, row["name"])
        event(
            conn, "update", line, {"code": code, "status": status, "name": row["name"]}
        )
        done.append(code)
    conn.commit()
    return {"ok": True, "done": done, "skipped": skipped, "counts": counts(conn)}


def mark_code(conn, code, status, name=None, note=None):
    if status not in ALL_STATUSES:
        raise ValueError(f"Gecersiz status: {status}; gecerli: {sorted(ALL_STATUSES)}")
    row = conn.execute("SELECT name,note FROM groups WHERE code=?", (code,)).fetchone()
    if not row:
        raise ValueError("Kod bulunamadi: " + code)
    now_s = config.now_iso()
    cur_name = name.strip() if name else row["name"]
    new_note = row["note"] if note is None else note
    conn.execute(
        "UPDATE groups SET status=?, name=?, note=?, checked_at=?, updated_at=? WHERE code=?",
        (status, cur_name, new_note, now_s, now_s, code),
    )
    _clear_cooldown(conn, code)
    line = log_result(conn, code, status, cur_name)
    event(conn, "update", line, {"code": code, "status": status, "name": cur_name})
    conn.commit()
    return {"ok": True, "line": line, "counts": counts(conn)}


# ---------------------------------------------------------------- duraklat / devam / stop
def pause(conn, note=""):
    now_s = config.now_iso()
    db.set_state(conn, "paused", True)
    db.set_state(conn, "paused_at", now_s)
    append_log(f"[{now_s}] DURDURULDU (pause): {note}")
    event(conn, "pause", "Otomasyon duraklatildi: " + (note or ""))
    conn.commit()
    return guard(conn)


def resume(conn, note="", rearm=False):
    from . import agents, watchdog

    now_s = config.now_iso()
    db.set_state(conn, "paused", False)
    db.set_state(conn, "paused_at", None)
    db.set_state(conn, "resumed_at", now_s)
    reaped = agents.reap_expired(conn, reason="resume")
    append_log(f"[{now_s}] DEVAM (resume): {note}")
    event(
        conn,
        "resume",
        "Otomasyon devam ettirildi: " + (note or ""),
        {"reaped": reaped, "rearm": bool(rearm)},
    )
    conn.commit()
    g = guard(conn)
    wd = watchdog.heal(conn, rearm=True) if rearm else {"health": watchdog.check_health(conn)}
    health = wd.get("health") or {}
    g["reaped"] = reaped
    g["watchdog_overall"] = health.get("overall")
    g["watchdog_issues"] = health.get("issues") or []
    codes = {i.get("code") for i in g["watchdog_issues"]}
    g["rebind_required"] = bool(
        {"split_brain_paused", "automation_path_mismatch"} & codes
    )
    if rearm:
        g["rearm_nudged"] = wd.get("nudged") or []
    return g


def stop_for(conn, hours=None, note=""):
    hours = float(
        hours if hours is not None else config.PACE["rate_limit_cooldown_hours"]
    )
    until = (config.now() + timedelta(hours=hours)).isoformat(timespec="seconds")
    db.set_state(conn, "stop_until", until)
    append_log(f"[{config.now_iso()}] STOP: {hours} saat durduruldu -> {until} {note}")
    event(
        conn,
        "stop",
        f"Manuel stop: {hours} saat -> {until}",
        {"hours": hours, "stop_until": until, "note": note},
    )
    conn.commit()
    return guard(conn)


def clear_stop(conn, note=""):
    db.set_state(conn, "stop_until", None)
    append_log(f"[{config.now_iso()}] STOP kaldirildi: {note}")
    event(conn, "clear_stop", "stop_until temizlendi: " + (note or ""))
    conn.commit()
    return guard(conn)
