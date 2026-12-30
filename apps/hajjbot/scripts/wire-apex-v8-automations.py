# -*- coding: utf-8 -*-
"""HajjBot v8.0 APEX-OMNI-15X — Wire & Upgrade 35+ OpenCode Native Automations via Official `opencode-cli.exe api` (r16-strict-v1)."""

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
    # Solves K-61: parses LAST valid JSON line even when two commands are chained with ';'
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
        f'return {{ state: {{ v: "v8", tag: {json.dumps(tag)}, at: new Date().toISOString(), ok: !!(j && j.ok !== false), zero_llm: true, ms: Date.now() - T0, data: j ? JSON.stringify(j).slice(0, 700) : out.slice(0, 400) }} }};\n'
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
    keys = [
        "DİZİN-RS", "ARŞİV-RS", "SOSYAL-META", "TARAYICI-WA", "HYDRA-KOORD",
        "KATILIM", "SEARX-RS", "YOUTUBE-RS", "TELEGRAM-RS", "BIO-HOPPER",
        "BANDIT-V7", "BANDIT-V8", "SITEMAP-RS", "JINA-ARSIV", "SOSYAL-DERIN",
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
        if "KATILIM" in nm.upper():
            katilim_id = a.get("id")

    print(f"Found {len(autos)} existing automations | KATILIM={katilim_id} | worker_sid={worker_sid}")
    updated = []
    created = []

    wa_snowball_js = Path(ROOT, "browser", "wa_links_snowball_runner.js").read_text(encoding="utf-8")
    wpg_git_js = Path(ROOT, "browser", "wpg_git_chrome_resolver.js").read_text(encoding="utf-8")
    omniscout_js = Path(ROOT, "browser", "research_multitab_scout.js").read_text(encoding="utf-8")

    # 1. Upgrade existing automations to v8.0 APEX-OMNI-15X (fixing K-56..K-61!)
    upgrades = [
        (
            "YOUTUBE-RS",
            "📺 [T1-CODE] YOUTUBE-RS · 0-LLM v8 3-Katman (Yorum+Kanal Kartopu) (8 dk)",
            {"type": "every", "every": "8 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact youtube-deep --apply --max-queries 6 --max-videos 42 --max-comment-videos 10 --max-validate 80',
                "youtube-deep-v8",
                120000,
            ),
        ),
        (
            "DİZİN-RS",
            "🦀 [T1-CODE] DİZİN-RS · 0-LLM v8 Next.js /kategori/din + Jina L2 (10 dk)",
            {"type": "every", "every": "10 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact nextjs-dir --apply --max-jina 5 --max-validate 60',
                "nextjs-dir-v8",
                110000,
            ),
        ),
        (
            "BIO-HOPPER",
            "🕸️ [T1-CODE] BIO-HOPPER · 0-LLM v8 TR-Filtreli 2-Atlamalı Kazıyıcı (4 dk)",
            {"type": "every", "every": "4 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact bio-hop --apply --max-hop1 24 --max-hop2 12 --max-validate 60',
                "bio-hop-v8",
                110000,
            ),
        ),
        (
            "ARŞİV-RS",
            "🏛️ [T1-CODE] ARŞİV-RS · 0-LLM v8 Retry-Drain + CDX/CC 2026 (20 dk)",
            {"type": "every", "every": "20 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact retry-drain --apply; & "{HJ}" --compact jina-archive --apply --max-validate 60',
                "arsiv-2026-v8",
                110000,
            ),
        ),
        (
            "SEARX-RS",
            "🔎 [T1-CODE] SEARX-RS · 0-LLM v8 6-Motor TR-Skorlu Meta-Arama (5 dk)",
            {"type": "every", "every": "5 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact searx-mine --apply --max-queries 5 --max-validate 60',
                "searx-mine-v8",
                110000,
            ),
        ),
        (
            "TELEGRAM-RS",
            "✈️ [T1-CODE] TELEGRAM-RS · 0-LLM v8 Oto-Budamalı TR Kanal Kartopu (12 dk)",
            {"type": "every", "every": "12 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact telegram-mine --apply --batch-size 24 --max-validate 60',
                "telegram-mine-v8",
                110000,
            ),
        ),
        (
            "TARAYICI-WA",
            "🧭 [T1-CODE] TARAYICI-WA · 0-LLM v8 5x Retry WA-Links Kartopu (12 dk)",
            {"type": "every", "every": "12 minutes", "tz": "Europe/Istanbul"},
            wa_snowball_js,
        ),
        (
            "SOSYAL-META",
            "📸 [T1-CODE] SOSYAL-META · 0-LLM v8 Agirlikli Mutator + TR-Filtre BioFeed (5 dk)",
            {"type": "every", "every": "5 minutes", "tz": "Europe/Istanbul"},
            omniscout_js,
        ),
    ]

    for key, new_name, new_trig, new_code in upgrades:
        cur = by_key.get(key)
        if not cur:
            print(f"  SKIP_MISSING {key}")
            continue
        patch = {
            "name": new_name,
            "trigger": new_trig,
            "status": "active",
            "action": {"type": "code", "code": new_code},
        }
        rc, res = oc_api("PATCH", f"/api/experimental/automation/{cur['id']}", patch)
        ok_flag = isinstance(res, dict) and bool(res.get("id") or (res.get("data") or {}).get("id"))
        print(f"  PATCH {key:13s} ({cur['id']}): rc={rc} ok={ok_flag}")
        updated.append(key)

    # Upgrade BANDIT-V7 -> BANDIT-V8 (Weighted Query Mutator + Hydra Bandit + last-line JSON fix!)
    bandit_cur = by_key.get("BANDIT-V8") or by_key.get("BANDIT-V7")
    if bandit_cur:
        b_code = make_shell_code(
            f'& "{HJ}" --compact query-mutate --limit 180 --write-to "{ROOT}\\data\\omniscout_custom_queries.json"; & "{HJ}" --compact hydra-bandit --top-n 15',
            "bandit-mutator-v8",
            90000,
        )
        rc, res = oc_api(
            "PATCH",
            f"/api/experimental/automation/{bandit_cur['id']}",
            {
                "name": "📈 [T1-CODE] BANDIT-V8 · 0-LLM v8 Agirlikli Mutator + Thompson (20 dk)",
                "trigger": {"type": "every", "every": "20 minutes", "tz": "Europe/Istanbul"},
                "status": "active",
                "action": {"type": "code", "code": b_code},
            },
        )
        print(f"  PATCH BANDIT-V8     ({bandit_cur['id']}): rc={rc}")
        updated.append("BANDIT-V8")

    # 2. Create 3 NEW 0-LLM v8 APEX-OMNI Automations (idempotent!)
    new_autos = [
        (
            "SITEMAP-RS",
            "🗺️ [T1-CODE] SITEMAP-RS · 0-LLM v8 Sefernur & 16 TR İslami Sitemap/RSS (12 dk)",
            {"type": "every", "every": "12 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact sitemap-rss --apply --max-feeds 12 --max-articles 14 --max-validate 60',
                "sitemap-rss-v8",
                110000,
            ),
        ),
        (
            "JINA-ARSIV",
            "📚 [T1-CODE] JINA-ARSIV · 0-LLM v8 Wayback CDX & CommonCrawl 2026 (25 dk)",
            {"type": "every", "every": "25 minutes", "tz": "Europe/Istanbul"},
            make_shell_code(
                f'& "{HJ}" --compact jina-archive --apply --max-validate 60',
                "jina-archive-v8",
                110000,
            ),
        ),
        (
            "SOSYAL-DERIN",
            "🌐 [T1-CODE] SOSYAL-DERIN · 0-LLM v8 Next.js /git/ & Facebook/Forum Çözücü (8 dk)",
            {"type": "every", "every": "8 minutes", "tz": "Europe/Istanbul"},
            wpg_git_js,
        ),
    ]

    for key, name, trig, code in new_autos:
        cur = by_key.get(key)
        if cur:
            rc, res = oc_api(
                "PATCH",
                f"/api/experimental/automation/{cur['id']}",
                {"name": name, "trigger": trig, "status": "active", "action": {"type": "code", "code": code}},
            )
            print(f"  UPDATE_EXISTING {key:13s}: rc={rc}")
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
            print(f"  CREATE {key:13s}: rc={rc} id={aid}")
            if aid:
                created.append(key)

    print(json.dumps({"ok": True, "version": "8.0.0", "updated": updated, "created": created}, ensure_ascii=False))


if __name__ == "__main__":
    main()
