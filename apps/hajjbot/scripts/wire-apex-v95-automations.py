# -*- coding: utf-8 -*-
"""HajjBot v9.5 ZERO-POISON · FULL-CHANNEL — Wire OpenCode Native Automations via Official `opencode-cli.exe api` (r16-strict-v1)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

CLI = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-cli.exe")
ROOT = r"C:\COMPUTERUSEAGENT\whatsapp-groups"


def oc_api(method: str, path: str, body: dict | None = None) -> tuple[int, dict | list | str]:
    cmd = [CLI, "api", method, path]
    if body is not None:
        cmd += ["-d", json.dumps(body, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    raw = (p.stdout or "").strip()
    try:
        return p.returncode, json.loads(raw)
    except Exception:
        return p.returncode, raw or (p.stderr or "").strip()


def main():
    rc, resp = oc_api("GET", "/api/experimental/automation")
    autos = resp.get("data") if isinstance(resp, dict) else resp
    if rc != 0 or not isinstance(autos, list):
        print("ERR_LIST_AUTOMATIONS:", rc, str(resp)[:300])
        sys.exit(1)

    by_key = {}
    keys = ["WA-DOGRULA", "TARAYICI-WA", "SOSYAL-META", "DEMİRCİ-BLD"]
    for a in autos:
        nm = str(a.get("name") or "")
        for k in keys:
            if k in nm.upper():
                by_key[k] = a

    print(f"Found {len(autos)} automations")
    wa_modal_js = Path(ROOT, "browser", "wa_web_modal_validator.js").read_text(encoding="utf-8")
    snowball_js = Path(ROOT, "browser", "wa_links_snowball_runner.js").read_text(encoding="utf-8")
    omniscout_js = Path(ROOT, "browser", "research_multitab_scout.js").read_text(encoding="utf-8")

    # 1. WA-DOGRULA v9.5 (K-80 Poison-Pill Immune, strict 22-char, 6m / 4 codes / 4.2s spacing)
    wd = by_key.get("WA-DOGRULA")
    if wd:
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{wd['id']}", {
            "name": "🔬 [T1-CODE] WA-DOGRULA · 0-LLM v9.5 Zehir-Bağışık 22-Kar Modal Doğrulayıcı (6 dk · 4/tur)",
            "trigger": {"type": "every", "every": "6 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": wa_modal_js},
        })
        print(f"  PATCH WA-DOGRULA    ({wd['id']}): rc={rc}")

    # 2. TARAYICI-WA v9.5 (K-80B strict 22-char regex, zero glued timestamps!)
    tw = by_key.get("TARAYICI-WA")
    if tw:
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{tw['id']}", {
            "name": "🧭 [T1-CODE] TARAYICI-WA · 0-LLM v9.5 Kesin 22-Kar Mikro-Eval Kartopu (10 dk)",
            "trigger": {"type": "every", "every": "10 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": snowball_js},
        })
        print(f"  PATCH TARAYICI-WA   ({tw['id']}): rc={rc}")

    # 3. SOSYAL-META v9.5 (K-87 honest research channel reporting with new_codes & retry_queue!)
    sm = by_key.get("SOSYAL-META")
    if sm:
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{sm['id']}", {
            "name": "📸 [T1-CODE] SOSYAL-META · 0-LLM v9.5 Round-Robin Yandex-LR & BioHub (5 dk)",
            "trigger": {"type": "every", "every": "5 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": omniscout_js},
        })
        print(f"  PATCH SOSYAL-META   ({sm['id']}): rc={rc}")

    # 4. DEMİRCİ-BLD v9.5 (15-Paket 47/47 VM)
    dm = by_key.get("DEMİRCİ-BLD")
    if dm:
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{dm['id']}", {
            "name": "⚒️ [T1-CODE] DEMİRCİ-BLD · 0-LLM v9.5 Blood v0.0.26 15-Paket Formal Forge & Zincir (60 dk)",
            "trigger": {"type": "every", "every": "60 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": dm["action"],
        })
        print(f"  PATCH DEMİRCİ-BLD   ({dm['id']}): rc={rc}")

    # Update config.json version -> 9.5.0
    cfg_p = Path(ROOT, "config.json")
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    cfg["version"] = "9.5.0"
    cfg_p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("  CONFIG_UPDATED: version=9.5.0")
    print("WIRE_V95_OK")


if __name__ == "__main__":
    main()
