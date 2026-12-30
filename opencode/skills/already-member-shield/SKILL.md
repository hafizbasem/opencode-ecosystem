---
name: already-member-shield
description: Block already-joined groups across 3 layers (L0 source, L1 exact NFKC-TR, L2 Jaccard >=0.85, L3 Trigram >=0.88).
version: 3.0.0
---

# already-member-shield (APEX-FLEET v3.0)

Block already-joined groups across 3 layers (L0 source, L1 exact NFKC-TR, L2 Jaccard >=0.85, L3 Trigram >=0.88).

## Execution Protocol
Validate candidate titles via `hj.exe classify "<name>" --source <src>` before queueing. Any `wa-group-info*` self-invite or match against `lists/kullanici-gruplari.csv` (284+ groups) routes to `already_member` inventory, never `pending_check`.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
