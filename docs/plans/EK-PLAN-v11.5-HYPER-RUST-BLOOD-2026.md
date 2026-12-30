# ⚡ EK PLAN `v11.5 — HYPER-RUST 1.101 × BLOOD 0.0.26 ENGINE`: En İleri Seviye Aralık 2026 Sistem Mühendisliği & Formal Doğrulama Katmanı

> **Sürüm:** `v11.5.0-PLAN (Rev 1.0)` · **Tarih:** `2026-12-30 21:55+03:00` · **Mod:** **`JUST PLAN` (Salt-Okunur — canlı sistem, DB, dosyalar veya otomasyonlara HİÇ dokunulmadı!)**  
> **Bağlı Planlar:**  
> • 🏛️ **Yaşayan Ana Plan (`Rev 24.0`):** [ANA-PLAN-RUST-OPENCODE-2026.md](./ANA-PLAN-RUST-OPENCODE-2026.md)  
> • 🔥 **Kökten Sorun Çözüm Planı (`v11.0 PHOENIX`, `10` Faz / `42` Alt Aşama):** [DENETIM-2139-VE-PLAN-v11.0.md](./DENETIM-2139-VE-PLAN-v11.0.md)  
> • 🩺 **Canlı Kusurlar Defteri:** [CANLI-KUSURLAR-VE-IYILESTIRME-PLANI-v5.0.md](./CANLI-KUSURLAR-VE-IYILESTIRME-PLANI-v5.0.md)
>
> **Doğrulanmış Makine Toolchain'i (`BASEMASKA`):**  
> • **`rustc 1.101.0 (4fe83d837 2026-12-22)`** · **`cargo 1.101.0 (6b5fa4792 2026-12-16)`** · `Edition 2024` · `resolver = "3"`  
> • **`blood 0.0.26 (#2be6ca2d, store vintage #33f2e756)`** — `pkg/verify`, `linear`, `needs/fails/provide`, `@export`, `--emit cdylib/staticlib`, `--target wasm32`, `--lto thin/full`, `--pgo`, `blood test --fuzz/--seeds/--guard/--replay`, `blood bench`, `@budget`, `blood profile`, `pkg/tui`, `pkg/ui`!

---

## BÖLÜM 1 — Neden Bu Ek Plan? (`v11.0 PHOENIX` Üstüne Çift-Motor Hyper-Katman)

`v11.0 PHOENIX` (`46` Rust crate · `16` Blood paketi) 7 kronik sorunun iş mantığını kökten çözüyor. **Bu Ek Plan (`v11.5 HYPER-RUST × BLOOD`) ise tüm sistemin motor bloğunu Aralık 2026'nın en ileri Rust `1.101.0` ve Blood `0.0.26` teknolojileriyle sıfırdan turboşarjlıyor:**

1. **JSON Yeniden-Yazma & RegEx/Alloc Yorgunluğuna Son (`Rust 1.101.0`):**
   - `rkyv 0.8` (zero-copy mmap), `redb 2` (pure-Rust ACID zero-copy B-Tree KV), `daachorse` (12B/state Double-Array Aho-Corasick), `simd-json` + `bytes::Bytes`, `tantivy 0.24` + `ort`/`fastembed` hibrit RRF, `#[optimize(speed)]` / `#[optimize(size)]`, kararlı `!` (never type), Edition 2024 `async || {}` + `let`-chains + `trim-paths` + ThinLTO!
2. **Blood'ı "Sadece Yan Test Dili" Olmaktan Çıkarıp CANLI ÜRETİM MOTORU & FORMAL İSPAT ÇEKİRDEĞİ Yapmak (`Blood 0.0.26`):**
   - **Canlı `.wasm` / `cdylib` Üretim Çalışması:** Blood paketleri `blood build --target wasm32` ile derlenip Rust `hajjbot-blood-bridge` (`wasmtime 31`) üzerinden **`hajjbotd` içinde `<1 ms` atomic hot-reload ile GERÇEK ZAMANLI çalışır!**
   - **Exhaustive Model Checking + Mutant Yakalama (`pkg/verify`):** Yalnızca birkaç birim testi değil — `Model<S, A>` + `verify.spec().explore()` + `liveness` + `verify.breaks(mutant, proof)` ile **`TabLease`, `ZeroDriftWal`, `CircuitBreaker429`, `ContextGovernor`** durum uzayının tamamı matematiksel olarak **`.Proved`** kanıtlanır!
   - **Saf Lineer Kaynak Kasası (`linear`, `?Discard`, `defer`/`errdefer`), Cebirsel Etki Boru Hattı (`needs/fails/provide` + `MemFs`), `blood test --fuzz` + `--seeds` + `--guard` Diferansiyel Çapraz-Dil Doğrulama (Rust ↔ Blood `0` fark!) ve `@budget` Regresyon Kapılı `blood bench`!**

| Boyut | Mevcut (`v10.0.0`) | `v11.0 PHOENIX` Sonrası | **`v11.5 HYPER-RUST × BLOOD` Hedefi** |
|---|---|---|---|
| **Rust `1.101.0` Crate Sayısı** | `43` crate | `46` crate | **`52` crate** (`+6` ileri seviye zero-copy/SIMD/redb/RRF/WASM/proptest) |
| **Blood `0.0.26` Paket Sayısı** | `15` paket (`49` VM) | `16` paket (`55` VM) | **`22` paket (`95+` VM/Native + `4` `.Proved` model + `--fuzz`)** |
| **Blood Üretim Rolü** | Salt doğrulama / VM | İnvaryant doğrulama | **Canlı `wasm32` Hot-Reload Karar Motoru + Yerel `hjb-audit.exe` + Exhaustive Formal Proof** |
| **MCP Araç Sayısı** | `88` araç | `92` araç | **`98` araç** (`+6` Hyper-Rust/Blood canlı telemetri & kontrol aracı) |
| **QA & Kanıt Kapıları** | `48/48` (`qa-v10`) | `56/56` (`qa-v11`) | **`72/72` (`qa-v11` `56` + `qa-v115-hyper` `16` PASS)** |
| **Kök/Bloklist Eşleme Hızı** | Çoklu `contains`/regex | Sözlük + 384-dim | **`daachorse` + `#[optimize(speed)]` tek geçiş (`10x–20x` hızlı!)** |
| **Durum Deposu (`registry`/`TTL`/`seen`)** | JSON dosya rewrite | JSON + WAL trigger | **`redb 2` ACID zero-copy KV (`<50 µs`, `0` JSON bozulması!)** |
| **Dil Özellik Kullanımı** | Edition 2024 temel | +3 crate, +1 Blood | **Rust `1.101` (`#[optimize]`, `!`, `async \|\|`, `let`-chains, `trim-paths`, ThinLTO) × Blood `0.0.26` (`pkg/verify`, `linear`, `needs/fails/provide`, `@export`, `wasm32`, `--fuzz`, `blood bench`, `@budget`)** |

---

## BÖLÜM 2 — Çift-Motor Hyper-Mimari Diyagramı (`52` Rust Crate × `22` Blood Paketi)

```mermaid
flowchart TD
    subgraph RUST_HYPER["🦀 RUST 1.101.0 HYPER-ÇEKİRDEK (Edition 2024 · #[optimize] · ! · ThinLTO · 52 Crate)"]
        ZC["Crate #47: hajjbot-zero-copy\nrkyv 0.8 mmap + simd-json + bytes::Bytes\n(<15 µs centroid/JSON zero-alloc parse)"]
        REDB["Crate #48: hajjbot-redb-store\nredb 2 Pure-Rust ACID Zero-Copy KV\n(domain_health · wpg TTL · seen codes · cooldown)"]
        AC["Crate #49: hajjbot-ac-simd\ndaachorse Double-Array Aho-Corasick\n(TR + Hijack + OpenChat + Spam 4-in-1 · 15x hız)"]
        RRF["Crate #50: hajjbot-rrf-search\ntantivy 0.24 BM25 + 384-dim + ort/fastembed\nReciprocal Rank Fusion (0 False-Negative)"]
        BRG["Crate #51: hajjbot-blood-bridge\nwasmtime 31 + Blood wasm32/cdylib Host\n(<1ms Atomic Hot-Reload Canlı Karar Motoru!)"]
        CHP["Crate #52: hajjbot-chaos-proptest\nproptest + Rust<->Blood Differential Oracle\n+ trim-paths + ThinLTO/PGO Benchmark Kapısı"]
    end

    subgraph BLOOD_HYPER["🩸 BLOOD 0.0.26 FORMAL & CANLI MOTOR KATMANI (22 Paket · 0 Lint · 0 Unsafe)"]
        B17["Blood #17: hajjbot-verify-models\npkg/verify Model<S,A> · explore() · liveness\n+ verify.breaks(mutant) (4x .Proved!)"]
        B18["Blood #18: hajjbot-linear-vault\nlinear + ?Discard + defer/errdefer + Shared<T>\n(TabLease · DesktopLock · CsvTxn · RatePermit)"]
        B19["Blood #19: hajjbot-algebraic-pipeline\nneeds/fails/provide + MemFs\n(100% Deterministik Yan-Etkisiz Keşif Hattı)"]
        B20["Blood #20: hajjbot-wasm-hot-scorers\n@export + --target wasm32 + std.hot\n(OpenChat · Hijack · Freshness Canlı WASM!)"]
        B21["Blood #21: hajjbot-fuzz-differential\nblood test --fuzz --seeds --guard\n+ verify.compare (10k+ Unicode/TR/Hijack Fuzz)"]
        B22["Blood #22: hajjbot-native-cli-bench\nblood build --release --lto thin -> hjb-audit.exe\n+ blood bench + @budget + blood profile"]
    end

    ZC --> AC --> RRF
    REDB <--> ZC & RRF
    B20 -->|"blood build --target wasm32\n(<1ms Hot-Reload)"| BRG
    BRG <--> RRF & AC
    B17 -.->|"Exhaustive .Proved"| B18 & REDB & BRG
    B19 -.->|"Algebraic Effect Spec"| B20
    B21 <-->|"Differential 0-Diff"| CHP
    B22 -.->|"@budget Perf Gate"| B20 & B17
```

---

## BÖLÜM 3 — 8 Büyük Faz / 36 Alt Aşamalı Ultra-Detaylı Uygulama Planı (`Faz A → Faz H`)

Her faz **4–5 mikro-aşamaya** ayrılmıştır. Bir aşamanın **Kanıt Kapısı** yeşil olmadan sonraki aşamaya geçilmez!

---

### 🦀 FAZ A — **Crate #47 `hajjbot-zero-copy` (`rkyv 0.8` + `simd-json` + `bytes` + Rust `1.101.0` `#[optimize]`)**
*Hedef: HTML/JSON/centroid/SSE parse darboğazlarını zero-copy ve zero-alloc mimariye çekmek (`<15 µs` centroid yükleme, `3x–5x` hızlı JSON/YT ayrıştırma).*

- **Aşama A.1 — Workspace `Rust 1.101.0` Modernizasyon Hazırlığı:**
  - `rust/Cargo.toml` içine `rkyv = "0.8"`, `bytes = "1"`, `simd-json = "0.14"`, `memmap2 = "0.9"`, `daachorse = "1.0"`, `redb = "2.4"`, `proptest = "1.6"` bağımlılıklarını ekle.
  - `.cargo/config.toml` içine Rust `1.101.0` **`trim-paths = "diagnostics"` / `build.profile` / ThinLTO (`lto = "thin"`, `codegen-units = 1`)** ayarlarını tanımla.
- **Aşama A.2 — `rkyv 0.8` Zero-Copy Binary Arşiv Şeması (`crates/hajjbot-zero-copy/src/archive.rs`):**
  - `ArchivedCentroidPack` (`pos_centroid: [f32; 384]`, `neg_centroid: [f32; 384]`, `lexicon_hash: [u8; 32]`, `version: u32`) ve `ArchivedGroupIndex` yapılarını `#[derive(Archive, Serialize, Deserialize)]` + `rkyv::access` doğrulamalı zero-copy okuyucusuyla yaz.
  - Diskten `memmap2` ile doğrudan zero-copy haritalama (`data/cache/tr_centroids.rkyv`, cold-load `<15 µs`!).
- **Aşama A.3 — `simd-json` + `bytes::Bytes` Vektörize Ayrıştırıcı (`crates/hajjbot-zero-copy/src/simd_parse.rs`):**
  - `#[optimize(speed)]` ile işaretli YouTube `ytInitialData` / Community Tab `backstagePostThreadRenderer` / `SearXNG :8888` JSON / `OpenCode SSE` frame ayrıştırıcıları.
  - Bozuk UTF-8 veya dev HTML gövdelerinde otomatik güvenli `serde_json` fallback'i (sıfır panik garantisi).
- **Aşama A.4 — Mevcut Motorlara Bağlantı & Benchmark (`hajjbot-fresh-pulse`, `hajjbot-bio-hopper`, `hajjbot-neural-tr`):**
  - `hajjbot-neural-tr` centroid başlangıç yüklemesini `rkyv` mmap'e bağla; `hajjbot-opencode-sse` ve `hajjbot-fresh-pulse` sıcak döngülerine `simd-json` entegre et.
- **✅ Faz A Kanıt Kapısı:** `cargo test -p hajjbot-zero-copy` (10+ birim testi PASS) + `hj.exe --compact bench-zero-copy` (`rkyv` load `<50 µs`, `simd-json` vs `serde_json` ölçülmüş hız oranı `>=2.5x`, `0` uyarı).

---

### 🗄️ FAZ B — **Crate #48 `hajjbot-redb-store` (`redb 2` Pure-Rust Zero-Copy ACID KV)**
*Hedef: Sürekli baştan yazılan ve çakışmaya açık JSON durum dosyalarını (`domain_health_registry.json`, `wpg_git_done.json`, `yt_channel_cooldowns.json`, `seen_invite_codes`, `modal_cache`) crash-safe, `fs4`-gerektirmeyen zero-copy B-Tree ACID deposuna (`data/hajjbot_fast.redb`) taşımak!*

- **Aşama B.1 — `redb 2` Tablo Şemaları & ACID Depo Çekirdeği (`crates/hajjbot-redb-store/src/lib.rs`):**
  - 5 yüksek hızlı B-Tree tablosu: `DOMAIN_HEALTH (&str -> &[u8])`, `URL_TTL_SEEN (&str -> i64)`, `INVITE_BLOOM_KV (&str -> u8)`, `YT_CHANNEL_PULSE (&str -> &[u8])`, `MODAL_VERIFY_CACHE (&str -> &[u8])`.
  - Her değer `rkyv` veya kompakt JSON byte-dilimi; okuma işlemleri **tamamen zero-copy (`ReadTransaction`)**, yazmalar atomik ACID commit!
- **Aşama B.2 — Otomatik JSON → `redb` Göç ve Çift-Okuma Uyumluluk Köprüsü:**
  - Mevcut `data/domain_health_registry.json` ve `data/wpg_git_done.json` verilerini veri kaybı olmadan (`0` kayıp) `data/hajjbot_fast.redb` içine tek seferde migre eden `migrate_legacy_json()` fonksiyonu + isteğe bağlı read-only JSON snapshot dışa aktarıcısı.
- **Aşama B.3 — `7g` TTL Süpürücü & `100.000` Kodluk `<20 µs` Seen-Filter:**
  - `sweep_expired_ttl(now_epoch)` (7 günden eski `wpg_git_done` girdilerini otomatik temizleyip yenilenen grupları yeniden keşfe açar!).
  - `contains_invite_code(code)` — tüm 22-karakter bilinen kodları `<20 µs`'de eler (SQLite'a gereksiz sorgu atmadan!).
- **Aşama B.4 — MCP Aracı #93 (`hajjbot_redb_stats`) & CLI (`hj redb-stats` / `hj redb-sweep`):**
  - `hajjbotd` içine anlık tablo satır sayıları, DB boyutu, TTL temizlik raporu ve `p99` okuma gecikmesi aracı.
- **✅ Faz B Kanıt Kapısı:** `cargo test -p hajjbot-redb-store` (paralel okuma/yazma stres testi dahil PASS) + `hj.exe --compact redb-stats` (`<50 µs` okuma ispatı, `0` bozuk kayıt).

---

### ⚡ FAZ C — **Crate #49 `hajjbot-ac-simd` (`daachorse` 4-Otomat Tek Geçiş) + Crate #50 `hajjbot-rrf-search` (`tantivy 0.24` BM25 + `ort`/`fastembed` ONNX RRF)**
*Hedef: Hem kelime/hijack/açık-sohbet taramasını `15x` hızlandırmak hem de `tantivy` BM25 + 384-dim Nöral Vektör Reciprocal Rank Fusion ile false-negative'i matematiksel olarak `0`'a indirmek!*

- **Aşama C.1 — `hajjbot-ac-simd` 4-Kanal Double-Array Aho-Corasick (`crates/hajjbot-ac-simd/src/lib.rs`):**
  - `#[optimize(speed)]` ile tek `DoubleArrayAhoCorasick` derlemesi içinde 4 etiketli kanal:
    1. `Channel::TrIslamicStem` (tüm `lexicon v11` kökleri + `ilitam`/`iho`/`aihl`/`hafize`),
    2. `Channel::HijackGambling` (`duniatogel`, `slot gacor`, `togel`, `judi online`, `casino`, `bahis`),
    3. `Channel::OpenChatSignal` (`istişare`, `sohbet`, `soru cevap`, `muzakere`, `hatim`, `cüz` vs `sadece yöneticiler`, `only admins`, `duyuru`),
    4. `Channel::ForeignSpamBlock` (sert yabancı/seküler/spam bloklisti).
  - Türkçe Unicode katlama (`İ/ı/Ş/ş/Ğ/ğ/Ü/ü/Ö/ö/Ç/ç`) tek geçişli sıfır-kopya normalleştirici.
- **Aşama C.2 — `hajjbot-rrf-search` `tantivy 0.24` İndeksi (`crates/hajjbot-rrf-search/src/bm25.rs`):**
  - `data/tantivy_groups/` altında `2.937+` grubun başlık + açıklama + kaynak + durum alanlarını indeksleyen kalıcı `tantivy 0.24` BM25 motoru (artımlı güncelleme destekli!).
- **Aşama C.3 — Reciprocal Rank Fusion (`RRF`) + İsteğe Bağlı `ort`/`fastembed` ONNX Katmanı (`crates/hajjbot-rrf-search/src/rrf.rs`):**
  - $\text{RRF}(d) = \frac{1}{60 + r_{\text{BM25}}(d)} + \frac{1}{60 + r_{\text{NeuralVec}}(d)} + \frac{1}{60 + r_{\text{Daachorse}}(d)}$.
  - Yeni gelen bir başlık (`TÜRKİYE İLİTAMLILAR` gibi) mevcut `joined` TR İslami gruplarımıza RRF komşuluk skoruyla karşılaştırılır — en yakın `Top-5` komşunun `>=4`'ü `joined` TR İslami grup ise + yabancı bloklisti temizse **anında kurtarılır!**
  - `--features onnx-e5` derleme bayrağıyla `fastembed`/`ort` (`multilingual-e5-small`) ONNX modeline sıfır kod değişikliğiyle yükseltilebilir trait katmanı.
- **Aşama C.4 — MCP Aracı #94 (`hajjbot_rrf_search`) & CLI (`hj rrf-search "<sorgu>"`):**
  - Komutan ve araştırma ajanları herhangi bir Türkçe/İslami sorgu veya aday başlık için `<5 ms`'de hibrit RRF komşuluk + sınıflandırma raporu alır.
- **✅ Faz C Kanıt Kapısı:** `cargo test -p hajjbot-ac-simd -p hajjbot-rrf-search` PASS + `daachorse` benchmark (`>=10x` hız artışı) + `TÜRKİYE İLİTAMLILAR` & `İHO` RRF top-5 komşu kurtarma kanıtı (`0` yabancı sızıntı!).

---

### 🩸 FAZ D — **Blood #17 `hajjbot-verify-models` (`pkg/verify` Exhaustive Model Checking + Mutant Yakalama) & Blood #18 `hajjbot-linear-vault` (Saf Lineer Kaynak Kasası)**
*Hedef: Kritik sistem değişmezlerini "birim testiyle umut etmek" yerine Blood `0.0.26` `pkg/verify` ile TÜM ERİŞİLEBİLİR DURUM UZAYINDA `.Proved` kanıtlamak ve kaynak sızıntılarını derleyici hatasına çevirmek!*

- **Aşama D.1 — `blood/hajjbot-verify-models/`: `TabLeaseModel` + `ZeroDriftWalModel` (`pkg/verify`):**
  - `Model<S, A>` + `verify.spec().explore()` ile:
    - `TabLeaseModel`: `open_wa_tabs <= 1` ve `reloads == 0` değişmezinin tüm `Acquire / Heartbeat / ObserveMissing / Release / Crash` geçiş dizilerinde **`.Proved`** kanıtı!
    - `ZeroDriftWalModel`: `DbInsert / DbUpdate / TriggerSeqBump / DaemonSync / CrashRecover` geçişlerinde her kararlı durumda `db_seq == csv_seq` (`liveness` + safety **`.Proved`**)!
- **Aşama D.2 — `CircuitBreaker429Model` + `ContextGovernorModel` + `verify.breaks(mutant)`:**
  - `CircuitBreaker429Model`: `circuit_open == true` iken doğrudan HTTP `chat.whatsapp.com` çağrısı **`0`** (`.Proved`!).
  - `ContextGovernorModel`: `session_role == Coordinator` (`KOMUTAN`) için `AutoCompact` eylemi **ASLA** tetiklenmez (`.Proved`!).
  - **4 Kasıtlı Mutant (`verify.breaks(mutant, proof).assert_caught()`):** Her modelin kasıtlı bozulmuş 1 mutantını yakaladığını kanıtla (testlerin gerçekten delik yakaladığının matematiksel ispatı!).
- **Aşama D.3 — `blood/hajjbot-linear-vault/` (Saf `linear` Tip Kaynak Kasası):**
  - 5 `linear struct`: `LinearTabLease`, `LinearDesktopLock`, `LinearRunSlot`, `LinearCsvTxn`, `LinearRatePermit`.
  - Her biri yalnızca kanonik tüketici (`release_lease(move l)`, `commit_csv(move tx)`, `consume_permit(move p)`) ile kapanabilir; `defer`/`errdefer` ile hata yolunda otomatik güvenli salım; `Vec.new_linear<T>()` + `drain_with` havuz testi.
- **Aşama D.4 — `DEMİRCİ-BLD` Entegrasyonu:**
  - `hajjbot-core` Blood paket envanterine `#17` ve `#18` eklenir; her `blood check + lint + test` turunda `.Proved` modeller otomatik koşar.
- **✅ Faz D Kanıt Kapısı:** `blood check`, `blood lint` (`0` uyarı), `blood test --engine vm` ve `--engine native` (tüm `.Proved` + 4 mutant yakalama + lineer tip testleri %100 PASS!).

---

### 🌊 FAZ E — **Blood #19 `hajjbot-algebraic-pipeline` (`needs/fails/provide` + `MemFs`) & Blood #20 `hajjbot-wasm-hot-scorers` (`@export` + `wasm32`)**
*Hedef: Keşif ve doğrulama kurallarını saf cebirsel etkilerle modelleyip Blood'dan GERÇEK `.wasm` (ve opsiyonel `cdylib`) üretim modülleri derlemek!*

- **Aşama E.1 — `blood/hajjbot-algebraic-pipeline/` (Cebirsel Etki Mimarisi):**
  - 5 açık etki servisi tanımı: `service NetFetch`, `service DomainGuard`, `service GroupSink`, `service AuditClock`, `service EventLog`.
  - `run_discovery_step(url: str) needs { NetFetch, DomainGuard, GroupSink, AuditClock, EventLog } fails { PipelineErr }`: dış kaynağa gizli erişim matematiksel olarak imkânsız!
  - `provide { ... }` blokları ve `std.fs.MemFs` ile 0 ağ / 0 gerçek disk kullanarak tam uçtan uca deterministik boru hattı testleri (hackli kumar sitesi `duniatogel`, ölü domain, taze `telegra.ph` sayfası, `TÜRKİYE İLİTAMLILAR` başlığı senaryoları).
- **Aşama E.2 — `blood/hajjbot-wasm-hot-scorers/` (`@export` + `std.hot` Canlı Modüller):**
  - 3 `@export` C-ABI/WASM fonksiyonu + `std.hot` güvenli opak durum kutusu:
    1. `@export("hb_score_open_chat")` — Başlık + modal açıklamasından sohbet-açık olasılığı (`0..100`) & fast-lane kararı,
    2. `@export("hb_detect_hijack")` — HTML/redirect byte diliminde kumar/cloaking/hijack skoru,
    3. `@export("hb_freshness_score")` — Keşif yaşı + kaynak tipi + 2026 sinyalinden tazelik çarpanı.
- **Aşama E.3 — Gerçek `blood build --target wasm32` (ve `cdylib` Fallback) Derleme Hattı:**
  - `scripts/build-blood-wasm.ps1`: `blood build --release --opt 3 --lto thin` ile üretim binary/WASM çıktılarını `data/wasm/blood_hot_scorers.wasm` (veya Windows native `--emit cdylib --emit-header`) olarak derler + SHA-256 manifestini `data/wasm/manifest.json` içine yazar.
- **Aşama E.4 — `blood test` + `@budget` Gecikme Testi:**
  - Her `@export` fonksiyonu `<10 µs` çalışma bütçesiyle doğrulanır.
- **✅ Faz E Kanıt Kapısı:** `blood check` + `blood lint` (`0` uyarı) + `blood test` PASS + `data/wasm/blood_hot_scorers.wasm` (ve/veya `cdylib`) başarıyla derlenmiş ve SHA-256 damgalı!

---

### 🌉 FAZ F — **Crate #51 `hajjbot-blood-bridge` (`wasmtime 31` + Blood `<1 ms` Canlı Hot-Reload Motoru)**
*Hedef: `hajjbotd` çalışma zamanını yeniden başlatmadan Blood karar modüllerini `<1 ms`'de canlı yükleyip çalıştırmak!*

- **Aşama F.1 — `wasmtime 31` Sandbox Host & Memory Boundary (`crates/hajjbot-blood-bridge/src/lib.rs`):**
  - `wasmtime::Engine` + `Store` + yakıt limiti (`consume_fuel(true)`, sonsuz döngü koruması!) + sıfır WASI ağ/dosya yetkisi (saf hesaplama sandbox'ı!).
  - Blood `wasm32` `@export` fonksiyonlarını (`hb_score_open_chat`, `hb_detect_hijack`, `hb_freshness_score`) doğrudan çağırır; platform kısıtı olursa otomatik native `cdylib` / Rust fallback'i ile `%100` kesintisiz çalışır!
- **Aşama F.2 — `<1 ms` Atomic Hot-Reload (`ArcSwap` / `RwLock` + Dosya İzleyici):**
  - `data/wasm/blood_hot_scorers.wasm` SHA-256'sı değiştiğinde `hajjbotd` yeni modülü arka planda derler, self-test vektörlerinden geçirir (PASS değilse eski modülü korur!), geçerse **`<1 ms`'de atomik swap** eder!
- **Aşama F.3 — `WA-DOGRULA v11` + `Domain Guardian` + `Fresh Pulse` Canlı Bağlantısı:**
  - `hajjbotd` gelen her adayda Blood WASM karar motorunu canlı çalıştırıp sonucu `fleet-events-chain.jsonl` telemetrisine işler.
- **Aşama F.4 — MCP Aracı #95 (`hajjbot_blood_hot_eval`) & #96 (`hajjbot_blood_hot_reload`):**
  - OpenCode ajanları (`KOMUTAN`, `DEMİRCİ-BLD`, `DENETÇİ`) canlı Blood WASM motorunu anlık sorgulayabilir ve tek çağrıyla sıfır kesintiyle reload edebilir!
- **✅ Faz F Kanıt Kapısı:** `cargo test -p hajjbot-blood-bridge` PASS + canlı `hajjbot_blood_hot_eval` çağrısı `<1 ms` + sıcak reload testi (`v1 -> v2`, `0` hata, `0` daemon restart!).

---

### 🔬 FAZ G — **Blood #21 `hajjbot-fuzz-differential` (`--fuzz`/`--seeds`/`--guard`) + Crate #52 `hajjbot-chaos-proptest` (`proptest` Çapraz-Dil Denklik) + Blood #22 `hajjbot-native-cli-bench` (`hjb-audit.exe`)**
*Hedef: Rust ve Blood arasındaki kararların 10.000+ rastgele ve düşmanca girdide BİREBİR AYNI olduğunu kanıtlamak + yerel Blood performans aracı ve `@budget` regresyon kapısı eklemek!*

- **Aşama G.1 — `blood/hajjbot-fuzz-differential/` (`blood test --fuzz --seeds --guard`):**
  - Türkçe diakritik, Arapça/Endonezce/Rusça karışık başlık, sıfır-genişlik karakter (`\u{200B}`), bozuk 21/23-karakter kod, gizli kumar redirect'leri için deterministik `--seeds 1000:250` + `--fuzz 15s` + `--guard` (bellek sınırı koruması) fuzzing paketi!
- **Aşama G.2 — `crates/hajjbot-chaos-proptest/` (Rust `proptest` + Rust ↔ Blood Differential Oracle):**
  - `proptest!` stratejileriyle 1.000+ rastgele Türkçe/yabancı/spam başlık ve 22-karakter kod üretip **hem Rust (`hajjbot-ac-simd` + `hajjbot-neural-tr`) hem Blood (`hajjbot-wasm-hot-scorers` / `hajjbot-tr-purity`)** üzerinde koşturarak **`0` kritik uyuşmazlık** doğrular!
  - Workspace genelinde Rust `1.101.0` modernizasyonu: kritik sonsuz daemon döngülerinde kararlı **`!` (never type)**, sıcak yol fonksiyonlarında **`#[optimize(speed)]`**, soğuk CLI yardım/hata yollarında **`#[optimize(size)]`**, Edition 2024 **`async || {}`** ve **`let`-chains** temizliği!
- **Aşama G.3 — `blood/hajjbot-native-cli-bench/` (`hjb-audit.exe` + `blood bench` + `@budget`):**
  - Zero-copy `view str` + `PoolTasks` ile `logs/fleet-events-chain.jsonl` & `lists/link-kayit-defteri.csv` denetleyen yerel derlenmiş Blood aracı (`blood build --release --lto thin -o bin/hjb-audit.exe`)!
  - `blood bench` + `@budget` regresyon kapısı + `blood profile` 1-ekran performans raporu!
- **Aşama G.4 — MCP Aracı #97 (`hajjbot_differential_audit`) & #98 (`hajjbot_blood_bench_status`):**
  - Son Rust ↔ Blood diferansiyel doğrulama + `blood bench` + `.Proved` model sayacını tek JSON'da sunar.
- **✅ Faz G Kanıt Kapısı:** `blood test --fuzz 10s` + `--seeds` + `--guard` PASS + `cargo test -p hajjbot-chaos-proptest` (`0` diferansiyel fark) + `bin/hjb-audit.exe` canlı çalıştırma + `blood bench` `@budget` PASS!

---

### 🚀 FAZ H — **Tam Birleşik Derleme (`52` Crate × `22` Blood), `72/72` QA Kapısı, Canlı İspat & GitHub `v11.5.0` Release**
*Hedef: `v11.0 PHOENIX` + `v11.5 HYPER-RUST × BLOOD` birleşik yığınını tek sıfır-uyarı, sıfır-drift, `Doctor 100/100` canlı üretim sürümü olarak yayınlamak!*

- **Aşama H.1 — Birleşik Release Derlemesi (`52` Rust Crate + `22` Blood Paketi + `hjb-audit.exe` + `.wasm`):**
  - `cargo build --release` (`ThinLTO`, `trim-paths`, `52` crate, **`0` uyarı, `0` hata**).
  - Tüm **`22/22` Blood paketi** `blood check` + `blood lint` (`0` uyarı) + `blood test` (`95+` VM/Native + `4` `.Proved` + `4` mutant yakalama + `--fuzz` PASS).
- **Aşama H.2 — Atomik Canlı Dağıtım (`hajjbotd v11.5.0` · `98` MCP Aracı · `37` Otomasyon):**
  - Pre-deploy SQLite + `redb` yedeği → atomic binary swap (`hj.exe`, `hajjbotd.exe`, `hjb-audit.exe`, `blood_hot_scorers.wasm`) → WMI `hajjbotd` restart → `http://127.0.0.1:8766/health` doğrulama (`version=11.5.0`, `crates=52`, `blood_packages=22`, `mcp_tools=98`, `blood_wasm_hot=true`).
- **Aşama H.3 — `72/72` Birleşik QA Kapısı (`qa-v11.ps1` `56` + `qa-v115-hyper.ps1` `16`):**
  - `qa-v115-hyper.ps1` `16` yeni kapı: (1–4) `rkyv` `<50 µs`, `simd-json`, `redb` `<50 µs`, `daachorse` `>=10x`; (5–8) `tantivy+vec` RRF, `wasmtime` Blood hot-eval `<1 ms`, atomic hot-reload, `proptest` 0-diff; (9–12) `Blood 22/22`, `pkg/verify` 4x `.Proved`, 4x mutant yakalama, `--fuzz` PASS; (13–16) `hjb-audit.exe` canlı PASS, `blood bench @budget` PASS, `98` MCP aracı doğrulaması, `Doctor 100/100` + `DENEY 8/8` + `Pre-Resume 10/10`!
- **Aşama H.4 — Commit, Zorunlu Bitiş Sinyalleri & GitHub `v11.5.0` Release:**
  - `C:\COMPUTERUSEAGENT\whatsapp-groups` commit + `logs/antigravity-done.json` + WhatsApp `alerts` + `agent_bus` + `hafizbasem/opencode-ecosystem` **`v11.5.0` Release** (`0` secret leak!).
- **✅ Faz H Final Kanıt Kapısı:** `72/72 QA PASS` · `52` Rust crate (`0` uyarı) · `22/22` Blood (`95+` test, `4` `.Proved`, `0` lint) · `98` MCP · `Doctor 100/100` · `DENEY 8/8 (drift=0)` · `Pre-Resume 10/10` · GitHub `v11.5.0` yayında!

---

## BÖLÜM 4 — Özet Envanter: Yeni Eklenen `6` Rust Crate + `6` Blood Paketi + `6` MCP Aracı

| Tip | # | Ad | Aralık 2026 Teknolojisi | Çözdüğü Darboğaz |
|---|---|---|---|---|
| 🦀 Rust | **#47** | `hajjbot-zero-copy` | `rkyv 0.8` + `memmap2` + `simd-json` + `bytes` + `#[optimize(speed)]` | Centroid/JSON/YT/SSE parse ve alloc yükü (`<15 µs`) |
| 🦀 Rust | **#48** | `hajjbot-redb-store` | `redb 2` pure-Rust ACID zero-copy B-Tree KV | JSON rewrite yarışı, `wpg_git_done` TTL, `<20 µs` seen-code |
| 🦀 Rust | **#49** | `hajjbot-ac-simd` | `daachorse` Double-Array Aho-Corasick + `#[optimize(speed)]` | Çoklu regex/contains yavaşlığı (`10x–20x` hız, 4-in-1) |
| 🦀 Rust | **#50** | `hajjbot-rrf-search` | `tantivy 0.24` BM25 + 384-dim + `ort`/`fastembed` ONNX trait | Sözlük dışı Türkçe gruplarda false-negative (`0` kaçak) |
| 🦀 Rust | **#51** | `hajjbot-blood-bridge` | `wasmtime 31` fuel-metered sandbox + `<1 ms` atomic hot-reload | Blood modüllerinin `hajjbotd` içinde canlı üretimde çalışması |
| 🦀 Rust | **#52** | `hajjbot-chaos-proptest` | `proptest` + `!` never-type + `async \|\|` + `trim-paths` + ThinLTO | Rust ↔ Blood karar uyuşmazlığı & regresyon |
| 🩸 Blood | **#17** | `hajjbot-verify-models` | `pkg/verify` `Model<S,A>` + `explore()` + `liveness` + `verify.breaks()` | 4 kritik sistem değişmezinin tüm durum uzayında `.Proved` ispatı |
| 🩸 Blood | **#18** | `hajjbot-linear-vault` | `linear` + `?Discard` + `defer`/`errdefer` + `Shared<T>` | Kilit/sekme/CSV işlem sızıntılarının derleme zamanında imkânsızlaşması |
| 🩸 Blood | **#19** | `hajjbot-algebraic-pipeline` | `needs/fails/provide` + `MemFs` | Yan-etkisiz %100 deterministik keşif boru hattı testi |
| 🩸 Blood | **#20** | `hajjbot-wasm-hot-scorers` | `@export` + `--target wasm32` + `std.hot` | Canlı üretimde `<1 ms` hot-reload çalışan Blood karar çekirdekleri |
| 🩸 Blood | **#21** | `hajjbot-fuzz-differential` | `blood test --fuzz --seeds --guard` + `verify.compare` | 10.000+ düşmanca/Unicode/hijack girdide çökme & sızıntı sıfırlama |
| 🩸 Blood | **#22** | `hajjbot-native-cli-bench` | `blood build --release --lto thin` + `blood bench` + `@budget` | Yerel süper-hızlı `hjb-audit.exe` + otomatik performans bütçe kapısı |
| 🔌 MCP | **#93–98** | `redb_stats`, `rrf_search`, `blood_hot_eval`, `blood_hot_reload`, `differential_audit`, `blood_bench_status` | `hajjbotd :8766` Streamable HTTP MCP | Komutan ve tüm ajanlara canlı Hyper-Rust/Blood kontrolü |

---

> **Durum (`Just plan`):** Bu ek plan tamamen tasarım ve doğrulama aşamasındadır; canlı sisteme dokunulmadı. Ana Plan ([ANA-PLAN-RUST-OPENCODE-2026.md](./ANA-PLAN-RUST-OPENCODE-2026.md)) ve Denetim Planı ([DENETIM-2139-VE-PLAN-v11.0.md](./DENETIM-2139-VE-PLAN-v11.0.md)) ile %100 senkronize edildi. Onayladığında **`/goal`** ile önce **`v11.0 PHOENIX` (10 Faz / 42 Alt Aşama)**, hemen ardından **`v11.5 HYPER-RUST × BLOOD` (8 Faz / 36 Alt Aşama)** — toplam **18 Faz / 78 Alt Aşama** uçtan uca hayata geçirilebilir!
