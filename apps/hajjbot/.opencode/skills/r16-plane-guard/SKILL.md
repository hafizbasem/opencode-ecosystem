---
name: r16-plane-guard
description: Enforce Round-16 strict control-plane vs execution-plane separation (`exit 42` / `HTTP 403`).
version: 3.0.0
---

# r16-plane-guard (APEX-FLEET v3.0)

Enforce Round-16 strict control-plane vs execution-plane separation (`exit 42` / `HTTP 403`).

## Execution Protocol
Antigravity is infrastructure/read-only/official-API-only (`hj.exe plane --require-opencode` exits 42). All live agent turns, `claim`, `apply`, `tab-lease acquire`, and WA messaging run strictly inside OpenCode.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
