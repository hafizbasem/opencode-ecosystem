# 🚀 OpenCode Computer-Use Ecosystem (`v11.5.0 PHOENIX · HYPER-RUST 1.101 × BLOOD 0.0.26`)

> **Rust `1.101.0` × Blood (`v0.0.26` by OpenCode) × Wasmtime `31` × OpenCode `v2.6.6`**  
> Tam otonom, sıfır-sızıntılı, nöral+SIMD hibrit, canlı Blood-WASM hot-reload'lu, çok-motorlu masaüstü/tarayıcı/WhatsApp otomasyon, keşif, doğrulama ve kontrol düzlemi yazılım ekosistemi.

[![Version](https://img.shields.io/badge/version-v11.5.0--PHOENIX--HYPER-blue.svg)](#sürüm-özeti)
[![Rust](https://img.shields.io/badge/Rust-52%20Crates%20%7C%200%20Warnings-orange.svg)](apps/hajjbot/rust/Cargo.toml)
[![Blood](https://img.shields.io/badge/Blood-22%20Packages%20%7C%2066%2F66%20VM%20%7C%2036k%20Fuzz-crimson.svg)](apps/hajjbot/blood/)
[![MCP](https://img.shields.io/badge/Native%20MCP-98%20Tools%20%2B%20Wasmtime%2031-purple.svg)](apps/hajjbot/rust/crates/hajjbot-mcp/src/lib.rs)
[![QA](https://img.shields.io/badge/QA%20Gates-72%2F72%20PASS-brightgreen.svg)](apps/hajjbot/scripts/qa-v115.ps1)
[![OpenCode](https://img.shields.io/badge/OpenCode-20%20Agents%20%7C%2036%20Automations-green.svg)](opencode/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 🧭 Mimari Genel Bakış

```mermaid
flowchart TD
    subgraph OC["🧠 OpenCode v2.6.6 Yürütme Düzlemi (opencode/)"]
        AGENTS["20 Özel Ajan\n(KOMUTAN, KATILIM, KÖPRÜ, KAŞİF, HİCAZ, DEMİRCİ-BLD, DENETÇİ...)"]
        SKILLS["62 Özel Skill & 21 Slash Komut\n(research-*, commander-*, blood-fsm-verify, r16-plane-guard)"]
        PLUGINS["2 Yerel OpenCode Eklentisi\n(hajjbot-native + ajan-guardian)"]
        AUTOS["36 Aktif Otonom Otomasyon (0 Fail)\n(TAZE-NABIZ + 0-LLM Code-Gate + Context Governor v11)"]
    end

    subgraph RUST["⚙️ HajjBot v11.5.0 Çift-Motorlu Çekirdek (apps/hajjbot/)"]
        DAEMON["hajjbotd (:8766)\nAxum 0.8 + 98 Native MCP + WAL Zero-Drift Daemon + Wasmtime 31"]
        CLI["hj CLI (52 Rust 1.101 Crates · 0 Warnings · ThinLTO)\nneural-tr · domain-guardian · fresh-pulse · rkyv · redb · daachorse 29x · tantivy RRF · proptest"]
        BLOOD["22 Blood 0.0.26 Paketi (66/66 VM · 36,696 Fuzz · 0 Lint)\nVerify Modelleri · Linear Vault · Algebraic MemFs · WASM Hot Scorers (21.9us)"]
        JS["Browser Akışları (browser/*.js)\nWA-DOGRULA v11 (modal_desc) · SOSYAL-DERIN v11 (7d TTL) · LINK Staging Join · Bridge v5"]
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
| [`apps/hajjbot/`](apps/hajjbot/) | **HajjBot v10.0.0 (`SUPPLY-EXPLOSION · OPEN-CHAT`)** | **43 Rust crate** (`hj`, `hajjbotd`, `hajjbot-mcp` 88 araç, `hajjbot-mcp-app` Warroom v10.0, `hajjbot-events` `Mutex+fs4` SHA-256 ledger, `hajjbot-smart-ingest` `3.5s` `fs4` pacing + poison quarantine, `hajjbot-youtube-deep` `64` sorgu + `6s` soğuma + oto-kanal, `hajjbot-nextjs-dir` `21` sayfa Tier-0 İslami `/git/`, `hajjbot-telegram-graph` `scans=0` + 2-hop, `hajjbot-bio-hopper` Jina L2, `hajjbot-query-mutator` `184` sorgu / `24` açık-sohbet), **15 Blood paketi (`49/49` VM)**, `48`-kapılı QA (`qa-v10.ps1`). |
| [`apps/searxng-hydra/`](apps/searxng-hydra/) | **SearXNG Hydra v8.0.0** | Yerel `:8888` 0-CAPTCHA meta-arama motoru (`ddgs` + `primp` BoringSSL + otomatik `r.jina.ai` 429→primp yedeklemesi + 0-UAC Windows görev kurulumu). |
| [`apps/ajan-altyapi-kiti/`](apps/ajan-altyapi-kiti/) | **Ajan Altyapı Kiti v3.2.0** | `ajan-agentd` yerel kontrol düzlemi (`:28900`), ajan hafızası, masaüstü tek-sahiplik kilidi, OpenCode şablonları ve doğrulama testleri. |
| [`opencode/`](opencode/) | **OpenCode Tam Ajan Paketi** | **20 ajan** ([`agents/`](opencode/agents/)), **21 slash komut** ([`commands/`](opencode/commands/)), **62 skill** ([`skills/`](opencode/skills/)), **2 yerel eklenti** ([`plugins/`](opencode/plugins/)), anonimleştirilmiş yapılandırma şablonları ([`templates/`](opencode/templates/)) ve tek-komut kurulum betiği. |
| [`assets/hajjbot-icons/`](assets/hajjbot-icons/) | **Çok-Kanallı WhatsApp İkonları** | 7 ayrı operasyon kanalı için özel grup profil ikonları. |
| [`scripts/`](scripts/) | **Senkronizasyon, Sağlık & Sıfır-Sızıntı** | [`sync-from-live.ps1`](scripts/sync-from-live.ps1), [`secret-scan.py`](scripts/secret-scan.py), [`stack-health.ps1`](scripts/stack-health.ps1). |
| [`docs/`](docs/) | **Yaşayan Mimari & Denetim Planları** | Ana Plan (`Rev 23.0`), 5 Büyük Alt Plan, `PLAN v8.0`, `DENETIM v8.5`, `DENETIM v9.0`, `DENETIM v9.5`, `DENETIM v10.0`, `98/98` çözülmüş canlı kusur defteri. |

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
