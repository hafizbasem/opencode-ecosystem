---
description: HajjBot kuyruk, watchdog, canli oturum, yedek ve kontrol islemleri (MCP hizli yol)
agent: operator
model: opencode-go/hy4-flash#high
---

HajjBot operasyonunu yürüt. İstek: $ARGUMENTS

`hajjbot-ops` skill'ini izle ve doğrudan `hajjbot_*` MCP araçlarını kullan (kabuk açmadan):
- İstek boşsa veya "durum" ise: `hajjbot_status(include_watchdog=true)`, `hajjbot_live()`, `hajjbot_next(limit=5, scores=true)` ve `hajjbot_channels(action="list")` çağırıp tek bakışta Türkçe özetle.
- "heal" / "düzelt" / "watchdog" ise: `hajjbot_watchdog(heal=true)` çalıştır; split-brain veya eski yol varsa net raporla.
- "yedek" / "bakım" ise: `hajjbot_cli(args=["maintain"])` çalıştır.
- Diğer isteklerde (`pause`, `resume`, `claim`, `check-codes`, `groups` arama vb.) ilgili `hajjbot_*` MCP aracını kullan ve kısa Türkçe raporla.
