# C:\COMPUTERUSEAGENT — Birleşik Ajan Çalışma Alanı (BASEMASKA)

Kullanıcının **tüm** projeleri (WhatsApp grup otomasyonu, tarayıcı kontrolü, masaüstü bilgisayar kullanımı, yerel kontrol düzlemi) tek çatı altında **`C:\COMPUTERUSEAGENT`** içinde yaşar. Eski OneDrive klasörü (`...\OneDrive\...\whatsapp-groups`) dondurulmuştur — **tüm okuma/yazma/komut işlemleri burada yapılır.**

## 1. Klasör Haritası
- `C:\COMPUTERUSEAGENT\whatsapp-groups\` — **HajjBot v2.14+** (SQLite `data\hajjbot.sqlite3`, Web Panel `http://127.0.0.1:8765`, MCP sunucusu `hajjbot.mcp_server` 12 araç, 17 araştırma paketi / 493 reçete, `tab_lease` tek-sahip sekme kilidi + 0 `browse.navigate`, `agent_bus` OS-kilitli APPEND-ONLY + otomatik kurtarma + çok-yollu P0 alarm + `[DURTME]`/`[OZET]`, `identities` 14 PIN + rol sınır sözleşmeleri + çocuk oturum denetimi, `efficiency` 429 motor rotasyonu + webinar/spam blokajlı Join kalite kapısı + token verimi, `screenshot_guard` + Win32 `desktop-guard.ps1 capture`, `chrome-wa-policy.ps1`, `tests\` 50 test).
- `C:\COMPUTERUSEAGENT\hajjbot-assets\` — Çok-kanallı WhatsApp grup profil fotoğrafları (`icon-*.png`; tarayıcı yüklemesi için aynası `%TEMP%\opencode\hajjbot-icons\` içinde).
- `C:\COMPUTERUSEAGENT\AJAN-ALTYAPI-KITI-v3.2.0-IS-PC\` — `BASEMASKA` kontrol düzlemi (`ajan-agentd` `127.0.0.1:28900`), OpenCode şablonları (`templates\`), profil (`profiles\work.json`) ve doğrulama betikleri.
- `C:\COMPUTERUSEAGENT\scripts\stack-health.ps1` — Tek komutta tüm yığın sağlık taraması.

## 2. Araç Seçim Hiyerarşisi (En Hızlı ve En Güvenilir Yol Önce)
Bu makinede **5 yerel MCP sunucusu** doğrudan bağlıdır — kabuk açmadan önce bunları kullan:
1. **`hajjbot_*` MCP (~2–30 ms, `pool: true`, sıfır kabuk/PowerShell maliyeti):**
   - `hajjbot_status(include_watchdog=true, include_next=true)` (tek çağrıda tam tur bağlamı + `server_meta.code_changed_since_start`), `hajjbot_watchdog(heal/rearm)`, `hajjbot_live`, `hajjbot_next`, `hajjbot_check_codes` (kod listesi veya serbest `text`), `hajjbot_channels`, `hajjbot_groups_search`, `hajjbot_automations(spec/bind/verify)`, `hajjbot_tab_lease(status/acquire/heartbeat/release/observe)`, `hajjbot_bus(post/tail/inbox/drain/alarm)`, `hajjbot_fleet(overview/identities_sync/lifecycle_audit/efficiency/record_source/gate_check)`, `hajjbot_cli(args=[...])`.
   - Kod güncellendiğinde `server_meta.code_changed_since_start=true` görürsen `opencode reload` ile MCP'yi yenile. **`wa.ps1` için kabuk açma!**
2. **`ajan_*` MCP:** Hafıza (`ajan_memory_search`/`save`), arşiv (`ajan_artifact_save`), masaüstü kilidi (`ajan_desktop_lock`), makine/filo durumu (`ajan_status`, `ajan_fleet_status`), yedek zekâ (`ajan_ask`).
3. **`browse_*` (OpenCode Browse — gerçek Chrome):** Web ve WhatsApp Web için birincil yol. Arka planda çalışır, fare imlecini çalmaz, DOM/snapshot'ı milisaniyede okur.
4. **`chrome_devtools_*`:** Yalnız `browse` yetersiz kaldığında (ağ/konsol derin hata ayıklama).
5. **`windows_*` (Windows-MCP):** Masaüstü uygulamaları, OS dosya seçicileri veya görsel doğrulama. Çok adımlı tıklama/yazma öncesi mutlaka `ajan_desktop_lock(action="acquire")`, bitince `release`!

## 3. Altın Hız ve Kalite Kuralları (Ölçülmüş Dersler — ASLA Tekrarlama!)
- **KONTROL DÜZLEMİ AYRIMI — KALICI KULLANICI KURALI (Round-16 / `r16-strict-v1`, KODLA ZORUNLU):**
  - **Antigravity (`#f8365f`) = Salt Altyapı, Mühendislik, Test & Salt-Okunur Doğrulama Düzlemi.** Antigravity HİÇBİR ZAMAN ajanları veya proje işlerini doğrudan çalıştırmaz (`run_workflow` LLM turları `task-4211`, `live_wa_agents_chat.py send/drain-consensus`, doğrudan `claim`/`apply`/`agent claim`/`tab-lease acquire`/`zero-llm --execute` **KODLA ENGELLİ — exit `42` / HTTP `403`**, `src/hajjbot/execution_plane.py`).
  - **OpenCode (`v2.6.6`, `127.0.0.1:28894`) = Tek Yetkili Yürütme Düzlemi.** Tüm 14 ajan ve tüm proje işleri YALNIZCA OpenCode oturumları/otomasyonları üzerinden çalışır. Antigravity yalnızca resmi `opencode-cli.exe api` köprüsü (`src/hajjbot/opencode_control.py`, `wa.ps1 control-plane dispatch|compact|automation|observe`) üzerinden OpenCode'a iş iletir ve salt-okunur doğrular (`logs/control-plane-audit.jsonl`).
- **Yazma hızı (`12.9x` fark):** 25 karakterden uzun metinlerde `browse.type` (127 ms/kar = 14,7 sn) KULLANMA. Tek seferlik `document.execCommand('insertText', false, text)` (~1,1 sn) veya F4 pano yapıştırma kullan; ardından yazıldığını DOM'dan doğrula.
- **Canlı oturum izleme (`~200x` fark):** `opencode-cli.exe session export` (9,93 MB / 3,77 sn) ÇALIŞTIRMA. Doğrudan `hajjbot_live` MCP veya `GET http://127.0.0.1:8765/api/live` (~100 ms) kullan.
- **PowerShell alıntı tuzakları:** Satır içi çift tırnaklı `python -c "..."` YAZMA (PS 5.1 sözdizimi hatası verir). Ya `hajjbot_cli` MCP kullan ya da tek-tırnaklı here-string `@' ... '@ | & $py -` / ayrı `.py` dosyası kullan. `wa.ps1` çağıracaksan her zaman `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ...` kullan.
- **Join akışı (`~5-7x` fark) & KALICI WHATSAPP SEKME KURALI (2026-12-22):** `browser\join_flow.js` v3.1 **yalnızca** `MODE="staging"` (`FALLBACK_DIRECT=false`) kullanır — tüm davet linki ve numara işlemleri yeni sekme / `accept?code=` navigasyonu ile DEĞİL, kurulu `LINK` sohbetine yazılıp sohbet üzerinden tıklanarak yapılır (~21 sn). Her turda dosyayı yeniden oku; `min_interval_seconds=300` ve `daily_cap=100` sınırlarını asla delme.
- **Eval kırılganlığı ve kesin eşleşme:** `eval` erişilemezse (`Unknown identifier eval`) panikleme — `browse.snapshot` + kesin buton `ref` tıklamasına düş. Sohbet/buton seçiminde ASLA gevşek substring kullanma; yalnızca kesin `span[title]` / `aria-label` eşleşmesi kullan. Popup kapatınca DOM'da kapandığını doğrula.
- **Dosya yükleme yolu kısıtı & grup kurulumu (B2/B3/B4/B5/D5):** Tarayıcıya dosya/fotoğraf yüklemeden önce dosyayı mutlaka `%TEMP%\opencode\` altına kopyala (PowerShell'de `-LiteralPath` kullan; wildcard tuzağından kaçın; `hajjbot_channels` ikonları otomatik `%TEMP%\opencode\hajjbot-icons\` içine eşitler). WhatsApp Web'de katılımcısız boş grup kurulamaz (`Next` en az 1 katılımcı seçilince belirir); grup adı ekranında `[role=dialog]` varsayma, en derin `input`/`[contenteditable="true"]` elemanına `insertText` yaz; kırpma ekranında **`"Submit image"`** butonunu kesin eşleşmeyle tıkla ve kapanışını doğrula.
- **GUI otomasyon güvenliği & Tek Sahiplik Protokolü (G1–G10 / E1–E4):**
  - **Sıfır-GUI önceliği:** HajjBot/WhatsApp işi için daima önce `hajjbot_*` ve `browse_*` MCP kullan (masaüstü kilitlerine hiç dokunmaz).
  - **Görev çubuğu / sabit koordinat YASAK (G1/G2/G10):** Açık pencere veya editör düzeni değişince eski koordinat yanlış yüzeye düşer. Odaklamada `App(mode="switch")` (Win32 `GetForegroundWindow()` kanıtlı dönüş metni verir) veya `whatsapp-groups\scripts\desktop-guard.ps1 focus -ProcessName ... -TitlePattern ...` kullan; yapıştırma öncesi taze `Snapshot`/`Screenshot` + `verify-focus` ile hedef yüzeyi doğrula.
  - **Tek Sahiplik Kilit Sırası (G4/G8):** (1) Katman 1 Ajan↔Ajan: `ajan_desktop_lock(action="acquire", owner="opencode:operator", ttlSec=180)` → (2) Katman 2 İnsan↔AI (`Windows-MCP`): `windows_ControlStatus()`. `state="user"` ise `wait_seconds+1` sn (en fazla 11 sn) bekle; **`state="ai"` + `wait_seconds=0` iken `CONTROL_PREEMPTED` alırsan** (kök neden: `Screenshot`/`Snapshot` sonrası veya görsel katman açılmadığında `_suppress=False` takılması) hemen **`windows_ControlStatus(release=True)`** çağırıp `ready` durumuna sıfırla! İş bitince `finally` ile hem `ControlStatus(release=True)` hem `ajan_desktop_lock(action="release")` bırak.
  - **Uzun metin devri (G7):** `>1500` karakterlik metinleri doğrudan input kutusuna yapıştırma; `scripts\desktop-guard.ps1 handoff -Name ...` ile `logs\handoffs\*.md` dosyasına yazıp tek satırlık dosya referansını gönder.
  - **WhatsApp liste kayması, benign dialog & taze ref (G5/G6/G9):** Akışlar (`comptia_bridge_code.js`, `join_flow.js`, `create_groups_flow.js`) tıklamadan hemen önce `elementFromPoint` + gönderim öncesi `#main header` kilidi (G5), zararsız WhatsApp "What's new / yenilik" modalını güvenli kapatma, yalnız kesin `button` rolü + adım başı taze snapshot (G9) uygular; eksik/sağlıksız `wa-join` sekmesini ASLA yeniden açmaz veya yenilemez — `tab-lease observe` ile Koordinatörü bilgilendirip çıkar.
- **OpenCode CLI tek kanonik yol (D3):** `%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-cli.exe` (eski `Roaming\...\2.5.1-x64` yolunu kullanma).
- **Otomasyon rebind (A1/A2/A3):** Split-brain veya eski OneDrive yolu görürsen `hajjbot_automations(action="spec")` çağırıp 6 kanonik otomasyonu `C:\COMPUTERUSEAGENT` altında kur ve `hajjbot_automations(action="bind", ...)` ile `config.json`'a bağla.
- **Chrome sekme hijyeni — KALICI KULLANICI KURALI:** **Hiçbir ajan gerekmedikçe yeni WhatsApp sekmesi AÇMAYACAK ve mevcut WhatsApp sekmesini YENİLEMEYECEK!** Sekme yoksa veya boş/sağlıksız/QR ekranındaysa açma/yenileme — `hajjbot_tab_lease(action="observe", state="missing|blank_or_wrong_url|qr", observer=...)` ile Koordinatörü bilgilendir ve dur. Link/numara işleri yeni sekme yerine kurulu WhatsApp gruplarından birine yazılıp sohbet üzerinden tıklanarak yapılır. Araştırma ajanları `websearch` öncelikli çalışır; tarayıcı şartsa en fazla 1 sekme açıp işi bitince hemen kapat. Çöken/sahipsiz `Agents` sekmelerini temizle.
- **Watchdog ve split-brain kuralı:** `resume` yaptıktan sonra mutlaka `hajjbot_watchdog()` çalıştır; DB aktifken OpenCode otomasyonlarının `paused` kalmasını (split-brain) anında gör ve çöz.
- **Kilit/hata garantisi (`finally`):** Her ajan çalışması (`join`, `research-*`, `validate`, `report`) hata alsa bile `agent finish --status error` veya `release` ile kilidi bırakmak zorundadır.
- **Araştırma ön-dedupe:** Yeni kodları outbox'a yazmadan önce `hajjbot_check_codes` ile bilinenleri ele; `>=%80` dupe üreten kaynağı değiştir.

## 4. Çok-Kanallı WhatsApp Mimarisi (CompTIA Emekli)
Kullanıcı kararı gereği **CompTIA grubu emeklidir.** Her işlem kendi ikonlu WhatsApp grubunda çalışır (`hajjbot_channels(action="list")`):
| Kanal | Grup Adı | İkon (Temp yükleme yolu) | Görevi |
|---|---|---|---|
| `staging` | `LINK` | `%TEMP%\opencode\hajjbot-icons\icon-link.png` | Davet linki test & ~21 sn katılım |
| `celebrations` | `HajjBot · Katılımlar` | `%TEMP%\opencode\hajjbot-icons\icon-katilimlar.png` | Yeni `joined` sohbet açık kutlamaları |
| `status` | `HajjBot · Durum & Rapor` | `%TEMP%\opencode\hajjbot-icons\icon-durum.png` | Periyodik durum & günlük raporlar |
| `alerts` | `HajjBot · Uyarı & Watchdog` | `%TEMP%\opencode\hajjbot-icons\icon-uyari.png` | Rate limit, `validate_alarm`, split-brain |
| `command` | `HajjBot · Komut` | `%TEMP%\opencode\hajjbot-icons\icon-komut.png` | Kullanıcı ile iki yönlü komut/sohbet |
| `research` | `HajjBot · Araştırma` | `%TEMP%\opencode\hajjbot-icons\icon-arastirma.png` | Paket verimi & yeni kaynak özetleri |
| `opencode` | `OpenCode · Kullanım` | `%TEMP%\opencode\hajjbot-icons\icon-opencode.png` | Saatlik OpenCode token & Go pencere özeti |

Eksik grupları oluşturmak için `/kanallar` komutunu veya `whatsapp-groups\browser\create_groups_flow.js` akışını çalıştır; oluşturulan her grubu `hajjbot_channels(action="configure", channel=..., created=true)` ile işaretle.

## 5. Kısa Slash Komutları (Desktop & Mobile)
- `/durum` — Makine (`ajan_status`) + HajjBot (`hajjbot_status`) + Kanallar + Watchdog tek bakış özeti
- `/hajjbot` — HajjBot operasyon, kuyruk, watchdog heal/rearm ve yedek yönetimi
- `/kanallar` — Çok-kanallı WhatsApp gruplarını listele veya eksikleri fotoğraflarıyla tek tek kur
- `/whatsapp`, `/tarayici`, `/arastir`, `/ozet` — Günlük operasyon kısayolları
