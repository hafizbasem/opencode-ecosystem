---
name: commander-parallel-fanout
description: N ajana paralel görev fırlatma, otomatik bitiş bariyeri (commander_fanout_barrier) ve PULSE-PUSH uyandırma orkestrasyonu.
---
# Paralel Ajan Fan-Out & Bitiş Bariyeri
- Büyük işleri tek tek bekleme! `commander_fanout_barrier(targets=["SOSYAL-META","DİZİN-RS","ARŞİV-RS","DOĞRULAMA"], mission="...", timeout_sec=600)` ile paralel fırlat.
- Bariyer `logs/runtime/commander_barriers.json` içine kaydedilir; `hajjbotd` içindeki 24/7 `hajjbot-pulse-push` bekçisi tüm hedefler tamamlandığı saniyede `🏁 [BARİYER BİTTİ]` P0 kesintisiyle KOMUTAN'ı uyandırır.
- Tek tıkla paralel TR keşif taarruzu için `commander_macro(name="turbo-kesif")` kullan.
