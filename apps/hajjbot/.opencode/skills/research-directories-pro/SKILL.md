---
name: research-directories-pro
description: Use when scraping Turkish WhatsApp directories while strictly filtering out `whatsapp.com/channel/` links.
---

# TR WhatsApp Dizinleri, Vakif/Dernek/Turizm Siteleri & Kanal Ayirici

## Core Stack
- **Rust:** `hj.exe --compact discover --apply` (`#4 DİZİN-RS`, 37 targets, `channels_filtered` -> `data/wa_channels_inventory.jsonl`)
- **Blood:** `blood/hajjbot-research-pool` (`classify_whatsapp_url`) + `blood/hajjbot-bandit` (auto-cooldown dead sources).
