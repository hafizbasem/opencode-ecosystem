#!/usr/bin/env python3
"""
Fast 0-LLM ADHAM-IZLE probe called by OpenCode's 1-minute code automation.
Passively inspects the existing `wa-join` tab via `browser/adham_dom_sentinel.js` (<10ms DOM read).
NEVER opens a new tab, NEVER clicks if idle, NEVER sends unsolicited messages!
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

BROWSE = r"C:\Users\BasemAska\.local\bin\browse.exe"
SENTINEL_JS = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\browser\adham_dom_sentinel.js")
STATE_FILE = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\adham-offers\sentinel_state.json")


def main() -> int:
    t = subprocess.run([BROWSE, "tabs", "list"], capture_output=True, text=True, timeout=10)
    if t.returncode != 0:
        print(json.dumps({"ok": True, "skip": "browse_unavailable", "wake": False}))
        return 0
    tabs = json.loads(t.stdout).get("tabs", [])
    wa = next((x for x in tabs if x.get("id") == "wa-join" or x.get("group") == "wa-join" or "web.whatsapp.com" in (x.get("url") or "")), None)
    if not wa:
        print(json.dumps({"ok": True, "skip": "wa_tab_missing", "wake": False}))
        return 0

    expr = SENTINEL_JS.read_text(encoding="utf-8")
    ev = subprocess.run([BROWSE, "eval", "--json", json.dumps({"tab": wa["tab"], "expression": expr})], capture_output=True, text=True, timeout=12)
    if ev.returncode != 0:
        print(json.dumps({"ok": True, "skip": "sentinel_eval_error", "wake": False}))
        return 0
    st = json.loads(ev.stdout)
    if not st.get("ok"):
        print(json.dumps({"ok": True, "skip": st.get("state", "wa_not_ready"), "wake": False}))
        return 0

    prev = {}
    if STATE_FILE.exists():
        try:
            prev = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            prev = {}

    fp = f"{st.get('unreadCount', 0)}|{st.get('preview', '')}|{st.get('tailDataId', '')}"
    changed = bool(prev.get("fp")) and fp != prev.get("fp") and not st.get("tailFromMe")
    wake = bool(st.get("needsInspect") or changed)

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({
        "fp": fp,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "st": st,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "ok": True,
        "wake": wake,
        "rowFound": st.get("rowFound", False),
        "alreadyOpen": st.get("alreadyOpen", False),
        "unreadCount": st.get("unreadCount", 0),
        "isTyping": st.get("isTyping", False),
        "preview": (st.get("preview") or "")[:140],
        "tokens": 0,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
