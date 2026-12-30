---
name: agent-bus-discipline
description: Communicate across all 20 agents via OS-locked APPEND-ONLY `agent_bus` with `[ROL #son6]` signatures.
version: 3.0.0
---

# agent-bus-discipline (APEX-FLEET v3.0)

Communicate across all 20 agents via OS-locked APPEND-ONLY `agent_bus` with `[ROL #son6]` signatures.

## Execution Protocol
Remember `Mesaj != Görev` (never interrupt an active turn; drain inbox after turn). Always resolve fixed alarms via `hj.exe bus resolve-alarm <hash>` so `logs/alarms-active.json` never rots.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
