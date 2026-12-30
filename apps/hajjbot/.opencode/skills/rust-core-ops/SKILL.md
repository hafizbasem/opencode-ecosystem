---
name: rust-core-ops
description: Operate HajjBot via native Rust 1.101.0 CLI (`hj.exe`) and MCP (<5ms) instead of slow Python shells.
version: 3.0.0
---

# rust-core-ops (APEX-FLEET v3.0)

Operate HajjBot via native Rust 1.101.0 CLI (`hj.exe`) and MCP (<5ms) instead of slow Python shells.

## Execution Protocol
Use `hj.exe status|tick|funnel|next|check-codes|search|classify|bi|zero-llm|tab-lease|bus` or Rust MCP tools (`hajjbot_status`, `hajjbot_funnel`, `hajjbot_search_hybrid`, `hajjbot_analytics_bi`). Never shell-wrap Python when `hj.exe` answers in <5ms.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
