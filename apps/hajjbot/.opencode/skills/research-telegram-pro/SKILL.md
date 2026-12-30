---
name: research-telegram-pro
description: Use when harvesting Turkish Islamic/Umre/Hac/multi-topic WhatsApp group links or QR posters from Telegram public channels.
---

# Telegram TR WhatsApp Grup & QR Avcisi (t.me/s/ + grammers + telint)

## Core Stack
- **Rust:** `hj.exe --compact discover --apply` + `hajjbot-parse` SIMD `aho-corasick` (`whatsapp.com/channel/` ayrımı)
- **GitHub Ecosystem:** `Lonami/grammers` (pure-Rust MTProto), `telint`, `SilverTGOSINT`
- **Blood Formal Guard:** `blood/hajjbot-research-pool` (`classify_whatsapp_url` Group vs Channel split)
- **Rules:** Always pre-dedupe via `hajjbot_check_codes`, run 5-layer `hajjbot_vec_check`, never ingest `whatsapp.com/channel/` as group.
