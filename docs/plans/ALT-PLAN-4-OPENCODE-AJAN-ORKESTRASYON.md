# ALT PLAN 4 (`Rev 3.0`) — Built by OpenCode × Blood DX: `@opencode/plugin`, `0.2s` Ajan Fabrikası, `30` Skill, Yüksek Yetki & Token `-%92`

> **Bağlı Ana Plan:** [ANA-PLAN-RUST-OPENCODE-2026.md](./ANA-PLAN-RUST-OPENCODE-2026.md) (`Dalga 5`)  
> **Sürüm:** `Rev 3.0` · **Kapsam Kotası:** **`6` Büyük Yazılım · `6` Büyük Skill · `6` Büyük Özellik · `7` Büyük Tool · `7` Aşama (`4.1 → 4.7`)**

---

## 1. Büyük Yazılımlar (`6` Adet — OpenCode SDK + Blood + Rust `1.101.0`)

| # | Yazılım Adı | Dil / Yığın | Görevi & Eski Yazılımın Yerine Geçişi |
|---|---|---|---|
| **S4.1** | **`hajjbot-native-plugin` (OpenCode Çekirdek Eklentisi)** | **TypeScript / `@opencode/plugin` + `@opencode/sdk`** (`.opencode/plugins/hajjbot-native/`) | `tool.execute.before/after`, `session.idle`, `session.http.request` ve `Zenoh` olay hook'larıyla polling'i bitirir; yasaklı `websearch` 429 ve yeni WA sekmesini çalışmadan bloklar! |
| **S4.2** | **`blood-agent-forge` (`0.2s` AI-Ajan Skill & Tool Fabrikası)** | **Blood** (`blood check 0.2s` + `blood test` akıllı atlama + `--target wasm`) + Blood `AGENTS.md` | OpenCode ajanlarına **kendi araçlarını/kazıyıcılarını Blood'da yazıp `0.2s`'de doğrulayıp `<1 ms`'de `.wasm` olarak canlıya yükleme** süper gücü verir! |
| **S4.3** | **`automations-v3-engine` (Tek-Manifest Otomasyon Senkronu)** | **Rust `1.101.0` + OpenCode Code-Mode (`@opencode/codemode`)** (`config/automations.v3.json`) | Eski `v2.29` stale promptlarını ve 4 adet boş uyanan `type:"prompt"` otomasyonu tamamen siler; `20/20` otomasyonu tek sürüm-kontrollü manifestten SHA-256 doğrulamalı senkronlar. |
| **S4.4** | **`quota-calibrator-rs` (Gerçek Go Hy4 Kota & Maliyet Motoru)** | **Rust `1.101.0`** (`opencode.db?mode=ro` + `DuckDB` pencere sorguları) | Takılı `%85` statik frenini kaldırır; gerçek 5-saatlik / 7-günlük `opencode-go/hy4-flash#high` (`$0.07/$0.281 /M`) harcamasını ve tek-tuş `free` acil geçişini yönetir. |
| **S4.5** | **`blood-cli-suite` (Sıfır-Unsafe Süper-Hızlı Ajan CLI Takımı)** | **Blood** (`bgrep`, `bjq`, `bfd`, `bdu`, `bawk` — `anomalyco/blood` native binary'leri) | Yavaş PowerShell `Select-String`/`ConvertFrom-Json`/`Get-ChildItem` komutları yerine OpenCode ajanlarının log/JSON/kod taramalarında **10–50x hızlı** native Blood araçları! |
| **S4.6** | **`context-governor` (Bağlam & Yetim Oturum Yöneticisi)** | **Rust `1.101.0` + `@opencode/plugin`** | `120K` uyarı / `150K` proaktif `compact`, yetim `idle=None` oturum (`10:27` sabah özeti, `10:34` `bridge-runner`) temizliği ve `20/20 PIN` kalkanı. |

---

## 2. Büyük Özellikler (`6` Adet)

1. **`tool.execute.before` Ön-Kalkanı:** Soğumadaki `websearch` çağrısını anında kesip Rust `hajjbot_discovery_run`'a yönlendirir (`HİCAZ` bir daha asla `382` boş 429 turu yapamaz!); `web.whatsapp.com` üzerinde yeni sekme/yenileme denemesini `0 ms`'de engeller.
2. **Sıfır Boş LLM Turu Yasası (`-%92` Token: `42.3M/sa → <3.5M/sa`):** `KÖPRÜ`, `DİZİN-RS`, `DOĞRULAMA`, `KOMUT`, `NABIZ`, `KOTA`, `RAPOR`, `ENVANTER`, `HİJYEN`, `KALKAN`, `RADAR`, `TURBO`, `AĞ-KÖPRÜ` saf `type:"code"` (`0` LLM); `KATILIM`, `TARAYICI-WA`, `HİCAZ`, `KAŞİF`, `DENETÇİ`, `DENEY`, `PUSULA` sıkı `Code-Gate` (iş yoksa `0` LLM!).
3. **Blood `0.2s` Otonom Kendini-Geliştirme Döngüsü (`blood-agent-forge`):** OpenCode ajanı yeni bir ihtiyaç gördüğünde Blood kodunu yazar → `0.2s blood check` → `blood test` (akıllı atlama + `needs` mock) → `blood verify` → `.wasm` → `hajjbot_skill_reload` (`<1 ms` canlı aktivasyon!).
4. **Sınırsız Yetkili 3-Katmanlı Ajan Hiyerarşisi:** `T3 KOMUTAN` (tam filo + plugin + WASM + mesh yetkisi), `T2` uzmanlar (eski yapay "yalnız websearch / kabuk açma" kısıtları kalkar; `36+` Rust tool + `30` Skill + `bgrep/bjq/bfd` + GPU/OCR/CDP tam erişim!), `T1` 0-token otomasyonlar; yalnızca **3 kullanıcı güvenlik yasası** (0 yeni WA sekmesi, `r16`, `300s/100-cap`) kilitli kalır.
5. **Anlık `tool.execute.after` Drift Sıfırlama:** `apply` / `validate` bittiği milisaniyede `lists_sync` + `link_registry` + `tantivy` indeksi güncellenir → `lists_drift` 7/24 **`0`** (`DENEY` E2E `8/8`).
6. **Resmi 20. Otomasyon ("Sabah Özeti" & `DİZİN-RS`):** Çift-sekme QR kazası yaratan dış `"WhatsApp Web okunmamış özeti"` yerine `tab_lease`-korumalı resmi akış + saatlik 0-LLM Rust+Blood `DİZİN-RS` otomasyonu.

---

## 3. Büyük Skills (`6` Adet)

1. **`opencode-plugin-and-hooks-master`:** `@opencode/plugin` + `@opencode/sdk` ile yeni event hook, güvenlik kalkanı ve özel slash komutu (`/durum`, `/huni`, `/kesif`, `/katilim`, `/skill`, `/durdur`, `/baslat`) geliştirme.
2. **`blood-ai-agent-workflow`:** Blood'ın `AGENTS.md`, `0.2s blood check`, `needs`/`fails`, lineer tipler ve akıllı test koşucusuyla OpenCode içinde maksimum hızda sıfır-hata kod üretimi.
3. **`automation-manifest-and-codemode`:** `config/automations.v3.json` ile 20 otomasyonu PsychoScript VM Code-Mode'da 0-boş-tur prensibiyle tasarlama ve tek-tuş senkronlama.
4. **`token-economy-and-quota-surgeon`:** `opencode-go/hy4-flash#high` gerçek maliyet izleme, `120K/150K` proaktif `compact`, tek-tuş `free` acil yedek ve cache-dostu sabit ön-ek mühendisliği.
5. **`blood-cli-power-analyst`:** `bgrep`, `bjq`, `bfd`, `bdu`, `bawk` ile gigabaytlık log/NDJSON/kod tabanında `<50 ms` derin teşhis ve veri madenciliği.
6. **`fleet-commander-orchestration`:** `T3 KOMUTAN` için 20 ajanı, dinamik `.wasm` skill havuzunu ve `XBASEMX` uzak işçisini paralel, sıfır-çakışmalı yönetme rehberi.

---

## 4. Büyük Tools (`7` Adet)

1. **`hajjbot_automations_sync`:** `config/automations.v3.json` manifestini resmi OpenCode HTTP API üzerinden `20/20` otomasyona uygular ve hash paritesini doğrular.
2. **`hajjbot_blood_forge`:** Tek çağrıda `blood check` (`0.2s`) → `blood test` → `blood verify` → `--target wasm` → `hajjbot_skill_reload` hattını çalıştırır!
3. **`hajjbot_quota_calibrate`:** Gerçek 5s/7g `opencode-go/hy4-flash` token + USD tüketimini hesaplar, sahte `%85` frenini sıfırlar ve tek-komut `go ↔ free` profil geçişi sağlar.
4. **`hajjbot_context_govern`:** Tüm `20` PIN oturumun canlı bağlamını tarar, `>150K` olanları `compact` eder, `idle=None` yetim oturumları temizler.
5. **`hajjbot_blood_cli` (`bgrep`/`bjq`/`bfd`/`bdu`/`bawk`):** Ajanların PowerShell açmadan `<5 ms`'de saf Blood CLI araçlarını güvenli çalıştırmasını sağlar.
6. **`hajjbot_plugin_health`:** `.opencode/plugins/hajjbot-native/` hook istatistiklerini (engellenen 429 `websearch`, engellenen WA sekme ihlali, anlık `lists_sync` sayısı) raporlar.
7. **`hajjbot_fleet_dispatch_v3`:** `T3 KOMUTAN` ve resmi kontrol düzlemi için yetki-doğrulanmış, idempotent, `Zenoh` takipli paralel görev dağıtım aracı.

---

## 5. Aşamalı Derin Uygulama Planı (`Faz 4.1 → Faz 4.7`)

- **Faz 4.1 — `blood-cli-suite` Kurulumu (`bgrep`/`bjq`/`bfd`/`bdu`/`bawk`):** `anomalyco/blood` araçlarının kurulumu, `PATH` ve `hajjbot_blood_cli` MCP bağlaması.
- **Faz 4.2 — `hajjbot-native-plugin` (`@opencode/plugin` + `@opencode/sdk`):** 4 çekirdek hook (`tool.execute.before/after`, `session.idle`, `Zenoh`) + 7 slash komutu + tam birim/entegrasyon testi.
- **Faz 4.3 — `blood-agent-forge` & `30`-Skill Kütüphanesi:** `30` modüler `SKILL.md` (5 Alt Plan × 6 Büyük Skill!) + Blood `AGENTS.md` + `hajjbot_blood_forge` uçtan uca `.wasm` hot-reload kanıtı.
- **Faz 4.4 — `config/automations.v3.json` & `20/20` Otomasyon Yenileme:** Eski `v2.29` promptlarının silinmesi, 4 `prompt` otomasyonunun Code-Gate'e çevrilmesi, 0-LLM `KÖPRÜ` ve yeni 0-LLM `DİZİN-RS` otomasyonunun eklenmesi (`hj automations sync`).
- **Faz 4.5 — `quota-calibrator-rs` & `context-governor`:** `Go Hy4` gerçek kota kalibrasyonu, şişkin 6 oturumun (`146K–208K`) tek seferlik `compact` edilmesi, `120K/150K` eşiğinin devreye alınması.
- **Faz 4.6 — Yetim Oturum Temizliği & Resmi Sabah Özeti:** `10:27` takılı sabah özeti ve `10:34` `bridge-runner D28c` temizliği; istenirse tek-sekme güvenli resmi sabah özeti şablonu.
- **Faz 4.7 — Gölge Token & Boş-Tur Doğrulaması:** `0` stale prompt, `0` boş `HİCAZ`/`KAŞİF`/`KÖPRÜ` LLM turu, saatlik token `<3.5M/sa` (`-%92`) kanıtı.
