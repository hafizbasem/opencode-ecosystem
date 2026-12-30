# 🛡️ Güvenlik Politikası (`SECURITY.md`)

## 1. Sıfır Gizli Anahtar & Sıfır PII İlkesi

Bu depoya **asla** aşağıdakiler eklenmez:
- API anahtarları (`OpenRouter`, `OpenAI`, `Anthropic`, `Google`, `GitHub PAT`, `Tailscale` anahtarları)
- Canlı veritabanları (`*.sqlite3`, `*.db`), günlükler (`logs/`), ekran görüntüleri veya sohbet geçmişleri
- Canlı WhatsApp davet bağlantıları, telefon numaraları, oturum çerezleri veya `.env` / `auth.json` dosyaları
- Derlenmiş çalıştırılabilir ikililer (`*.exe`, `*.dll`, `*.wasm`)

Her senkronizasyon [`scripts/sync-from-live.py`](scripts/sync-from-live.py) ile otomatik anonimleştirilir ve [`scripts/secret-scan.py`](scripts/secret-scan.py) + `.gitleaks.toml` CI kapısıyla doğrulanır.

## 2. Kontrol Düzlemi Ayrımı (`r16-strict-v1`)

- Altyapı/mühendislik düzlemi doğrudan ajan iş akışlarını çalıştıramaz (`hj plane --require-opencode` → `exit 42`).
- Tüm otonom yürütme yalnızca resmi OpenCode API ve otomasyon katmanı üzerinden gerçekleşir.

## 3. Çift-Motor Güvenlik Sınırı (`Rust` vs `Blood`)

- **Rust `1.101.0`:** Tüm ağ/TLS (BoringSSL), dosya sistemi, SQLite WAL, kriptografik SHA-256 hash zinciri ve Win32 API sınırlarını taşır.
- **Blood `v0.0.26`:** Yalnızca saf formal doğrulama (`blood check / lint / test --engine vm`), lineer kaynak kanıtları ve deterministik durum makineleri için kullanılır; ağ/kripto sınırlarına doğrudan erişmez.

## 4. Güvenlik Açığı Bildirimi

Bir güvenlik sorunu veya yanlışlıkla sızmış yapılandırma tespit ederseniz lütfen herkese açık Issue açmak yerine depo sahibine doğrudan bildirin.
