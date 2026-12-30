# 🏗️ Sistem Mimarisi — `OpenCode Computer-Use Ecosystem v8.5.0`

Bu belge, `Rust 1.101.0`, `Blood v0.0.26 (by OpenCode)` ve `OpenCode v2.6.6` etrafında kurulu çok-ajanlı ekosistemin katmanlarını, veri akışını ve güvenlik sınırlarını özetler.

## 1. Dört Katmanlı Mimari

1. **OpenCode Yürütme & Orkestrasyon Katmanı (`opencode/`)**
   - **20 Uzman Ajan:** `KOMUTAN` (T3 egemen koordinatör), `KATILIM`, `KÖPRÜ`, `KAŞİF`, `HİCAZ`, `DEMİRCİ-BLD`, `DENETÇİ`, `RADAR`, `operator`, `researcher`, `reviewer` ve özel alt-ajanlar.
   - **62 Skill & 21 Slash Komut:** Her sosyal medya/keşif kaynağı (`research-youtube-pro`, `research-telegram-pro`, `research-bio-osint-pro`, `research-directories-pro`, `research-tr-forums-pro`...) ve her operasyonel protokol (`r16-plane-guard`, `wa-permanent-tab-law`, `blood-fsm-verify`, `commander-sovereign-doctrine`...) modüler skill dosyalarına ayrılmıştır.
   - **2 Native OpenCode Eklentisi:** `hajjbot-native` (ham `ingest --raw` engeli, güvenli araç kancaları) ve `ajan-guardian` (oturum hijyeni ve kilit koruması).

2. **Çift-Motorlu Rust + Blood Çekirdeği (`apps/hajjbot/`)**
   - **Rust `1.101.0` (`43` Crate — Güvenilir Sistem & Ağ Sınırı):**
     - `hajjbotd`: Axum 0.8 HTTP + SSE + Streamable HTTP MCP sunucusu (`88` araç) + inline `Warroom` MCP Uygulaması.
     - `hajjbot-cli` (`hj`): `<5ms` yerel CLI, `modal-batch`, `ingest-verified`, `funnel`, `forge`, `security --verify-chain`, `bus`, `som-smart`, `youtube-deep`, `nextjs-dir`, `telegram-mine`, `bio-hopper`, `query-mutate`, `jina-archive`.
     - `hajjbot-lexicon` & `hajjbot-smart-ingest`: Rust↔Python `%100` pariteli Türkçe İslami sınıflandırıcı (`K-56` sıfır yabancı sızıntı kalkanı), 4-katmanlı `already_member` kalkanı, paylaşımlı üstel HTTP 429 devre kesici (`10m→30m→2h→6h`).
     - `hajjbot-events`: Kurcalamaya dayanıklı SHA-256 hash-zincirli olay defteri (`fleet-events-chain.jsonl`) + DLQ.
     - `hajjbot-uia-dxgi`: Win32 UI Automation + DXGI yakalama (konsol/daemon pencerelerini otomatik dışlar).
     - `hajjbot-tui` (Ratatui) & `hajjbot-bi` (DuckDB gömülü analitik).
   - **Blood `v0.0.26` (`15` Formal Paket — `45/45` VM Testi, `0` Lint):**
     - Lineer kaynak tipleri (`TabLease`, `ModalLease`, `DesktopLock`) ile kilit sızıntısı derleme zamanında imkânsız kılınır.
     - Matematiksel durum makineleri: `hajjbot-pace-fsm`, `hajjbot-tr-purity`, `hajjbot-modal-validator`, `hajjbot-bridge-fsm`, `hajjbot-parity`, `hajjbot-push-coalesce` vb.
     - **Güvenlik Sınırı:** TLS/kripto/OS/DB sınırları tamamen Rust'ta; formal doğrulama ve iş akışı durum makineleri Blood'da tutulur.

3. **Sıfır-429 Doğrulama & Çok-Motorlu Keşif (`WA-DOGRULA` + `SearXNG Hydra`)**
   - `browser/wa_web_modal_validator.js`: Harici `chat.whatsapp.com` HTTP `429` sınırına hiç çarpmadan, mevcut `wa-join` sekmesinin `LINK` sohbetinde WhatsApp Web'in kimlik doğrulamalı WebSocket modalından grup adı, üye sayısı ve durumunu okur (`hj modal-batch` → `LINK` modal → `hj ingest-verified`).
   - `apps/searxng-hydra/`: Yerel `:8888` meta-arama + BoringSSL `primp` + `r.jina.ai` L2 (`429 → primp` otomatik yedekli).

4. **Yerel Kontrol Düzlemi (`apps/ajan-altyapi-kiti/`)**
   - `ajan-agentd` (`:28900`): Makine/filo sağlığı, kalıcı ajan hafızası, eser arşivi ve iki-katmanlı masaüstü tek-sahiplik kilidi.

## 2. Derin Plan Arşivi

Tüm tarihsel ve yaşayan mimari kararlar [`docs/plans/`](docs/plans/) altında yer alır:
- [`ANA-PLAN-RUST-OPENCODE-2026.md`](docs/plans/ANA-PLAN-RUST-OPENCODE-2026.md)
- [`PLAN-v8.0-APEX-OMNI-DISCOVERY-15X.md`](docs/plans/PLAN-v8.0-APEX-OMNI-DISCOVERY-15X.md)
- [`DENETIM-6SAAT-VE-PLAN-v8.5.md`](docs/plans/DENETIM-6SAAT-VE-PLAN-v8.5.md)
- [`CANLI-KUSURLAR-VE-IYILESTIRME-PLANI-v5.0.md`](docs/plans/CANLI-KUSURLAR-VE-IYILESTIRME-PLANI-v5.0.md)
