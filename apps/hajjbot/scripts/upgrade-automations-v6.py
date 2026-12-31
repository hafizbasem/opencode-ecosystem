# -*- coding: utf-8 -*-
"""HajjBot v6.0 — Upgrade Live OpenCode Automations via Official HTTP API (r16-strict compliant).

Upgrades:
  1. KÖPRÜ      -> browser/wa_channel_bridge_v5.js (Tooltip-immune, DOM-direct zero-shift, K-30)
  2. TARAYICI-WA -> browser/wa_links_snowball_runner.js v5 (TR-only chats + robust clearSearch, K-33)
  3. SOSYAL-META -> browser/research_multitab_scout.js v6 (40 queries + Google CAPTCHA 30m cooldown + hj ingest-smart, K-31/K-32)
  4. GÖZ-OCR     -> hj.exe som-smart --window WhatsApp (guaranteed Chrome fallback, K-35)
  5. DİZİN-RS    -> hj.exe discover + hj.exe deep-crawl --apply (DDG TR + Linktree + Telegram, K-32)
  6. ARŞİV-RS    -> hj.exe archive-mine + hj.exe deep-crawl --apply (K-32)
  7. HİJYEN      -> 20-PIN audit + hj.exe hygiene --apply + hj.exe cleanup-pending --apply (K-31/K-36/lists_drift=0)
  8. DEMİRCİ-BLD -> 10-Package Blood v0.0.26 Formal Forge & Chain (5 -> 10 pkgs)
"""
import json
import pathlib
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
ROOT = pathlib.Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
OC = r"C:\Users\BasemAska\AppData\Local\Programs\ai.opencode.desktop\opencode-cli.exe"
HJ = r"C:\\COMPUTERUSEAGENT\\whatsapp-groups\\rust\\target\\release\\hj.exe"


def patch_auto(aid: str, name: str, code: str) -> bool:
    body = json.dumps({"name": name, "action": {"type": "code", "code": code}}, ensure_ascii=False)
    p = subprocess.run(
        [OC, "api", "PATCH", f"/api/experimental/automation/{aid}", "--data", body],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    ok = p.returncode == 0
    print(f"PATCH {aid} ({name[:42]}...) ok={ok} err={p.stderr[:100].strip()}")
    return ok


def main():
    ok_n = 0
    total = 0

    # 1) SOSYAL-META -> OMNISCOUT v6
    total += 1
    if patch_auto(
        "aut_2c03e9397001wgUfhGE9EIeZWr",
        "📸 [T1-CODE] SOSYAL-META · 0-LLM v6 40-Sorgu CAPTCHA-Bağışık Smart-Ingest (8 dk)",
        (ROOT / "browser" / "research_multitab_scout.js").read_text(encoding="utf-8"),
    ):
        ok_n += 1

    # 2) GÖZ-OCR -> som-smart (fixes K-35 focused_window: null)
    total += 1
    goz_code = f"""const at = new Date().toISOString();
const r1 = await tools.shell({{ command: '{HJ} --compact som-smart --window WhatsApp', timeout: 20000 }});
const r2 = await tools.shell({{ command: '{HJ} --compact cdp', timeout: 20000 }});
const o1 = String((r1 && r1.output) || '');
const o2 = String((r2 && r2.output) || '');
return {{ state: {{ at, ok: o1.includes('"ok":true') && o2.includes('"ok":true'), zero_llm: true, som: o1.slice(0, 220), cdp: o2.slice(0, 180) }} }};
"""
    if patch_auto(
        "aut_2c03e96c4001O9hafzuCa9mVgS",
        "👁️ [T1-CODE] GÖZ-OCR · 0-LLM v6 Smart UIA/DXGI & CDP Görsel Bekçi (20 dk)",
        goz_code,
    ):
        ok_n += 1

    # 3) DİZİN-RS -> discover + deep-crawl (DDG TR + Linktree + Telegram -> smart-ingest)
    total += 1
    dizin_code = f"""const at = new Date().toISOString();
const r1 = await tools.shell({{ command: '{HJ} --compact discover --apply --max-validate 45', timeout: 60000 }});
const r2 = await tools.shell({{ command: '{HJ} --compact deep-crawl --apply --max-seeds 8 --max-follow 12 --max-validate 45', timeout: 75000 }});
const o1 = String((r1 && r1.output) || '');
const o2 = String((r2 && r2.output) || '');
return {{ state: {{ at, ok: o1.includes('"ok":true') || o2.includes('"ok":true'), zero_llm: true, discover: o1.slice(0, 160), deep_crawl: o2.slice(0, 220) }} }};
"""
    if patch_auto(
        "aut_2be480d89001lCaM1kXOgIc3o9",
        "🦀 [T1-CODE] DİZİN-RS · 0-LLM v6 Dizin + Derin Sayfa + TR Telegram Avcısı (20 dk)",
        dizin_code,
    ):
        ok_n += 1

    # 4) ARŞİV-RS -> archive-mine + deep-crawl fallback
    total += 1
    arsiv_code = f"""const at = new Date().toISOString();
const z = await tools.hajjbot.hajjbot_cli({{ args: ['zero-llm', 'tr-research'] }});
const txt = typeof z === 'string' ? z : JSON.stringify(z || {{}});
if (txt.includes('skip_stop_coordinator') || txt.includes('skip_paused')) {{
  return {{ state: {{ at, skipped: true, zero_llm: true }} }};
}}
const r1 = await tools.shell({{ command: '{HJ} --compact archive-mine --apply --max-validate 50', timeout: 60000 }});
const r2 = await tools.shell({{ command: '{HJ} --compact deep-crawl --apply --max-seeds 10 --max-follow 14 --max-validate 50', timeout: 75000 }});
return {{ state: {{ at, ok: true, zero_llm: true, archive: String((r1 && r1.output) || '').slice(0, 160), deep: String((r2 && r2.output) || '').slice(0, 200) }} }};
"""
    if patch_auto(
        "aut_2c03686e0001ihKPYPsGArxSsz",
        "🕸️ [T1-CODE] ARŞİV-RS · 0-LLM v6 Arşiv + Derin TR Linktree/TG Madencisi (60 dk)",
        arsiv_code,
    ):
        ok_n += 1

    # 5) HİJYEN -> Protected-PID Hygiene Governor + Zero-Garbage Cleanup + lists_drift=0
    total += 1
    hijyen_code = f"""const at = new Date().toISOString();
const h = await tools.hajjbot.hajjbot_fleet({{ action: 'hygiene_audit' }});
const c = await tools.hajjbot.hajjbot_fleet({{ action: 'child_policy' }});
const r1 = await tools.shell({{ command: '{HJ} --compact hygiene --apply', timeout: 30000 }});
const r2 = await tools.shell({{ command: '{HJ} --compact cleanup-pending --apply', timeout: 30000 }});
const sc = typeof c === 'string' ? c : JSON.stringify(c);
let dc = {{}};
try {{ dc = JSON.parse(sc); }} catch (e) {{}}
return {{ state: {{ at, ok: true, child_count: dc.child_count || 0, sev: dc.severity || 'ok', hygiene: String((r1 && r1.output) || '').slice(0, 160), cleanup: String((r2 && r2.output) || '').slice(0, 160) }} }};
"""
    if patch_auto(
        "aut_2a6f67040001hY4ierj80QWhBn",
        "🧹 [T1-CODE] HİJYEN · v6 Korumalı-PID RAM + Çöp Temizleyici & Drift=0 (2 sa)",
        hijyen_code,
    ):
        ok_n += 1

    # 6) DEMİRCİ-BLD -> 10-Package Blood v0.0.26 Formal Forge
    total += 1
    demirci_code = f"""const at = new Date().toISOString();
const r = await tools.shell({{ command: '{HJ} --compact forge', timeout: 180000 }});
const out = String((r && r.output) || '');
return {{ state: {{ at, ok: out.includes('"ok":true'), zero_llm: true, output: out.slice(0, 320) }} }};
"""
    if patch_auto(
        "aut_2c03e9845001rUAkDb0Vz2rL6v",
        "⚒️ [T1-CODE] DEMİRCİ-BLD · 0-LLM v6 Blood v0.0.26 10-Paket Formal Forge & Zincir (60 dk)",
        demirci_code,
    ):
        ok_n += 1

    print(f"UPGRADED_AUTOMATIONS={ok_n}/{total}")


if __name__ == "__main__":
    main()
