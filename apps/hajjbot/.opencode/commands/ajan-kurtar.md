---
description: "Takılan veya bağlamı şişen ajanı güvenli kes, sıkıştır (/compact) ve kurtar"
agent: komutan
model: opencode-go/hy4-flash#high
---

Ajan kurtarma operasyonu: `$ARGUMENTS`

1. Eğer hedef belirtildiyse önce `commander_agent_peek(target="$ARGUMENTS")` ile durumunu kontrol et, ardından `commander_agent_control(target="$ARGUMENTS", action="compact")` veya gerekirse `opencode_session_interrupt(session_id=...)` uygula.
2. Hedef boşsa `commander_auto_unstick(execute=true)` ile tüm filodaki takılı ajanları otomatik kurtar.
3. Kurtarma kanıtını Türkçe raporla.
