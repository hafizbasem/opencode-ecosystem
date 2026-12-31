#!/usr/bin/env python3
"""
v13.5 UNIFIED-OS KERNEL — Upgrade OpenCode automations via official `opencode-cli.exe api` (r16 compliant!):
- `ADHAM-IZLE`: single-pass 8-group `scripts/wa_omni_sentinel_probe.py` (<3ms, 0 tokens) + WA-ARBITER P0
- `ADHAM-WATCHDOG`: dual-DB `VACUUM INTO` backup (`unified_dual_backup`) + 500MB PWA budget
- `DEMIRCI-BLD`: verify all 34/34 Blood 0.0.26 packages (including #31-#34 unified kernel packages)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

OC = r"C:\Users\BasemAska\AppData\Local\Programs\ai.opencode.desktop\opencode-cli.exe"
ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
CFG_PATH = ROOT / "config.json"


def oc_api(method: str, path: str, payload: dict | None = None) -> dict:
    cmd = [OC, "api", method, path]
    if payload is not None:
        cmd += ["--data", json.dumps(payload, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(f"opencode api {method} {path} rc={p.returncode}: {p.stdout} {p.stderr}")
    raw = p.stdout.lstrip("\ufeff").strip()
    return json.loads(raw)


def main() -> int:
    autos_raw = oc_api("GET", "/api/experimental/automation")
    autos = autos_raw.get("data") if isinstance(autos_raw, dict) else autos_raw
    if not isinstance(autos, list):
        autos = []

    updated = []

    adham_izle_js = (
        'const at = new Date().toISOString();\n'
        'const r = await tools.shell({ command: \'python "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\scripts\\\\wa_omni_sentinel_probe.py"\', timeout: 25000 });\n'
        'const txt = String((r && r.output) || "");\n'
        'let d = {};\n'
        'try { const i = txt.indexOf("{"); const j = txt.lastIndexOf("}"); if (i >= 0 && j > i) d = JSON.parse(txt.slice(i, j + 1)); } catch (e) {}\n'
        'if (d.qr_down) { return { state: { v: "v14.0", at, ok: true, qr_down: true, skip: "wa_qr_required" } }; }\n'
        'if (!d.adham_wake) { return { state: { v: "v14.0", at, ok: true, idle: true, rows: d.rows || 0, ms: d.elapsed_ms || 0, groups: d.groups_found || 0, unread: d.adham_unread || 0, skip: d.skip || null } }; }\n'
        'return {\n'
        '  state: { v: "v14.0", at, ok: true, wake: true, unread: d.adham_unread || 0, ms: d.elapsed_ms || 0 },\n'
        '  send: { prompt: `[ADHAM-IZLE v14.0 P0] Yeni mesaj/fotograf algilandi (grup: ADHAM AI AGENT - وكيل الذكاء الاصطناعي, unread=${d.adham_unread || 0}). ONCE unified_arbiter_acquire(owner="adham_vekil", role="adham_vekil", domain="adham_commercial", target_chat="ADHAM AI AGENT - وكيل الذكاء الاصطناعي") ile P0 kilidi al, browser/adham_group_bridge.js ile oku, adham_perception_classify ile niyeti belirle (IGNORE_CHITCHAT ise TAM SESSIZ kal!). KATI KURALLAR: (1) 1 ILAN = 1 AYRI MESAJ (asla birden fazla ilani tek mesajda birlestirme, 1.8s arayla ayri ayri gonder!), (2) PNG/fotograf URETME, (3) Fotograf varsa adham_vision_prep (footer3x + header2x) cagir ve gorseli dogal multimodal vizyonunla (deepseek-v4.1-flash / muse-ember-1.1) oku, saat damgasini (8:41) asla fiyat sanma, (4) adham_phone_normalize (+20/+966/+90) + adham_company_research (1-2 bilgi) + adham_quality_audit + adham_ingest_offer + adham_format_vip_message + scripts/adham_portal_sync.py calistir, SIFIR MASKELEME ile gonder ve unified_arbiter_release ile kilidi birak! ASLA ornek veri ekleme ve hosgeldin mesaji atma.` },\n'
        '};\n'
    )

    adham_watchdog_js = (
        'const at = new Date().toISOString();\n'
        'const r1 = await tools.shell({ command: \'& "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\rust\\\\target\\\\release\\\\hj.exe" --compact unified unified_dual_backup\', timeout: 30000 });\n'
        'const r2 = await tools.shell({ command: \'& "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\rust\\\\target\\\\release\\\\hj.exe" --compact adham adham_backup_health\', timeout: 20000 });\n'
        'let d1 = {}, d2 = {};\n'
        'try { const s = String((r1 && r1.output) || ""); d1 = JSON.parse(s.slice(s.indexOf("{"), s.lastIndexOf("}") + 1)); } catch (e) {}\n'
        'try { const s = String((r2 && r2.output) || ""); d2 = JSON.parse(s.slice(s.indexOf("{"), s.lastIndexOf("}") + 1)); } catch (e) {}\n'
        'return { state: { v: "v13.5.1", at, ok: Boolean(d1.ok && d2.ok), hajjbot_bk_bytes: d1.hajjbot_backup_bytes || 0, adham_bk_bytes: d1.adham_backup_bytes || 0, offers: d2.watchdog && d2.watchdog.stats && d2.watchdog.stats.offers_total, quick_check: d2.watchdog && d2.watchdog.sqlite_quick_check } };\n'
    )

    demirci_js = (
        'const at = new Date().toISOString();\n'
        'const r = await tools.shell({ command: \'python "C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups\\\\scripts\\\\blood_check_all.py"\', timeout: 120000 });\n'
        'let d = {};\n'
        'try { const s = String((r && r.output) || ""); d = JSON.parse(s.slice(s.indexOf("{"), s.lastIndexOf("}") + 1)); } catch (e) {}\n'
        'return { state: { v: "v13.5.1", at, ok: Boolean(d.ok), blood_pass: d.pass || 0, blood_fail: d.fail || 0, blood_total: d.total || 0 } };\n'
    )

    for a in autos:
        nm = a.get("name") or ""
        aid = a["id"]
        if "ADHAM-IZLE" in nm:
            res = oc_api("PATCH", f"/api/experimental/automation/{aid}", {
                "name": "🤖 [T1-CODE] ADHAM-IZLE · v14.0 8-Grup Omni Sentinel + P0 + 1-İlan-1-Mesaj (1 dk)",
                "status": "active",
                "action": {"type": "code", "code": adham_izle_js},
            })
            updated.append({"id": aid, "role": "ADHAM-IZLE", "ok": bool(res)})
        elif "ADHAM-WATCHDOG" in nm:
            res = oc_api("PATCH", f"/api/experimental/automation/{aid}", {
                "name": "🛡️ [T1-CODE] ADHAM-WATCHDOG · v13.5 Dual-DB 3-2-1 Yedek & 500MB (30 dk)",
                "status": "active",
                "action": {"type": "code", "code": adham_watchdog_js},
            })
            updated.append({"id": aid, "role": "ADHAM-WATCHDOG", "ok": bool(res)})
        elif "DEM" in nm.upper() and ("BLD" in nm.upper() or "BLOOD" in nm.upper()):
            res = oc_api("PATCH", f"/api/experimental/automation/{aid}", {
                "name": "⚒️ [T1-CODE] DEMİRCİ-BLD · v14.0 35/35 Blood Formal Doğrulama",
                "status": "active",
                "action": {"type": "code", "code": demirci_js},
            })
            updated.append({"id": aid, "role": "DEMIRCI-BLD", "ok": bool(res)})

    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    cfg["version"] = "14.0.0"
    CFG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({"ok": True, "version": "14.0.0", "updated_count": len(updated), "updated": updated}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
