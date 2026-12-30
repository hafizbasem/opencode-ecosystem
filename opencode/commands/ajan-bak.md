---
description: "Herhangi bir ajanın canlı oturum içine X-Ray ile bak (son araçlar, token, bağlam %)"
agent: komutan
model: opencode-go/hy4-flash#high
---

Hedef ajanı X-Ray ile incele: `$ARGUMENTS`

1. `commander_agent_peek(target="$ARGUMENTS", depth=12)` çağır.
2. Oturum ID'si varsa `opencode_context_usage(session_id=...)` ile gerçek OpenCode bağlam doluluk yüzdesini de oku.
3. Ajanın ne yaptığını, takılıp takılmadığını ve önerilen aksiyonu 3–5 maddede Türkçe özetle.
