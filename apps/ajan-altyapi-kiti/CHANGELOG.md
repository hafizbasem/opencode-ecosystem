# Changelog

> Biçim: [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) · Sürümleme: SemVer.
> Tek sürüm kaynağı kökteki `VERSION` dosyasıdır (`src/package.json` `version` alanı onunla aynı tutulur).

## [3.2.0] - 2026-12-21

### İleri Seviye Sertleştirme, Güvenlik Telemetrisi, Canlı Problar ve Sıfır-Sır Aktarım

- **Yükseltildi — Guardian v3.2 + Güvenlik Telemetrisi (`templates/plugins/ajan-guardian.mjs.tpl`, `src/lib/guardian-log.mjs`, `GET /v1/guardian`, `ajan_guardian_events`, `ajanctl guardian`):**
  - Gerçek Windows DPAPI hex bloğu (`01000000...`), Tavily/Firecrawl/Perplexity/Slack/GitHub/AWS anahtarları, `secrets/env-*.txt`, `service.json` ve `ConvertTo-SecureString`/`cmdkey`/`vaultcmd` erişimleri hem Guardian hem `redact.mjs` hem `mcp-server.mjs` tarafında tek standarda alındı.
  - `max` izin kipinde bile geri dönüşsüz disk/OS/kayıt defteri komutlarını (`Format-Volume`, `Clear-Disk`, `bcdedit`, `diskpart`, `vssadmin delete shadows`, `Remove-Item -Recurse C:\Windows`, `reg delete HKLM\SYSTEM`) engelleyen **`isCatastrophicCommand`** katmanı eklendi.
  - Engellenen/redakte edilen olaylar sıfır sırla `logs/guardian.jsonl` dosyasına yazılır; **`GET /v1/guardian`** (30. OpenAPI ucu), **13. MCP aracı `guardian_events`**, **`ajanctl guardian`** ve **`ajan_guardian_events_total`** Prometheus metriğiyle sunulur.
- **Düzeltildi & Genişletildi — Canlı Problar & v3.2 Mobil Komuta Merkezi (`src/lib/probes.mjs`, `src/ui/panel.html`, `src/lib/server.mjs`, `src/lib/metrics.mjs`):**
  - `parseBrowseStatus()` artık gerçek `@opencode/browse 0.5.1` (`Extension: connected`, `Relay: running`) çıktısını doğru tanır ve Windows'ta `browse.exe`/`.cmd` shim `ENOENT` hatasını giderir.
  - Canlı OpenCode `/api/mcp` sunucu sağlığı (`probes.opencodeMcp`), `agentd` bellek bütçesi (`probes.process` + `ajan_process_rss_bytes`/`heap_used_bytes`), dual-port `443`+`8443` Tailscale Serve algılama ve `/v1/status` cihaz kimliği (`machine`, `version`, `guardian`) eklendi.
  - `src/ui/panel.html` v3.2: cihaz/base kimlik hapları, Guardian güvenlik akışı, tek tık **MCP 2025-11-25** canlı batch testi, dual `443`+`8443` Serve bağlantıları ve tek tık görev preset çipleri.
- **Eklendi — Sıfır-Sır Aktarım Paketi & Dual-Endpoint Eşleştirme (`ajanctl bundle`, `scripts/export-kit.ps1`, `pair.ps1`, `BASLAT.cmd`):**
  - `ajanctl bundle` ve `scripts/export-kit.ps1 -Zip` (`BASLAT.cmd` [6]): log/yedek/sır/lock hariç temiz paket + gerçek sır taraması + `SHA256SUMS.txt` + `IS-PC-KURULUM.txt`.
  - `pair.ps1 -Tailscale -ConfigureServe -IncludePanel`: hem `443` OpenCode hem `8443` `/panel` & `/mcp` Tailscale Serve kurar ve `-SyncProfile` ile `*.ts.net` URL'sini profil/filo peer'larına işler.
- **Düzeltildi — Türkçe Locale (`tr-TR`) Regex Koruması & Operasyon Betikleri:**
  - `apply.ps1`, `scripts/restore-drill.ps1`, `scripts/tools-lock.ps1` içindeki `tr-TR` locale-duyarlı regex'ler CultureInvariant/`-cmatch`/`-creplace` yapıldı ve `src/bin/lint.mjs` içine kalıcı `tr-TR` regex kapısı eklendi.
  - `scripts/versions-lock.ps1` (`lib.ps1`, UTF-8 winget mojibake düzeltmesi, ölü `bun` kaldırıldı, `chrome` + `windowsMcp`, BOM'suz UTF-8), `scripts/inventory.ps1` (schema v2: GPU/pil/MAC/araçlar/MagicDNS/DPAPI kasa bool özeti, BOM'suz UTF-8), `scripts/chaos-drill.ps1` (`Win32_Process.CommandLine` + SQLite/Audit bütünlük doğrulaması), `scripts/config-apply.ps1` (yedekler `.config\opencode` dışına `%LOCALAPPDATA%\<agentRootName>\backups\` altına alınır), `scripts/03-tools.ps1` (çift `browse` uyarısı) ve `scripts/07-controlplane.ps1` (yeni `PATH` sonrası OpenCode servis yenileme).

## [3.1.0] - 2026-12-21

### Eski Yöntemlerin Tam Modernizasyonu (MCP `2025-11-25` + Varsayılan SQLite WAL + Sıfır-Registry DPAPI Kasası + Tailscale `grants` + Atomik Kurulum)

- **Yükseltildi — MCP `2025-11-25` Protokolü & Streamable HTTP Sertleştirmesi (`src/lib/mcp-server.mjs`, `src/lib/server.mjs`, `src/lib/openapi.mjs`, `scripts/tools-lock.ps1`):**
  - Sabit `2024-11-05` pini kaldırıldı; `SUPPORTED_MCP_PROTOCOLS` (`2025-11-25`, `2025-06-18`, `2025-03-26`, `2024-11-05`) ile tam sürüm müzakeresi eklendi.
  - 12 MCP aracının tamamına `title`, davranışsal `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), `outputSchema` ve otomatik `structuredContent` yanıtları eklendi.
  - Streamable HTTP `/mcp` ucuna DNS-rebinding `Origin` doğrulaması (yalnız `127.0.0.1`/`localhost`/`::1` ve `https://*.ts.net`), `MCP-Protocol-Version` başlık müzakeresi ve `DELETE /mcp` oturum kapatma (204) eklendi (OpenAPI 29 uç paritesi).
  - `scripts/tools-lock.ps1` `2025-11-25`'e yükseltildi, yerel Streamable HTTP (`type: "remote"`) MCP sunucularını da DPAPI token ile sondalar ve `annotations` + `outputSchema` alanlarını `toolsHash` içine katar (rug-pull koruması).
- **Yükseltildi — Varsayılan `node:sqlite` WAL Durum Deposu & Node 24 LTS+ Uyumu (`src/lib/state.mjs`, `src/agentd.mjs`, `src/bin/ajanctl.mjs`, `src/package.json`, `jsconfig.json`):**
  - `StateStore` varsayılanı `'auto'` (`node:sqlite` WAL + `busy_timeout=5000` + `temp_store=MEMORY` + mevcut `state.json`'dan şeffaf göç); `controlPlane.stateBackend` şemaya eklendi; `/v1/status` artık `stateBackend` raporlar; `src/agentd.mjs`'deki silinmiş `docs/telefon-panel.html` ölü yolu ve 3 dosyadaki gereksiz eski-Node `AbortSignal.timeout` kalıntıları kaldırıldı.
  - `src/package.json` `engines.node >=24.0.0`, `jsconfig.json` `ES2024` / `NodeNext`, `profiles/_defaults.json` `websearch.provider: "exa"` ve şema doğrulamalı `access.wakeOnLan` bloğu eklendi.
- **Sertleştirildi — Sıfır-Registry DPAPI Sır Kasası & Bellek-İçi Önbellek (`scripts/secret-store.ps1`, `scripts/04-research.ps1`, `src/lib/secrets.mjs`, `runtime/Start-*.ps1`):**
  - `04-research.ps1` artık API anahtarlarını düz-metin `HKCU\Environment` yerine DPAPI kasasına (`secrets\openrouter-key.txt`, `secrets\env-*.txt`) yazar, eski Registry anahtarlarını otomatik kasaya taşır ve `-PurgePlainEnv` ile temizler.
  - `Start-OpenCodeElevated.ps1` ve `Start-ControlPlane.ps1` kopya DPAPI kodundan arındırıldı; tek kaynak `Import-VaultSecretsToEnv` ile tüm anahtarları yalnızca süreç belleğine yükler.
  - `src/lib/secrets.mjs` `(path, mtimeMs, size)` önbelleği + `strictDpapi` kipi + legacy düz-metin uyarısı kazandı; `scripts/lib.ps1` `New-RandomPassword` modulo bias hatası giderildi ve `rune-opencode.stable` ölü yolu silindi.
- **Düzeltildi & Sertleştirildi — PowerShell Kurulumları, OpenSSH, Servis Kurtarma & İzleme:**
  - `01-connectivity.ps1`: `sshd_config` global direktifleri artık `Match Group administrators` bloğunun **önüne** yazılır; ham TCP `28894` firewall/egress kuralı varsayılan olarak kaldırıldı (yalnız `-AllowDirectOpenCodePort`).
  - `02-opencode.ps1` & `03-tools.ps1`: Resmi imzalı `winget` (`Anomaly.OpenCode.Desktop`, `astral-sh.uv`) birincil yol oldu; doğrulamasız `irm | iex` varsayılan kapalı (yalnız `-AllowRemoteScript`); `winctl-mcp` önerisi kaldırıldı; `browse install` config drift uyarısı eklendi.
  - `07-controlplane.ps1`: Güncelleme öncesi zarif `/v1/admin/kill` + `Stop-ScheduledTask`, `test/` hariç atomik staging kopya, `-RestartCount 5 / 1dk` (ve `02-opencode.ps1` `RestartCount 3 / 1dk`).
  - `05-system.ps1`: Sysinternals `Autologon.exe` varsayılan kapalı (yalnız `-EnableAutologon`); Watchdog süresiz repetition tetikleyicisine geçirildi.
  - `runtime/agent-watchdog.ps1`: Tailscale Serve rota izleme/kendi kendine onarım + `browse` eşleşme uyarısı + atomik log kırpma eklendi.
  - `apply.ps1` & `BASLAT.cmd`: Dinamik `VERSION` başlığı, OneDrive için temiz `robocopy /MIR`, UAC `-Verb RunAs` `-EncodedCommand` profil/ortam koruması, tırnaklı ve 4 seçenekli etkileşimli `BASLAT.cmd`.
  - `00-preflight.ps1`, `06-verify.ps1`, `update-check.ps1`, `wake-on-lan.ps1`, `scripts/eval-replay.mjs`: Hafif `Invoke-ProcessWithTimeout` (ek `Start-Job` PS süreci yok), tam v3.1 doğrulama (Guardian + canlı `/mcp` + SQLite + DPAPI hijyen), doğru `opencode-path.txt` konumu, `--mode ask|job|mcp` ve `--flag=value`.
- **Modernize Edildi & Temizlendi — Tailscale `grants`, CI/Pre-commit, Kök Dizin ve Dokümanlar:**
  - `tailnet-policy.example.json` ve `docs/TAILNET-ACL.md`: Eski `"acls"` yerine modern `"grants"` (`tcp:22,443,8443`, `28894` kapalı) + deklaratif `"tests"` bloğu.
  - Kökte unutulan `versions.lock.json` ve boş `tools-lock.json` silindi; `docker-compose.langfuse.example.yml` → `docs/decisions/` altına taşındı; `.github/workflows/ci.yml` (`checkout@v5`, `setup-node@v5`, Node `24` + `26` matrisi, saf ESM kontrolleri) ve `.pre-commit-config.yaml` (`ajan-lint` kancası) güncellendi; aktif `docs/*.md` dosyaları v3.1.0'a hizalandı.

## [3.0.0] - 2026-12-21

### Köklü Mimari Dönüşüm (OpenCode Guardian Eklentisi + Streamable HTTP MCP + Canlı Servis Eki + Çok Makineli Filo + Modüler Çekirdek)

- **Eklendi — Yerel OpenCode Güvenlik & Davranış Koruyucu Eklentisi (`templates/plugins/ajan-guardian.mjs.tpl` → `opencode/plugins/ajan-guardian.mjs`):**
  - `tool.execute.before`: `read`/`shell`/`windows_PowerShell`/`windows_FileSystem`/`windows_Registry` üzerinden `secrets/`, `.env`, token, `.ssh` ve DPAPI çözme denemelerini çalışma zamanında engeller; V4 gerçek zamanlı döngü/adım tavanını (`maxConsecutiveSameTool`, `maxSessionToolCalls`) uygular; `desktop-lock.json` üzerinden arka plan `agentd` işiyle fare/klavye çarpışmasını (Hands-Off Policy) kod düzeyinde keser.
  - `tool.execute.after`: araç çıktısındaki sır/anahtar/DPAPI dizilerini buluta çıkmadan maskeler (E6) ve dış web/WebMCP çıktısına `[V1-KARANTINA]` sınırı ekler.
  - Ek savunma katmanı: `opencode.jsonc` `policies` artık `windows_PowerShell`, `windows_FileSystem` ve `windows_Registry` araçları için de `secrets`/`.env`/token erişimini `deny` eder (önceki atlatma açığı kapatıldı).
- **Eklendi — Sıfır Ek Süreçli Streamable HTTP MCP (`POST /mcp`):** `agentd` artık 12 araçlı MCP sunucusunu doğrudan `POST /mcp` üzerinde JSON-RPC 2.0 (tek mesaj + batch, read/admin kapsam korumalı, `X-Session-Id` audit bağlantılı) olarak da sunar; profilde `controlPlane.mcpTransport: "http"` seçilirse OpenCode `opencode.jsonc` otomatik `{env:AJAN_CONTROL_TOKEN}` ile `type: "remote"` kaydı üretir.
- **Eklendi — Paylaşılan OpenCode Servisine Canlı Bağlantı (`controlPlane.attachToService: true`):** `agentd` artık zamanlanmış ve API işlerini çalışan `127.0.0.1:28894` servisine `--attach` (+ DPAPI `OPENCODE_PASSWORD` yalnızca çocuk `env`'de) ile bağlar; oturumlar OpenCode Desktop ve Mobile'da canlı görünür, `windows-mcp` soğuk başlamaz; servis kapalıysa bağımsız koşuma düşer.
- **Eklendi — Çok Makineli Filo (`src/lib/fleet.mjs`, `GET /v1/fleet`, `fleet_status` 12. MCP aracı, `ajanctl fleet`):** `OFIS` ↔ `KISISEL` makinelerinin paralel sağlık yoklaması.
- **Modülerleştirildi — Kontrol Düzlemi Çekirdeği:** 1081 satırlık `server.mjs` monolitinden `src/lib/http-utils.mjs` ve `src/lib/metrics.mjs` (`ajan_mcp_requests_total` + `ajan_desktop_locked` dâhil) ayrıştırıldı; `docs/telefon-panel.html` gerçek kaynak konumu olan **`src/ui/panel.html`** altına taşınıp v3.0 Mobil Komuta Merkezi olarak yenilendi.
- **Temizlendi — Ölü Betikler & Doküman Yığını:** Kullanılmayan `scripts/mxc-pilot.ps1` ve eski `docs/GIT-DURUM.md` silindi; 13 tarihsel ADR/spike/opsiyonel entegrasyon belgesi `docs/decisions/` altına taşındı. `lint.mjs` artık render edilmiş `plugins/*.mjs` dosyalarını da sözdizimi denetiminden geçirir.

## [2.1.0] - 2026-12-21

### Aralık 2026 Mimari Yenileme (OpenCode Desktop/Mobile + Bilgisayar Kullanımı + Yerel MCP Köprüsü)

- **Eklendi — Yerel `ajan` MCP Köprüsü (`mcp.servers.ajan`):** `src/lib/mcp-server.mjs` 11 araca çıkarıldı (`memory_search` [otomatik 90 gün eskitme uyarısı], `memory_save` [zorunlu trust + sır sızıntı engeli], `artifact_save`, `artifact_get`, `desktop_lock`, MCP `instructions`, çift kapsamlı DPAPI token çözümü). `render.mjs` artık `mcp.servers.ajan` kaydını otomatik üretir; `scripts/07-controlplane.ps1` `ajan-mcp.cmd` ve `ajanctl.cmd` PATH shim'lerini kurar.
- **Eklendi — Yapısal OpenCode CLI Çalıştırıcı (`src/lib/opencode-runner.mjs`):** `agentd` artık `opencode run --format json` NDJSON çıktısını ayrıştırıp `sessionId`, `model`, `usage` ve `toolCount` alanlarını iş kaydına, artefakta ve hash-chain audit korelasyonuna işler (düz metin çıktıda güvenli geri dönüş).
- **Eklendi — `desktop` & `browser` Profil Blokları:** Ölü `features.browserCdp` kaldırıldı. `desktop.*` (`Windows-MCP` sürüm, Python, ölçek, `excludeTools`, UIA Snapshot önceliği, `coordinateLock`) ve `browser.*` (`browse`, `"Agents"` sekme grubu, WebMCP `document.modelContext`, isteğe bağlı Chrome 144+ `chrome-devtools-autoconnect` / `playwright-bridge` yedek MCP) şemaya ve renderer'a bağlandı.
- **Eklendi / Yeniden Adlandırıldı — Skill & Komut Kataloğu:** `skills/memory` → `skills/hafiza-yonetimi` (yeniden adlandırıldı ve `features.controlPlane`'e bağlandı), yeni `skills/tarayici-kontrol`, yeni `skills/masaustu-otomasyon`, yeni `/tarayici` ve `/durum` slash komutları. `researcher.md` tüm mutasyonlu `ajan_*` ve yedek tarayıcı yazma araçlarını reddeder.
- **Geliştirildi — Eşleştirme ve Problar:** `pair.ps1` artık `-Tailscale`, `-ConfigureServe`, `-Url`, `-Local` ve `-Unattended` destekler (OpenCode Desktop uzak bağlantı + Mobile Tailnet 30g jeton); `probes.mjs` paralel `tailscaleServe` probu ekler; `ajanctl render --all` tüm profilleri tek seferde üretir.
- **Temizlendi — Kök Klasör ve Dokümanlar:** `UYGULAMA-DURUMU.md`, `RATTLE-ARASTIRMA.md`, `RATTLE-KARSILASTIRMA.md` silindi; `EKSIKLER-2026.md` ve `STATE.md` `docs/archive/` altına taşındı; `MIMARI.md` → `docs/ARCHITECTURE.md`, `KONTROL-LISTESI.md` → `docs/CHECKLIST.md` olarak yenilendi; `README.md`, `docs/BROWSER-DECISION.md` ve `docs/BEHAVIOR-BASELINE.md` Aralık 2026 gerçeklerine hizalandı.
- **Faz 1 Güvenlik & Kalite Sertleştirmesi (aynı sürüm döngüsü):** `src/lib/{version,fs-atomic,redact,secrets,resolve}.mjs`, eksik `runtime/Start-OpenCodeElevated.ps1`, Windows DPAPI ↔ Node köprüsü, `cmd.exe` enjeksiyon koruması, `admin/kill` `scope=queue` ve `StateStore` budama düzeltmeleri (ayrıntı: `docs/ANTIGRAVITY-CHANGES.md`).

## [Unreleased]

### Tur 2 kaydı

- **Ops/Verify (D2):** G1+S7 verify derinleştirme · I1 zamanlanmış restic yedek + restore ·
  S3 Beszel/Kuma runbook · J3 lint iskeleti · J4/J5 `VERSION`/`CHANGELOG`/`LICENSE`/`STATE` ·
  CI-REMOTE runbook (ayrıntı: `STATE.md`).
- **Tur 2 notları:** `windows-mcp@0.9.1` pin teyidi · SQLite opsiyonel yolu · MCP hazırlığı.
  (Sürüm numarası değişmedi; tek kaynak `VERSION` = `2.0.0`.)

### Tur 3 başlangıcı (D3, Ops)

- CI validate işine test öncesi lint adımı (`node bin/lint.mjs`) ·
  `backup-restic.ps1 -DryRun` (görev yazmadan / restic çağırmadan doğrulama) ·
  CI-REMOTE ilk-push hazırlığı · SANDBOX Hyper-V snapshot hazırlığı.

### Tur 3 kaydı (tamamlandı)

- **A3:** L3 MXC modu · R2 ACL · U2 pilot dokümanı — **B3:** B9 tz zamanlayıcı · B11 CLI
  (jobs/logs/revoke/restore) · artifact DELETE · L2 token expiry · M1 MCP stdio iskeleti —
  **C3:** N1 Console tasarımı · O1 WebMCP hazırlık · M5 onay kartı — **D3 (Ops):** yukarıdaki
  başlangıç maddeleri. Test: 51/51, lint 29 dosya, PS parse 18/0.

### Tur 4 kaydı (Ölçüm + entegrasyon gücü)

- **A4:** W4 tools.lock + rug-pull check · V4 davranış tabanı — **B4:** M2 MCP Tasks/MRTR ·
  P3 hash-chain audit — **C4:** D4 eval-replay altyapısı · Y4 Cloud API tasarımı ·
  X6 golden runbook — **D4:** Z4 Langfuse uzak compose · Q6 versions-lock.
  Test: 66/66 (tek koşumda geçici 1 fail, tekrar yeşil), lint 32 dosya.

### Tur 5 kaydı (Faz 2 genişletme)

- **A5:** AA1 sandbox kararı · Q7 NOTICE · R3 passkey · R6 WOL · R5 RustDesk verify —
  **B5:** V4 gerçek kill (AbortSignal, <5 sn testli) · B10 zengin problar ·
  C4 truncated ayrımı · B11 `doctor --fix` — **C5:** F4 pano protokolü ·
  K4 native yüzeyler · L5 A2A kararı · M6 timeout pin —
  **D5:** AA2 release sertleştirme (runbook + `needs: validate` + tag/sürüm eşleşmesi) ·
  I3 update-check · S4 bildirim · T1 telefon paneli.
  Test: 76/76, lint 33 dosya, PS parse 22/0. (Koordinatör düzeltmesi: admin/kill fallback-aktif işleri de kapsıyor.)

### Tur 6 kaydı (D6, final hazırlık)

- `scripts/restore-drill.ps1` — restic restore tatbikatı (restic yoksa rapor + exit 0,
  `-DryRun` plan, en son snapshot geçici hedefe + SHA256 karşılaştırma, hedef silinmez) ·
  `STATE.md` Tur 3+4+5 bölümleri · `docs/GIT-DURUM.md` (git anlık durumu + ilk commit/push hazırlığı).

## [2.0.0] - 2026-12-21

İlk kayıtlı sürüm — Tur 1 tamamlananları (4 paralel ajan: A/B/C/D + koordinatör;
detay: `UYGULAMA-DURUMU.md`, plan: `EKSIKLER-2026.md` Plan v3).

### Added

- **Güvenlik/OS (A):** E1 DPAPI sır deposu (`scripts/secret-store.ps1`, token/anahtar taşıma) ·
  E2 OpenCode `127.0.0.1` pinleme (ADR-02 loopback+Tailscale Serve yolu) ·
  E3 SSH yalnız-anahtar sertleştirme · E4 RDP varsayılan kapalı ·
  D2 OpenCode `policies` hard-deny kuralları · W1 Console anahtar yasağı notu (README).
- **Kontrol düzlemi (B):** B1 failover sınıflandırma + devre kesici + eylem işlerinde `blocked`
  durumu (ADR-04) · B5 iş iptali (DELETE) + SSE olayları + masaüstü kilidi ·
  B7 webhook HMAC + kalıcı outbox · B8 token kapsamları (read/admin) ·
  B2-kısmi: state budama (prune).
- **Ajanlar/tarayıcı (C):** V1/V2 politika şablonları + onay matrisi ·
  D3 `researcher` salt-okunur araç izolasyonu · F1 browse sağlık probu ·
  X4 Türkçe matrisi · X6 golden görev seti (`docs/GOLDEN-TASKS.md`).
  Koordinatör devamı: F2 `windows-mcp@0.9.1` pin + F3 screenshot env (`render.mjs`).
- **Ops/CI (D):** Q1 Node 26 hedefi + ubuntu/windows CI matrisi ·
  J1 yerel `git init` · J2 Pester testleri + Sandbox test dokümanı ·
  Z6 restic yedek scripti (şifreli/artımlı/offsite, retention) ·
  Z7 telefon kurulum dokümanı · Z9 yerel kopya düzeni ·
  S2 harici heartbeat (watchdog `AJAN_HEARTBEAT_URL`) ·
  Q4 release işi (zip + CycloneDX SBOM + attestation) · Z10 gitleaks + pre-commit.
- **Koordinatör:** L7 kill switch (`POST /v1/admin/kill`) · Z1 tehdit modeli (`docs/THREAT-MODEL.md`).
- **Öncesinde tamamlanan:** D1 ajan model pinleme (`opencode-go/muse-ember-1.1#max`, ADR-06).

### Notes

- Bu sürüm kaydı başlangıç noktasıdır; Tur 2 değişiklikleri yukarıda [Unreleased] altına
  Tur 2 kaydı olarak işlendi (ayrıntı için `STATE.md`).
- Git remote ve ilk push henüz yapılmadı; adımlar `docs/CI-REMOTE.md` içinde (J1).
