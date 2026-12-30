---
name: wa-zero-llm-bridge
description: Drain all 8 WhatsApp channels (`alerts`, `celebrations`, `status`, `command`, `research`, `opencode`, `agents_chat`) with 0 LLM tokens.
version: 3.0.0
---

# wa-zero-llm-bridge (APEX-FLEET v3.0)

Drain all 8 WhatsApp channels (`alerts`, `celebrations`, `status`, `command`, `research`, `opencode`, `agents_chat`) with 0 LLM tokens.

## Execution Protocol
Run `browser/wa_channel_bridge.js` strictly as `type:'code'` automation (`KÖPRÜ`, max_hold <= 45s). Verify `#main header` before every send (`wrong_chat_opened=0`) and coalesce bursts so `lost=0`.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
