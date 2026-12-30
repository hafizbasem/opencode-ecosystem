# -*- coding: utf-8 -*-
"""HajjBot v10.0 SUPPLY-EXPLOSION · OPEN-CHAT · ZERO-429-BYPASS — Wire OpenCode Native Automations via Official `opencode-cli.exe api` (r16-strict-v1)."""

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
        "ENVANTER",
        "HİCAZ",
        "KAŞİF",
        "DİZİN-RS",
        "YOUTUBE-RS",
        "TELEGRAM-RS",
        "BIO-HOPPER",
        "BANDIT-V8",
        "DEMİRCİ-BLD",
    ]
    for a in autos:
        nm = str(a.get("name") or "")
        for k in keys:
            if k in nm.upper() or k in nm:
                by_key[k] = a

    print(f"Found {len(autos)} automations")
    wpg_js = Path(ROOT, "browser", "wpg_git_chrome_resolver.js").read_text(encoding="utf-8")

    # 1. SOSYAL-DERIN v10 (K-92 Tier-0 Islamic /git/ 6/tur + Open-Chat SERP)
    sd = by_key.get("SOSYAL-DERIN")
    if sd:
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{sd['id']}", {
            "name": "🌐 [T1-CODE] SOSYAL-DERIN · 0-LLM v10 Tier-0 İslami /git/ (6/tur) & Açık-Sohbet SERP (6 dk)",
            "trigger": {"type": "every", "every": "6 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": wpg_js},
        })
        print(f"  PATCH SOSYAL-DERIN  ({sd['id']}): rc={rc}")

    # 2. ENVANTER v10 (K-97 FIX: bypass stale in-memory Python MCP -> direct wa.ps1 subprocess so CSV drift ALWAYS == 0!)
    ev = by_key.get("ENVANTER")
    if ev:
        envanter_js = (
            'const at = new Date().toISOString();\n'
            'const r = await tools.shell({ command: \'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\scripts\\\\wa.ps1" zero-llm liste --execute\', timeout: 30000 });\n'
            'const txt = String((r && r.output) || "");\n'
            'return { state: { v: "v10.0", at, ok: txt.includes(\'"ok": true\') || txt.includes(\'"ok":true\'), zero_llm: true, output: txt.slice(0, 260) } };\n'
        )
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{ev['id']}", {
            "name": "📋 [T1-CODE] ENVANTER · Sıfır-Token v10 Doğrudan CSV & Drift=0 Senkronu (20 dk)",
            "trigger": {"type": "every", "every": "20 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": envanter_js},
        })
        print(f"  PATCH ENVANTER      ({ev['id']}): rc={rc}")

    # 3. HİCAZ v10 (K-95 ZERO-429-BYPASS: forbid direct HTTP/1.1 OG probes in wake prompt!)
    hc = by_key.get("HİCAZ")
    if hc:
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
            'if (elig >= 3 || highRoiRetry >= 15) return { state: { v: "v10.0", role: "hicaz", at, skip: "queue_healthy", eligible_tr: elig, high_roi_retry: highRoiRetry } };\n'
            'return {\n'
            '  state: { v: "v10.0", role: "hicaz", at, wake: true, eligible_tr: elig, high_roi_retry: highRoiRetry },\n'
            '  prompt: "HİCAZ v10 GÖREVİ: eligible_tr=" + elig + " düşük! Öncelikle SOHBETE AÇIK Türkçe İslami/Umre/Hac/Hatim/Cüz/DHBT/İlahiyat WhatsApp grup linklerini ara (YALNIZCA Türkçe sayfalar — Rusça/Endonezce/PUBG/Erasmus YASAK). K-95 KESİN KURALI: Python/curl/fetch ile chat.whatsapp.com adresine DOĞRUDAN HTTP İSTEĞİ ATMA! Bulduğun ham linkleri YALNIZCA `hj.exe --compact ingest-smart --source hicaz-v10 --apply --text ...` veya `hajjbot_ingest_smart(apply=true)` üzerinden kaydet."\n'
            '};\n'
        )
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{hc['id']}", {
            "name": "🕌 [T2] HİCAZ · v10 Zero-429-Bypass & Açık-Sohbet TR Keşif (30 dk)",
            "trigger": {"type": "every", "every": "30 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": hicaz_js},
        })
        print(f"  PATCH HİCAZ         ({hc['id']}): rc={rc}")

    # 4. KAŞİF v10 (K-95 ZERO-429-BYPASS)
    ks = by_key.get("KAŞİF")
    if ks:
        kasif_js = (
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
            'if (elig >= 3 || highRoiRetry >= 15) return { state: { v: "v10.0", role: "kasif", at, skip: "queue_healthy", eligible_tr: elig, high_roi_retry: highRoiRetry } };\n'
            'return {\n'
            '  state: { v: "v10.0", role: "kasif", at, wake: true, eligible_tr: elig, high_roi_retry: highRoiRetry },\n'
            '  prompt: "KAŞİF v10 GÖREVİ: eligible_tr=" + elig + ". `hajjbot_query_mutate(write_custom=true)` ve `hajjbot_analytics_yield()` ile yeni SOHBETE AÇIK Türkçe İslami/Hatim/Umre/DHBT sorguları üret. K-95 KESİN KURALI: chat.whatsapp.com adresine doğrudan Python/curl HTTP isteği ASLA atma; tüm kodları YALNIZCA `hajjbot_ingest_smart(apply=true)` üzerinden geçir."\n'
            '};\n'
        )
        rc, _ = oc_api("PATCH", f"/api/experimental/automation/{ks['id']}", {
            "name": "🧭 [T2] KAŞİF · v10 Zero-429-Bypass & Açık-Sohbet Stratejist (45 dk)",
            "trigger": {"type": "every", "every": "45 minutes", "tz": "Europe/Istanbul"},
            "status": "active",
            "action": {"type": "code", "code": kasif_js},
        })
        print(f"  PATCH KAŞİF         ({ks['id']}): rc={rc}")

    # 5. Update labels of DİZİN-RS, YOUTUBE-RS, BIO-HOPPER, TELEGRAM-RS, BANDIT-V8, DEMİRCİ-BLD to v10.0
    label_updates = [
        ("DİZİN-RS", "🦀 [T1-CODE] DİZİN-RS · 0-LLM v10 Tier-0 İslami /git/ & 10-TR-Dizin (10 dk)"),
        ("YOUTUBE-RS", "📺 [T1-CODE] YOUTUBE-RS · 0-LLM v10 64-Sorgu + Oto-Kanal + 6s Soğuma (8 dk)"),
        ("TELEGRAM-RS", "✈️ [T1-CODE] TELEGRAM-RS · 0-LLM v10 Scans=0 Öncelik & 2-Hop Bio (12 dk)"),
        ("BIO-HOPPER", "🕸️ [T1-CODE] BIO-HOPPER · 0-LLM v10 Facebook/Forum Jina-L2 & 2-Hop (4 dk)"),
        ("BANDIT-V8", "📈 [T1-CODE] BANDIT-V10 · 0-LLM v10 Açık-Sohbet Mutator & Thompson (20 dk)"),
        ("DEMİRCİ-BLD", "⚒️ [T1-CODE] DEMİRCİ-BLD · 0-LLM v10 Blood v0.0.26 15-Paket (49/49 VM, 60 dk)"),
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

    # 6. Update config.json version -> 10.0.0
    cfg_p = Path(ROOT, "config.json")
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    cfg["version"] = "10.0.0"
    cfg_p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("  CONFIG_UPDATED: version=10.0.0")
    print("WIRE_V10_OK")


if __name__ == "__main__":
    main()
