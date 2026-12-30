---
name: commander-blood-capabilities
description: Blood v0.0.26 hajjbot-sovereign lineer yetki paketi (SovereignCap, PreemptDesktopLockCap, QuotaOverrideCap, FleetEmergencyCap, MultiMachineExecCap) doğrulama rehberi.
---
# Blood v0.0.26 Başkomutan Yetki Çekirdeği
- 5 resmi Blood paketini (`hajjbot-fsm`, `hajjbot-research-pool`, `hajjbot-bandit`, `hajjbot-effects`, `hajjbot-sovereign`) tek çağrıda denetlemek için `hajjbot_forge_audit(run_tests=true)` kullan.
- `SovereignCap` yalnızca OpenCode düzlemindeki `KOMUTAN (#l0tN2U)` oturumu için üretilir; Antigravity (`R16`) ve sıradan işçi oturumları derleme/VM düzeyinde reddedilir.
- `ajan-guardian` Tier-0 profili KOMUTAN'a `2000` araç/oturum, `64` ardışık araç ve öncelikli masaüstü kilidi devri verirken kırmızı çizgileri korur.
