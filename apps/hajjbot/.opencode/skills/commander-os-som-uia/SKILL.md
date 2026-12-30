---
name: commander-os-som-uia
description: Native Rust Win32 ekran yakalama, Set-of-Mark [1..N] numaralı UI öğeleri, semantik odak/tıklama/kaydırma ve 5-port sistem canlılığı rehberi.
---
# Bilgisayar & Ekran Egemenliği (SoM + Win32)
- Asla eski görev çubuğu piksel koordinatlarına tıklama!
- `os_screen_capture_som(window="OpenCode", save_png=true)` ile anlık ekran + numaralı `[1..N]` UI element haritasını al.
- `os_ui_action(window=..., action="focus|click_som|scroll", element_id=...)` ile %100 isabetli işlem yap.
- `os_window_choreograph(mode="ops_split")` ile OpenCode sol / Chrome WA sağ `%0.0` çakışma düzenini kur (Chrome WA asla minimize edilmez).
- `os_system_vitals()` ile RAM, süreç sayımı ve 5 servis portunu (`8765`, `8766`, `19988`, `28894`, `28900`) `<5ms`'de denetle.
