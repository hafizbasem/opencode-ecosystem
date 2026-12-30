---
name: cdp-passive-health
description: Monitor Chrome DevTools / Browse relay health passively without disruptive restarts or tab churn.
version: 3.0.0
---

# cdp-passive-health (APEX-FLEET v3.0)

Monitor Chrome DevTools / Browse relay health passively without disruptive restarts or tab churn.

## Execution Protocol
Use `hj.exe cdp status` or `browse-health` to detect detached targets, extension flaps, or blank pages, reporting cleanly to `DENETÇİ`/`KOMUTAN` without creating duplicate WA tabs.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
