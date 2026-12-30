# ALT PLAN 3 (`Rev 3.0`) — GPU/DXGI Computer Use, Native WinOCR, COM UIA, CDP Sidecar, Blood `WA-FSM` & 0-LLM `KÖPRÜ`

> **Bağlı Ana Plan:** [ANA-PLAN-RUST-OPENCODE-2026.md](./ANA-PLAN-RUST-OPENCODE-2026.md) (`Dalga 4`)  
> **Sürüm:** `Rev 3.0` · **Kapsam Kotası:** **`6` Büyük Yazılım · `6` Büyük Skill · `6` Büyük Özellik · `7` Büyük Tool · `7` Aşama (`3.1 → 3.7`)**

---

## 1. Büyük Yazılımlar (`6` Adet — Rust `1.101.0` + Blood + QuickJS-Safe JS)

| # | Yazılım Adı | Dil / Yığın | Görevi & Eski Yazılımın Yerine Geçişi |
|---|---|---|---|
| **S3.1** | **`hajjbot-win` (GPU Ekran, COM UIA, DWM & Mutex Motoru)** | **Rust `1.101.0`** (`windows-capture` WGC GPU + `dxgi-capture-rs` + `uiautomation` COM + `windows-rs` NamedMutex) | `fast_win32.py` + `fast_uia.py` + `window-manager.ps1` + `desktop-guard.ps1` + `opencode-ui-driver.ps1` (5 eski araç!) tek `<12 MB` binary'de birleşir (`<5 ms` yakalama, `<25 ms` UIA). |
| **S3.2** | **`hajjbot-ocr` (Yerel Çok-Dilli GPU/WinOCR Motoru)** | **Rust `1.101.0`** (`windows-rs` `Windows::Media::Ocr` + SIMD dHash) | `0` ek model indirmeden `<40 ms`'de Türkçe/İngilizce/Arapça ekran metni + kesin piksel koordinatı okur (DOM körlüğü veya OS dialoglarında tam görsel kesinlik!). |
| **S3.3** | **`hajjbot-cdp` (Zırhlı CDP Sidecar & Sağlık Sensörü)** | **Rust `1.101.0`** (`chromiumoxide` async CDP + `TargetGuard` WA Yasası) | OpenCode Browse (`19988`) birincil kalır; CDP sidecar pasif sekme/pencere sağlığı, non-WA araştırma sekmeleri ve DOM/konsol teşhisi sunar (`web.whatsapp.com` yeni sekme/yenileme derleme zamanında yasak!). |
| **S3.4** | **`wa-bridge-0llm` (`browser/wa_channel_bridge.js` + Code-Mode)** | **OpenCode Code-Mode + ES2020** (CompTIA kalıntısı tamamen silindi!) | `scripts/comptia_bridge_code.js` yenilemesi; `KÖPRÜ`'yü `1.382B` cache yakan LLM döngüsünden **`0` LLM token** deterministik 8-kanal teslimata taşır (`wrong_chat_opened` korumalı). |
| **S3.5** | **`blood-wa-fsm` (Lineer-Tip WA Katılım & Kilit Denetleyicisi)** | **Blood** (`linear types` + `needs { host.Dom, host.Lease }` + `verify` → `.wasm`) | `LINK` staging katılım (`SEARCH → HEADER_LOCK → PASTE → CLICK → MODAL_6WAY → APPLY → RELEASE`) akışının her adımını lineer kaynaklarla kanıtlar (`release` unutulması ve yanlış sohbete yazım derleme hatası!). |
| **S3.6** | **`wa-snowball-reader` (`browser/wa_links_snowball.js`)** | **ES2020 + Blood `blood-bscan` post-processor** | Mevcut `wa-join` sekmesinde salt-okunur **`Media, links and docs → Links`** sekmesi + `#main` + Topluluk alt-gruplarından yeni grup davetleri hasat eder (`Group info` kendi-davetlerini ayrı `already_member` envanterine yönlendirir!). |

---

## 2. Büyük Özellikler (`6` Adet)

1. **`<5 ms` GPU/DXGI Ekran Yakalama + 64-bit dHash Değişim Atlama:** `250 ms` Python GDI yakalaması `50x` hızlanır; ekran değişmediyse `<1 ms`'de disk yazmadan döner.
2. **Native Windows 11 Çok-Dilli OCR (`<40 ms`):** Türkçe/İngilizce/Arapça buton, modal, QR ekranı ve hata mesajlarını DOM olmadan bile kelimesi kelimesine bounding-box'ıyla okur.
3. **Tek OS Named Mutex (`Global\HajjBotDesktopLock`) + Sıfır-Koordinat UIA:** `ajan_desktop_lock` + `Windows-MCP` `CONTROL_PREEMPTED` çakışmasını OS düzeyinde bitirir; sabit koordinat yerine `uiautomation` + `GetForegroundWindow` + DWM görünür alan doğrulaması uygular.
4. **Derlenmiş Kalıcı WA Sekme Yasası (`TargetGuard`):** `web.whatsapp.com` üzerinde yeni sekme açma, `navigate` veya `reload` hem Rust `hajjbot-cdp` tip sisteminde hem `@opencode/plugin` hook'unda kesin engellenir; WA penceresi asla küçültülmez (`ops-split` `0.0%` overlap).
5. **0-LLM-Token `KÖPRÜ` (`-%95` Cache Tasarrufu):** Normal operasyonda 8 kanala teslimat saf Code-Mode + `wa_channel_bridge.js` ile `0` LLM turunda biter; yalnız ardışık `3` hata/deadletter olursa LLM teşhis turu açılır; `JOIN` penceresi açılınca `<28 sn`'de `yield_to="join_window_ready"` devri.
6. **Blood Formal-Kanıtlı `LINK` Staging v4 + `Media/Links` Kartopu:** `Escape` bugı yok, `setTimeout` QuickJS çöküşü yok, 6-yollu TR/EN/AR modal sınıflandırma + `Links` sekmesiyle sohbet scroll'una göre `10x` daha zengin davet linki çıkarımı.

---

## 3. Büyük Skills (`6` Adet)

1. **`win32-gpu-vision-and-ocr`:** `windows-capture` + `Windows.Media.Ocr` ile her pencereyi `<40 ms`'de görsel+metinsel doğrulama ve QR/dialog/hata yakalama.
2. **`native-com-uia-operator`:** `uiautomation` COM ağacıyla Electron/Chrome/Windows uygulamalarını sıfır-koordinat, odak-kanıtlı yönetme.
3. **`chrome-cdp-wa-guardian`:** `hajjbot-cdp` + Browse `19988` birleşik sağlık denetimi, `wa_window_missing_in_chrome` kurtarma (0 yeni sekme!) ve `ops-split` ergonomi koruma.
4. **`zero-llm-channel-bridge-ops`:** `wa_channel_bridge.js` + Code-Mode 8-kanal adil teslimat, `coalesce`, `ack_after_commit` ve `wrong_chat_opened` kurtarma.
5. **`wa-staging-join-fsm-v4`:** Blood `blood-wa-fsm` kurallı `LINK` staging katılım akışı (`300s/cap100/FALLBACK_DIRECT=false`).
6. **`wa-media-links-snowball-harvester`:** `Media, links and docs → Links` sekmesi + Topluluk alt-grupları salt-okunur taraması ve `Group info` envanter ayrımı.

---

## 4. Büyük Tools (`7` Adet)

1. **`hajjbot_win_capture`:** Pencere/bölge/tam-ekran GPU yakalama (`<5 ms`, dHash değişim kontrolü, WebP/PNG).
2. **`hajjbot_win_ocr`:** Belirli pencere veya ekranda `<40 ms` TR/EN/AR OCR + metin kutusu koordinatları.
3. **`hajjbot_win_uia`:** Native COM UIA pencere odaklama, kontrol bulma, metin okuma/yazma (`<25 ms`, `GetForegroundWindow` kanıtlı).
4. **`hajjbot_win_layout`:** `ops-split` / `tri-command` / `dev-split` ergonomik yerleştirme, `0.0%` overlap denetimi, stray terminal temizliği, WA minimize kalkanı.
5. **`hajjbot_cdp_inspect`:** Chrome hedefleri, WA pencere görünürlüğü (`wa_windows_count`), relay `19988` sağlığı ve non-WA sekme hijyeni (`<10 ms`).
6. **`hajjbot_bridge_dispatch_0llm`:** `wa_channel_bridge.js` için Code-Mode teslimat planı, `coalesce` ve tekil `ack/fail` işleme.
7. **`hajjbot_wa_fsm_step`:** Blood `.wasm` `blood-wa-fsm` üzerinden deterministik `LINK` staging durum geçişi + `tab_lease` adil devir kontrolü.

---

## 5. Aşamalı Derin Uygulama Planı (`Faz 3.1 → Faz 3.7`)

- **Faz 3.1 — `hajjbot-win` GPU Yakalama & dHash:** `windows-capture` + `dxgi-capture-rs` + WebP kodlama; `hj win capture` `<10 ms` doğrulaması.
- **Faz 3.2 — `hajjbot-ocr` & Native COM UIA:** `Windows.Media.Ocr` (`<40 ms`) + `uiautomation` (`<25 ms`) + `Global\HajjBotDesktopLock` Named Mutex + `ops-split` ergonomi.
- **Faz 3.3 — `hajjbot-cdp` Sidecar & `TargetGuard`:** `chromiumoxide` pasif sağlık/hedef sensörü; `web.whatsapp.com` yeni sekme/yenileme derleme-zamanı yasağı; `RADAR` tek-kaynak sağlık birleştirme.
- **Faz 3.4 — `blood-wa-fsm` Lineer Durum Makinesi:** `LINK` staging ve `tab_lease` devrinin Blood'da lineer tiplerle yazılıp `blood verify` ile formal kanıtlanması ve `.wasm` derlenmesi.
- **Faz 3.5 — `wa-bridge-0llm` (`browser/wa_channel_bridge.js`):** CompTIA adının tamamen silinmesi, doğru dosya yolu, `wrong_chat_opened` düzeltmesi ve `KÖPRÜ` otomasyonunun `0`-LLM Code-Mode'a geçirilmesi (`-%95` cache).
- **Faz 3.6 — `wa-snowball-reader` (`Media/Links` + Topluluk):** `wa_links_snowball.js` + `blood-bscan` entegrasyonu; `Group info` kendi-davetlerinin kesinlikle `already_member` envanterine ayrılması.
- **Faz 3.7 — Tam Harness & Regresyon Doğrulaması:** `node browser/wa_flow_harness.js` (`16/16 PASS`), `cargo nextest -p hajjbot-win -p hajjbot-cdp`, `blood verify`, `0` WA sekme yasası ihlali.
