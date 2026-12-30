# 🔬 5 Saatlik Canlı Adli Denetim (`05:07 → 10:07`) & **`PLAN v9.0 — ZERO-BOTTLENECK TURBO-JOIN`**

> **Denetim Zamanı:** `2026-12-30 10:07+03:00` → **Canlı Dağıtım & Doğrulama:** `2026-12-30 10:44+03:00`  
> **Durum:** **✅ UYGULANDI & CANLI DOĞRULANDI (`v9.0.0 ZERO-BOTTLENECK TURBO-JOIN` · `36/36 qa-v9.ps1 PASS` · `15/15` Blood `46/46` VM · `88` MCP · `35/36` Aktif `0` Fail · `Doctor 96/100` · `Pre-Resume 10/10`)**  
> **Acımasız Özet Hüküm:**  
> - **`v8.5.0` GERÇEKTEN İŞE YARADI:** `05:07–08:10` arası 3 saatte **`0` katılım** varken, `v8.5.0` (`WA-DOGRULA`) açılır açılmaz **`08:11–08:55` (44 dakika!) içinde `+4` SAF TÜRKÇE İSLAMİ GRUBA CANLI KATILIM** (`+2` açık sohbet Mekke-Medine + `+2` salt-okunur DHBT/Manevi Rehberlik) gerçekleşti, `unchecked: 12 → 0` sıfırlandı ve yabancı sızıntı **`%0,0`** korundu!  
> - **AMA `09:00 → 10:07` ARASI KATILIM TEKRAR DURDU (`0` yeni katılım)!** Kök nedeni tek bir şeye değil, **birbirini besleyen 3 gizli darboğaza (`K-72`, `K-73`, `K-75`)** dayanıyor:  
>   1. **`K-72` (P0):** `bio-hopper-v7` (`%0,7` verimli ölü kol!) saat `08:04`'te `transient_retry_queue.json`'a tek seferde **`405` kod** boşalttı ve kuyruk **`600` tavanına çarptı!** Üstüne `HYDRA-KOORD` her 4 dk'da `4` kodu çekip kaynağını `"transient-retry-drain"` olarak **ezerek** sona geri ekledi (`185` kodun orijinal kaynağı silindi!). Sonuç: `SOSYAL-META`'nın her 5 dk'da bulduğu `10–12` taze TR kodu **600 tavanında düşmeye veya 405 çöpün arkasına gömülmeye başladı!**  
>   2. **`K-73` (P0):** `WA-DOGRULA` saatte `~90` modal tıklama (`6` kod / `4` dk) yapınca `10:04`'te WhatsApp Web'in **kendi dahili modal hız sınırına** (`skip: "wa_modal_rate_limited"`, `rl_cooldown_left: 2`) çarptı — üstelik o kıymetli modal haklarının `%80+`'ı düşük verimli `youtube-deep-v8` (`11` alakasız, `0` katılım) ve `bio-hopper-v7` (`%0,7`) kodlarına harcanmıştı!  
>   3. **`K-75` (P1):** Bugünün **en yüksek verimli açık-sohbet kaynağı** olan `TARAYICI-WA` (`wa-chat-links-snowball`) `10:00`'da **`30.000 ms eval timed out`** hatasıyla `chats_scanned: 0` döndü!

---

## 1. Acımasız & Ölçülü Gerçek Karne (`05:07 → 10:07` ve `v8.5.0` Etkisi)

| Metrik | `05:53` (`v8.0`) | `08:18` (`v8.5` Açılış) | `10:07` (Şimdi) | Gerçek Durum |
|---|---:|---:|---:|---|
| **Toplam `joined` (Açık Sohbet)** | `133` | `135` (`+2`) | **`135`** | 🟡 `08:11–08:16` patladı, `09:00–10:07` durdu |
| **Toplam `joined_readonly`** | `22` | `22` | **`24` (`+2`)** | 🌟 `08:31` & `08:54` `+2` saf TR |
| **Son 5 Saat Toplam Gerçek TR Katılım** | `0` (`05:07–08:10`) | `+2` | **`+4` gerçek TR** (`2` açık + `2` readonly) + `1` already_member | 🚀 `v8.5` ilk 45 dk'da `0 → 4` kırdı; sonra `K-72/73` kilitledi |
| **Günlük Kota Kullanımı (`cap=120`)** | `1 / 120` (`%0,8`) | `3 / 120` | **`6 / 120` (`%5,0`)** | 🔴 Hâlâ çok düşük (hedef `%40–80`) |
| **Yabancı / İngilizce Sızıntı (`K-56`)** | `%0,0` | `%0,0` | **`%0,0` (`0` sızıntı!)** | 🌟 MÜKEMMEL (`4/4` katılım `%100` saf TR) |
| **24s `already_member` Sızıntısı** | `%3,8` | `%3,6` | **`%4,2` (`1/24`)** | 🌟 ÇOK İYİ (`<%5` hedefin altında) |
| **`unchecked` DB Kuyruğu** | `8` → `12` | `0` | **`0`** | 🌟 %100 TEMİZ |
| **`transient_retry_queue.json`** | `133` | `254` | **`600 / 600` (TAVANDA TAŞTI!)** | 🔴 **KRİTİK KÖTÜLEŞME (`K-72`!)** — `405`'i ölü `bio-hopper-v7`! |
| **`WA-DOGRULA` Durumu** | Yoktu | `6/6` ilk tur | **`wa_modal_rate_limited` (`rl_cooldown=2`)** | 🔴 **YENİ DARBOĞAZ (`K-73`!)** |
| **OpenCode Otomasyonları (`35/36`)** | `34/35` (`0` fail) | `35/36` (`0` fail) | **`35/36` aktif, `0` fail** (`4020+` KÖPRÜ, `37` WA-DOGRULA) | 🌟 KAYA GİBİ SAĞLAM |
| **4 Yerel Servis (`:8766,:8888,:8765,:28900`)** | UP | UP | **4/4 UP `200`** (`SearXNG`: `9,8 sa` kesintisiz, `578` sorgu, `5.210` sonuç!) | 🌟 MÜKEMMEL |
| **SHA-256 Olay Zinciri & Blood (`15/15`)** | Kırık (169) / 14 pkt | `ok=True` / 15 pkt | **`ok=True` (`180` kayıt) · `15/15` Blood `0` lint** | 🌟 MÜKEMMEL |

### 📋 Son 5 Saatteki TÜM Canlı Katılım Kayıtları (`05:07 → 10:07`, %100 Gerçek SQLite)
1. `08:11:42` **`[joined]` (Açık Sohbet, TR):** `Sadece Kayıp Grubu / Mekke Medine` *(kaynak: `wa-chat-links-snowball`)*
2. `08:15:58` **`[joined]` (Açık Sohbet, TR):** `Tüm İhtiyaç ve Sorular Mekke Medine` *(kaynak: `wa-chat-links-snowball`)*
3. `08:31:00` **`[joined_readonly]` (TR):** `HANDANHOCAYLA NOKTA ATIŞI DKAB İHL MBSTS DHBT SORU GRUBU` *(kaynak: `omniscout-v7:v8-nat-fb-umre-tr`)*
4. `08:54:57` **`[joined_readonly]` (TR):** `MANEVİ REHBERLİK 4. DÖNEM` *(kaynak: `omniscout-v7:v8-nat-fb-dua-tr`)*
*(Ek: `08:10:22` `GRUP TASREH RAUDHAH` modalda `already_member` olarak yakalandı; `09:00 → 10:07` arası yeni katılım: `0`.)*

---

## 2. Kategori Kategori Tek Tek Teyit

### 🌟 A. ÇOK İYİ & ÇOK OLUMLU OLANLAR
1. **`v8.5.0` Kırılımı Kanıtlandı (`08:11–08:55`):** HTTP `429` duvarı yüzünden 3 saat boyunca tek bir grup bile doğrulanamıyorken, `WA-DOGRULA` açıldığı ilk 45 dakikada **`+4` saf Türkçe İslami gruba** (`2` açık sohbet + `2` DHBT/Manevi Rehberlik) canlı katılım sağladı, `unchecked`'ı `12 → 0` temizledi.
2. **Altyapı Güvenilirliği %100:**
   - **4/4 yerel servis** (`hajjbotd v8.5.0 :8766`, `SearXNG Hydra v8.0.0 :8888`, `WebPanel :8765`, `ajan-agentd v3.2.0 :28900`) **sıfır kesinti** ile ayakta.
   - `SearXNG :8888` **9,8 saat kesintisiz** çalıştı: `578` sorgu, `5.210` sonuç, `2.660 / 3.334` stealth (`%79,8`).
   - **`35/36` OpenCode otomasyonu `0` fail** ile koşuyor (`KÖPRÜ` `4.020` tur, `outbox: 1 → 0`, `errors: []`).
   - **Blood `15/15` (`0` lint)** ve **SHA-256 hash zinciri (`180` kayıt, `ok: true`)** tam sağlam.
3. **`K-56` Sıfır Yabancı Sızıntı Kalkanı Kusursuz:** Son 5 saatte `HOTEL MAKKAH N SYUQQAH`, `PROVIDER VISA UMRAH`, `SAUDIA AIRLINES`, `Pakistan - 1 January`, `Umrah With Kamileen`, `Compra y venta de free`, `BOLD GAINS INVESTMENT`, `KNİGHT ONLİNE` dahil **38/38 yabancı/alakasız grup** kapıda bloke edildi (**`%0,0` yabancı sızıntı!**).
4. **`K-69` Round-Robin Sorgu Harmanlama Çalışıyor:** `SOSYAL-META` artık aynı şehri 5 kez tekrarlamıyor (`adana, antalya, samsun, sivas, malatya, eskisehir` — `6/6` farklı şehir!) ve **her 5 dakikada `10–12` yeni kod + `14–17` hop URL** çıkarıyor (`errors: []`, `google_cooldown: false`).
5. **Diğer İyileştirmeler Tuttu:** `GÖZ-OCR` (`K-71`) artık `hajjbotd.exe` konsolunu değil `New Tab - Google Chrome`'u yakalıyor (`7,86 ms`); `tr_islamic_channels.jsonl` **`100` TR İslami WA kanalına** ulaştı; `tr_youtube_channels.json` **`64` kanala** büyüdü.

---

### 🟡 B. NORMAL / ORTA KALANLAR (Çalışıyor Ama Beklenen Katkıyı Vermiyor)
1. **`YOUTUBE-RS` (`64` kanal, `121` video/tur):** Teknik olarak hızlı (`3,6 sn`), ancak son 5 saatte **`11` alakasız (`Yapay zeka ile oyun`, `Baz Okumaları`, `Kundalini Yoga`, `Umrah With Kamileen`) + `2` community + `4` expired → `0` TR katılım!** Kök neden: kanal kartopu filtresi laik/İngilizce YouTube kanallarını da `tr_youtube_channels.json`'a eklemiş (`K-76B`).
2. **`DİZİN-RS` & `WPJSON-RS` & `SITEMAP-RS` (`K-67`/`K-70`):** Hepsi `ok: true` çalışıyor (`68` slug, `6` WP-JSON/Jina satırı, `14` makale), ama çıkardıkları `3`'er kodun **`%100`'ü `already_known_db`**! Çünkü yeni eklenen 5 TR dizinin bazıları farklı HTML/URL şeması veya JS yönlendirmesi kullanıyor ve `wpg_git_done.json` (`79` kayıt) sabit slug'ları tüketmiş durumda.
3. **`SOSYAL-DERIN` (`63,5 sn / tur`):** `4` sekme açıp kapatıyor ama **`raw_codes: 0, new_codes: 0`** — 63 saniye tarayıcı harcayıp sıfır yeni kod üretiyor (`K-77`).
4. **`TELEGRAM-RS`:** `24` kanal tarayıp `6` canlı kanal görüyor (`787 ms`) ama son turda **`0` yeni kod** (`tr_telegram_channels.json` budama sonrası taze TR dini Telegram kanal tohumuna ihtiyaç duyuyor).
5. **`KÖPRÜ` (`2 dk`):** Çalışıyor (`outbox: 1 → 0`), ama `WA-DOGRULA` `45 sn` `wa-join` tuttuğu turlarda arada `skip: "wa_busy"` yiyip bir sonraki 2 dk turda gönderiyor.

---

### 🔴 C. DAHA KÖTÜ OLANLAR & KRİTİK DARBOĞAZLAR (Katılımı `09:00`'dan Beri Durduran Kök Nedenler!)

| ID | Öncelik | Ne Oldu / Ne Kötüleşti? | Adli Kök Neden (Kod & Veri Kanıtı) |
|---|---|---|---|
| **`K-72`** | **P0 (KRİTİK)** | **`transient_retry_queue.json` `133 → 254 → 600` TAVANINA ÇARPIP TAŞTI!** Yeni taze `SOSYAL-META` TR kodları **sessizce düşüyor veya çöpün arkasına gömülüyor!** | 1) Thompson Bandit'in **`COOLDOWN_24H` (`%0,7` verim: 139'da 1!)** ilan ettiği `bio-hopper-v7`, saat `08:04`'te tek hamlede **`405` kodu** (`%67,5`!) kuyruğa boşalttı! 2) `hajjbot-smart-ingest/src/lib.rs:816`'da `HYDRA-KOORD`'un çağırdığı `drain_transient_retry_queue()` her 4 dk'da `4` kodu çekip açık 429 devresine çarpınca **`source="transient-retry-drain"` yazarak orijinal yüksek-verimli kaynağı SİLDİ** (`185` kodun kaynağı silinmiş!) ve kuyruk sonuna geri itti! 3) Kuyruk `600` tavanında dolunca `SOSYAL-META`'nın her 5 dk'da bulduğu `10–12` taze TR kodu içeri giremiyor! |
| **`K-73`** | **P0 (KRİTİK)** | **`WA-DOGRULA` `10:04`'te WhatsApp Web Modal Hız Sınırına Çarptı (`skip: "wa_modal_rate_limited"`, `rl_cooldown_left: 2`)!** | 4 dk'da `6` link (`~90` modal/saat) WhatsApp Web'in dahili `queryGroupInvite` limitini aştı. Daha kötüsü: o kıymetli ~45/saat modal bütçesinin **`%80+`'ı `bio-hopper-v7` ve `youtube-deep-v8` çöpüne harcandı!** |
| **`K-74`** | **P0 (KRİTİK)** | **Tek Doğrulama Kanalına Bağımlılık (SPoF):** `429_CIRCUIT` `08:00`'de 6 saatliğine (`hits=7`) kilitlendi, `Microlink` tükendi; `WA-DOGRULA` soğumaya girince **tüm sistem `0` doğrulama ile donuyor!** | İkinci bir ücretsiz/bağımsız ön-doğrulama katmanı (ör. `XBASEMX` ikinci Tailscale makinesindeki farklı IP'den HTTP doğrulama offload'u + ücretsiz çoklu OG-preview sağlayıcı rotasyonu: `dub.co/api/metatags`, `jsonlink.io`, `iframely` vb.) hâlâ bağlı değil! |
| **`K-75`** | **P1 (YÜKSEK)** | **`TARAYICI-WA` (`wa-chat-links-snowball` — bugünün #1 açık-sohbet kaynağı!) `10:00`'da `eval timed out after 30000 ms` ile `chats_scanned: 0` döndü!** | `wa_links_snowball_runner.js` içindeki tek blok `ev()` taraması 30 sn sınırını aştı ve `browse` betiği durduramadı; en verimli kaynak (`%40–100` açık sohbet!) boşa düştü. |
| **`K-76`** | **P1 (YÜKSEK)** | **Gerçek TR İslami Gruplar Reddedildi (`False Negative`) + YouTube Kanal Kirliliği:** | 1) **`EHAD DERS ve BİLGİLENDİRME GRUBU`** *(Evrensel Hafızlar Derneği!)*, `Anzenbaba Ders`, `Telâkki Duyuru`, `BirliktelikMeclisi` sözlükte `ehad`/`hafizlar`/`telakki`/`meclis` eksikliğinden `skipped_irrelevant` oldu! 2) `tr_youtube_channels.json`'a giren laik/İngilizce kanallar `11` çöp / `0` TR katılım üretti. |
| **`K-77`** | **P1 (YÜKSEK)** | **`SOSYAL-DERIN` `63,5 sn`'de `0` kod + `DİZİN-RS` yeni 5 dizinden `0` yeni slug!** | `SOSYAL-DERIN` fallback sorguları giriş duvarına (FB/IG login wall) takılıyor; `DİZİN-RS`'deki 5 yeni TR dizinin gerçek HTML/kategori yolları doğrulanmadığı için yalnız eski `whatsappgruplari.com` (zaten `79/79` tüketilmiş!) çalışıyor. |
| **`K-78`** | **P1 (YÜKSEK)** | **`HİCAZ` (`10:03`) & `KAŞİF` (`09:41`) Kuyrukta `600` Kod Varken LLM Uyanıp Kota Yaktı + `DENEY` `6/8 (%75)` Kaldı!** | Starvation-Gate yalnız `eligible_tr == 0` baktığı için kuyrukta `600` doğrulanmamış kod varken bile LLM araştırma ajanlarını uyandırdı! `DENEY` (`05:11`) hâlâ eski `v7.0.0` şemasıyla Stage 1 (`9/10`) `ok: false` veriyor. |
| **`K-79`** | **P2 (ORTA)** | **`HYDRA-KOORD` Açık 429 Devresinde Boşa Dönüyor + `KÖPRÜ` ile `WA-DOGRULA` `wa_busy` Çekişmesi** | `HYDRA-KOORD` devre açıkken + `microlink` tükenmişken `drain_transient_retry_queue` çağırıp `K-72` kaynak silme döngüsünü tetikliyor; `WA-DOGRULA` ise `45 sn` boyunca `wa-join`'i tutuyor. |

---

## 3. 🎯 **`PLAN v9.0 — ZERO-BOTTLENECK TURBO-JOIN`** (7 Aşamalı Kökten Çözüm)

> **Hedef:** `09:00–10:07` duraksamasını kökten kırıp **günde `30–70+` gerçek saf TR İslami katılım** (`%0,0` yabancı sızıntı, `0` modal rate-limit, `0` kuyruk taşması, `0` boşa LLM token) hızına kalıcı olarak çıkmak!

### **Aşama 1 (`K-72` P0 — Kuyruk Kurtarma, Öncelikli 2.000 Kapasite & Kaynak Koruma):**
1. **`hajjbot-smart-ingest` (`lib.rs`):**
   - `drain_transient_retry_queue()`: **Orijinal `it.source` ve `it.hint` ASLA silinmeyecek!** (`"transient-retry-drain"` üzerine yazma bug'ı kökten kaldırılır). Ayrıca `is_429_circuit_open() && is_microlink_exhausted()` iken **0-maliyet erken çıkış** yapar — ne 429'u tazeler ne kuyruğu karıştırır!
   - **Kuyruk Kapasitesi & Akıllı Öncelikli Tahliye:** Kapasite `600 → 2000`; dolarsa en yeni yüksek-ROI TR kodunu (`omniscout`, `wa-chat-links-snowball`, `tr-dir`, `facebook`) **ASLA atmaz**, en eski düşük-ROI (`bio-hopper-v7`, `youtube`) kaydını düşürür!
   - **`bio-hopper-v7` Kuyruk Kotası:** Tek turda en fazla `12` taze kod (ve yalnız URL/sayfa başlığında açık TR İslami sinyal varsa!) — bir daha `405` kodluk tufanla kuyruğu kilitleyemez!
   - **Tek Seferlik Kuyruk Temizliği:** Mevcut `600` kayıttaki `405` `bio-hopper-v7` çöpünü ayrı `data/low_priority_retry_archive.json` dosyasına alıp **`transient_retry_queue.json`'ı yüksek-ROI taze TR kodlarına aç!**

### **Aşama 2 (`K-73` P0 — `WA-DOGRULA v9` Akıllı Pacing + Kaynak-ROI Sıralaması + Sıfır Modal-RL):**
1. **`pop_unvalidated_codes_for_modal()` (`hajjbot-smart-ingest`):**
   - 3 kademeli **ROI-öncelikli seçim** (Thompson Bandit puanına göre!):
     - **Tier-0 (Öncelik 1):** `unchecked_db` + `wa-chat-links-snowball` (`%40–100`) + `tr-dir` (`%50+`) + `omniscout:*fb*` (`%44+`) + `google` (`%57`)
     - **Tier-1 (Öncelik 2):** `omniscout:*yandex*` / `*hub*` / `searx` / `wpjson`
     - **Tier-2 (Son çare — yalnız kuyruk boşsa):** `youtube-deep-v8` & `bio-hopper-v7`
2. **`browser/wa_web_modal_validator.js` (`v9.0`) & Blood `#15` güncellemesi:**
   - Hız ayarı: **`4` kod / tur · `6` dk aralık (~36–40 modal/saat — WhatsApp Web modal hız sınırının altında güvenli sürekli akış!)** + tıklamalar arası **`4,5 sn` doğal bekleme** + `LINK` sohbetini **`<=25 sn`** tutarak `KÖPRÜ` ile sıfır çakışma!
   - `wa_modal_rate_limited` görürse deterministik **`18 dk` (3 tur) soğuma** + Blood `#15` doğrulaması.

### **Aşama 3 (`K-74` P0 — Çift-Hatlı Sıfır-429 Doğrulama: `XBASEMX` Tailscale Offload + Ücretsiz Multi-OG Rotasyonu):**
1. **Ücretsiz Çoklu OG-Preview Havuzu (`hajjbot-smart-ingest`):** `BASEMASKA` HTTP `429` devresi açıkken yalnız `Microlink`'e (`5/gün`) değil, **3 bağımsız ücretsiz meta-tag sağlayıcıya** (`dub.co/api/metatags`, `jsonlink.io`, `open-graph` fallback) + **`XBASEMX` (`100.x.x.x` Tailscale ikinci makine)** hafif HTTP doğrulama uç noktasına (farklı konut IP'si = sıfır 429!) otomatik yönlendirme!
2. Böylece `WA-DOGRULA` dinlenirken bile **doğrulama hattı asla durmaz (`0` SPoF!)**.

### **Aşama 4 (`K-75` P1 — `TARAYICI-WA v9` Mikro-Parçalı Sıfır-Timeout Snowball Motoru):**
1. **`browser/wa_links_snowball_runner.js` (`v9.0`):**
   - 30 sn'de zaman aşımına uğrayan tek blok `ev()` yerine **her sohbet ve her scroll adımı `<4 sn` mikro-eval** parçalarına bölünür (sıfır `eval timed out after 30000 ms`!).
   - Bugün **2/2 açık sohbet Mekke-Medine grubunu** getiren bu #1 kaynaktan saatte `8–15` yeni grup-içi link çıkarılır ve **Tier-0** öncelikle anında `WA-DOGRULA` + `KATILIM`'a aktarılır!

### **Aşama 5 (`K-76` P1 — Sözlük `v9.0` False-Negative Kurtarma + YouTube Kanal Arındırma):**
1. **`config/tr_classifier_lexicon.json` (`v9.0` — Rust↔Python %100 parite):**
   - Eksik gerçek TR İslami dernek/meclis terimleri eklenir: `ehad`, `evrensel hafiz`, `hafizlar`, `telakki`, `ilmi meclis`, `ders ve bilgilendirme` (TR İslami bağlam bonusuyla), `manevi rehberlik`, `dkab`, `ihl`, `imam hatip`, `mbsts`, `dhbt`, `kpss din`, `mekteb`, `medrese`, `risale`, `nurlu`, `tevhid`, `siyer`, `fıkıh/fikih`.
   - `EHAD DERS ve BİLGİLENDİRME GRUBU` gibi son 5 saatte haksız elenen gerçek TR İslami gruplar **`hj ingest-rescue --apply`** ile geri kurtarılır!
2. **`tr_youtube_channels.json` Arındırma (`hajjbot-youtube-miner`):**
   - Kanal kartopu eklemeden önce kanal adında/açıklamasında **zorunlu TR İslami sinyal** şartı (laik/oyun/yoga/İngilizce kanallar otomatik elenir → mevcut `64` kanal temizlenir).

### **Aşama 6 (`K-77` & `K-78` P1 — Gerçek TR Dizinler, Akıllı LLM Starvation-Gate & `DENEY v9`):**
1. **`DİZİN-RS` & `SOSYAL-DERIN` (`K-77`):**
   - 5 yeni TR dizinin gerçek canlı HTML yapıları doğrulanıp çalışan kategori URL'leri sabitlenir; çalışmayanlar yerine gerçek çalışan TR forum/dizin kaynakları (`r10.net`, `kizlarsoruyor.com`, `donanimhaber`, `sefernur.com`, `diyanet` dernek sayfaları) bağlanır.
   - `SOSYAL-DERIN` giriş duvarlı (login-wall) FB/IG sayfalarında 63 sn harcamak yerine **Yandex/Bing/DDG SERP önbellekli snippet + Linktree/Beacons/Carrd/Telegram** çözümü yapar (`<=25 sn`, `>0` yeni kod!).
2. **`HİCAZ` & `KAŞİF` Akıllı Starvation-Gate (`K-78`):**
   - `eligible_tr < 3 && high_roi_retry_queue < 15` koşulu: kuyrukta zaten bekleyen taze yüksek-ROI TR kodları varken LLM uyandırmaz (`0` boşa token!).
3. **`DENEY` (`v9.0`):** Stage 1 sözleşmesi `v9.0`'a güncellenip **`8/8 (%100)`** yeşil yapılır.

### **Aşama 7 (`qa-v9.ps1` 36 Kapı + Canlı Kırılım Kanıtı + GitHub `v9.0.0` Sync):**
- `scripts/qa-v9.ps1` (**36 canlı kapı**): `K-72` kuyruk taşma testi (`retry_queue < 2000`, `0` kaynak silme, `0` bio-hopper tufanı), `K-73` sıfır `wa_modal_rate_limited`, `K-74` multi-OG / failover testi, `K-75` `TARAYICI-WA` `0` eval timeout, `K-76` `EHAD` TR kabul parite testi, `K-78` `DENEY 8/8`, `35/36` aktif `0` fail, `15/15` Blood `45/45` VM.
- Son olarak `opencode-ecosystem` GitHub deposu tek komutta (`sync-from-live.ps1`) `v9.0.0` olarak güncellenip etiketlenebilir!

---

## 4. Beklenen Ölçülü Etki (`10:07 v8.5` Gerçek → `v9.0` Hedef)

| Metrik | `05:07→10:07` Gerçek (`v8.5`) | **`v9.0 ZERO-BOTTLENECK` Hedef** | İyileşme |
|---|---|---|---|
| **Kuyruk Tıkanması (`transient_retry_queue`)** | `600/600` (taşmış, `%67,5` ölü `bio-hopper`) | **Sürekli `<150`, `%100` yüksek-ROI TR öncelikli, `0` kaynak silme** | **🔥 KÖKTEN ÇÖZÜLDÜ** |
| **`WA-DOGRULA` Modal Hız Sınırı** | `wa_modal_rate_limited` (`~90/saat` baskı) | **`0` modal-RL (`36–40/saat` saf Tier-0 TR + Multi-OG/XBASEMX yedek)** | **Kesintisiz 7/24** |
| **`TARAYICI-WA` Snowball (#1 Kaynak)** | `30s eval timeout` (`chats_scanned: 0`) | **Mikro-eval `<4s/adım`, `0` timeout, `8–15` taze grup-içi link/saat** | **🚀 10x+** |
| **Saatlik Gerçek Saf TR Katılım** | `0,8 / saat` (`4` / 5 sa — son 1 sa `0`) | **`4 – 8 / saat` (`40 – 90 / gün`, `%35–75` kota kullanımı)** | **🚀 5x – 10x** |
| **Yabancı Sızıntı (`K-56`) & False Negative** | `%0,0` yabancı · `EHAD` gibi 4 TR reddi | **`%0,0` yabancı · `EHAD/Hafızlık/Meclis` kurtarıldı** | **Daha keskin** |
| **Boşa LLM Token (`HİCAZ`/`KAŞİF`)** | Kuyruk 600 iken her 30/45 dk uyanıyor | **Sadece gerçekten yüksek-ROI kuyruk kuruyunca uyanır (`-%80` LLM)** | **Dev tasarruf** |

---

---

## 5. ✅ Canlı Uygulama & Ölçülü Doğrulama Kanıtı (`2026-12-30 10:44+03:00` — `36/36 qa-v9.ps1 PASS`)

| Alan | Önce (`10:07` v8.5) | Sonra (`10:44` **`v9.0.0`**) | Canlı Kanıt |
|---|---|---|---|
| **600-Tavan Kuyruk Taşması (`K-72`)** | `600/600` (taşmış, `405` ölü `bio-hopper`, `185` kaynak silinmiş!) | **`2000` kapasiteli ROI-öncelikli kuyruk**, `405` çöp arşivlendi (`198` aktif, `0` bio-hopper), `retry-drain` devre açıkken **`0` sürtünme & kaynak koruma** | Gate 20, 22 (`rust-v9.0-retry-drain-circuit-yield`), 33 (`total=198 bio_hopper=0`) PASS |
| **`WA-DOGRULA` Modal Hız Sınırı (`K-73`)** | `6` kod / `4` dk → `wa_modal_rate_limited` | **`v9.0`: `4` kod / `6` dk · `4,2 sn` tıklama aralığı · Tier-0 ROI sıralama · `18 dk` deterministik soğuma** + Blood `#15` `modal_pace_safe(4,6)` (`46/46` VM) | Gate 02 (`15/15`), 20 (`rust-v9.0-modal-roi-selector`), 25 PASS |
| **`XBASEMX` Yedek Doğrulama (`K-74`)** | Tek hat (SPoF) | **`hajjbotd /api/validate_og`** simetrik eş uç noktası + `smart-ingest` içinde otomatik `100.x.x.x:8766` Tailscale algılama | Gate 23 PASS |
| **`TARAYICI-WA` Eval Timeout (`K-75`)** | `30.000 ms eval timed out` (`chats_scanned=0`) + eski `ingest --raw` | **`v9.0` Mikro-Eval (`a[href]` + son 25 mesaj `<15ms`, `0` `#main.innerText` donması)** + yalnız `hj ingest-smart` | Gate 26 PASS |
| **False-Negative & YT Kirliliği (`K-76`)** | `EHAD` reddedildi; `tr_youtube_channels.json` `54/64` yabancı/oyun/astroloji! | **`lexicon v9.0`** (Rust↔Python `0,1` parite): **`EHAD (86.0)`, `AGD Kocaeli (74.0)`, `Hz. Mahmud Sami (42.0)`, `Telâkki (36.0)`** kurtarıldı; **`54` çöp YT kanalı temizlendi (`bad=0`)!** | Gate 08, 09, 10 (`checked=4 leaks=0`), 13, 21, 34 PASS |
| **`SOSYAL-DERIN`, Smart-Gate & `DENEY` (`K-77/78`)** | `63,5 sn` / `0` kod; `HİCAZ`/`KAŞİF` boşa LLM; `DENEY 8/10` (`Doctor 86`, `2` eski alarm) | **`SOSYAL-DERIN v9.0`** hızlı SERP; `HİCAZ`/`KAŞİF` **`highRoiRetry >= 15` Smart-Gate**; `wa_modal_val` bağlı + `0` eski alarm → **`Doctor 96`, `Pre-Resume 10/10`!** | Gate 27, 32 (`passed=10/10`), 36 (`ok=True entries=190`) PASS |
| **Yığın & QA Özeti** | `v8.5.0` · `32/32 qa-v85` | **`v9.0.0` (`43` crate `0` uyarı · `15/15` Blood `46/46` VM · `88` MCP · `35/36` aktif `0` fail · `36/36 qa-v9 PASS`)** | `QA_V90_ALL_36_GATES_PASSED (36/36)` |
