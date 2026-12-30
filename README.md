# 🚀 OpenCode Computer-Use Ecosystem (`v9.5.0 ZERO-POISON · FULL-CHANNEL · MULTI-ENGINE TURBO-BREAKOUT`)

> **Rust `1.101.0` × Blood (`v0.0.26` by OpenCode) × OpenCode `v2.6.6`**  
> Tam otonom, sıfır-sızıntılı, zehir-bağışık, çok-ajanlı masaüstü/tarayıcı/WhatsApp otomasyon, keşif, doğrulama ve kontrol düzlemi yazılım ekosistemi.

[![Version](https://img.shields.io/badge/version-v9.5.0--ZERO--POISON-blue.svg)](#sürüm-özeti)
[![Rust](https://img.shields.io/badge/Rust-43%20Crates%20%7C%200%20Warnings-orange.svg)](apps/hajjbot/rust/Cargo.toml)
[![Blood](https://img.shields.io/badge/Blood-15%20Formal%20Packages%20%7C%2047%2F47%20VM-crimson.svg)](apps/hajjbot/blood/)
[![MCP](https://img.shields.io/badge/Native%20MCP-88%20Tools%20%2B%20Warroom%20v9.5-purple.svg)](apps/hajjbot/rust/crates/hajjbot-mcp/src/lib.rs)
[![OpenCode](https://img.shields.io/badge/OpenCode-20%20Agents%20%7C%2062%20Skills%20%7C%2021%20Commands-green.svg)](opencode/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 🧭 Mimari Genel Bakış

```mermaid
flowchart TD
    subgraph OC["🧠 OpenCode v2.6.6 Yürütme Düzlemi (opencode/)"]
        AGENTS["20 Özel Ajan\n(KOMUTAN, KATILIM, KÖPRÜ, KAŞİF, HİCAZ, DEMİRCİ-BLD, DENETÇİ...)"]
        SKILLS["62 Özel Skill & 21 Slash Komut\n(research-*, commander-*, blood-fsm-verify, r16-plane-guard)"]
        PLUGINS["2 Yerel OpenCode Eklentisi\n(hajjbot-native + ajan-guardian)"]
        AUTOS["35+ Otonom Zamanlanmış Otomasyon\n(0-LLM Code-Gate + T2/T3 Uzmanlar)"]
    end

    subgraph RUST["⚙️ HajjBot v9.5.0 Çift-Motorlu Çekirdek (apps/hajjbot/)"]
        DAEMON["hajjbotd (:8766)\nAxum 0.8 + 88 Native MCP Aracı + Inline Warroom v9.5"]
        CLI["hj CLI (43 Rust Crate)\nZero-LLM Motorlar, fs4 Global HTTP Pacing, Poison-Quarantine, SHA-256 Event Ledger"]
        BLOOD["15 Blood Formal Paketi (47/47 VM, 0 Lint)\nLineer Kilitler, Pace FSM, TR Purity, ModalLease, PoisonGuard"]
        JS["Browser Akışları (browser/*.js)\nWA-DOGRULA v9.5 Zehir-Bağışık 22-Kar Modal · LINK Staging Join · Bridge v5"]
    end

    subgraph SEARCH["🔎 SearXNG Hydra v8.0.0 (apps/searxng-hydra/)"]
        SEARX["Yerel 0-CAPTCHA Meta-Arama (:8888)\n6 Temiz Motor + BoringSSL primp + Jina L2 Yedekleme"]
    end

    subgraph CTRL["🛡️ Ajan Altyapı Kiti v3.2.0 (apps/ajan-altyapi-kiti/)"]
        AGENTD["ajan-agentd (:28900)\nHafıza, Arşiv, Çok-Ajanlı Masaüstü Kilidi, Filo Sağlığı"]
    end

    OC <--> DAEMON
    OC <--> AGENTD
    DAEMON <--> CLI
    CLI <--> BLOOD
    CLI <--> SEARX
    AUTOS --> JS
```

---

## 📦 Monorepo İçeriği

| Klasör | İçerik | Öne Çıkanlar |
|---|---|---|
| [`apps/hajjbot/`](apps/hajjbot/) | **HajjBot v9.5.0 (`ZERO-POISON · FULL-CHANNEL`)** | **43 Rust crate** (`hj`, `hajjbotd`, `hajjbot-mcp` 88 araç, `hajjbot-mcp-app` Warroom v9.5, `hajjbot-tui` Ratatui, `hajjbot-bi` DuckDB, `hajjbot-uia-dxgi`, `hajjbot-smart-ingest` `fs4` global pacing + poison quarantine, `hajjbot-youtube-miner`, `hajjbot-nextjs-dir`, `hajjbot-telegram-graph`, `hajjbot-bio-hopper`, `hajjbot-query-mutator`, `hajjbot-jina-archive`), **15 Blood paketi (`47/47` VM)**, tarayıcı JS akışları (`WA-DOGRULA v9.5`, `join_flow`, `wa_channel_bridge_v5`), Python çekirdek & 7-kanal WhatsApp hijyeni, 42-kapılı QA (`qa-v95.ps1`). |
| [`apps/searxng-hydra/`](apps/searxng-hydra/) | **SearXNG Hydra v8.0.0** | Yerel `:8888` 0-CAPTCHA meta-arama motoru (`ddgs` + `primp` BoringSSL + otomatik `r.jina.ai` 429→primp yedeklemesi + 0-UAC Windows görev kurulumu). |
| [`apps/ajan-altyapi-kiti/`](apps/ajan-altyapi-kiti/) | **Ajan Altyapı Kiti v3.2.0** | `ajan-agentd` yerel kontrol düzlemi (`:28900`), ajan hafızası, masaüstü tek-sahiplik kilidi, OpenCode şablonları ve doğrulama testleri. |
| [`opencode/`](opencode/) | **OpenCode Tam Ajan Paketi** | **20 ajan** ([`agents/`](opencode/agents/)), **21 slash komut** ([`commands/`](opencode/commands/)), **62 skill** ([`skills/`](opencode/skills/)), **2 yerel eklenti** ([`plugins/`](opencode/plugins/)), anonimleştirilmiş yapılandırma şablonları ([`templates/`](opencode/templates/)) ve tek-komut kurulum betiği. |
| [`assets/hajjbot-icons/`](assets/hajjbot-icons/) | **Çok-Kanallı WhatsApp İkonları** | 7 ayrı operasyon kanalı için özel grup profil ikonları. |
| [`scripts/`](scripts/) | **Senkronizasyon, Sağlık & Sıfır-Sızıntı** | [`sync-from-live.ps1`](scripts/sync-from-live.ps1), [`secret-scan.py`](scripts/secret-scan.py), [`stack-health.ps1`](scripts/stack-health.ps1). |
| [`docs/`](docs/) | **Yaşayan Mimari & Denetim Planları** | Ana Plan (`Rev 22.0`), 5 Büyük Alt Plan, `PLAN v8.0`, `DENETIM-6SAAT-VE-PLAN-v8.5`, `DENETIM-1007-VE-PLAN-v9.0`, `DENETIM-1148-VE-PLAN-v9.5`, `89/89` çözülmüş canlı kusur defteri. |

---

## ⚡ Hızlı Kurulum (Temiz Bir Makinede)

### 1. OpenCode Ajan, Komut, Skill ve Eklenti Yığınını Kur
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\opencode\install-opencode-stack.ps1
```

### 2. Rust Çekirdeğini Derle (`43` Crate)
```powershell
cd apps\hajjbot\rust
cargo build --release --bin hj --bin hajjbotd
```

### 3. Yapılandırma Dosyalarını Oluştur (Gizli Anahtarlar Git'e Girmez!)
```powershell
Copy-Item apps\hajjbot\config.example.json apps\hajjbot\config.json
Copy-Item opencode\templates\opencode.example.json "$env:USERPROFILE\.config\opencode\opencode.json"
# API anahtarlarını kendi ortam değişkenlerinize / yerel config dosyalarınıza girin.
```

### 4. Blood Formal Paketlerini Doğrula (`15/15` Paket)
```powershell
cd apps\hajjbot
.\rust\target\release\hj.exe --compact forge
```

### 5. Push Öncesi Sıfır-Sızıntı Güvenlik Taraması
```powershell
python .\scripts\secret-scan.py
```

---

## 🛡️ Güvenlik & Mimari İlkeler

- **Kontrol Düzlemi Ayrımı (`r16-strict-v1`):** Altyapı/test katmanı ile yürütme katmanı (OpenCode) kod düzeyinde ayrılmıştır (`exit 42`).
- **Kalıcı WhatsApp Sekme Yasası:** Hiçbir otomasyon yeni WhatsApp sekmesi açmaz veya mevcut sekmeyi yenilemez; tüm link doğrulama (`WA-DOGRULA`) ve katılımlar (`KATILIM`) tek yerleşik `LINK` sohbeti üzerinden yürür.
- **Sıfır Gizli Anahtar Garantisi:** Bu depo veritabanı (`.sqlite3`), log, `.env`, API anahtarı, çerez veya canlı WhatsApp oturumu **içermez**. Her senkronizasyon [`scripts/secret-scan.py`](scripts/secret-scan.py) ve GitHub Actions `gitleaks` kapısından geçer.

Ayrıntılar için bkz. [`ARCHITECTURE.md`](ARCHITECTURE.md) ve [`SECURITY.md`](SECURITY.md).
