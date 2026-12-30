---
name: code-gate-automations
description: Keep all 20 OpenCode automations synced from `config/automations.v3.json` with strict Code-Gates.
version: 3.0.0
---

# code-gate-automations (APEX-FLEET v3.0)

Keep all 20 OpenCode automations synced from `config/automations.v3.json` with strict Code-Gates.

## Execution Protocol
Never run raw `type:'prompt'` cron loops that wake 150K-token LLMs when idle. Gate every LLM automation through `hj.exe zero-llm <role>` (0 LLM tokens when queue empty, paused, or healthy).

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
