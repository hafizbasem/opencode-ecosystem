# OpenCode & `C:\COMPUTERUSEAGENT` Kökten Erişim / Hız / Kalite Yükseltmesi (2026-12-21)

Bu yükseltme, OpenCode'un BASEMASKA üzerinde tüm projelerinizde (WhatsApp çok-kanallı gruplar, tarayıcı otomasyonu, masaüstü bilgisayar kullanımı, HajjBot ve kontrol düzlemi) **çok daha yüksek erişimli, 25x–300x daha hızlı ve sıfır sürtünmeyle** çalışması için yapıldı.

## 1. Tespit Edilen ve Kökten Çözülen 6 Darboğaz

| # | Önceki Darboğaz | Kökten Çözüm | Ölçülen Etki |
|---|---|---|---|
| **1** | **`opencode.json` gizli model düşüşü:** `build/plan/general/explore/researcher/compaction` rolleri eski `opencode-go/deepseek-v4.1-flash#max` modelinde kalmıştı | Tüm 9 ajan/subagent ve `compaction` rolü **`opencode-go/muse-ember-1.1#max`** ile hizalandı (`opencode.json` yedeği `%LOCALAPPDATA%\AjanInfra\backups\opencode-pre-upgrade-20261221\`) | Subagent'lar ve bağlam sıkıştırma artık hep tam kalite Muse Ember 1.1 Max kullanır |
| **2** | **`ajan-guardian` uzun oturumları kesiyordu:** `maxConsecutiveSameTool=8`, `maxSessionToolCalls=60` | `profiles/work.json` içinde **`24` ardışık / `300` oturum** olarak ayarlanıp `ajanctl render` + `config-apply.ps1` ile canlıya alındı *(D2/E1 sır/DPAPI, katastrofik komut, E6 redaksiyon, V1 karantina ve desktop-lock korumaları %100 açık)* | Uzun çok adımlı işlerde (grup kurulumu, araştırma, denetim) yanlış durdurma bitti |
| **3** | **HajjBot için doğrudan MCP erişimi yoktu:** Her sorguda `shell → powershell → python` (~667 ms + PS 5.1 tırnak/syntax hataları) | Yeni kalıcı **`hajjbot` MCP sunucusu** (`whatsapp-groups\src\hajjbot\mcp_server.py`) kuruldu ve OpenCode'a **5. MCP** olarak bağlandı (`✓ hajjbot connected`) | **`hajjbot_channels`: 2,0 ms · `hajjbot_next`: 22,4 ms · `hajjbot_status`: 24,0 ms · `hajjbot_watchdog`: 52,9 ms** (**28x–333x hız**, sıfır kabuk hatası) |
| **4** | **`C:\COMPUTERUSEAGENT\AGENTS.md` ve özel beceriler yoktu:** OpenCode her oturumda çalışma alanını sıfırdan keşfediyordu | Birleşik **`C:\COMPUTERUSEAGENT\AGENTS.md`**, **`hajjbot-ops` skill'i** ve **`/hajjbot`**, **`/kanallar`**, güncellenmiş **`/durum`** slash komutları eklendi | OpenCode her yeni oturumda 5 MCP'yi, hız kurallarını ve kanal haritasını anında bilir |
| **5** | **`whatsapp-kontrol` skill'i yavaş Windows-MCP ağırlıklıydı:** Her adımda fare çalan screenshot + karakter karakter yazma | **Hibrit Browse-Öncelikli** mimariye geçirildi (`templates\skills\whatsapp-kontrol\SKILL.md.tpl`): arka planda `browse_*` + tek-seferlik `insertText` (1,1 sn vs 14,7 sn) + `%TEMP%\opencode\` yükleme + kesin `span[title]` eşleşme | ~10–13x daha hızlı, fareyi çalmayan WhatsApp Web kontrolü |
| **6** | **CompTIA tek gruba sabitliydi (Kullanıcı kararı: CompTIA emekli, her işlem için ikonlu ayrı grup)** | `config.json -> channels` + `comptia.py` v3.0 + `comptia_bridge_code.js` v3.0 + `browser\create_groups_flow.js` + **6 adet 512×512 PNG grup ikonu** (`C:\COMPUTERUSEAGENT\hajjbot-assets\` ve `%TEMP%\opencode\hajjbot-icons\`) | CompTIA emekli; her işlem kendi özel grubuna yönlenir |

## 2. Canlı Doğrulama Sonuçları
- **OpenCode MCP Durumu (5/5 bağlı):** `✓ ajan`, `✓ browse`, `✓ chrome_devtools`, `✓ hajjbot`, `✓ windows`
- **HajjBot Testleri:** `wa.ps1 selftest` PASS (`total=1562`, `recipes=459`) · `unittest` **14/14 PASS**
- **Ajan Altyapı Kiti Render & Testler:** `ajanctl render --profile work` + `config-apply.ps1` (18 dosya) + `opencode reload` PASS · Kit çekirdek/v3.0/v3.2 testleri PASS
- **Birleşik Sağlık Betiği:** `C:\COMPUTERUSEAGENT\scripts\stack-health.ps1` (`ajan-agentd` OK, `hajjbot_panel` 3 ms OK, `browse_relay` 19988 OK, `opencode` 28894 OK, 5/5 MCP bağlı)

## 3. Hemen Kullanabileceğiniz Yeni Kısayollar (OpenCode Desktop & Mobile)
- **`/durum`** → Makine + HajjBot + Watchdog + 6 WhatsApp kanalı tek bakış özeti
- **`/hajjbot`** → Kuyruk, canlı 5 oturum, watchdog heal/rearm ve yedekleme (doğrudan MCP üzerinden)
- **`/kanallar kur`** → Eksik 5 WhatsApp grubunu (`HajjBot · Katılımlar`, `HajjBot · Durum & Rapor`, `HajjBot · Uyarı & Watchdog`, `HajjBot · Komut`, `HajjBot · Araştırma`) hazır profil fotoğraflarıyla tek tek oluşturur ve `created: true` işaretler
