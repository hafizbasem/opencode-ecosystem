---
description: "Masaüstü pencerelerini %0 çakışmayla ops-split düzenine hizala (Chrome asla küçültülmez)"
agent: komutan
model: opencode-go/hy4-flash#high
---

Masaüstü ekran düzenini kur: `$ARGUMENTS`

1. `os_window_choreograph(mode="ops_split")` çağır (Chrome ASLA küçültülmez, %0 çakışma).
2. `hajjbot_uia_smart_capture(window="WhatsApp", save_png=false)` ile hizalama kanıtını doğrula ve Türkçe raporla.
