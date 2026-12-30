---
name: ops-split-layout
description: Maintain zero-overlap dual/tri-command screen layout with Chrome WA right-side unobstructed and never minimized.
version: 3.0.0
---

# ops-split-layout (APEX-FLEET v3.0)

Maintain zero-overlap dual/tri-command screen layout with Chrome WA right-side unobstructed and never minimized.

## Execution Protocol
Enforce `never_minimize_chrome=true`, `max_chrome_windows=1`, DWM border compensation, and `0.0%` overlap between OpenCode and Chrome WA so visual verification and CDP stay 100% reliable.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
