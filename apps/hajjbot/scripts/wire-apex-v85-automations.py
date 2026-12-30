# -*- coding: utf-8 -*-
"""HajjBot v8.5 ZERO-429 BREAKOUT — Wire & Upgrade 36 OpenCode Native Automations via Official `opencode-cli.exe api` (r16-strict-v1)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

CLI = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-cli.exe")
ROOT = r"C:\COMPUTERUSEAGENT\whatsapp-groups"
HJ = ROOT + r"\rust\target\release\hj.exe"


def oc_api(method: str, path: str, body: dict | None = None) -> tuple[int, dict | list | str]:
    cmd = [CLI, "api", method, path]
    if body is not None:
        cmd += ["-d", json.dumps(body, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
    raw = (p.stdout or "").strip()
    try:
        return p.returncode, json.loads(raw)
    except Exception:
        return p.returncode, raw or (p.stderr or "").strip()


def make_shell_code(ps_cmd: str, tag: str, timeout_ms: int = 110000) -> str:
    return (
        'const T0 = Date.now();\n'
        f'const res = await tools.shell({{ command: {json.dumps(ps_cmd)}, timeout: {timeout_ms} }});\n'
        'const out = String((res && res.output) || "").trim();\n'
        'let j = null;\n'
        'try {\n'
        '  const lines = out.split(/\\r?\\n/).map(s => s.trim()).filter(s => s.startsWith("{") && s.endsWith("}"));\n'
        '  if (lines.length > 0) {\n'
        '    j = JSON.parse(lines[lines.length - 1]);\n'
        '  } else {\n'
        '    const i = out.indexOf("{"); const k = out.lastIndexOf("}");\n'
        '    if (i >= 0 && k > i) j = JSON.parse(out.slice(i, k + 1));\n'
        '  }\n'
        '} catch (e) {}\n'
        f'return {{ state: {{ v: "v8.5", tag: {json.dumps(tag)}, at: new Date().toISOString(), ok: !!(j && j.ok !== false), zero_llm: true, ms: Date.now() - T0, data: j ? JSON.stringify(j).slice(0, 700) : out.slice(0, 400) }} }};\n'
    )


def main():
    rc, resp = oc_api("GET", "/api/experimental/automation")
    autos = resp.get("data") if isinstance(resp, dict) else resp
    if rc != 0 or not isinstance(autos, list):
        print("ERR_LIST_AUTOMATIONS:", rc, str(resp)[:300])
        sys.exit(1)

    by_key = {}
    sample_dir = ROOT
    worker_sid = None
    keys = [
        "WA-DOGRULA", "DİZİN-RS", "ARŞİV-RS", "JINA-ARSIV", "WPJSON-RS",
        "SOSYAL-META", "SOSYAL-DERIN", "BANDIT-V8", "DEMİRCİ-BLD",
    ]
    for a in autos:
        nm = str(a.get("name") or "")
        if a.get("directory"):
            sample_dir = a["directory"]
        if "DİZİN-RS" in nm.upper() and a.get("sessionID"):
            worker_sid = a["sessionID"]
        elif not worker_sid and a.get("sessionID"):
            worker_sid = a["sessionID"]
        for k in keys:
            if k in nm.upper():
                by_key[k] = a

    print(f"Found {len(autos)} automations | worker_sid={worker_sid}")
    updated = []
    created = []

    wa_modal_js = Path(ROOT, "browser", "wa_web_modal_validator.js").read_text(encoding="utf-8")
    wpg_git_js = Path(ROOT, "browser", "wpg_git_chrome_resolver.js").read_text(encoding="utf-8")
    omniscout_js = Path(ROOT, "browser", "research_multitab_scout.js").read_text(encoding="utf-8")

    # 1. Create or update P0 K-66 ZERO-429 Authenticated WA-Web Modal Validator (`WA-DOGRULA`, every 4 min!)
    wd = by_key.get("WA-DOGRULA")
    wd_name = "🔬 [T1-CODE] WA-DOGRULA · 0-LLM v8.5 Sıfır-429 LINK Modal Doğrulayıcı (4 dk)"
    wd_trig = {"type": "every", "every": "4 minutes", "tz": "Europe/Istanbul"}
    if wd:
        rc, res = oc_api("PATCH", f"/api/experimental/automation/{wd['id']}", {
            "name": wd_name, "trigger": wd_trig, "status": "active",
            "action": {"type": "code", "code": wa_modal_js},
        })
        print(f"  PATCH WA-DOGRULA    ({wd['id']}): rc={rc}")
        updated.append("WA-DOGRULA")
    else:
        rc, res = oc_api("POST", "/api/experimental/automation", {
            "name": wd_name, "directory": sample_dir, "sessionID": worker_sid,
            "trigger": wd_trig, "status": "active",
            "action": {"type": "code", "code": wa_modal_js},
        })
        aid = (res.get("data") or res).get("id") if isinstance(res, dict) else None
        print(f"  CREATE WA-DOGRULA   : rc={rc} id={aid}")
        if aid:
            created.append("WA-DOGRULA")

    # 2. Push upgraded inline JS & commands for K-67..K-71
    upgrades = [
        (
            "SOSYAL-DERIN",
            "🌐 [T1-CODE] SOSYAL-DERIN · 0-LLM v8.5 6-Dizin /git/ & 4x Sosyal/Bio Çözücü (8 dk)",
            {"type": "every", "every": "8 minutes", "tz": "Europe/Istanbul"},
            wpg_git_js,
        ),
        (
            "SOSYAL-META",
            "📸 [T1-CODE] SOSYAL-META · 0-LLM v8.5 Round-Robin Yandex-LR & BioHub (5 dk)",
            {"type": "every", "every": "5 minutes", "tz": "Europe/Istanbul"},
            omniscout_js,
        ),
        (
            "DİZİN-RS",
            "🦀 [T1-CODE] DİZİN-RS · 0-LLM v8.5 6-TR-Dizin + Jina L2 (10 dk)",
            {"type": "every", "every": "10 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact nextjs-dir --apply --max-jina 5 --max-validate 40', "nextjs-dir-v85"),
        ),
        (
            "BANDIT-V8",
            "📈 [T1-CODE] BANDIT-V8 · 0-LLM v8.5 Round-Robin Mutator + Thompson (20 dk)",
            {"type": "every", "every": "20 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact query-mutate --limit 180 --write-to "{ROOT}\\data\\omniscout_custom_queries.json"; & "{HJ}" --compact hydra-bandit --top-n 15',
                "bandit-mutator-v85",
                90000,
            ),
        ),
    ]
    for key, nm, trig, code in upgrades:
        cur = by_key.get(key)
        if not cur:
            continue
        rc, res = oc_api("PATCH", f"/api/experimental/automation/{cur['id']}", {
            "name": nm, "trigger": trig, "status": "active",
            "action": {"type": "code", "code": code},
        })
        print(f"  PATCH {key:13s} ({cur['id']}): rc={rc}")
        updated.append(key)

    # K-70: Convert duplicate JINA-ARSIV -> WPJSON-RS (WordPress REST API + Reddit TR JSON miner!)
    ja = by_key.get("WPJSON-RS") or by_key.get("JINA-ARSIV")
    if ja:
        rc, res = oc_api("PATCH", f"/api/experimental/automation/{ja['id']}", {
            "name": "📚 [T1-CODE] WPJSON-RS · 0-LLM v8.5 WP-JSON & Reddit-TR & 6-Dizin Jina (20 dk)",
            "trigger": {"type": "every", "every": "20 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": make_shell_code(f'& "{HJ}" --compact jina-archive --apply --max-validate 40', "wpjson-rs-v85")},
        })
        print(f"  PATCH WPJSON-RS     ({ja['id']}): rc={rc}")
        updated.append("WPJSON-RS")

    # K-71: Properly PATCH DEMİRCİ-BLD label to 15-Paket (passing trigger + status!)
    dm = by_key.get("DEMİRCİ-BLD")
    if dm:
        rc, res = oc_api("PATCH", f"/api/experimental/automation/{dm['id']}", {
            "name": "⚒️ [T1-CODE] DEMİRCİ-BLD · 0-LLM v8.5 Blood v0.0.26 15-Paket Formal Forge & Zincir (60 dk)",
            "trigger": dm.get("trigger") or {"type": "every", "every": "60 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
        })
        print(f"  PATCH DEMİRCİ-BLD   ({dm['id']}): rc={rc}")
        updated.append("DEMİRCİ-BLD")

    print(json.dumps({"ok": True, "version": "8.5.0", "updated": updated, "created": created}, ensure_ascii=False))


if __name__ == "__main__":
    main()
