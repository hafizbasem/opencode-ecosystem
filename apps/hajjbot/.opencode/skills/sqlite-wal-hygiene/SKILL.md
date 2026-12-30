---
name: sqlite-wal-hygiene
description: Maintain SQLite WAL integrity, backups (`VACUUM INTO`), and zero `lists_drift`.
version: 3.0.0
---

# sqlite-wal-hygiene (APEX-FLEET v3.0)

Maintain SQLite WAL integrity, backups (`VACUUM INTO`), and zero `lists_drift`.

## Execution Protocol
Before any DB mutation run `VACUUM INTO data/backups/...`. After DB status updates always run `scripts/lists.py` so `lists_drift == 0`. Never insert `wa-group-info*` sources as `unchecked`/`pending_check`.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
