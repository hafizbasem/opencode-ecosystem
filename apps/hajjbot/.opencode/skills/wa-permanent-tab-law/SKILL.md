---
name: wa-permanent-tab-law
description: Strictly obey the Permanent WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates.
version: 3.0.0
---

# wa-permanent-tab-law (APEX-FLEET v3.0)

Strictly obey the Permanent WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates.

## Execution Protocol
Operate exclusively on the existing `wa-join` tab. Never call `browse.navigate` or `tabs.new` for `web.whatsapp.com` or `chat.whatsapp.com`. If missing/QR/detached, call `hajjbot_tab_lease(action='observe')` and stop.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
