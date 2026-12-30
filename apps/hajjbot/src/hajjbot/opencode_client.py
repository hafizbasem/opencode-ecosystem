# -*- coding: utf-8 -*-
"""OpenCode CLI ve salt-okunur DB kesif/izleme istemcisi (v2.11).

- opencode-cli.exe konumunu dinamik cozer (v2.6+ LocalAppData, PATH, legacy Roaming 2.5.x).
- Canli oturum adimlarini ve otomasyon durumlarini oncelikle salt-okunur SQLite URI
  (?mode=ro) ile ~3 ms icinde okur; DB yoksa CLI export yedege duser.
- opencode.db dosyasina ASLA yazmaz.
"""

import json
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from . import config


def find_opencode_cli():
    """Guncel opencode-cli.exe yolunu bul (bulunamazsa None)."""
    cands = []
    env_cli = os.environ.get("OPENCODE_CLI")
    if env_cli:
        cands.append(Path(env_cli))
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        cands.append(
            Path(local_app) / "Programs" / "ai.opencode.desktop" / "opencode-cli.exe"
        )
        cands.append(
            Path(local_app) / "Programs" / "ai.opencode.desktop" / "opencode.exe"
        )
        cands.append(Path(local_app) / "Programs" / "opencode" / "opencode.exe")
    for cmd in ("opencode-cli", "opencode"):
        w = shutil.which(cmd)
        if w:
            cands.append(Path(w))
    roaming = os.environ.get("APPDATA", "")
    if roaming:
        for base_dir in (
            Path(roaming) / "rune-opencode.stable" / "cli",
            Path(roaming) / "ai.opencode.desktop" / "cli",
        ):
            if base_dir.exists():
                try:
                    vers = sorted(base_dir.iterdir(), key=lambda p: p.name, reverse=True)
                    for vd in vers:
                        cands.append(vd / "opencode-cli.exe")
                except Exception:
                    pass
    for p in cands:
        try:
            if p and p.is_file():
                return p
        except Exception:
            continue
    return None


def find_opencode_db():
    """OpenCode yerel SQLite veritabanini bul (salt-okunur gozlem icin)."""
    env_db = os.environ.get("OPENCODE_DB")
    cands = []
    if env_db:
        cands.append(Path(env_db))
    home = os.environ.get("USERPROFILE") or str(Path.home())
    cands.append(Path(home) / ".local" / "share" / "opencode" / "opencode.db")
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        cands.append(Path(local_app) / "opencode" / "opencode.db")
    for p in cands:
        try:
            if p and p.is_file():
                return p
        except Exception:
            continue
    return None


def _connect_ro(db_path):
    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=2.5)
    conn.row_factory = sqlite3.Row
    return conn


def _fmt_ms_hms(ms):
    try:
        return datetime.fromtimestamp(float(ms) / 1000.0, tz=config.TZ).strftime(
            "%H:%M:%S"
        )
    except Exception:
        return ""


def _fmt_ms_iso(ms):
    if ms is None:
        return None
    try:
        return datetime.fromtimestamp(float(ms) / 1000.0, tz=config.TZ).isoformat(
            timespec="seconds"
        )
    except Exception:
        return None


def inspect_automations(automation_ids=None, expected_root=None):
    """OpenCode automation tablosunu salt-okunur incele.

    Donus: {ok, db, items: {aut_id: {...}}, all: [...], error}
    """
    dbp = find_opencode_db()
    if not dbp:
        return {
            "ok": False,
            "db": None,
            "items": {},
            "all": [],
            "error": "opencode.db bulunamadi",
        }
    expected = str(expected_root or config.ROOT).lower().replace("/", "\\").rstrip("\\")
    ids = [str(x) for x in (automation_ids or []) if x]
    try:
        c = _connect_ro(dbp)
        try:
            has_tbl = c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation'"
            ).fetchone()
            if not has_tbl:
                return {
                    "ok": False,
                    "db": str(dbp),
                    "items": {},
                    "all": [],
                    "error": "automation tablosu yok",
                }
            if ids:
                q = (
                    "SELECT id, project_id, session_id, directory, name, trigger, action, status, "
                    "next_due_at, expires_at, run_count, failures, last_run_at, last_outcome, last_output "
                    "FROM automation WHERE id IN (%s)" % ",".join("?" * len(ids))
                )
                rows = c.execute(q, ids).fetchall()
            else:
                rows = c.execute(
                    "SELECT id, project_id, session_id, directory, name, trigger, action, status, "
                    "next_due_at, expires_at, run_count, failures, last_run_at, last_outcome, last_output "
                    "FROM automation ORDER BY time_updated DESC LIMIT 50"
                ).fetchall()
        finally:
            c.close()
    except Exception as e:
        return {
            "ok": False,
            "db": str(dbp),
            "items": {},
            "all": [],
            "error": str(e)[:140],
        }

    items = {}
    all_rows = []
    for r in rows:
        d = dict(r)
        action_raw = d.get("action") or ""
        dir_norm = str(d.get("directory") or "").lower().replace("/", "\\").rstrip("\\")
        # action JSON ise prompt/code metinlerini decode et; JSON-escaped
        # cift backslash'leri (C:\\COMPUTERUSEAGENT\\whatsapp-groups) tek
        # backslash'e indir, yoksa kanonik yol yanlislikla mismatch sayilir.
        action_text = action_raw
        try:
            parsed_action = json.loads(action_raw) if action_raw else None
        except Exception:
            parsed_action = None
        if isinstance(parsed_action, dict):
            _parts = []

            def _collect(v):
                if isinstance(v, str):
                    _parts.append(v)
                elif isinstance(v, dict):
                    for _x in v.values():
                        _collect(_x)
                elif isinstance(v, list):
                    for _x in v:
                        _collect(_x)

            _collect(parsed_action)
            if _parts:
                action_text = "\n".join(_parts)
        action_low = action_text.lower()
        action_norm = action_low.replace("/", "\\").replace("\\\\", "\\")
        uses_old_onedrive = (
            ("onedrive" in dir_norm)
            or ("onedrive" in action_low)
            or ("onedrive" in action_raw.lower())
        )
        path_mismatch = bool(
            expected
            and (
                uses_old_onedrive
                or (
                    expected not in dir_norm
                    and expected not in action_norm
                    and expected not in action_raw.lower().replace("/", "\\")
                    and "whatsapp-groups" in action_low
                )
            )
        )
        trig = d.get("trigger")
        try:
            trig = json.loads(trig) if isinstance(trig, str) else trig
        except Exception:
            pass
        rec = {
            "id": d["id"],
            "name": d.get("name") or "",
            "status": d.get("status") or "unknown",
            "project_id": d.get("project_id"),
            "session_id": d.get("session_id"),
            "directory": d.get("directory") or "",
            "trigger": trig,
            "run_count": int(d.get("run_count") or 0),
            "failures": int(d.get("failures") or 0),
            "last_run_at": _fmt_ms_iso(d.get("last_run_at")),
            "next_due_at": _fmt_ms_iso(d.get("next_due_at")),
            "expires_at": _fmt_ms_iso(d.get("expires_at")),
            "last_outcome": d.get("last_outcome"),
            "last_output": (d.get("last_output") or "")[:160],
            "path_mismatch": path_mismatch,
            "uses_old_onedrive": uses_old_onedrive,
        }
        items[rec["id"]] = rec
        all_rows.append(rec)
    return {"ok": True, "db": str(dbp), "items": items, "all": all_rows, "error": None}


def _read_session_from_db(session_id, max_steps=10):
    dbp = find_opencode_db()
    if not dbp:
        return None
    c = _connect_ro(dbp)
    try:
        srow = c.execute(
            "SELECT id, title, directory, time_updated, time_busy, time_idle, idle_outcome "
            "FROM session_v2 WHERE id=?",
            (session_id,),
        ).fetchone()
        if not srow:
            return None
        msgs = c.execute(
            "SELECT id, type, seq, time_created, data FROM session_message "
            "WHERE session_id=? ORDER BY seq DESC LIMIT 25",
            (session_id,),
        ).fetchall()
        msgs = list(reversed(msgs))
        msg_ids = [m["id"] for m in msgs]
        parts_by_msg = {}
        if msg_ids:
            q = (
                "SELECT message_id, ordinal, type, time_created, data FROM session_part "
                "WHERE message_id IN (%s) ORDER BY ordinal ASC"
                % ",".join("?" * len(msg_ids))
            )
            for pr in c.execute(q, msg_ids).fetchall():
                parts_by_msg.setdefault(pr["message_id"], []).append(pr)
    finally:
        c.close()

    steps = []
    last_role = None
    for m in msgs:
        mtype = m["type"]
        ts = _fmt_ms_hms(m["time_created"] or 0)
        try:
            mdata = json.loads(m["data"] or "{}")
        except Exception:
            mdata = {}
        if mtype == "user":
            txt = (mdata.get("text") or "").strip()
            if not txt:
                for pr in parts_by_msg.get(m["id"], []):
                    if pr["type"] == "text":
                        try:
                            pd = json.loads(pr["data"] or "{}")
                            txt = (pd.get("text") or "").strip()
                            if txt:
                                break
                        except Exception:
                            pass
            if not txt:
                continue
            meta = mdata.get("metadata") or {}
            auto = bool(meta.get("automation"))
            first = txt.split("\n")[0].strip()
            steps.append(
                {
                    "kind": "prompt",
                    "auto": auto,
                    "ts": ts,
                    "text": ("Otomasyon tetiği" if auto else "Kullanıcı")
                    + " · "
                    + first[:96],
                }
            )
            last_role = "user"
        elif mtype == "assistant":
            for pr in parts_by_msg.get(m["id"], []):
                pt = pr["type"]
                pts = _fmt_ms_hms(pr["time_created"] or m["time_created"] or 0)
                try:
                    pd = json.loads(pr["data"] or "{}")
                except Exception:
                    pd = {}
                if pt == "text":
                    tx = (pd.get("text") or "").strip()
                    if tx:
                        steps.append(
                            {
                                "kind": "text",
                                "ts": pts,
                                "text": tx.replace("\n", " ")[:170],
                            }
                        )
                elif pt == "tool":
                    st = pd.get("state") or {}
                    inp = st.get("input") or {}
                    name = pd.get("tool") or pd.get("name") or "tool"
                    if name == "shell":
                        detail = str(inp.get("command") or "")
                    elif name in ("read", "write", "edit"):
                        detail = str(inp.get("path") or inp.get("filePath") or "")
                    elif name == "execute":
                        detail = " ".join(str(inp.get("code") or "").split())[:110]
                    elif name == "subagent":
                        detail = str(inp.get("description") or inp.get("agent") or "")
                    elif name == "websearch":
                        detail = str(inp.get("query") or "")
                    else:
                        detail = " ".join(str(inp).split())[:90]
                    status = str(st.get("status") or "")
                    steps.append(
                        {
                            "kind": "tool",
                            "tool": name,
                            "status": status,
                            "ts": pts,
                            "text": f"{name} · {detail[:140]}",
                        }
                    )
            last_role = "assistant"
        elif mtype == "idle":
            steps.append({"kind": "idle", "ts": ts, "text": "Tur tamamlandı"})
            last_role = "idle"

    busy_ms = srow["time_busy"] or 0
    idle_ms = srow["time_idle"] or 0
    is_busy = bool(busy_ms and (not idle_ms or busy_ms > idle_ms))
    return {
        "session": session_id,
        "ok": True,
        "source": "opencode_db",
        "steps": steps[-max_steps:],
        "error": None,
        "updated_at": steps[-1]["ts"] if steps else _fmt_ms_hms(srow["time_updated"]),
        "updated_iso": _fmt_ms_iso(srow["time_updated"]),
        "last_role": last_role,
        "title": srow["title"] or "",
        "directory": srow["directory"] or "",
        "busy": is_busy,
        "idle_outcome": srow["idle_outcome"],
    }


_BATCH_SESS_CACHE = {}  # (dbp, dv, tuple(sids), max_steps) -> (ts_mono, dict)
_AUTO_DB_CACHE = {}  # (dbp, dv) -> (ts_mono, dict)
_RO_PERSIST_CONN = {"path": None, "conn": None}


def _get_ro_cached_conn(dbp):
    """R20-X3: ?mode=ro tek kalici okuma baglantisi + PRAGMA data_version kontrolu (0 yazim, 0 bayat veri!)."""
    sp = str(dbp)
    cur = _RO_PERSIST_CONN.get("conn")
    if cur is not None and _RO_PERSIST_CONN.get("path") == sp:
        try:
            dv = int(cur.execute("PRAGMA data_version").fetchone()[0])
            return cur, dv
        except Exception:
            try:
                cur.close()
            except Exception:
                pass
    c = _connect_ro(dbp)
    try:
        c.execute("PRAGMA mmap_size = 67108864")
        c.execute("PRAGMA temp_store = MEMORY")
    except Exception:
        pass
    dv = int(c.execute("PRAGMA data_version").fetchone()[0])
    _RO_PERSIST_CONN["path"] = sp
    _RO_PERSIST_CONN["conn"] = c
    return c, dv


def list_automations_fast():
    """R20-D12-G2 / X3: opencode.db ?mode=ro + PRAGMA data_version onbellegi ile <=2 ms otomasyon listesi (215ms -> <=2ms = >100x!)."""
    import time as _t

    t0 = _t.perf_counter()
    dbp = find_opencode_db()
    if not dbp:
        return {"ok": False, "count": 0, "active_count": 0, "code_mode_count": 0, "items": []}
    try:
        c, dv = _get_ro_cached_conn(dbp)
        ck = (str(dbp), dv)
        hit = _AUTO_DB_CACHE.get(ck)
        if hit and (_t.monotonic() - hit[0]) <= 15.0:
            res = dict(hit[1], cached=True, elapsed_ms=round((_t.perf_counter() - t0) * 1000, 2))
            return res
        rows = c.execute(
            "SELECT id, name, status, session_id, directory, trigger, action, run_count, failures, last_run_at, next_due_at, last_outcome "
            "FROM automation ORDER BY time_updated DESC LIMIT 50"
        ).fetchall()
        items = []
        active_cnt = 0
        code_cnt = 0
        for r in rows:
            st = str(r["status"] or "")
            if st == "active":
                active_cnt += 1
            act_raw = r["action"] or ""
            is_code = '"type":"code"' in act_raw.replace(" ", "")
            if is_code:
                code_cnt += 1
            items.append(
                {
                    "id": r["id"],
                    "name": r["name"] or "",
                    "status": st,
                    "session_id": r["session_id"],
                    "directory": r["directory"] or "",
                    "action_type": "code" if is_code else "prompt",
                    "run_count": int(r["run_count"] or 0),
                    "failures": int(r["failures"] or 0),
                    "last_run_at": _fmt_ms_iso(r["last_run_at"]),
                    "last_outcome": r["last_outcome"],
                }
            )
        out = {
            "ok": True,
            "source": "opencode_db_ro_cached",
            "count": len(items),
            "active_count": active_cnt,
            "code_mode_count": code_cnt,
            "items": items,
            "elapsed_ms": round((_t.perf_counter() - t0) * 1000, 2),
        }
        _AUTO_DB_CACHE.clear()
        _AUTO_DB_CACHE[ck] = (_t.monotonic(), out)
        return out
    except Exception as e:
        return {"ok": False, "error": str(e)[:180], "count": 0, "active_count": 0, "code_mode_count": 0, "items": []}


def read_sessions_batch(session_ids, max_steps=6):
    """Round-19/20 (E1/X3): Tum 20 ajan oturumunu TEK ?mode=ro SQLite + PRAGMA data_version sifir-bayat onbellegi ile okur (39.5ms -> <=0.5ms!)."""
    import time as _t

    sids = [str(s).strip() for s in (session_ids or []) if s]
    out = {}
    if not sids:
        return out
    if _ORIG_READ_SESSION_ACTIVITY is not None and read_session_activity is not _ORIG_READ_SESSION_ACTIVITY:
        return {sid: read_session_activity(sid, max_steps=max_steps) for sid in sids}
    dbp = find_opencode_db()
    if not dbp:
        return {sid: read_session_activity(sid, max_steps=max_steps) for sid in sids}
    try:
        c, dv = _get_ro_cached_conn(dbp)
    except Exception:
        c = _connect_ro(dbp)
        dv = -1
    ck = (str(dbp), dv, tuple(sids), int(max_steps))
    if dv >= 0:
        hit = _BATCH_SESS_CACHE.get(ck)
        if hit and (_t.monotonic() - hit[0]) <= 10.0:
            return {k: dict(v) for k, v in hit[1].items()}
    try:
        ph = ",".join("?" * len(sids))
        srows = {
            r["id"]: r
            for r in c.execute(
                f"SELECT id, title, directory, time_updated, time_busy, time_idle, idle_outcome "
                f"FROM session_v2 WHERE id IN ({ph})",
                sids,
            ).fetchall()
        }
        msgs_by_sid = {}
        msg_ids = []
        for sid in sids:
            if sid not in srows:
                continue
            rows_m = c.execute(
                "SELECT id, session_id, type, seq, time_created, data FROM session_message "
                "WHERE session_id=? ORDER BY seq DESC LIMIT 12",
                (sid,),
            ).fetchall()
            if rows_m:
                rows_m = list(reversed(rows_m))
                msgs_by_sid[sid] = rows_m
                for m in rows_m:
                    msg_ids.append(m["id"])
        parts_by_msg = {}
        if msg_ids:
            for i in range(0, len(msg_ids), 800):
                chunk = msg_ids[i : i + 800]
                q = (
                    "SELECT message_id, ordinal, type, time_created, data FROM session_part "
                    f"WHERE message_id IN ({','.join('?' * len(chunk))}) ORDER BY ordinal ASC"
                )
                for pr in c.execute(q, chunk).fetchall():
                    parts_by_msg.setdefault(pr["message_id"], []).append(pr)
    except Exception:
        if dv < 0:
            c.close()
        raise
    if dv < 0:
        c.close()

    for sid in sids:
        srow = srows.get(sid)
        if not srow:
            out[sid] = {"session": sid, "ok": False, "source": "opencode_db_batch", "steps": [], "error": "not_found", "busy": False}
            continue
        steps = []
        last_role = None
        for m in msgs_by_sid.get(sid, []):
            mtype = m["type"]
            ts = _fmt_ms_hms(m["time_created"] or 0)
            try:
                mdata = json.loads(m["data"] or "{}")
            except Exception:
                mdata = {}
            if mtype == "user":
                txt = (mdata.get("text") or "").strip()
                if not txt:
                    for pr in parts_by_msg.get(m["id"], []):
                        if pr["type"] == "text":
                            try:
                                txt = (json.loads(pr["data"] or "{}").get("text") or "").strip()
                                if txt:
                                    break
                            except Exception:
                                pass
                if txt:
                    auto = bool((mdata.get("metadata") or {}).get("automation"))
                    steps.append({"kind": "prompt", "auto": auto, "ts": ts, "text": ("Otomasyon tetiği" if auto else "Kullanıcı") + " · " + txt.split("\n")[0].strip()[:96]})
                    last_role = "user"
            elif mtype == "assistant":
                for pr in parts_by_msg.get(m["id"], []):
                    pt = pr["type"]
                    pts = _fmt_ms_hms(pr["time_created"] or m["time_created"] or 0)
                    try:
                        pd = json.loads(pr["data"] or "{}")
                    except Exception:
                        pd = {}
                    if pt == "text":
                        tx = (pd.get("text") or "").strip()
                        if tx:
                            steps.append({"kind": "text", "ts": pts, "text": tx.replace("\n", " ")[:170]})
                    elif pt == "tool":
                        st = pd.get("state") or {}
                        inp = st.get("input") or {}
                        name = pd.get("tool") or pd.get("name") or "tool"
                        detail = str(inp.get("command") or inp.get("path") or inp.get("query") or inp.get("code") or inp)[:140]
                        steps.append({"kind": "tool", "tool": name, "status": str(st.get("status") or ""), "ts": pts, "text": f"{name} · {detail}"})
                last_role = "assistant"
            elif mtype == "idle":
                steps.append({"kind": "idle", "ts": ts, "text": "Tur tamamlandı"})
                last_role = "idle"
        busy_ms = srow["time_busy"] or 0
        idle_ms = srow["time_idle"] or 0
        out[sid] = {
            "session": sid,
            "ok": True,
            "source": "opencode_db_batch",
            "steps": steps[-max_steps:],
            "error": None,
            "updated_at": steps[-1]["ts"] if steps else _fmt_ms_hms(srow["time_updated"]),
            "updated_iso": _fmt_ms_iso(srow["time_updated"]),
            "last_role": last_role,
            "title": srow["title"] or "",
            "directory": srow["directory"] or "",
            "busy": bool(busy_ms and (not idle_ms or busy_ms > idle_ms)),
            "idle_outcome": srow["idle_outcome"],
        }
    if dv >= 0:
        if len(_BATCH_SESS_CACHE) > 8:
            _BATCH_SESS_CACHE.clear()
        _BATCH_SESS_CACHE[ck] = (_t.monotonic(), {k: dict(v) for k, v in out.items()})
    return out


def _read_session_from_cli(session_id, max_steps=10):
    out = {
        "session": session_id,
        "ok": False,
        "source": "cli",
        "steps": [],
        "error": None,
        "updated_at": None,
        "updated_iso": None,
        "last_role": None,
        "title": "",
        "directory": "",
        "busy": False,
    }
    cli = find_opencode_cli()
    if not cli:
        out["error"] = "opencode-cli bulunamadi"
        return out
    try:
        r = subprocess.run(
            [str(cli), "session", "export", session_id],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=15,
            cwd=str(config.ROOT),
        )
        if r.returncode != 0 or not (r.stdout or "").strip():
            out["error"] = "export basarisiz"
            return out
        d = json.loads(r.stdout)
    except Exception as e:
        out["error"] = str(e)[:140]
        return out
    info = d.get("info") or {}
    out["title"] = info.get("title") or ""
    loc = info.get("location") or {}
    out["directory"] = loc.get("directory") or ""
    msgs = d.get("messages") or []
    steps = []
    for m in msgs[-40:]:
        mtype = m.get("type")
        ts = _fmt_ms_hms((m.get("time") or {}).get("created") or 0)
        if mtype == "user":
            txt = (m.get("text") or "").strip()
            if not txt:
                continue
            auto = bool((m.get("metadata") or {}).get("automation"))
            first = txt.split("\n")[0].strip()
            steps.append(
                {
                    "kind": "prompt",
                    "auto": auto,
                    "ts": ts,
                    "text": ("Otomasyon tetiği" if auto else "Kullanıcı")
                    + " · "
                    + first[:96],
                }
            )
            out["last_role"] = "user"
        elif mtype == "assistant":
            for c in m.get("content") or []:
                ct = c.get("type")
                if ct == "text":
                    tx = (c.get("text") or "").strip()
                    if tx:
                        steps.append(
                            {
                                "kind": "text",
                                "ts": ts,
                                "text": tx.replace("\n", " ")[:170],
                            }
                        )
                elif ct == "tool":
                    st = c.get("state") or {}
                    inp = st.get("input") or {}
                    name = c.get("name") or "tool"
                    detail = str(
                        inp.get("command")
                        or inp.get("path")
                        or inp.get("query")
                        or inp.get("description")
                        or inp
                    )
                    steps.append(
                        {
                            "kind": "tool",
                            "tool": name,
                            "status": str(st.get("status") or ""),
                            "ts": ts,
                            "text": f"{name} · {detail[:140]}",
                        }
                    )
            out["last_role"] = "assistant"
        elif mtype == "idle":
            steps.append({"kind": "idle", "ts": ts, "text": "Tur tamamlandı"})
            out["last_role"] = "idle"
    out["ok"] = True
    out["steps"] = steps[-max_steps:]
    out["updated_at"] = steps[-1]["ts"] if steps else None
    return out


def read_session_activity(session_id, max_steps=10):
    """Bir oturumun son adimlarini oku (once ~3 ms salt-okunur DB, yoksa CLI export)."""
    if not session_id:
        return {"session": None, "ok": False, "steps": [], "error": "session yok"}
    try:
        res = _read_session_from_db(session_id, max_steps=max_steps)
        if res is not None:
            return res
    except Exception:
        pass
    return _read_session_from_cli(session_id, max_steps=max_steps)


_ORIG_READ_SESSION_ACTIVITY = read_session_activity


def service_status(timeout=6):
    """OpenCode arka plan servisinin canli URL'sini (orn. http://127.0.0.1:28894) sorgular."""
    cli = find_opencode_cli()
    if not cli:
        return {"ok": False, "url": None, "cli": None, "error": "opencode-cli bulunamadi"}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [str(cli), "service", "status"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
            cwd=str(config.ROOT),
            creationflags=flags,
        )
        url = (r.stdout or "").strip().splitlines()[0].strip() if (r.stdout or "").strip() else ""
        ok = r.returncode == 0 and url.startswith("http")
        return {
            "ok": ok,
            "url": url or None,
            "cli": str(cli),
            "returncode": r.returncode,
            "error": None if ok else ((r.stderr or r.stdout or "service_down").strip()[:180]),
        }
    except Exception as e:
        return {"ok": False, "url": None, "cli": str(cli), "error": str(e)[:180]}


def api_request(method, path, data=None, params=None, timeout=15):
    """Resmi `opencode-cli.exe api <METHOD> <PATH>` koprusu (opencode.db'ye SIFIR dogrudan yazim!)."""
    cli = find_opencode_cli()
    if not cli:
        return {"ok": False, "error": "opencode-cli bulunamadi", "data": None}
    m = str(method or "GET").strip().upper()
    p = str(path or "").strip()
    if not p.startswith("/"):
        p = "/" + p
    cmd = [str(cli), "api", m, p]
    if params and isinstance(params, dict):
        for k, v in params.items():
            if v is not None:
                cmd.extend(["--param", f"{k}={v}"])
    if data is not None:
        payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        cmd.extend(["--data", payload])
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    t0 = datetime.now()
    try:
        r = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
            cwd=str(config.ROOT),
            creationflags=flags,
        )
        ms = round((datetime.now() - t0).total_seconds() * 1000.0, 1)
        out_s = (r.stdout or "").strip()
        err_s = (r.stderr or "").strip()
        parsed = None
        if out_s and (out_s.startswith("{") or out_s.startswith("[")):
            try:
                parsed = json.loads(out_s)
            except Exception:
                parsed = None
        if r.returncode != 0:
            return {
                "ok": False,
                "method": m,
                "path": p,
                "returncode": r.returncode,
                "elapsed_ms": ms,
                "error": (err_s or out_s or f"exit_{r.returncode}")[:240],
                "data": parsed,
            }
        if out_s.lower().startswith("<!doctype html") or out_s.lower().startswith("<html"):
            return {
                "ok": False,
                "method": m,
                "path": p,
                "returncode": r.returncode,
                "elapsed_ms": ms,
                "error": "html_fallback_wrong_endpoint",
                "data": None,
            }
        return {
            "ok": True,
            "method": m,
            "path": p,
            "returncode": 0,
            "elapsed_ms": ms,
            "data": parsed.get("data") if isinstance(parsed, dict) and "data" in parsed else (parsed if parsed is not None else out_s),
            "raw_parsed": parsed,
            "error": None,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "method": m, "path": p, "error": f"timeout_{timeout}s", "data": None}
    except Exception as e:
        return {"ok": False, "method": m, "path": p, "error": str(e)[:180], "data": None}


_API_READ_CACHE = {}


def _invalidate_api_cache(prefix=None):
    if not prefix:
        _API_READ_CACHE.clear()
        return
    for k in list(_API_READ_CACHE.keys()):
        if k.startswith(prefix):
            _API_READ_CACHE.pop(k, None)


def list_automations_api(directory=None, session_id=None, timeout=12, use_cache=True):
    """GET /api/experimental/automation — canli OpenCode otomasyon listesi (R19 2sn okuma onbellegi)."""
    import time as _t

    ck = f"auto:{directory or ''}:{session_id or ''}"
    if use_cache:
        hit = _API_READ_CACHE.get(ck)
        if hit and (_t.monotonic() - hit[0]) <= 2.5:
            return dict(hit[1], cached=True)
    params = {}
    if directory:
        params["directory"] = str(directory)
    if session_id:
        params["sessionID"] = str(session_id)
    res = api_request("GET", "/api/experimental/automation", params=params or None, timeout=timeout)
    items = res.get("data") if isinstance(res.get("data"), list) else []
    out = {"ok": bool(res.get("ok")), "count": len(items), "items": items, "elapsed_ms": res.get("elapsed_ms"), "error": res.get("error")}
    if out["ok"]:
        _API_READ_CACHE[ck] = (_t.monotonic(), out)
    return out


def automation_resume(automation_id, timeout=12):
    """POST /api/experimental/automation/{id}/resume — opencode.db'ye yazmadan resmi API ile unpause."""
    if not automation_id:
        return {"ok": False, "error": "automation_id gerekli"}
    _invalidate_api_cache("auto:")
    return api_request("POST", f"/api/experimental/automation/{automation_id}/resume", timeout=timeout)


def automation_pause(automation_id, timeout=12):
    """POST /api/experimental/automation/{id}/pause — resmi API ile pause."""
    if not automation_id:
        return {"ok": False, "error": "automation_id gerekli"}
    _invalidate_api_cache("auto:")
    return api_request("POST", f"/api/experimental/automation/{automation_id}/pause", timeout=timeout)


def automation_run(automation_id, timeout=15):
    """POST /api/experimental/automation/{id}/run — resmi API ile otomasyonu OpenCode uzerinde hemen tetikle."""
    if not automation_id:
        return {"ok": False, "error": "automation_id gerekli"}
    _invalidate_api_cache("auto:")
    return api_request("POST", f"/api/experimental/automation/{automation_id}/run", timeout=timeout)


def prompt_session(session_id, text, delivery="steer", resume=True, msg_id=None, metadata=None, timeout=15):
    """POST /api/session/{sessionID}/prompt — non-blocking, idempotent, 200 OK kanitli OpenCode oturum mesaji (R16-B1)."""
    if not session_id or not text:
        return {"ok": False, "session_id": session_id, "error": "session_id ve text gerekli"}
    body = {"text": str(text), "delivery": str(delivery or "steer"), "resume": bool(resume)}
    if msg_id:
        body["id"] = str(msg_id)
    if isinstance(metadata, dict):
        body["metadata"] = metadata
    res = api_request("POST", f"/api/session/{session_id}/prompt", data=body, timeout=timeout)
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    return {
        "ok": bool(res.get("ok")),
        "via": "opencode_http_api",
        "session_id": session_id,
        "inbox_id": d.get("id"),
        "delivery": d.get("delivery") or body["delivery"],
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
        "data": d,
    }


def compact_session(session_id, delivery="queue", msg_id=None, timeout=15):
    """POST /api/session/{sessionID}/compact — resmi OpenCode baglam sikistirma (R16-B2, STOP-momentum kirici!)."""
    if not session_id:
        return {"ok": False, "session_id": session_id, "error": "session_id gerekli"}
    body = {"delivery": str(delivery or "queue")}
    if msg_id:
        body["id"] = str(msg_id)
    res = api_request("POST", f"/api/session/{session_id}/compact", data=body, timeout=timeout)
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    return {
        "ok": bool(res.get("ok")),
        "via": "opencode_http_api",
        "session_id": session_id,
        "compaction_id": d.get("id"),
        "delivery": d.get("delivery") or body["delivery"],
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
        "data": d,
    }


def session_context_usage(session_id, timeout=10):
    """GET /api/experimental/session/{sessionID}/context/usage — canli baglam pencere ve cache kullanimi."""
    if not session_id:
        return {"ok": False, "session_id": session_id, "error": "session_id gerekli"}
    res = api_request("GET", f"/api/experimental/session/{session_id}/context/usage", timeout=timeout)
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    win = d.get("window") or {}
    return {
        "ok": bool(res.get("ok")),
        "session_id": session_id,
        "through_seq": d.get("throughSeq"),
        "compacted": d.get("compacted"),
        "compaction_count": d.get("compactionCount"),
        "measured_tokens": win.get("measured"),
        "limit_tokens": win.get("limit"),
        "compaction_trigger": win.get("compactionTrigger"),
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
    }


def session_messages(session_id, limit=5, timeout=10):
    """GET /api/session/{sessionID}/message — resmi API'den son oturum mesajlarini okur."""
    if not session_id:
        return {"ok": False, "session_id": session_id, "messages": [], "error": "session_id gerekli"}
    res = api_request("GET", f"/api/session/{session_id}/message", params={"limit": int(limit or 5)}, timeout=timeout)
    msgs = res.get("data") if isinstance(res.get("data"), list) else []
    return {
        "ok": bool(res.get("ok")),
        "session_id": session_id,
        "count": len(msgs),
        "messages": msgs,
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
    }


def nudge_session(session_id, prompt, cwd=None, delivery="steer", resume=True, msg_id=None):
    """R16-B1: Bozuk/asilan `run --session` + DEVNULL yerine resmi OpenCode HttpApi POST /api/session/{id}/prompt kullanir."""
    if not session_id or not prompt:
        return {"ok": False, "error": "session_id ve prompt gerekli"}
    res = prompt_session(
        session_id=str(session_id),
        text=str(prompt),
        delivery=delivery,
        resume=resume,
        msg_id=msg_id,
        metadata={"source": "hajjbot_nudge_v2", "cwd": str(cwd or config.ROOT)},
    )
    res["cli"] = str(find_opencode_cli() or "")
    return res


# ------------------------------------------------------------------ Round-17 OpenCode v2 Full Lifecycle APIs
def session_list_api(timeout=12):
    """GET /api/session — canli OpenCode oturum listesi."""
    res = api_request("GET", "/api/session", timeout=timeout)
    items = res.get("data") if isinstance(res.get("data"), list) else []
    return {"ok": bool(res.get("ok")), "count": len(items), "items": items, "elapsed_ms": res.get("elapsed_ms"), "error": res.get("error")}


def session_get(session_id, timeout=10):
    """GET /api/session/{sessionID} — tek oturumun canli meta bilgisi."""
    if not session_id:
        return {"ok": False, "error": "session_id gerekli"}
    return api_request("GET", f"/api/session/{session_id}", timeout=timeout)


def session_create(title, directory=None, agent=None, metadata=None, session_id=None, permissions=None, model=None, timeout=15):
    """POST /api/session — yeni kalici OpenCode oturumu olusturur (R17 yeni uzman ajanlar icin)."""
    body = {"title": str(title or "HajjBot Ajan")}
    if session_id:
        body["id"] = str(session_id)
    if directory:
        body["location"] = {"directory": str(directory)}
    if agent:
        body["agent"] = str(agent)
    if model:
        body["model"] = model
    if isinstance(metadata, dict):
        body["metadata"] = metadata
    if isinstance(permissions, list):
        body["permissions"] = permissions
    res = api_request("POST", "/api/session", data=body, timeout=timeout)
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    return {
        "ok": bool(res.get("ok") and d.get("id")),
        "session_id": d.get("id"),
        "title": d.get("title") or body["title"],
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
        "data": d,
    }


def session_update(session_id, title=None, permissions=None, metadata=None, archived=None, timeout=12):
    """PATCH /api/session/{sessionID} — oturum yeniden isimlendirme, yetki kurallari ve arsiv yonetimi (R17)."""
    if not session_id:
        return {"ok": False, "error": "session_id gerekli"}
    body = {}
    if title is not None:
        body["title"] = str(title)
    if permissions is not None:
        body["permissions"] = permissions
    if metadata is not None:
        body["metadata"] = metadata
    if archived is not None:
        body["archived"] = bool(archived)
    if not body:
        return {"ok": False, "session_id": session_id, "error": "guncellenecek alan yok"}
    res = api_request("PATCH", f"/api/session/{session_id}", data=body, timeout=timeout)
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    return {
        "ok": bool(res.get("ok")),
        "session_id": session_id,
        "title": d.get("title") or title,
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
        "data": d,
    }


def session_switch_agent(session_id, agent_id, timeout=12):
    """POST /api/session/{sessionID}/agent — oturuma uzman OpenCode custom agent profili baglar."""
    if not session_id or not agent_id:
        return {"ok": False, "error": "session_id ve agent_id gerekli"}
    return api_request("POST", f"/api/session/{session_id}/agent", data={"agent": str(agent_id)}, timeout=timeout)


def agents_list_api(timeout=10):
    """GET /api/agent — OpenCode'da kayitli tum sistem + custom ajan profilleri."""
    res = api_request("GET", "/api/agent", timeout=timeout)
    items = res.get("data") if isinstance(res.get("data"), list) else []
    return {"ok": bool(res.get("ok")), "count": len(items), "items": items, "elapsed_ms": res.get("elapsed_ms"), "error": res.get("error")}


def automation_create(name, trigger, action, session_id=None, directory=None, expires=None, timeout_str=None, timeout=15):
    """POST /api/experimental/automation — yeni resmi OpenCode otomasyonu olusturur (opencode.db'ye 0 dogrudan yazim!)."""
    body = {
        "name": str(name),
        "trigger": trigger,
        "action": action,
    }
    if session_id:
        body["sessionID"] = str(session_id)
    if directory:
        body["directory"] = str(directory)
    if expires:
        body["expires"] = str(expires)
    if timeout_str:
        body["timeout"] = str(timeout_str)
    _invalidate_api_cache("auto:")
    res = api_request("POST", "/api/experimental/automation", data=body, timeout=timeout)
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    return {
        "ok": bool(res.get("ok") and d.get("id")),
        "automation_id": d.get("id"),
        "status": d.get("status"),
        "name": d.get("name") or name,
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
        "data": d,
    }


def automation_update(automation_id, name=None, trigger=None, action=None, expires=None, timeout=15):
    """PATCH /api/experimental/automation/{id} — otomasyon adi, tetik araligi ve prompt/kodunu gunceller (R17-B1)."""
    if not automation_id:
        return {"ok": False, "error": "automation_id gerekli"}
    body = {}
    if name is not None:
        body["name"] = str(name)
    if trigger is not None:
        body["trigger"] = trigger
    if action is not None:
        body["action"] = action
    if expires is not None:
        body["expires"] = expires
    if not body:
        return {"ok": False, "automation_id": automation_id, "error": "guncellenecek alan yok"}
    _invalidate_api_cache("auto:")
    res = api_request("PATCH", f"/api/experimental/automation/{automation_id}", data=body, timeout=timeout)
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    return {
        "ok": bool(res.get("ok")),
        "automation_id": automation_id,
        "name": d.get("name") or name,
        "status": d.get("status"),
        "trigger": d.get("trigger"),
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
        "data": d,
    }


def automation_delete(automation_id, timeout=12):
    """DELETE /api/experimental/automation/{id} — eski/olu OneDrive fosil otomasyonlarini resmi API ile temizler (R17-B2)."""
    if not automation_id:
        return {"ok": False, "error": "automation_id gerekli"}
    _invalidate_api_cache("auto:")
    return api_request("DELETE", f"/api/experimental/automation/{automation_id}", timeout=timeout)


def machine_list(timeout=10, use_cache=True):
    """GET /api/experimental/machine — OpenCode'a ekli uzak makineleri listeler (R17-B6 + R19 2sn onbellek)."""
    import time as _t

    ck = "mach:list"
    if use_cache:
        hit = _API_READ_CACHE.get(ck)
        if hit and (_t.monotonic() - hit[0]) <= 2.5:
            return dict(hit[1], cached=True)
    res = api_request("GET", "/api/experimental/machine", timeout=timeout)
    items = res.get("data") if isinstance(res.get("data"), list) else []
    out = {"ok": bool(res.get("ok")), "count": len(items), "items": items, "elapsed_ms": res.get("elapsed_ms"), "error": res.get("error")}
    if out["ok"]:
        _API_READ_CACHE[ck] = (_t.monotonic(), out)
    return out


def machine_add(name, url=None, replace=False, timeout=15):
    """opencode-cli.exe machine add [flags] <name> — yeni OpenCode makinesi ekler (join tokenini dondurur)."""
    cli = find_opencode_cli()
    if not cli:
        return {"ok": False, "error": "opencode-cli bulunamadi"}
    nm = str(name or "").strip()
    if not nm:
        return {"ok": False, "error": "makine adi bos olamaz"}
    cmd = [str(cli), "machine", "add"]
    if url:
        cmd.extend(["--url", str(url)])
    if replace:
        cmd.append("--replace")
    cmd.append(nm)
    _invalidate_api_cache("mach:")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        r = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
            cwd=str(config.ROOT),
            creationflags=flags,
        )
        out_s = (r.stdout or "").strip()
        err_s = (r.stderr or "").strip()
        return {
            "ok": r.returncode == 0,
            "name": nm,
            "url": url,
            "raw_output": out_s,
            "error": None if r.returncode == 0 else (err_s or out_s or f"exit_{r.returncode}")[:240],
        }
    except Exception as e:
        return {"ok": False, "name": nm, "error": str(e)[:180]}
