---
description: "Canlı ekran SoM yakalama + Browser Stream Tunnel & Voice Commander kontrolü"
agent: komutan
model: opencode-go/hy4-flash#high
---

Canlı ekran & tünel denetimi: `$ARGUMENTS`

1. `hajjbot_uia_smart_capture(window="WhatsApp", save_png=true)` ile anlık SoM & PNG görüntüsü yakala.
2. `opencode_tunnel_and_voice()` ve `commander_chrome_control()` çağırarak Browser Stream Tunnel, Voice Commander ve `wa-join` sekme sağlığını doğrula.
3. Görüntü yolunu ve canlı durumu Türkçe bildir.
