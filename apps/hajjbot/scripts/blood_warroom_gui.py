#!/usr/bin/env python3
"""Phase 9: Ultra-Light Native Windows War Room HUD (<18MB RAM, zero Electron/Chrome!)."""
from __future__ import annotations

import json
import sys
import tkinter as tk
import urllib.request


def fetch(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"ok": False, "error": str(e)}


def main() -> int:
    if "--headless-check" in sys.argv:
        h1 = fetch("http://127.0.0.1:8766/health")
        h2 = fetch("http://127.0.0.1:8767/health")
        print(json.dumps({"ok": bool(h1.get("ok") and h2.get("ok")), "hud": "blood-warroom-gui-v16", "hajjbotd": h1.get("version"), "bloodd": h2.get("version")}))
        return 0
    root = tk.Tk()
    root.title("🩸⚡ HajjBot v16.0 BLOOD-FIRST HYPER-OS War Room")
    root.configure(bg="#090d16")
    root.geometry("680x360")
    lbl = tk.Label(root, text="Loading...", fg="#22d3ee", bg="#090d16", font=("Consolas", 11), justify="left", anchor="nw")
    lbl.pack(fill="both", expand=True, padx=16, pady=16)

    def refresh():
        h1 = fetch("http://127.0.0.1:8766/health")
        h2 = fetch("http://127.0.0.1:8767/health")
        tr = h2.get("wa_truth") or {}
        txt = (
            f"🩸⚡ HAJJBOT v16.0.0 BLOOD-FIRST HYPER-OS\n\n"
            f"• hajjbotd :8766 : {'UP' if h1.get('ok') else 'DOWN'} | {h1.get('crates')} Crates | {h1.get('mcp_tools')} MCP | Doctor-{h1.get('doctor_invariants')}\n"
            f"• bloodd   :8767 : {'UP' if h2.get('ok') else 'DOWN'} | {h2.get('blood_packages')} Blood Pkgs | {h2.get('wasm_oracles_count')} WASM | Blood-Browser {h2.get('blood_browser_version')}\n"
            f"• WA-TRUTH       : {tr.get('status')} (healthy={tr.get('healthy')}) | Tab {tr.get('tab_id')} | {tr.get('bot_phone')}\n"
        )
        lbl.config(text=txt)
        root.after(4000, refresh)

    refresh()
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
