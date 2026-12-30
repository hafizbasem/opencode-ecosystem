---
name: multi-topic-discovery
description: Scale discovery across multiple user topics (`hac-umre`, `turkiye-genel`, `butce`, `emlak`) cleanly.
version: 3.0.0
---

# multi-topic-discovery (APEX-FLEET v3.0)

Scale discovery across multiple user topics (`hac-umre`, `turkiye-genel`, `butce`, `emlak`) cleanly.

## Execution Protocol
Check active topic via `wa.ps1 topics active`, isolate topic recipes and CSV exports (`lists/konu-*.csv`), and keep `tr_only_join=true` respected unless user switches topic policy.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
