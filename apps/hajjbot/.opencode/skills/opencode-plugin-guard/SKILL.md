---
name: opencode-plugin-guard
description: Enforce WA Tab Law and HTTP 429 websearch blocks inside OpenCode via `hajjbot-native` plugin.
version: 3.0.0
---

# opencode-plugin-guard (APEX-FLEET v3.0)

Enforce WA Tab Law and HTTP 429 websearch blocks inside OpenCode via `hajjbot-native` plugin.

## Execution Protocol
Keep `.opencode/plugins/hajjbot-native` active alongside `ajan-guardian`. Monitor `logs/hajjbot-plugin.jsonl` for blocked violations and auto-redirect agents to Rust/WASM/Snowball paths.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
