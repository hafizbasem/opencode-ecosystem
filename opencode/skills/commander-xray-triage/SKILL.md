---
name: commander-xray-triage
description: 31+ ajanın içine <10ms canlı X-Ray ile bakma, takılma skoru (stall_score) teşhisi, havada steer yönlendirmesi ve 3-kademeli oto-kurtarma rehberi.
---
# Canlı Ajan X-Ray & 3-Kademeli Triyaj
1. **Filo Taraması:** `commander_fleet_live()` ile `<5ms`'de tüm ajanların `state`, `stall_score`, `tokens_total`, `busy_sec` ve 25 otomasyonun `failures` durumunu gör.
2. **İç Röntgen:** Takılan veya yavaşlayan ajan için `commander_agent_peek(target="KATILIM", depth=12)` çağır; son araç çıktısını ve aktif iş hatalarını oku.
3. **Havada Yönlendirme:** Çalışan ajanı durdurmadan `commander_agent_steer(target=..., instruction=..., delivery="steer")` ile yeni rota ver.
4. **3-Kademeli Kurtarma:** `commander_agent_control(target=..., action="unstick")` (şişkinse `/compact`, donmuşsa `abort`, duraksamışsa `resume` + `run_now`) veya tüm filo için `commander_auto_unstick(execute=true)`.
