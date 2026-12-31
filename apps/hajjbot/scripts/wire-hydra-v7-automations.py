# -*- coding: utf-8 -*-
"""HajjBot v7.0 HYDRA-10X — Wire & Upgrade 30 OpenCode Native Automations via Official `opencode-cli.exe api` (r16-strict-v1)."""

from __future__ import annotations

import json
import os
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
import sys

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


def make_shell_code(ps_cmd: str, tag: str) -> str:
    return (
        'const T0 = Date.now();\n'
        f'const res = await tools.shell({{ command: {json.dumps(ps_cmd)}, timeout: 90000 }});\n'
        'const out = String((res && res.output) || "").trim();\n'
        'let j = null; try { const i = out.indexOf("{"); const k = out.lastIndexOf("}"); if (i >= 0 && k > i) j = JSON.parse(out.slice(i, k + 1)); } catch (e) {}\n'
        f'return {{ state: {{ v: "v7", tag: {json.dumps(tag)}, at: new Date().toISOString(), ok: !!(j && j.ok !== false), zero_llm: true, ms: Date.now() - T0, data: j ? JSON.stringify(j).slice(0, 600) : out.slice(0, 400) }} }};\n'
    )


def main():
    rc, resp = oc_api("GET", "/api/experimental/automation")
    autos = resp.get("data") if isinstance(resp, dict) else resp
    if rc != 0 or not isinstance(autos, list):
        print("ERR_LIST_AUTOMATIONS:", rc, str(resp)[:300])
        sys.exit(1)

    by_key = {}
    katilim_id = None
    sample_dir = ROOT
    worker_sid = None
    for a in autos:
        nm = str(a.get("name") or "")
        if a.get("directory"):
            sample_dir = a["directory"]
        if "DİZİN-RS" in nm.upper() and a.get("sessionID"):
            worker_sid = a["sessionID"]
        elif not worker_sid and a.get("sessionID"):
            worker_sid = a["sessionID"]
        for k in ["DİZİN-RS", "ARŞİV-RS", "SOSYAL-META", "TARAYICI-WA", "TR-KAYNAK", "HYDRA-KOORD", "KATILIM", "SEARX-RS", "YOUTUBE-RS", "TELEGRAM-RS", "BIO-HOPPER", "BANDIT-V7"]:
            if k in nm.upper():
                by_key[k] = a
        if "KATILIM" in nm.upper():
            katilim_id = a.get("id")

    print(f"Found {len(autos)} existing automations | KATILIM={katilim_id} | dir={sample_dir}")
    updated = []
    created = []

    # 1. Upgrade existing automations to HYDRA-10X v7.0
    upgrades = [
        (
            "DİZİN-RS",
            "🦀 [T1-CODE] DİZİN-RS · 0-LLM v7 BoringSSL TR Dizin Spider (10 dk)",
            {"type": "every", "every": "10 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact spider --apply --max-seeds 10 --max-follow 18 --max-validate 60', "dizin-spider-v7"),
        ),
        (
            "ARŞİV-RS",
            "🕸️ [T1-CODE] ARŞİV-RS · 0-LLM v7 Arşiv + Retry-Drain (20 dk)",
            {"type": "every", "every": "20 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact retry-drain --apply; & "{HJ}" --compact archive-mine --apply --max-validate 60', "arsiv-retry-v7"),
        ),
        (
            "SOSYAL-META",
            "📸 [T1-CODE] SOSYAL-META · 0-LLM v7 1515-Sorgu Tazelik + BioFeed (5 dk)",
            {"type": "every", "every": "5 minutes", "tz": "Europe/Istanbul"},
            None,  # Keep existing code action pointing to research_multitab_scout.js!
        ),
    ]

    for key, new_name, new_trig, new_code in upgrades:
        cur = by_key.get(key)
        if not cur:
            continue
        patch = {"name": new_name, "trigger": new_trig, "status": "active"}
        if new_code is not None:
            patch["action"] = {"type": "code", "code": new_code}
        rc, res = oc_api("PATCH", f"/api/experimental/automation/{cur['id']}", patch)
        print(f"  PATCH {key:12s} ({cur['id']}): rc={rc} ok={isinstance(res, dict) and bool(res.get('id'))}")
        updated.append(key)

    # Transform TR-KAYNAK (or HYDRA-KOORD) into 0-LLM Event-Wake + Retry-Drain Coordinator!
    hk_existing = by_key.get("HYDRA-KOORD") or by_key.get("TR-KAYNAK")
    rd_cmd = f'& "{HJ}" --compact retry-drain --apply'
    zl_cmd = f'& "{HJ}" --compact zero-llm join'
    katilim_wake_code = (
        'const T0 = Date.now();\n'
        f'const rd = await tools.shell({{ command: {json.dumps(rd_cmd)}, timeout: 45000 }});\n'
        f'const stRaw = await tools.shell({{ command: {json.dumps(zl_cmd)}, timeout: 15000 }});\n'
        'const stTxt = String((stRaw && stRaw.output) || "");\n'
        'let z = {}; try { const i = stTxt.indexOf("{"); const k = stTxt.lastIndexOf("}"); if (i >= 0 && k > i) z = JSON.parse(stTxt.slice(i, k + 1)); } catch (e) {}\n'
        'let woke = false;\n'
        f'const kId = {json.dumps(katilim_id or "")};\n'
        'if (kId && z.needs_llm === true && !z.skip_reason) {\n'
        '  try { await tools.shell({ command: "& \\"$env:LOCALAPPDATA\\Programs\\ai.opencode.desktop\\opencode-cli.exe\\" api POST /api/experimental/automation/" + kId + "/run", timeout: 20000 }); woke = true; } catch (e) {}\n'
        '}\n'
        'return { state: { v: "v7", tag: "hydra-koord-event-wake", at: new Date().toISOString(), ok: true, zero_llm: true, woke_katilim: woke, needs_join: !!z.needs_llm, ms: Date.now() - T0 } };\n'
    )
    if hk_existing:
        rc, res = oc_api(
            "PATCH",
            f"/api/experimental/automation/{hk_existing['id']}",
            {
                "name": "🚀 [T1-CODE] HYDRA-KOORD · 0-LLM v7 Retry-Drain & Anlık KATILIM Uyanış (4 dk)",
                "trigger": {"type": "every", "every": "4 minutes", "tz": "Europe/Istanbul"},
                "status": "active",
                "action": {"type": "code", "code": katilim_wake_code},
            },
        )
        print(f"  PATCH HYDRA-KOORD ({hk_existing['id']}): rc={rc}")
        updated.append("HYDRA-KOORD")

    # Tune KATILIM trigger from 5 min -> 3 min (0-LLM Code-Gate respects Blood 195s+jitter, eliminates 2-5 min slack!)
    if katilim_id:
        rc, res = oc_api(
            "PATCH",
            f"/api/experimental/automation/{katilim_id}",
            {
                "name": "🤝 [T2] KATILIM · v7 15-Kat TR Akıllı Join (3 dk, Blood Pace FSM)",
                "trigger": {"type": "every", "every": "3 minutes", "tz": "Europe/Istanbul"},
                "status": "active",
            },
        )
        print(f"  PATCH KATILIM ({katilim_id}): rc={rc}")
        updated.append("KATILIM")

    # 2. Create 5 NEW 0-LLM HYDRA-10X Automations (idempotent by name key!)
    new_autos = [
        (
            "SEARX-RS",
            "🔎 [T1-CODE] SEARX-RS · 0-LLM v7 0-CAPTCHA 15-Kat Meta-Arama (6 dk)",
            {"type": "every", "every": "6 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact searx-mine --apply --max-queries 4 --max-validate 60', "searx-mine-v7"),
        ),
        (
            "YOUTUBE-RS",
            "📺 [T1-CODE] YOUTUBE-RS · 0-LLM v7 Innertube TR Madenci (10 dk)",
            {"type": "every", "every": "10 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact youtube-mine --apply --max-queries 4 --max-videos 24 --max-validate 60', "youtube-mine-v7"),
        ),
        (
            "TELEGRAM-RS",
            "✈️ [T1-CODE] TELEGRAM-RS · 0-LLM v7 100+ TR Kanal Kartopu (12 dk)",
            {"type": "every", "every": "12 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact telegram-mine --apply --batch-size 24 --max-validate 60', "telegram-mine-v7"),
        ),
        (
            "BIO-HOPPER",
            "🕸️ [T1-CODE] BIO-HOPPER · 0-LLM v7 2-Atlamalı Linktree/Forum Kazıyıcı (6 dk)",
            {"type": "every", "every": "6 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact bio-hop --apply --max-hop1 16 --max-hop2 12 --max-validate 60', "bio-hop-v7"),
        ),
        (
            "BANDIT-V7",
            "📈 [T1-CODE] BANDIT-V7 · 0-LLM v7 Thompson 10x + 15x81 Sorgu Yenile (30 dk)",
            {"type": "every", "every": "30 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(f'& "{HJ}" --compact query-gen --limit 180 --write-to "{ROOT}\\data\\omniscout_custom_queries.json"; & "{HJ}" --compact hydra-bandit --top-n 15', "bandit-qgen-v7"),
        ),
    ]

    for key, name, trig, code in new_autos:
        cur = by_key.get(key)
        if cur:
            rc, res = oc_api("PATCH", f"/api/experimental/automation/{cur['id']}", {"name": name, "trigger": trig, "status": "active", "action": {"type": "code", "code": code}})
            print(f"  UPDATE_EXISTING {key:12s}: rc={rc}")
            updated.append(key)
        else:
            payload = {
                "name": name,
                "directory": sample_dir,
                "sessionID": worker_sid,
                "trigger": trig,
                "status": "active",
                "action": {"type": "code", "code": code},
            }
            rc, res = oc_api("POST", "/api/experimental/automation", payload)
            aid = (res.get("data") or res).get("id") if isinstance(res, dict) else None
            print(f"  CREATE {key:12s}: rc={rc} id={aid}")
            if aid:
                created.append(key)

    print(json.dumps({"ok": True, "updated": updated, "created": created}, ensure_ascii=False))


if __name__ == "__main__":
    main()
