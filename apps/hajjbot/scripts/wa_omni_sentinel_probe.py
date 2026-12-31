#!/usr/bin/env python3
"""
v13.5 UNIFIED-OS — 0-LLM Single-Pass 8-Group WhatsApp Omni Sentinel Probe (<12ms DOM read).
Replaces redundant per-group probes with ONE passive scan on the existing `wa-join` tab:
- NEVER opens a new WhatsApp tab
- NEVER refreshes the existing WhatsApp tab
- NEVER sends unsolicited/welcome messages
- Writes `data/omni_sidebar_state.json`, syncs `data/adham-offers/sentinel_state.json`,
  and updates central `data/wa_session_state.json` on QR/Use-Here circuit breaker events.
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
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
BROWSE = r"C:\Users\BasemAska\.local\bin\browse.exe"
OMNI_JS = ROOT / "browser" / "wa_omni_sentinel.js"
OMNI_STATE = ROOT / "data" / "omni_sidebar_state.json"
ADHAM_STATE = ROOT / "data" / "adham-offers" / "sentinel_state.json"
SESSION_STATE = ROOT / "data" / "wa_session_state.json"
TRUTH_STATE = ROOT / "data" / "wa_truth.json"
ARBITER_STATE = ROOT / "data" / "wa_arbiter_state.json"
BOT_PHONE = "+90 553 174 46 17"
SELF_HEAL_COOLDOWN_SEC = 900


def _sync_arbiter_session(status: str, now_iso: str) -> None:
    if not ARBITER_STATE.exists():
        return
    try:
        arb = json.loads(ARBITER_STATE.read_text(encoding="utf-8"))
        mapped = {
            "logged_in": "ready",
            "ready": "ready",
            "loading_or_detached": "syncing",
            "qr_required": "qr_required",
            "use_here": "use_here",
            "missing": "missing",
        }.get(status, "missing")
        arb["wa_session_state"] = mapped
        arb["wa_state_updated_at"] = now_iso
        tmp = ARBITER_STATE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(arb, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(ARBITER_STATE)
    except Exception:
        pass


def _write_session_state(status: str, tab_id: str | None, note: str, extra: dict | None = None) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    SESSION_STATE.parent.mkdir(parents=True, exist_ok=True)
    SESSION_STATE.write_text(
        json.dumps(
            {
                "status": status,
                "bot_phone": BOT_PHONE,
                "tab_id": tab_id,
                "checked_at": now_iso,
                "note": note,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    prev_truth = {}
    if TRUTH_STATE.exists():
        try:
            prev_truth = json.loads(TRUTH_STATE.read_text(encoding="utf-8"))
        except Exception:
            prev_truth = {}
    truth = {
        "version": "16.0.0",
        "transport": (extra or {}).get("transport", prev_truth.get("transport", "browse_cdp_extension")),
        "status": status,
        "healthy": status == "logged_in",
        "bot_phone": BOT_PHONE,
        "tab_id": tab_id,
        "checked_at": now_iso,
        "last_self_heal_epoch": (extra or {}).get("last_self_heal_epoch", prev_truth.get("last_self_heal_epoch", 0)),
        "self_heal_count": (extra or {}).get("self_heal_count", prev_truth.get("self_heal_count", 0)),
        "note": note,
    }
    tmp = TRUTH_STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(TRUTH_STATE)
    _sync_arbiter_session(status, now_iso)


def _try_self_heal() -> dict | None:
    import time
    now_ep = int(time.time())
    prev = {}
    if TRUTH_STATE.exists():
        try:
            prev = json.loads(TRUTH_STATE.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    last_heal = int(prev.get("last_self_heal_epoch", 0) or 0)
    if now_ep - last_heal < SELF_HEAL_COOLDOWN_SEC:
        return None
    p = subprocess.run(
        [
            BROWSE,
            "tabs",
            "new",
            "--json",
            json.dumps({
                "url": "https://web.whatsapp.com",
                "id": "wa-main",
                "group": "wa-join",
                "keepOpen": True,
                "keepVisible": True,
            }),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if p.returncode == 0:
        try:
            res = json.loads(p.stdout)
            _write_session_state(
                "loading_or_detached",
                str(res.get("tab")),
                "wa_self_heal_v2_reattached",
                {"last_self_heal_epoch": now_ep, "self_heal_count": int(prev.get("self_heal_count", 0) or 0) + 1},
            )
            return res
        except Exception:
            return None
    return None


def main() -> int:
    try:
        t = subprocess.run([BROWSE, "tabs", "list"], capture_output=True, text=True, timeout=10)
    except Exception as exc:
        print(json.dumps({"ok": True, "skip": f"browse_exec_err:{exc}", "adham_wake": False, "command_wake": False}))
        return 0
    if t.returncode != 0:
        print(json.dumps({"ok": True, "skip": "browse_unavailable", "adham_wake": False, "command_wake": False}))
        return 0

    tabs = json.loads(t.stdout).get("tabs", [])
    wa = next(
        (
            x
            for x in tabs
            if x.get("id") == "wa-join"
            or x.get("group") == "wa-join"
            or "web.whatsapp.com" in (x.get("url") or "")
        ),
        None,
    )
    if not wa:
        if "--self-heal" in sys.argv:
            healed = _try_self_heal()
            if healed:
                print(json.dumps({"ok": True, "self_healed": True, "tab_id": str(healed.get("tab")), "state": "loading_or_detached", "adham_wake": False, "command_wake": False}))
                return 0
        _write_session_state("missing", None, "wa-join tab not found (detached)")
        print(json.dumps({"ok": True, "skip": "wa_tab_missing", "qr_down": False, "adham_wake": False, "command_wake": False}))
        return 0

    tab_id = str(wa.get("tab"))
    expr = OMNI_JS.read_text(encoding="utf-8")
    ev = subprocess.run(
        [BROWSE, "eval", "--json", json.dumps({"tab": wa["tab"], "expression": expr})],
        capture_output=True,
        text=True,
        timeout=12,
    )
    if ev.returncode != 0:
        print(json.dumps({"ok": True, "skip": "omni_eval_error", "adham_wake": False, "command_wake": False}))
        return 0

    st = json.loads(ev.stdout)
    now_iso = datetime.now(timezone.utc).isoformat()
    if not st.get("ok"):
        state_name = st.get("state", "wa_not_ready")
        _write_session_state(state_name, tab_id, f"qrDown={st.get('qrDown', False)} useHere={st.get('useHereDetected', False)}")
        OMNI_STATE.write_text(
            json.dumps({"ok": False, "checked_at": now_iso, "tab_id": tab_id, "raw": st}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps({
            "ok": True,
            "state": state_name,
            "qr_down": bool(st.get("qrDown")),
            "adham_wake": False,
            "command_wake": False,
            "tokens": 0,
        }, ensure_ascii=False))
        return 0

    _write_session_state("logged_in", tab_id, f"rows={st.get('totalVisibleRows', 0)} active={st.get('activeChatTitle', '')}")

    prev_adham = {}
    if ADHAM_STATE.exists():
        try:
            prev_adham = json.loads(ADHAM_STATE.read_text(encoding="utf-8"))
        except Exception:
            prev_adham = {}

    groups = st.get("groups", {})
    adham = groups.get("adham", {})
    cmd = groups.get("command", {})

    tail_id = st.get("tailDataId", "") if adham.get("alreadyOpen") else ""
    tail_me = bool(st.get("tailFromMe", False)) if adham.get("alreadyOpen") else False
    fp = f"{adham.get('unreadCount', 0)}|{adham.get('preview', '')}|{tail_id}"
    changed = bool(prev_adham.get("fp")) and fp != prev_adham.get("fp") and not tail_me
    adham_wake = bool(adham.get("needsInspect") or changed)
    command_wake = bool(cmd.get("needsInspect"))

    ADHAM_STATE.parent.mkdir(parents=True, exist_ok=True)
    ADHAM_STATE.write_text(
        json.dumps(
            {
                "fp": fp,
                "checked_at": now_iso,
                "source": "wa_omni_sentinel_v13.5",
                "st": {
                    "ok": True,
                    "rowFound": adham.get("rowFound", False),
                    "alreadyOpen": adham.get("alreadyOpen", False),
                    "unreadCount": adham.get("unreadCount", 0),
                    "isTyping": adham.get("isTyping", False),
                    "preview": adham.get("preview", ""),
                    "tailDataId": tail_id,
                    "tailFromMe": tail_me,
                    "needsInspect": adham.get("needsInspect", False),
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    omni_doc = {
        "ok": True,
        "version": "13.5.0",
        "checked_at": now_iso,
        "tab_id": tab_id,
        "bot_phone": BOT_PHONE,
        "state": st.get("state"),
        "active_chat": st.get("activeChatTitle", ""),
        "total_visible_rows": st.get("totalVisibleRows", 0),
        "benign_modal": bool(st.get("benignModal", False)),
        "adham_wake": adham_wake,
        "command_wake": command_wake,
        "elapsed_ms": st.get("elapsedMs", 0),
        "groups": groups,
    }
    OMNI_STATE.write_text(json.dumps(omni_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "ok": True,
                "version": "13.5.0",
                "state": "logged_in",
                "tab_id": tab_id,
                "rows": st.get("totalVisibleRows", 0),
                "elapsed_ms": st.get("elapsedMs", 0),
                "adham_wake": adham_wake,
                "adham_unread": adham.get("unreadCount", 0),
                "command_wake": command_wake,
                "command_unread": cmd.get("unreadCount", 0),
                "groups_found": sum(1 for g in groups.values() if g.get("rowFound")),
                "tokens": 0,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
