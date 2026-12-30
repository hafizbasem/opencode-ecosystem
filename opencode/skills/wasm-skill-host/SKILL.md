---
name: wasm-skill-host
description: List, reload, and execute sandboxed Wasmtime `.wasm` skills with strict fuel metering.
version: 3.0.0
---

# wasm-skill-host (APEX-FLEET v3.0)

List, reload, and execute sandboxed Wasmtime `.wasm` skills with strict fuel metering.

## Execution Protocol
Drop compiled `.wasm` modules into `skills/wasm/` (exporting `memory`, `alloc`, `run`) and invoke via `hj.exe wasm list|run <skill> '<json>'` or `hajjbot_wasm_skills`. Untrusted external HTML parsing runs inside WASM.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
