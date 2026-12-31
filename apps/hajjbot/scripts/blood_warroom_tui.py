#!/usr/bin/env python3
"""Phase 9: Blood-First Terminal War Room TUI (<8MB RAM, single-shot or --watch)."""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
HJ = ROOT / "rust/target/release/hj.exe"


def _get(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"ok": False, "error": str(e)}


def render_once() -> str:
    h8766 = _get("http://127.0.0.1:8766/health")
    h8767 = _get("http://127.0.0.1:8767/health")
    truth = h8767.get("wa_truth") or {}
    lines = [
        "========================================================================",
        "  🩸⚡ HAJJBOT v16.0.0 BLOOD-FIRST HYPER-OS — LIVE WAR ROOM TUI",
        "========================================================================",
        f"  hajjbotd :8766  : {'UP' if h8766.get('ok') else 'DOWN'} | v{h8766.get('version','?')} | Crates={h8766.get('crates','?')} | MCP={h8766.get('mcp_tools','?')} | Doctor={h8766.get('doctor_invariants','?')}",
        f"  bloodd   :8767  : {'UP' if h8767.get('ok') else 'DOWN'} | Blood={h8767.get('blood_packages','?')} pkgs | WASM={h8767.get('wasm_oracles_count','?')} | BB={h8767.get('blood_browser_version','?')}",
        f"  WA-TRUTH        : status={truth.get('status','?')} | healthy={truth.get('healthy')} | tab={truth.get('tab_id')} | phone={truth.get('bot_phone','+90 553 174 46 17')}",
        "========================================================================",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(render_once())
