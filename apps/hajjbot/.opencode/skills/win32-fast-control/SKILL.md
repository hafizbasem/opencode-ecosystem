---
name: win32-fast-control
description: Control Windows surfaces via native Rust `hj.exe win` (`Win32`/`DWM`/`UIA`) without fixed coordinates.
version: 3.0.0
---

# win32-fast-control (APEX-FLEET v3.0)

Control Windows surfaces via native Rust `hj.exe win` (`Win32`/`DWM`/`UIA`) without fixed coordinates.

## Execution Protocol
Never use stale taskbar coordinates. Always acquire `ajan_desktop_lock` + check `windows_ControlStatus` (release if stuck in `state=ai, wait=0`), focus by process/title, and verify foreground before input.

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
