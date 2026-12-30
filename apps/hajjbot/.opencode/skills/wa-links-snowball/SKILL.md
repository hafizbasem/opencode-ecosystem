---
name: wa-links-snowball
description: Harvest fresh third-party WhatsApp invite links from joined chats' `Media, links and docs -> Links` tab.
version: 3.0.0
---

# wa-links-snowball (APEX-FLEET v3.0)

Harvest fresh third-party WhatsApp invite links from joined chats' `Media, links and docs -> Links` tab.

## Execution Protocol
Use `browser/wa_links_snowball.js` on existing `wa-join` tab (0 new tabs!). Tag source strictly as `wa-chat-links-snowball`. NEVER copy a group's own `Group info -> Invite via link` into `pending_check`.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
