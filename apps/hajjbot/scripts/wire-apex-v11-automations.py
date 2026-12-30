# -*- coding: utf-8 -*-
"""HajjBot v11.5 PHOENIX · HYPER-RUST 1.101 x BLOOD 0.0.26 — Wire OpenCode Automations via Official `opencode-cli.exe api` (r16-strict-v1)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

CLI = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-cli.exe")
ROOT = r"C:\COMPUTERUSEAGENT\whatsapp-groups"
HJ_EXE = r"C:\COMPUTERUSEAGENT\whatsapp-groups\rust\target\release\hj.exe"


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
    keys = [
        "SOSYAL-DERIN",
        "WA-DOGRULA",
        "ENVANTER",
        "HİCAZ",
        "KAŞİF",
        "TURBO",
        "SEARX-RS",
        "DİZİN-RS",
        "YOUTUBE-RS",
        "TELEGRAM-RS",
        "BIO-HOPPER",
        "BANDIT-V10",
        "DEMİRCİ-BLD",
        "TAZE-NABIZ",
    ]
    for a in autos:
        nm = str(a.get("name") or "")
        for k in keys:
            if k in nm.upper() or k in nm:
                by_key[k] = a

    print(f"Found {len(autos)} automations")
    wpg_js = Path(ROOT, "browser", "wpg_git_chrome_resolver.js").read_text(encoding="utf-8")
    wa_val_js = Path(ROOT, "browser", "wa_web_modal_validator.js").read_text(encoding="utf-8")

    # 1. SOSYAL-DERIN v11 (Freshness-First + 7d TTL + 4 fresh SERPs when WPG queue empty)
    if sd := by_key.get("SOSYAL-DERIN"):
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{sd['id']}", {
            "name": "🌐 [T1-CODE] SOSYAL-DERIN · 0-LLM v11 Freshness-First /git/ & telegra.ph/SERP (6 dk)",
            "trigger": {"type": "every", "every": "6 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": wpg_js},
        })
        print(f"  PATCH SOSYAL-DERIN  ({sd['id']}): rc={rc}")

    # 2. WA-DOGRULA v11 (Modal Desc + Open-Chat Fast-Lane + Neural Rescue)
    if wv := by_key.get("WA-DOGRULA"):
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{wv['id']}", {
            "name": "🔬 [T1-CODE] WA-DOGRULA · 0-LLM v11 Açık-Sohbet Fast-Lane & Modal Desc (6 dk · 4/tur)",
            "trigger": {"type": "every", "every": "6 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": wa_val_js},
        })
        print(f"  PATCH WA-DOGRULA    ({wv['id']}): rc={rc}")

    # 3. ENVANTER v11 (Rust WAL Trigger + <5ms Zero-Drift CSV Sync + zero_llm --execute)
    if ev := by_key.get("ENVANTER"):
        envanter_js = (
            'const at = new Date().toISOString();\n'
            'const r = await tools.shell({ command: \'& "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\rust\\\\target\\\\release\\\\hj.exe" --compact zero-drift-sync\', timeout: 20000 });\n'
            'const txt = String((r && r.output) || "");\n'
            'return { state: { v: "v11.5", at, ok: txt.includes(\'"ok":true\'), zero_llm: true, output: txt.slice(0, 260) } };\n'
        )
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{ev['id']}", {
            "name": "📋 [T1-CODE] ENVANTER · 0-LLM v11.5 WAL Zero-Drift Rust CSV (<5ms, 20 dk)",
            "trigger": {"type": "every", "every": "20 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": envanter_js},
        })
        print(f"  PATCH ENVANTER      ({ev['id']}): rc={rc}")

    # 4. TURBO v11 (K-105 Real Context Governor: Episodic Memory + Auto-Compact Idle Workers, KOMUTAN Protected!)
    if tb := by_key.get("TURBO"):
        turbo_js = (
            'const at = new Date().toISOString();\n'
            'const r = await tools.shell({ command: \'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\scripts\\\\wa.ps1" token-economy --auto-compact --max-per-run 3\', timeout: 60000 });\n'
            'const txt = String((r && r.output) || "");\n'
            'return { state: { v: "v11.5", at, ok: txt.includes(\'"ok": true\') || txt.includes(\'"ok":true\'), zero_llm: true, output: txt.slice(0, 300) } };\n'
        )
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{tb['id']}", {
            "name": "🏎️ [T1-CODE] TURBO · 0-LLM v11.5 Context Governor Oto-Compact (KOMUTAN Korumalı, 30 dk)",
            "trigger": {"type": "every", "every": "30 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": turbo_js},
        })
        print(f"  PATCH TURBO         ({tb['id']}): rc={rc}")

    # 5. HİCAZ v11 (Strict Islamic/Umre/Hac/İlahiyat/İLİTAM/Hatim Niche Lock + 2026 Fresh + Zero-429-Bypass!)
    if hc := by_key.get("HİCAZ"):
        hicaz_js = (
            'const at = new Date().toISOString();\n'
            'const f = await tools.shell({ command: \'C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\rust\\\\target\\\\release\\\\hj.exe --compact funnel\', timeout: 15000 });\n'
            'const ft = String((f && f.output) || "");\n'
            'const m = ft.match(/"eligible_tr"\\s*:\\s*(\\d+)/);\n'
            'const elig = m ? Number(m[1]) : 0;\n'
            'let highRoiRetry = 0;\n'
            'try {\n'
            '  const rq = await tools.read({ path: "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\data\\\\transient_retry_queue.json" });\n'
            '  const arr = JSON.parse((rq && rq.content) || "[]");\n'
            '  if (Array.isArray(arr)) highRoiRetry = arr.filter(x => x && !/bio-hopper|transient-retry/i.test(String(x.source || ""))).length;\n'
            '} catch (e) {}\n'
            'if (elig >= 3 || highRoiRetry >= 15) return { state: { v: "v11.5", role: "hicaz", at, skip: "queue_healthy", eligible_tr: elig, high_roi_retry: highRoiRetry } };\n'
            'return {\n'
            '  state: { v: "v11.5", role: "hicaz", at, wake: true, eligible_tr: elig, high_roi_retry: highRoiRetry },\n'
            '  prompt: "HİCAZ v11.5 GÖREVİ: eligible_tr=" + elig + " düşük! YALNIZCA 2026 TAZE ve SOHBETE AÇIK Türkçe İslami/Umre/Hac/Hatim/Cüz/DHBT/İlahiyat/İLİTAM/İHO/Cami/Vakıf WhatsApp gruplarını ara (`telegra.ph`, `notion.site`, `forms.gle`, YouTube topluluk). Genel üniversite/finans/sağlık/spor/coderspace/10.sınıf/yabancı siteler KESİN YASAK! K-95 KURALI: chat.whatsapp.com adresine doğrudan Python/curl HTTP isteği ASLA atma; tüm linkleri YALNIZCA `hj.exe --compact ingest-smart --source hicaz-v11 --apply --text ...` üzerinden geçir."\n'
            '};\n'
        )
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{hc['id']}", {
            "name": "🕌 [T2] HİCAZ · v11.5 Niş Kilitli & 2026 Taze Açık-Sohbet TR Keşif (30 dk)",
            "trigger": {"type": "every", "every": "30 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": hicaz_js},
        })
        print(f"  PATCH HİCAZ         ({hc['id']}): rc={rc}")

    # 6. TAZE-NABIZ v11.5 (NEW 0-LLM Automation: YouTube Community Tab + telegra.ph/notion/forms.gle!)
    taze_js = (
        'const at = new Date().toISOString();\n'
        'const r = await tools.shell({ command: \'& "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\rust\\\\target\\\\release\\\\hj.exe" --compact fresh-pulse --max-channels 8 --max-queries 4 --apply\', timeout: 60000 });\n'
        'const txt = String((r && r.output) || "");\n'
        'let parsed = {};\n'
        'try { const i = txt.indexOf("{"); const j = txt.lastIndexOf("}"); if (i >= 0 && j > i) parsed = JSON.parse(txt.slice(i, j + 1)); } catch (e) {}\n'
        'return { state: { v: "v11.5", at, ok: Boolean(parsed.ok), yt_channels: parsed.yt_channels_scanned || 0, yt_posts: parsed.yt_posts_found || 0, redirects: parsed.yt_redirects_unwrapped || 0, curation_pages: parsed.curation_pages_fetched || 0, raw_codes: parsed.raw_codes_extracted || 0, accepted_tr: (parsed.smart_ingest && parsed.smart_ingest.accepted_tr) || 0, ms: parsed.elapsed_ms || 0 } };\n'
    )
    if tn := by_key.get("TAZE-NABIZ"):
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{tn['id']}", {
            "name": "🔥 [T1-CODE] TAZE-NABIZ · 0-LLM v11.5 YT Community Tab & telegra.ph/Notion (15 dk)",
            "trigger": {"type": "every", "every": "15 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": taze_js},
        })
        print(f"  PATCH TAZE-NABIZ    ({tn['id']}): rc={rc}")
    else:
        rc, created = oc_api("POST", "/api/experimental/automation", {
            "name": "🔥 [T1-CODE] TAZE-NABIZ · 0-LLM v11.5 YT Community Tab & telegra.ph/Notion (15 dk)",
            "directory": r"C:\COMPUTERUSEAGENT",
            "sessionID": "ses_d63f60c93ffeyNUbYrt1yDdyTc",
            "trigger": {"type": "every", "every": "15 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": taze_js},
        })
        print(f"  CREATE TAZE-NABIZ   : rc={rc} resp={str(created)[:120]}")

    # 7. Update labels for upgraded Rust/Blood engines to v11.5
    label_updates = [
        ("SEARX-RS", "🔎 [T1-CODE] SEARX-RS · 0-LLM v11.5 4x-Paralel (<12s) TR Meta-Arama (5 dk)"),
        ("DİZİN-RS", "🦀 [T1-CODE] DİZİN-RS · 0-LLM v11.5 Domain-Guardian & 7g TTL (10 dk)"),
        ("YOUTUBE-RS", "📺 [T1-CODE] YOUTUBE-RS · 0-LLM v11.5 %100 Tazelik 64-Sorgu & 33+ Kanal (8 dk)"),
        ("TELEGRAM-RS", "✈️ [T1-CODE] TELEGRAM-RS · 0-LLM v11.5 Bio + ?before= Derin Arşiv (12 dk)"),
        ("BIO-HOPPER", "🕸️ [T1-CODE] BIO-HOPPER · 0-LLM v11.5 AÖF-İlahiyat Kalkanı & Jina-L2 (4 dk)"),
        ("BANDIT-V10", "📈 [T1-CODE] BANDIT-V11 · 0-LLM v11.5 Tazelik Mutator & Thompson (20 dk)"),
        ("DEMİRCİ-BLD", "⚒️ [T1-CODE] DEMİRCİ-BLD · 0-LLM v11.5 Blood v0.0.26 22-Paket (66 VM + Fuzz, 60 dk)"),
    ]
    for key, new_name in label_updates:
        a = by_key.get(key)
        if a:
            rc, _ = oc_api("PATCH", f"/api/experimental/automation/{a['id']}", {
                "name": new_name,
                "trigger": a["trigger"],
                "status": "active",
                "action": a["action"],
            })
            print(f"  PATCH {key:13} ({a['id']}): rc={rc}")

    # 8. Update config.json version -> 11.5.0
    cfg_p = Path(ROOT, "config.json")
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    cfg["version"] = "11.5.0"
    cfg_p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("  CONFIG_UPDATED: version=11.5.0")
    print("WIRE_V115_OK")


if __name__ == "__main__":
    main()
