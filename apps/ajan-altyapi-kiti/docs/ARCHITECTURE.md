# Mimari – Ajan Altyapı Kiti v3.2 (Aralık 2026)

Bu belge, Windows 11 çoklu makine (`work` / `personal`) ajan altyapısının güncel katman mimarisini, temel tasarım kararlarını ve kaynak sınırlarını özetler. (Önceki `MIMARI.md` dosyasının güncel karşılığıdır.)

## 1. Katman Mimarisi

```text
  [Telefon: OpenCode Mobile]          [Diğer PC: OpenCode Desktop / CLI]
    (Metin + Canlı Sesli Arama)        (Settings -> Connection -> Add)
                \                                   /
                 \   OpenTunnel  veya  Tailscale Serve HTTPS (30g jeton)
                  v                               v
┌──────────────────────────────────────────────────────────────────────────┐
│  Hedef Windows 11 PC (OFIS / KISISEL) — İnce İstemci (RAM ~9-10 GB)      │
│                                                                          │
│  1. OpenCode Paylaşılan Servis (127.0.0.1:28894, yükseltilmiş görev)     │
│     ├─ Birincil model: opencode-go/muse-ember-1.1#max (bulut)            │
│     ├─ Eklenti: plugins/ajan-guardian/ (D2/katastrofik/V4/Hands-Off)     │
│     ├─ Ajanlar: operator (tam yetki + V1/V2), researcher (salt-okunur)   │
│     ├─ MCP: browse (gerçek Chrome, "Agents" grubu, Lend-a-Tab, WebMCP)   │
│     ├─ MCP: windows (CursorTouch/Windows-MCP 0.9.x, UIA Snapshot-first)  │
│     ├─ MCP: ajan (2025-11-25; stdio ajan-mcp veya Streamable HTTP /mcp)  │
│     └─ MCP (opsiyonel): chrome_devtools (--autoConnect) | playwright     │
│                                                                          │
│  2. Yerel Kontrol Düzlemi: ajan-agentd (127.0.0.1:28900, heap <=160 MB)  │
│     ├─ opencode run --attach --format json (Desktop+Mobile canlı akış!)  │
│     ├─ Streamable HTTP POST /mcp + Çok Makineli Filo GET /v1/fleet       │
│     ├─ Seri İş Kuyruğu + AbortSignal/taskkill iptal + DesktopLock        │
│     ├─ Kalıcı Artefakt + Hafıza (90g takip) + BM25 Arama İndeksi         │
│     ├─ Varsayılan node:sqlite WAL (state.db) + JSONL Log (E6 redaksiyon) │
│     ├─ DailyScheduler + HMAC Webhook + SSE + OpenRouter Yedek Zekâ       │
│     └─ src/ui/panel.html (GET /panel) + /openapi.json (30 uç) + /metrics │
│                                                                          │
│  3. İşletim Sistemi ve Gözetim (PowerShell 5.1, ASCII-only)              │
│     ├─ secrets/ (Sıfır-Registry DPAPI kasası + dar NTFS ACL)             │
│     ├─ Görev oto-kurtarma (RestartCount) + süresiz Watchdog (Serve+browse)│
│     └─ Acil GUI yedeği: RustDesk · OpenSSH (global Match-öncesi anahtar) │
└──────────────────────────────────────────────────────────────────────────┘
```

## 2. Çekirdek Tasarım Kararları

| Alan | Seçim | Gerekçe |
|---|---|---|
| **Bağımlılıklar** | Sıfır harici npm paketi (`dependencies: {}`) | Node yerleşik modülleri (`http`, `crypto`, `fs`, `node:sqlite`) tek kullanıcılı yerel kontrol düzlemi için yeterli; tedarik zinciri ve bakım riski sıfıra iner. |
| **İnce istemci** | Yerel LLM/embedding/headless tarayıcı yok; `agentd` heap `160 MB` | İki PC'nin ~9-10 GB boş RAM ve ~2 GB paylaşımlı GPU'su Chrome + OpenCode + iş uygulamalarına kalır; tüm zekâ bulut API'lerindedir. |
| **Ajan ↔ Kontrol Düzlemi** | Yerel stdio MCP köprüsü (`mcp.servers.ajan` → `ajan-mcp`) | `opencode.jsonc` `policies` kuralları LLM'in `secrets\` okumasını engeller ve token DPAPI şifrelidir. `ajan-mcp` köprüsü token'ı kullanıcı oturumunda çözüp yalnızca izinli araçları sunar. |
| **Çalıştırıcı Gözlemlenebilirliği** | `opencode run --format json` (`src/lib/opencode-runner.mjs`) | NDJSON akışından `sessionId`, `model`, `usage` ve `toolCount` yakalanır; `sessionId` hash-chain audit defterine bağlanır. Düz metin çıktıda otomatik geri dönüş vardır. |
| **Masaüstü Bilgisayar Kullanımı** | `Windows-MCP` UIA `Snapshot` (`use_dom=True`) → `Screenshot` + `ajan_desktop_lock` | UIA ağacı görsel token maliyetini ve gecikmeyi düşürür; `desktop_lock` etkileşimli oturumlar ile zamanlanmış `agentd` işlerinin fare/klavye çarpışmasını önler. |
| **Tarayıcı Otomasyonu** | OpenCode Browse (gerçek Chrome) + opsiyonel Chrome 144+ `--autoConnect` | Oturumu açık gerçek Chrome profilinde `"Agents"` sekme grubu, **Lend a Tab**, **Handoff** ve **WebMCP** (`document.modelContext`) çalışır; Chrome 144+ canlı profil onayı gerektiğinde `browser.fallback` ile açılır. |
| **Uzak Bağlantı** | Loopback (`127.0.0.1`) + Tailscale Serve HTTPS (`pair.ps1 -Tailscale`) | Açık LAN portu veya düz-metin parola paylaşımı yok; 5 dk tek kullanımlık pairing linki 30 günlük oturum jetonu oluşturur. |
| **Güvenlik Modeli** | V1 karantina çıkarımı + V2 araç sınıfı matrisi + M5/V5 yazılı onay kartı | Güvenilmez web/WhatsApp/WebMCP içeriği asla emir sayılmaz; sesli "evet" tek başına `send`/`destructive` onayı sayılmaz. |

## 3. Modül Haritası (`src/`)

- `agentd.mjs`: Kontrol düzlemi ana süreci.
- `bin/ajanctl.mjs`: Yönetim CLI'ı (`detect`, `render --all`, `doctor --fix`, `status`, `fleet`, `guardian`, `bundle`, `ask`, `jobs`, `logs`, `audit`, `backup`, `token rotate`, `revoke`, `restore`, `state migrate`, `acceptance`, `mcp-serve`).
- `bin/lint.mjs`: Sözdizimi, PS 5.1 ASCII-only + `tr-TR` regex koruması, JSON ve `VERSION` parite kapısı.
- `lib/mcp-server.mjs`: 13 araçlı MCP `2025-11-25` sunucusu (sürüm müzakeresi, `annotations`, `outputSchema`, `structuredContent`, stdio `ajan-mcp` + `POST/DELETE /mcp` Streamable HTTP; Origin koruması + 90 gün hafıza eskitme + filo + Guardian telemetri).
- `lib/opencode-runner.mjs`: `opencode run --attach --format json` argüman/ortam üretici ve NDJSON ayrıştırıcı.
- `lib/http-utils.mjs` + `lib/metrics.mjs` + `lib/fleet.mjs` + `lib/guardian-log.mjs`: Modüler HTTP yardımcıları, Prometheus metrik üreteci (`ajan_mcp_requests_total`, `ajan_desktop_locked`, `ajan_guardian_events_total`, RSS/heap), çok makineli filo ve Guardian olay okuyucusu.
- `lib/render.mjs` + `lib/config.mjs` + `lib/schema.mjs`: Profil doğrulama, cihaz hostname tanıma (`detectProfileForHost`), derin birleştirme ve şablon üretimi (`plugins/ajan-guardian/{index.mjs,package.json}` dâhil).
- `lib/server.mjs` + `lib/openapi.mjs`: 30 uçlu HTTP API, Streamable HTTP `POST/DELETE /mcp`, `/v1/fleet`, `/v1/guardian`, kapsamlı auth, rate limit, SSE, OpenAPI 3.1.
- `ui/panel.html`: Sıfır bağımlılıklı, sıkı CSP'li v3.2 Mobil Komuta Merkezi (Guardian akışı + canlı MCP `2025-11-25` testi).
- `lib/jobs.mjs` + `lib/scheduler.mjs` + `lib/desktop-lock.mjs` + `lib/openrouter.mjs`: Kuyruk, devre kesici, zamanlayıcı, masaüstü kilidi ve OpenRouter yedek zekâ.
- `lib/artifacts.mjs` + `lib/knowledge.mjs` + `lib/state.mjs` + `lib/audit.mjs`: Dayanıklı arşiv, BM25 arama, JSON/SQLite state ve hash-chain audit.
- `lib/secrets.mjs` + `lib/redact.mjs` + `lib/fs-atomic.mjs` + `lib/probes.mjs`: DPAPI köprüsü, sır redaksiyonu, Windows-dayanıklı atomik yazım ve paralel sistem probları (Tailscale Serve dâhil).
