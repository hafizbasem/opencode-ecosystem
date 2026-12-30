# AJAN ALTYAPI KITI v3.2 – Windows 11 Çoklu Makine (Kişisel + Ofis) Uzaktan Ajan Altyapısı

Bu kit, Windows 11'de **kişisel** (`personal`) ve **ofis** (`work`) bilgisayarlarını **OpenCode Desktop**, **OpenCode Mobile (metin + canlı sesli arama)** ve **yerel kontrol düzlemi (`ajan-agentd`)** üzerinden güvenli, profil tabanlı ve sıfır harici npm bağımlılığıyla yönetmek için hazırlanmıştır.

Kitte şifre veya API anahtarı **yoktur**; tüm sırlar (API anahtarları dâhil) hedef PC'de Windows **DPAPI** (`CurrentUser`) + dar NTFS ACL kasasında (`%LOCALAPPDATA%\<agentRootName>\secrets\`) saklanır ve yalnızca süreç belleğine yüklenir.

- **OpenCode paylaşılan servis + yerel Guardian v3.2 eklentisi + MCP `2025-11-25` köprüsü (`ajan`):** OpenCode `127.0.0.1:28894` dinler; uzak masaüstü/mobil erişim **Tailscale Serve HTTPS** (`pair.ps1 -Tailscale -ConfigureServe -IncludePanel`: `443` OpenCode + `8443` `/panel` & `/mcp`) veya **OpenTunnel** (`pair.ps1`) ile yapılır (ham `28894` portu firewall ve Tailscale `grants` politikasında kapalıdır). Çalışma zamanı eklentisi (**`plugins/ajan-guardian.mjs`**), `windows_PowerShell`/`FileSystem`/`Registry` dâhil sır/`env-*.txt`/`service.json`/DPAPI erişimini ve katastrofik disk/OS komutlarını (`max` modda bile) canlı engeller, V4 döngü tavanını ve `desktop-lock.json` Hands-Off kilidini kod düzeyinde uygular, gerçek DPAPI hex + sağlayıcı anahtarlarını buluta çıkmadan maskeler ve olayları `logs/guardian.jsonl` dosyasına yazar. Ajan, `secrets\` dosyalarına hiç dokunmadan 13 araçlı **`ajan_*` MCP `2025-11-25` köprüsü** (sürüm müzakereli, `annotations` + `outputSchema` + `structuredContent` destekli; stdio `ajan-mcp` veya DNS-rebinding korumalı Streamable HTTP `POST/DELETE /mcp`) ile çalışır.
- **Node.js 24 LTS+ kontrol düzlemi (`src/agentd.mjs`, sıfır harici bağımlılık):** Varsayılan **`node:sqlite` WAL** durum deposu (`state.db`, otomatik JSON göçü + `busy_timeout=5000`), paylaşılan OpenCode servisine **`--attach`** canlı eki, `opencode run --format json` NDJSON ayrıştırıcı, çok makineli filo (`GET /v1/fleet` + `ajanctl fleet`), `src/ui/panel.html` v3 mobil komuta merkezi (`GET /panel`), seri iş kuyruğu + `AbortSignal`/`taskkill /T /F` gerçek iptal, BM25 bilgi indeksi, hash-chain audit defteri ve OpenRouter yedek zekâ.
- **Bilgisayar kullanımı (Aralık 2026):**
  - **Tarayıcı (birincil):** OpenCode Browse (gerçek Chrome profili, daraltılmış `"Agents"` sekme grubu, **Lend a Tab**, **Handoff**, WebMCP `document.modelContext`); profilde isteğe bağlı `browser.fallback` (`chrome-devtools-autoconnect` Chrome 144+ veya `playwright-bridge`).
  - **Masaüstü:** `CursorTouch/Windows-MCP` (`desktop.*` profil bloğundan yönetilen sürüm, ölçek, `excludeTools`, UIA `Snapshot` önceliği ve `ajan_desktop_lock` karşılıklı dışlama).
- **Şablonlar + Profiller (`profiles/`, `templates/`):** 2 ajan (`operator`, salt-okunur `researcher`), 6 Türkçe skill (`whatsapp-kontrol`, `tarayici-kontrol`, `masaustu-otomasyon`, `derin-arastirma`, `hafiza-yonetimi`, `uygulama-kur`) ve 6 slash komutu (`/whatsapp`, `/tarayici`, `/arastir`, `/kur`, `/ozet`, `/durum`).

> Ayrıntılı belgeler: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/CHECKLIST.md](docs/CHECKLIST.md) · [docs/BROWSER-DECISION.md](docs/BROWSER-DECISION.md) · [docs/TELEFON-KURULUM.md](docs/TELEFON-KURULUM.md) · [docs/THREAT-MODEL.md](docs/THREAT-MODEL.md) · [docs/ANTIGRAVITY-CHANGES.md](docs/ANTIGRAVITY-CHANGES.md)

---

## 1. İnce İstemci ve Model Politikası

| İlke | Kural |
|---|---|
| **İnce istemci (`resources.tier: "thin"`)** | Kişisel PC (~10 GB boş RAM) / Ofis PC (~9 GB boş RAM) / paylaşımlı entegre GPU (~2 GB): yerel LLM, embedding modeli, Whisper, ağır derleme, Docker/WSL imajı ve headless Playwright **asla kurulmaz**. `agentd` Node heap sınırı **160 MB** (`--max-old-space-size=160`). |
| **Birincil model (sabit)** | Her zaman **`opencode-go/muse-ember-1.1#max`** (Meta: Muse Ember 1.1, OpenCode Go, max effort). Kök `opencode.jsonc` `model` alanı varyant tutmadığı için `#max` ajan ve komut tanımlarında taşınır. |
| **Yedek zekâ (OpenRouter)** | Yalnız OpenCode Go erişilemediğinde metin işleri için otomatik devreye girer: **`meta/muse-ember-1.1`** (`only: ["google-vertex/global"]`, `allow_fallbacks: false`, `reasoning.effort: "max"`). Masaüstü aracı yoktur; `action` sınıfı işler `blocked` olur. |

---

## 2. Hızlı Başlangıç

### Kurulum (Kişisel Base Laptop veya Ofis PC)
1. Kit klasörünü PC'ye al → **`BASLAT.cmd`** çalıştır.
   - Kit, `profiles\*.json` içindeki `machine.hostname` alanını otomatik kontrol eder: kayıtlı şahsi base laptop (**`XBASEMX`**) otomatik **`personal`** olarak tanınır; kiti **diğer iş PC'sine** taşıdığında yeni makineyi otomatik algılayıp **`work`** profilini önerir!
   - Yeni/diğer PC'yi tek komutla tanıtmak ve çift yönlü filo eşlemesi (`personal` ↔ `work`) yapmak için **`BASLAT.cmd` → `5`** veya:
     ```powershell
     .\scripts\enroll-device.ps1 -Profile work -MaxAccess
     ```
   - Komut satırından kurulum: `powershell -NoProfile -ExecutionPolicy Bypass -File .\apply.ps1` (profili otomatik tanır; elle seçmek için `-Profile personal` / `-Profile work`)
2. Yönetici gerektiren adımlar (`connectivity`, `opencode`, `controlplane`, `system`) için UAC'de **Evet** (yönetici olmadan yalnızca kullanıcı alanı kurulumu için `.\scripts\07-controlplane.ps1 -SkipTask`).
3. `apply.ps1`, kit OneDrive altındaysa kilit sorunlarını önlemek için önce `%LOCALAPPDATA%\AjanKit-src\<profil>` altına temiz `robocopy /MIR` ile kopyalar ve oradan çalıştırır.

### Seçenekli Adım Çalıştırma
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\apply.ps1 -Profile work -Steps config,tools
powershell -NoProfile -ExecutionPolicy Bypass -File .\apply.ps1 -Profile work -Steps connectivity,opencode,controlplane,system
powershell -NoProfile -ExecutionPolicy Bypass -File .\apply.ps1 -Profile work -Steps verify
# Geçici profil değeri ezme:
powershell -NoProfile -ExecutionPolicy Bypass -File .\apply.ps1 -Profile personal -Set machine.label=EV,whatsapp.mode=draft
```

### Kurulum Adımları (`all`)

| # | Adım | Yönetici? | Ne yapar |
|---|------|-----------|----------|
| 0 | `preflight` | Hayır | Profil, sistem, BitLocker, Chrome, OpenCode, ağ, görevler raporu (`logs\preflight.log`) |
| 1 | `config` | Hayır | `rendered\<profil>\opencode\*` dosyalarını `%USERPROFILE%\.config\opencode\` altına yedekli kopyalar |
| 2 | `research` | Hayır | `secretKeys` listesindeki API anahtarlarını gizli sorar → **DPAPI kasasına** yazar (`-PurgePlainEnv` ile eski düz-metin Registry temizliği) |
| 3 | `connectivity` | **Evet** | Tailscale, RustDesk, OpenSSH Server (`sshd_config` `Match` öncesi global anahtar-only), firewall (yalnız SSH 22; ham `28894` kapalı) |
| 4 | `opencode` | **Evet** | Resmi `winget` (`Anomaly.OpenCode.Desktop`) ile OpenCode bulur/kurar, DPAPI şifre üretir, `127.0.0.1:28894` servisi + `<taskPrefix>-OpenCode` (`RestartCount=3`) görevini yazar |
| 5 | `tools` | Hayır | İmzalı `winget` (`astral-sh.uv`) ile `uv` + Python & `windows-mcp` ön indirme, `@opencode/browse` + `opencode.jsonc` drift uyarısı |
| 6 | `controlplane` | **Evet** | Node.js LTS, zarif durdurma + atomik staging kopya (`test/` hariç), SQLite WAL state, DPAPI tokenlar, `ajan-mcp`/`ajanctl` PATH shim'leri, `<taskPrefix>-ControlPlane` (`RestartCount=5`) |
| 7 | `system` | **Evet** | AC güç ayarları, `<taskPrefix>-Chrome`, süresiz `<taskPrefix>-Watchdog` (Tailscale Serve + `browse` izlemeli); Autologon varsayılan kapalı (yalnız `-EnableAutologon`) |
| 8 | `verify` | Hayır | OK/WARN/FAIL raporu (`logs\verify.log`): Guardian eklentisi, canlı `POST /mcp` (`2025-11-25`), SQLite WAL, DPAPI hijyen, Tailscale Serve, S7 sertleştirme, `tools-lock` |
| 9 | `pair` | Hayır | OpenCode Mobile / uzak Desktop eşleştirme QR/link (`pair.ps1`) |

---

## 3. OpenCode Desktop ve Mobile Bağlantısı (Aralık 2026)

OpenCode arka plan servisi güvenlik gereği **yalnız `127.0.0.1:28894`** dinler (ADR-02). Düz HTTP `http://<ip>:28894` veya düz-metin parola paylaşımı kullanılmaz.

- **Önerilen (Özel Tailscale Ağı — Desktop + Mobile):**
  ```powershell
  # İlk seferde hem 443 OpenCode hem 8443 /panel & /mcp Serve yayını + pairing linki/QR üretir:
  .\pair.ps1 -Tailscale -ConfigureServe -IncludePanel
  # Serve zaten tanımlıysa:
  .\pair.ps1 -Tailscale
  ```
  - **Diğer PC (OpenCode Desktop):** *Settings → Connection → Add connection* ekranına pairing linkini yapıştır (30 günlük kalıcı oturum jetonu açılır).
  - **Telefon (OpenCode Mobile):** Aynı QR/linki okut (Tailscale telefonda açıkken doğrudan özel ağdan bağlanır; canlı **Voice Call** ve onay kartları çalışır).
- **Her Yerden (OpenTunnel — Tailscale olmadan mobil):**
  ```powershell
  .\pair.ps1
  ```
- **Aynı Wi-Fi / LAN:**
  ```powershell
  .\pair.ps1 -Local
  ```
- **Kalıcı kurtarma (reboot sonrası):** Ayrıntılar için [docs/TELEFON-KURULUM.md](docs/TELEFON-KURULUM.md).

---

## 4. Profil Mimarisi (`profiles/`)

`profiles\_defaults.json` ortak tabandır; `work.json` ve `personal.json` onu derin birleştirir. Tüm alanlar `profiles/profile.schema.json` ile doğrulanır.

| Blok | Temel Alanlar | Etki |
|---|---|---|
| `machine` | `label`, `role`, `displayName` | Prompt başlıkları, rapor/yedek etiketleri |
| `opencode` | `port` (`28894`), `hostname` (`127.0.0.1`), `agent`, `researcherAgent`, `permissionMode`, `defaultModel`, `agentModel` | Paylaşılan servis, ajan dosyaları, izin/politika kuralları |
| `desktop` | `version` (`0.9.1`), `pythonVersion` (`3.14`), `screenshotScale` (`0.75`), `maxImageSize` (`1280x720`), `preferUiaSnapshot`, `coordinateLock`, `excludeTools[]` | `mcp.servers.windows`, `03-tools.ps1` ön yükleme ve `masaustu-otomasyon` skill'i |
| `browser` | `engine` (`browse`), `tabGroup` (`Agents`), `webmcp` (`true`), `fallback` (`none` \| `chrome-devtools-autoconnect` \| `playwright-bridge`) | `tarayici-kontrol` skill'i ve seçilirse `mcp.servers.chrome_devtools` / `playwright` |
| `whatsapp` | `enabled`, `mode` (`auto` \| `draft` \| `readonly` \| `off`) | `whatsapp-kontrol` ve `operator` politikası |
| `guardian` | `enabled`, `maxConsecutiveSameTool` (`8`), `maxSessionToolCalls` (`60`), `enforceDesktopLock`, `redactToolOutput`, `tagUntrustedContent` | Yerel OpenCode `plugins/ajan-guardian.mjs` koruyucu eklentisi |
| `fleet` | `peers[]` (`{ id, label, role, opencodeUrl?, controlPlaneUrl?, notes? }`) | Çok makineli `OFIS` ↔ `KISISEL` sağlık yoklaması (`/v1/fleet`, `ajan_fleet_status`, `ajanctl fleet`, `/panel`) |
| `controlPlane` | `port` (`28900`), `concurrency` (`1`), `opencodeJsonFormat` (`true`), `attachToService` (`true`), `mcpTransport` (`stdio` \| `http`), `stateBackend` (`auto` \| `sqlite` \| `json`), `schedules[]`, `hooks{}`, `webhooks[]` | `ajan-agentd`, `mcp.servers.ajan` (stdio veya Streamable HTTP `/mcp`), canlı servis eki (`--attach`), varsayılan SQLite WAL state, zamanlayıcı ve webhook'lar |
| `access` | `tailscale`, `rustdesk`, `ssh`, `rdp`, `tailnetCidr`, `wakeOnLan` (`{ enabled, macAddress, broadcast, port }`) | Ağ, firewall, SSH ve şema doğrulamalı Wake-on-LAN |
| `fallback` | `model: "meta/muse-ember-1.1"`, `providerOnly: ["google-vertex/global"]`, `reasoningEffort: "max"` | OpenRouter yedek zekâ |
| `resources` | `tier: "thin"`, `localLlm: false`, `headlessBrowser: false`, `controlPlaneNodeHeapMb: 160` | İnce istemci koruması |

---

## 5. Kontrol Düzlemi (`ajan-agentd`) ve Yerel MCP Köprüsü (`ajan-mcp`)

OpenCode ajanları kontrol düzlemine ham HTTP/token okumadan doğrudan **`ajan_*` MCP araçları** üzerinden erişir (`mcp.servers.ajan` → `ajan-mcp`):

| MCP Aracı | Yetki | Görevi |
|---|---|---|
| `ajan_status` / `ajan_fleet_status` / `ajan_guardian_events` | read | Yerel problar (OpenCode, canlı MCP, Chrome, Browse, Tailscale Serve, disk/RAM, `agentd` bellek) + filo (`OFIS` ↔ `KISISEL`) + Guardian güvenlik olayları |
| `ajan_memory_search` | read | `kind=memory` araması + otomatik `ageDays` / `stale90d` (>90 gün) eskitme uyarısı |
| `ajan_memory_save` | admin | `trust: user\|agent\|web` ve kaynak zorunlu hafıza kaydı (sır/token içeren metni reddeder) |
| `ajan_artifact_save` / `ajan_artifact_get` / `ajan_artifacts_search` | admin / read | Kalıcı rapor/kanıt arşivi ve BM25 arama |
| `ajan_desktop_lock` | read / admin | `status\|acquire\|heartbeat\|release` — Windows-MCP fare/klavye Hands-Off kilidi |
| `ajan_jobs_list` / `ajan_tasks_get` | read | Kuyruk ve uzun görev takibi |
| `ajan_ask` | admin | Yedek zekâ (OpenRouter) sorgusu veya `wait=false` arka plan görevi |
| `ajan_confirm_action` | — | Yapılandırılmış MRTR onay kartı kaydı |

> `researcher` subagent'ı frontmatter politikasıyla salt-okunurdur; tüm mutasyon (`ajan_memory_save`, `ajan_artifact_save`, `ajan_desktop_lock`, `ajan_ask`, `windows_*`, `browse_click`/`fill`/`eval`) araçları kapalıdır.

### CLI Kullanımı (`ajanctl`)
Kurulum sonrası `ajanctl` doğrudan `PATH` içindedir (geliştirme sırasında `node src/bin/ajanctl.mjs`):
```powershell
node src/bin/ajanctl.mjs detect                # Bu PC'yi hostname'den otomatik tanır (work/personal)
node src/bin/ajanctl.mjs render --all          # Tüm profilleri (work + personal) render eder
node src/bin/ajanctl.mjs doctor [--fix]        # Şema, şablon, sürüm ve runtime bütünlüğü
node src/bin/ajanctl.mjs status                # DPAPI token'ı şeffaf çözerek /health + /v1/status
node src/bin/ajanctl.mjs fleet                 # Filodaki diğer PC'lerin paralel sağlık durumu
node src/bin/ajanctl.mjs guardian --tail 20    # Guardian güvenlik engeli/redaksiyon olayları
node src/bin/ajanctl.mjs bundle                # Diğer PC (iş PC) için sıfır-sır aktarım paketi + SHA256SUMS
node src/bin/ajanctl.mjs jobs --limit 10       # Son işler (JSON veya SQLite state)
node src/bin/ajanctl.mjs audit --verify        # Çevrimdışı hash-chain adli doğrulama
node src/bin/ajanctl.mjs ask "3 maddede özetle" # Yedek zekâ (OpenRouter)
node src/bin/ajanctl.mjs token rotate          # Yeni DPAPI admin token üretir (--agent-token ile read)
node src/bin/ajanctl.mjs backup                # secrets ve logs hariç tam yapılandırma/arşiv yedeği
node src/bin/ajanctl.mjs acceptance            # Canlı agentd uçtan uca duman testi
```

HTTP API sözleşmesinin tamamı `GET /openapi.json` (30 uç, OpenAPI 3.1; `POST/DELETE /mcp` Streamable HTTP `2025-11-25`, `GET /v1/fleet` ve `GET /v1/guardian` dâhil) ve `GET /panel` (`src/ui/panel.html` v3.2 Komuta Merkezi) üzerinden sunulur.

---

## 6. Klasör Yapısı

```text
AJAN-ALTYAPI-KITI/
├─ BASLAT.cmd                 ← Profili sorar, apply.ps1'i başlatır
├─ apply.ps1                  ← Profil render + adım orkestrasyonu (OneDrive korumalı)
├─ pair.ps1                   ← OpenCode Mobile / Desktop eşleştirme (-Tailscale / -Local / OpenTunnel)
├─ README.md · CHANGELOG.md · VERSION · LICENSE · NOTICE.md
├─ profiles/                  ← _defaults.json, work.json, personal.json, profile.schema.json
├─ templates/                 ← AGENTS.md, 2 ajan, Guardian eklentisi, 6 skill, 6 komut, manifest.json
├─ rendered/                  ← ajanctl render --all çıktıları (work/, personal/)
├─ src/                       ← Sıfır bağımlılıklı Node kontrol düzlemi, MCP köprüsü, ui/panel.html, ajanctl CLI, testler
├─ scripts/                   ← 00-preflight..07-controlplane, config-apply, secret-store, tools-lock, restic...
├─ runtime/                   ← Start-OpenCodeElevated.ps1, Start-ControlPlane.ps1, agent-watchdog.ps1
├─ tests/pester/              ← PowerShell 5.1 parse, ASCII-only ve canlı DPAPI testleri
├─ docs/                      ← ARCHITECTURE.md, CHECKLIST.md, BROWSER-DECISION.md, decisions/, archive/...
└─ env/                       ← api-keys.env.example
```

---

## 7. Geliştirme, Test ve Doğrulama Kapıları

```powershell
cd src
npm run lint    # Tüm .mjs sözdizimi + tüm .ps1 saf ASCII (PS 5.1) + JSON + VERSION paritesi
npm test        # node --test (çekirdek, sunucu, güvenlik/sertleştirme, MCP, NDJSON runner, evals)
npm run ci      # node --test + render --all + doctor
cd ..
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-Pester -Path .\tests\pester -PassThru"
```

- **Sıfır bağımlılık:** `src/package.json` `dependencies: {}` (CI doğrular).
- **PowerShell 5.1 + saf ASCII:** Tüm `.ps1` dosyaları hem `npm run lint` hem Pester tarafından bayt düzeyinde denetlenir.

---

## 8. Güvenlik Özeti

- **Sırlar (E1 / D2):** Tüm şifre/token/anahtarlar `%LOCALAPPDATA%\<agentRootName>\secrets\` içinde Windows DPAPI (`CurrentUser`) + dar ACL ile tutulur. `opencode.jsonc` `policies` kuralları `read`/`grep`/`glob`/`shell` araçlarının `secrets`, `.env`, `*token*`, `*password*`, `*key*` dosyalarına erişimini tüm izin modlarında engeller.
- **OpenCode Console uyarısı (W1):** Sağlayıcı anahtarlarını (OpenRouter vb.) OpenCode Console bulut çalışma alanına **koyma**; yalnız yerel ortam değişkeni + DPAPI `secrets\` içinde tut.
- **Ağ (E2 / E3 / E4):** OpenCode (`28894`) ve `agentd` (`28900`) yalnız `127.0.0.1` dinler; uzak erişim Tailscale Serve HTTPS ile yapılır. SSH yalnız açık anahtarlıdır; RDP varsayılan kapalıdır.
- **Telefon kaybolursa:** Tailscale panelinden cihazı kaldır; hedef PC'de `opencode service set password "<yeni-48-karakter>"` + `opencode service restart`; `ajanctl token rotate` + `ajanctl revoke` çalıştır.
