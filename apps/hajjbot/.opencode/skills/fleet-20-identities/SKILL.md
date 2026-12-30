---
name: fleet-20-identities
description: Maintain PIN-protected 20-agent identities, role contracts, and zero impersonation.
version: 3.0.0
---

# fleet-20-identities (APEX-FLEET v3.0)

Maintain PIN-protected 20-agent identities, role contracts, and zero impersonation.

## Execution Protocol
Every agent keeps its pinned session ID and role boundaries (`KOMUTAN`, `KATILIM`, `KÖPRÜ`, `KAŞİF`, `HİCAZ`, `DOĞRULAMA`, `DENETÇİ`, `TARAYICI-WA`, `RAPOR`, `KOTA`, `DİZİN-RS`, etc.).

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
