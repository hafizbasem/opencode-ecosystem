---
name: session-compact-hygiene
description: Prevent 150K–200K token bloat and orphan `idle=None` sessions across the 20-agent fleet.
version: 3.0.0
---

# session-compact-hygiene (APEX-FLEET v3.0)

Prevent 150K–200K token bloat and orphan `idle=None` sessions across the 20-agent fleet.

## Execution Protocol
Compact pinned sessions (`KOMUTAN`, `KÖPRÜ`, `DENETÇİ`, `TARAYICI-WA`, `PUSULA`, `HİCAZ`) whenever tokens exceed 100K and prune stale non-PIN child sessions via `sessions prune-children`.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
