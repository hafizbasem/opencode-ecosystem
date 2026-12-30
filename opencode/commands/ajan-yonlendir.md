---
description: "Herhangi bir ajana canlı talimat (steer) veya dinamik oturum kuralı gönder"
agent: komutan
model: opencode-go/hy4-flash#high
---

Hedef ajanı canlı yönlendir: `$ARGUMENTS`

1. Verilen hedef ajan adına `commander_agent_steer(target=..., instruction=..., delivery="steer")` ile anında talimat gönder.
2. Kalıcı oturum kuralı gerekiyorsa `opencode_session_instruction(session_id=..., key="komutan_directive", content=...)` ile canlı sistem kuralını güncelle.
3. Teslimat sonucunu doğrula ve Türkçe bildir.
