---
name: quota-go-calibration
description: Track OpenCode Go rolling windows accurately without false-brake stalls.
version: 3.0.0
---

# quota-go-calibration (APEX-FLEET v3.0)

Track OpenCode Go rolling windows accurately without false-brake stalls.

## Execution Protocol
Use `KOTA` code-mode checks + live `opencode.db?mode=ro` token deltas. Apply graceful cadence scaling instead of sudden silent stalls when Go rolling utilization approaches 85%.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
