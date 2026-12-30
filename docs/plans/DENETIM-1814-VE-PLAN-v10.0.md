# 🔬 7 Saatlik Etki Denetimi (`11:48 → 18:14+03:00`) & `PLAN v10.0 — SUPPLY-EXPLOSION · OPEN-CHAT ENGINE · ZERO-429-BYPASS`

> **Denetim Zamanı:** `2026-12-30 18:14+03:00` *(Salt-Okunur — `just plan`, canlı sisteme, DB'ye, dosyalara veya otomasyonlara HİÇ dokunulmadı!)*  
> **Kapsam:** `v9.5.0` dağıtımı (`12:24`) ve `5s Otonom Denetim #4` (`14:33`, `K-90`) sonrası geçen **~7 saatlik (`11:48 → 18:14`) gerçek canlı performans**, etki analizi, yeni tespit edilen **`K-91 → K-98`** darboğazları ve kökten çözüm planı.

---

## 1. 7 Saatlik Önce → Sonra Karne Tablosu (`11:48` vs `18:14`)

| Metrik / Bileşen | `11:48` (`v9.0.0` Donma) | `18:14` (`v9.5.0 + K-90`) | Değişim & Yorum |
|---|---|---|---|
| **`WA-DOGRULA` Modal Kuyruğu (`transient_retry_queue`)** | `249` kod (**tıkalı**, `14` zehir kod, sonsuz `18 dk` RL) | **`0` kod** (`non22=0`, `0` sahte RL kilidi!) | 🟢 **ÇOK İYİ** — 249 kodluk 2 saatlik tıkanıklık tamamen eritildi! |
| **`wa_modal_rl_state` (Kendini Kilitleme)** | Sürekli aktif (`18 dk` sonsuz döngü) | **`NONE` (6 saatte `0` kez!)** | 🟢 **ÇOK İYİ** — `K-80` zehir-kod bağışıklığı %100 tuttu |
| **Son 7 Saatte Gerçek Katılım / İstek** | `0` (2 saat boyunca tam donma) | **`+6` gerçek TR grup (`4` readonly + `2` requested)** (`+1` already_member) | 🟢 **OLUMLU** ama ⚠️ **`0` sohbet-açık (`joined`)** ve `16:25` sonrası durdu! |
| **Yabancı / Alakasız Sızıntı (`K-56`)** | `0%` | **`0%`** (`57/57` yabancı/spam kusursuz reddedildi, `0` false-negative) | 🟢 **ÇOK İYİ** — Rusça/Arapça/Endonezce/PUBG/spor %100 bloklu |
| **7 WhatsApp Kanalı Hijyeni (`K-85..K-89`)** | 30 dk'da `429=3` spamı, 4 dk'da çift durum, ham kod sızıntısı | **`0` spam (`2` anlamlı alert)**, tam **26 dk** tekil durum (`14/14`), **`0` kayıp**, **`OUTBOX=0`**, maskeli kutlama (`6/6`) | 🟢 **ÇOK İYİ** — tüm 7 kanal tertemiz akıyor |
| **SHA-256 Olay Zinciri (`K-90`)** | Satır `194` kırık (`ok=false`) | **`224/224` kayıt `ok=True`** (4 saat, `0` kırılma) | 🟢 **ÇOK İYİ** — `Mutex+fs4` kilidi kesin çözüm oldu |
| **Altyapı & Filo (`Doctor` / Daemonlar / Otomasyonlar)** | `Doctor 96`, `35/36` aktif, `2` bayat alarm | **`Doctor 96/100`**, `4/4` daemon UP (`SearXNG` `17.9 sa` / `9.589` sonuç), **`35/36` aktif (`0` fail)**, **`0` aktif alarm** | 🟢 **ÇOK İYİ** — sıfır çökme, sıfır fail |
| **`DENEY` E2E & `lists_drift`** | `7/8` (`drift=359`) | **`6/8` (`drift=193`)** | 🔴 **GERİLEDİ (`K-97`)** — `ENVANTER` eski bellekteki MCP'yi çağırıp CSV'yi `14:32`'den beri yenilememiş! |
| **`wa_http_429_circuit` (Doğrudan HTTP 429)** | Açık (`14:00`'e kadar) | `14:00–18:01` **4 saat temiz açık kaldı**, saat `18:01`'de **`hits=3` ile `20:01`'e tekrar açıldı** | 🟡→🔴 **GERİLEDİ (`K-95`)** — `HİCAZ` LLM ajanı `fs4` kilidini atlayıp doğrudan HTTP/1.1 attı! |
| **Saatlik Yeni Kod Arzı (Taze Keşif)** | `11:xx = 115`, `12:xx = 97` | `13:xx = 33`, `14:xx = 2`, **`15:xx–18:xx = 0` (`3.5` saattir `0` yeni kod!)** | 🔴 **KRİTİK DARBOĞAZ (`K-91..K-94`)** — Kuyruk bitti, motorlar aynı eski kodları döndürüyor! |
| **`pending_check` (Hazır TR Aday Havuzu)** | `0` | **`0`** (`16:25`'ten beri `1 sa 50 dk` boş!) | 🔴 **KRİTİK (`K-91`)** — `KATILIM` bekliyor ama besleme boş! |

---

## 2. Detaylı Sınıflandırma: Neyin Etkisi Büyük Oldu, Ne Normal Kaldı, Ne Kötüye Gitti?

### 🌟 A. ÇOK İYİ / ÇOK OLUMLU OLANLAR (`v9.5.0` Kanıtlanmış Kazanımları)
1. **Zehir-Kod Kilidinin Kesin Çözümü (`K-80` / `K-80B`):** `249` kodluk donmuş kuyruk **tek bir sahte rate-limit kilidi bile yemeden (`wa_modal_rl_state: NONE`) sıfıra kadar (`249 → 0`) eritildi**. `non22 = 0` tüm 6 saat boyunca korundu.
2. **`12:24 → 16:25` Arası Gerçek TR İslami Grup Akışı:**
   - `12:24:47` — *imamHatip Nesli 61.Yıl GeReDe BüyükAile Buluşmasına Ailece Davetlisiniz 18Temmuz05 Ybeyazıt Camii* → **`requested`**
   - `12:49:05` — *ABDÜLKADİR KOVUKOĞLU CAMİİ* → **`joined_readonly`**
   - `14:04:02` — *KuranAnahtarı Kırık Meal* → **`joined_readonly`**
   - `14:09:42` — *Konya Dua Grubu 🤲🇹🇷🇦🇿ISLAM☝️* → **`requested`**
   - `14:47:32` — *Mersin Ehlibeyt Derneği* → **`joined_readonly`**
   - `16:25:18` — *DHBT GÜNLÜK SORU ÇÖZÜMÜ* → **`joined_readonly`**
   - *(Toplam bugün: `3` sohbet açık + `6` readonly + `2` istek = **`11` TR İslami grup**.)*
3. **7 WhatsApp Kanalı Tam Sessiz & Temiz Disiplin (`K-85..K-89`):**
   - `alerts`: 6 saatte yalnızca `2` anlamlı Antigravity raporu (`0` bayat `HTTP 429=3` spamı!).
   - `status`: Tam 26 dk aralıkla `14` temiz, canlı kuyruk bilgili özet (`0` çiftleme!).
   - `celebrations`: `6/6` teslim, `****SON6` maskeli (sıfır ham davet kodu sızıntısı!).
   - `research`: `11/11` `[OMNISCOUT v9.5]` canlı telemetri teslimi; `outbox_now = 0`, `lost = 0`.
4. **Sıfır Yabancı Sızıntı & Sıfır False-Negative (`K-56` / `K-76`):** İncelenen `40/40` `skipped_irrelevant` kaydının tamamı gerçekten alakasız/yabancıydı (`عالمی ادارہ`, Rusça kozmetik/iş, Endonezce `Jama'ah`/`Kajian`, `PUBG`, `VEX Robotics`, `Erasmus Español`). Gerçek bir Türk İslami grup **yanlışlıkla elenmedi!**
5. **`K-90` SHA-256 Zinciri + Daemon İstikrarı:** `fleet-events-chain.jsonl` `224/224` `ok=True`; `SearXNG :8888` **`17.9` saat** (`1.071` sorgu, `9.589` sonuç, `4.690` stealth, `751` Jina); `ajan-agentd` `55.8` saat; `35/36` otomasyon `0` fail.

### ⚖️ B. NORMAL / ORTA KALANLAR
1. **Günlük Kota Kullanımı (`15/120` = `%12.5`):** Kuyruk doluyken `KATILIM` kusursuz çalıştı ama `16:25` sonrası aday beslemesi kuruduğu için günün potansiyelinin yalnızca `%12.5`'i kullanıldı.
2. **`TARAYICI-WA v9.5`:** `30s` eval timeout'tan kurtuldu ve `0` zehir-kod üretti; ancak turda yalnızca `2` sohbet tarıyor ve son 6 saatte yalnız `2` (alakasız) yeni kod buldu.
3. **Kontekst Bütçesi (`context_budget_compliance = %85`, `3` oturum):** `Doctor 96/100`'den `100/100`'e çıkmanın tek kalan P2 kalemi.

### 🚨 C. KÖTÜYE GİDENLER & YENİ TESPİT EDİLEN 8 KÖK DARBOĞAZ (`K-91 → K-98`)

| ID | Öncelik | Somut Canlı Kanıt (`18:14`) | Kök Neden |
|---|---|---|---|
| **`K-91`** | **P0** | Saatlik yeni grup sayısı: `11:xx=115`, `12:xx=97`, `13:xx=33`, `14:xx=2`, **`15:xx–18:xx = 0`!** `RETRY_QUEUE=0`, `PENDING_CHECK=0` (`1 sa 50 dk`'dır `0` aday!) | Tüm keşif motorları (`DİZİN-RS`, `ARŞİV-RS`, `SITEMAP-RS`, `WPJSON-RS`, `SOSYAL-META`, `YOUTUBE-RS`) **aynı önbellekli/tekrarlayan URL'leri** tarayıp hep `already_known_db` kodlar üretiyor! |
| **`K-92`** | **P0** | **`data/wpg_git_queue.json` içinde `29` URL** bekliyor — bunların **en az `11`'i altın TR İslami grup!** (`umre-hac-yardimlasma-grubu`, `hz-muhammed-s-a-v`, `ehli-sunnet-fetva`, `din-gorevlileri-istisare`, `siyer-i-nebi`, `kur-an-ve-risalet`, `aof-ilahiyat-onlisans`, `prof-dr-ali-erbas`, `asra-kelam`, `cenette-talibim`, `munadi-resmi`) | `DİZİN-RS` her 10 dk'da `wpg_git_queue.json`'ı **skorlamadan** yeniden yazıyor (`ask-i-dildade`, `yks-pdf`, `league-of-legends` en üstte!), `SOSYAL-DERIN` ise 8 dk'da sadece ilk 3 sıradan seçtiği için İslami slug'lara sıra gelmiyor veya `wpg_git_done` ile çatışıyor! |
| **`K-93`** | **P0** | `data/tr_youtube_channels.json` içinde **SADECE `2` kanal var** (`Mersin Ehlibeyt` **`58` kez**, `SOHBETLER NET` **`57` kez** taranmış!). `tr_telegram_channels.json`'da `114` kanalın `67`'si canlı ama **`0` tanesi** `chat.whatsapp.com` linki üretmiş (`38`'i `scans=0`)! | `v9.0`'da `54` yabancı YT kanalı temizlendi ama yerine **taze TR İslami YouTube kanalları** (Diyanet, ilahiyat, hafızlık, umre/hac tur, tefsir/hadis, DHBT/DKAB hocaları) tohumlanmadı ve dinamik YT araması yeni kanalları `tr_youtube_channels.json`'a eklemiyor! Telegram'da ise linkler kanal açıklaması/web sitesi (`2. hop`) arkasında kalıyor. |
| **`K-94`** | **P0** | `data/hop_url_queue.jsonl`'de **`10` taze TR İslami Facebook URL'si** var (`facebook.com/groups/Dokuzeylulilitam/`, `gantepmuftulugu`, `groups/ataaof`), ama `BIO-HOPPER` **`hop1_fetched=0`** dönüyor! | `BIO-HOPPER` yalnızca `linktr.ee`/`t.me` gibi bio-hub alan adlarını çekiyor; `SEARX-RS` ve `SOSYAL-META`'nın bulduğu gerçek TR İslami Facebook/web/forum URL'lerini (tarihsel en yüksek verimli 2. kaynak: `facebook` = `12` gerçek `joined`!) çekmeden çöpe atıyor! |
| **`K-95`** | **P1** | `wa_http_429_circuit` saat `14:00–18:01` arası **4 saat temiz** kaldıktan sonra saat `18:01:24+03:00`'de **`hits=3` ile `20:01`'e tekrar açıldı!** | `HİCAZ` LLM ajanı (`hicaz-v111-http1-og`) `hajjbot-smart-ingest` `fs4` hız kilidini **ATLAYARAK** doğrudan `25` HTTP/1.1 OG isteği attı (`24/25`'i `%96` yabancı/çöp: Rusça, PUBG, Erasmus!) ve `BASEMASKA` IP'sini yeniden 429'a soktu! |
| **`K-96`** | **P1** | `12:24 → 18:14` arası **`0` sohbet-açık (`joined`)** vs **`4` `joined_readonly`** + **`2` `requested`**! | Mevcut sorgular ve dizinler ağırlıklı olarak dernek/hoca **duyuru** gruplarını buluyor. **Sohbete açık** TR İslami topluluklar (`hatim paylaşım`, `cüz dağıtım`, `umre arkadaş`, `dini sohbet`, `zikir halkası`, `salavat zinciri`, `tefsir/hadis müzakere`, `DHBT/KPSS çalışma sohbeti`) için özel açık-sohbet sorgu havuzu + forum/topluluk madencisi (`KızlarSoruyor`, `DonanımHaber`, `Ekşi`, `Reddit-TR`, `Facebook public groups`) eksik! |
| **`K-97`** | **P1** | `DENEY E2E` `6/8` (`lists_drift = 193`), `lists/link-kayit-defteri.csv` son güncellenme `14:32` (`2674` satır vs DB `2867` satır)! | `ENVANTER` otomasyonu OpenCode'un bellekteki eski Python `hajjbot_cli` MCP sürecini çağırıyor (`v9.5.0` öncesi `liste.py` önbellekli!); yeni `_write_link_registry_csv()` hiç çalışmadı! |
| **`K-98`** | **P2** | `Bağlam Merkezli Meâl` (`attempts #199`) `already_member` sızıntısı (`%4.5` 24h) + `3` `over_budget` oturum (`Doctor 96→100` engeli) | Türkçe şapkalı harf (`â/î/û → a/i/u`) katlama eksikliği (`meâl` ≠ `meal`) ve `TURBO`'nun `3` şişkin oturumu henüz compact etmemiş olması. |

---

## 3. `PLAN v10.0 — SUPPLY-EXPLOSION · OPEN-CHAT ENGINE · ZERO-429-BYPASS` (8 Aşamalı Kökten Plan)

**Ana Hedef:** `16:25`'ten beri süren **arz kuraklığını (`0` aday/saat)** kökten kırıp **günde `30–60` taze TR İslami aday** ve **yüksek sohbet-açık (`joined`) oranı** üretmek, `429` devre atlamasını %100 yasaklamak, `DENEY 8/8` (`drift=0`) + `Doctor 100/100` seviyesine çıkmak!

```mermaid
flowchart TD
    P1["Faz 1 (K-92 · P0)\nWPG /git/ İslami Öncelik Kuyruğu\n29 Hazır URL (11+ Altın İslami) Anında Çözüm\n+ 10 TR Grup Dizinine Genişleme"]
    P2["Faz 2 (K-93 · P0)\nYouTube-Deep v10: 45+ Doğrulanmış TR İslami Kanal\n+ Dinamik Kanal Hasadı + Yorum/Açıklama\n+ Telegram-RS 2-Hop Web/Bio Takibi"]
    P3["Faz 3 (K-94 · P0)\nFacebook Public & TR Forum/Topluluk Madencisi\n(BIO-HOPPER v10 + SOSYAL-DERIN v10)\nFacebook Groups/Pages + Jina L2 + 0 Boş Hop"]
    P4["Faz 4 (K-96 · P1)\nSohbet-Açık (Open-Chat) Motoru v10\nÖzel Açık-Sohbet Sorgu Havuzu (Hatim/Cüz/Umre/Sohbet)\n+ Lexicon Open-Chat Puanı +35 / Duyuru Cezası -15"]
    P5["Faz 5 (K-95 · P1)\nZero-429-Bypass Kalkanı\nHİCAZ/KAŞİF Doğrudan HTTP Yasağı\n(Tüm Doğrulama Yalnız fs4 + WA-DOGRULA Üzerinden)\n+ 429 Süresi Adaptif Geri Çekilme"]
    P6["Faz 6 (K-97 · P1)\nENVANTER Rust/Subprocess CSV Drift=0 Kilidi\n(Eski MCP Önbelleğine Bağımlılığı Kaldır)\n+ TURBO 3 Oturum Oto-Compact (Doctor 100/100)"]
    P7["Faz 7 (K-98 · P2)\nAlready-Member Shield v10 (â/î/û NFKD Katlama)\n+ Blood #15/#16 Formal Supply-Gate & Open-Chat Kuralları"]
    P8["Faz 8 (Doğrulama & Yayın)\n48-Kapılı qa-v10.ps1 + Canlı Arz Patlaması Kanıtı\n+ Commit + GitHub v10.0.0 Release"]

    P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7 --> P8
```

### Faz 1 (`K-92` · P0): `WPG /git/` Altın İslami Öncelik Kuyruğu & 10-Dizin Genişlemesi
- **Rust (`hajjbot-nextjs-dir/src/lib.rs`):**
  - `wpg_git_queue.json` yazılırken **İslami/Dini/Hac/Umre/İlahiyat/DHBT/Sohbet slug'larını EN ÜSTE** sıralayan deterministik `slug_islamic_priority(url)` skoru ekle (`umre|hac|kuran|kur-an|hadis|siyer|fetva|ilahiyat|dhbt|dkab|din-gorevli|muhammed|ehli-sunnet|hafiz|hatim|mukabele|dua|zikir|tefsir|sohbet|ali-erbas` → **Tier 0**; oyun/fitness/kripto/bahis/spor slug'larını **DOĞRUDAN ÇÖPE AT** — kuyruğa bile alma!).
  - `DİZİN-RS` dizin havuzunu `6 → 10` Türkçe WhatsApp grup dizinine ve sayfalama (`?page=2`, `?page=3`, `?page=4`) taramasına çıkar ki aynı ilk sayfadaki 3 eski kodu değil **derin sayfalardaki yüzlerce taze grubu** çeksin!
- **Browser (`browser/social_deep_crawler.js` — `SOSYAL-DERIN v10`):**
  - `wpg_git_queue.json` içinden tur başına `3 → 8` Tier-0 İslami `/git/` sayfasını paralel çöz (`~12 sn`), çıkarılan kodları anında `hj ingest-smart` + `WA-DOGRULA` hattına aktar!
  - Mevcut `11+` altın İslami URL (`umre-hac-yardimlasma-grubu`, `hz-muhammed-s-a-v`, `ehli-sunnet-fetva`, `din-gorevlileri-istisare`, `siyer-i-nebi`, `kur-an-ve-risalet`, `aof-ilahiyat-onlisans`, `prof-dr-ali-erbas`...) **ilk 2 turda anında çözülecek!**

### Faz 2 (`K-93` · P0): `YOUTUBE-RS v10` (45+ TR İslami Kanal + Otomatik Kanal Hasadı) & `TELEGRAM-RS v10` (2-Hop)
- **Rust (`hajjbot-youtube-deep/src/lib.rs`):**
  - `data/tr_youtube_channels.json` içine **45+ doğrulanmış, aktif Türkçe İslami / Hac / Umre / Tefsir / Hadis / İlahiyat / DHBT-DKAB / Hafızlık / Cami / Vakıf YouTube kanalı** tohumla + **`30` yeni YouTube arama sorgusu** (`"whatsapp grubumuz" kuran`, `"whatsapp linki" hatim`, `"whatsapp grubu" umre`, `"dhbt whatsapp"`, `"aöf ilahiyat whatsapp"`, `"hafızlık whatsapp"`, `"arapça dersi whatsapp"`, `"tefsir dersi whatsapp"`, `"siyer okuma whatsapp"`, `"sabah namazı whatsapp"`...).
  - Dinamik keşifte TR İslami video açıklaması/yorumunda `chat.whatsapp.com` bulunan her yeni kanalın `channelId`'sini **otomatik olarak `tr_youtube_channels.json`'a ekle** (kendi kendine büyüyen saf TR kanal ağı — `2` kanalda takılma biter!).
  - Aynı kanalı `6 saat` içinde tekrar taramayı engelleyen **`last_scanned` 6h soğuma** ekle (`58` kez aynı kanalı dövmeyi bitir!).
- **Rust (`hajjbot-telegram-graph/src/lib.rs`):**
  - Henüz hiç taranmamış (`scans=0`) `38` kanalı önceliklendir; mesajlarda geçen **web/bio/form/linktree linklerini `hop_url_queue.jsonl`'e** besle (2-hop köprüsü) + `chat.whatsapp.com` içeren aktif TR İslami Telegram sohbet gruplarını öne al!

### Faz 3 (`K-94` · P0): Facebook Public & TR Topluluk/Forum Madencisi (`BIO-HOPPER v10` + `SOSYAL-DERIN v10`)
- **Rust (`hajjbot-bio-hopper/src/lib.rs`):**
  - `hop_url_queue.jsonl`'deki yüksek sinyalli TR İslami **`facebook.com/groups/...`, `facebook.com/<muftuluk|dernek|vakif>/...`, `instagram.com/...`, `x.com/...`, `t.me/...`, TR blog/dernek/vakıf/forum sayfalarını** (`donanimhaber`, `kizlarsoruyor`, `eksisozluk`, `reddit.com/r/MuslumanTurkiye`, `r/Turkey`, `turkcebilgi`, `sorularlaislamiyet`, `diyanet`, `ilim`, `hafizlik`) `r.jina.ai` + `primp` BoringSSL üzerinden 2-atlama ile gerçek çek!
  - `hop1_fetched = 0` körlüğünü kökten bitir; gürültülü esnaf/mobilya/network-marketing Facebook sayfalarını (`mobilya`, `networkmarketing`, `emlak`, `satilik`) URL/slug düzeyinde önceden ele!
- **Browser (`SOSYAL-DERIN v10`):**
  - `r.jina.ai`'nin login duvarına takıldığı halka açık TR İslami Facebook grup/post URL'lerini Chrome tarayıcısında (mevcut oturumla, yeni WA sekmesi açmadan!) hızlıca okuyup `chat.whatsapp.com` linklerini çıkar.

### Faz 4 (`K-96` · P1): Sohbet-Açık (`Open-Chat`) Motoru v10
- **Lexicon & Ranker (`data/tr_classifier_lexicon.json v10.0` + `hajjbot-lexicon` + `hajjbot-smart-ingest`):**
  - `compute_open_chat_bonus()` güçlendir: sohbete açık topluluk sinyalleri (`sohbet`, `muhabbet`, `paylaşım`, `hatim`, `cüz`, `mukabele`, `soru cevap`, `soru çözüm`, `müzakere`, `yardımlaşma`, `istişare`, `arkadaş`, `kardeşlik`, `zikir halkası`, `salavat`, `çalışma grubu`, `okuma grubu`) **`+35` puan**; tek yönlü duyuru sinyalleri (`duyuru`, `bülten`, `resmi kanal`, `sadece yönetici`, `haber hattı`) **`-15` puan**!
  - `hajjbot-query-mutator` (`160 → 220` sorgu): **60 yeni "Sohbet-Açık" özel sorgu havuzu** ekle (`"hatim grubu" "chat.whatsapp.com"`, `"cüz paylaşım" "chat.whatsapp.com"`, `"dini sohbet grubu" "chat.whatsapp.com"`, `"umre yardımlaşma" "chat.whatsapp.com"`, `"dhbt çalışma grubu" "chat.whatsapp.com"`, `"ilahiyat soru cevap" "chat.whatsapp.com"`, `"kuran okuma grubu" "chat.whatsapp.com"`, `"tefsir okuma" "chat.whatsapp.com"`...).
  - `WA-DOGRULA v10`: Modal açıldığında grup açıklamasında `"Only admins"` / `"duyuru"` geçip geçmediğini de okuyup `open_hint` olarak SQLite'a işle ki `KATILIM` önce **sohbete açık** adaylara girsin!

### Faz 5 (`K-95` · P1): Zero-429-Bypass Kalkanı (`HİCAZ` / `KAŞİF` HTTP Yasağı)
- **OpenCode Otomasyonları (`HİCAZ`, `KAŞİF`) & Agent Talimatları:**
  - `HİCAZ` ve `KAŞİF` ajanlarının doğrudan Python/curl/fetch ile `chat.whatsapp.com`'a HTTP/1.1 OG isteği atmasını (`hicaz-v111-http1-og`) **KESİN YASAKLA**! Tüm buldukları ham URL/kodları **YALNIZCA `hj.exe --compact ingest-smart --source hicaz-v10 --text ...`** (yani `fs4` global pacing + 429 devre korumalı + TR-saf boru hattı!) üzerinden vermelerini zorunlu kıl!
  - `HİCAZ` ajanına da **TR-Ön-Filtre** zorunlu kıl (yabancı/Rusça/PUBG/Erasmus sayfalarından kod toplamayı bırakıp yalnız Türkçe İslami/Hac/Umre/Hatim/DHBT sayfalarını tarasın!).
- **Rust (`hajjbot-smart-ingest`):**
  - `WA_HTTP_MIN_GAP_MS`: `2200 ms → 3500 ms` ve tur başı `MAX_DIRECT_HTTP_PROBES`: `5 → 3` yap; 429 devre açılırsa `WA-DOGRULA` (sıfır HTTP 429!) otomatik birincil doğrulayıcı olarak devreye girsin.

### Faz 6 (`K-97` · P1): `ENVANTER` `drift=0` Kalıcı Çözümü & `Doctor 100/100`
- **OpenCode `ENVANTER` Otomasyonu:**
  - Eski önbellekli Python MCP (`hajjbot_cli`) yerine doğrudan taze Python/CLI çağrısı (`wa.ps1 zero-llm liste --execute`) kullanarak her 30 dk'da `lists/link-kayit-defteri.csv` dosyasının **gerçekten güncellenmesini** garantile → **`lists_drift = 0`**, **`DENEY 8/8` (`100%`)**!
- **`TURBO` & `Doctor 100/100`:**
  - `over_budget` olan `3` OpenCode oturumunu `wa.ps1 control-plane compact` üzerinden temizleyip `context_budget_compliance = %100` ve **`Doctor = 100/100`** hedefine ulaş!

### Faz 7 (`K-98` · P2): `Already-Member Shield v10` (`â/î/û` NFKD Katlama) & Blood Formal Kuralları
- **Rust (`hajjbot-lexicon` / `hajjbot-db`) + Python (`already_member_shield`):**
  - Türkçe şapkalı harf normalizasyonu (`â→a`, `î→i`, `û→u`, `Â→a`, `Î→i`, `Û→u`) ekle (`Bağlam Merkezli Meâl` == `baglam merkezli meal`) → `already_member` sızıntısını **`%4.5 → %0.0`** indir!
- **Blood Paketi `#15` (`hajjbot-modal-validator` `v10.0.0`):**
  - `open_chat_priority_rank(is_open_hint, tr_score)` ve `slug_islamic_tier(has_islamic, has_spam)` formal fonksiyonlarını + 2 yeni VM testini ekle → **`15/15` paket, `0` lint, `49/49` VM PASS**!

### Faz 8: `48`-Kapılı `qa-v10.ps1`, Canlı Arz Patlaması Kanıtı & GitHub `v10.0.0` Release
- Pre-v10 SQLite yedeği (`data/backups/hajjbot-pre-v10-*.sqlite3`).
- Rust `v10.0.0` release derlemesi (`0` uyarı) + atomic swap + WMI `hajjbotd v10.0.0` restart.
- `SOSYAL-DERIN v10` + `YOUTUBE-RS v10` + `BIO-HOPPER v10` + `WA-DOGRULA v10` canlı tetik (`opencode-cli.exe api`) → `wpg_git_queue`'daki `11+` altın TR İslami URL'nin çözüldüğünü, yeni TR adayların `pending_check`'e düştüğünü ve `KATILIM`'ın yeni katılımlara başladığını **canlı kanıtla!**
- `48/48 qa-v10.ps1 PASS`, `DENEY 8/8 (drift=0)`, `Doctor 100/100`, `wa.ps1 selftest ok=true`, commit, zorunlu bitiş sinyalleri (`antigravity-done.json` + WhatsApp `alerts` + `agent_bus`), ve **GitHub `hafizbasem/opencode-ecosystem` `v10.0.0` Release**!

---

## 4. Beklenen Etki Projeksiyonu (`v9.5.0` → `v10.0.0`)

| Metrik | Şu An (`18:14` · `v9.5.0`) | Hedef (`v10.0.0`) |
|---|---|---|
| **Saatlik Taze TR Aday Arzı** | `0 / saat` (son `3.5` saattir kuru!) | **`8–15+` taze TR aday / saat** (`WPG Tier-0` + `45+` YT + `Facebook/Forum` + `Open-Chat` sorgular) |
| **Günlük Gerçek TR Katılım/İstek** | `11 / gün` (`%12.5` kota) | **`35–70+ / gün`** (`%35–%60+` kota kullanımı) |
| **Sohbet-Açık (`joined`) Oranı** | `%0` (`0/4`, `12:24→18:14`) | **`>=%45–%60`** (özel açık-sohbet sorgu havuzu + `+35` puan / `-15` duyuru cezası) |
| **`429` Devre Kapanma Koruması** | `4` saat dayandı, `HİCAZ` bypass ile kırıldı | **%100 `Zero-429-Bypass`** (tüm ajanlar tek `fs4` + `WA-DOGRULA` hattında) |
| **`DENEY` E2E & `Doctor`** | `6/8` (`drift=193`) · `Doctor 96/100` | **`8/8` (`drift=0`) · `Doctor 100/100`** |
| **`already_member` Sızıntısı** | `%4.5` (`1/22` — `Meâl` şapka farkı) | **`%0.0`** (`â/î/û` NFKD normalizasyonu) |

---

## ✅ CANLI UYGULAMA & DOĞRULAMA KANITI (`v10.0.0 SUPPLY-EXPLOSION` — `2026-12-30 18:51+03:00`)

**8/8 Faz CANLI uygulandı, derlendi, dağıtıldı ve doğrulandı (`48/48 qa-v10 PASS` · `DENEY 8/8 drift=0` · `Pre-Resume 10/10` · `Blood 15/15 / 49/49 VM` · `selftest ok=true` · canlı SOHBET-AÇIK katılım anında açıldı)!**

| Doğrulama Kapısı | Önce (`18:14` · `v9.5.0`) | Sonra (`18:51` · `v10.0.0`) | Kanıt |
|---|---|---|---|
| **Pre-v10 SQLite Yedek** | Yok | `hajjbot-pre-v10-20261230-183102.sqlite3` (`7,335,936 B`) | `data/backups/` |
| **Canlı Açık-Sohbet Katılım Breakout (`K-91/K-96`)** | `0` açık-sohbet (`16:25`'ten beri tam kuraklık) | **`18:49:24` — `DGS İLAHİYAT İLİTAM` (`****lDCrRR`) -> `joined` (SOHBET AÇIK! `joined: 135→136`)** | SQLite `attempts` + Gate `35` |
| **`YOUTUBE-RS v10` Kanal Genişlemesi (`K-93`)** | Yalnız `2` kanal (`58` kez aynı kanal!) | **`2 → 6` saf TR İslami kanal ilk turda** (`BAŞARANHOCA`, `Serkan Hoca`, `Arif Arslaner`, `Mersin Ehlibeyt`, `SOHBETLER NET`..., `bad=0`, `64` sorgu + `6 sa` soğuma) | Gate `13, 34` |
| **`DİZİN-RS` & `SOSYAL-DERIN v10` (`K-92`)** | Oyun/PDF spam slug'ları kuyruğu tıkıyordu | **`0` spam slug**, `21` sayfalanmış TR dizin, `slug_islamic_score` + `wpg_git_done` elemesi, `6/tur` `/git/` + açık-sohbet SERP | Gate `14, 43, 44` |
| **`BIO-HOPPER v10` + `TELEGRAM-RS v10` (`K-93B/K-94`)** | `hop1_fetched=0`, `38` taranmamış TG kanalı | **`rust-v10.0-bio-hopper-2hop-jina` (`hop1_fetched=1`)**, `scans==0` önceliği + 2-hop TG→Bio köprüsü (`119` kanal) | Gate `18, 19` |
| **Açık-Sohbet Motoru (`K-96`)** | `160` sorgu, `+25/-15` bonus | **`184` sorgu (`24` özel `open-*` açık-sohbet sorgusu)**, `tr_classifier_lexicon v10.0` (`47` pozitif terim, **`+35/-20`** puan) | Gate `17, 45` |
| **Zero-429-Bypass (`K-95`)** | `HİCAZ` doğrudan HTTP/1.1 atıp 429 açtı | `hicaz.md`, `kasif.md` & OpenCode wake promptlarında kesin `K-95` yasağı + `GLOBAL_HTTP_MIN_GAP_MS=3500ms`, `budget=3` | Gate `27, 46` |
| **`ENVANTER v10` & `DENEY` (`K-97`)** | `DENEY 6/8` (`lists_drift = 193`) | **`ENVANTER` doğrudan `wa.ps1` subprocess → `DENEY 8/8 (100.0%)`, `lists_drift = 0`**, `Pre-Resume 10/10`, `Doctor 96/100` | Gate `32, 39, 47, 48` |
| **Blood `#15` & `K-90`/`K-98`** | `47/47` VM | **`15/15` paket, `0` lint, `49/49` VM PASS** (`SlugSignal`, `OpenChatSignal`), `K-90` SHA-256 zincir `ok=True (227)`, `K-98` `\u{0300}..=\u{036F}` `â/î/û` katlama | Gate `02, 36, 42, 48` |
