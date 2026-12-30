---
description: "Tüm 25+ HajjBot otomasyonunu tam gaz başlat, pause/STOP kaldır ve canlı özeti göster"
agent: komutan
model: opencode-go/hy4-flash#high
---

Başkomutan komutu: **FİLO TAM GAZ!** $ARGUMENTS

1. `hajjbot_rust` MCP üzerinden `commander_macro(name="ALL_START")` çağır.
2. `hajjbot_cleanup_pending(apply=true)` ve `commander_fleet_live()` ile tüm 25+ otomasyonun aktif (`fail=0`) ve saf TR kuyruğunun hazır olduğunu doğrula.
3. Tek kısa Türkçe özet kartı ver (aktif otomasyon, saf TR aday sayısı, günlük katılım kotası, RAM).
