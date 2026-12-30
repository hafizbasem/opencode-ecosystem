---
name: axum-live-cockpit
description: Operate the real-time Rust `hajjbotd` Axum 0.8 SSE/WebSocket cockpit (`127.0.0.1:8765`) and HTTP MCP (`8766`).
version: 3.0.0
---

# axum-live-cockpit (APEX-FLEET v3.0)

Operate the real-time Rust `hajjbotd` Axum 0.8 SSE/WebSocket cockpit (`127.0.0.1:8765`) and HTTP MCP (`8766`).

## Execution Protocol
Monitor live funnel, 20-agent status, token burn, active alarms, and `already_member` leak rate in real time with fail-closed `X-HajjBot-Token` authentication.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
