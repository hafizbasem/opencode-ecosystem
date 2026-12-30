# ALT PLAN 5 (`Rev 3.0`) — `ajan-nexusd`, `DuckDB` BI, `Tauri 2` / `Blood GPU HUD` / `Ratatui` / `Axum`, `XBASEMX` Mesh & Kaos QA

> **Bağlı Ana Plan:** [ANA-PLAN-RUST-OPENCODE-2026.md](./ANA-PLAN-RUST-OPENCODE-2026.md) (`Dalga 6–7`)  
> **Sürüm:** `Rev 3.0` · **Kapsam Kotası:** **`7` Büyük Yazılım · `6` Büyük Skill · `6` Büyük Özellik · `7` Büyük Tool · `7` Aşama (`5.1 → 5.7`)**

---

## 1. Büyük Yazılımlar (`7` Adet — Rust `1.101.0` + Blood)

| # | Yazılım Adı | Dil / Yığın | Görevi & Eski Yazılımın Yerine Geçişi |
|---|---|---|---|
| **S5.1** | **`ajan-nexusd` (Modern Kontrol Düzlemi `28900`)** | **Rust `1.101.0`** (`Axum 0.8` + `hajjbot-brain` RRF + Windows Named Mutex) | `AJAN-ALTYAPI-KITI` `ajan-agentd` yenilemesi; semantik `ajan_memory_search` (`<2 ms`), OS tek-kilit, tam geriye uyumlu `ajan_*` MCP sözleşmesi. |
| **S5.2** | **`hajjbot-analytics` (Gömülü Sütunsal BI Motoru)** | **Rust `1.101.0`** (`DuckDB` bundled, `memory_limit='256MB'`) + `tracing-opentelemetry` (OTLP) | SQLite OLTP'yi yormadan 10.000+ koşu/deneme/token satırında `<30 ms` ROI, Z-skor anomali, p50/p95/p99 gecikme ve USD maliyet analitiği. |
| **S5.3** | **`hajjbot-web-cockpit` (`8765` Reaktif Web Panel)** | **Rust `Axum 0.8` + `Tower-HTTP 0.6` + `Svelte 5` + `Tailwind v4`** (`rust-embed` tek binary) | Monolitik `82 KB` `index.html` + polling `web.py` tamamen silinir; `Zenoh → SSE/WS` sıfır-polling canlı huni, WASM skill mağazası ve tek-tık `Suspend/Resume`. |
| **S5.4** | **`hajjbot-cockpit-tauri` (Native Masaüstü Kokpiti)** | **Rust `Tauri 2` + `Svelte 5`** | Sistem tepsisi (tray) ikonu, yerel Windows bildirimleri, tek tıkla `ops-split` düzeni ve çok-makineli canlı komuta merkezi. |
| **S5.5** | **`blood-gpu-hud` (120 FPS Native GPU Filo HUD'ı)** | **Blood** (`pkg/ui` + `wgpu-native` + `needs { host.Zenoh }`) | Blood'ın yerleşik GPU-hızlandırmalı UI kütüphanesiyle ultra-hafif, 120 FPS canlı ajan nabız/huni/token göstergesi (deneysel modern vitrin + canlı monitör!). |
| **S5.6** | **`hajjbot-tui` (SSH / Terminal Kokpiti)** | **Rust `1.101.0`** (`Ratatui 0.29` + `crossterm`, `<10 MB` RAM) | Uzaktan SSH/Tailscale veya PowerShell içinden klavye-odaklı canlı grafikler, log akışı, `DuckDB` sorguları ve tek-tuş kontrol (`hj tui`). |
| **S5.7** | **`hajjbot-mesh` & `chaos-qa-suite` (Filo Ağı + Kaos Testleri)** | **Rust `1.101.0`** (`tonic` gRPC + `quinn` QUIC + `Eclipse Zenoh` + `cargo-nextest` + `proptest`) + **Blood `verify`** | `BASEMASKA ↔ XBASEMX` Tailscale mTLS/QUIC iş dağıtımı + `<5 sn` süreç-izole paralel testler + 1.000+ kaos/özellik + formal `verify` kanıt paketi. |

---

## 2. Büyük Özellikler (`6` Adet)

1. **Sıfır-Polling 4-Arayüzlü Canlı Kokpit (`Web` + `Tauri 2` + `Blood GPU HUD` + `Ratatui TUI`):** Dört arayüz de tek `hajjbotd` + `Zenoh` + `DuckDB` veri kaynağından `<100 ms` gerçek zamanlı beslenir.
2. **Gömülü `DuckDB` + `OTLP` Dağıtık İzleme (`tracing`):** Her `discovery → validate → claim → staging → apply` zinciri tek `trace_id` ile uçtan uca izlenir; dar boğazlar ve token anomalileri milisaniye hassasiyetinde raporlanır.
3. **`BASEMASKA ↔ XBASEMX` Dayanıklı `gRPC/QUIC` İş Dağıtımı:** `XBASEMX` çevrimiçi olduğunda 0-token Rust `wreq` dizin taraması, `og:title` doğrulama, Blood `.wasm` derleme ve `DuckDB` analitiği otomatik offload edilir; çevrimdışıyken `0` hata ve `0` sahte alarm!
4. **7/24 Temiz `git status` (Konfigürasyon vs. Çalışma Zamanı Ayrımı):** `data/machines_fleet.json` ayrılır → `config/machines.toml` (git-takipli) + `logs/runtime/fleet_state.json` (`.gitignore`); `post-commit` sentinel hizalamasıyla `sentinel_synced_with_head` daima `true`.
5. **Üçlü Otomatik Kalite Kalkanı (`cargo-nextest` + `proptest` + `blood verify`):** Rust `<5 sn` paralel test + `proptest` kaos fuzzing + Blood `0.2s` formal model kontrol + `270/270` Python uyumluluk + `16/16` Node harness → **`E2E 8/8`**, **`pre_resume 10/10`**, **`doctor 100/100`**.
6. **Sıcak Yedek (`VACUUM INTO` + `zstd`) + Tek-Anahtar Rollback (`HAJJBOT_ENGINE=python`):** 14 günlük otomatik sıkıştırılmış yedek rotasyonu + izole `restore_drill` + `<10 sn` sıfır-veri-kaybı geri dönüş garantisi.

---

## 3. Büyük Skills (`6` Adet)

1. **`duckdb-bi-and-otel-analyst`:** `DuckDB` SQL analitik sorguları ve `tracing` OTLP span'larıyla kaynak ROI, p95 gecikme ve token burn-rate kök-neden analizi.
2. **`multi-ui-cockpit-builder`:** `Axum 0.8` SSE/WS + `Svelte 5`, `Tauri 2` masaüstü, `Ratatui` TUI ve **Blood `pkg/ui` (`wgpu-native`)** kokpit modülleri geliştirme.
3. **`tailscale-mesh-offload-engineer`:** `BASEMASKA ↔ XBASEMX` `tonic` gRPC / `quinn` QUIC / `Zenoh` düğüm eşleştirme, mTLS güvenliği ve iş yükü dengeleme.
4. **`chaos-proptest-and-blood-verify-qa`:** `cargo-nextest`, `proptest` özellik testleri, Blood `verify` formal kanıtları ve `E2E 8/8` / `pre_resume 10/10` regresyon mühendisliği.
5. **`zero-drift-release-and-gitops`:** Statik/runtime dosya ayrımı, temiz `git status`, otomatik `sentinel` senkronu, `VACUUM INTO + zstd` yedekleme ve `restore_drill`.
6. **`phased-canary-activation-commander`:** `T+0 → T+60 dk` kademeli aktivasyon, canlı KPI doğrulama ve tek-tuş `suspend` / `HAJJBOT_ENGINE=python` geri dönüş yönetimi.

---

## 4. Büyük Tools (`7` Adet)

1. **`hajjbot_duckdb_query`:** Salt-okunur sütunsal SQL BI aracı (günlük/saatlik huni, kaynak ROI, token USD, p50/p95/p99, `<30 ms`).
2. **`hajjbot_otel_trace_inspect`:** Son hatalı veya yavaş `trace_id` akışlarını adım adım span süreleriyle döner.
3. **`hajjbot_mesh_status` / `hajjbot_mesh_offload`:** `BASEMASKA ↔ XBASEMX` `QUIC/gRPC` gecikmesi, işçi kapasitesi ve uzak 0-token keşif/derleme görevi gönderimi.
4. **`hajjbot_chaos_qa_run`:** `cargo-nextest` + `proptest` + `blood verify` + `node harness` + `E2E 8/8` + `pre_resume 10/10` tek çağrıda birleşik doğrulama raporu.
5. **`hajjbot_backup_and_drill`:** Kilit-blokesiz `VACUUM INTO` + `zstd` sıcak yedek + 14g rotasyon + izole geri yükleme tatbikatı.
6. **`ajan_nexus_memory` (Hibrit RRF):** `ajan-nexusd` üzerinde `fastembed + tantivy` anlamsal hafıza kaydetme ve arama (`<2 ms`).
7. **`hajjbot_tui_launch` / `hajjbot_cockpit_focus`:** `Ratatui` TUI, `Tauri 2` kokpit veya `Blood GPU HUD` yüzeylerini tek komutla açma/odaklama.

---

## 5. Aşamalı Derin Uygulama Planı (`Faz 5.1 → Faz 5.7`)

- **Faz 5.1 — `ajan-nexusd` (`28900`) & Konfigürasyon/Runtime Ayrımı:** `ajan-agentd` → `ajan-nexusd` (`Axum 0.8` + RRF hafıza + OS Named Mutex); `data/machines_fleet.json` → `config/machines.toml` + git-dışı `logs/runtime/fleet_state.json`; `post-commit` sentinel senkronu.
- **Faz 5.2 — `hajjbot-analytics` (`DuckDB`) & `tracing` OTLP:** Gömülü `DuckDB` analitik görünümleri, `hajjbot_duckdb_query` aracı, uçtan uca `trace_id` span altyapısı.
- **Faz 5.3 — `hajjbot-web-cockpit` (`Axum 0.8` + `Svelte 5` SSE/WS):** Monolitik `82 KB` HTML'in silinmesi, `rust-embed` tek-binary reaktif panel, `Zenoh → SSE`, fail-closed CSRF/Bearer `401/403` + `200` testleri.
- **Faz 5.4 — `hajjbot-tui` (`Ratatui`), `hajjbot-cockpit-tauri` (`Tauri 2`) & `blood-gpu-hud` (`pkg/ui wgpu-native`):** 3 ek modern arayüzün tek veri omurgasına bağlanması.
- **Faz 5.5 — `hajjbot-mesh` (`BASEMASKA ↔ XBASEMX` `tonic` + `quinn` + `Zenoh`):** Tailscale mTLS/QUIC işçi protokolü; çevrimdışı-sıfır-hata ve çevrimiçi-otomatik-offload doğrulaması.
- **Faz 5.6 — `chaos-qa-suite` & Yedek Tatbikatı:** `cargo-nextest` (`<5 sn`), `proptest` (`1,000+` kaos senaryosu), `blood verify`, `270/270` Python, `16/16` Node, `E2E 8/8`, `pre_resume 10/10`, `doctor 100/100`, `VACUUM INTO + zstd` + `restore_drill`.
- **Faz 5.7 — Kontrollü Kademeli Aktivasyon & `T+60 dk` Canlı KPI Denetimi *(Yalnızca Kullanıcı Onayıyla!)*:**
  - Chrome `wa-join` penceresi (`score=100`, `wa_windows=1`, `0` yeni sekme) doğrulaması → `T+0` 0-token `T1-CODE` + 0-LLM `KÖPRÜ` + `DİZİN-RS` → `T+5` `TARAYICI-WA` (`Links` kartopu) → `T+10` `KATILIM` → `T+20` düşük-frekanslı `HİCAZ`/`KAŞİF` → `T+60` tam KPI kanıtı & `ANA PLAN Rev 4.0` güncellemesi!
