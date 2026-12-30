# ALT PLAN 1 (`Rev 3.0`) — Rust `1.101.0` Çelik Çekirdek, Blood Lineer/Verify Motoru, Yerel AI Beyin, WASM Fabrikası & `rmcp 3.15+`

> **Bağlı Ana Plan:** [ANA-PLAN-RUST-OPENCODE-2026.md](./ANA-PLAN-RUST-OPENCODE-2026.md) (`Dalga 1–2`)  
> **Sürüm:** `Rev 3.0` · **Kapsam Kotası:** **`7` Büyük Yazılım · `6` Büyük Skill · `6` Büyük Özellik · `8` Büyük Tool · `7` Aşama (`1.1 → 1.7`)**

---

## 1. Büyük Yazılımlar (`7` Adet — Rust `1.101.0` + Blood)

| # | Yazılım Adı | Dil / Yığın | Görevi & Eski Yazılımın Yerine Geçişi |
|---|---|---|---|
| **S1.1** | **`hajjbotd` (Ana Çekirdek Daemon)** | **Rust `1.101.0`** (`tokio 1.47`, `#[optimize(speed)]`, `!` never type) | `7` Python MCP worker + `web.py` + `wa.ps1` sıcak yollarını tek `<35 MB` RAM'li native daemon'da birleştirir. |
| **S1.2** | **`hajjbot-mcp` (`rmcp 3.15+` Sunucusu)** | **Rust `1.101.0`** (`rmcp`, `rmcp-macros`, `schemars`, Streamable HTTP + `stdio`) | Resmi Tier-1 MCP (`2026-07-28`); dinamik `.wasm` araçlarını `notifications/tools/list_changed` ile sıcak yayınlar. |
| **S1.3** | **`hajjbot-brain` (Yerel Hibrit AI Beyin)** | **Rust `1.101.0`** (`fastembed-rs` ONNX + `sqlite-vec`/`usearch` + `tantivy` RRF) | 0-bulut, 0-LLM-token çok-dilli vektör + BM25 RRF arama, semantik sınıflandırma ve ajan hafızası (`<2 ms`). |
| **S1.4** | **`hajjbot-wasm` (Sıcak WASM Skill Host)** | **Rust `1.101.0`** (`Wasmtime` Component Model `.wit` + `Extism` + `notify`) | Blood ve Rust ile derlenen `.wasm` Skill/Tool modüllerini `<1 ms` atomik hot-reload ile yetenek-tabanlı sandbox'ta çalıştırır. |
| **S1.5** | **`blood-fsm-verifier` (Formal Protokol Doğrulayıcı)** | **Blood** (`anomalyco/blood` — linear types, `needs`/`fails`, `verify` model checker) | `TabLease`, `Guard300sCap100`, `OutboxAck` ve `AgentRunLock` durum makinelerini lineer tiplerle kodlayıp **derleme zamanında sıfır kilit sızıntısı ve sıfır deadlock** ispatlar (`0.2s blood check`)! |
| **S1.6** | **`hajjbot-bus` (Olay Veri Yolu & Alarm Motoru)** | **Rust `1.101.0`** (`Eclipse Zenoh` + `fs4` OS-kilitli APPEND-ONLY) | Dosya polling'ini bitiren mikrosaniyelik pub/sub + `resolve_alarm` + otomatik `MaskedInviteCode` sızıntı önleme. |
| **S1.7** | **`hj.exe` (Ultra-Hızlı Native CLI)** | **Rust `1.101.0`** (`#[optimize(size)]`, `clap`, `hajjbotd` RPC istemcisi) | `280 ms` PowerShell/Python `wa.ps1` yerine `<3 ms` native CLI (`wa.ps1` ince uyumluluk sarmalayıcısı olarak korunur). |

---

## 2. Büyük Özellikler (`6` Adet)

1. **Derlenmiş `r16-strict-v1` Tip Zırhı (`OpenCodePlaneProof`):** Antigravity sürecinden mutasyon çağrısı derleme/tip seviyesinde `exit 42 / HTTP 403` ile durdurulur; süreç soy ağacı native Win32 API ile `<0.5 ms` ölçülür.
2. **Blood Lineer-Tip Sıfır-Kilit-Sızıntısı Garantisi:** `TabLease` ve `RunLock` lineer değerler olarak "tam olarak 1 kez tüketilmek" zorundadır — `finally` unutulması veya sessiz ölüm kaynaklı kilit asılı kalması imkânsızlaşır.
3. **Blood `verify` Sonlu-Durum Model Kanıtlama:** Üretime çıkmadan önce her protokol değişikliğinde tüm olası eşzamanlı geçişler (`50` ajan yarışı, çökme, ağ kopması) Blood'ın yerleşik `verify` motoruyla formal olarak doğrulanır.
4. **Sıfır-Kesintili `<1 ms` WASM Hot-Reload:** `skills/wasm/*.wasm` klasörüne yeni derlenmiş Blood/Rust `.wasm` düştüğü anda `hajjbot-wasm` doğrular, atomik `RwLock` ile değiştirir ve OpenCode'a yeni aracı anında bildirir.
5. **Hibrit RRF (Vektör + BM25) Anlamsal Çekirdek:** `fastembed` + `sqlite-vec` + `tantivy` ile hem tam-kelime hem anlamsal sorgu tek `<2 ms` çağrıda birleşir (`lazy-unload` ile `11.9 GB` RAM dostu).
6. **`MaskedInviteCode` Tip-Güvenli Log Hijyeni & `resolve_alarm`:** Ham davet kodları hiçbir loga sızamaz; `resolve_alarm` ile `24 Ara` bayat alarmları kapatılır ve `wa-join ok` olunca otomatik kapanış çalışır.

---

## 3. Büyük Skills (`6` Adet — `.opencode/skills/` + Blood `.wasm`)

1. **`rust-blood-dual-core-ops`:** `hajjbotd` + `blood-fsm-verifier` yaşam döngüsü, `HAJJBOT_ENGINE=rust|python` sıcak geçiş ve `VACUUM INTO` yedek yönetimi.
2. **`blood-formal-model-verify`:** Kritik durum makinelerini (lease, outbox, guard) Blood `needs`/`fails` + `verify` ile formal modelleyip ispatlama skill'i.
3. **`wasm-skill-factory-hotreload`:** `wit/hajjbot-skill.wit` sözleşmesine uygun Blood veya Rust `.wasm` Skill yazma, `0.2s blood check`, sandbox doğrulama ve `<1 ms` sıcak yükleme.
4. **`hybrid-rag-memory-master`:** `fastembed + sqlite-vec + tantivy` RRF ile 2,035+ grup, sohbet günlüğü ve geçmiş kararlarda anlamsal bilgi çıkarımı.
5. **`zenoh-event-bus-orchestrator`:** `Eclipse Zenoh` konu ağaçları (`fleet/bus/**`, `fleet/alarms/**`, `fleet/lease/**`), `resolve_alarm` ve sıfır-kayıp denetim yönetimi.
6. **`r16-security-boundary-auditor`:** `OpenCodePlaneProof`, CSRF/Bearer fail-closed panel güvenliği ve `MaskedInviteCode` sızıntı denetimi.

---

## 4. Büyük Tools (`8` Adet — `rmcp 3.15+` & CLI)

1. **`hajjbot_status` / `hajjbot_funnel`:** `<2 ms` birleşik sistem, DB WAL, `moka` önbellekli canlı huni ve sağlık özeti.
2. **`hajjbot_groups_search` (Hibrit RRF):** Vektör + BM25 tam-metin + filtreli grup araması (`<3 ms`).
3. **`hajjbot_memory_rag`:** Tüm geçmiş kararlar, olaylar ve ajan hafızasında çok-dilli anlamsal RAG sorgusu.
4. **`hajjbot_skill_scaffold` + `hajjbot_skill_reload`:** Yeni Blood/Rust `.wasm` skill şablonu üretme, doğrulama ve sıfır kesintiyle sıcak yükleme.
5. **`hajjbot_skill_run`:** Yüklenen herhangi bir `.wasm` skill'ini yetenek-kısıtlı sandbox'ta çalıştırma.
6. **`hajjbot_bus` (`post/tail/inbox/drain/alarm/resolve_alarm`):** `Zenoh` + `fs4` çift-katmanlı iletişim ve bayat alarm çözümü.
7. **`hajjbot_tab_lease` (Lineer FSM):** `Free/Held/YieldRequested/Degraded` tek-sahip kilit ve adil devir yönetimi.
8. **`hajjbot_verify_protocols`:** `blood verify` formal model kontrolünü ve `r16` kalkan testini tek çağrıda koşturup kanıt raporu dönen araç.

---

## 5. Aşamalı Derin Uygulama Planı (`Faz 1.1 → Faz 1.7`)

- **Faz 1.1 — Toolchain & Workspace Kurulumu:** `Rust 1.101.0` + MSVC + `lld-link` + `sccache` + `cargo-nextest` + **Blood (`anomalyco/blood`, `blood check` + `bgrep`/`bjq`/`bfd`)** kurulumu; `rust/` workspace ve `blood/` monorepo iskeleti (`jobs=4`).
- **Faz 1.2 — Tip-Güvenli Çekirdek & `r16` Kalkanı (`hajjbot-types`, `hajjbot-security`):** `MaskedInviteCode`, `OpenCodePlaneProof`, native Win32 süreç soy ağacı, `exit 42` testleri.
- **Faz 1.3 — Blood Formal Doğrulama Çekirdeği (`blood-fsm-verifier`):** `TabLease`, `Guard300sCap100`, `OutboxAck` ve `AgentRunLock` lineer tiplerle Blood'da yazılır → `blood check` (`0.2s`) + `blood verify` (`0` deadlock, `0` leak kanıtı!) + `.wasm` çıktısı.
- **Faz 1.4 — SQLite WAL + `moka` + `governor` (`hajjbot-db`, `hajjbot-core`):** Mevcut `hajjbot.sqlite3` ile sıfır-migrasyon tam uyum, `PRAGMA data_version` cache, gölge parite (`100/100` Python eşleşmesi).
- **Faz 1.5 — Yerel AI Beyin (`hajjbot-brain`):** `fastembed-rs` (lazy INT8) + `sqlite-vec`/`usearch` + `tantivy` + RRF füzyonu; `2,035` grubun indekslenmesi (`<10 sn`).
- **Faz 1.6 — Hot-Reload WASM Fabrikası (`hajjbot-wasm`) & `Eclipse Zenoh` (`hajjbot-bus`):** `wit/hajjbot-skill.wit`, `Extism`/`Wasmtime` + `notify` watcher; `Zenoh` pub/sub + `fs4` ayna + `resolve_alarm` (5 bayat `24 Ara` alarmının kapatılması!).
- **Faz 1.7 — `rmcp 3.15+` Tek-Süreçli MCP & `hj.exe` Strangler-Fig Geçişi:** Streamable HTTP (`8766/mcp`) + `stdio`; `7` Python MCP süreci → **`1` Rust süreci (`<35 MB`)**; `wa.ps1` `HAJJBOT_ENGINE=auto` köprüsü; `cargo-nextest` + `blood test` + `270/270` Python uyumluluk PASS.
