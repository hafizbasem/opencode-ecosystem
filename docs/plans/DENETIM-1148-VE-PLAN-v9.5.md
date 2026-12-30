# 🔬 2 Saatlik Adli Denetim (`09:49 → 11:49`) + 7 Canlı WhatsApp Kanal Analizi & **`PLAN v9.5 — ZERO-POISON · FULL-CHANNEL · MULTI-ENGINE TURBO-BREAKOUT`**

> **Denetim Zamanı:** `2026-12-30 11:58+03:00` *(7 canlı iPhone WhatsApp kanal ekran görüntüsü + 36 OpenCode otomasyonu + 4 yerel servis + SQLite + `transient_retry_queue.json` + `wa_modal_verified.json` çapraz adli analizi)*  
> **Mod:** **SADECE DERİN DENETİM VE AŞAMALI PLAN (`just plan` — sıfır kod, sıfır DB, sıfır otomasyon değişikliği yapıldı)**  
> **Kapsam:** Toplam **10 kesin kanıtlı kök kusur (`K-80 → K-89`)**, **8 kademeli mühendislik fazı**, **42 canlı QA kapısı (`qa-v95.ps1`)** ve **tüm 7 WhatsApp kanalının uçtan uca modernizasyonu**.

---

## 1. 7 Canlı iPhone WhatsApp Ekran Görüntüsünden Çıkan Görsel Kanıtlar

| # | WhatsApp Kanalı | Görüntüdeki Gerçek Durum (`11:56–11:57`) | Yakalanan Gizli Kusur |
|---|---|---|---|
| **1** | `LINK \| WhatsApp Grup Lin...` | `11:17` ve `11:41` mesajlarında **`GkDhApvAgMQD4tRJICVBXN5` (`23` kar)**, **`GkDhApvAgMQD4tRJICVBXN36` (`24` kar)**, **`KNHKLEGr1ZQDrD69CLRpDUSO` (`24` kar)**, **`KNHKLEGr1ZQDrD69CLRpDUNo` (`24` kar)** basılıp tıklanmış! | **`K-80` + `K-80B` (P0):** Yapışık mesaj saati/metni yüzünden `23–24` kar bozuk kodlar Tier-0'a girip `WA-DOGRULA`'yı sonsuz 18 dk sahte rate-limit döngüsüne kilitlemiş! |
| **2** | `HajjBot · Uyarı & Watchdog` | `10:36`, `11:07`, `11:37` — **her 30 dk'da bir aynı mesaj:** `⚠️ Dogrulama gecici hata sicramasi: 3/3 (100%), HTTP 429=3`! | **`K-85` (P0):** `state.validate_alarm` `08:00`'de bir kez yazılmış, `unchecked=0` olunca hiç temizlenmemiş → `comptia.py:1072` 4 saat eski alarmı her 30 dk'da sonsuza dek spamlıyor! |
| **3** | `HajjBot · Durum & Rapor` | `11:47` ve `11:51` (**4 dk arayla çift gönderim!**) → `Kuyruk: 0 doğrulanmış, 0 doğrulanmamış`, `Yeni hedef: 73/15 (kalan 0)`, `Şu an: Sıradaki tetikte deneme yapılacak`. | **`K-86` (P1):** Rapor **`241` kodluk `transient_retry_queue.json`** + **`WA-DOGRULA` durumunu hiç göstermiyor**, eski `15` hedefini basıyor, `pending=0` iken yanıltıcı metin yazıyor ve dedupe olmadan 4 dk'da çift mesaj atıyor! |
| **4** | `HajjBot · Araştırma` | `09:15 → 11:39` arası 7 mesajın hepsi: `[OMNISCOUT v7 Tur #264] 6 sorgu tarandi (saf TR:0, hop_url:+23, eligible_tr:0)`. | **`K-87` (P1):** Hâlâ `v7` yazıyor, **`new_codes` (`+10/+12`)**, `retry_queue` (`241`) ve diğer 7 motorun (`TARAYICI-WA`, `SOSYAL-DERIN`, `YOUTUBE-RS`, `WPJSON-RS`) üretimini hiç göstermediği için kullanıcıya *"araştırma 0 buluyor"* izlenimi veriyor! |
| **5** | `HajjBot · Katılımlar` | `08:52`'de alakasız **`"Karabük Ü. Suriyeli Öğrenci Birliği..."`** özeti sızmış + `08:55`'te **ham 22-kar davet kodları** (`(JGY9TxyTuUnFJEweLUFE9A)`, `(BcjdYnUxYAo72viBJzVDVn)`) maskelenmeden yazılmış! | **`K-88` (P1):** `WhatsApp Web okunmamış mesaj özeti` yanlış gruba yazmış (kanal izolasyon hatası) + `KATILIM` kutlama metni ham kodu `****FE9A` şeklinde maskelemiyor! |
| **6** | `HajjBot · Komut` | Son mesaj **22 Aralık `15:44`** (`"sistem durdurma hâlinde"`). | **`K-89A` (P2):** Kanal 8 gündür cansız; kullanıcıya güncel canlı komut rehberi/günlük nabız yok. |
| **7** | `?? Ajanlar Konusuyor` | Grup adında bozuk **`??`** emoji + son mesaj günler önce (`16:05`). | **`K-89B` (P2):** `agent_bus` canlı ajan diyaloğu/özet aynası `Ajanlar Konusuyor` grubuna akmıyor (sadece `alerts` gidiyor). |

---

## 2. Acımasız & Ölçülü Gerçek Karne (`10:07 v8.5` → `11:49 v9.0`)

| Kategori | Metrik / Bileşen | `10:07` (`v8.5`) | `11:49` (`v9.0`) | Hüküm |
|---|---|---:|---:|---|
| **🌟 Çok İyi** | `TARAYICI-WA v9.0` (`K-75`) | `30s eval timeout`, `chats=0` | **`0` hata, `chats=1`, `new_codes=3`, `8` Tier-0 kod** | Kökten düzeldi *(sadece 22-kar regex kırpımı gerek)* |
| **🌟 Çok İyi** | `SOSYAL-DERIN v9.0` (`K-77`) | `63,5 sn`, `0` kod | **`17,1 sn` (`3,7x` hız!), `4` ham / `2` yeni kod** | Kökten düzeldi |
| **🌟 Çok İyi** | `HİCAZ` & `KAŞİF` Smart-Gate (`K-78`) | Her 30/45 dk boşa LLM | **`0` boşa LLM turu (`high_roi_retry=205`)** | %100 token tasarrufu kanıtlandı |
| **🌟 Çok İyi** | 24s `already_member` & Yabancı Sızıntı | `%4,2` / `%0,0` | **`%0,0` (`0/19`) / `%0,0`** | Rekor temizlik |
| **🌟 Çok İyi** | `Doctor` / `Pre-Resume` / `DENEY` | `86` / `8/10` / `6/8` | **`96/100` / `10/10` / `7/8 (%87,5)`** | Yalnız `lists_drift=359` kaldı (`K-82`) |
| **🌟 Çok İyi** | `tr_youtube_channels` / Servisler / Zincir | `64` (`54` çöp) / `4/4` / Kırık | **`2` saf TR (`0` çöp) / `4/4` (`SearXNG 11,5s`) / `ok=True (192)`** | Kaya gibi sağlam |
| **🟡 Normal** | `DİZİN-RS`, `SITEMAP-RS`, `WPJSON-RS`, `TELEGRAM-RS` | `0` yeni (`%100` dupe) | `0` yeni (`%100` dupe, `2–7 sn`, `0` fail) | Statik kaynaklar doydu; taze kaynak genişletmesi gerek (`K-84B`) |
| **🔴 Kötü** | **Son 2 Saat Katılım (`09:49→11:49`)** | `0` | **`0`** | **`K-80` zehirli 23-kar kod kilidi `233` gerçek kodu dondurdu!** |
| **🔴 Kötü** | **WhatsApp Kanal UX & Gürültüsü** | — | **`429=3` 30dk spam · `Kuyruk:0` körlüğü · `saf TR:0` körlüğü · ham kod sızıntısı** | **`K-85..K-89` ile tüm 7 kanal profesyonel düzeye çıkarılacak!** |

---

## 3. Tüm 10 Kök Kusurun Mühendislik Haritası (`K-80 → K-89`)

```mermaid
flowchart LR
    subgraph ROOT["Kök Hata Zinciri (Neden 2 Saattir 0 Katılım?)"]
        A["K-80B: TARAYICI-WA textContent\n22-kar koda mesaj saatini yapıştırdı\n(GkDhApvAgMQD4tRJICVBXN5 -> 23 kar)"]
        B["K-80B: MaskedInviteCode 14..=24\n23-24 kar bozuk kodu Tier-0 başa koydu"]
        C["K-80: WA-DOGRULA tıkladı ->\nWA Web: 'Couldn't join... try again later'"]
        D["K-80: RATE_RE 'try again later'\nSAHTE GLOBAL RL sandı -> 18 dk uyudu!\nBozuk kodu SİLMEDİ -> Sonsuz Döngü!"]
        E["233 GERÇEK 22-KAR KOD\nDONDU -> KATILIM = 0!"]
        A --> B --> C --> D --> E
    end

    subgraph UX["WhatsApp Kanal Körlüğü & Gürültü"]
        F["K-85: Bayat validate_alarm (08:00)\nHer 30 dk '429=3' spam"]
        G["K-86/87: Durum 'Kuyruk:0' & Araştırma 'saf TR:0'\n241 retry kodunu gizliyor"]
        H["K-88/89: Katılımlar ham kod + yanlış özet;\nKomut & Ajanlar Konuşuyor sessiz"]
    end
```

---

## 4. 🏗️ **`PLAN v9.5`** — 8 Aşamalı Kökten, Cerrahi & Geri Alınabilir Mühendislik Planı

> Her aşama **tek başına test edilir**, `r16-strict-v1` + **Kalıcı WhatsApp Sekme Yasası** + **SQLite Ön Yedek** kurallarına %100 uyar.

---

### **FAZ 1 — `K-80B` (P0): Evrensel 22-Karakter WhatsApp Kod Sözleşmesi & Zehirli Kod Kurtarma**
- **Hedef Dosyalar:**
  1. `rust/crates/hajjbot-types/src/lib.rs` (`MaskedInviteCode::is_valid()` & yeni `MaskedInviteCode::normalize_22(raw)`)
  2. `rust/crates/hajjbot-parse/src/lib.rs` (`fast_scan_bytes()`)
  3. `browser/wa_links_snowball_runner.js` (`v9.5`)
  4. `data/transient_retry_queue.json` (canlı temizlik)
- **Ne Yapılacak:**
  - WhatsApp davet kodlarının gerçek standardı olan **kesin `22` karakter (`[A-Za-z0-9]{22}`)** hem Rust (`MaskedInviteCode::is_valid()`) hem de JS (`wa_links_snowball_runner.js`, `research_multitab_scout.js`, `wpg_git_chrome_resolver.js`) tarafında **tek kanonik sözleşme** hâline getirilir.
  - `fast_scan_bytes()` ve snowball extractor `23–24` karakterli yapışık eşleşmeleri reddetmek yerine **önce `a[href]` üzerinden temiz 22-kar çeker**, metin taramasında ise `22` karakterden uzun alfanümerik kuyrukta ilk `22` karakteri alır (`&s[..22]`) ve yalnızca **en az 1 büyük harf + 1 küçük harf + 1 rakam** içeren geçerli `22` karakterlik kodu kabul eder.
  - `data/transient_retry_queue.json` içindeki `8` bozuk (`21/23/24`-kar) kayıt temizlenir: `21`-kar olan silinir; `23–24`-kar olanların gerçek `22`-kar kökleri (`GkDhApvAgMQD4tRJICVBXN`, `KNHKLEGr1ZQDrD69CLRpDU`, `DdxqfJtBg9r8u2zNxNxyno`, `IXR265XYwcUFTDEaHLXiJS`) kurtarılıp tekilleştirilir!
- **Birim Test & Kabul Kriteri:** `cargo test -p hajjbot-types -p hajjbot-parse` → `21`, `23`, `24` kar reddedilir; `22` kar geçer; `transient_retry_queue.json` içinde **`len != 22` sayısı kesin `0`!**

---

### **FAZ 2 — `K-80` (P0): `WA-DOGRULA v9.5` Zehirli-Kod Karantinası, Akıllı Rate-Limit Ayrımı & Blood `#15` Formal Kanıt**
- **Hedef Dosyalar:**
  1. `browser/wa_web_modal_validator.js` (`v9.5`)
  2. `rust/crates/hajjbot-smart-ingest/src/lib.rs` (`ingest_verified_modal_items` + `poison_pill_quarantine`)
  3. `blood/hajjbot-modal-validator/main.blood` (`v9.5.0` — `5/5` VM testi, `47/47` toplam!)
- **Ne Yapılacak:**
  - **Sahte Rate-Limit Ayrımı:**
    - `HARD_RATE_RE = /too many requests|rate limit|temporarily banned|çok fazla istek/i` → **gerçek global rate-limit** (`18 dk` soğuma).
    - `SOFT_TRY_AGAIN_RE = /couldn't join this group\.?\s*please try again later|tekrar deneyin/i` → **TEK KODLUK BOZUK/GEÇERSİZ KOD (`invalid_or_reset`)!** Asla ilk seferde global soğuma açmaz! Yalnız **aynı turda art arda `3` farklı geçerli `22`-kar kodun 3'ü birden** `SOFT_TRY_AGAIN_RE` verirse gerçek modal yoğunluğu sayılıp **`12 dk`** soğuma uygulanır.
  - **Zehirli-Kod Karantinası (`max_modal_failures = 2`):** `hajjbot-smart-ingest` `ingest_verified_modal_items()` içinde `timeout` / `error` / `invalid_or_reset` dönen her kodun `attempts` sayacı artırılır; **`attempts >= 2`** olan veya `invalid_or_reset` dönen kod `transient_retry_queue.json`'dan **kalıcı olarak çıkarılıp** `expired` (veya `data/poison_codes_quarantine.jsonl`) işaretlenir → **hiçbir tekil kod kuyruğu bir daha ASLA kilitleyemez!**
  - **Blood `#15` Formal Kanıt (`v9.5.0`):** `is_global_modal_rl(hard_rl_flag: bool, consecutive_soft_fails: i32) -> bool` + `should_quarantine_code(code_len: i32, fail_count: i32) -> bool` fonksiyonları ve 2 yeni VM testi eklenir (`47/47` VM PASS, `0` lint!).
  - **Anlık Kilidi Kırma:** Sahte `data/wa_modal_rl_state.json` silinir; `WA-DOGRULA v9.5` resmi OpenCode API ile canlı tetiklenip **`4/4` temiz doğrulama + `0` sahte RL** anında kanıtlanır!
- **Kabul Kriteri:** `WA-DOGRULA v9.5` canlı turunda `errors: []`, `skip: null`, `validated: 4`, sahte `modal_rl_cooldown` **`0`**!

---

### **FAZ 3 — `K-83` (P1): `14:00` IP İyileşme Kalkanı — Global Dosya-Kilitli HTTP Pacing & Çift-Motorlu Doğrulama**
- **Hedef Dosyalar:**
  1. `rust/crates/hajjbot-smart-ingest/src/lib.rs`
  2. `src/hajjbot/validate.py`
- **Ne Yapılacak:**
  - `data/wa_http_pacing.lock` üzerinde `fs4` dosya kilidi + `data/wa_http_last_req.txt` zaman damgasıyla **tüm paralel Rust & Python süreçleri arasında paylaşılan global `>= 2,2 sn` HTTP aralığı** kurulur (`10+` keşif motoru aynı anda `chat.whatsapp.com`'a vurup IP'yi saniyeler içinde tekrar 429'a sokamaz!).
  - Doğrudan HTTP devre dışı değilken (`14:00:12+03:00` sonrasında!) her `smart-ingest` çağrısı en fazla **`5` doğrudan HTTP kontrolü** yapar, fazlasını nazikçe `transient_retry_queue.json`'a (orijinal kaynağıyla!) bırakır → **IP saatlerce/günlerce sağlıklı kalır** ve `HTTP + WA-DOGRULA` çift-motorlu (saatte `80–120+` doğrulama!) akış sürekli çalışır!
  - `validate.py` (Python `DOĞRULAMA`) da `wa_http_429_circuit.json`'ı okuyup devre açıkken **0 doğrudan HTTP isteği** atar.
- **Kabul Kriteri:** `14:00` sonrası ilk HTTP dalgasında `HTTP 429` sıçraması **`0`**, `retry_queue` sürekli eriyor!

---

### **FAZ 4 — `K-85` + `K-86` + `K-87` + `K-88` + `K-89` (P0/P1): Tüm 7 WhatsApp Kanalının Kökten Temizlenmesi & Gerçek Zamanlı Şeffaflık**
*(Kullanıcının gönderdiği 7 ekran görüntüsündeki TÜM sorunları kökten çözen faz!)*

| Kanal | Dosya | Kökten Çözüm |
|---|---|---|
| **`HajjBot · Uyarı & Watchdog`** (`K-85`) | `src/hajjbot/validate.py`, `src/hajjbot/comptia.py` | 1) `validate_alarm` için **2 saatlik TTL + `unchecked==0` otomatik temizleme** + **alert digest dedupe** (aynı alarm metni 6 saat içinde asla ikinci kez gönderilmez!). 2) Mevcut 08:00'den kalma bayat `validate_alarm` anında temizlenir → **30 dk'lık `HTTP 429=3` spamı ANINDA BİTER!** |
| **`HajjBot · Durum & Rapor`** (`K-86`) | `src/hajjbot/comptia.py` (`format_status_message`), `src/hajjbot/zero_llm.py` | 1) `Kuyruk` satırı artık **`transient_retry_queue.json` (Tier-0/1/2 kırılımı) + `pending_check` + `WA-DOGRULA` son tur / soğuma** bilgisini gerçek zamanlı gösterir! 2) Eski `Yeni hedef: 73/15` yerine dinamik günlük hedef (`Bugün: X/120 · Açık Sohbet: Y · Salt-Okunur: Z`) yazılır. 3) `pending_check == 0 && retry > 0` iken yanıltıcı *"Sıradaki tetikte deneme yapılacak"* yerine **`WA-DOGRULA kuyruğu eritiyor (233 kod)`** yazar! 4) **25 dk gönderim dedupe kilidi** ile 4 dk arayla çift rapor (`11:47` & `11:51`) imkânsızlaşır! |
| **`HajjBot · Araştırma`** (`K-87`) | `browser/research_multitab_scout.js` | 1) Başlık **`[OMNISCOUT v9.5]`** olur. 2) Artık yalnız `saf TR:0` değil, **`yeni_kod:+N · kuyruk:233 · hop:+23 · WA-DOGRULA:+X TR`** şeklinde gerçek üretim sayıları raporlanır (ve 0 yeni kod varsa gürültü azaltılır). |
| **`HajjBot · Katılımlar`** (`K-88`) | `src/hajjbot/comptia.py`, OpenCode `KATILIM` promptu & `WhatsApp Web okunmamış mesaj özeti` | 1) **Zorunlu Kod Maskeleme:** Kutlama mesajlarında 22-kar ham davet kodu (`(JGY9Txy...)`) yerine daima **`(****FE9A)`** yazılır (`MaskedInviteCode` kuralı!). 2) Kanal izolasyonu: `celebrations` kanalına **yalnız `kind=="celebration"` (`joined`/`joined_readonly`)** mesajları girebilir; alakasız okunmamış mesaj özetleri asla `Katılımlar` grubuna düşemez! |
| **`HajjBot · Komut`** & **`Ajanlar Konusuyor`** (`K-89`) | `src/hajjbot/comptia.py`, `src/hajjbot/agent_bus.py` | 1) `HajjBot · Komut` kanalına güncel `v9.5` canlı komut rehberi (`/durum`, `/huni`, `/kuyruk`, `/durdur`, `/baslat`) senkronlanır. 2) `Ajanlar Konusuyor` kanal adı eşleşmesi (`?? Ajanlar Konusuyor` / `Ajanlar Konusuyor`) normalize edilip `agent_bus` önemli `[OZET]`/`[DENETIM]`/`[KARAR]` olaylarının saatlik kompakt aynası yeniden bağlanır! |

---

### **FAZ 5 — `K-82` (P1): `ENVANTER` Gerçek Liste Senkronu → `lists_drift = 0` & `DENEY 8/8 (%100)`**
- **Hedef Dosyalar:** `src/hajjbot/agents_r11/liste.py`, `src/hajjbot/zero_llm.py`, OpenCode `ENVANTER` otomasyonu
- **Ne Yapılacak:**
  - `ENVANTER`'in neden `lists_drift = 359` bıraktığı (`zero-llm liste --execute` hangi CSV/registry dosyasını yazıp hangisini atladığı) kökten düzeltilir; `lists/` tam ihracı + registry hash eşitlemesi her 30 dk'da otomatik `drift = 0` tutar.
  - `DENEY` (`fleet_simulator.run_e2e_fleet_simulation`) çalıştırılıp **`8/8 (%100)`** (`Stage 1: 10/10`, `Stage 5: lists_drift=0`, `Doctor >= 96`) canlı kanıtlanır!

---

### **FAZ 6 — `K-84B` (P1): Doymuş Statik Keşif Motorlarını Canlandırma (Yüksek Verimli Yeni TR Kaynakları)**
- **Hedef Dosyalar:** `rust/crates/hajjbot-nextjs-dir/src/lib.rs`, `rust/crates/hajjbot-telegram-graph/src/lib.rs`, `rust/crates/hajjbot-query-mutator/src/lib.rs`, `rust/crates/hajjbot-bio-hopper/src/lib.rs`
- **Ne Yapılacak:**
  - **`hajjbot-query-mutator` (`SOSYAL-META` + `SOSYAL-DERIN`):** Bugün gerçek katılım üreten **en kazanan 2 kalıbı** (`omniscout-v7:v8-nat-fb-*` ve `yandex lr=11508` + **2026/2027 güncel tarihli Facebook/Instagram/Linktree/Telegram TR İslami gruplar**) ağırlık olarak `%40 → %65`'e çıkarır; **yeni niş TR kümeleri** ekler (*"online mukabele 2026"*, *"bireysel umre Ocak/Şubat/Ramazan 2027"*, *"DHBT/MBSTS/DKAB çalışma grubu"*, *"hatim cüz dağıtımı whatsapp"*, *"tecvid talim mahreç grubu"*, *"hanımlar kur'an hatim grubu"*).
  - **`hajjbot-telegram-graph` (`TELEGRAM-RS`):** `tr_telegram_channels.json` içine `15` taze doğrulanmış aktif TR İslami/Diyanet/Umre/Hac Telegram kanalı tohumlanır (şu an `6` canlı / `0` yeni kod).
  - **`hajjbot-bio-hopper`:** `has_tr_islamic_page_signal` sıkılaştırılır (`>=2` bağımsız TR İslami sinyal + kesin 22-kar filtre) ki 1 saatte `31` gürültü değil, yalnız saf yüksek-olasılıklı TR kodları girsin.
  - **`K-81` KOMUTAN Saygı Protokolü:** `KOMUTAN`'ın kara listelediği kodlara bir daha asla dokunulmaz; tüm yeni TR adaylar %100 doğal `WA-DOGRULA v9.5` + `smart-ingest` akışıyla `KATILIM`'a gider.

---

### **FAZ 7 — Derleme, Atomik Dağıtım, Canlı Kırılım Testi & `42/42 qa-v95.ps1`**
1. Tutarlı SQLite ön yedeği (`data/backups/hajjbot-pre-v95-*.sqlite3`).
2. Blood `#15` (`v9.5.0`) `check + lint (0) + test --engine vm (5/5)` → **`15/15` paket, `47/47` VM PASS**.
3. Rust `v9.5.0` release derlemesi (`--target-dir target_stage` → `0` uyarı) → atomik `hj.exe`/`hajjbotd.exe` takası → WMI `hajjbotd v9.5.0` restart.
4. `scripts/wire-apex-v95-automations.py` ile OpenCode `WA-DOGRULA v9.5`, `TARAYICI-WA v9.5`, `SOSYAL-META v9.5`, `ENVANTER`, `DEMİRCİ-BLD` güncellemesi (resmi `opencode-cli.exe api`, `r16-strict-v1`).
5. **Canlı Kırılım İspatı:** `WA-DOGRULA v9.5` resmi OpenCode API'den canlı koşulur → `0` sahte `modal_rl_cooldown`, `4/4` gerçek 22-kar doğrulama, taze TR grup çıkınca `KATILIM` otomatik uyanış + `DENEY 8/8 (%100)` + `lists_drift = 0` + `0` bayat `429=3` uyarısı!
6. **`scripts/qa-v95.ps1` (`42` Canlı Kapı — `42/42 PASS`):**
   - `G01–G36`: Tüm `v9.0` kapıları `v9.5.0` olarak güncellenir.
   - **`G37` (`K-80B`):** `MaskedInviteCode` kesin 22-kar doğrulama & `transient_retry_queue.json` içinde **`0` adet `len != 22` zehirli kod**!
   - **`G38` (`K-80`):** `WA-DOGRULA v9.5` canlı turunda `HARD_RATE_RE` ayrımı + zehirli-kod karantinası + **`0` sahte `modal_rl_cooldown`**!
   - **`G39` (`K-82`):** `DENEY` `fleet_simulate` **`8/8 (%100)`** ve **`lists_drift = 0`**!
   - **`G40` (`K-85/86`):** Bayat `validate_alarm` temiz (`0` 30dk spam) + `format_status_message` gerçek `retry_queue` sayısını gösteriyor + `25 dk` dedupe aktif!
   - **`G41` (`K-88`):** `celebrations` kutlama mesajında **ham 22-kar kod `0`** (`****XXXX` maskeli) + kanal izolasyonu!
   - **`G42` (`K-83`):** Global HTTP pacing kilidi (`wa_http_pacing.lock`) aktif & `validate.py` devre açıkken `0` HTTP isteği!

---

### **FAZ 8 — Belgeleme, Git Commit, Bitiş Sinyalleri & GitHub `v9.5.0` Release**
1. `CANLI-KUSURLAR-VE-IYILESTIRME-PLANI-v5.0.md` (`K-80..K-89` → **`89/89` ✅**), `DENETIM-1148-VE-PLAN-v9.5.md` ve `ANA-PLAN-RUST-OPENCODE-2026.md` (`Rev 22.0`) güncellenir.
2. `whatsapp-groups` temiz git commit + `logs/antigravity-done.json` + WhatsApp `alerts` + `agent_bus`.
3. `opencode-ecosystem` `sync-from-live.ps1` (`0` gizli anahtar sızıntısı!) → GitHub `hafizbasem/opencode-ecosystem` `main` + resmi **`v9.5.0`** Release yayını!

---

## 5. Beklenen Ölçülü Etki (`11:49 v9.0` Gerçek → `v9.5` Hedef)

| Metrik | `11:49` Gerçek (`v9.0`) | **`v9.5` Hedef (Canlı Ölçümlü)** | Fark |
|---|---:|---:|---|
| **`WA-DOGRULA` Sahte Modal-RL Donması** | Sonsuz 18 dk döngü (`8` bozuk kod yüzünden!) | **`0` sahte RL · `0` zehirli kod · kesintisiz `4` kod / `6` dk (`40/saat`)** | **🔥 ANA KİLİT KIRILDI** |
| **Bekleyen `233` Gerçek 22-Kar Kodun Erimesi** | Donmuş (`0` doğrulama) | **Anında başlar · `14:00` sonrası HTTP+Modal çift motorla `80–120/saat`!** | **🚀 5–6 saatte %100 erir** |
| **Saatlik Gerçek Saf TR Katılım** | `0 / saat` (son 2 sa) | **`4 – 10 / saat` (`40 – 90 / gün`, `%0,0` yabancı, `%0` üye sızıntı)** | **🚀 KİLİTTEN TAM GAZ** |
| **`HajjBot · Uyarı & Watchdog` Spamı** | Her 30 dk sahte `429=3` spam | **`0` tekrar spam · yalnız gerçek P0/P1 alarmlar** | **%100 temiz kanal** |
| **`Durum`, `Araştırma`, `Katılımlar` UX** | `Kuyruk:0`, `saf TR:0`, ham kod, çift rapor | **Gerçek `retry_queue` + `WA-DOGRULA` + maskeli `****XXXX` + `0` çift rapor** | **Profesyonel mobil kokpit** |
| **`DENEY` E2E & `Doctor` & `QA`** | `7/8 (%87,5)` · `drift=359` · `36/36` | **`8/8 (%100)` · `lists_drift=0` · `Doctor >=96` · `42/42 qa-v95 PASS`** | **Tam puan** |

---

---

## ✅ CANLI UYGULAMA & DOĞRULAMA KANITI (`v9.5.0 ZERO-POISON` — `2026-12-30 12:24+03:00`)

**8/8 Faz CANLI uygulandı, derlendi, dağıtıldı ve doğrulandı (`42/42 qa-v95 PASS` · `wa.ps1 selftest ok=true` · `DENEY 8/8` · `0` uyarı · `0` fail)!**

| Doğrulama Kapısı | Önce (`11:48`) | Sonra (`v9.5.0` · `12:24`) | Kanıt |
|---|---|---|---|
| **SQLite Pre-v9.5 Yedek** | Yok | `hajjbot-pre-v95-20261230-120739.sqlite3` (`7,077,888 B`) | `data/backups/` |
| **`WA-DOGRULA` Zehir-Kod Kilidi (`K-80/K-80B`)** | `23–26` kar yapışık kodlar → sonsuz `18 dk` `modal_rl_cooldown` (`validated=0`) | **`0` non-22 kod**, **`rl_file_present=False`**, ilk 2 canlı turda **`249 → 235 → 231 → 228`** gerçek eritme (`errors=[]`, `ms=70s`) | Gate `20, 21, 25, 37, 38` |
| **Rust Çekirdek (`43` Crate) + Birim Testler** | `v9.0.0`, `18..=26` gevşek kod, HTTP hız kilitsiz | **`v9.5.0`** (`0` uyarı): kesin `22`-kar (`hajjbot-types`/`hajjbot-parse`), **`fs4` global HTTP pacing** (`>=2200ms`, max `5`/tur), zehir-kod karantina (`hajjbot-smart-ingest`), `cargo test` PASS | Gate `01, 04, 42` |
| **Blood Formal Paketi `#15` (`K-80`)** | `46/46` VM | **`47/47` VM PASS (`15/15` paket, `0` lint)** — `is_global_modal_rl` + `should_quarantine_code` | Gate `02` |
| **`DENEY` E2E & `ENVANTER` (`K-82`)** | `7/8` (`lists_drift = 359`) | **`8/8` (`100.0%`), `lists_drift = 0` (`csv_rows=2557`)** | Gate `39` |
| **7 WhatsApp Kanalı Hijyeni (`K-85..K-89`)** | 30 dk'da bir `HTTP 429=3` spamı, 4 dk'da çift durum, ham 22-kar link sızıntısı, 28 Ara `Komut` | **`validate_alarm` 2h/unchecked=0 oto-temiz + 4h dedupe**, `>=25 dk` canlı kuyruklu durum, **`****SON6` maskeli kutlama**, `[OMNISCOUT v9.5]` kuyruk göstergesi, aktif `Komut` v9.5 rehberi | Gate `27, 40, 41` |
| **Telegram BFS & Bio-Hopper (`K-84B`)** | `109` bilinen (`alive=1`) | **`113` bilinen (`alive=3`)**, `>=2` TR İslami sinyal kuralı (`tr_valid=4, dropped=0`) | Gate `18, 19` |
| **OpenCode Filo & Güvenlik** | `35/36` (`0` fail) | **`35/36` aktif (`0` fail)**, `Pre-Resume 10/10`, **`42/42 qa-v95 PASS`**, `SHA-256` zincir `ok=True (192)`, `r16` `exit 42`, `selftest ok=true` (`2565` grup, `0` hata) | Gate `24, 30, 32, 36` |
