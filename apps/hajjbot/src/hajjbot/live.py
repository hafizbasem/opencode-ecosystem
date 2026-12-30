# -*- coding: utf-8 -*-
"""Canli izleme API'si (v2.5): ajan oturumlarindaki anlik adimlar + infografik verileri.

Oturum icerigi `opencode-cli session export <id>` ile okunur (4 sn onbellek, paralel).
"""

import concurrent.futures
import json
import threading
import time as _time
from datetime import datetime
from . import config, db, core, agents, research, opencode_client, watchdog

_CACHE = {"ts": 0.0, "sessions": None, "session_ids": None}
_LOCK = threading.Lock()
_STATUS_LABELS = {
    "joined": "Sohbet edilebilir",
    "requested": "İstek bekliyor",
    "pending_check": "Doğrulanmış aday",
    "unchecked": "Doğrulanmamış aday",
    "expired": "Geçersiz",
    "skipped_community": "Topluluk (atlandı)",
    "skipped_irrelevant": "Alakasız (elendi)",
    "joined_readonly": "Salt-okunur",
    "joined_community": "Topluluk (üye)",
    "already_member": "Zaten üye",
    "joined_unknown": "Belirsiz",
    "rate_limited": "Limit/ban",
}


def _fmt_ts(created_ms):
    try:
        return datetime.fromtimestamp(created_ms / 1000.0).strftime("%H:%M:%S")
    except Exception:
        return ""


def _session_activity(session_id, max_steps=10):
    """Bir OpenCode oturumunun son mesajlarindan adim listesi cikar (once ~3ms salt-okunur DB, yoksa CLI)."""
    return opencode_client.read_session_activity(session_id, max_steps=max_steps)


def _get_sessions(session_ids):
    ids = [s for s in session_ids if s]
    now = _time.time()
    with _LOCK:
        if (
            _CACHE["sessions"] is not None
            and (now - _CACHE["ts"] < 4.0)
            and _CACHE["session_ids"] == ids
        ):
            return _CACHE["sessions"]
    data = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {sid: ex.submit(_session_activity, sid) for sid in ids}
        for sid, f in futs.items():
            try:
                data[sid] = f.result()
            except Exception as e:
                data[sid] = {
                    "session": sid,
                    "ok": False,
                    "steps": [],
                    "error": str(e)[:100],
                }
    with _LOCK:
        _CACHE.update({"ts": _time.time(), "sessions": data, "session_ids": ids})
    return data


def api_live(conn):
    now = config.now()
    g = core.guard(conn)
    counts = g["counts"]
    cfg = json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
    schedules = cfg.get("agent_schedules", {})
    session_ids = [v.get("session") for v in schedules.values() if v.get("session")]
    sess = _get_sessions(session_ids)

    ag_list = agents.list_agents(conn)
    role_session = {
        v.get("role"): v.get("session") for v in schedules.values() if v.get("role")
    }

    # ajan listesine oturum adimlarini ilistir
    for a in ag_list:
        sid = None
        if a["role"] == "join":
            sid = role_session.get("join")
        elif a["role"] == "validate":
            sid = role_session.get("validate")
        elif a["role"] == "report":
            sid = role_session.get("report")
        elif a["role"] == "research":
            sid = role_session.get(
                "research"
            )  # koordinator oturumu; alt ajanlar kendi kilidiyle ayrica listelenir
        s = sess.get(sid) if sid else None
        a["session_id"] = sid
        a["session"] = {
            "ok": bool(s and s.get("ok")),
            "updated_at": s.get("updated_at") if s else None,
            "steps": (s.get("steps") or [])[-4:] if s else [],
        }

    sessions_out = []
    label_by_role = {
        "join": "Join Ajanı oturumu",
        "research": "Araştırma Koordinatörü oturumu",
        "validate": "Doğrulama Ajanı oturumu",
        "report": "Rapor Ajanı oturumu",
    }
    for role, v in schedules.items():
        sid = v.get("session")
        s = sess.get(sid, {"session": sid, "ok": False, "steps": [], "error": "yok"})
        last_step = (s.get("steps") or [])[-1] if s.get("steps") else None
        sessions_out.append(
            {
                "role": v.get("role") or role,
                "key": role,
                "label": v.get("label") or role,
                "session": sid,
                "ok": bool(s.get("ok")),
                "title": s.get("title") or "",
                "updated_at": s.get("updated_at"),
                "last_step": last_step,
                "steps": s.get("steps") or [],
                "error": s.get("error"),
                "live": bool(
                    last_step
                    and last_step.get("kind") == "tool"
                    and last_step.get("status") not in ("completed", "error")
                ),
            }
        )

    # infografik verileri
    dist_rows = conn.execute(
        "SELECT status, COUNT(*) n FROM groups GROUP BY status ORDER BY n DESC"
    ).fetchall()
    dist = [
        {
            "status": r["status"],
            "label": _STATUS_LABELS.get(r["status"], r["status"]),
            "n": r["n"],
        }
        for r in dist_rows
        if r["n"] > 0
    ]
    total_groups = sum(x["n"] for x in dist)
    pipeline = [
        {"key": "joined", "label": "Sohbet edilebilir", "n": counts["joinedChat"]},
        {"key": "requested", "label": "İstek bekliyor", "n": counts["requested"]},
        {"key": "pending", "label": "Doğrulanmış aday", "n": counts["pendingCheck"]},
        {"key": "unchecked", "label": "Doğrulanmamış aday", "n": counts["unchecked"]},
        {
            "key": "other",
            "label": "Elendi / topluluk / geçersiz",
            "n": counts["skippedCommunity"]
            + counts["expired"]
            + counts["skippedIrrelevant"]
            + counts["joinedReadonly"]
            + counts["joinedCommunity"]
            + counts["alreadyMember"],
        },
    ]
    today = config.today_str()
    hourly_rows = conn.execute(
        "SELECT substr(ts,12,2) hr, COUNT(*) n, COALESCE(SUM(counted),0) c FROM attempts WHERE substr(ts,1,10)=? GROUP BY 1",
        (today,),
    ).fetchall()
    hourly = {str(r["hr"]): {"n": r["n"], "counted": r["c"]} for r in hourly_rows}
    days_rows = conn.execute(
        "SELECT substr(ts,1,10) d, COUNT(*) n, COALESCE(SUM(counted),0) c FROM attempts GROUP BY 1 ORDER BY 1 DESC LIMIT 7"
    ).fetchall()
    daily = [
        {"day": r["d"], "n": r["n"], "counted": r["c"]} for r in reversed(days_rows)
    ]
    lang_joined = [
        {"lang": r["lang"], "n": r["n"]}
        for r in conn.execute(
            "SELECT COALESCE(NULLIF(lang,''),'?') lang, COUNT(*) n FROM groups WHERE status='joined' GROUP BY 1 ORDER BY n DESC"
        ).fetchall()
    ]
    lang_pending = [
        {"lang": r["lang"], "n": r["n"]}
        for r in conn.execute(
            "SELECT COALESCE(NULLIF(lang,''),'?') lang, COUNT(*) n FROM groups WHERE status='pending_check' GROUP BY 1 ORDER BY n DESC LIMIT 10"
        ).fetchall()
    ]
    events = [
        dict(r)
        for r in conn.execute(
            "SELECT ts, type, message FROM events ORDER BY id DESC LIMIT 14"
        ).fetchall()
    ]
    try:
        log_lines = (
            open(config.rel_path("log"), encoding="utf-8", errors="ignore")
            .read()
            .splitlines()[-10:]
        )
    except Exception:
        log_lines = []
    log_lines = list(reversed(log_lines))
    outbox_dir = config.ROOT / "inbox" / "outbox"
    outbox = []
    if outbox_dir.exists():
        for f in sorted(
            outbox_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True
        )[:10]:
            outbox.append(
                {
                    "name": f.name,
                    "size": f.stat().st_size,
                    "mtime": datetime.fromtimestamp(f.stat().st_mtime).strftime(
                        "%H:%M:%S"
                    ),
                }
            )
    rs = research.research_stats(conn)
    summary = {
        "agents_total": len(ag_list),
        "agents_running": sum(1 for a in ag_list if a["status"] == "running"),
        "research_running": sum(
            1 for a in ag_list if a["role"] == "research" and a["status"] == "running"
        ),
        "research_done": sum(a["success"] for a in ag_list if a["role"] == "research"),
    }
    return {
        "now": now.isoformat(timespec="seconds"),
        "guard": {
            k: g[k]
            for k in (
                "paused",
                "stop_active",
                "stop_until",
                "used",
                "cap",
                "cap_remaining",
                "reason",
                "can_attempt",
                "wait_seconds",
                "next_eligible_at",
                "last_attempt_at",
                "interval_seconds",
                "lock",
                "counts",
                "total_groups",
            )
        },
        "summary": summary,
        "agents": ag_list,
        "sessions": sessions_out,
        "charts": {
            "distribution": dist,
            "total_groups": total_groups,
            "pipeline": pipeline,
            "today_attempts_hourly": hourly,
            "today": today,
            "daily": daily,
            "lang_joined": lang_joined,
            "lang_pending": lang_pending,
        },
        "feed": {"events": events, "log": log_lines},
        "outbox": outbox,
        "research": {
            "total_recipes": rs["total_recipes"],
            "total_uses": rs["total_uses"],
            "cursor": rs["cursor"],
            "packs": len(rs["packs"]),
            "recent_batches": [],
        },
        "watchdog": watchdog.check_health(conn),
    }
