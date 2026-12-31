#!/usr/bin/env python3
"""
ADHAM AI AGENT v4.0 — Wire OpenCode Agent #21 (`ADHAM-VEKIL`), 1-min 0-LLM `ADHAM-IZLE`
and 30-min `ADHAM-WATCHDOG` automations via official `opencode-cli.exe api` (r16 compliant!).
"""
from __future__ import annotations

import json
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
import sys
from pathlib import Path

OC = r"C:\Users\BasemAska\AppData\Local\Programs\ai.opencode.desktop\opencode-cli.exe"
ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
CFG_PATH = ROOT / "config.json"


def oc_api(method: str, path: str, payload: dict | None = None) -> dict:
    cmd = [OC, "api", method, path]
    if payload is not None:
        cmd += ["--data", json.dumps(payload, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(f"opencode api {method} {path} rc={p.returncode}: {p.stdout} {p.stderr}")
    return json.loads(p.stdout)


def find_or_create_adham_session() -> str:
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    existing = (cfg.get("agent_schedules") or {}).get("adham_izle", {}).get("session")
    if existing:
        return existing

    res = oc_api("GET", "/api/session?limit=80")
    sessions = res.get("data") if isinstance(res, dict) else res
    if isinstance(sessions, list):
        for s in sessions:
            if "ADHAM-VEKIL" in (s.get("title") or ""):
                return s["id"]

    created = oc_api("POST", "/api/session", {
        "title": "🤖 [T2] ADHAM-VEKIL · Umre/Hac Teklif & Hafiza Vekili",
        "directory": r"C:\COMPUTERUSEAGENT",
    })
    sid = (created.get("data") or created).get("id")
    if not sid:
        raise RuntimeError(f"failed to create ADHAM-VEKIL session: {created}")
    return sid


def upsert_automation(existing_autos: list[dict], name_marker: str, body: dict) -> dict:
    for a in existing_autos:
        if name_marker in (a.get("name") or ""):
            aid = a["id"]
            patch_body = {k: v for k, v in body.items() if k in ("name", "trigger", "status", "action")}
            res = oc_api("PATCH", f"/api/experimental/automation/{aid}", patch_body)
            return res.get("data") or res
    res = oc_api("POST", "/api/experimental/automation", body)
    return res.get("data") or res


def main() -> int:
    sid = find_or_create_adham_session()
    autos_raw = oc_api("GET", "/api/experimental/automation")
    autos = autos_raw.get("data") if isinstance(autos_raw, dict) else autos_raw
    if not isinstance(autos, list):
        autos = []

    adham_izle_js = (
        'const at = new Date().toISOString();\n'
        'const r = await tools.shell({ command: \'python "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\scripts\\\\adham_sentinel_probe.py"\', timeout: 25000 });\n'
        'const txt = String((r && r.output) || "");\n'
        'let d = {};\n'
        'try { const i = txt.indexOf("{"); const j = txt.lastIndexOf("}"); if (i >= 0 && j > i) d = JSON.parse(txt.slice(i, j + 1)); } catch (e) {}\n'
        'if (!d.wake) { return { state: { v: "v4.0", at, ok: true, idle: true, rowFound: Boolean(d.rowFound), unread: d.unreadCount || 0, skip: d.skip || null } }; }\n'
        'return {\n'
        '  state: { v: "v4.0", at, ok: true, wake: true, unread: d.unreadCount || 0, preview: d.preview || "" },\n'
        '  send: { prompt: `[ADHAM-IZLE] Yeni mesaj/fotograf algilandi (grup: ADHAM AI AGENT - وكيل الذكاء الاصطناعي, unread=${d.unreadCount || 0}). browser/adham_group_bridge.js ile oku, adham_perception_classify ile niyeti belirle (IGNORE_CHITCHAT ise TAM SESSIZ kal!), yeni ilan ise adham_vision_prep + adham_check_duplicate + SearXNG zenginlestirme + adham_ingest_offer + scripts/adham_portal_sync.py calistir ve SIFIR MASKELEME + satir-bosluk-satir %100 Arapca kartla yanitla.` },\n'
        '};\n'
    )

    adham_watchdog_js = (
        'const at = new Date().toISOString();\n'
        'const r = await tools.shell({ command: \'& "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\rust\\\\target\\\\release\\\\hj.exe" --compact adham adham_backup_health --json "{\\\\"run_backup\\\\":true}"\', timeout: 25000 });\n'
        'const txt = String((r && r.output) || "");\n'
        'let d = {};\n'
        'try { const i = txt.indexOf("{"); const j = txt.lastIndexOf("}"); if (i >= 0 && j > i) d = JSON.parse(txt.slice(i, j + 1)); } catch (e) {}\n'
        'return { state: { v: "v4.0", at, ok: Boolean(d.ok), quick_check: d.watchdog && d.watchdog.sqlite_quick_check, offers: d.watchdog && d.watchdog.stats && d.watchdog.stats.offers_total, repo_mb: d.watchdog && d.watchdog.repo_budget && d.watchdog.repo_budget.total_mb } };\n'
    )

    a1 = upsert_automation(autos, "ADHAM-IZLE", {
        "name": "🤖 [T1-CODE] ADHAM-IZLE · 0-LLM v4.0 6-Katmanli WA Algilama (1 dk)",
        "directory": r"C:\COMPUTERUSEAGENT",
        "sessionID": sid,
        "status": "active",
        "trigger": {"type": "every", "every": "1 minutes", "tz": "Europe/Istanbul"},
        "action": {"type": "code", "code": adham_izle_js},
    })
    a2 = upsert_automation(autos, "ADHAM-WATCHDOG", {
        "name": "🛡️ [T1-CODE] ADHAM-WATCHDOG · 0-LLM v4.0 WAL Yedek & 500MB Butce (30 dk)",
        "directory": r"C:\COMPUTERUSEAGENT",
        "sessionID": sid,
        "status": "active",
        "trigger": {"type": "every", "every": "30 minutes", "tz": "Europe/Istanbul"},
        "action": {"type": "code", "code": adham_watchdog_js},
    })

    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    cfg["version"] = "12.0.0"
    sched = cfg.setdefault("agent_schedules", {})
    sched["adham_izle"] = {
        "automation_id": a1["id"],
        "session": sid,
        "interval_minutes": 1,
        "role": "adham_vekil",
        "enabled": True,
        "name": a1.get("name"),
    }
    sched["adham_watchdog"] = {
        "automation_id": a2["id"],
        "session": sid,
        "interval_minutes": 30,
        "role": "adham_watchdog",
        "enabled": True,
        "name": a2.get("name"),
    }
    CFG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "ok": True,
        "adham_session": sid,
        "adham_izle_id": a1["id"],
        "adham_watchdog_id": a2["id"],
        "total_tracked_schedules": len(sched),
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
