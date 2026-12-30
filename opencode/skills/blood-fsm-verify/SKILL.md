---
name: blood-fsm-verify
description: Run Blood v0.0.26 linear-type formal verification on TabLease, JoinPermit, OutboxTicket, and r16-strict-v1.
version: 3.0.0
---

# blood-fsm-verify (APEX-FLEET v3.0)

Run Blood v0.0.26 linear-type formal verification on TabLease, JoinPermit, OutboxTicket, and r16-strict-v1.

## Execution Protocol
Run `blood check && blood lint && blood test --engine vm` inside `C:\COMPUTERUSEAGENT\whatsapp-groups\blood\hajjbot-fsm` or call `hajjbot_blood_verify`. Zero lint warnings and 100% linear consumption are mandatory before shipping FSM changes.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
