---
description: "Kota modunu (ekonomi / dengeli / turbo) veya canlı model profilini değiştir"
agent: komutan
model: opencode-go/hy4-flash#high
---

Kota ve model politikası ayarla: `$ARGUMENTS`

1. Parametre (`ekonomi`, `dengeli`, `turbo`) verildiyse `commander_policy_set(quota_mode=...)` çağır; verilmediyse mevcut politikayı oku.
2. Gerekirse `opencode_inline_form` ile Başkomutan onay kartı sun veya `opencode_model_switch` ile hedef oturumun modelini güncelle.
3. Yeni tavanları ve aktif kota modunu Türkçe raporla.
