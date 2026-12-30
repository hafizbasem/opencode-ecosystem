---
name: commander-chrome-fleet
description: Kalıcı WhatsApp Sekme Kuralını %100 koruyarak pasif Chrome/WA denetimi ve non-WA araştırma sekme havuzu yönetimi.
---
# Chrome & WA Sekme Filosu Yönetimi
- **Değişmez Yasa:** Yeni `web.whatsapp.com` / `chat.whatsapp.com` sekmesi AÇMA, mevcut `wa-join` sekmesini YENİLEME / NAVIGATE ETME!
- `commander_chrome_control()` veya `hajjbot_cdp_inspect()` ile `wa-join` sağlığını pasif oku.
- Non-WA araştırma sekmeleri (`SOSYAL-META`) `blood/hajjbot-research-pool` lineer slot kuralıyla açılır ve `finally` bloğunda kapatılır (`tabs_opened == tabs_closed`).
