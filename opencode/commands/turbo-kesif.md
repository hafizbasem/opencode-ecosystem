---
description: "Anında sıfır-çöp derin TR keşif dalgası (DDG + Linktree + Telegram + OMNISCOUT + Smart Ingest)"
agent: komutan
model: opencode-go/hy4-flash#high
---

**TURBO KEŞİF DALGASI** başlat: `$ARGUMENTS`

1. `hajjbot_deep_crawl(apply=true, max_seeds=10, max_follow=14, max_validate=50)` çalıştır (0-LLM Rust HTTP/2 derin sayfa kazıyıcı + smart ingest).
2. `hajjbot_cleanup_pending(apply=true)` ile kuyruk saflığını ve `lists_drift=0` durumunu koru.
3. `hajjbot_funnel()` ile yeni `eligible_tr` sayısını ve kabul edilen TR İslami grupları Türkçe raporla.
