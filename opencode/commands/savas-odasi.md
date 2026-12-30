---
description: "Sohbet içi canlı Başkomutan Savaş Odası MCP App (ui://hajjbot/warroom) ve Terminal HUD aç"
agent: komutan
model: opencode-go/hy4-flash#high
---

**BAŞKOMUTAN SAVAŞ ODASI** açılıyor ($ARGUMENTS):

1. `hajjbot_warroom_open(view="warroom")` çağırarak etkileşimli **Inline MCP App (`ui://hajjbot/warroom`)** savaş odasını doğrudan sohbetin içine getir.
2. Aynı anda `hajjbot_tui_hud()` ile düşük-RAM canlı terminal HUD özetini de göster.
3. Ayrıca tarayıcı adresi: `http://127.0.0.1:8766/warroom` ve `http://127.0.0.1:8766/commander`.
