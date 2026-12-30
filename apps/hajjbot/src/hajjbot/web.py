# -*- coding: utf-8 -*-
"""HajjBot 2.0 yerel web paneli (localhost:8765) — REST API + tek sayfa dashboard.
Kullanim: python -m hajjbot web  |  scripts\\web-start.ps1
"""

import hmac
import json
import os
import secrets
import sys
import threading
import time
import traceback
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import (
    __version__,
    config,
    db,
    core,
    research,
    report as report_mod,
    validate as validate_mod,
    ingest as ingest_mod,
    agents,
    live,
    bootcheck,
    watchdog,
    maintenance,
    comptia as comptia_mod,
    automations_plan,
    loops as loops_mod,
    usage_monitor,
    identities as identities_mod,
    agent_bus as bus_mod,
    tab_lease as tab_lease_mod,
    efficiency as efficiency_mod,
    cli as cli_mod,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_PKG_DIR = Path(__file__).resolve().parent
_WEB_BOOT_MTIMES = {p.name: p.stat().st_mtime for p in _PKG_DIR.glob("*.py")}


def _web_code_changed_since_start():
    for p in _PKG_DIR.glob("*.py"):
        try:
            if p.stat().st_mtime != _WEB_BOOT_MTIMES.get(p.name):
                return True
        except Exception:
            continue
    return False

_IDEM_LOCK = threading.Lock()
_IDEM_CACHE = {}  # key -> (monotonic_ts, status_code, body_str, extra_headers)
_IDEM_TTL_SEC = 120.0
_IDEM_MAX = 200


def _token_file_path():
    return config.ROOT / "data" / "web.token"


def ensure_web_token():
    """Yerel data/web.token dosyasini (yoksa) guvenli 32-byte rastgele token ile olusturur."""
    p = _token_file_path()
    if p.exists():
        tok = p.read_text(encoding="utf-8", errors="ignore").strip()
        if len(tok) >= 16:
            return tok
    p.parent.mkdir(parents=True, exist_ok=True)
    tok = secrets.token_hex(32)
    tmp = p.with_suffix(".token.tmp")
    tmp.write_text(tok + "\n", encoding="utf-8")
    os.replace(str(tmp), str(p))
    return tok


def _auth_required():
    webcfg = config.CONFIG.get("web", {}) or {}
    if webcfg.get("auth_required"):
        return True
    env_name = str(webcfg.get("auth_token_env") or "HAJJBOT_WEB_TOKEN")
    return bool(os.environ.get(env_name, "").strip())


def _expected_auth_token():
    webcfg = config.CONFIG.get("web", {}) or {}
    env_name = str(webcfg.get("auth_token_env") or "HAJJBOT_WEB_TOKEN")
    tok = os.environ.get(env_name, "").strip()
    if tok:
        return tok
    if webcfg.get("auth_required"):
        p = _token_file_path()
        if p.exists():
            t2 = p.read_text(encoding="utf-8", errors="ignore").strip()
            if t2:
                return t2
    return None


def _mask_sensitive_payload(obj):
    """Yetkisiz GET yanitlarinda ham davet kodlarini maskeler (Item #5)."""
    if isinstance(obj, str):
        return maintenance.sanitize_log_text(obj)
    if isinstance(obj, list):
        return [_mask_sensitive_payload(x) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "code" and isinstance(v, str) and len(v) >= 10:
                out[k] = maintenance.mask_code(v)
            elif k == "url" and isinstance(v, str) and "chat.whatsapp.com/" in v:
                out[k] = maintenance.sanitize_log_text(v)
            else:
                out[k] = _mask_sensitive_payload(v)
        return out
    return obj


def _log(msg):
    try:
        p = config.ROOT / "logs" / "web.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"[{config.now_iso()}] {msg}\n")
    except Exception:
        pass


def _rows(rows):
    return [dict(r) for r in rows]


def _q1(qs, name, default=None):
    v = qs.get(name)
    return v[0] if v else default


def _conn():
    config.reload_if_changed()
    conn = db.connect()
    db.init_db(conn)
    agents.ensure_agents(conn)
    return conn


def _host_is_local(host_header):
    if not host_header:
        return True
    h = host_header.strip()
    if h.startswith("["):
        end = h.find("]")
        hostname = h[1:end] if end > 0 else h
    else:
        hostname = h.split(":", 1)[0]
    return hostname.lower() in LOCAL_HOSTS


def _origin_is_allowed(origin_header):
    """Browser cross-site CSRF isteklerini engelle; Origin yoksa (CLI/curl) izin ver."""
    if not origin_header:
        return True
    try:
        parsed = urllib.parse.urlparse(origin_header.strip())
        return (parsed.hostname or "").lower() in LOCAL_HOSTS
    except Exception:
        return False


def api_fleet(conn):
    """Bolum 5d: Tek bakista birlesik ajan filosu, kimlikler, sekme kilidi, verimlilik, sohbet ve yasam dongusu."""
    reg = identities_mod.list_registered_agents()
    eff = efficiency_mod.compute_agent_metrics(conn, recent_limit=60)
    tl = tab_lease_mod.status(conn)
    bus = bus_mod.tail_messages(limit=15)
    wd = watchdog.check_health(conn)
    life = identities_mod.session_lifecycle_audit(stale_hours=48.0)
    return {
        "ok": True,
        "now": config.now_iso(),
        "version": str(config.CONFIG.get("version") or __version__),
        "active_topic": wd.get("active_topic"),
        "outbox_integrity": wd.get("outbox_integrity"),
        "cadence_audit": wd.get("cadence_audit"),
        "identities": reg,
        "tab_lease": tl,
        "efficiency": {
            **eff,
            "research_backpressure": efficiency_mod.research_backpressure_status(conn),
            "source_diversity": efficiency_mod.source_diversity_report(conn),
            "live_source_quality": efficiency_mod.live_source_quality_stats(conn),
        },
        "bus": bus,
        "watchdog": {
            "overall": wd["overall"],
            "issues": wd["issues"],
            "schedules": wd["schedules"],
            "detached_loops_active": wd["detached_loops_active"],
            "stale_detached_loops": wd.get("stale_detached_loops") or [],
            "browse_health": wd.get("browse_health"),
            "browse_flap_streak": wd.get("browse_flap_streak", 0),
            "join_stall": wd.get("join_stall"),
            "mcp_health": wd.get("mcp_health"),
            "web_panel_ok": wd.get("web_panel_ok", True),
            "outbox_sla": wd.get("outbox_sla"),
            "outbox_integrity": wd.get("outbox_integrity"),
            "channel_discipline": wd.get("channel_discipline"),
            "cadence_audit": wd.get("cadence_audit"),
            "active_topic": wd.get("active_topic"),
            "chat_integrity": wd.get("chat_integrity"),
            "active_alarms": wd.get("active_alarms") or [],
            "open_circuits": wd["open_circuits"],
            "honesty_note": wd["honesty_note"],
        },
        "role_contracts": identities_mod.ROLE_CONTRACTS,
        "db_hygiene": maintenance.db_hygiene_report(conn),
        "lifecycle": {
            "ok": life.get("ok"),
            "total_sessions": life.get("total_sessions"),
            "top_count": life.get("top_count"),
            "child_count": life.get("child_count"),
            "busy_count": life.get("busy_count"),
            "child_busy_count": life.get("child_busy_count"),
            "children_last_1h": life.get("children_last_1h"),
            "child_growth_alarm": life.get("child_growth_alarm"),
            "child_archive_candidates_count": life.get(
                "child_archive_candidates_count"
            ),
            "protected_count": life.get("protected_count"),
            "short_id_unique": life.get("short_id_unique"),
            "rename_needed_count": life.get("rename_needed_count"),
            "archive_candidates_count": life.get("archive_candidates_count"),
        },
    }


def api_agents(conn):
    cfg = json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
    schedules = cfg.get("agent_schedules", {})
    ag_list = agents.list_agents(conn)
    ag_list.sort(
        key=lambda a: (
            0
            if a["role"] == "join"
            else (
                1 if a["role"] == "research" else (2 if a["role"] == "validate" else 3)
            ),
            a["pack_order"] if a["role"] == "research" else 0,
        )
    )
    roles = {}
    for a in ag_list:
        r = roles.setdefault(
            a["role"],
            {
                "role": a["role"],
                "icon": a["role_icon"],
                "total": 0,
                "running": 0,
                "paused": 0,
                "error": 0,
                "idle": 0,
            },
        )
        r["total"] += 1
        st = a["status"]
        r[st if st in ("running", "paused", "error", "idle") else "idle"] += 1
    recent_events = []
    for e in conn.execute(
        "SELECT ts, type, message FROM events WHERE type LIKE 'agent_%' ORDER BY id DESC LIMIT 25"
    ).fetchall():
        recent_events.append(
            {"ts": e["ts"], "type": e["type"], "message": e["message"]}
        )
    return {
        "now": config.now_iso(),
        "version": str(config.CONFIG.get("version") or __version__),
        "global_paused": bool(db.get_state(conn, "paused", False)),
        "agents": ag_list,
        "roles": roles,
        "schedules": schedules,
        "runs": agents.global_agent_runs(conn, limit=30),
        "recent_agent_events": recent_events,
        "outbox_dir": str(config.ROOT / "inbox" / "outbox"),
    }


# ------------------------------------------------------------------ API functions
HISTORY_STATUSES = (
    "joined",
    "joined_readonly",
    "requested",
    "already_member",
    "joined_community",
    "joined_unknown",
)


def api_history(conn, qs):
    """Katilim kaydi: hangi gruba ne zaman katilindi / istek gonderildi (tek tek, kronolojik)."""
    scope = (_q1(qs, "scope", "all") or "all").lower()
    q = (_q1(qs, "q", "") or "").strip()
    where, args = [], []
    if scope == "joined":
        where.append("status='joined'")
    elif scope == "requested":
        where.append("status='requested'")
    elif scope == "other":
        where.append(
            "status IN ('joined_readonly','already_member','joined_community','joined_unknown')"
        )
    else:
        where.append(
            "status IN ('joined','joined_readonly','requested','already_member','joined_community','joined_unknown')"
        )
    if q:
        like = "%" + q + "%"
        where.append(
            "(name LIKE ? OR code LIKE ? OR region LIKE ? OR lang LIKE ? OR note LIKE ?)"
        )
        args += [like] * 5
    w = " WHERE " + " AND ".join(where)
    rows = _rows(
        conn.execute(
            "SELECT code,name,status,lang,region,source,hint,note,checked_at,found_at,validated_at FROM groups"
            + w
            + " ORDER BY COALESCE(checked_at,'') DESC, id DESC",
            args,
        ).fetchall()
    )
    today = config.today_str()
    counts = core.counts(conn)
    lj = conn.execute(
        "SELECT name, checked_at, code FROM groups WHERE status='joined' AND checked_at IS NOT NULL AND checked_at<>'' ORDER BY checked_at DESC LIMIT 1"
    ).fetchone()
    today_joined = [
        dict(r)
        for r in conn.execute(
            "SELECT code, name, lang, checked_at FROM groups WHERE status='joined' AND substr(checked_at,1,10)=? ORDER BY checked_at DESC",
            (today,),
        ).fetchall()
    ]
    today_requested = conn.execute(
        "SELECT COUNT(*) n FROM groups WHERE status='requested' AND substr(checked_at,1,10)=?",
        (today,),
    ).fetchone()["n"]
    daily_rows = conn.execute(
        "SELECT substr(checked_at,1,10) d, SUM(CASE WHEN status='joined' THEN 1 ELSE 0 END) joined, SUM(CASE WHEN status='requested' THEN 1 ELSE 0 END) requested, COUNT(*) total FROM groups WHERE checked_at IS NOT NULL AND checked_at<>'' AND status IN ('joined','requested','joined_readonly','already_member','joined_community') GROUP BY 1 ORDER BY 1 DESC LIMIT 10"
    ).fetchall()
    return {
        "items": rows,
        "total": len(rows),
        "scope": scope,
        "q": q,
        "today": today,
        "today_joined": today_joined,
        "today_joined_count": len(today_joined),
        "today_requested_count": today_requested,
        "last_join": dict(lj) if lj else None,
        "counts": counts,
        "daily": [dict(r) for r in reversed(daily_rows)],
        "now": config.now_iso(),
    }


def api_status(conn):
    g = core.guard(conn)
    g["version"] = str(config.CONFIG.get("version") or __version__)
    g["now_utc"] = config.now_utc_iso()
    return g


def api_schema_consistency_audit(conn):
    """Round 10 Ku5: Ana GET API uclarinin ortak alan (version, now) tutarliligini denetler."""
    st = api_status(conn)
    fl = api_fleet(conn)
    ag = api_agents(conn)
    sn = api_stats(conn)
    checks = {
        "status": {"version": st.get("version"), "has_now": bool(st.get("now")), "has_now_utc": bool(st.get("now_utc"))},
        "fleet": {"version": fl.get("version"), "has_now": bool(fl.get("now")), "has_ok": bool(fl.get("ok"))},
        "agents": {"version": ag.get("version"), "has_now": bool(ag.get("now"))},
        "stats": {"version": sn.get("version"), "has_guard": bool(sn.get("guard"))},
    }
    versions = {v["version"] for v in checks.values()}
    aligned = len(versions) == 1 and None not in versions
    return {"ok": aligned, "expected_version": str(config.CONFIG.get("version") or __version__), "versions_found": sorted(str(x) for x in versions), "endpoints": checks}


def _lang_rows(conn, status):
    return [
        {"lang": r["lang"], "n": r["n"]}
        for r in conn.execute(
            "SELECT COALESCE(NULLIF(lang,''),'?') lang, COUNT(*) n FROM groups WHERE status=? GROUP BY 1 ORDER BY n DESC",
            (status,),
        ).fetchall()
    ]


def api_stats(conn):
    g = core.guard(conn)
    today = config.today_str()
    now = config.now()
    today_attempts = _rows(
        conn.execute(
            "SELECT outcome, COUNT(*) n, COALESCE(SUM(counted),0) counted FROM attempts WHERE substr(ts,1,10)=? GROUP BY outcome ORDER BY n DESC",
            (today,),
        ).fetchall()
    )
    all_attempts = _rows(
        conn.execute(
            "SELECT outcome, COUNT(*) n, COALESCE(SUM(counted),0) counted FROM attempts GROUP BY outcome ORDER BY n DESC"
        ).fetchall()
    )
    recent_attempts = _rows(
        conn.execute(
            "SELECT id, ts, code, name, kind, outcome, counted, duration_ms FROM attempts ORDER BY id DESC LIMIT 12"
        ).fetchall()
    )
    reqs = _rows(
        conn.execute(
            "SELECT code, name, lang, region, source, checked_at, note FROM groups WHERE status='requested' ORDER BY COALESCE(checked_at,''), id"
        ).fetchall()
    )
    for r in reqs:
        d = config.parse_iso(r.get("checked_at"))
        r["waiting_hours"] = round((now - d).total_seconds() / 3600.0, 1) if d else None
    sources = _rows(
        conn.execute(
            "SELECT COALESCE(NULLIF(source,''),'?') source, COUNT(*) n FROM groups GROUP BY 1 ORDER BY n DESC LIMIT 12"
        ).fetchall()
    )
    events = _rows(
        conn.execute(
            "SELECT ts, type, message FROM events ORDER BY id DESC LIMIT 10"
        ).fetchall()
    )
    rstats = research.research_stats(conn)
    return {
        "version": str(config.CONFIG.get("version") or __version__),
        "guard": g,
        "total": core.total_groups(conn),
        "langs": {
            "joined": _lang_rows(conn, "joined"),
            "requested": _lang_rows(conn, "requested"),
            "pending_check": _lang_rows(conn, "pending_check"),
        },
        "today_attempts": today_attempts,
        "all_attempts": all_attempts,
        "recent_attempts": recent_attempts,
        "requested_waiting": reqs,
        "sources": sources,
        "recent_events": events,
        "research": {
            "total_recipes": rstats["total_recipes"],
            "total_uses": rstats["total_uses"],
            "cursor": rstats["cursor"],
            "last_batch": rstats["last_batch"],
        },
    }


def api_groups(conn, qs):
    where, args = [], []
    status = _q1(qs, "status", "")
    lang = _q1(qs, "lang", "")
    source = _q1(qs, "source", "")
    q = (_q1(qs, "q", "") or "").strip()
    if status:
        where.append("status=?")
        args.append(status)
    if lang:
        where.append("COALESCE(NULLIF(lang,''),'?')=?")
        args.append(lang)
    if source:
        where.append("source=?")
        args.append(source)
    if q:
        like = "%" + q + "%"
        where.append(
            "(code LIKE ? OR name LIKE ? OR hint LIKE ? OR note LIKE ? OR region LIKE ? OR source LIKE ?)"
        )
        args += [like] * 6
    w = (" WHERE " + " AND ".join(where)) if where else ""
    total = conn.execute("SELECT COUNT(*) c FROM groups" + w, args).fetchone()["c"]
    sort = _q1(qs, "sort", "default")
    order = " ORDER BY id ASC"
    if sort == "recent":
        order = " ORDER BY COALESCE(checked_at,'') DESC, id DESC"
    elif sort == "name":
        order = " ORDER BY name COLLATE NOCASE ASC, id ASC"
    try:
        limit = max(1, min(500, int(_q1(qs, "limit", 50))))
    except Exception:
        limit = 50
    try:
        offset = max(0, int(_q1(qs, "offset", 0)))
    except Exception:
        offset = 0
    items = _rows(
        conn.execute(
            "SELECT * FROM groups" + w + order + " LIMIT ? OFFSET ?",
            args + [limit, offset],
        ).fetchall()
    )
    langs_all = _rows(
        conn.execute(
            "SELECT COALESCE(NULLIF(lang,''),'?') lang, COUNT(*) n FROM groups GROUP BY 1 ORDER BY n DESC"
        ).fetchall()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items,
        "langs_all": langs_all,
        "status_counts": core.counts(conn),
    }


def api_group_detail(conn, code):
    row = conn.execute("SELECT * FROM groups WHERE code=?", (code,)).fetchone()
    if not row:
        return None
    group = dict(row)
    attempts = _rows(
        conn.execute(
            "SELECT id, ts, kind, outcome, counted, duration_ms, detail FROM attempts WHERE code=? ORDER BY id DESC LIMIT 30",
            (code,),
        ).fetchall()
    )
    events = _rows(
        conn.execute(
            "SELECT ts, type, message, data FROM events WHERE data LIKE ? ORDER BY id DESC LIMIT 30",
            ('%"code": "' + code + '"%',),
        ).fetchall()
    )
    return {"group": group, "attempts": attempts, "events": events}


def api_attempts(conn, qs):
    where, args = [], []
    outcome = _q1(qs, "outcome", "")
    code = _q1(qs, "code", "")
    if outcome:
        where.append("outcome=?")
        args.append(outcome)
    if code:
        where.append("code=?")
        args.append(code)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    try:
        limit = max(1, min(500, int(_q1(qs, "limit", 100))))
    except Exception:
        limit = 100
    total = conn.execute("SELECT COUNT(*) c FROM attempts" + w, args).fetchone()["c"]
    items = _rows(
        conn.execute(
            "SELECT * FROM attempts" + w + " ORDER BY id DESC LIMIT ?", args + [limit]
        ).fetchall()
    )
    return {"total": total, "items": items}


def api_requests(conn):
    now = config.now()
    reqs = _rows(
        conn.execute(
            "SELECT * FROM groups WHERE status='requested' ORDER BY COALESCE(checked_at,''), id ASC"
        ).fetchall()
    )
    for r in reqs:
        d = config.parse_iso(r.get("checked_at"))
        r["waiting_hours"] = round((now - d).total_seconds() / 3600.0, 1) if d else None
    att = _rows(
        conn.execute(
            "SELECT id, ts, code, name, kind, duration_ms, detail FROM attempts WHERE outcome='requested' ORDER BY id DESC LIMIT 100"
        ).fetchall()
    )
    joins = _rows(
        conn.execute(
            "SELECT id, ts, code, name, kind, outcome, counted FROM attempts WHERE outcome IN ('joined','joined_readonly') ORDER BY id DESC LIMIT 30"
        ).fetchall()
    )
    return {
        "requested": reqs,
        "request_attempts": att,
        "join_attempts": joins,
        "counts": core.counts(conn),
        "now": config.now_iso(),
    }


def api_research(conn):
    rs = research.research_stats(conn)
    batches = []
    for e in _rows(
        conn.execute(
            "SELECT ts, data FROM events WHERE type='research_take' ORDER BY id DESC LIMIT 12"
        ).fetchall()
    ):
        try:
            d = json.loads(e["data"] or "{}")
        except Exception:
            d = {}
        batches.append(
            {
                "ts": e["ts"],
                "batch_id": d.get("batch_id"),
                "pack": d.get("pack"),
                "ids": d.get("ids", []),
                "save_file": d.get("save_file"),
            }
        )
    inbox_dir = config.ROOT / "inbox"
    files = []
    if inbox_dir.exists():
        fs = [f for f in inbox_dir.glob("*") if f.is_file()]
        for f in sorted(fs, key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
            files.append(
                {
                    "name": f.name,
                    "size": f.stat().st_size,
                    "mtime": datetime.fromtimestamp(f.stat().st_mtime).strftime(
                        "%Y-%m-%d %H:%M"
                    ),
                }
            )
    yield_map = db.get_state(conn, "research_yield", {}) or {}
    packs = []
    for p in rs["packs"]:
        meta = research.PACKS[p["pack"]]
        packs.append(
            {
                "pack": p["pack"],
                "title": p["title"],
                "languages": meta["languages"],
                "file": p["file"],
                "methods": meta["methods"],
                "recipes": p["recipes"],
                "uses": p["uses"],
                "last_used_at": p["last_used_at"],
                "yield": yield_map.get(p["pack"]),
                "terms": (meta.get("terms") or []) + meta.get("websearch_terms", []),
            }
        )
    return {
        "stats": rs,
        "packs": packs,
        "batches": batches,
        "inbox_files": files,
        "research_yield": yield_map,
    }


def api_events(conn, qs):
    where, args = [], []
    typ = _q1(qs, "type", "")
    if typ:
        where.append("type=?")
        args.append(typ)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    try:
        limit = max(1, min(1000, int(_q1(qs, "limit", 150))))
    except Exception:
        limit = 150
    total = conn.execute("SELECT COUNT(*) c FROM events" + w, args).fetchone()["c"]
    items = _rows(
        conn.execute(
            "SELECT id, ts, type, message, data FROM events"
            + w
            + " ORDER BY id DESC LIMIT ?",
            args + [limit],
        ).fetchall()
    )
    for it in items:
        try:
            it["data"] = json.loads(it["data"] or "{}")
        except Exception:
            pass
    return {"total": total, "items": items}


def api_log(lines=200):
    p = config.rel_path("log")
    if not p.exists():
        return {"lines": []}
    try:
        lines = max(1, min(2000, int(lines)))
    except Exception:
        lines = 200
    content = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    return {"lines": content[-lines:]}


def api_config():
    cfg = json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
    return {
        "config": cfg,
        "root": str(config.ROOT),
        "version": __version__,
        "auth_enabled": bool(_expected_auth_token()),
        "now": config.now_iso(),
    }


def update_pace(body):
    p = config.ROOT / "config.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    pace = cfg.get("pace", {})
    limits = {
        "min_interval_seconds": (30, 3600),
        "daily_cap": (1, 500),
        "max_codes_per_run": (1, 12),
        "rate_limit_cooldown_hours": (1, 48),
    }
    for name, (lo, hi) in limits.items():
        if name in body and body[name] not in (None, ""):
            v = int(body[name])
            if not (lo <= v <= hi):
                raise ValueError(f"{name} {lo}-{hi} araliginda olmali")
            pace[name] = v
    cfg["pace"] = pace
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    config.PACE = pace
    config.CONFIG["pace"] = pace
    conn = _conn()
    try:
        core.event(
            conn,
            "config_change",
            "Pace ayarlari guncellendi: " + json.dumps(pace, ensure_ascii=False),
            pace,
        )
        core.append_log(
            f"[{config.now_iso()}] Pace ayarlari degisti (web): {json.dumps(pace, ensure_ascii=False)}"
        )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "pace": pace}


# ------------------------------------------------------------------ HTTP handler
class Handler(BaseHTTPRequestHandler):
    server_version = "HajjBot/2.11"

    def log_message(self, fmt, *args):
        _log("HTTP " + (fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-HajjBot-Root", str(config.ROOT))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, code, obj, headers=None):
        self._send(code, obj, headers=headers)

    def _is_authenticated(self):
        expected = _expected_auth_token()
        if not expected:
            return not _auth_required()
        auth = self.headers.get("Authorization", "")
        supplied = ""
        if auth.lower().startswith("bearer "):
            supplied = auth[7:].strip()
        if not supplied:
            supplied = (self.headers.get("X-HajjBot-Token") or "").strip()
        return bool(supplied and hmac.compare_digest(supplied, expected))

    def _guard_request(self, is_post=False):
        config.reload_if_changed()
        if not _host_is_local(self.headers.get("Host", "")):
            self._json(
                403, {"error": "Yalnizca yerel Host (127.0.0.1/localhost) izinli"}
            )
            return False
        if is_post:
            if not _origin_is_allowed(self.headers.get("Origin", "")):
                self._json(
                    403, {"error": "Cross-origin POST reddedildi (CSRF korumasi)"}
                )
                return False
            req_auth = _auth_required()
            expected = _expected_auth_token()
            if req_auth and not expected:
                # Fail-closed: auth zorunlu ama token yapilandirilmamis -> 503!
                self._json(
                    503,
                    {
                        "error": "Panel fail-closed: auth_required=true ama token yok (data/web.token veya HAJJBOT_WEB_TOKEN)"
                    },
                )
                return False
            if expected and not self._is_authenticated():
                self._json(
                    401,
                    {
                        "error": "Yetkisiz istek (X-HajjBot-Token veya Authorization: Bearer gerekli)"
                    },
                )
                return False
        return True

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise ValueError("Istek govdesi cok buyuk")
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def _static(self, name):
        p = STATIC_DIR / name
        if not p.exists():
            self._send(404, "not found", "text/plain; charset=utf-8")
            return
        ctype = (
            "text/html; charset=utf-8"
            if p.suffix == ".html"
            else (
                "text/css; charset=utf-8"
                if p.suffix == ".css"
                else (
                    "application/javascript; charset=utf-8"
                    if p.suffix == ".js"
                    else "application/octet-stream"
                )
            )
        )
        self._send(200, p.read_bytes(), ctype)

    def do_GET(self):
        try:
            if not self._guard_request(is_post=False):
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path == "/favicon.ico":
                return self._send(204, b"", "image/x-icon")
            if path == "/api/health":
                return self._json(
                    200,
                    {
                        "ok": True,
                        "name": "hajjbot",
                        "version": str(config.CONFIG.get("version") or __version__),
                        "loaded_version": __version__,
                        "config_version": str(config.CONFIG.get("version") or __version__),
                        "code_changed_since_start": _web_code_changed_since_start(),
                        "pid": os.getpid(),
                        "root": str(config.ROOT),
                        "auth_enabled": bool(_expected_auth_token()),
                        "auth_required": _auth_required(),
                        "now": config.now_iso(),
                    },
                )
            authed = self._is_authenticated()
            mask_if_anon = lambda obj: obj if authed else _mask_sensitive_payload(obj)
            conn = _conn()
            try:
                if path == "/api/status":
                    return self._json(200, mask_if_anon(api_status(conn)))
                if path == "/api/stats":
                    return self._json(200, mask_if_anon(api_stats(conn)))
                if path == "/api/history":
                    return self._json(200, mask_if_anon(api_history(conn, qs)))
                if path == "/api/groups":
                    return self._json(200, mask_if_anon(api_groups(conn, qs)))
                if path.startswith("/api/groups/"):
                    code = urllib.parse.unquote(path[len("/api/groups/") :])
                    d = api_group_detail(conn, code)
                    if d is None:
                        return self._json(404, {"error": "Grup bulunamadi: " + code})
                    return self._json(200, mask_if_anon(d))
                if path == "/api/attempts":
                    return self._json(200, mask_if_anon(api_attempts(conn, qs)))
                if path == "/api/requests":
                    return self._json(200, mask_if_anon(api_requests(conn)))
                if path == "/api/research":
                    return self._json(200, api_research(conn))
                if path == "/api/events":
                    return self._json(200, mask_if_anon(api_events(conn, qs)))
                if path == "/api/log":
                    return self._json(200, mask_if_anon(api_log(_q1(qs, "lines", 200))))
                if path == "/api/config":
                    return self._json(200, api_config())
                if path == "/api/agents":
                    ag = api_agents(conn)
                    if _q1(qs, "compact", "") == "1":
                        from . import token_economy

                        ag = token_economy.compact_agents_payload(ag)
                    return self._json(200, ag)
                if path == "/api/live":
                    return self._json(200, live.api_live(conn))
                if path == "/api/watchdog":
                    from . import token_economy

                    wd = watchdog.check_health(conn)
                    if _q1(qs, "compact", "") == "1":
                        wd = token_economy.compact_watchdog_payload(wd)
                    sh = _q1(qs, "since_hash", "")
                    if sh:
                        wd = token_economy.delta_envelope("watchdog", wd, since_hash=sh)
                    return self._json(200, wd)
                if path == "/api/channels":
                    return self._json(200, comptia_mod.channels_info())
                if path == "/api/automations/spec":
                    return self._json(200, automations_plan.get_rebind_plan())
                if path == "/api/automations/verify":
                    return self._json(200, automations_plan.verify_bindings())
                if path == "/api/automations/prompt-audit":
                    return self._json(200, automations_plan.audit_live_automation_prompts())
                if path == "/api/loops":
                    return self._json(200, loops_mod.list_loops())
                if path == "/api/usage":
                    return self._json(
                        200, usage_monitor.build_usage_report(update_state=False)
                    )
                if path == "/api/fleet":
                    from . import token_economy

                    fl = api_fleet(conn)
                    if _q1(qs, "compact", "") == "1":
                        fl = token_economy.compact_fleet_payload(fl)
                    sh = _q1(qs, "since_hash", "")
                    if sh:
                        fl = token_economy.delta_envelope("fleet", fl, since_hash=sh)
                    return self._json(200, fl)
                if path == "/api/token-economy":
                    from . import token_economy

                    hrs = float(_q1(qs, "hours", 24) or 24)
                    rep = token_economy.measure_role_token_budget(hours=hrs)
                    if _q1(qs, "include_context", "") == "1":
                        rep["context_bloat_audit"] = token_economy.session_context_bloat_audit(hours=hrs)
                    return self._json(200, rep)
                if path == "/api/token-economy/context-audit":
                    from . import token_economy

                    return self._json(200, token_economy.session_context_bloat_audit(hours=float(_q1(qs, "hours", 24) or 24)))
                if path == "/api/token-economy/budgets":
                    from . import token_economy

                    return self._json(200, token_economy.context_budget_compliance_report(hours=float(_q1(qs, "hours", 24) or 24)))
                if path == "/api/token-economy/diet":
                    from . import token_economy

                    return self._json(200, token_economy.per_turn_token_diet_report(conn=conn, hours=float(_q1(qs, "hours", 24) or 24)))
                if path == "/api/token-economy/compaction-plan":
                    from . import token_economy

                    return self._json(200, token_economy.session_compaction_plan(hours=float(_q1(qs, "hours", 24) or 24)))
                if path == "/api/doctor":
                    from . import doctor as doc_mod

                    return self._json(200, doc_mod.run_doctor(conn, fix=False))
                if path == "/api/query-intel":
                    from . import query_intel as qi_mod

                    return self._json(200, qi_mod.diagnose_pack_yield(conn, pack=_q1(qs, "pack", None) or None))
                if path == "/api/research/policy":
                    return self._json(200, {"ok": True, "policy": agents.get_research_policy(conn)})
                if path == "/api/auth/qr-status":
                    from . import wa_auth_assist

                    return self._json(200, wa_auth_assist.auth_assist_status(conn))
                if path == "/api/loops/conflicts":
                    return self._json(200, loops_mod.audit_loop_vs_automation_conflicts())
                if path == "/api/reconcile":
                    from . import reconcile as rec_mod

                    return self._json(
                        200,
                        rec_mod.reconcile_snapshot_to_db(
                            conn,
                            snapshot_path=_q1(qs, "file", None) or None,
                            apply=False,
                        ),
                    )
                if path == "/api/bridge-meta":
                    return self._json(200, comptia_mod.bridge_script_meta())
                if path == "/api/zero-llm":
                    from . import zero_llm

                    rl = _q1(qs, "role", "summary") or "summary"
                    if rl == "summary":
                        return self._json(200, zero_llm.gate_summary(conn))
                    return self._json(200, zero_llm.evaluate_turn(conn, rl, execute_deterministic=False, since_hash=_q1(qs, "since_hash", None)))
                if path == "/api/outcome-model":
                    from . import outcome_learner

                    m = outcome_learner.load_outcome_model(conn)
                    return self._json(200, {"ok": True, **{k: v for k, v in m.items() if k != "known_member_names"}, "known_member_names_count": m.get("known_member_names_count", 0)})
                if path == "/api/pins":
                    return self._json(200, identities_mod.pin_visibility_report())
                if path == "/api/topics/benchmark":
                    from . import topics as topics_mod

                    return self._json(200, topics_mod.evaluate_topic_readiness(conn))
                if path == "/api/browse-health":
                    from . import browse_health

                    do_probe = _q1(qs, "probe", "") == "1"
                    return self._json(
                        200,
                        browse_health.check_relay_health(
                            run_cli_status=True, run_probe=do_probe
                        ),
                    )
                if path == "/api/browse/capabilities":
                    from . import browse_health

                    return self._json(200, browse_health.browse_capabilities_report())
                if path == "/api/layout":
                    from . import screen_layout

                    return self._json(200, screen_layout.audit_live_desktop())
                if path == "/api/layout/profiles":
                    from . import screen_layout

                    return self._json(200, screen_layout.get_profiles_spec())
                if path == "/api/layout/scenarios":
                    from . import screen_layout

                    sn = _q1(qs, "scenario", "")
                    if sn:
                        return self._json(200, screen_layout.recommend_profile_for_scenario(sn))
                    return self._json(200, {"ok": True, "scenarios": screen_layout.SCENARIO_ROUTING})
                if path == "/api/layout/watch":
                    from . import live_screen

                    if _q1(qs, "history", "") == "1":
                        return self._json(200, live_screen.read_watch_history(limit=int(_q1(qs, "limit", 10) or 10)))
                    return self._json(
                        200,
                        live_screen.live_monitor_tick(
                            include_browser=_q1(qs, "no_browser", "") != "1",
                            capture_diff=_q1(qs, "diff", "") == "1",
                        ),
                    )
                if path == "/api/link-registry":
                    from . import link_registry

                    return self._json(200, link_registry.registry_stats())
                if path == "/api/schema-audit":
                    return self._json(200, api_schema_consistency_audit(conn))
                if path == "/api/messaging-integrity":
                    return self._json(200, comptia_mod.unified_messaging_integrity_audit(window_hours=24))
                if path == "/api/topics/dashboard":
                    from . import topics as topics_mod

                    return self._json(200, topics_mod.topic_yield_dashboard(conn))
                if path == "/api/topics/calendar":
                    from . import topics as topics_mod

                    return self._json(200, topics_mod.topic_discovery_calendar(conn))
                if path == "/api/cadence/plan":
                    from . import cadence_scaler

                    return self._json(200, cadence_scaler.compute_cadence_plan(conn))
                if path == "/api/daily-digest":
                    from . import daily_digest

                    return self._json(200, daily_digest.build_daily_digest(conn))
                if path == "/api/linked-devices":
                    from . import linked_devices

                    return self._json(200, linked_devices.inventory_status())
                if path == "/api/restore-drill":
                    return self._json(200, maintenance.restore_drill(conn=conn))
                if path == "/api/log-retention":
                    return self._json(200, maintenance.enforce_log_retention(dry_run=True))
                if path == "/api/query-intel/feedback":
                    from . import query_intel as qi_mod

                    return self._json(200, qi_mod.closed_loop_rotation_feedback(conn))
                if path == "/api/reconcile/extract-plan":
                    from . import reconcile as rec_mod

                    return self._json(200, rec_mod.build_code_extraction_plan(conn, max_items=int(_q1(qs, "limit", 30) or 30)))
                if path == "/api/sessions/child-policy":
                    return self._json(200, identities_mod.child_session_policy_eval())
                if path == "/api/coordinator/brief":
                    from .agents_r11 import koordinator as r11_kor

                    return self._json(200, r11_kor.coordinator_brief(conn))
                if path == "/api/coordinator/pre-resume":
                    from .agents_r11 import koordinator as r11_kor

                    return self._json(200, r11_kor.pre_resume_readiness_check(conn))
                if path == "/api/channels/telemetry":
                    from .agents_r11 import kopru as r11_kop

                    return self._json(200, r11_kop.channel_delivery_telemetry())
                if path == "/api/join/funnel":
                    from .agents_r11 import join_agent as r11_j

                    return self._json(200, r11_j.join_funnel_analytics(conn))
                if path == "/api/validate/diagnose":
                    from .agents_r11 import validate_agent as r11_v

                    return self._json(200, r11_v.diagnose_unchecked_pool(conn))
                if path == "/api/research/scorecard":
                    from .agents_r11 import arastirma as r11_a

                    return self._json(200, r11_a.pack_roi_scorecard(conn))
                if path == "/api/lists/audit":
                    from .agents_r11 import liste as r11_l

                    return self._json(200, r11_l.audit_lists_inventory(conn))
                if path == "/api/usage/forecast":
                    from .agents_r11 import izleme as r11_i

                    return self._json(200, r11_i.burn_rate_forecast())
                if path == "/api/hygiene/audit":
                    from .agents_r11 import temizlik as r11_t

                    return self._json(200, r11_t.hygiene_disk_audit())
                if path == "/api/fleet/sla-scorecard":
                    from . import fleet_intel

                    return self._json(200, fleet_intel.fleet_sla_scorecard(conn))
                if path == "/api/token-economy/savings-sim":
                    from . import fleet_intel

                    return self._json(200, fleet_intel.token_savings_simulator(conn, hours=float(_q1(qs, "hours", 24) or 24)))
                if path == "/api/automations/migration-bundle":
                    from . import fleet_intel

                    return self._json(200, fleet_intel.automation_migration_bundle(write_plan=False))
                if path == "/api/fleet/timeline":
                    from . import fleet_intel

                    return self._json(200, fleet_intel.cross_agent_event_timeline(conn, limit=int(_q1(qs, "limit", 40) or 40)))
                if path == "/api/phase-b/matrix":
                    from . import fleet_intel

                    return self._json(200, fleet_intel.phase_b_matrix_summary())
                if path == "/api/backups/retention":
                    from . import fleet_intel

                    return self._json(200, fleet_intel.backup_smart_retention(keep_recent=int(_q1(qs, "keep", 15) or 15), dry_run=True))
                if path == "/api/data-quality":
                    from . import data_quality

                    return self._json(200, data_quality.audit_data_quality(conn))
                if path == "/api/fleet/simulate":
                    from . import fleet_simulator

                    return self._json(
                        200,
                        fleet_simulator.run_e2e_fleet_simulation(
                            conn, include_restore_drill=_q1(qs, "drill", "1") != "0"
                        ),
                    )
                if path == "/api/fleet/predict":
                    from . import anomaly_predictor

                    return self._json(200, anomaly_predictor.predict_fleet_anomalies(conn))
                if path == "/api/stream":
                    once = _q1(qs, "once", "") == "1"
                    max_sec = min(25.0, max(2.0, float(_q1(qs, "max_sec", 20) or 20)))
                    conn.close()
                    conn = None
                    return self._handle_sse_stream(once=once, max_sec=max_sec)
                if path == "/api/mcp-health":
                    from . import mcp_server as mcp_mod

                    return self._json(
                        200, mcp_mod.mcp_health_report(include_processes=True)
                    )
                if path == "/api/topics":
                    from . import topics as topics_mod

                    return self._json(
                        200,
                        {
                            "ok": True,
                            "version": str(config.CONFIG.get("version") or __version__),
                            "active_topic": topics_mod.get_active_topic(conn)["slug"],
                            "topics": topics_mod.list_topics(),
                        },
                    )
                if path == "/api/outbox-integrity":
                    wh_raw = _q1(qs, "window_hours", "24")
                    wh = float(wh_raw) if wh_raw not in ("", "all", "0", None) else None
                    return self._json(200, comptia_mod.outbox_integrity_audit(window_hours=wh))
                if path == "/api/cadence-audit":
                    return self._json(200, efficiency_mod.cadence_alignment_audit(conn))
                if path == "/api/tab-lease":
                    return self._json(200, tab_lease_mod.status(conn))
                if path == "/api/bus":
                    role_q = _q1(qs, "role", None)
                    if role_q:
                        return self._json(
                            200,
                            bus_mod.read_inbox(
                                role_q, include_read=_q1(qs, "all", "") == "1"
                            ),
                        )
                    return self._json(
                        200,
                        bus_mod.tail_messages(
                            limit=int(_q1(qs, "limit", 20) or 20),
                            compact=_q1(qs, "compact", "") == "1",
                        ),
                    )
                if path == "/api/identities":
                    return self._json(
                        200,
                        {"ok": True, "agents": identities_mod.list_registered_agents()},
                    )
                if path == "/api/efficiency":
                    return self._json(
                        200,
                        efficiency_mod.compute_agent_metrics(
                            conn, recent_limit=int(_q1(qs, "recent", 60) or 60)
                        ),
                    )
                if path == "/api/sessions/lifecycle":
                    return self._json(
                        200,
                        identities_mod.session_lifecycle_audit(
                            stale_hours=float(_q1(qs, "stale_hours", 48) or 48)
                        ),
                    )
                if path == "/api/diagnostics":
                    return self._json(200, bootcheck.live_status(conn))
                if path == "/api/report":
                    if _q1(qs, "compact", "") == "1":
                        return self._json(200, report_mod.build_compact_summary(conn, write=False))
                    md = report_mod.build_markdown(conn, write=False)
                    if _q1(qs, "download", "") == "1":
                        return self._send(
                            200,
                            md,
                            "text/markdown; charset=utf-8",
                            {
                                "Content-Disposition": 'attachment; filename="hajjbot-rapor.md"'
                            },
                        )
                    return self._json(
                        200, {"markdown": md, "generated_at": config.now_iso()}
                    )
                if path == "/api/r14/telemetry":
                    from .agents_r14 import a14_koordinator

                    return self._json(200, a14_koordinator.fleet_r14_telemetry_summary(conn))
                if path == "/api/r14/mesh":
                    mp = config.ROOT / "logs" / "round14-full-mesh-matrix.json"
                    if not mp.exists():
                        return self._json(200, {"ok": False, "exists": False, "error": "full-mesh matrisi henuz uretilmedi"})
                    md = json.loads(mp.read_text(encoding="utf-8"))
                    if _q1(qs, "full", "") == "1":
                        return self._json(200, md)
                    compact_md = {k: v for k, v in md.items() if k != "pairs"}
                    compact_md["pairs_count"] = len(md.get("pairs") or [])
                    compact_md["pairs_sample"] = (md.get("pairs") or [])[:20]
                    return self._json(200, compact_md)
                if path == "/api/r14/autonomy":
                    ap = config.ROOT / "logs" / "round14-autonomy-proofs.json"
                    if not ap.exists():
                        return self._json(200, {"ok": False, "exists": False, "error": "otonomi ispatlari henuz uretilmedi"})
                    return self._json(200, json.loads(ap.read_text(encoding="utf-8")))
                if path == "/api/r14/presence":
                    from . import comm_v2

                    return self._json(200, comm_v2.presence_audit())
                if path == "/api/r14/decisions":
                    from . import autonomy_core

                    role_f = (_q1(qs, "role", "") or "").strip() or None
                    lim_f = max(1, min(300, int(_q1(qs, "limit", 60) or 60)))
                    return self._json(200, autonomy_core.list_decisions(role=role_f, limit=lim_f))
                if path == "/api/r14/m5-queue":
                    from . import autonomy_core

                    return self._json(200, autonomy_core.list_m5_approval_cards())
                if path == "/api/control-plane/status":
                    from . import opencode_control

                    inc_ctx = _q1(qs, "context", "") == "1"
                    return self._json(200, opencode_control.fleet_control_plane_status(conn, include_context=inc_ctx))
                if path == "/api/control-plane/audit":
                    from . import execution_plane

                    hrs = float(_q1(qs, "hours", 24) or 24)
                    lim = max(1, min(300, int(_q1(qs, "limit", 40) or 40)))
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "summary": execution_plane.audit_summary(hours=hrs),
                            "tail": execution_plane.read_audit_tail(limit=lim),
                        },
                    )
                if path == "/api/control-plane/surfaces":
                    from . import execution_plane

                    return self._json(200, execution_plane.audit_direct_execution_surfaces())
                if path == "/api/control-plane/stop-momentum":
                    from . import opencode_control

                    return self._json(
                        200,
                        opencode_control.detect_stop_momentum_sessions(
                            include_context=_q1(qs, "context", "") == "1"
                        ),
                    )
                if path == "/api/control-plane/observe":
                    from . import opencode_control

                    tgt = (_q1(qs, "role", "") or _q1(qs, "session_id", "") or "KOPRU").strip()
                    return self._json(
                        200,
                        opencode_control.observe_opencode_execution(
                            tgt,
                            since_iso=_q1(qs, "since", "") or None,
                            include_context=_q1(qs, "context", "1") != "0",
                        ),
                    )
                if path == "/api/control-plane/permissions-matrix":
                    from . import identities

                    return self._json(200, identities.render_fleet_permissions_matrix())
                if path in ("/api/control-plane/verify-fleet-17", "/api/control-plane/verify-fleet-20"):
                    from . import opencode_control

                    return self._json(
                        200,
                        opencode_control.verify_all_20_agents_live(
                            conn=conn, include_context=_q1(qs, "context", "") == "1"
                        ),
                    )
                if path == "/api/control-plane/r18-evals":
                    from . import r18_task_bench

                    return self._json(200, r18_task_bench.evals_summary())
                if path == "/api/fleet/machines":
                    from . import fleet_machines

                    return self._json(200, fleet_machines.machines_inventory())
                if path == "/api/fleet/machines/probe":
                    from . import fleet_machines

                    return self._json(200, fleet_machines.probe_all_machines())
                if path == "/api/live/4x":
                    from . import r19_4x_benchmark

                    return self._json(200, r19_4x_benchmark.live_4x_cockpit(conn))
                if path == "/api/r19/benchmarks":
                    from . import r19_4x_benchmark

                    return self._json(200, r19_4x_benchmark.load_benchmarks())
                if path == "/api/r19/realwork":
                    from . import r19_4x_benchmark

                    return self._json(200, r19_4x_benchmark.load_20agent_realwork())
                if path == "/api/desktop/chrome-wa-audit":
                    from . import fast_win32

                    return self._json(200, fast_win32.chrome_wa_attachment_audit())
                if path == "/api/search-accel/status":
                    from . import search_accelerator

                    return self._json(200, search_accelerator.accelerator_status())
                if path == "/api/search-accel/fts":
                    from . import search_accelerator

                    return self._json(
                        200,
                        search_accelerator.fts_search(
                            _q1(qs, "q", ""),
                            limit=int(_q1(qs, "limit", 8) or 8),
                            topic=_q1(qs, "topic", "") or None,
                        ),
                    )
                if path == "/api/search-accel/topic-plan":
                    from . import search_accelerator

                    return self._json(200, search_accelerator.build_topic_search_plan(topic=_q1(qs, "topic", "all")))
                if path == "/api/live/telemetry":
                    from . import live_telemetry

                    return self._json(200, live_telemetry.telemetry_snapshot())
                if path == "/api/live/diagnose":
                    from . import live_telemetry

                    return self._json(200, live_telemetry.diagnose_live_bottlenecks(conn))
                if path == "/api/live/visual-watch":
                    from . import live_telemetry

                    return self._json(
                        200,
                        live_telemetry.live_visual_watch(
                            target=_q1(qs, "target", "desktop"),
                            window_app=_q1(qs, "app", "") or None,
                        ),
                    )
                if path == "/api/live/app-panel":
                    from . import live_telemetry

                    return self._json(
                        200,
                        live_telemetry.opencode_app_control_panel(conn, include_uia=_q1(qs, "uia", "") == "1"),
                    )
                if path == "/api/stream/r20":
                    once = _q1(qs, "once", "") == "1"
                    max_sec = min(20.0, max(2.0, float(_q1(qs, "max_sec", 12) or 12)))
                    conn.close()
                    conn = None
                    return self._handle_r20_sse_stream(once=once, max_sec=max_sec)
                if path == "/api/desktop/uia-inspect":
                    from . import fast_uia

                    if _q1(qs, "full", "") == "1":
                        return self._json(200, fast_uia.inspect_opencode_surfaces())
                    return self._json(200, fast_uia.verify_opencode_fast(include_header=True))
                if path == "/api/desktop/ergonomics":
                    from . import fast_win32

                    return self._json(200, fast_win32.audit_ergonomics())
                if path == "/api/desktop/preview":
                    from . import fast_win32

                    app_q = _q1(qs, "app", "opencode")
                    pw = fast_win32.capture_window_printwindow(app=app_q, out_path=None, fmt="jpeg", quality=78)
                    if not pw.get("ok") or not pw.get("jpeg_bytes"):
                        return self._json(503, {"ok": False, "error": pw.get("error") or "preview_failed"})
                    return self._send(200, pw["jpeg_bytes"], "image/jpeg", {"Cache-Control": "no-store"})
                if path == "/api/channels/matrix":
                    return self._json(200, comptia_mod.channels_health_matrix())
                if path == "/api/groups/inventory-fast":
                    from . import priority

                    return self._json(200, priority.group_inventory_fast(conn))
                if path == "/api/groups/join-eta":
                    from . import priority

                    return self._json(200, priority.join_eta_forecast(conn))
                if path == "/api/r20/benchmarks":
                    from . import r20_4x_suite

                    return self._json(200, r20_4x_suite.load_r20_benchmarks())
                if path == "/api/r20/realwork":
                    from . import r20_4x_suite

                    return self._json(200, r20_4x_suite.load_r20_agent_realwork())
                if path == "/api/funnel":
                    return self._json(200, efficiency_mod.live_funnel_snapshot(conn))
                if path == "/api/tr/refresh":
                    from . import priority

                    return self._json(200, priority.refresh_tr_eligible_pool(conn, limit=int(_q1(qs, "limit", 30) or 30)))
                if path == "/api/tr/lang-edges":
                    from . import priority

                    return self._json(200, priority.diagnose_tr_lang_edges(conn))
                if path == "/api/tr/discovery-plan":
                    from . import tr_discovery

                    return self._json(200, tr_discovery.build_browse_engine_plan(conn, limit=int(_q1(qs, "limit", 8) or 8)))
                if path == "/api/chrome/unified-health":
                    from . import browse_health

                    return self._json(200, browse_health.unified_chrome_wa_health(run_cli_status=_q1(qs, "cli", "") == "1"))
                return self._json(404, {"error": "Bilinmeyen endpoint: " + path})
            finally:
                if conn is not None:
                    conn.close()
        except Exception as e:
            _log("GET HATA " + self.path + " :: " + traceback.format_exc())
            self._json(500, {"error": str(e)})

    def _handle_r20_sse_stream(self, once=False, max_sec=12.0):
        """R20-M4: Gercek-zamanli p50/p95/p99 + 20-oturum + ergonomi + WA SSE akisi (/api/stream/r20)."""
        import time as _t
        from . import live_telemetry

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close" if once else "keep-alive")
        self.end_headers()
        t_end = _t.monotonic() + float(max_sec)
        try:
            while True:
                c_loc = db.connect()
                try:
                    frame = live_telemetry.build_r20_sse_frame(c_loc)
                finally:
                    c_loc.close()
                chunk = f"event: r20_pulse\ndata: {json.dumps(frame, ensure_ascii=False, separators=(',', ':'))}\n\n"
                self.wfile.write(chunk.encode("utf-8"))
                self.wfile.flush()
                if once or _t.monotonic() >= t_end:
                    break
                _t.sleep(2.0)
        except Exception:
            pass

    def _handle_sse_stream(self, once=False, max_sec=20.0):
        """R13-F1: Gercek-zamanli Server-Sent Events (SSE) durum akisi (ThreadingHTTPServer uzerinde bloklamaz)."""
        import hashlib
        import time as _t

        def _snapshot():
            c_loc = db.connect()
            try:
                g = core.guard(c_loc)
                ob = comptia_mod.outbox_sla_stats(paused=bool(g.get("paused")))
                ci = bus_mod.verify_chat_integrity()
                payload = {
                    "ok": True,
                    "version": str(config.CONFIG.get("version") or __version__),
                    "at": config.now_iso(),
                    "paused": bool(g.get("paused")),
                    "stop_file": (config.ROOT / "STOP-COORDINATOR.txt").exists(),
                    "used": int(g.get("used") or 0),
                    "cap": int(g.get("cap") or 100),
                    "counts": g.get("counts") or {},
                    "outbox_pending": int(ob.get("pending") or 0),
                    "chat_lines": int(ci.get("current_lines") or 0),
                    "chat_ok": bool(ci.get("ok")),
                }
                sig = hashlib.sha1(
                    json.dumps(
                        [payload["paused"], payload["stop_file"], payload["used"], payload["counts"], payload["outbox_pending"], payload["chat_lines"]],
                        sort_keys=True,
                    ).encode("utf-8")
                ).hexdigest()[:12]
                payload["hash"] = sig
                return payload
            finally:
                c_loc.close()

        # Ilk snapshot'i header gondermeden once al ki hata olursa temiz JSON 500 donsun
        snap = _snapshot()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Connection", "close" if once else "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True

        deadline = _t.monotonic() + float(max_sec)
        last_hash = snap["hash"]
        try:
            frame = f"event: pulse\ndata: {json.dumps(snap, ensure_ascii=False)}\n\n"
            self.wfile.write(frame.encode("utf-8"))
            self.wfile.flush()
            if once:
                return
            while _t.monotonic() < deadline:
                _t.sleep(2.5)
                snap = _snapshot()
                if snap["hash"] != last_hash:
                    last_hash = snap["hash"]
                    frame = f"event: state\ndata: {json.dumps(snap, ensure_ascii=False)}\n\n"
                    self.wfile.write(frame.encode("utf-8"))
                    self.wfile.flush()
                else:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def do_POST(self):
        from . import execution_plane

        try:
            if not self._guard_request(is_post=True):
                return
            path = urllib.parse.urlparse(self.path).path
            body = self._body()
            hdr_dict = {k: v for k, v in self.headers.items()}
            with execution_plane.request_plane_context(http_headers=hdr_dict):
                return self._dispatch_post(path, body)
        except execution_plane.ExecutionPlaneViolationError as epv:
            return self._json(epv.http_status, epv.to_dict())
        except Exception as e:
            _log("POST HATA " + self.path + " :: " + traceback.format_exc())
            self._json(400, {"error": str(e)})

    def _dispatch_post(self, path, body):
        if True:
            # Hizli CLI RPC koprusu (Idempotency-Key onbellekli — wa.ps1 cift-calisma korumasi, Item #3)
            if path == "/api/cli":
                idem_key = (self.headers.get("Idempotency-Key") or "").strip()
                now_m = time.monotonic()
                if idem_key:
                    with _IDEM_LOCK:
                        hit = _IDEM_CACHE.get(idem_key)
                        if hit and (now_m - hit[0]) <= _IDEM_TTL_SEC:
                            hdrs = dict(hit[3])
                            hdrs["X-HajjBot-Idempotent-Replay"] = "1"
                            return self._send(
                                hit[1], hit[2], "application/json; charset=utf-8", hdrs
                            )
                argv = body.get("args")
                handled, payload, pretty = cli_mod.execute_fast(argv)
                if not handled:
                    return self._json(
                        501,
                        {"ok": False, "fallback": True},
                        headers={"X-HajjBot-Fallback": "1"},
                    )
                formatted = json.dumps(
                    payload, ensure_ascii=False, indent=2 if pretty else None
                )
                out_hdrs = {"X-HajjBot-Cli-Fast": "1"}
                if idem_key:
                    with _IDEM_LOCK:
                        if len(_IDEM_CACHE) >= _IDEM_MAX:
                            cutoff = now_m - _IDEM_TTL_SEC
                            stale_k = [
                                k for k, v in _IDEM_CACHE.items() if v[0] < cutoff
                            ]
                            for k in stale_k:
                                _IDEM_CACHE.pop(k, None)
                            if len(_IDEM_CACHE) >= _IDEM_MAX:
                                _IDEM_CACHE.pop(next(iter(_IDEM_CACHE)), None)
                        _IDEM_CACHE[idem_key] = (now_m, 200, formatted, out_hdrs)
                return self._send(
                    200,
                    formatted,
                    "application/json; charset=utf-8",
                    out_hdrs,
                )

            conn = _conn()
            try:
                if path == "/api/watchdog/heal":
                    return self._json(200, watchdog.heal(conn, rearm=False))
                if path == "/api/watchdog/rearm":
                    targets = body.get("targets")
                    return self._json(
                        200,
                        watchdog.heal(
                            conn,
                            rearm=True,
                            targets=targets if isinstance(targets, list) else None,
                        ),
                    )
                if path == "/api/check-codes":
                    codes = body.get("codes") or []
                    if isinstance(codes, str):
                        codes = ingest_mod.extract_codes(codes)
                    return self._json(200, ingest_mod.check_known_codes(conn, codes))
                if path == "/api/channels/config":
                    return self._json(
                        200,
                        comptia_mod.configure_channel(
                            str(body.get("channel") or ""),
                            chat_name=body.get("chat_name"),
                            created=body.get("created"),
                            match_prefixes=body.get("match_prefixes"),
                            icon_set=body.get("icon_set"),
                        ),
                    )
                if path == "/api/automations/bind":
                    return self._json(
                        200,
                        automations_plan.bind_automation(
                            str(body.get("key") or ""),
                            str(body.get("automation_id") or ""),
                            session=body.get("session"),
                            interval_minutes=body.get("interval_minutes"),
                        ),
                    )
                if path == "/api/archive-invalid":
                    return self._json(
                        200,
                        maintenance.archive_invalid(
                            conn,
                            older_days=float(body.get("older_days", 14)),
                            dry_run=not bool(body.get("apply", False)),
                        ),
                    )
                if path == "/api/sanitize-logs":
                    return self._json(
                        200,
                        maintenance.sanitize_existing_logs(
                            dry_run=not bool(body.get("apply", False))
                        ),
                    )
                if path == "/api/loops/register":
                    return self._json(
                        200,
                        loops_mod.register_loop(
                            str(body.get("name") or ""),
                            pid=body.get("pid"),
                            reason=str(body.get("reason") or "api"),
                            meta=body.get("meta"),
                        ),
                    )
                if path == "/api/usage":
                    rep = usage_monitor.build_usage_report(
                        state_override=body.get("state_override"),
                        update_state=bool(body.get("update_state", False)),
                    )
                    if body.get("queue") and rep.get("ok"):
                        rep["queued"] = comptia_mod.queue_message(
                            rep["text"],
                            kind="usage",
                            channel="opencode",
                            meta={"auto_periodic": True},
                        )
                    return self._json(200, rep)
                if path == "/api/tab-lease":
                    act = str(body.get("action") or "status").strip().lower()
                    if act == "acquire":
                        return self._json(
                            200,
                            tab_lease_mod.acquire(
                                conn,
                                str(body.get("owner") or ""),
                                token=body.get("token"),
                                lease_seconds=int(body.get("lease_seconds") or 120),
                                purpose=str(body.get("purpose") or ""),
                                tab_id=body.get("tab_id"),
                                priority=body.get("priority"),
                                enqueue_if_busy=bool(body.get("enqueue_if_busy", True)),
                            ),
                        )
                    if act == "heartbeat":
                        return self._json(
                            200,
                            tab_lease_mod.heartbeat(
                                conn,
                                str(body.get("owner") or ""),
                                str(body.get("token") or ""),
                                lease_seconds=int(body.get("lease_seconds") or 120),
                                tab_id=body.get("tab_id"),
                            ),
                        )
                    if act == "release":
                        return self._json(
                            200,
                            tab_lease_mod.release(
                                conn,
                                str(body.get("owner") or ""),
                                token=body.get("token"),
                                force=bool(body.get("force", False)),
                            ),
                        )
                    if act == "observe":
                        return self._json(
                            200,
                            tab_lease_mod.observe_tab(
                                conn,
                                tab_id=body.get("tab_id"),
                                url=str(body.get("url") or ""),
                                state_hint=str(body.get("state") or "ok"),
                                observer=str(body.get("observer") or "api"),
                                authorized_change=bool(body.get("authorized", False)),
                                notify=bool(body.get("notify", True)),
                            ),
                        )
                    return self._json(200, tab_lease_mod.status(conn))
                if path == "/api/bus":
                    act = str(body.get("action") or "post").strip().lower()
                    if act == "drain":
                        return self._json(
                            200,
                            bus_mod.drain_inbox(
                                str(body.get("role") or ""),
                                ack=bool(body.get("ack", True)),
                            ),
                        )
                    if act == "alarm":
                        return self._json(
                            200,
                            bus_mod.route_alarm(
                                conn,
                                str(body.get("role") or "DENETCI"),
                                str(body.get("session_id") or ""),
                                str(body.get("title") or ""),
                                evidence=str(body.get("evidence") or ""),
                                recommendation=str(body.get("recommendation") or ""),
                                severity=str(body.get("severity") or "P1"),
                                cooldown_minutes=int(
                                    body.get("cooldown_minutes") or 60
                                ),
                                nudge_coordinator=bool(
                                    body.get("nudge_coordinator", False)
                                ),
                                queue_wa_alert=bool(body.get("queue_wa_alert", False)),
                            ),
                        )
                    return self._json(
                        200,
                        bus_mod.post_message(
                            str(body.get("role") or ""),
                            str(body.get("session_id") or ""),
                            str(body.get("text") or ""),
                            tag=str(body.get("tag") or "GOZLEM"),
                            target=body.get("target"),
                            decision=body.get("decision"),
                            reason=body.get("reason"),
                            sync_wa=bool(body.get("sync_wa", False)),
                            conn=conn,
                        ),
                    )
                if path == "/api/identities/register":
                    return self._json(
                        200,
                        identities_mod.register_agent(
                            str(body.get("role") or ""),
                            str(body.get("session_id") or ""),
                            purpose=str(body.get("purpose") or ""),
                            title=str(body.get("title") or ""),
                            protected=bool(body.get("protected", True)),
                        ),
                    )
                if path == "/api/identities/sync":
                    return self._json(200, identities_mod.sync_registry_and_map())
                if path == "/api/efficiency/source":
                    return self._json(
                        200,
                        efficiency_mod.record_source_outcome(
                            conn,
                            str(body.get("source") or ""),
                            outcome=str(body.get("outcome") or "ok"),
                            note=str(body.get("note") or ""),
                            added=int(body.get("added") or 0),
                        ),
                    )
                if path == "/api/sessions/cleanup":
                    return self._json(
                        200,
                        identities_mod.cleanup_stale_sessions(
                            stale_hours=float(body.get("stale_hours") or 48.0),
                            apply=bool(body.get("apply", False)),
                        ),
                    )
                if path == "/api/channels/send":
                    item = comptia_mod.queue_message(
                        str(body.get("text") or ""),
                        kind=str(body.get("kind") or "manual"),
                        channel=body.get("channel"),
                    )
                    return self._json(200, {"ok": bool(item), "queued": item})
                if path == "/api/outbox-integrity/resolve":
                    return self._json(
                        200,
                        comptia_mod.resolve_outbox_losses(
                            reason=str(body.get("reason") or "verified_fix"),
                            ids=body.get("ids"),
                            before_ts=body.get("before_ts"),
                        ),
                    )
                if path == "/api/reconcile":
                    from . import reconcile as rec_mod

                    return self._json(
                        200,
                        rec_mod.reconcile_snapshot_to_db(
                            conn,
                            snapshot_path=body.get("file") or None,
                            apply=bool(body.get("apply", False)),
                            include_unchecked=bool(body.get("include_unchecked", True)),
                        ),
                    )
                if path == "/api/doctor":
                    from . import doctor as doc_mod

                    return self._json(200, doc_mod.run_doctor(conn, fix=bool(body.get("fix", False))))
                if path == "/api/research/policy":
                    return self._json(
                        200,
                        agents.set_research_policy(
                            conn,
                            mode=str(body.get("mode") or "all"),
                            allowed_packs=body.get("allowed_packs"),
                            note=str(body.get("note") or ""),
                            clear_policy_circuits=bool(body.get("clear_policy_circuits", True)),
                        ),
                    )
                if path == "/api/topics":
                    from . import topics as topics_mod

                    act = str(body.get("action") or "register").strip().lower()
                    if act == "use":
                        return self._json(
                            200,
                            topics_mod.set_active_topic(
                                conn, str(body.get("slug") or body.get("topic") or "")
                            ),
                        )
                    if act == "update_activity":
                        return self._json(
                            200,
                            topics_mod.update_group_activity(
                                conn,
                                str(body.get("code") or ""),
                                member_count=body.get("member_count"),
                                last_message_at=body.get("last_message_at"),
                                topic=body.get("topic"),
                            ),
                        )
                    return self._json(200, topics_mod.register_topic(body))
                if path == "/api/fix-langs":
                    return self._json(
                        200,
                        maintenance.fix_mislabeled_langs(
                            conn,
                            dry_run=not bool(body.get("apply", False)),
                            include_ar=bool(body.get("include_ar", True)),
                            include_tr_rescue=bool(body.get("include_tr_rescue", True)),
                        ),
                    )
                if path == "/api/layout/apply":
                    from . import screen_layout

                    return self._json(
                        200,
                        screen_layout.apply_live_profile(
                            profile_name=str(body.get("profile") or "tri-command"),
                            tidy=bool(body.get("tidy", True)),
                            focus_app=body.get("focus") or None,
                        ),
                    )
                if path == "/api/layout/tidy":
                    from . import screen_layout

                    return self._json(200, screen_layout.tidy_live_desktop())
                if path == "/api/layout/window":
                    from . import screen_layout

                    act = str(body.get("action") or "").strip().lower()
                    app = str(body.get("app") or "").strip()
                    if act == "move":
                        return self._json(200, screen_layout.move_window(app, x=body.get("x"), y=body.get("y")))
                    if act == "resize":
                        return self._json(200, screen_layout.resize_window(app, width=body.get("width"), height=body.get("height")))
                    if act == "slide":
                        return self._json(200, screen_layout.slide_window(app, direction=body.get("direction", "right"), step=int(body.get("step", 120))))
                    if act == "scale":
                        return self._json(200, screen_layout.scale_window(app, delta_pct=int(body.get("delta_pct", 15))))
                    if act == "state":
                        return self._json(200, screen_layout.set_window_state(app, state=body.get("state", "restore"), force=bool(body.get("force", False))))
                    if act == "swap":
                        return self._json(200, screen_layout.swap_windows(app, str(body.get("app_b") or "")))
                    return self._json(400, {"ok": False, "error": "Gecersiz window action: " + act})
                if path == "/api/browse/apply-settings":
                    from . import browse_health

                    return self._json(200, browse_health.apply_recommended_browse_settings())
                if path == "/api/screenshot/capture":
                    from . import screenshot_service

                    return self._json(200, screenshot_service.capture_on_demand(target=str(body.get("target") or "desktop"), out_path=body.get("out_path") or None))
                if path == "/api/campaign/plan":
                    from . import campaign

                    cid = str(body.get("campaign_id") or f"panel-preview-{config.now().strftime('%Y%m%d-%H%M%S')}")
                    return self._json(
                        200,
                        campaign.plan_campaign(
                            conn,
                            cid,
                            str(body.get("template") or "Selam {{group_name}} ({{topic}}, {{date}})"),
                            topic=body.get("topic") or None,
                            lang=body.get("lang") or None,
                            min_interval_seconds=int(body.get("min_interval_seconds") or 180),
                            daily_cap=int(body.get("daily_cap") or body.get("limit") or 20),
                        ),
                    )
                if path == "/api/link-health/probe":
                    from . import link_health

                    return self._json(
                        200,
                        link_health.probe_pending_health(
                            conn,
                            limit=int(body.get("limit") or 20),
                            min_age_days=float(body.get("min_age_days") or 0.0),
                            topic=body.get("topic") or None,
                            apply=bool(body.get("apply", False)),
                        ),
                    )
                if path == "/api/backup":
                    return self._json(
                        200,
                        maintenance.backup_db(
                            conn,
                            keep=body.get("keep"),
                            tag=str(body.get("tag") or "panel"),
                        ),
                    )
                if path == "/api/maintain":
                    return self._json(
                        200,
                        maintenance.maintain(
                            conn,
                            do_backup=bool(body.get("backup", True)),
                            do_rotate=bool(body.get("rotate", True)),
                            keep_backups=body.get("keep"),
                            max_log_bytes=body.get("max_log_bytes"),
                            tag=str(body.get("tag") or "panel"),
                        ),
                    )
                if path == "/api/analyze":
                    r = bootcheck.analyze(write=True)
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "markdown": r["markdown"],
                            "summary": r["summary"],
                            "report": r["report"],
                        },
                    )
                if path == "/api/boot-check":
                    r = bootcheck.boot_check(source=str(body.get("source", "panel")))
                    r2 = {
                        k: r[k]
                        for k in (
                            "ok",
                            "new_boot",
                            "boot_at",
                            "uptime_seconds",
                            "source",
                            "cleaned",
                            "anomalies",
                            "checks",
                            "report",
                        )
                    }
                    return self._json(200, r2)
                if path == "/api/pause":
                    g = core.pause(conn, str(body.get("note", "") or "web panel"))
                    return self._json(200, {"ok": True, "guard": _gsummary(g)})
                if path == "/api/resume":
                    rearm = bool(body.get("rearm", False))
                    g = core.resume(
                        conn,
                        str(body.get("note", "") or "web panel"),
                        rearm=rearm,
                    )
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "guard": _gsummary(g),
                            "reaped": g.get("reaped"),
                            "watchdog_overall": g.get("watchdog_overall"),
                            "watchdog_issues": g.get("watchdog_issues") or [],
                            "rearm_nudged": g.get("rearm_nudged") or [],
                        },
                    )
                if path == "/api/stop":
                    g = core.stop_for(
                        conn,
                        hours=body.get("hours"),
                        note=str(body.get("note", "") or "web panel"),
                    )
                    return self._json(200, {"ok": True, "guard": _gsummary(g)})
                if path == "/api/clear-stop":
                    g = core.clear_stop(conn, note="web panel")
                    return self._json(200, {"ok": True, "guard": _gsummary(g)})
                if path == "/api/release":
                    r = core.release_run(conn, note="web panel")
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "released": r.get("released"),
                            "token": r.get("token"),
                        },
                    )
                if path == "/api/agents/pause":
                    return self._json(
                        200,
                        agents.pause_agent(
                            conn, str(body.get("name", "")), True, note="web panel"
                        ),
                    )
                if path == "/api/agents/resume":
                    return self._json(
                        200,
                        agents.pause_agent(
                            conn, str(body.get("name", "")), False, note="web panel"
                        ),
                    )
                if path == "/api/agents/reset":
                    return self._json(
                        200, agents.force_reset(conn, str(body.get("name", "")))
                    )
                if path == "/api/config/pace":
                    return self._json(200, update_pace(body))
                if path == "/api/mark":
                    r = core.mark_code(
                        conn,
                        str(body.get("code", "")),
                        str(body.get("status", "")),
                        name=body.get("name"),
                        note=body.get("note"),
                    )
                    return self._json(200, r)
                if path == "/api/skip":
                    codes = body.get("codes") or []
                    if isinstance(codes, str):
                        codes = [
                            c.strip()
                            for c in codes.replace("\n", ",").split(",")
                            if c.strip()
                        ]
                    r = core.skip_codes(
                        conn,
                        codes,
                        note=str(body.get("note") or "alakasiz bulundu (web panel)"),
                    )
                    return self._json(200, r)
                if path == "/api/validate":
                    codes = body.get("codes") or []
                    if isinstance(codes, str):
                        codes = [
                            c.strip()
                            for c in codes.replace("\n", ",").split(",")
                            if c.strip()
                        ]
                    r = validate_mod.validate_and_apply(
                        conn,
                        codes=codes or None,
                        all_unchecked=bool(body.get("all")),
                        retry_failed=bool(body.get("retry_failed")),
                        quiet=True,
                    )
                    return self._json(
                        200,
                        {
                            "ok": True,
                            "total": r["total"],
                            "valid": r["valid"],
                            "promoted": r["promoted"],
                            "transient": r.get("transient", 0),
                            "rate_429": r.get("rate_429", 0),
                            "alarm": r.get("alarm"),
                            "lines": r["lines"][:80],
                            "counts": r["counts"],
                        },
                    )
                if path == "/api/ops/restore-drill":
                    return self._json(200, maintenance.restore_drill(conn=conn))
                if path == "/api/bus/post":
                    txt = str(body.get("text") or "").strip()
                    if not txt:
                        return self._json(400, {"error": "text alani zorunlu"})
                    return self._json(
                        200,
                        bus_mod.post_message(
                            sender_role=str(body.get("sender_role") or "KOORDINATOR"),
                            session_id=str(body.get("session_id") or "ses_webpanel_ui0001"),
                            body=txt,
                            tag=str(body.get("tag") or "BILGI"),
                            target=str(body.get("target") or "ALL"),
                            thread_id=body.get("thread_id") or None,
                            conn=conn,
                        ),
                    )
                if path == "/api/control-plane/dispatch":
                    from . import opencode_control

                    return self._json(
                        200,
                        opencode_control.dispatch_session_prompt(
                            str(body.get("target") or body.get("role") or body.get("session_id") or ""),
                            str(body.get("text") or ""),
                            delivery=str(body.get("delivery") or "steer"),
                            resume=bool(body.get("resume", True)),
                            idempotency_key=body.get("idempotency_key") or None,
                            force_quota=bool(body.get("force_quota", False)),
                            caller_note="web_api_control_plane",
                        ),
                    )
                if path == "/api/control-plane/compact":
                    from . import opencode_control

                    return self._json(
                        200,
                        opencode_control.compact_agent_session(
                            str(body.get("target") or body.get("role") or body.get("session_id") or ""),
                            delivery=str(body.get("delivery") or "queue"),
                        ),
                    )
                if path == "/api/control-plane/automation":
                    from . import opencode_control

                    return self._json(
                        200,
                        opencode_control.automation_action(
                            str(body.get("target") or body.get("key") or body.get("automation_id") or ""),
                            action=str(body.get("action") or "resume"),
                            dry_run=bool(body.get("dry_run", False)),
                        ),
                    )
                if path == "/api/control-plane/auto-compact":
                    from . import opencode_control

                    return self._json(
                        200,
                        opencode_control.auto_compact_bloated_sessions(
                            threshold_tokens=int(body.get("threshold_tokens") or 220000),
                            dry_run=bool(body.get("dry_run", False)),
                        ),
                    )
                if path == "/api/fleet/machines/add":
                    from . import fleet_machines

                    return self._json(
                        200,
                        fleet_machines.register_opencode_machine(
                            str(body.get("name") or ""),
                            url=body.get("url") or None,
                            replace=bool(body.get("replace", False)),
                            dry_run=bool(body.get("dry_run", False)),
                        ),
                    )
                if path == "/api/r19/benchmarks/run":
                    from . import r19_4x_benchmark

                    return self._json(
                        200,
                        r19_4x_benchmark.run_4x_benchmarks(
                            conn, run_ps_uia=bool(body.get("run_ps_uia", False))
                        ),
                    )
                if path == "/api/desktop/fast-win":
                    from . import fast_win32

                    fw_act = str(body.get("action") or "status").strip().lower()
                    if fw_act == "layout":
                        return self._json(
                            200,
                            fast_win32.apply_ergonomic_layout(
                                profile=str(body.get("profile") or "dual-chrome-ergonomic"),
                                hide_opencode=bool(body.get("hide_opencode", False)),
                                hide_antigravity=bool(body.get("hide_antigravity", False)),
                            ),
                        )
                    return self._json(
                        200,
                        fast_win32.window_control(
                            app=str(body.get("app") or ""),
                            action=fw_act,
                            x=body.get("x"),
                            y=body.get("y"),
                            width=body.get("width"),
                            height=body.get("height"),
                            direction=str(body.get("direction") or "down"),
                            step=int(body.get("step") or 120),
                            delta_pct=int(body.get("delta_pct") or 0),
                            ticks=int(body.get("ticks") or 5),
                        ),
                    )
                if path == "/api/r20/benchmarks/run":
                    from . import r20_4x_suite

                    return self._json(200, r20_4x_suite.run_r20_benchmarks(conn))
                if path == "/api/desktop/uia-action":
                    from . import fast_uia

                    ua = str(body.get("action") or "verify").strip().lower()
                    if ua == "open":
                        return self._json(200, fast_uia.open_surface_fast(str(body.get("query") or "")))
                    if ua == "select":
                        return self._json(200, fast_uia.select_session_fast(str(body.get("query") or "")))
                    return self._json(200, fast_uia.verify_opencode_fast(include_header=True))
                if path == "/api/desktop/ergo-action":
                    from . import fast_win32

                    ea = str(body.get("action") or "layout").strip().lower()
                    if ea == "snap":
                        return self._json(200, fast_win32.snap_window(str(body.get("app") or "opencode"), preset=str(body.get("preset") or "oc-left-56")))
                    if ea == "save":
                        return self._json(200, fast_win32.save_workspace_layout(name=str(body.get("name") or "default")))
                    if ea == "restore":
                        return self._json(200, fast_win32.restore_workspace_layout(name=str(body.get("name") or "default")))
                    if ea == "scroll_smooth":
                        return self._json(
                            200,
                            fast_win32.scroll_smooth(
                                str(body.get("app") or "opencode"),
                                direction=str(body.get("direction") or "down"),
                                ticks=int(body.get("ticks") or 5),
                                background=bool(body.get("background", False)),
                            ),
                        )
                    return self._json(200, fast_win32.apply_ergonomic_layout(tidy_stray=True))
                return self._json(404, {"error": "Bilinmeyen endpoint: " + path})
            finally:
                conn.close()


def _gsummary(g):
    return {
        k: g[k]
        for k in (
            "now",
            "paused",
            "paused_at",
            "stop_until",
            "stop_active",
            "cap",
            "used",
            "cap_remaining",
            "last_attempt_at",
            "interval_seconds",
            "next_eligible_at",
            "wait_seconds",
            "can_attempt",
            "reason",
            "counts",
        )
    }


def run_server(host=None, port=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    webcfg = config.CONFIG.get("web", {})
    host = host or webcfg.get("host", "127.0.0.1")
    port = int(port or webcfg.get("port", 8765))
    db.init_db()
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    print(
        f"HajjBot {__version__} web panel: http://{host}:{port}  (root: {config.ROOT})",
        flush=True,
    )
    _log(f"WEB START http://{host}:{port} root={config.ROOT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    run_server()
