---
name: fast-http-validate
description: Validate `unchecked` WhatsApp invite links concurrently via HTTP/2 + `og:title` without freezing on 429.
version: 3.0.0
---

# fast-http-validate (APEX-FLEET v3.0)

Validate `unchecked` WhatsApp invite links concurrently via HTTP/2 + `og:title` without freezing on 429.

## Execution Protocol
Run `hj.exe validate` or `DOGRULAMA` 0-LLM code automation. Distinguish permanent invalid (empty/generic WhatsApp page -> `expired`) from transient HTTP 429/timeout (retry later, never freeze `validated_at`).

## Invariants
- Canonical Root: `C:\COMPUTERUSEAGENT\whatsapp-groups`
- Control Plane: `r16-strict-v1` (OpenCode executes agents; Antigravity builds/verifies)
- WhatsApp Tab Law: ZERO new WhatsApp tabs, ZERO WA reloads/navigates
