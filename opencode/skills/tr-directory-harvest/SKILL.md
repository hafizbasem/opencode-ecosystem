---
name: tr-directory-harvest
description: Harvest fresh Turkish Islamic/Umre/Hac invite links from live directories with 0 LLM tokens.
version: 3.0.0
---

# tr-directory-harvest (APEX-FLEET v3.0)

Harvest fresh Turkish Islamic/Umre/Hac invite links from live directories with 0 LLM tokens.

## Execution Protocol
Use Rust `hj.exe discover` or `tr_discovery.py` against `whatsappgruplari.com`, `kanallarim.com`, `grupbul`, `t.me/s/` instead of 429-blocked `websearch`. Pre-dedupe every code with `hj.exe check-codes` before writing.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
