---
name: tantivy-hybrid-search
description: Search all 2,035+ groups via Tantivy BM25 + Turkish Trigram Cosine RRF in <5ms.
version: 3.0.0
---

# tantivy-hybrid-search (APEX-FLEET v3.0)

Search all 2,035+ groups via Tantivy BM25 + Turkish Trigram Cosine RRF in <5ms.

## Execution Protocol
Use `hj.exe search "<query>" --lang tr --status joined` or MCP `hajjbot_search_hybrid` for fuzzy Turkish diacritic-insensitive group lookup across names, hints, notes, and topics.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
