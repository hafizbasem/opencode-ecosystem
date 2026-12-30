# -*- coding: utf-8 -*-
"""Singleton arka plan dongu kayit defteri (data/loops/*.json — PID/lock + restart nedeni)."""

import json
import os
import re
from pathlib import Path

from . import config, db


def _loops_dir():
    d = config.ROOT / "data" / "loops"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_name(name):
    s = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(name or "").strip())
    if not s:
        raise ValueError("Dongu adi bos olamaz")
    return s


def _pid_alive(pid):
    try:
        pid = int(pid)
        if pid <= 0:
            return False
    except Exception:
        return False
    if os.name == "nt":
        try:
            import ctypes

            h = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)
            if not h:
                return False
            res = ctypes.windll.kernel32.WaitForSingleObject(h, 0)
            ctypes.windll.kernel32.CloseHandle(h)
            return res != 0
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def register_loop(name, pid=None, reason="start", meta=None):
    """Singleton dongu kaydi: ayni adla canli baska PID varsa reddeder (duplicate loop engeli)."""
    sname = _safe_name(name)
    p = _loops_dir() / f"{sname}.json"
    pid = int(pid or os.getpid())
    now_s = config.now_iso()
    prev = None
    if p.exists():
        try:
            prev = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            prev = None
    if prev and prev.get("pid") and int(prev["pid"]) != pid and _pid_alive(prev["pid"]):
        return {
            "ok": False,
            "registered": False,
            "reason": "already_running",
            "name": sname,
            "existing_pid": int(prev["pid"]),
            "started_at": prev.get("started_at"),
        }
    history = list((prev or {}).get("restarts") or [])
    if prev and prev.get("pid"):
        history.append(
            {
                "at": now_s,
                "old_pid": prev.get("pid"),
                "new_pid": pid,
                "reason": str(reason or "restart")[:140],
            }
        )
    rec = {
        "name": sname,
        "pid": pid,
        "started_at": now_s,
        "last_heartbeat_at": now_s,
        "status": "running",
        "reason": str(reason or "start")[:140],
        "meta": meta or {},
        "restarts": history[-20:],
    }
    db.write_json_atomic(p, rec)
    return {"ok": True, "registered": True, "loop": rec}


def heartbeat_loop(name, pid=None, note=""):
    sname = _safe_name(name)
    p = _loops_dir() / f"{sname}.json"
    if not p.exists():
        return {"ok": False, "reason": "not_registered", "name": sname}
    rec = json.loads(p.read_text(encoding="utf-8"))
    if pid is not None and int(rec.get("pid") or 0) != int(pid):
        return {"ok": False, "reason": "pid_mismatch", "name": sname, "owner_pid": rec.get("pid")}
    rec["last_heartbeat_at"] = config.now_iso()
    if note:
        rec["note"] = str(note)[:200]
    db.write_json_atomic(p, rec)
    return {"ok": True, "loop": rec}


def stop_loop(name, pid=None, reason="stopped"):
    sname = _safe_name(name)
    p = _loops_dir() / f"{sname}.json"
    if not p.exists():
        return {"ok": True, "stopped": False, "reason": "not_found"}
    rec = json.loads(p.read_text(encoding="utf-8"))
    if pid is not None and int(rec.get("pid") or 0) != int(pid):
        return {"ok": False, "stopped": False, "reason": "pid_mismatch"}
    rec["status"] = "stopped"
    rec["stopped_at"] = config.now_iso()
    rec["stop_reason"] = str(reason or "stopped")[:140]
    db.write_json_atomic(p, rec)
    return {"ok": True, "stopped": True, "loop": rec}


def list_loops():
    """Tum kayitli dongulerin canlilik (alive/dead) ve son aktivite ozetini dondurur."""
    now = config.now()
    items = []
    for p in sorted(_loops_dir().glob("*.json")):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        alive = _pid_alive(rec.get("pid"))
        hb = config.parse_iso(rec.get("last_heartbeat_at"))
        hb_age = max(0, int((now - hb).total_seconds())) if hb else None
        items.append(
            {
                "name": rec.get("name") or p.stem,
                "pid": rec.get("pid"),
                "alive": alive,
                "status": "running" if (alive and rec.get("status") == "running") else ("dead" if rec.get("status") == "running" else rec.get("status")),
                "started_at": rec.get("started_at"),
                "last_heartbeat_at": rec.get("last_heartbeat_at"),
                "heartbeat_age_seconds": hb_age,
                "note": rec.get("note", ""),
                "restart_count": len(rec.get("restarts") or []),
            }
        )
    # Ek olarak bilinen dis dongu log dosyalarinin son degisim yasini da raporla
    log_signals = {}
    for key, fname in (
        ("bridge_loop", "bridge-dongu.log"),
        ("supervisor_loop", "coordinator-supervisor.log"),
        ("hourly_usage_loop", "opencode-usage.log"),
    ):
        lp = config.ROOT / "logs" / fname
        if lp.exists():
            from datetime import datetime

            mdt = datetime.fromtimestamp(lp.stat().st_mtime, tz=config.TZ)
            age_s = max(0, int((now - mdt).total_seconds()))
            log_signals[key] = {
                "file": fname,
                "last_write_at": mdt.isoformat(timespec="seconds"),
                "age_seconds": age_s,
                "recent": age_s <= 600,
            }
    return {
        "ok": True,
        "now": config.now_iso(),
        "loops": items,
        "alive_count": sum(1 for x in items if x["alive"]),
        "external_log_signals": log_signals,
    }


def retire_legacy_loop(name, reason="migrated_to_opencode_automation"):
    """Round 6 O1: Eski oturum-ici/detached donguyu kalici emekli olarak isaretler (cift calisma riskini bitirir)."""
    sname = _safe_name(name)
    p = _loops_dir() / f"{sname}.json"
    now_s = config.now_iso()
    prev = {}
    if p.exists():
        try:
            prev = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    prev.update(
        {
            "name": sname,
            "status": "retired",
            "retired_at": now_s,
            "retire_reason": str(reason or "migrated_to_opencode_automation")[:140],
        }
    )
    db.write_json_atomic(p, prev)
    return {"ok": True, "retired": True, "loop": prev}


def audit_loop_vs_automation_conflicts(db_path=None):
    """Round 6 O1 + A34: Aktif OpenCode otomasyonlari ile eski detached donguler arasindaki cift/olu dongu riskini tespit eder."""
    import sqlite3
    from . import opencode_client

    lp = list_loops()
    active_loops = {x["name"]: x for x in (lp.get("loops") or []) if x.get("alive") and x.get("status") == "running"}
    retired_loops = [x["name"] for x in (lp.get("loops") or []) if x.get("status") == "retired"]
    dead_loops = [x["name"] for x in (lp.get("loops") or []) if x.get("status") == "dead"]

    active_autos = []
    dbp = Path(db_path) if db_path else opencode_client.find_opencode_db()
    if dbp and dbp.exists():
        try:
            oc = sqlite3.connect(dbp.resolve().as_uri() + "?mode=ro", uri=True, timeout=3.0)
            oc.row_factory = sqlite3.Row
            for r in oc.execute("SELECT id, name, session_id, trigger FROM automation WHERE status='active'"):
                active_autos.append(dict(r))
            oc.close()
        except Exception:
            pass

    auto_text = " ".join(str(a.get("name") or "").lower() for a in active_autos)
    conflicts = []
    checks = (
        ("supervisor", ("süperviz", "superviz")),
        ("usage", ("izleme", "kullanım", "usage")),
        ("bridge", ("köprü", "kopru", "bridge")),
    )
    for loop_key, kws in checks:
        has_auto = any(k in auto_text for k in kws)
        for lname, lrec in active_loops.items():
            if loop_key in lname.lower() and has_auto:
                conflicts.append(
                    {
                        "loop": lname,
                        "pid": lrec.get("pid"),
                        "conflict": "dual_running_with_opencode_automation",
                        "recommendation": f"wa.ps1 loop retire {lname} ile eski donguyu emekli et; tek kaynak OpenCode otomasyonu olmali",
                    }
                )
    return {
        "ok": len(conflicts) == 0,
        "active_automations_count": len(active_autos),
        "active_detached_loops": sorted(active_loops.keys()),
        "retired_loops": retired_loops,
        "dead_loops": dead_loops,
        "conflicts": conflicts,
    }
