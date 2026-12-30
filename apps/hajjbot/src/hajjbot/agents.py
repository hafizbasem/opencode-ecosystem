# -*- coding: utf-8 -*-
"""Cok-ajanli mimari (v2.2): ayri ajanlar, ayri kilitler, tek panel.

Ajanlar:
  join                 — WhatsApp Web katilim ajani (run_lock + wa-web; sadece bu ajan wa-web'e dokunur)
  research-<pack> x10  — dil/tema arastirma ajanlari (kendi sekmeleri + kendi outbox dosyalari + agent_lock:<ad>)
  validate             — outbox ice alma + HTTP dogrulama ajani (agent_lock:validate)
  report               — rapor ajani (agent_lock:report)

Kilitler state tablosunda: agent_lock:<ajan> = {token, run_id, started_at, expires_at, note}
join ajani ayrica mevcut run_lock'u da tutar (apply/release uyumlulugu icin).
"""

import json
import secrets
from datetime import timedelta
from . import config, db, research

ROLE_ICONS = {"join": "🤝", "research": "🧭", "validate": "🧪", "report": "📄"}
RESEARCH_LEASE_DEFAULT = 900
_ENSURED_DBS = set()


def _log_event(conn, type_, message, data=None):
    # dongusel import olmadan core.event kullan
    from . import core

    core.event(conn, type_, message, data)


def _log_line(line):
    from . import core

    core.append_log(line)


def build_defs():
    defs = [
        {
            "name": "join",
            "title": "Katılım Ajanı (wa-web)",
            "role": "join",
            "description": "WhatsApp Web'de sıradaki gruplara katılır/istek gönderir. run_lock + wa-web sekmesi yalnızca bu ajandadır. 2 dk aralık, günlük cap 100.",
        }
    ]
    for pack, p in research.PACKS.items():
        defs.append(
            {
                "name": "research-" + pack,
                "title": "Araştırma Ajanı · " + p["title"],
                "role": "research",
                "description": f"{p['languages']} | Yöntem: {p['methods']} | Çıktı: kendi outbox dosyası",
            }
        )
    defs.append(
        {
            "name": "validate",
            "title": "Doğrulama & Inbox Ajanı",
            "role": "validate",
            "description": "inbox\\outbox içindeki ajan çıktılarını içe alır (kanonik format), HTTP og:title doğrulaması yapar, doğrulanmamış adayları tarar. DB'ye yalnızca bu ajan ve join ajani yazar.",
        }
    )
    defs.append(
        {
            "name": "report",
            "title": "Rapor Ajanı",
            "role": "report",
            "description": "logs\\report-latest.md ve reports\\ altına tarihli raporu üretir.",
        }
    )
    return defs


def _conn_db_key(conn):
    try:
        row = conn.execute("PRAGMA database_list").fetchone()
        return str(row[2] or id(conn)) if row else str(id(conn))
    except Exception:
        return str(id(conn))


def ensure_agents(conn, force=False):
    key = _conn_db_key(conn)
    if not force and key in _ENSURED_DBS and key != "":
        return
    now_s = config.now_iso()
    for d in build_defs():
        conn.execute(
            "INSERT OR IGNORE INTO agents(name,title,role,description,enabled,status,created_at,updated_at) VALUES(?,?,?,?,1,'idle',?,?)",
            (d["name"], d["title"], d["role"], d["description"], now_s, now_s),
        )
    # eski sürümden kalma 'research' gibi bilinmeyen kayitlari silme; sadece ekle
    conn.commit()
    if key:
        _ENSURED_DBS.add(key)


def reap_expired(conn, reason="lease doldu"):
    """Suresi dolmus kilitleri ve sahipsiz 'running' agent_runs satirlarini atomik kapat.
    Aktif (suresi dolmamis) kilitli ajanlara DOKUNMAZ."""
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    cleaned = {"locks_cleared": [], "runs_closed": 0, "agents_reset": []}
    active_agents = set()

    for key in ["run_lock"] + [
        r["key"]
        for r in conn.execute(
            "SELECT key FROM state WHERE key LIKE 'agent_lock:%'"
        ).fetchall()
    ]:
        lock = db.get_state(conn, key, None)
        if not lock:
            continue
        if _lease_expired(lock, now):
            db.set_state(conn, key, None)
            cleaned["locks_cleared"].append(key)
        elif key.startswith("agent_lock:"):
            active_agents.add(key[len("agent_lock:") :])

    # Sadece aktif kilidi OLMAYAN ajanlarin sahipsiz running satirlarini stale kapat
    open_runs = conn.execute(
        "SELECT id, agent FROM agent_runs WHERE status='running' AND (ended_at IS NULL OR ended_at='')"
    ).fetchall()
    for r in open_runs:
        if r["agent"] in active_agents:
            continue
        cur = conn.execute(
            "UPDATE agent_runs SET ended_at=?, status='stale', summary=COALESCE(summary,'') || ? WHERE id=? AND status='running'",
            (now_s, f" [{reason}]", r["id"]),
        )
        if cur.rowcount and cur.rowcount > 0:
            cleaned["runs_closed"] += cur.rowcount

    for r in conn.execute("SELECT name FROM agents WHERE status='running'").fetchall():
        nm = r["name"]
        if nm not in active_agents:
            conn.execute(
                "UPDATE agents SET status='idle', current_task=NULL, last_run_result=COALESCE(last_run_result,'') || ?, updated_at=? WHERE name=?",
                (f" [{reason}]"[:80], now_s, nm),
            )
            cleaned["agents_reset"].append(nm)

    if cleaned["locks_cleared"] or cleaned["runs_closed"] or cleaned["agents_reset"]:
        _log_event(
            conn,
            "agent_reap",
            f"Bayat temizlik ({reason}): kilit={len(cleaned['locks_cleared'])}, run={cleaned['runs_closed']}, ajan={len(cleaned['agents_reset'])}",
            cleaned,
        )
    conn.commit()
    return cleaned


def _lease_expired(lock, now):
    exp = config.parse_iso(lock.get("expires_at")) if lock else None
    return (not lock) or (not exp) or exp <= now


def _agent_lock(conn, name):
    return db.get_state(conn, "agent_lock:" + name, None)


def is_agent_paused(conn, name):
    """Merkezi duraklatma + STOP kontrolu (tum ajanlar icin tek kapidan gecer)."""
    if bool(db.get_state(conn, "paused", False)):
        return True, "paused"
    if name == "join":
        su = db.get_state(conn, "stop_until", None)
        sd = config.parse_iso(su)
        if sd and sd > config.now():
            return True, "stop_until"
    if bool(db.get_state(conn, "agent_paused:" + name, False)):
        return True, "agent_paused"
    row = conn.execute("SELECT enabled FROM agents WHERE name=?", (name,)).fetchone()
    if row is None:
        return True, "unknown_agent"
    if not int(row["enabled"]):
        return True, "disabled"
    return False, ""


# ---------------------------------------------------------------- circuit breaker & work gate
_CB_BACKOFFS = (300, 900, 2700, 3600)


def circuit_status(conn, name, now=None):
    """Ajan devre kesici (circuit breaker) durumu: 3+ ardisik hata -> ustel backoff."""
    now = now or config.now()
    cb = db.get_state(conn, "circuit_breaker", {}) or {}
    entry = cb.get(name) if isinstance(cb, dict) else None
    if not isinstance(entry, dict):
        return {"open": False, "consecutive_errors": 0, "open_until": None, "retry_after_seconds": 0}
    until = config.parse_iso(entry.get("open_until"))
    if until and until > now:
        return {
            "open": True,
            "consecutive_errors": int(entry.get("consecutive_errors", 0)),
            "open_until": entry.get("open_until"),
            "retry_after_seconds": max(1, int((until - now).total_seconds())),
            "last_error": entry.get("last_error", ""),
        }
    return {
        "open": False,
        "consecutive_errors": int(entry.get("consecutive_errors", 0)),
        "open_until": None,
        "retry_after_seconds": 0,
        "last_error": entry.get("last_error", ""),
    }


def _record_circuit_outcome(conn, name, ok_bool, error_text=""):
    cb = db.get_state(conn, "circuit_breaker", {}) or {}
    if not isinstance(cb, dict):
        cb = {}
    if ok_bool:
        if name in cb:
            cb.pop(name, None)
            db.set_state(conn, "circuit_breaker", cb)
        return {"open": False, "consecutive_errors": 0}
    cur = cb.get(name) or {}
    n = int(cur.get("consecutive_errors", 0)) + 1
    now = config.now()
    threshold = int(config.CONFIG.get("circuit_breaker_threshold", 3))
    open_until = None
    opened_now = False
    if n >= threshold:
        step = min(len(_CB_BACKOFFS) - 1, n - threshold)
        backoff_s = _CB_BACKOFFS[step]
        open_until = (now + timedelta(seconds=backoff_s)).isoformat(timespec="seconds")
        opened_now = True
    cb[name] = {
        "consecutive_errors": n,
        "open_until": open_until,
        "last_error": str(error_text or "")[:180],
        "updated_at": now.isoformat(timespec="seconds"),
    }
    db.set_state(conn, "circuit_breaker", cb)
    if opened_now:
        _log_event(
            conn,
            "circuit_open",
            f"Devre kesici acildi: {name} ({n} ardisik hata -> {open_until}) {str(error_text or '')[:100]}",
            {"agent": name, "consecutive_errors": n, "open_until": open_until, "last_error": str(error_text or "")[:180]},
        )
        try:
            from . import comptia

            comptia.queue_message(
                f"⚡ Devre Kesici Açıldı: {name}\nArdışık hata: {n} | Bekleme bitişi: {open_until}\nSon hata: {str(error_text or '-')[:120]}",
                kind="alert",
                channel="alerts",
                meta={"agent": name, "consecutive_errors": n},
            )
        except Exception:
            pass
    return {"open": bool(open_until), "consecutive_errors": n, "open_until": open_until}


def reset_circuit(conn, name):
    cb = db.get_state(conn, "circuit_breaker", {}) or {}
    if isinstance(cb, dict) and name in cb:
        cb.pop(name, None)
        db.set_state(conn, "circuit_breaker", cb)


def has_pending_work(conn, name):
    """validate / report / join icin claim oncesi is kapisi (bos dongu/spin engeller)."""
    if name == "validate":
        outbox_dir = config.ROOT / "inbox" / "outbox"
        ingested = db.get_state(conn, "ingested_files", {}) or {}
        pending_files = 0
        if outbox_dir.exists():
            import hashlib

            for f in outbox_dir.glob("*.txt"):
                if not f.is_file():
                    continue
                try:
                    sha = hashlib.sha256(f.read_bytes()).hexdigest()[:16]
                    if ingested.get(f.name) != sha:
                        pending_files += 1
                except Exception:
                    pending_files += 1
        retry_st = db.get_state(conn, "validate_retry_state", {}) or {}
        now = config.now()
        unchecked_ready = 0
        for r in conn.execute(
            "SELECT code FROM groups WHERE status='unchecked' AND (validated_at IS NULL OR validated_at='')"
        ).fetchall():
            ri = retry_st.get(r["code"]) if isinstance(retry_st, dict) else None
            if isinstance(ri, dict):
                na = config.parse_iso(ri.get("next_at"))
                if na and na > now:
                    continue
            unchecked_ready += 1
        return {
            "has_work": bool(pending_files > 0 or unchecked_ready > 0),
            "outbox_files": pending_files,
            "unchecked_ready": unchecked_ready,
        }
    if name == "report":
        max_ev = int(conn.execute("SELECT COALESCE(MAX(id),0) m FROM events").fetchone()["m"] or 0)
        max_at = int(conn.execute("SELECT COALESCE(MAX(id),0) m FROM attempts").fetchone()["m"] or 0)
        wm = db.get_state(conn, "last_report_watermark", {}) or {}
        prev_ev = int(wm.get("max_event_id", -1))
        prev_at = int(wm.get("max_attempt_id", -1))
        prev_dt = config.parse_iso(wm.get("at"))
        age_ok = bool(prev_dt and (config.now() - prev_dt).total_seconds() < 21600)
        changed = (max_ev > prev_ev) or (max_at > prev_at) or (not age_ok)
        return {
            "has_work": changed,
            "max_event_id": max_ev,
            "max_attempt_id": max_at,
            "prev_event_id": prev_ev,
        }
    if name == "join":
        g = core.guard(conn)
        pend = int((g.get("counts") or {}).get("pendingCheck", 0))
        return {
            "has_work": bool(g.get("can_attempt") and pend > 0),
            "can_attempt": g.get("can_attempt"),
            "reason": g.get("reason"),
            "pending_check": pend,
        }
    return {"has_work": True}


def acquire(conn, name, lease=None, note="", extra=None, task="", if_work=False):
    """Atomik olarak ajan kilidi al + agent_runs satiri ac. Merkezi STOP/paused + circuit breaker + is kapisi uygular."""
    from . import execution_plane

    execution_plane.require_opencode_plane(f"agents.acquire:{name}", role=str(name).upper(), detail=task or note)
    config.reload_if_changed()
    if lease is None:
        lease = int(
            config.PACE.get("research_lock_lease_seconds", 900)
            if str(name).startswith("research-")
            else config.PACE.get("lock_lease_seconds", 420)
        )
    ensure_agents(conn)
    paused, why = is_agent_paused(conn, name)
    if paused:
        return {"claimed": False, "reason": why, "agent": name, "now": config.now_iso()}
    cb = circuit_status(conn, name)
    if cb["open"]:
        return {
            "claimed": False,
            "reason": "circuit_open",
            "agent": name,
            "now": config.now_iso(),
            "circuit": cb,
        }
    if if_work:
        wk = has_pending_work(conn, name)
        if not wk.get("has_work", True):
            return {
                "claimed": False,
                "reason": "no_work",
                "agent": name,
                "now": config.now_iso(),
                "work": wk,
            }
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    token = secrets.token_hex(4)
    extra = extra or {}
    ac = db.connect_autocommit()
    try:
        ac.execute("BEGIN IMMEDIATE")
        row = ac.execute(
            "SELECT value FROM state WHERE key=?", ("agent_lock:" + name,)
        ).fetchone()
        lock = json.loads(row["value"]) if row else None
        if lock and not _lease_expired(lock, now):
            exp = config.parse_iso(lock["expires_at"])
            ac.execute("ROLLBACK")
            return {
                "claimed": False,
                "reason": "busy",
                "agent": name,
                "now": now_s,
                "lock": {
                    "token": lock.get("token"),
                    "started_at": lock.get("started_at"),
                    "expires_at": lock.get("expires_at"),
                    "note": lock.get("note", ""),
                },
                "busy_seconds": max(0, int((exp - now).total_seconds()) + 1),
            }
        # eski/expired calisma satiri varsa kapat
        ac.execute(
            "UPDATE agent_runs SET ended_at=?, status='stale', summary=COALESCE(summary,'') || ' [lease doldu]' WHERE agent=? AND status='running'",
            (now_s, name),
        )
        cur = ac.execute(
            "INSERT INTO agent_runs(agent, started_at, status, summary, data) VALUES(?,?,?,?,?)",
            (
                name,
                now_s,
                "running",
                task or "",
                json.dumps({"note": note or "", **extra}, ensure_ascii=False),
            ),
        )
        run_id = cur.lastrowid
        expires = (now + timedelta(seconds=int(lease))).isoformat(timespec="seconds")
        lock = {
            "token": token,
            "run_id": run_id,
            "started_at": now_s,
            "expires_at": expires,
            "note": note or "",
            "agent": name,
        }
        ac.execute(
            "INSERT INTO state(key,value) VALUES('agent_lock:' || ?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (name, json.dumps(lock, ensure_ascii=False)),
        )
        if name == "join":
            rl = {
                "token": token,
                "acquired_at": now_s,
                "expires_at": expires,
                "codes": extra.get("codes", []),
                "note": note or "",
            }
            ac.execute(
                "INSERT INTO state(key,value) VALUES('run_lock',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (json.dumps(rl, ensure_ascii=False),),
            )
        ac.execute(
            "UPDATE agents SET status='running', current_task=?, last_heartbeat_at=?, runs=runs+1, updated_at=? WHERE name=?",
            (task or note or "çalışıyor", now_s, now_s, name),
        )
        ac.execute("COMMIT")
    finally:
        ac.close()
    _log_event(
        conn,
        "agent_claim",
        f"Ajan kilidi alındı: {name} · token={token} · run#{run_id} · {lease} sn",
        {
            "agent": name,
            "token": token,
            "run_id": run_id,
            "lease_until": expires,
            "note": note or "",
        },
    )
    conn.commit()
    # Round 4 A2: Tur basinda da bekleyen bus gelen kutusunu non-blocking bildir (Mesaj != Gorev: turu bolmez)
    pending_inbox = 0
    inbox_preview = []
    try:
        from . import agent_bus

        role_key = "ARASTIRMA" if str(name).startswith("research-") else ("RAPOR" if name == "report" else str(name).upper())
        ib = agent_bus.read_inbox(role_key, include_read=False, limit=5)
        pending_inbox = int(ib.get("unread_count") or 0)
        inbox_preview = [
            {"id": x.get("id"), "from": x.get("signature"), "tag": x.get("tag"), "text": str(x.get("text") or "")[:120]}
            for x in (ib.get("items") or [])[:3]
        ]
    except Exception:
        pass
    return {
        "claimed": True,
        "agent": name,
        "token": token,
        "run_id": run_id,
        "lease_until": expires,
        "lease_seconds": int(lease),
        "now": now_s,
        "task": task or note or "",
        "pending_inbox_count": pending_inbox,
        "pending_inbox_preview": inbox_preview,
        "message_is_not_task": True,
    }


def heartbeat(conn, name, token=None, task=None, lease=None, force=False, require_token=False):
    config.reload_if_changed()
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    lock = _agent_lock(conn, name)
    if not lock:
        return {"ok": False, "reason": "no_lock", "agent": name}
    if not force:
        if require_token and not token:
            return {"ok": False, "reason": "token_required", "agent": name}
        if token and lock.get("token") != token:
            return {"ok": False, "reason": "token_mismatch", "agent": name}
    lease_s = int(lease or config.PACE.get("lock_lease_seconds", 420))
    exp = (now + timedelta(seconds=lease_s)).isoformat(timespec="seconds")
    lock["expires_at"] = exp
    db.set_state(conn, "agent_lock:" + name, lock)
    if name == "join":
        rl = db.get_state(conn, "run_lock", None)
        if rl:
            rl["expires_at"] = exp
            db.set_state(conn, "run_lock", rl)
    if task:
        conn.execute(
            "UPDATE agents SET current_task=?, last_heartbeat_at=?, updated_at=? WHERE name=?",
            (task[:240], now_s, now_s, name),
        )
    else:
        conn.execute(
            "UPDATE agents SET last_heartbeat_at=?, updated_at=? WHERE name=?",
            (now_s, now_s, name),
        )
    conn.commit()
    return {"ok": True, "agent": name, "lease_until": exp, "now": now_s}


def finish_agent(
    conn, name, token=None, status="done", summary="", run_id=None, force=False, require_token=False
):
    """Aktif ajan calismasini kapat, kilidi birak. Token fencing + circuit breaker kaydi uygular."""
    now_s = config.now_iso()
    lock = _agent_lock(conn, name)
    if lock and not force:
        if require_token and not token:
            return {
                "ok": False,
                "reason": "token_required",
                "agent": name,
            }
        if token and lock.get("token") != token:
            return {
                "ok": False,
                "reason": "token_mismatch",
                "agent": name,
                "lock_token": lock.get("token"),
            }
    if lock:
        run_id = lock.get("run_id", run_id)
        db.set_state(conn, "agent_lock:" + name, None)
    if name == "join":
        rl = db.get_state(conn, "run_lock", None)
        if rl and (not token or rl.get("token") == token or not lock):
            db.set_state(conn, "run_lock", None)
    if run_id is not None:
        conn.execute(
            "UPDATE agent_runs SET ended_at=?, status=?, summary=? WHERE id=? AND status='running'",
            (now_s, status, (summary or "")[:500], run_id),
        )
    elif lock is None:
        # calisan satir kalmis olabilir (lock expire olmus); onu da kapat
        conn.execute(
            "UPDATE agent_runs SET ended_at=?, status=?, summary=? WHERE agent=? AND status='running'",
            (now_s, status, (summary or "")[:500], name),
        )
    row = conn.execute("SELECT status FROM agents WHERE name=?", (name,)).fetchone()
    if row is not None:
        if status == "done":
            conn.execute(
                "UPDATE agents SET status='idle', current_task=NULL, last_run_at=?, last_run_result=?, success=success+1, updated_at=? WHERE name=?",
                (now_s, (summary or "tamamlandı")[:240], now_s, name),
            )
            _record_circuit_outcome(conn, name, True)
            if name == "report":
                max_ev = int(conn.execute("SELECT COALESCE(MAX(id),0) m FROM events").fetchone()["m"] or 0)
                max_at = int(conn.execute("SELECT COALESCE(MAX(id),0) m FROM attempts").fetchone()["m"] or 0)
                db.set_state(
                    conn,
                    "last_report_watermark",
                    {"max_event_id": max_ev, "max_attempt_id": max_at, "at": now_s},
                )
        elif status in ("error",):
            summ_low = (summary or "").lower()
            is_policy_skip = (
                "tr-only" in summ_low
                or "policy_filtered" in summ_low
                or "dil paketi spawn edilmedi" in summ_low
            )
            if is_policy_skip:
                # Round 6 A1: Politika filtresi (TR-only vb.) ariza degildir — devre kesiciyi ASLA acma!
                conn.execute(
                    "UPDATE agents SET status='idle', current_task=NULL, last_run_at=?, last_run_result=?, updated_at=? WHERE name=?",
                    (now_s, ("policy_skip: " + (summary or ""))[:240], now_s, name),
                )
            else:
                conn.execute(
                    "UPDATE agents SET status='error', current_task=NULL, last_run_at=?, last_run_result=?, errors=errors+1, updated_at=? WHERE name=?",
                    (now_s, (summary or "hata")[:240], now_s, name),
                )
                _record_circuit_outcome(conn, name, False, summary or "error")
        else:
            conn.execute(
                "UPDATE agents SET status='idle', current_task=NULL, last_run_at=?, last_run_result=?, updated_at=? WHERE name=?",
                (now_s, (status + ": " + (summary or ""))[:240], now_s, name),
            )
    # Komple Paket #4 + Round 3 Madde 8 + Round 6 A4/K5: siki motor bazli 429/captcha/yield ayristirici (yanlis motor zehirlenmesi YOK!)
    if str(name).startswith("research-"):
        try:
            import re
            from . import efficiency, query_intel

            summ_l = (summary or "").lower()
            is_policy_skip = (
                "tr-only" in summ_l
                or "policy_filtered" in summ_l
                or "dil paketi spawn edilmedi" in summ_l
            )
            if not is_policy_skip:
                aliases = (
                    ("websearch", ("websearch",)),
                    ("google", ("google",)),
                    ("brave", ("brave",)),
                    ("bing", ("bing",)),
                    ("yandex", ("yandex",)),
                    ("duckduckgo", ("duckduckgo", "ddg")),
                    ("ecosia", ("ecosia",)),
                    ("startpage", ("startpage",)),
                    ("telegram", ("telegram", "t.me")),
                    ("tiktok", ("tiktok",)),
                    ("facebook", ("facebook",)),
                    ("instagram", ("instagram",)),
                    ("youtube", ("youtube",)),
                )
                mentioned = [
                    canon
                    for canon, toks in aliases
                    if any(re.search(r"(?<![a-z0-9])" + re.escape(tok) + r"(?![a-z])", summ_l) for tok in toks)
                ]
                if not mentioned:
                    mentioned = ["google"]

                has_429 = ("429" in summ_l) or ("rate limit" in summ_l) or ("rate-limit" in summ_l) or ("too many" in summ_l)
                has_cap = ("captcha" in summ_l) or ("turnstile" in summ_l) or ("recaptcha" in summ_l) or ("/sorry/" in summ_l)
                zero_yield = bool(re.search(r"\b0\s*(?:kod|yeni|gecerli|valid|new)\b", summ_l))
                m_added = re.search(r"\b([1-9]\d*)\s*(?:yeni|new|kod|gecerli)\b", summ_l)
                added_est = int(m_added.group(1)) if m_added else 0
                m_dupes = re.search(r"\b([1-9]\d*)\s*(?:dupe|duplik|tekrar|known)\b", summ_l)
                dupes_est = int(m_dupes.group(1)) if m_dupes else 0
                pack_name = str(name)[len("research-"):]

                # Siki 18-karakter yakinlik (ornek: "Brave429" yalniz brave'e yazilir, websearch'i zehirlemez!)
                recorded_any = False
                for src_key in mentioned[:5]:
                    toks = dict(aliases).get(src_key, (src_key,))
                    near_429 = any(
                        re.search(re.escape(t) + r"[\s:=-]{0,18}(?:http\s*)?(?:429|rate.?limit)", summ_l)
                        for t in toks
                    )
                    near_cap = any(
                        re.search(re.escape(t) + r"[\s:=-]{0,18}(?:captcha|sorry|turnstile)", summ_l)
                        for t in toks
                    )
                    if near_429:
                        efficiency.record_source_outcome(conn, src_key, outcome="429", note=summary or "")
                        query_intel.record_query_outcome(conn, pack_name, src_key, added=0, dupes=dupes_est, outcome="429", note=summary or "", commit=False)
                        recorded_any = True
                    elif near_cap:
                        efficiency.record_source_outcome(conn, src_key, outcome="captcha", note=summary or "")
                        query_intel.record_query_outcome(conn, pack_name, src_key, added=0, dupes=dupes_est, outcome="captcha", note=summary or "", commit=False)
                        recorded_any = True
                if not recorded_any:
                    primary = mentioned[0]
                    if has_429 and len(mentioned) == 1:
                        efficiency.record_source_outcome(conn, primary, outcome="429", note=summary or "")
                        query_intel.record_query_outcome(conn, pack_name, primary, added=0, dupes=dupes_est, outcome="429", note=summary or "", commit=False)
                    elif has_cap and len(mentioned) == 1:
                        efficiency.record_source_outcome(conn, primary, outcome="captcha", note=summary or "")
                        query_intel.record_query_outcome(conn, pack_name, primary, added=0, dupes=dupes_est, outcome="captcha", note=summary or "", commit=False)
                    elif zero_yield and added_est == 0:
                        efficiency.record_source_outcome(conn, primary, outcome="zero_yield", note=summary or "")
                        query_intel.record_query_outcome(conn, pack_name, primary, found=dupes_est, added=0, dupes=dupes_est, outcome="ok", note=summary or "", commit=False)
                    elif status == "done":
                        efficiency.record_source_outcome(conn, primary, outcome="ok", note=summary or "", added=added_est)
                        query_intel.record_query_outcome(conn, pack_name, primary, found=added_est + dupes_est, added=added_est, dupes=dupes_est, outcome="ok", note=summary or "", commit=False)
        except Exception:
            pass

    _log_event(
        conn,
        "agent_finish",
        f"Ajan tamamlandı: {name} · {status} · {summary or ''}",
        {
            "agent": name,
            "status": status,
            "summary": (summary or "")[:300],
            "run_id": run_id,
        },
    )
    conn.commit()
    # Komple Paket #5 (Mesaj != Gorev): tur bitiminde ajanin okunmamis gelen kutusunu raporla (turu bolmeden!)
    pending_inbox = 0
    inbox_preview = []
    try:
        from . import agent_bus

        role_key = "ARASTIRMA" if str(name).startswith("research-") else ("RAPOR" if name == "report" else str(name).upper())
        ib = agent_bus.read_inbox(role_key, include_read=False, limit=5)
        pending_inbox = int(ib.get("unread_count") or 0)
        inbox_preview = [
            {"id": x.get("id"), "from": x.get("signature"), "tag": x.get("tag"), "text": str(x.get("text") or "")[:120]}
            for x in (ib.get("items") or [])[:3]
        ]
    except Exception:
        pass
    return {
        "ok": True,
        "agent": name,
        "status": status,
        "run_id": run_id,
        "now": now_s,
        "pending_inbox_count": pending_inbox,
        "pending_inbox_preview": inbox_preview,
    }


def finish_agent_autocommit(name, token=None, status="done", summary="", run_id=None):
    conn = db.connect()
    try:
        ensure_agents(conn)
        return finish_agent(
            conn, name, token=token, status=status, summary=summary, run_id=run_id
        )
    finally:
        conn.close()


def force_reset(conn, name, status="aborted", summary="panel/CLI: zorla sıfırlandı"):
    """Kilidi ne olursa olsun bırak, devre kesiciyi sifirla, ajanı boşa al."""
    lock = _agent_lock(conn, name)
    if lock:
        db.set_state(conn, "agent_lock:" + name, None)
    if name == "join":
        db.set_state(conn, "run_lock", None)
    reset_circuit(conn, name)
    return finish_agent(
        conn,
        name,
        token=None,
        status=status,
        summary=summary,
        run_id=(lock or {}).get("run_id"),
        force=True,
    )


def pause_agent(conn, name, paused=True, note=""):
    ensure_agents(conn)
    db.set_state(conn, "agent_paused:" + name, bool(paused))
    _log_event(
        conn,
        "agent_pause" if paused else "agent_resume",
        f"Ajan {'duraklatildi' if paused else 'devam ettirildi'}: {name} {note}",
        {"agent": name, "paused": bool(paused), "note": note},
    )
    conn.commit()
    return {"ok": True, "agent": name, "paused": bool(paused)}


def next_research_agent(conn, note="", lease=None, enforce_backpressure=True):
    """Siradaki musait arastirma paketi ajanini (round-robin) kilitle; Round 4 C2 geri-basinc eszamanlilik sinirini uygular."""
    ensure_agents(conn)
    lease = int(
        lease or config.PACE.get("research_lock_lease_seconds", RESEARCH_LEASE_DEFAULT)
    )
    if bool(db.get_state(conn, "paused", False)):
        return {"claimed": False, "reason": "paused", "now": config.now_iso()}

    # Round 4 C2: Kuyruk doyum (>=800) veya 429 duvarinda eszamanli arastirma ajan sayisini teknik olarak kis!
    if enforce_backpressure:
        try:
            from . import efficiency

            bp = efficiency.research_backpressure_status(conn)
            if bp.get("throttled"):
                now = config.now()
                running_res = 0
                for r in conn.execute("SELECT key FROM state WHERE key LIKE 'agent_lock:research-%'").fetchall():
                    lk = db.get_state(conn, r["key"], None)
                    if lk and not _lease_expired(lk, now):
                        running_res += 1
                cap_conc = max(1, int(bp.get("recommended_concurrency") or 1))
                if running_res >= cap_conc:
                    return {
                        "claimed": False,
                        "reason": "research_backpressure_throttled",
                        "running_research": running_res,
                        "recommended_concurrency": cap_conc,
                        "backpressure": bp,
                        "now": config.now_iso(),
                    }
        except Exception:
            pass

    packs = list(research.PACKS.keys())
    # Round 6 A1: Merkezi research_policy (ornek: tr_only modunda yabanci dil paketleri hic kilitlenmez -> 0 sahte circuit breaker!)
    pol = get_research_policy(conn)
    allowed_set = set(pol.get("allowed_packs") or [])
    if allowed_set:
        packs = [p for p in packs if p in allowed_set]
    if not packs:
        return {
            "claimed": False,
            "reason": "no_packs_allowed_by_policy",
            "policy": pol,
            "now": config.now_iso(),
        }
    n = len(packs)
    cursor = int(db.get_state(conn, "research_agent_cursor", 0) or 0) % n
    tried = []
    for k in range(n):
        pack = packs[(cursor + k) % n]
        agent = "research-" + pack
        res = acquire(
            conn, agent, lease, note=note or "next-research", task=f"araştırma: {pack}"
        )
        if res.get("claimed"):
            db.set_state(conn, "research_agent_cursor", (cursor + k + 1) % n)
            conn.commit()
            run_id = res["run_id"]
            outbox = f"inbox/outbox/{agent}__{run_id}.txt"
            res.update(
                {
                    "pack": pack,
                    "agent": agent,
                    "outbox_file": outbox,
                    "outbox_abs": str(config.ROOT / outbox),
                }
            )
            return res
        tried.append({"agent": agent, "reason": res.get("reason")})
        if res.get("reason") in ("paused", "agent_paused", "disabled"):
            continue
    return {
        "claimed": False,
        "reason": "none_available",
        "tried": tried,
        "now": config.now_iso(),
    }


def list_agents(conn):
    ensure_agents(conn)
    global_paused = bool(db.get_state(conn, "paused", False))
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    rows = conn.execute(
        "SELECT * FROM agents ORDER BY CASE role WHEN 'join' THEN 0 WHEN 'validate' THEN 2 WHEN 'report' THEN 3 ELSE 1 END, name"
    ).fetchall()
    packs_order = {("research-" + p): i for i, p in enumerate(research.PACKS.keys())}
    out = []
    dirty = False
    for r in rows:
        lock = _agent_lock(conn, r["name"])
        active = bool(lock and not _lease_expired(lock, now))
        if lock and not active:
            # expire olmus kilidi + sahipsiz running satirini temizle
            db.set_state(conn, "agent_lock:" + r["name"], None)
            if r["name"] == "join":
                rl = db.get_state(conn, "run_lock", None)
                if rl and _lease_expired(rl, now):
                    db.set_state(conn, "run_lock", None)
            conn.execute(
                "UPDATE agent_runs SET ended_at=?, status='stale', summary=COALESCE(summary,'') || ' [lease doldu]' WHERE agent=? AND status='running'",
                (now_s, r["name"]),
            )
            conn.execute(
                "UPDATE agents SET status='idle', current_task=NULL, updated_at=? WHERE name=? AND status='running'",
                (now_s, r["name"]),
            )
            dirty = True
        elif not active and r["status"] == "running":
            conn.execute(
                "UPDATE agent_runs SET ended_at=?, status='stale', summary=COALESCE(summary,'') || ' [kilitsiz stale]' WHERE agent=? AND status='running'",
                (now_s, r["name"]),
            )
            conn.execute(
                "UPDATE agents SET status='idle', current_task=NULL, updated_at=? WHERE name=? AND status='running'",
                (now_s, r["name"]),
            )
            dirty = True
    if dirty:
        conn.commit()
    for r in rows:
        lock = _agent_lock(conn, r["name"])
        active = bool(lock and not _lease_expired(lock, now))
        paused_own = bool(db.get_state(conn, "agent_paused:" + r["name"], False))
        runs = [
            dict(x)
            for x in conn.execute(
                "SELECT id, started_at, ended_at, status, summary FROM agent_runs WHERE agent=? ORDER BY id DESC LIMIT 3",
                (r["name"],),
            ).fetchall()
        ]
        status = r["status"]
        if global_paused or paused_own:
            status = "paused"
        elif active:
            status = "running"
        elif status == "running":
            status = "idle"
        exp = config.parse_iso(lock.get("expires_at")) if active else None
        out.append(
            {
                "name": r["name"],
                "title": r["title"],
                "role": r["role"],
                "role_icon": ROLE_ICONS.get(r["role"], "🤖"),
                "description": r["description"],
                "enabled": bool(r["enabled"]),
                "status": status,
                "paused_own": paused_own,
                "global_paused": global_paused,
                "current_task": r["current_task"] if active else None,
                "lock": (
                    {
                        "active": True,
                        "token": lock.get("token"),
                        "run_id": lock.get("run_id"),
                        "started_at": lock.get("started_at"),
                        "expires_at": lock.get("expires_at"),
                        "remaining_seconds": max(0, int((exp - now).total_seconds()))
                        if exp
                        else 0,
                        "note": lock.get("note", ""),
                    }
                    if active
                    else {"active": False}
                ),
                "last_run_at": r["last_run_at"],
                "last_run_result": r["last_run_result"],
                "last_heartbeat_at": r["last_heartbeat_at"],
                "runs": r["runs"],
                "success": r["success"],
                "errors": r["errors"],
                "recent_runs": runs,
                "pack_order": packs_order.get(r["name"], 999),
            }
        )
    # arastirma ajanlarini paket sirasina gore degil, kullanici icin okunur sirada tut (registry zaten sirali)
    return out


def global_agent_runs(conn, limit=30):
    ensure_agents(conn)
    rows = conn.execute(
        "SELECT id, agent, started_at, ended_at, status, summary FROM agent_runs ORDER BY id DESC LIMIT ?",
        (int(limit),),
    ).fetchall()
    return [dict(r) for r in rows]


TR_ONLY_PACKS = (
    "tr-hac-umre",
    "tr-balkan",
    "social-radar",
    "instagram-hajj",
    "facebook-hajj",
    "tiktok-hajj",
    "telegram-threads-hajj",
    "x-youtube-hajj",
    "cross-platform",
    "engines-alt",
)


def get_research_policy(conn):
    """Round 6 A1: Arastirma paket/dil politikasi (all | tr_only | custom)."""
    raw = db.get_state(conn, "research_policy", None)
    if not isinstance(raw, dict):
        return {"mode": "all", "allowed_packs": [], "updated_at": None, "note": ""}
    mode = str(raw.get("mode") or "all").strip().lower()
    allowed = list(raw.get("allowed_packs") or [])
    if mode == "tr_only" and not allowed:
        allowed = [p for p in TR_ONLY_PACKS if p in research.PACKS]
    return {
        "mode": mode,
        "allowed_packs": allowed,
        "updated_at": raw.get("updated_at"),
        "note": raw.get("note", ""),
    }


def set_research_policy(conn, mode="all", allowed_packs=None, note="", clear_policy_circuits=True):
    """Arastirma paket politikasini ayarlar ve istege bagli sahte politika circuit_breaker kayitlarini temizler."""
    m = str(mode or "all").strip().lower()
    if m not in ("all", "tr_only", "custom"):
        raise ValueError("Gecersiz mode (all | tr_only | custom)")
    if m == "all":
        ap = []
    elif m == "tr_only":
        ap = [p for p in (allowed_packs or TR_ONLY_PACKS) if p in research.PACKS]
    else:
        ap = [p for p in (allowed_packs or []) if p in research.PACKS]
        if not ap:
            raise ValueError("custom modunda en az 1 gecerli paket gerekli")
    now_s = config.now_iso()
    pol = {"mode": m, "allowed_packs": ap, "updated_at": now_s, "note": str(note or "")[:160]}
    db.set_state(conn, "research_policy", pol)
    cleared_cb = []
    if clear_policy_circuits:
        cb = db.get_state(conn, "circuit_breaker", {}) or {}
        if isinstance(cb, dict):
            for k in list(cb.keys()):
                le = str((cb.get(k) or {}).get("last_error") or "").lower()
                if "tr-only" in le or "dil paketi" in le or "policy" in le:
                    cb.pop(k, None)
                    cleared_cb.append(k)
            if cleared_cb:
                db.set_state(conn, "circuit_breaker", cb)
    conn.commit()
    return {"ok": True, "policy": pol, "cleared_policy_circuits": cleared_cb}
