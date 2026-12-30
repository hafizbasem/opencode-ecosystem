---
name: research-facebook-pro
description: Use when harvesting Turkish Umre/Hac/Islamic WhatsApp groups from public Facebook groups and pages.
---

# Facebook Gruplari & Sayfalari XHR/DOM/Scroll Madencisi

## Core Stack
- **Browser Pool:** Isolated Non-WA Chrome tab (`omniscout-research` group, closed in `finally`) + `CLOEI/chromiumoxide_stealth`
- **Queries:** `site:facebook.com "chat.whatsapp.com" umre OR hac OR hatim OR kuran`
- **Shield:** Mandatory `hajjbot_check_codes` + `hajjbot_vec_check` (5-layer `AlreadyMemberShield` <1% leak).
