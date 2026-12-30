---
name: commander-quota-governor
description: Go 5h/7g ikili kota değerlendirmesi, ekonomi/dengeli/turbo canlı kota modları ve 0-LLM öncelik politikası.
---
# Başkomutan Kota Valisi (`ekonomi | dengeli | turbo`)
- 5-saatlik pencere düşükken (`<=%15`) haftalık kota `%85` olsa bile `dengeli` mod (`%96` tavan) veya `turbo` (`%97` tavan) ile filoyu kilitlemeden yönet: `commander_policy_set(quota_mode="dengeli")` veya `commander_macro(name="kota-modu", arg="turbo")`.
- 0-LLM Code-Mode ajanlarını (`KÖPRÜ`, `SOSYAL-META`, `DİZİN-RS`, `ARŞİV-RS`, `DOĞRULAMA`, `HAFIZA-VEC`, `GÖZ-OCR`, `DEMİRCİ-BLD`) her zaman LLM turlarının önünde tut.
- `5h >= %98` sert güvenlik tavanı Blood `QuotaOverrideCap` ile korunur.
