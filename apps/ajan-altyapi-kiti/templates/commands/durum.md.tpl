---
description: Makine, kontrol duzlemi, HajjBot, Browse, Tailscale Serve ve masaustu kilidi birlesik hizli durum ozeti
agent: {{opencode.agent}}
model: {{opencode.agentModel}}
---

`{{machine.label}}` makinesinin ve HajjBot sisteminin birleşik hızlı sağlık özetini çıkar:

1. `ajan_status` çağır (OpenCode, canlı MCP sunucuları, Chrome, Browse, Tailscale Serve, disk/RAM, `agentd` bellek, yedek zekâ).
2. `hajjbot_status(include_watchdog=true)` çağır (kuyruk, günlük cap, kilit, Watchdog sorunları / split-brain / yedek yaşı).
3. `hajjbot_channels(action="list")` ile çok-kanallı WhatsApp gruplarının hazırlık durumunu gör.
4. `ajan_fleet_status` ve `ajan_desktop_lock(action="status")` ile filo eşleri ve masaüstü kilidini kontrol et.
5. `ajan_guardian_events(tail=10)` ile son güvenlik olaylarına bak.
6. Sonucu telefondan (OpenCode Mobile metin veya sesli arama) tek bakışta okunabilecek kısa Türkçe maddeler hâlinde özetle; P0/P1 uyarıları en üstte vurgula.
