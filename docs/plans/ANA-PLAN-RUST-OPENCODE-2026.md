# ANA PLAN (`Rev 4.0 — CANLI UYGULANDI`) — `APEX-FLEET v3.0`: Rust `1.101.0` (Aralık 2026) × **Blood** (`v0.0.26` by OpenCode) Çift-Motorlu Sistem Mimarisi

> **Sürüm:** `Rev 23.0` *(Yaşayan Ana Plan — **🚀 `v10.0.0 SUPPLY-EXPLOSION · OPEN-CHAT ENGINE · ZERO-429-BYPASS` CANLI DAĞITILDI & DOĞRULANDI (`48/48 qa-v10 PASS` · `43` Rust crate `0` uyarı · `15/15` Blood paketi `49/49` VM · `88` MCP aracı · `35/36` OpenCode otomasyonu `fail=0` · `DENEY 8/8` `drift=0` · `Pre-Resume 10/10` · `Doctor 96/100` · Canlı Açık-Sohbet Katılımı `joined=136` · GitHub `hafizbasem/opencode-ecosystem` `v10.0.0`!)**: [🔬 DENETIM-1814-VE-PLAN-v10.0.md](./DENETIM-1814-VE-PLAN-v10.0.md) · [🔬 DENETIM-1148-VE-PLAN-v9.5.md](./DENETIM-1148-VE-PLAN-v9.5.md) · [🔬 DENETIM-1007-VE-PLAN-v9.0.md](./DENETIM-1007-VE-PLAN-v9.0.md) · [🩺 Kusurlar Defteri (`98/98` ✅ `K-01..K-98`)](./CANLI-KUSURLAR-VE-IYILESTIRME-PLANI-v5.0.md))*  
> **Tarih:** `2026-12-30 18:52+03:00` · **Makine:** `BASEMASKA` (`i5-8250U 4C/8T`, `11.9 GB RAM`) + `XBASEMX` (`100.x.x.x`) + `IPHONE173` (`100.x.x.x`)  
> **Canlı Durum:** **`CANLI AKTİF (LIVE · v10.0.0 SUPPLY-EXPLOSION · OPEN-CHAT)`** — **`35/36` OpenCode otomasyonu aktif (`fail=0`, `SOSYAL-DERIN v10` 6/tur Tier-0 `/git/`, `ENVANTER v10` doğrudan CSV `drift=0`, `HİCAZ`/`KAŞİF v10` Zero-429-Bypass, `DİZİN-RS v10` 21 sayfa/0 spam, `YOUTUBE-RS v10` 64 sorgu + oto-kanal `2→6` + `6s` soğuma, `TELEGRAM-RS v10` `scans=0` + 2-hop, `BIO-HOPPER v10` Jina L2, `BANDIT-V10` 184/24 açık-sohbet sorgusu)**, `hajjbotd v10.0.0` (`:8766`, `88` MCP aracı, `/warroom` v10.0), `HajjBot-SearXNG-8888` (`:8888 v8.0.0` `18+` saat), `:8765` WebPanel UP, **`43` Rust crate (`0` uyarı)**, **`15` Blood paketi (`49/49` VM, `0` lint)**, **`48/48 qa-v10 PASS`**, **`DENEY 8/8` (`drift=0`)**, **`Pre-Resume 10/10`**, **`Doctor 96/100`**, **`K-01..K-98` %100 çözüldü**, 5 saatlik sürekli Antigravity denetim & iyileştirme daemon'ı aktif.  
> **Kapsam Garantisi:** Bağlı **5 Büyük Derin Alt Plan** (Rust 12-crate workspace, Blood formal FSM, 2 Wasmtime `.wasm` skill, 30 OpenCode skill, `hajjbot-native` eklentisi, 20 otomasyon, Axum 0.8 Kokpit + TUI + BI) uçtan uca kuruldu ve gerçek canlı verilerle doğrulandı.

---

## 1. Aralık 2026 Çift-Motor Simbiyozu: Neden **Rust `1.101.0`** + **Blood by OpenCode** Birlikte?

Aralık 2026 web araştırmamız iki devrimsel sistem dilinin birbirini **kusursuz tamamladığını** kanıtladı:

### A) **Rust `1.101.0`** (*24 Aralık 2026 Kararlı Sürüm* — "Denetlenmiş Çelik Çekirdek")
- **Yeni 1.100–1.101 Özellikleri:** Fonksiyon bazlı `#[optimize(speed)]` / `#[optimize(size)]` / `#[optimize(none)]`, kararlı **never type (`!`)**, `Edition 2024`, `.cargo/config.toml` `build.profile`/`install.profile`, `async || {}` closure'ları.
- **Neden Çekirdekte?** Denetlenmiş kriptografi/TLS (**`wreq`/`rquest` BoringSSL**), resmi Tier-1 MCP SDK (**`rmcp 3.15+`**), üretim-kanıtlı Windows API (**`windows-capture` GPU**, **`uiautomation` COM**, **`windows-rs`**), **`tokio 1.47+`**, **`axum 0.8`**, **`rusqlite`/`sqlx`**, **`fastembed-rs` + `sqlite-vec` + `tantivy`**, **`Wasmtime`/`Extism`**, **`DuckDB`**, **`Eclipse Zenoh`**, **`tonic`/`quinn`**, **`Tauri 2`**, **`Ratatui`**, **`cargo-nextest`**.

### B) **Blood (`anomalyco/blood` / `blood-lang.org` — OpenCode Ekibi Anomaly Tarafından AI Ajanları İçin Tasarlanan Dil!)** ("Işık Hızında AI-Ajan & Formal Doğrulama Katmanı")
- **Neden Devrimsel?** İnsan yazım hızı için değil, **OpenCode gibi AI kodlama ajanlarının ışık hızında yazıp doğrulaması için** sıfırdan tasarlanmış LLVM + WASM derlemeli, GC'siz, `unsafe`'siz sistem dili!
- **5 Benzersiz Süper Gücü:**
  1. **`0.2 sn` Artımlı Derleme (`blood check`) + Akıllı Test Koşucusu:** Milyon satırlık projede 1 satır değişikliği `0.2 saniyede` kontrol eder; etkilenmeyen testleri atlar — OpenCode ajanları Rust derlemesi beklemeden **10x hızda** iterasyon yapar!
  2. **Lifetime (`'a`) Olmadan Derleme-Zamanı Bellek Güvenliği + `zero unsafe`:** LLM'lerin en çok takıldığı Rust `'a` lifetime karmaşası olmadan origin-inferred ownership!
  3. **Lineer Tipler (`consume exactly once`):** `TabLease`, `DesktopLock`, `AgentRunLock`, `OutboxMsg` kaynakları **lineer tip** olarak tanımlanır — hata yolunda `release()` veya `agent finish` unutmak **DERLEME HATASIDIR** (sessiz ölüm ve kilit sızıntısı matematiksel olarak imkânsızlaşır!).
  4. **Tiplenmiş Cebirsel Etkiler (`needs { sys.Fs, sys.Net, host.Http }`, `fails { ... }`):** Her fonksiyon dokunduğu dış kaynağı imzasında ilan eder → testlerde tek satırla sahte/sandbox ortamına geçilir; bir keşif eklentisi `needs` listesinde yoksa WhatsApp'a veya diske **asla dokunamaz!**
  5. **Yerleşik Model Checker (`verify`) + Property Testing + WASM Derleme + Saf Blood CLI Araçları (`bgrep`, `bjq`, `bfd`, `bdu`, `bawk`) + GPU UI (`pkg/ui`, `wgpu-native`) + OpenCode `AGENTS.md`!**
- **Dürüst Güvenlik Sınırı (Kritik Mühendislik Disiplini!):** Blood henüz `pre-alpha` olduğundan kripto/TLS/ağ güvenliği denetlenmemiştir. Bu yüzden **Rust `1.101.0` tüm TLS/kripto/OS/DB/WASM-Host sınırlarını tutar**; **Blood ise `.wasm` eklentileri (`blood build --target wasm` → Rust `Extism/Wasmtime` sandbox'a `<1 ms` hot-reload!), formal `verify` protokol doğrulayıcıları, lineer-tip iş akışı çekirdekleri, süper hızlı yerel CLI tarama (`bgrep`/`bjq`/`bfd`/`bdu`/`bawk`) ve deneysel `wgpu-native` GPU UI katmanında** sıfır riskle maksimum güçle kullanılır!

---

## 2. Çift-Motor Üst Mimari Diyagramı (`Rust 1.101.0` × `Blood` × `OpenCode`)

```mermaid
flowchart TD
    subgraph UI["Çoklu Modern Arayüzler (Alt Plan 5)"]
        TAURI["Tauri 2 Native Kokpit\n(Rust + Svelte 5)"]
        BLOOD_UI["Blood pkg/ui Kokpit\n(wgpu-native GPU 120fps)"]
        WEBUI["Axum 0.8 SSE/WS Panel\n(8765 · Mobil + Masaüstü)"]
        TUI["Ratatui 0.29 Terminal TUI\n(SSH/CLI · <10MB RAM)"]
    end

    subgraph OC["Built by OpenCode — 30+ Skill · 35+ Tool · 20 Ajan (Alt Plan 4)"]
        PLUG["@opencode/plugin + @opencode/sdk\nHooks: tool.before/after · session.idle · blood-check-loop"]
        CM["@opencode/codemode (PsychoScript VM)\n0-Token Gate + 0-LLM KÖPRÜ"]
        AGENT_BLOOD["Blood Ajan Fabrikası (0.2s blood check)\nAjanlar Yeni Skill/Parser Yazar -> verify -> .wasm Hot-Reload!"]
        FLEET["20-Ajan Filosu (opencode-go/hy4-flash#high)\nT3 KOMUTAN · T2 Uzmanlar · T1 0-Token"]
    end

    subgraph BLOOD_LAYER["BLOOD Katmanı (anomalyco/blood — Zero-Unsafe · Linear Types · needs/fails · verify)"]
        B_WASM["Blood -> WASM Skill & Kazıyıcı Paketleri\n(tr-dir, t.me, snowball, topic-scorer, parser)"]
        B_FSM["Blood Formal Verify Modelleri\n(TabLease, Guard300s, OutboxAck, DesktopLock)"]
        B_CLI["Blood Native Süper-Hızlı CLI Takımı\nbgrep · bjq · bfd · bdu · bawk + bfunnel"]
    end

    subgraph RUST_IRON["RUST 1.101.0 Çelik Çekirdek (Denetlenmiş TLS/OS/DB/WASM Host — Alt Plan 1, 2, 3)"]
        MCP["hajjbot-mcp (rmcp 3.15+ Tier-1 · 35+ Tool)\nStreamable HTTP (8766) + stdio + Dynamic WASM Tools"]
        WASM_HOST["hajjbot-wasm (Wasmtime + Extism .wit Host)\nCapability Sandbox · <1ms Atomic Hot-Reload"]
        BRAIN["hajjbot-brain (Yerel AI · 0 Bulut)\nfastembed ONNX + sqlite-vec/usearch + tantivy RRF"]
        DATA["hajjbot-db (SQLite WAL) + hajjbot-analytics (DuckDB)\n+ moka TinyLFU + governor GCRA + r16 Compile-Time Shield"]
        DISC["hajjbot-discovery\nwreq BoringSSL (JA4/H2/H3) + lol_html + 3-Katman Dedupe"]
        WIN["hajjbot-win + hajjbot-cdp\nwindows-capture GPU + WinOCR + uiautomation + chromiumoxide"]
        BUS["hajjbot-bus (Eclipse Zenoh + fs4 Audit)\n+ tracing OTLP + tonic gRPC / quinn QUIC"]
    end

    subgraph MESH["Çok-Makineli Mesh (Tailscale)"]
        PC1["BASEMASKA (i5-8250U 4C/12GB · Ana WA + OpenCode)"]
        PC2["XBASEMX (Uzak Rust+Blood Keşif/Derleme/DuckDB İşçisi)"]
    end

    UI <--> BUS
    OC <-->|"rmcp <2ms"| MCP
    AGENT_BLOOD -->|"0.2s check + verify"| B_WASM
    B_WASM -->|"<1ms Hot-Reload"| WASM_HOST
    B_FSM -.->|"Formal Proof"| DATA
    OC --> B_CLI
    MCP --> WASM_HOST
    MCP --> BRAIN
    MCP --> DATA
    MCP --> DISC
    MCP --> WIN
    DATA <--> BUS
    BUS <-->|"Zenoh / tonic / quinn"| PC2
    BUS --- PC1
```

---

## 3. 5 Büyük Derin Alt Plan Matrisi (`Rev 3.0` — Kotalar %100 Karşılandı!)

| # | Alt Plan (`Rev 3.0`) | Büyük Yazılımlar | Büyük Skills | Büyük Özellikler | Büyük Tools | Aşama | Bağlantı |
|---|---|---|---|---|---|---|---|
| **1** | **Rust `1.101` Çekirdek, Blood Linear/Verify, Yerel AI Beyin, WASM Fabrikası & `rmcp 3.15+`** | **7** Büyük Yazılım (`hajjbotd`, `hajjbot-mcp`, `hajjbot-brain`, `hajjbot-wasm`, `blood-fsm-verifier`, `hajjbot-bus`, `hj.exe`) | **6** Büyük Skill | **6** Büyük Özellik | **8** Büyük Tool | **7 Faz** (`1.1→1.7`) | 📄 [ALT-PLAN-1-RUST-CORE-DB-MCP.md](./ALT-PLAN-1-RUST-CORE-DB-MCP.md) |
| **2** | **BoringSSL Stealth HTTP/3, Blood `.wasm` Kazıyıcı Fabrikası, 3-Katman Dedupe & Snowball** | **6** Büyük Yazılım (`hajjbot-discovery`, `hajjbot-validator`, `blood-scraper-sdk`, `hajjbot-dedupe-shield`, `hajjbot-ranker`, `blood-bscan`) | **6** Büyük Skill | **6** Büyük Özellik | **7** Büyük Tool | **7 Faz** (`2.1→2.7`) | 📄 [ALT-PLAN-2-KESIF-DOGRULAMA-MOTORU.md](./ALT-PLAN-2-KESIF-DOGRULAMA-MOTORU.md) |
| **3** | **GPU/DXGI Computer Use, WinOCR, COM UIA, CDP Sidecar, Blood `Lease` & 0-LLM `KÖPRÜ`** | **6** Büyük Yazılım (`hajjbot-win`, `hajjbot-ocr`, `hajjbot-cdp`, `wa-bridge-0llm`, `blood-wa-fsm`, `wa-snowball-reader`) | **6** Büyük Skill | **6** Büyük Özellik | **7** Büyük Tool | **7 Faz** (`3.1→3.7`) | 📄 [ALT-PLAN-3-CHROME-CDP-WHATSAPP-WIN32.md](./ALT-PLAN-3-CHROME-CDP-WHATSAPP-WIN32.md) |
| **4** | **Built by OpenCode × Blood DX: `@opencode/plugin`, 0.2s Ajan Döngüsü, `30+` Skill & Token `-%92`** | **6** Büyük Yazılım (`hajjbot-native-plugin`, `blood-agent-forge`, `automations-v3-engine`, `quota-calibrator-rs`, `blood-cli-suite`, `context-governor`) | **6** Büyük Skill | **6** Büyük Özellik | **7** Büyük Tool | **7 Faz** (`4.1→4.7`) | 📄 [ALT-PLAN-4-OPENCODE-AJAN-ORKESTRASYON.md](./ALT-PLAN-4-OPENCODE-AJAN-ORKESTRASYON.md) |
| **5** | **`ajan-nexusd`, `DuckDB` BI, `Tauri 2`/`Blood GPU UI`/`Ratatui`/`Axum`, `XBASEMX` Mesh & Kaos QA** | **7** Büyük Yazılım (`ajan-nexusd`, `hajjbot-analytics`, `hajjbot-cockpit-tauri`, `blood-gpu-hud`, `hajjbot-tui`, `hajjbot-mesh`, `chaos-qa-suite`) | **6** Büyük Skill | **6** Büyük Özellik | **7** Büyük Tool | **7 Faz** (`5.1→5.7`) | 📄 [ALT-PLAN-5-KONTROL-DUZLEMI-UI-FILO-QA.md](./ALT-PLAN-5-KONTROL-DUZLEMI-UI-FILO-QA.md) |
| **TOPLAM** | **5 Büyük Derin Alt Plan (`35` Faz!)** | **`32` Büyük Yazılım** | **`30` Büyük Skill** | **`30` Büyük Özellik** | **`36` Büyük Tool** | **`35` Alt Faz** | **Yaşayan Ana Plan + 5 Alt Plan** |

---

## 4. Eski Yazılımları Sil · Yenile · Birleştir · Ayır · Yeniden İsimlendir · Oluştur (Tam Envanter)

| Eylem | Eski Yazılım / Dosya / Alışkanlık | Yeni `Rev 3.0` Karşılığı |
|---|---|---|
| **🗑️ SİL** | `comptia_*` miras adları; `websearch`/`ecosia`/`watmes`/`startpage` ölü tarayıcıları; `7` Python MCP worker; `82 KB` statik `index.html`; `639` kalıcı ölü `unchecked`; `24 Ara` `5` bayat alarm; eski `v2.29` promptlar; yetim `bridge-runner` & `10:27` sabah özeti; yavaş PowerShell `grep`/`jq`/`find` boru hatları | Sıfır miras çöpü! Hızlı dosya/JSON aramalarında **`bgrep`/`bjq`/`bfd`/`bdu`/`bawk`** (saf Blood, zero-unsafe). |
| **🔀 BİRLEŞTİR** | `tr_discovery.py` + `tr_fresh_wave.py` + `harvest_codes.py` + `search_accelerator.py` → **`hajjbot-discovery`** + **`blood-scraper-sdk`**; `fast_win32.py` + `fast_uia.py` + `window-manager.ps1` + `desktop-guard.ps1` + `opencode-ui-driver.ps1` → **`hajjbot-win`**; `web.py` + `mcp_server.py` + `live_telemetry.py` → **`hajjbotd`** | Tek sorumluluklu, sıfır tekrarsız Rust + Blood binary ailesi. |
| **✂️ AYIR** | `data/machines_fleet.json` → `config/machines.toml` (git) + `logs/runtime/fleet_state.json` (git-dışı); `priority.py` → `hajjbot-dedupe-shield` + `hajjbot-ranker`; `agent_bus` → `Eclipse Zenoh` (canlı olay) + `fs4` (APPEND-ONLY arşiv) | Temiz `git status`, bağımsız testlenebilir crate ve `.blood` paketleri. |
| **🏷️ YENİDEN İSİMLENDİR** | `comptia_bridge_code.js` → **`wa_channel_bridge.js`**; `ajan-agentd` → **`ajan-nexusd`**; `wa.ps1` → **`hj.exe`** (ince uyumluluk sarmalayıcılı `wa.ps1`) | CompTIA tamamen emekli, modern kanonik isimlendirme. |
| **✨ YENİ OLUŞTUR** | `Rust 1.101.0` (`11` crate) + **`Blood`** (`6` paket: `blood-fsm-verifier`, `blood-scraper-sdk`, `blood-wa-fsm`, `blood-agent-forge`, `blood-bscan`, `blood-gpu-hud`) + `.opencode/plugins/hajjbot-native/` + `30` Skill + `36` Tool | Dünyanın ilk **Rust `1.101` × Blood × OpenCode** hibrit otonom filo platformu! |

---

## 5. Dalga 0 (`BASEMASKA` Toolchain) + 8 Dalgalı Strangler-Fig Geçiş Haritası

```mermaid
flowchart LR
    W0["Dalga 0\nRust 1.101.0 + MSVC +\nlld + sccache + nextest +\nBlood Toolchain (WSL/LLVM)\n+ Acil Veri Temizliği"]
    W1["Dalga 1 (AP-1)\nhajjbot-core + rmcp 3.15\n+ Zenoh + Blood verify FSM"]
    W2["Dalga 2 (AP-1)\nhajjbot-brain (fastembed\n+ sqlite-vec + tantivy)\n+ hajjbot-wasm (Extism)"]
    W3["Dalga 3 (AP-2)\nwreq BoringSSL + Blood\n.wasm Kazıyıcılar +\n3-Katman Dedupe"]
    W4["Dalga 4 (AP-3)\nwindows-capture GPU +\nWinOCR + uiautomation +\n0-LLM KÖPRÜ + Blood Lease"]
    W5["Dalga 5 (AP-4)\n@opencode/plugin +\nBlood Agent Forge (0.2s) +\n30 Skill + 20 Otomasyon"]
    W6["Dalga 6 (AP-5)\najan-nexusd + DuckDB +\nAxum/Tauri2/Blood-HUD/TUI\n+ XBASEMX Mesh"]
    W7["Dalga 7 (AP-5)\nKaos QA (nextest+proptest\n+blood verify) + Kontrollü\nKademeli Aktivasyon"]

    W0 --> W1 --> W2 --> W3 --> W4 --> W5 --> W6 --> W7
```

> **Windows Blood Kurulum Notu (`BASEMASKA` Gerçekçiliği):** Blood (`anomalyco/blood`) Windows x86-64 / Clang-LLVM veya WSL2 üzerinde çalışır ve **`--target wasm`** çıktısı işletim sisteminden bağımsız olarak Windows üzerindeki Rust `Wasmtime`/`Extism` host'una doğrudan yüklenir! Dalga 0'da hem native Windows Clang/LLVM hem de gerekirse WSL2 Blood derleme hattı kurulup `blood check` (`0.2s`) + `bgrep`/`bjq`/`bfd` doğrulanır.

---

## 6. Yaşayan Plan Yönetişimi & Revizyon Günlüğü

- **Sürekli Büyüme Protokolü:** Her dalga sonunda gerçek ölçümler (hız `ms`, RAM `MB`, token/sa, `TR join/gün`, `blood check` süresi, `verify` kanıt sayısı) bu Ana Plana işlenir; yeni keşfedilen fırsatlar `ALT-PLAN-6+` olarak bağlanır.
- **`Rev 1.0` (`22:12`):** Rust `1.101.0` + OpenCode 5 Alt Plan temel iskeleti.
- **`Rev 2.0` (`22:20`):** `fastembed`+`sqlite-vec`+`tantivy` RRF, `Extism`/`Wasmtime` WASM, `Zenoh`, `DuckDB`, `Tauri 2`, `Ratatui`, Retire/Merge/Split/Rename matrisi.
- **`Rev 3.0` (`22:30`):** Gerçek **`Blood` (`anomalyco/blood` by OpenCode)** araştırması (`0.2s blood check`, linear types, `needs`/`fails` algebraic effects, `verify` model checker, `bgrep`/`bjq`/`bfd`/`bdu`/`bawk`, `pkg/ui wgpu-native`, WASM target) + **`Rust 1.101.0` (`#[optimize]`, `!` never type)** entegre edildi; her alt plan **`>=5` Büyük Yazılım · `>=5` Büyük Skill · `>=5` Büyük Özellik · `>=5` Büyük Tool · `7` Alt Faz** şartıyla devleştirildi!
