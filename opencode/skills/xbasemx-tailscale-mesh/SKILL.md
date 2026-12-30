---
name: xbasemx-tailscale-mesh
description: Coordinate BASEMASKA primary node with XBASEMX Tailscale peer for failover and discovery offload.
version: 3.0.0
---

# xbasemx-tailscale-mesh (APEX-FLEET v3.0)

Coordinate BASEMASKA primary node with XBASEMX Tailscale peer for failover and discovery offload.

## Execution Protocol
Check peer health via `ajan_fleet_status` / `machines` without mutating git-tracked `data/machines_fleet.json` (runtime heartbeats stay in `logs/runtime/`).

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
