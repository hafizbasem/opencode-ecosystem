---
name: chaos-and-parity-qa
description: Verify Rust vs Python shadow parity, Blood FSM proofs, Node WA harness (16/16), and full Python tests.
version: 3.0.0
---

# chaos-and-parity-qa (APEX-FLEET v3.0)

Verify Rust vs Python shadow parity, Blood FSM proofs, Node WA harness (16/16), and full Python tests.

## Execution Protocol
Before any live activation run: `cargo nextest`, `blood check/lint/test`, `node browser/wa_flow_harness.js`, `unittest`, `wa.ps1 selftest`, and `hj.exe plane --require-opencode` (verify exit 42).

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
