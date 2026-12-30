---
name: research-x-twitter-pro
description: Use when discovering Turkish WhatsApp group invites shared in X/Twitter threads, bios, and poster images.
---

# X (Twitter) Flood / Bio / Medya QR Madencisi

## Core Stack
- **Queries:** `site:x.com "chat.whatsapp.com" umre OR hac OR kuran OR islami`
- **Rust & Vision:** `hajjbot_parse_scan` + `hajjbot_vision_qr`
- **Rules:** Never use rate-limited `websearch`; always close temporary Non-WA tabs.
