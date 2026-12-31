#!/usr/bin/env python3
"""Phase 7: Unify all 21 OpenCode agents with ONE-ROOT BLOOD-FIRST PREAMBLE + 7 Visual Multimodal Agents."""
from __future__ import annotations

import json
import re
from pathlib import Path

AGENTS_DIR = Path(r"C:\Users\BasemAska\.config\opencode\agents")
VISUAL_AGENTS = {
    "adham-vekil.md",
    "komutan.md",
    "katilim.md",
    "radar.md",
    "hajjbot-browser.md",
    "hajjbot-commander.md",
    "operator.md",
}

PREAMBLE = """
## 🩸⚡ ONE-ROOT BLOOD-FIRST PREAMBLE (v16.0.0 — 21/21 Ortak Kök Protokol)
- **Tek Kilit (`WA-ARBITER v2`):** WhatsApp Web'e dokunmadan önce daima `unified_arbiter_acquire` ile öncelikli Fencing Token al (`P0` ADHAM/Komut > `P1` KÖPRÜ > `P2` KATILIM > `P3` Tarama) ve iş bitince `finally` ile `unified_arbiter_release` bırak.
- **Tek Sinir Sistemi (`UNIFIED-BUS v2`):** Tüm önemli olayları (yeni ilan, fiyat düşüşü, katılım, alarm, hata) Merkle-mühürlü `blood_bus_v2_post` / `unified_bus_send` ile paylaş ve `KOMUTAN`/`DENETÇİ` ile senkron kal.
- **Genel Web = `%100 Blood Browser` (`0` Chrome Sekmesi):** Herkese açık web tarama, dizin, link ve firma araştırmalarını `blood_browse_markdown` / `blood_browse_links` / `hajjbot-bloodd :8767 /browse/crawl` ile yap — gerçek Chrome yalnızca WhatsApp Web (`+90 553 174 46 17`) içindir!
- **Zorunlu Güvenlik & Kalite Kapıları:** Çıkış öncesi `unified_domain_firewall_check` (ADHAM'da SIFIR MASKELEME / SIFIR PIN / SIFIR ÖRNEK VERİ / `1 İlan = 1 Ayrı Mesaj` / `0` PNG), çok-ülkeli telefonlarda `adham_phone_normalize`, ortak tercihlerde `blood_prefs_get` (`global_user_preferences`), aramada `unified_search_rrf`, sağlıkta `blood_doctor_32` (`hj.exe doctor`) kullan.
- **Doğal Multimodal Vizyon:** Görsel incelemede harici OCR kullanma; `deepseek-v4.1-flash#high` (+ `muse-ember-1.1` yedeği) + `adham_vision_prep` (`footer3x`/`header2x`) kullan.
"""

updated = []
for md in sorted(AGENTS_DIR.glob("*.md")):
    txt = md.read_text(encoding="utf-8", errors="replace")
    # Upgrade visual agents to deepseek-v4.1-flash#high
    if md.name in VISUAL_AGENTS:
        if re.search(r"^model:\s*.*$", txt, flags=re.M):
            txt = re.sub(r"^model:\s*.*$", "model: opencode-go/deepseek-v4.1-flash#high", txt, count=1, flags=re.M)
    # Remove any older preamble block if re-running
    marker = "## 🩸⚡ ONE-ROOT BLOOD-FIRST PREAMBLE"
    if marker in txt:
        txt = txt.split(marker)[0].rstrip() + "\n"
    txt = txt.rstrip() + "\n" + PREAMBLE.lstrip()
    md.write_text(txt, encoding="utf-8")
    updated.append(md.name)

# Bump config.json to v16.0.0
cfg_p = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\config.json")
cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
cfg["version"] = "16.0.0"
cfg["codename"] = "BLOOD-FIRST HYPER-OS × ONE-ROOT FLEET"
cfg["blood_packages"] = 60
cfg["wasm_oracles"] = 8
cfg["rust_crates"] = 80
cfg["mcp_tools"] = 160
cfg["doctor_invariants"] = 32
cfg["min_eligible_tr_floor"] = 25
cfg["blood_browser_exe"] = r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe"
cfg["bloodd_url"] = "http://127.0.0.1:8767"
cfg_p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

print(json.dumps({"ok": True, "agents_unified": len(updated), "visual_upgraded": len(VISUAL_AGENTS), "config_version": cfg["version"]}))
