---
description: "Başkomutan tek-bakış canlı özet: 31 ajan, TR hunisi, bildirimler, RAM ve 10 Blood paketi"
agent: komutan
model: opencode-go/hy4-flash#high
---

Başkomutan canlı durum özeti üret ($ARGUMENTS):

1. Paralel olarak çağır: `commander_fleet_live()`, `hajjbot_funnel()`, `commander_notifications(limit=8)`, `os_system_vitals()`, `hajjbot_analytics_yield(top_n=8)`.
2. Kısa, vurucu Türkçe Başkomutan brifingi sun:
   - Aktif/Hatalı/Takılı ajanlar
   - Bugün katılım (`used/cap`), `eligible_tr`, 24s `already_member` sızıntı `%`
   - En verimli kaynaklar ve okunmamış P0/P1 bildirimler
   - RAM/daemon durumu
