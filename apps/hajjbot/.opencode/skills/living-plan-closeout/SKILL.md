---
name: living-plan-closeout
description: Keep the Living Master Plan, `ANTIGRAVITYBULGULAR.md`, git commit, and dual sentinel signals 100% synced.
version: 3.0.0
---

# living-plan-closeout (APEX-FLEET v3.0)

Keep the Living Master Plan, `ANTIGRAVITYBULGULAR.md`, git commit, and dual sentinel signals 100% synced.

## Execution Protocol
After every completed wave update metrics with real before/after measurements, run `update-sentinel.ps1` + `post-commit-sentinel-check.ps1` (`SENTINEL_EXIT=0`), and post closing signals.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
