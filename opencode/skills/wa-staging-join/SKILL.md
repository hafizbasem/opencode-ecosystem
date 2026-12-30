---
name: wa-staging-join
description: Join groups in ~21s via the `LINK` staging chat under 300s min_interval and 100/day cap.
version: 3.0.0
---

# wa-staging-join (APEX-FLEET v3.0)

Join groups in ~21s via the `LINK` staging chat under 300s min_interval and 100/day cap.

## Execution Protocol
Always use `browser/join_flow.js` with `MODE=staging`, `FALLBACK_DIRECT=false`. Write link to `LINK` chat via `insertText`, click link in chat, verify modal/join state, apply result, and release `tab_lease` in `finally`.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
