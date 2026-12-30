# AJAN ALTYAPI KITI v2 – 2026 Aralık Standartları Eksik / Zayıf Tespitleri ve Planı (Plan v3, 21 Ara 2026 revize)

> **Durum:** SADECE PLAN – bu belge kayıt amaçlıdır; bu belge için hiçbir düzeltme, kurulum veya ayar değişikliği uygulanmadı.
> **Kayıt tarihi:** 21 Aralık 2026
> **Kapsam:** `AJAN-ALTYAPI-KITI` v2 → PowerShell adımları (`apply.ps1`, `scripts/`, `runtime/`), profiller (`profiles/`), Node kontrol düzlemi (`src/agentd.mjs`, `src/bin/ajanctl.mjs`, `src/lib/*`), OpenRouter yedek zekâsı, OpenCode ajan/komut/skill katmanı, dokümanlar.
> **Öncelik tanımı:** **P0** = kurulumdan önce yapılması gerekenler; **P1** = ilk sürümde yapılması gerekenler; **P2** = olgunlaştırma / konfor / ölçek.
> **Toplam tespit:** 190 ham madde (Bölüm I: A–J = 61; Bölüm II: K–T = 65; Bölüm III: PM,U–AA = 64) − 5 birleştirilen tekrar = **185 aktif madde** (P0=25, P1=87, P2=73; Faz 0 kapısı revize liste aşağıda)
> **v3 düzeltmeleri:** tekrarlar birleştirildi/silindi (aşağıda Birleştirme Haritası), çelişkiler ADR ile karara bağlandı, bayat maddeler düzeltildi (Node 26 tarihleri, DSC ayrımı, C3/E15 modeli `meta/muse-ember-1.1`, D1 tamamlandı), yeni maddeler Bölüm III'te.

---

## 0. Yönetici özeti

Mevcut kit "çalışan iskelet" olarak sağlamdır (15 test, `npm run ci`, profil tabanlı render, ince istemci kaynak ilkesi, OpenRouter yedek zekâsı, JSONL loglu yerel kontrol düzlemi). Ancak Aralık 2026 standartlarına göre en büyük açıklar şunlardır:

1. **Sırlar düz metin dosyalarda** (`opencode-password.txt`, `control-token.txt`, `openrouter-key.txt`) — DPAPI / Credential Manager yok. (E1, C6)
2. **Ajan insan oturumunda yükseltilmiş admin** çalışıyor; Windows 11 **Agent Workspace / ayrı ajan hesabı** kullanılmıyor. (K1)
3. **OpenCode `0.0.0.0` + yalnız parola (HTTP)**; OpenSSH parola ile açık; Pro'da RDP açılıyor (konsol oturumunu kilitleyip ajanın ekranını düşürebilir). (E2, E3, E4)
4. **Failover yavaş ve kaba:** iş yedeği ancak `(retries+1) × jobTimeoutMs` (varsayılan 20 dk) sonra devreye giriyor; hata sınıflandırması yok; eylem işi metin yedeğiyle "completed" görünebiliyor. (B1)
5. **Masaüstü kilidi yok:** kuyruk kendi işlerini serileştiriyor ama telefon/Desktop'taki etkileşimli oturumla koordinasyon yok. (B5)
6. **Politika motoru / trifecta kısıtı / kill switch / davranış izleme yok** (OWASP Agentic Top 10 2026: ASI01, ASI02, ASI03, ASI09, ASI10). (L1, L2, L6, L7)
7. **MCP 2026-07-28 uyumu yok:** kontrol düzlemi MCP server değil; araç listesi pinlenmiyor; Windows ODR (`odr.exe`) kullanılmıyor. (M1, M2, M3, K2)
8. **İzleme/gözlemlenebilirlik zayıf:** OTel GenAI semconv yok, metrik yok, harici heartbeat/dead-man's switch yok, varsayılan bildirim kanalı yok; log/artefakt/yedek büyümesi sınırsız. (P1, P2, S2, S3, B3, I2, G3)
9. **Testler/CI gerçek makinede ve Sandbox'ta koşmadı:** klasör git deposu değil; PS adımları için Pester yok; taze kurulum testi yok. (J1, J2, A4)
10. **Sürüm ve tedarik zinciri 2026 standartlarının gerisinde:** Node hedefi `>=20` / CI 22 (güncel LTS Node 26 "Lithium" — 26.12.1 güvenlik 21 Eki 2026, 26.15.1 17 Ara 2026, Active LTS 28 Eki 2026); WinGet Configuration/DSC v3 hattı netleştirilmedi (`winget configure` ile `dscv3` ayrı hatlar, bkz. Q3/U8); pin/hash/SBOM/attestation/imza yok. (Q1, Q3, Q4, A2, A3)

### v3 – Kararlar (çelişki çözümleri, ADR özeti)

| Karar | Konu | Verilen karar | Etkilediği maddeler |
|---|---|---|---|
| ADR-01 | Agent Workspace vs insan oturumu (K1 çelişkisi) | **İki rejim:** WhatsApp/Chrome insan oturumunda kalır; kod/dosya işleri Agent Workspace/MXC izole oturumunda. İkisi arası geçiş yalnız artefakt ile | K1, U2, L3, E5 |
| ADR-02 | OpenCode ağa açılışı (E2/G2 çelişkisi) | **Birincil yol: `127.0.0.1` + Tailscale Serve HTTPS.** Arayüz-kapsamlı firewall yalnız fallback varyantı (Serve kullanılamazsa); ikisi aynı anda önerilmez | E2, G2 |
| ADR-03 | Tam yetki vs least-privilege (E5) | Kullanıcı kararı "tam yetki her zaman" korunur; telafi kontrolleri zorunlu: V1/V2 politika + trifecta + kill switch (V4) + salt-okunur `researcher` (D3) | E5, L1, L7, V1–V4 |
| ADR-04 | İş yedeği "completed" illüzyonu (B1) | Sınıflandırılmış iş: **metin işleri** yedekle tamamlanabilir; **eylem işleri** (WhatsApp gönder, kur, tıkla) yedekle tamamlanamaz → `blocked/needs_openCode` | B1, C3, L1 |
| ADR-05 | SSH/RDP duruşu | SSH yalnız anahtar; RDP varsayılan **kapalı** (GUI yedeği RustDesk) | E3, E4 |
| ADR-06 | Model pinleme (D1 sonrası) | Birincil her zaman `opencode-go/muse-ember-1.1#max`; yedek `meta/muse-ember-1.1` reasoning `max`, yalnız `google-vertex/global`. Pin bilinçli: çeyrekte bir katalog/maliyet gözden geçirmesi | D1 (tamamlandı), C3, C5, N8, W8 |

### v3 – Birleştirme haritası (silinen tekrarlar)

| Silinen kod | Birleştirildiği kanonik kod | Gerekçe |
|---|---|---|
| C6 | E1 | Aynı iş: DPAPI sırlar (C6 = OpenRouter anahtarı alt maddesi E1'e taşındı) |
| H2 | B3 | Aynı iş: log/artefakt kotası + rotation (H2 yalnız kaynak guard'ı değil, B3 rotasyonu) |
| I2 | P2 | Aynı iş: metrikler + `/metrics`; I2'deki "varsayılan bildirim kanalı" kısmı S4/P5'e taşındı |
| G3 | S2 | Aynı iş: harici heartbeat/dead-man's switch |
| Q5 | A2 (+Q6) | Aynı iş: sürüm kilidi/envanteri; hash-pin kısmı Q6'da |

Kalan kodlar aktif sayılır; silinen kodlar tablolarda "birleştirildi" olarak işaretlidir (izlenebilirlik için satır silinmedi, içerik kanonik maddeye taşındı).

### v3 – Öncelik kalibrasyonu (PM2 düzeltmesi)

P0 ham sayısı (25) kapı değildir. **Faz 0 kapısı 13 maddeye indirildi:** E1, E2, E3, E4, B1, B5, D2, L1, L7, V1, V2, W1, Z1. Kalan P0'lar (A3, A4, J1, J2, K1, Q1, PM1, PM2, PM4, PM8, U1, U2) Faz 1 başına çekildi; Faz 0 listesi Bölüm 3'te revize edildi. Her yeni maddeye **Çaba (S/M/L saat) + Önkoşul + Kabul testi** Bölüm III formatında eklendi; Bölüm I/II maddelerine kabul testi Faz 0/1 checklist'leriyle eşlenir.

### Uygulama kaydı (21 Ara 2026 – Tur 1 + Tur 2, 4+1 ajan yapısı)

| Tur | Tamamlanan kodlar | Kanıt |
|---|---|---|
| Tur 1 (Faz 0 kapısı) | E1, E2, E3, E4, D2, W1 (A) · B1, B5, B7, B8, B2-kısmi (B) · V1, V2, D3, F1, X4, X6 (C) · Q1*, J1-kısmi, J2, Z6, Z7, Z9, S2, Q4, Z10 (D) · Z1, L7-kill, U10 (koordinatör) | `npm run ci` 27/27, DPAPI 9/9, Faz 0 checklist işaretli |
| Tur 2 (Faz 1 çekirdek) | U1, U3, U4, U5, U6, V6, Z8 (A2) · B2, B3, B4, B6, P2 (B2) · X1, X2, X3, D5, Z5, F5 (C2) · G1, S7, I1, S3, J3, J4, J5 (D2) | `npm run ci` 42/42, lint OK, preflight/verify yeşil, Desktop senkron |

| Tur 3 (Faz 1 derinleştirme) | L3 MXC modu, R2 ACL, U2 pilot dokümanı (A3) · B9 tz zamanlayıcı, B11 CLI (jobs/logs/revoke/restore), artifact DELETE, L2 token expiry, M1 MCP stdio iskeleti (B3) · N1 Console tasarımı, O1 WebMCP hazırlık, M5 onay kartı (C3) · CI lint adımı, S1 restic dry-run, STATE/CHANGELOG (D3) | `npm run ci` 51/51 + lint 29 dosya + PS parse 18/0 |

| Tur 4 (Ölçüm + entegrasyon gücü) | W4 tools.lock + rug-pull check, V4 davranış tabanı (A4) · M2 MCP Tasks/MRTR, P3 hash-chain audit (B4) · D4 eval-replay altyapısı, Y4 Cloud API tasarımı, X6 golden runbook (C4) · Z4 Langfuse uzak compose, Q6 versions-lock (D4) | `npm run ci` 66/66 (tek koşumda geçici 1 fail, tekrar yeşil) + lint 32 dosya |

| Tur 5 (Faz 2 genişletme) | AA1 sandbox kararı, Q7 NOTICE, R3 passkey, R6 WOL, R5 RustDesk verify (A5) · V4 gerçek kill (AbortSignal, <5sn testli), B10 zengin problar, C4 truncated ayrımı, B11 `doctor --fix` (B5) · F4 pano protokolü, K4 native yüzeyler, L5 A2A kararı, M6 timeout pin (C5) · AA2 release runbook, I3 update-check, S4 bildirim, T1 telefon paneli (D5) | `npm run ci` 76/76 + lint 33 dosya + PS parse 22/0; koordinatör düzeltmesi: admin/kill fallback-aktif işleri de kapsıyor |

| Tur 6 (Sertleştirme + kabul) | Kaos tatbikatı + R4 envanter + DR runbook (A6) · Kabul paketi (`ajanctl acceptance`) + M4 sessionID audit + V4 ölçümü (B6) · Adversarial golden G16–G20 (C6) · Restore-drill + STATE/CHANGELOG final + git durum raporu (D6) | `npm run ci` 90/90 + lint 35 dosya + PS parse tamamı |

*Q1: kod tarafı tamam (engines/CI Node 26); bu makinede Node 24 ile yeşil, 26 ile koşum CI'da. J1: git init var; remote+push kullanıcı kimliğiyle yapılacak (bkz. `docs/CI-REMOTE.md`). **Açık sertleştirme bulguları:** V4 kill artık gerçek (koşan iş <5 sn'de duruyor, B5 testli); birincil yolda adım/araç/token loglama hâlâ eksik (Tur 6 B6 kabul paketi + P2 metrikleriyle izlenecek). Kalan: Tur 6 sertleştirme+kabul.*

### Bölüm I – En kritik 10 (ilk denetim)

| Kod | Tespit (kısa) | Neden 2026 standardı değil |
|---|---|---|
| B1 | İş yedeği yavaş/kaba; hata türü ayrılmıyor | 2026 failover: hızlı hata sınıflandırma + devre kesici + `fallbackReason`; eylem işi metin yedeğiyle "completed" olmamalı |
| E1 (C6 birleştirildi) | Sır dosyaları düz metin | DPAPI / Windows Credential Manager + `ajanctl secret` + rotasyon |
| E2 | OpenCode `0.0.0.0` + sadece parola (HTTP) | `127.0.0.1` + Tailscale Serve HTTPS veya arayüz-kapsamlı kural |
| E3 / E4 | OpenSSH parola ile açık; Pro'da RDP açılıyor | SSH yalnız anahtar; RDP varsayılan kapalı, GUI yedeği RustDesk |
| A3 | Scriptler imzasız; SAC/AppLocker tespiti yok | Authenticode imza + preflight'ta SAC/AppLocker tespiti |
| A4 | Taze makinede uçtan uca kurulum çalıştırılmadı | Windows Sandbox/VM'de sıfırdan smoke test |
| D2 | Sır koruması yalnız prompt kuralı | OpenCode `policies` hard-deny + OS tarafı DPAPI/ACL |
| J1 / J2 | CI hiç çalışmadı; Pester yok | Git + remote + yeşil CI + Pester + Sandbox testi |
| B5 | Etkileşimli oturumla masaüstü kilidi yok | Danışma kilidi (Windows-MCP `ControlStatus`/kilit dosyası) |
| S2 / P2 (G3/I2 birleştirildi) | Harici heartbeat yok, webhook hedefleri boş | Dead-man's switch + varsayılan bildirim kanalı |

### Bölüm II – En kritik 10 (genişletilmiş denetim)

| Kod | Tespit | 2026 standardı |
|---|---|---|
| K1 | Ajan insan oturumunda yükseltilmiş admin | Windows 11 Agent Workspace / ajan hesabı (ayrı masaüstü, kapsamlı erişim, kesilebilir oturum) |
| K2 | MCP sunucuları Windows ODR'ye kayıtlı değil, containment yok | `odr.exe` / Windows On-device Agent Registry, contained MCP + MCP proxy + Intune |
| L1 | Prompt injection/tool misuse'a karşı politika motoru, trifecta kısıtı, eylem onayı yok | OWASP Agentic Top 10 2026: ASI01/ASI02, least-agency tool policy |
| L7 | Kill switch, davranış tabanı yok | ASI10: test edilmiş kill switch, davranış izleme, sahiplik/bitiş tarihi |
| M1 | Kontrol düzlemi MCP server değil | MCP 2026-07-28: stateless core, Tasks, MRTR, cacheable lists, OAuth/CIMD |
| M3 | MCP araç tanımları pinlenmiyor | Araç hash/pin, MCP registry, tool poisoning/rug-pull tespiti, MCP gateway |
| N1 | OpenCode Console policies/budgets/service accounts kullanılmıyor | Console workspace politikaları (bütçe, model/araç kısıtı), imzalı gateway kimliği |
| P1 | OTel GenAI semconv yok; sadece JSONL log | Agent/tool span'ları, `gen_ai.*` metrikleri, döngü göstergesi (`tool_calls`/`inference_calls`) |
| Q1 | Node hedefi `>=20` / CI Node 22 | Aralık 2026: güncel LTS Node 26 "Lithium"; Node 24 Maintenance (20 Eki 2026'dan beri) |
| Q3 | Manuel PowerShell kurulumu | `winget configure` / WinGet Configuration v3 + DSC v3 bildirimsel durum |

---

# BÖLÜM I – İlk denetim (A–J)

## A. Kurulum ve yapılandırma yönetimi

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|
| A1 | P1 | Kurulum emperatif PowerShell; `-WhatIf`/plan çıktısı, rollback, `uninstall` yok | WinGet Configuration (YAML DSC) / DSC v3 ile bildirimsel durum + plan + geri alma | Durum dosyası (paketler, firewall, görevler) + `apply -Plan` ve `ajanctl uninstall` |
| A2 | P1 | Sürüm pinleme yok: `uvx windows-mcp`, `npm -g @opencode/browse`, winget paketleri, OpenCode CLI hep "latest"; lock/SBOM/provenance yok | Lockfile + hash + SBOM + imzalı sürüm kaydı | `versions.json` (pin + sha256), aylık güncelleme adımı, `doctor` sürüm kontrolü |
| A3 | P0 | PS1 imzasız, SAC/AppLocker tespiti yok | İmzalı script + ön kontrol | Kod imzalama (mümkünse) veya en azından başlatıcıda MOTW kaldırma; `preflight`'a SAC/AppLocker sorgusu |
| A4 | P0 | Taze PC'de uçtan uca kurulum test edilmedi; Node `controlplane` adımında kuruluyor | Sandbox/VM'de sıfırdan smoke test | Windows Sandbox/VM test planı + adım sırası netleştirme |
| A5 | P2 | Profil seçimi elle (`work`/`personal`); yanlış seçim yanlış etiket/ayar uygular | Makine adı/rol eşleme + onay | `profiles[].match.computerName` + seçim onay ekranı |
| A6 | P2 | README'de küçük hata (`npm run doctor -- # yok`), `kitVersion` iki yerde (package.json + render.mjs) | Tek sürüm kaynağı, temiz doküman | `VERSION` dosyası; README temizliği |

## B. Kontrol düzlemi ve API

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| B1 | P0 | Failover yavaş/kaba: ancak `(retries+1) × jobTimeoutMs` (varsayılan 2×10 dk = 20 dk) sonra devreye giriyor; hata sınıflandırması yok — görev hatası ile sağlayıcı erişilemezliği aynı muamele; metin yedeği başarısız masaüstü eylemini "completed" gösterebiliyor | Hızlı hata sınıflandırma + devre kesici + `fallbackReason`; eylem işlerinde metin yedeği yerine `blocked/needs_openCode` durumu | `runner` hata kodları (`provider_unreachable`, `timeout`, `auth`, `task_error`), ilk denemede sağlayıcı yoklaması, yalnız sağlayıcı hatasında metin yedeği |
| B2 | P1 | Durum tek JSON; `jobs` ve `idempotency` sınırsız büyüyor; `version:1` migration yok | SQLite/WAL (`node:sqlite` veya better-sqlite3) + migration + retention | Aynı `StateStore` arayüzüyle SQLite'a geçiş; migration çerçevesi; TTL/temizlik |
| B3 | P1 | `agentd.jsonl` hiç döndürülmüyor; artefakt/yedek kotası yok | Boyut bazlı rotasyon + kota | Günlük rotasyon + sıkıştırma; artefakt kotası/arşiv; `backup` saklama sayısı |
| B4 | P1 | OpenAPI yok, şema doğrulaması elle; ETag/koşullu GET yok | OpenAPI 3.1 + sözleşme testleri | `openapi.json` üretimi, istek/yanıt şeması, sözleşme testleri |
| B5 | P0 | İptal (`DELETE /v1/jobs/:id`), öncelik, duraklat/devam, SSE/WS canlı çıktı, dead-letter yok; kuyruk yalnız kendi işlerini serileştiriyor, **etkileşimli OpenCode oturumuyla masaüstü kilidi yok** | SSE/WS olay akışı + iş kontrolü + danışma kilidi | `GET /v1/jobs/:id/events` (SSE), iptal, masaüstü kilidi (Windows-MCP `ControlStatus` / kilit dosyası) |
| B6 | P1 | `/v1/ask` eşzamanlılık sınırı yok; gövde 1 MB sabit, büyük PDF/görsel yüklenemez, streaming yükleme yok | Ask semaforu + parça yükleme/dosya referansı | Ask için eşzamanlılık 2; `POST /v1/artifacts` için dosya referansı (`path`) veya multipart |
| B7 | P1 | Webhook: HMAC imza yok; teslim geçmişi bellekte (restart'ta kayıp, replay/DLQ yok); lineer backoff; gelen hook'lar aynı token | İmzalı webhook + kalıcı outbox + jitter'lı exponential backoff + per-hook secret | `X-Ajan-Signature: sha256=...`, outbox tablosu, DLQ, `Retry-After` |
| B8 | P1 | Tek statik bearer token; rol/kapsam, rotasyon, istemci başına audit yok | Kısa ömürlü/kapsamlı token'lar + kimlik | `read` ve `admin` token'ları, `ajanctl token rotate`, Tailscale WhoIs/Serve kimliği |
| B9 | P2 | Zamanlayıcı yalnız günlük HH:MM yerel; cron/tz/DST/jitter/misfire politikası, enable/disable yok | tz'li cron + misfire politikası | `tz` + cron ifadesi (`run_once`/`skip`) + `enabled` alanı |
| B10 | P2 | `/v1/status` probları dar (RAM, disk, Tailscale bağlantısı, browse eşleşmesi, WhatsApp oturumu yok) | Kapsamlı prob + eşikler | Probe setini genişlet; H1 ile birleşik |
| B11 | P2 | `ajanctl` sınırlı (`jobs`, `logs`, `restore`, `update`, `uninstall`, `revoke`, `doctor --fix` yok); token yokken sessiz | Tam CLI + JSON çıktı + tamamlama | Komut setini tamamla, `--json` standardı |

## C. Yedek zekâ (OpenRouter)

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| C1 | P1 | OpenRouter istemcisinde 429/5xx/timeout retry/backoff yok | Sınırlı retry + `Retry-After` + devre kesici | `chat()` sarmalayıcısına 2 deneme, jitter, 429'da bekleme |
| C2 | P1 | Maliyet görünürlüğü yok: `usage.cost` state'e yazılmıyor, toplam/limit/uyarı yok | Bütçe + uyarı | İş kaydına `usage`, günlük/aylık bütçe alanı, aşımda yedeği kapatma + bildirim |
| C3 | P1 | Etkileşimli oturumlarda otomatik yedek yok; Go düşerse oturum hata verir, kullanıcı modeli elle değiştirmeli | Ajan/oturum seviyesinde model yedeği | `operator-yedek` ajanı (`model: openrouter/meta/muse-ember-1.1#max`, yönlendirme `google-vertex/global`); OpenCode model fallback davranışını doğrula; mobil için model değiştirme talimatı. (v3 düzeltmesi: eski DeepSeek referansı silindi — ADR-06) |
| C4 | P2 | Reasoning modeli: `finish_reason=length` + boş içerik durumu ele alınmıyor; `chatStream` agentd'de kullanılmıyor | Akıllı token bütçesi + streaming | `length` tespiti + net mesaj; `/v1/ask?stream=1` SSE opsiyonu |
| C5 | P2 | Tek sağlayıcı pinli (`google-vertex/global`, fallback kapalı): o sağlayıcı düşerse yedek de çalışmaz | Yapılandırılabilir ikincil sağlayıcı | `fallback.secondaryProviderOnly` opsiyonu (varsayılan kapalı) + net hata mesajı. (v3: sağlayıcı adı güncel) |
| C6 | ↪ E1'e birleştirildi (v3) | OpenRouter anahtarı düz metin dosyada + kullanıcı ortamında; DPAPI yok; sohbette paylaşıldı | DPAPI + rotasyon prosedürü | **Silindi (tekrar):** iş E1'de tek sahip; buradaki fark "anahtar rotate edildi" kabul maddesi E1'e taşındı |

## D. Ajan / OpenCode katmanı

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| D1 | ✅ TAMAMLANDI (21 Ara 2026) | Ajan dosyalarında `model` yoktu | Model politikası tanımlı | **Uygulandı:** profil `opencode.defaultModel = opencode-go/muse-ember-1.1`, `agentModel = opencode-go/muse-ember-1.1#max`; kök `model` + `operator`/`researcher` + dört komutta pinli; şema başka değeri kabul etmiyor. Kalan iş yalnız çeyreklik gözden geçirme (W8) |
| D2 | P0 | Sır koruması prompt kuralı; OpenCode `policies` hard-deny yok (`secrets`, `.env`, token dosyaları okunabilir) | Politika motoru + OS sırrı | `policies` ile `read`/`grep`/`glob`/`shell` hard-deny desenleri + DPAPI |
| D3 | P1 | `researcher` izolasyonu eksik: `browse_*` tümüyle açık (eval/click/upload, WhatsApp sekmeleri) → injection yüzeyi | Salt-okunur araç izolasyonu | `researcher` için `browse_eval`, `browse_click`, `browse_fill`, `browse_upload` vb. deny; yalnız `navigate/snapshot/screenshot/tabs` |
| D4 | P1 | Ajan eval seti yok; maliyet/token bütçesi yok; OpenCode OTEL desteği kullanılmıyor | Eval-driven + tracing + bütçe | 10–15 altın senaryo, `OTEL_EXPORTER_OTLP_*` servis ortamına, oturum/iş maliyet raporu |
| D5 | P2 | Kalıcı hafıza yok (gerçekler/tercihler yalnız AGENTS.md elle); konuşma sıkıştırma ayarı yok | Yapılandırılmış hafıza + compaction politikası | "memory" artefakt türü + `/v1/ask` öncesi ilgili artefakt enjeksiyonu; AGENTS güncelleme komutu |
| D6 | P2 | `websearch.provider: "random"` | Birincil + sıralı yedek | Anahtar girilince `exa` birincil; yedekler listelenir |

## E. Güvenlik ve gizlilik

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| E1 | P0 | Düz metin sır dosyaları (`opencode-password.txt`, `control-token.txt`, `openrouter-key.txt`) | DPAPI (`CryptProtectData`) / Credential Manager | Minik helper ile DPAPI şifreli saklama; runtime'da bellekte çözme; ACL sıkılaştırma |
| E2 | P0 | OpenCode `0.0.0.0` + yalnız parola; HTTP | Loopback + Tailscale Serve HTTPS veya arayüz-kapsamlı firewall | **ADR-02 kararı:** birincil yol `opencode.hostname: 127.0.0.1` + Tailscale Serve HTTPS; arayüz-kapsamlı firewall yalnız Serve kullanılamazsa fallback varyant (G2) |
| E3 | P0 | OpenSSH parola ile açık; `authorized_keys` yok | Yalnız anahtar SSH | `PasswordAuthentication no`, `PubkeyAuthentication yes` + `authorized_keys` veya profilde SSH kapalı |
| E4 | P0 | Pro'da RDP açılıyor; NLA/grup kısıtı yok; konsol oturumunu kilitleyip ajanın ekranını düşürebilir | RDP varsayılan kapalı | `access.rdp` varsayılan `false`; GUI yedeği RustDesk |
| E5 | P1 | Yükseltilmiş admin + tam yetki + WhatsApp + açık Chrome; sandbox/least privilege, eylem audit'i, riskli eylem onayı yok | Least privilege + policy-as-code + onay kapıları | Ajan için standart kullanıcı + seçili işler için UAC görevleri; riskli eylemlerde (ödeme, silme, toplu gönderim) insan onayı |
| E6 | P1 | Loglar hassas veri içerebilir, redaction/retention yok; kit `logs\` OneDrive'a senkron olabilir | Redaction + retention + log konumu politikası | Kit loglarını OneDrive dışına/işlem sonu temizliğe; secret/PII redaction |
| E7 | P2 | Telefon kaybı prosedürü manuel; `ajanctl revoke` yok | Tek komutla iptal + envanter | `ajanctl revoke` (Tailscale cihazı, OpenCode şifresi, token rotate rehberi) |
| E8 | P2 | İmzasız `browse.exe`, unpinned paketler, SBOM yok | Pin + hash + provenance + SBOM | A2 ile birlikte |

## F. Tarayıcı ve masaüstü otomasyonu

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| F1 | P1 | Watchdog yalnız `chrome.exe` var mı diyor; browse eşleşmesi, relay, WhatsApp oturumu/sekmesi kontrol edilmiyor | Uygulama seviyesinde sağlık probu | agentd probe'una `browse status` + opsiyonel WhatsApp oturum tespiti; bozulunca bildirim |
| F2 | P1 | `windows-mcp` her başlatmada latest (`uvx ... windows-mcp`), browse/OpenCode CLI/Node da pinsiz | Sürüm pinleme | `windows-mcp==<sürüm>` pin + ön yükleme + `versions.json` |
| F3 | P1 | Ekran görüntüsü token/gecikme maliyeti: varsayılan 1920×1080 tam ekran | Küçültülmüş görüntü + UIA önceliği | `WINDOWS_MCP_SCREENSHOT_SCALE=0.75`, `MAX_IMAGE_SIZE=1280x720`, `region`/`Snapshot` önceliği |
| F4 | P2 | `Clipboard`+Ctrl+V kullanıcının panosunu eziyor, geri yükleme yok | Pano yedekle/geri yükle | Sarmalayıcı veya kısa metinlerde `Type` tercihi |
| F5 | P2 | `browserCdp` sadece bayrak; browse bozulunca ikinci bağımsız otomasyon yolu yok | Çift yol / izole profil | Opsiyonel ayrı Chrome otomasyon profili + DevTools MCP; yoksa kabul |
| F6 | P2 | Çoklu monitör/DPI/çözünürlük profilde yok | DisplayInventory kaydı | Preflight'ta DisplayInventory + profil `display` alanı |

## G. Ağ ve uzaktan erişim

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| G1 | P1 | Tailscale doğrulanmıyor: unattended mode, ACL/tag, cihaz onayı, key expiry, Serve durumu; verify sadece "kurulu" | Tailnet politikası + doğrulama | `tailscale status --json` ile doğrulama, ACL örneği, `tailscale serve status` |
| G2 | P1 | Firewall CIDR'e dayalı, arayüze değil; Tailscale IPv6 aralığı kapsam dışı; OpenCode tüm arayüzlerde dinliyor | Arayüz + IPv6 kapsamı veya loopback+Serve | **ADR-02 sonrası kapsamı daraldı:** birincil yol E2 (loopback+Serve) olduktan sonra bu madde yalnız fallback varyantı ve IPv6/CIDR testleri için geçerli; `-InterfaceAlias Tailscale` + IPv6 testi opsiyonel |
| G3 | ↪ S2'ye birleştirildi (v3) | Heartbeat yok: PC kapanır/net giderse uyarı gelmez | Dead-man's switch | **Silindi (tekrar):** harici heartbeat işi S2'de tek sahip (Z7 ile birlikte somutlaştırıldı) |
| G4 | P2 | Uzaktan güç yönetimi yok (WOL, reboot/shutdown API, akıllı priz otomasyonu); BIOS AC-On sadece not | API'li güç yönetimi + WOL | `POST /v1/system/reboot` (onaylı) + WOL/priz prosedürü; BIOS doğrulaması |
| G5 | P2 | RustDesk güvenlik ayarları (kalıcı şifre, 2FA, whitelist) doğrulanmıyor | Yapılandırma doğrulaması | Verify'da kontrol / README manuel listesi netleştir |

## H. İnce istemci ve kaynak

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| H1 | P1 | Kaynak guard'ı yok: watchdog RAM/disk eşiğine bakmıyor; `maxParallelHeavyJobs` sadece şema | Kaynak-farkında kuyruk | Boş RAM < ~1,5 GB veya disk < ~5 GB → yeni işleri beklet + bildir; `agentd` RSS ölçümü |
| H2 | ↪ B3'e birleştirildi (v3) | Log/artefakt/yedek büyümesi sınırsız (B3 ile ortak) | Kota + retention | **Silindi (tekrar):** haftalık temizlik + kota B3'e taşındı; H tarafında kalan yalnız H1 kaynak guard'ı |
| H3 | P2 | Açılış fırtınası: OpenCode 8 sn, Chrome 15 sn, ControlPlane 20 sn, Watchdog 1 dk hepsi üst üste | Kademeli başlatma + düşük öncelik | Sıralı/kademeli başlatma, `BelowNormal` öncelik |
| H4 | P2 | Node heap 160 MB sabit; büyük arşiv/istek altında sık GC/OOM riski, dinamik ayar yok | Ölçülmüş dinamik sınır | Varsayılanı 192–256 MB'a çıkar, RSS izle + aşımda uyarı |

## I. Dayanıklılık, izleme, yedek

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| I1 | P1 | Yedek elle; `restore` yok; `secrets` yedek dışı (felakette yeniden üretilmeli), yedek doğrulama/hash yok | Zamanlanmış şifreli yedek + restore + tatbikat | Zamanlanmış DPAPI/şifreli yedek, `ajanctl restore`, yıllık geri yükleme testi |
| I2 | ↪ P2'ye birleştirildi (v3) | Metrik yok (Prometheus/OTLP), hata oranı/gecikme görünürlüğü yok; webhook hedefleri varsayılan boş → iş bitince/başarısız olunca haber gitmiyor | OTel metrik/trace + varsayılan bildirim kanalı | **Silindi (tekrar):** metrik işi P2'de; "varsayılan bildirim kanalı sorulsun" kısmı S4/P5'e taşındı |
| I3 | P2 | Güncelleme yönetimi yok: Chrome restart → WhatsApp sekmesi/eklenti düşer; Windows Update reboot; bakım penceresi/geri alma yok | Bakım modu + sürüm kanalı | `versions.json` + bakım modu + geri alma prosedürü |
| I4 | P2 | OpenCode sağlığı yalnız `/api/info` HTTP kodu; modelin gerçekten yanıt verip vermediği (Go kotası/oturumu) ölçülmüyor | Uçtan uca hafif yoklama | Periyodik "ping" işi (`opencode run` çok kısa prompt) veya `opencode models` kontrolü + kota durumu |

## J. Test, CI, doküman, sürüm

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| J1 | P0 | CI dosyası var ama klasör git deposu değil, remote yok, hiç çalışmadı; testler yalnız bu PC'de (Node 24/Windows) koştu; ubuntu-latest/Node 22 hedefi doğrulanmadı | Git + remote + yeşil CI | `git init`, özel remote, ilk push; CI'da Linux + Windows runner |
| J2 | P0 | PowerShell adımları için Pester yok; taze kurulum/Sandbox testi yok; UAC reddi, winget yok, internet yok hata yolları test edilmemiş | Pester + Sandbox smoke + hata enjeksiyonu | Pester birim testleri, Sandbox senaryosu, hata enjeksiyon testleri |
| J3 | P2 | JS tiplenmemiş (`// @ts-check`/JSDoc/TS yok), lint/format/coverage yok | Tip kontrolü + lint + coverage eşiği | `// @ts-check` + JSDoc veya TS, eslint, coverage |
| J4 | P2 | CHANGELOG/LİSANS yok; `kitVersion` iki yerde; kurulu kopya ile kit sürümü karşılaştırması ve `upgrade` yok | Tek sürüm kaynağı + upgrade | `VERSION`, CHANGELOG, LICENSE, `doctor` sürüm uyumu, `ajanctl upgrade` |
| J5 | P2 | Doküman dağınık (README + MIMARI + RATTLE + CHECKLIST + 0.5); tek "STATUS" raporu yok | Tek durum panosu | `STATE.md` + README sadeleştirme + `ajanctl report` |

---

# BÖLÜM II – Genişletilmiş denetim (K–T) – Aralık 2026 web araştırmasıyla

> Kaynaklar bölüm 5'te. Bu bölümdeki kodlar önceki A–J kodlarından bağımsızdır; çapraz referanslar parantez içinde verilmiştir.

## K. Windows 2026 "Agentic OS" standartları

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| K1 | P1 (v3'te Faz 1'e çekildi) | Ajan, insan oturumunda yükseltilmiş yetkiyle çalışıyor; ekran/WhatsApp/Chrome insan hesabıyla aynı | Windows 11 **Agent Workspace** (ayrı masaüstü, ayrı ajan hesabı, kapsamlı dosya erişimi, gözlenebilir/kesilebilir oturum); "Your Agent Should Not Run as You" | **ADR-01 kararı:** iki rejim — WhatsApp/Chrome insan oturumunda, kod/dosya işleri Workspace/MXC'de (U1/U2). Workspace fizibilitesini bu ayrımla yap; tek cümlelik kabul: hangi iş sınıfının hangi oturumda koştuğu tablo + 1 pilot iş |
| K2 | P1 | Windows-MCP ve Browse, OpenCode config'inde elle stdio; Windows ODR yok | **MCP on Windows / ODR**: `odr.exe add/configure`, MSIX'li MCP contained oturumda ayrı ajan hesabıyla çalışır, MCP proxy, Intune, denetim | windows-mcp/browse'ı ODR'ye kaydetme fizibilitesi; contained MCP + proxy ile izin/audit |
| K3 | P1 | `browse.exe`, PS1'ler, bazı araçlar imzasız; Smart App Control / Baseline Security Mode engelleyebilir | Windows **Baseline Security Mode / Smart App Control**: yalnız imzalı uygulama/servis/sürücü; **Azure Trusted Signing** (eski Azure Code Signing) | Preflight'a SAC/Baseline tespiti; PS1 + zip'i Authenticode imzala; imzasız bağımlılıklar için istisna/SAC kapalı senaryosu |
| K4 | P2 | Windows'un yerleşik ajan yüzeyi (Copilot Actions, Agent Connectors, dosya gezgini MCP) hiç değerlendirilmiyor | Windows 11'de Agent Connectors / ODR / File Explorer MCP resmi bileşenler | Yerel ajan yüzeyleriyle entegrasyon/çakışma analizi: bildirim, dosya, takvim işlerini onlara devretme |
| K5 | P2 | Core Ultra 5 125H'nin **NPU'su + Arc iGPU'su** hiç kullanılmıyor (ince istemci ilkesi gereği doğru) | Windows AI Foundry / Foundry Local, Phi Silica, Windows ML (NPU üzerinde küçük modeller) 2026 standardı | Bilinçli ret kaydı; ileride yalnız "okuma/OCR/özet gibi düşük riskli" işler için **varsayılan kapalı** opsiyonel yerel NPU modu — asla kritik yol değil |
| K6 | P2 | Windows Update / Chrome restart / OpenCode upgrade sonrası otomatik doğrulama ve bakım modu yok | Post-update healthcheck + bakım penceresi + hotpatch | Güncelleme sonrası ilk açılışta `verify`+`browse status`+WhatsApp sekme kontrolü; bozulursa bildirim |

## L. Ajan güvenliği ve yönetişim (OWASP Agentic Top 10 2026 / AI Act)

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| L1 | P0 | ASI01 Goal Hijack + ASI02 Tool Misuse: prompt kuralları dışında giriş/çıkış politikası, araç sınıfı (read/draft/send/destructive), **trifecta** (özel veri + güvenilmeyen içerik + dışa iletişim) kilidi yok | Tool-policy engine, least-agency tool scoping, parametre doğrulama, riskli eylemde onay | Araçları sınıflandır; "güvenilmeyen içerik okunduktan sonra gönderim/ödeme/silme" için ikinci onay; dışa iletişimde hedef doğrulama |
| L2 | P1 | ASI03 Identity & Privilege Abuse: ajan insan hesabıyla aynı kimlik, ayrı agent identity yok | **Entra Agent ID for local agents** (Ignite Kas 2026 preview), Agent 365, ayrı service account, kısa ömürlü token | Ayrı standart kullanıcı + ayrı token/kapsam (R1); kurumsal senaryoda Entra Agent ID değerlendir |
| L3 | P1 | ASI05 Unexpected Code Execution: PowerShell host'ta yükseltilmiş; sandbox yok | **OpenSandbox** (AAIF, Eki 2026), Windows Agent Workspace containment, AppContainer/WDAC, deny-by-default egress | Komut/kurulum işlerini sandbox veya ayrı VM'de çalıştır; en azından bilinmeyen dosya çalıştırmayı engelle |
| L4 | P2 | ASI06 Memory & Context Poisoning: artefaktlar/AGENTS.md güven seviyesi taşımıyor; ajanın yazdığı yanlış bilgi sonraki oturumda "doğru" sanılır | Doğrulanmış bellek yazımı, kaynak/trust etiketi, ephemeral context | Artefaktlara `trust: user\|agent\|web`, kaynak URL/hash; ajan kaynaklı iddiayı doğrulama kuralı |
| L5 | P2 | ASI07/ASI08: subagent, webhook, hook mesajları imzasız; zincirleme hata için hata bütçesi/devre kesici yok; A2A/ACP (Linux Foundation) yok | İmzalı ajanlar arası mesaj, circuit breaker, A2A/ACP | Subagent girdi/çıktı şeması + kaynak; kuyruk devre kesici; A2A gerekirse |
| L6 | P1 | ASI09 Human-Agent Trust Exploitation: "onay" düz metin; işlem özeti + hedef + geri alınabilirlik içeren **action-bound approval** yok; `whatsapp.mode: auto` | Forced confirmation on sensitive actions, verifiable approval | Onay kartı: kime/ne/geri alınabilir mi; auto modda bile para, silme, toplu mesaj, kişi değişiminde onay |
| L7 | P0 | ASI10 Rogue Agents: davranış tabanı, anomali, kill switch yok | Davranışsal izleme, sahiplik/bitiş tarihi, test edilmiş kill switch | `POST /v1/admin/kill` (ajana/kuyruğa dur, servisi durdur) + döngü/sapma alarmı (P1 metrikleriyle) |
| L8 | P2 | AI governance/uyum notu yok: veri hangi sağlayıcıya gidiyor, saklama, otomatik mesaj şeffaflığı | **EU AI Act Madde 50 şeffaflık 2 Ağu 2026'dan beri yürürlükte; önceden piyasadakiler için işaretleme geçişi 2 Ara 2026'da bitti; yüksek risk (Annex III) Digital Omnibus ile Ara 2027'ye ertelendi**; KVKK; otomatik asistan olduğunu belirtme | `VERI-HARITASI.md` bu kesin tarihleri içersin + saklama süreleri; WhatsApp'ta otomatik yanıt şeffaflığı (Madde 50); AI Act kapsam notu (v3 tarih düzeltmesi) |
| L9 | P2 | AIBOM yok: model, prompt, skill, MCP aracı, paket envanteri tutulmuyor | AIBOM / SBOM, provenance | `AIBOM.json` (model ID, sağlayıcı, prompt sürümü, skill sürümü, araç listesi + risk) |
| L10 | P1 | Aynı Chrome profili + tam internet erişimi + WhatsApp → veri sızıntısı yüzeyi geniş | Profil/hesap izolasyonu, egress allowlist, veri akışı denetimi | Hassas siteler için ayrı profil veya `allowedOrigins`; upload/mail/form/mesaj hedeflerini doğrula; dışa veri gönderimini logla |

## M. MCP 2026-07-28 ve protokol uyumu

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| M1 | P1 | `agentd` düz özel HTTP; MCP server değil → OpenCode dışı MCP istemcileri (Claude, ChatGPT, Copilot) erişemez | MCP **2026-07-28**: stateless core, header-based routing, cacheable list results, formal extensions | `agentd` üzerine ince MCP sarmalayıcı (`status/jobs/ask/artifacts/search`) — Streamable HTTP, header routing |
| M2 | P1 | Uzun işler polling; onay akışı yok | MCP **Tasks** (uzun süreçli iş), **MRTR** (`resultType: input_required`, `inputResponses`) | `/v1/jobs` yanına SSE olayları + MCP Tasks; onay gerektiren araçlarda MRTR benzeri `input_required` akışı |
| M3 | P1 | windows-mcp/browse araç listeleri pinlenmiyor, hash yok; tool description değişirse (rug pull) görülmez | MCP registry, imzalı sunucu, tool pinning; "her MCP aracını ele geçirilmiş say" | `tools.lock.json` (araç adı + şema hash), değişimde bildirim; izinli araç listesi; MCP gateway/proxy + audit + rate limit |
| M4 | P2 | OpenCode `CallToolRequest._meta["ai.opencode/sessionID"]` ile geliyor; bizim MCP katmanımız bunu audit'e yazmıyor | Oturum ID'siyle korelasyonlu audit | MCP gateway'de sessionID → audit kaydı |
| M5 | P2 | Araç içi onay/form kartı yok (MCP Apps/elicitation sadece OpenCode'ta sınırlı) | **MCP Apps** + MRTR onay UI'ları | Kritik araçlarda ne/kime/risk kartı; OpenCode yetenekleriyle eşle |
| M6 | P2 | `mcp.servers.windows` için `protocol`, `timeout`, `codemode` ayarları tanımlı değil (auto probe) | 2026-07-28 probe + net timeout'lar | Protokol sürümünü açıkça seç, timeout'ları belirle, codemode etkisini dokümante et |

## N. OpenCode V2'nin kullanılmayan 2026 yetenekleri

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| N1 | P1 | OpenCode Console workspace (Eki–Kas 2026): **Policies & budgets**, reservations, **service accounts**, personal API keys, gateway'e imzalı kimlik jetonu, Go Teams, paylaşılan skill/instructions; workspace config (`model`, `compaction`, `tool_output`, `media`, `warming`, `agents`) hiç kullanılmıyor. **17 Eki 2026 Console ihlali:** Console'da saklanan sağlayıcı anahtarları %1,4 kullanıcıda sızdı, $1000+ yetkisiz harcamalar oldu | Merkezî politika + bütçe + ajan kimliği + denetim; **anahtarları Console'a saklama** | Console kuracaksan: sağlayıcı anahtarlarını Console'a **koyma** (yerel env/auth'da kalsın), sert aylık bütçe tavanı + harcama alarmı şart; saklanmış anahtar varsa ilk 30 dk'da rotate runbook'u (W1 ile birlikte) |
| N2 | P1 | `opencode machine` (uzak çalışan makineler, `machines` bayrağı, remote worker update) deneysel olarak çıktı; biz manuel Tailscale/SSH/RustDesk/pair kullanıyoruz | Resmî uzak makine yönetimi | `opencode machine` komutunu araştır; resmî akışa geçiş ve mevcut Tailscale/pair ile çakışma analizi |
| N3 | P1 | Maliyet/kullanım görünürlüğü: `opencode stats --cost --models --days --json`, `session export --sanitize`, `debug config/agents` kullanılmıyor | Maliyet + oturum + yapılandırma raporu | `ajanctl report`: stats/cost, oturum sayıları, fallback maliyeti; export'ta `--sanitize` zorunlu |
| N4 | P2 | `opencode auth export/import` (sır içerir), auth envanteri, `OPENCODE_PASSWORD` yönetimi prosedürü yok | Kimlik bilgisi envanteri + şifreli yedek | `opencode auth list --format json` envanteri; DPAPI'li yedek; makineler arası taşıma runbook'u |
| N5 | P2 | Plugin ekosistemi (RPC, GUI, hook'lar, `plugin add/check/update`) kullanılmıyor | Plugin'lerle audit, bildirim, redaction, maliyet | İnce plugin'ler: oturum olayı → bildirim/audit, çıktı redaction; plugin pinleri |
| N6 | P2 | `opencode acp` (Agent Client Protocol) ve `serve` HTTP API'si dış istemcilere açılmıyor | ACP/HTTP API ile editör/başka istemci entegrasyonu | Gerekirse ACP/HTTP API üzerinden dış istemci |
| N7 | P2 | Oturum ayarları varsayılan: `warming` (önbellek TTL), `compaction` (background_compaction), `tool_output`/`media` limitleri, `codemode` | Maliyet/gecikme için yapılandırılmış oturum | Go/OpenRouter için warming; çıktı limitleri; compaction politikası; `v2.6.0` prompt-cache korumasından yararlan |
| N8 | P2 | OpenCode sürüm yaşam döngüsü: `opencode upgrade` ve Desktop otomatik güncellemesi var, biz sürümü sabitlemiyor/takip etmiyoruz (v2.6.0 17 Ara: discovery, identity, machine; v2.5.1 9 Ara) | Pin + changelog takibi | `versions.json` + aylık changelog kontrolü; Desktop CLI sürümüyle uyum testi |

## O. Tarayıcı 2026 standartları

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| O1 | P1 | **WebMCP** Chrome 149 origin trial'da (`document.modelContext`; eski `navigator.modelContext` değil), Gemini in Chrome destekliyor, DevTools'ta WebMCP paneli (kayıt/şema/çağrı geçmişi) var; bizim kit sadece "webmcp aracını kullan" diyen bir cümle | WebMCP: sayfanın sunduğu araç şeması + izinli origin + çağrı logu | Chrome 149+ sürüm kontrolü; WebMCP çağrılarını logla; araçları "güvenilmez sayfa verisi" say; WebMCP DevTools ile test |
| O2 | P1 | Chrome'un yerleşik ajanı **Gemini in Chrome auto browse** (Oca 2026; satın alma/paylaşımda duraklayıp onay isteme, imleçle seçim) ve **Skills in Chrome** hiç değerlendirilmiyor | Birinci parti tarayıcı ajanı + tekrar kullanılabilir Chrome Skills | Rekabet/entegrasyon analizi: hassas işlerde Gemini auto browse+onay mı, kendi Browse ajanı mı; aynı profilde iki ajan çakışması |
| O3 | P1 | Resmî **Chrome DevTools for agents / chrome-devtools-mcp v1.17.0** (17 Ara 2026): canlı Chrome'a MCP, ağ/konsol/performans/WebMCP domaini — kullanılmıyor | Derin debug + ikinci otomasyon yolu | Ayrı Chrome otomasyon profiliyle chrome-devtools-mcp'yi ikinci yol olarak değerlendir (Chrome 136+ default profil remote-debugging kısıtı) |
| O4 | P2 | Browse eklentisinin WebMCP desteği gerçek bir sitede test edilmemiş | WebMCP + CDP WebMCP domain | Seyahat/rezervasyon sitesiyle test; başarısızsa chrome-devtools-mcp/WebMCP DevTools'a yönlendir |
| O5 | P2 | Tek Chrome profili tüm oturumlar (banka, iş, WhatsApp) | Site bazlı izin, ajan profili/workspace, kalıcı oturum izolasyonu | En az 2 profil (hassas/kişisel vs ajan iş) veya Chrome Workspace; `allowedOrigins` + readOnly sekme politikası |

## P. Gözlemlenebilirlik (OpenTelemetry GenAI semconv 2026)

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| P1 | P1 | OpenCode `OTEL_EXPORTER_OTLP_*` desteği kullanılmıyor; agentd sadece JSONL log | **OTel GenAI semconv**: `invoke_agent`, `execute_tool`, `gen_ai.client.operation.duration`, token usage; MCP semconv (Development statüsünde, isimler değişebilir) | OpenCode servis ortamına OTel env'leri; agentd'ye hafif span/metric; audit kayıtlarını `gen_ai.*`'dan bağımsız tut |
| P2 | P1 | Metrik yok: p95 gecikme, hata oranı, kuyruk uzunluğu, iş süresi, fallback oranı, token/maliyet trendi | `/metrics` (Prometheus) veya OTLP; **`tool_calls`/`inference_calls` oranı = döngü göstergesi** | 8 temel metrik + `/metrics` veya OTLP; döngü eşiğinde uyarı |
| P3 | P2 | Audit trail uygulama loguyla karışık; değiştirilemezlik yok | Append-only/hash-chain audit, **ajan/oturum/araç/onay** kaydı; uyum için telemetriden bağımsız | Ayrı `audit.jsonl` (hash-chain), 90 gün retention |
| P4 | P2 | Her HTTP isteği loglanıyor, seviye/örnekleme yok | Log seviyesi + örnekleme + rotasyon | info/warn kademesi, yüksek hacimli uçlarda örnekleme |
| P5 | P2 | Uyarı kuralları yok (kuyruk birikti, art arda hata, fallback oranı arttı, disk azaldı) | Eşik tabanlı alert → bildirim | agentd içi 4-5 kural → webhook |

## Q. Tedarik zinciri, sürümler, Windows paket yönetimi

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| Q1 | P1 (v3'te Faz 1'e çekildi) | `engines >=20` (Node 20 Nis 2026'da EOL), CI `node-version: 22` | **Node 26 LTS "Lithium"**: 26.12.1 güvenlik yayını 21 Eki 2026, Active LTS 28 Eki 2026, 26.15.1 17 Ara 2026; Node 24, 20 Eki 2026'dan beri Maintenance | `engines >=26`, CI 26 (matris: 26 + 24-maintenance), winget'te sürüm pin — dikkat: winget LTS kanalı 24'ü gösterebilir, kurulumda 26'yı açıkça pinle (kabul: iki PC'de `node --version` 26.x) |
| Q2 | P1 | Node 26/24 yenilikleri kullanılmıyor | Yerleşik **`node:sqlite`**, **Permission Model** (`--permission --allow-fs-read/write`), yerel TypeScript type stripping, `node --test` coverage | B2 (SQLite), J3 (TS/typecheck), agentd'yi permission modeliyle çalıştırma denemesi |
| Q3 | P1 | Kurulum emperatif PowerShell | İki ayrı hat var (v3 düzeltmesi): **`winget configure`** (PowerShell DSC tabanlı klasik akış) ve **Microsoft DSC v3** (`dscv3` komutu, DSC 3.3, `Microsoft.Windows/*` kaynakları) — ikisini karıştırma | Önce hattı seç (öneri: paketler için `winget configure`, registry/env için DSC v3 kaynakları), örnek `configuration.dsc.yaml` + `--what-if` çıktısını kabul kanıtı yap; PS yalnız boşluklar için (bkz. U8) |
| Q4 | P1 | İmzalama/attestation/SBOM yok | **Azure Trusted Signing**, GitHub artifact attestations (Sigstore, SLSA provenance, SBOM), CycloneDX | Release'te SBOM + attestation + imzalı zip/PS1; `gh attestation verify` doğrulaması |
| Q5 | ↪ A2'ye birleştirildi (v3) | Bileşen envanteri/sürüm kilidi yok: OpenCode, uv/Python 3.14, windows-mcp, browse, Node, Tailscale, RustDesk, OpenSSH, Autologon | `versions.lock.json` + CVE kaynağı (OSV/GitHub Advisory) | **Silindi (tekrar):** envanter/kilit A2'de; CVE rapor kısmı Q6 ile birlikte `ajanctl doctor --versions` olarak A2 altında |
| Q6 | P2 | Kaynak doğrulama zayıf: npm global (browse), uvx (windows-mcp), winget manifest pinlenmiyor | Hash pin (`uv --require-hashes` benzeri), npm lock, imzalı manifest | Pin + hash + kaynak doğrulama |
| Q7 | P2 | NOTICE/lisans envanteri yok | Bileşen lisans listesi | `NOTICE.md` + lisans tablosu |

## R. Kimlik, ağ, cihaz (2026)

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| R1 | P1 | İnsan ve ajan aynı token/şifreyi kullanıyor; rol/kapsam ayrımı yok | Ayrı **agent identity** (Entra Agent ID local preview, service account), kısa ömürlü token, actor alanlı audit | `admin` (insan) vs `agent` (iş) token'ları; kısa ömür + rotasyon; audit'te `actor` |
| R2 | P1 | Tailscale ACL/tag/cihaz onayı/tailnet lock/`tailscale serve` kimlik başlığı yok; ajan cihazı insan cihazıyla aynı kimlikte | Tailnet politikası: `tag:office-agent` ACL, Serve + kimlik başlığı doğrulaması, tailnet lock/device approval | ACL dosyası + `tailscale serve` arkasında OpenCode; doğrulama adımı |
| R3 | P2 | Passkey/Windows Hello ESign yok; parola+QR ana yöntem | Passkey/WebAuthn, Windows Hello Enhanced Sign-in Security, hardware key | Tailscale/OpenRouter/yerel admin için passkey/2FA; Windows Hello zorunlu |
| R4 | P2 | Cihaz/donanım envanteri yok (BIOS, BitLocker, RustDesk ID, tailnet cihazları) | Envanter + değişiklik uyarısı | `ajanctl inventory` JSON; yeni tailnet cihazı/BIOS değişiminde uyarı |
| R5 | P2 | RustDesk public relay, 2FA/whitelist ayarları yok; Tailscale yedek yolu yok | Kendi relay (hbbs/hbbr) veya subnet router; RustDesk güvenlik ayarları | RustDesk 2FA + IP whitelist + kalıcı şifre doğrulaması; gerekirse kendi relay |
| R6 | P2 | WOL/akıllı priz/BIOS AC-On sadece not; yedek internet (4G/5G router) yok | Uzaktan güç + yedek bağlantı | WOL/priz API + BIOS doğrulaması; kritikse WWAN yedek |

## S. İşletim, yedek, süreklilik

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| S1 | P1 | `ajanctl backup` manuel, aynı diskte; restore ve tatbikat yok | **3-2-1**: 3 kopya, 2 ortam, 1 offsite + düzenli **restore testi** | restic/kopia (şifreli, artımlı, offsite/OneDrive/S3) + aylık restore tatbikatı + RPO/RTO |
| S2 | P1 | Harici dead-man's switch yok: PC/internet kesilince uyarı gelmez | Dış ağdan heartbeat (healthchecks.io, Uptime Kuma, **Beszel + Tailscale**) | `ajanctl heartbeat` → harici servis; "PC offline/kuyruk tıkandı" alarmı |
| S3 | P1 | Sürekli izleme yok; watchdog sadece yerel servis var mı bakıyor | Hafif harici izleme + kaynak panosu (disk/RAM/sıcaklık/uptime) | Telefonda/başka PC'de Uptime Kuma/Beszel; agentd'den hafif metrik |
| S4 | P2 | Bildirim tek ham webhook; kanal/önem/eskalasyon yok | **Apprise**/ntfy/Telegram/Pushover/e-posta çoklu kanal + eskalasyon | `notify.channels[]` + seviye + eskalasyon (job.failed 2 kez → telefon) |
| S5 | P2 | Bakım modu yok: Windows Update/Chrome restart/OpenCode upgrade sırasında kuyruk çalışmaya devam eder | Planlı kesinti + ajan farkındalığı | `POST /v1/maintenance {on,minutes}` → kuyruk duraklar, ajan "bakımdayım" der |
| S6 | P2 | DR/System Restore/imaj sadece öneri; BitLocker kurtarma anahtarı prosedürü yok | Test edilmiş DR + kurtarma anahtarı saklama | DR tatbikatı + recovery key güvenli yedek (Entra/print) |
| S7 | P2 | Cihaz sertleştirme eksik: VBS/HVCI/Credential Guard, Secure Boot, BIOS şifresi, USB engeli kontrol edilmiyor | Windows 11 güvenlik temeli (VBS/HVCI, Credential Guard, Secure Boot) | `verify`/envanterde durum kontrolü + checklist |

## T. Ürün, UX, veri, topluluk

| Kod | Öncelik | Tespit | 2026 standardı / daha iyisi | Plan |
|---|---|---|---|---|
| T1 | P2 | Telefon için hızlı panel/kısayol yok (OpenCode Mobile var ama status/ask/job için tek dokunuş yok) | PWA / Shortcuts / Tasker HTTP eylemleri | Telefon için "Ajan Panelim" mini PWA (statik HTML + token) veya kısayol şablonları |
| T2 | P2 | WhatsApp resmî **Business Cloud API** değerlendirmesi yok: Ocak 2026'da Business API'de genel amaçlı AI botları yasak; 1 Eki 2026'dan itibaren müşteri yanıtları ücretli; resmî API'de iş otomasyonu serbest | İş mesajları için Cloud API; kişisel kullanımda GUI'de düşük hacim + onay | Cloud API geçiş fizibilitesi (şablon/maliyet/onay); GUI otomasyonunu düşük hacimle sınırla |
| T3 | P2 | Veri haritası/gizlilik metni yok: hangi veri OpenCode Go/OpenRouter/Exa/Chrome/WhatsApp'a gidiyor, saklama süresi? | KVKK/GDPR aydınlatma, veri minimizasyonu, saklama politikası | `VERI-HARITASI.md` + silme prosedürü + asgari veri ilkesi |
| T4 | P2 | Doküman tek büyük README; `STATE.md`, CHANGELOG, LICENSE, ekran görüntülü hızlı kılavuz yok | Sürümlü doküman + durum panosu | `STATE.md` + CHANGELOG + LICENSE + telefondan okunur 1 sayfa |
| T5 | P2 | Git deposu/lisans/katkı dosyaları yok; testlerin çalıştırma belgesi dağınık | Açık kaynak hijyeni (LICENSE, CONTRIBUTING, CI badge) | `git init` + lisans seçimi + CONTRIBUTING + README sadeleştirme |

---

---

# BÖLÜM III – 2. Dalga denetim (Aralık 2026 çapraz araştırma)

> Bu bölüm v3 ile eklendi. Biçim iyileştirmesi: her maddeye **Çaba (S/M/L saat)** ve **Kabul testi** eklendi (PM6 düzeltmesi). Çaba tahminleri: S ≤ 4 sa, M ≤ 1 gün, L > 1 gün.

## PM. Planın kendisindeki kusurlar (meta denetim)

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| PM1 | P0 | Belirsiz fiiller: "araştır/değerlendir/incele/düşün" — teslim çıktısı ve kabul testi yok (ör. K4, G4, F5, N2, N5, D5) | Her maddede deliverable + kabul testi | Çaba S · Kabul: tüm maddeler "çıktı + test" cümlesiyle yeniden yazıldı (bu bölümden itibaren); eski maddelere Faz checklist'leriyle eşleme |
| PM2 | P0 | Öncelik şişmesi: 16 P0 (%13) kapı kilidi; P0/P1/P2 ölçütü tanımsız | P0 = güvenlik kapısı + doğruluk | Çaba S · Kabul: bu sürümde P0 ölçütü yazıldı; Faz 0 kapısı 13 maddeye indirildi (Bölüm 3) |
| PM3 | P1 | Tekrar/çakışma: E1=C6, B3=H2, I2≈P2, G3=S2, A2≈Q5/Q6, D4≈P1 | Tek iş = tek kod + tek sahip | Çaba S · Kabul: **yapıldı** — 5 kod birleştirildi/silindi (birleştirme haritası yukarıda); D4/P1 çakışması korundu (farklı iş: eval vs telemetri) |
| PM4 | P0 | Çelişkiler çözümsüz: E5↔tam yetki, K1↔insan Chrome, E2↔G2, B1↔L1 | ADR ile karar | Çaba S · Kabul: **yapıldı** — ADR-01..06 yukarıda; her çelişki tek karara bağlandı |
| PM5 | P1 | Eskimiş/hatalı varsayımlar: Q1 Node 22 CI, Q3 DSC karışıklığı, C3/E15 DeepSeek, D1 açık görünüyor | Sürüm/kapanış disiplini | Çaba S · Kabul: maddeler yerinde düzeltildi (Q1, Q3, C3, C5, D1, N1, L8); plan başlığına v3 + tarih eklendi |
| PM6 | P1 | Eksik boyutlar: effort, bağımlılık, sahip, tarih, $ maliyet, risk, rollback, KPI yok | Planlanabilirlik | Çaba M · Kabul: Bölüm III'te Çaba+Kabul sütunları; bağımlılıklar Bölüm 3 notlarında; KPI baseline kurulum checklist'inde (Z3) |
| PM7 | P1 | Faz içi bağımlılıklar gizli (SQLite→outbox, OTel→eval, DPAPI→policy, MXC→sandbox) | Bağımlılık grafı | Çaba S · Kabul: Bölüm 3'te "uygulama sırası bağımlılıkları" listesi eklendi |
| PM8 | P0 | Kapsam kör noktaları: telefon tarafı, sesli komut, TR locale/unicode, pano senkronu, Recall, ofis proxy/TLS/NTP, ekran gizliliği, WhatsApp kanıtı yoktu | Tam yüzey kapsamı | Çaba S · Kabul: U–AA bölümleriyle kapatıldı; hiçbiri planda "yok" olarak kalmadı |
| PM9 | P1 | Madde bazında kabul testi ve KPI baseline/hedef yok | Test edilebilir kapanış | Çaba M · Kabul: Bölüm III maddelerinin her birinde kabul cümlesi; 5 KPI (setup dk, iş başarı %, fallback %, aylık $, MTTR) kurulumda ölçülür |
| PM10 | P2 | Planın kendisinin version/expiry/review tarihi yok; standartlar aylık değişir | Yaşayan plan disiplini | Çaba S · Kabul: başlığa v3 + tarih; aylık standart taraması görevi (Z4 ile birlikte) |

## U. Windows 2026 native platform

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| U1 | P0 | MXC sadece "sandbox" kelimesi; gerçek: **Microsoft Execution Containers 7 Eki 2026 GA** (Copilot/Codex kullanıyor; Intune yönetimi henüz yok, microVM backend deneysel, backend'ler arası uygulama farkı var) | OS-seviyesinde politika tanımlı sandbox | Çaba L · MXC öğrenme (audit) modunda pilot: komut işlerinde politika dosyası + ihlal logu; kabul: 1 pilot iş MXC altında, ihlal logu artefakt |
| U2 | P0 | K1 çelişkisi somut: Agent Workspace ayrı masaüstü/hesap → insan Chrome/WhatsApp Web'i göremez | İki rejim (ADR-01) | Çaba M · Kabul: iş sınıfı → oturum tablosu (WhatsApp=insan, kod=izole) + ADR-01 onayı |
| U3 | P1 | ODR contained MCP, MSIX paketi ister; `uvx` stdio servisleri contained çalışamaz | ODR kaydı + MSIX/manifest + `odr.exe configure` | Çaba L · 1 günlük spike: MSIX sarmalama maliyeti; olmazsa "contained değil" risk kaydı ADR'ye; kabul: spike raporu (1 sayfa) |
| U4 | P1 | Baseline Security Mode / Smart App Control imzalı kod ister; Trusted Signing uygunluk/maliyeti planda yok | Azure Trusted Signing (bulut imza servisi) | Çaba S · Kabul: uygunluk + fiyat notu ADR'de; imza akışı (PS1 hash imza) pilotu veya "SAC kapalı PC varsayımı" kararı |
| U5 | P1 | **Recall** (Copilot+ ekran görüntüleri) planda yok; ajan ekranları da görüntülenebilir | Recall varsayılan kapalı/managed'da yok; Ayarlar > Gizlilik > Recall & snapshots | Çaba S · Kabul: preflight'ta Recall durumu sorgusu + kapalı doğrulaması, Click to Do yüzey kontrolü |
| U6 | P1 | Defender **ASR + Controlled Folder Access** ajan yazma/indirmesini bloklayabilir | ASR önce **Audit** modunda (Block değil) | Çaba M · Kabul: ASR/CFA durum sorgusu preflight'ta; kırılan iş için olay 1121 + dar exclusion kaydı |
| U7 | P1 | Scriptler **PowerShell 5.1**'e kilitli; 2026 standardı **7.6 LTS** (5.1 bakım modunda) | pwsh 7.6 LTS | Çaba M · Kabul: karar ADR'si (5.1'de kal / 7.6'ya geç); ikisi de desteklenecekse scriptler iki sürümde de parse+test |
| U8 | P1 | Q3 düzeltmesi: `winget configure` PowerShell DSC akışıdır; **DSC v3** (`dscv3`, DSC 3.3) ayrı hattır | İki hattı ayır | Çaba M · Kabul: hat seçimi + örnek `configuration.dsc.yaml` + `--what-if` çıktısı kabul kanıtı |
| U9 | P2 | Foundry Local / Phi Silica / Aion: Copilot+ için **40 TOPS NPU**; Core Ultra 5 125H altı → iki PC'de zaten uygun değil | Windows AI APIs (Phi Silica → Aion Instruct) | Çaba S · Kabul: "yerel çıkarım yok" kararı donanım gerekçesiyle ADR-07'ye yazıldı (aşağıda eklenebilir); 40 TOPS altı makine gelirse yeniden aç |
| U10 | P2 | Hotpatch/güncelleme halkası yok: Windows Update + Chrome + OpenCode restart çakışması | Bakım penceresi + post-update healthcheck | Çaba M · Kabul: güncelleme sonrası ilk açılışta `verify` otomatik + bozulursa tek bildirim; Hotpatch uygunluğu preflight'ta |

## V. Ajan güvenlik mimarisi (OWASP ASI üzerine somutlaştırma)

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| V1 | P0 | L1 "trifecta" diyor ama mimari yok: güvenilmeyen içeriği okuyan ajan aynı zamanda gönderim yapıyor | **CaMeL/FIDES**: güvenilir planlayıcı + karantinada çıkarım (araçsız Q-LLM) + politika motoru; computer-use uyarlaması (Oca 2026) | Çaba L · Kabul: iki aşamalı akış canlı — karantina çıkarımı (yapılandırılmış veri: kim/ne/tarih) → ana ajan planlar; ham güvenilmeyen metin eylem bağlamına girmez |
| V2 | P0 | Araç sınıfı + onay matrisi tanımsız | Least-agency tool policy (ASI02) | Çaba M · Kabul: matris dosyada: `read` serbest · `draft` serbest · `send` hedef doğrulama+özet onay · `destructive` her seferinde kart; `researcher`'da send/destructive deny (testle doğrulanır) |
| V3 | P1 | Bellek zehirlenmesi (ASI06): güven etiketi yok, yanlış bilgi sonraki oturumda "doğru" sanılır | Doğrulanmış bellek yazımı, provenance | Çaba M · Kabul: artefaktta `trust: user\|agent\|web` + kaynak URL/hash; agent/web kaynaklı iddia eylem öncesi doğrulanır |
| V4 | P1 | Kill switch (L7) tanımsız | Test edilmiş kill switch + davranış tabanı (ASI10) | Çaba M · Kabul: `POST /v1/admin/kill {scope}` 5 sn içinde tam duruyor (testli); iş başına adım/araç/token tavanı aşımında otomatik dur + bildirim |
| V5 | P1 | Onay yorgunluğu (ASI09) + sesli komut yanlış anlaşılma riski planda yok | Action-bound approval; sesle tek başına onay sayılmaz | Çaba M · Kabul: onay kartı (ne/kime/tutar/geri alınabilir mi) + süre; kritik eylem sesli komutta ekranda tekrar ettirilir |
| V6 | P1 | Egress kontrolü yok: ajan her yere istek atabilir | Deny-by-default egress, DNS filtreleme | Çaba M · Kabul: çıkış allowlist (sağlayıcı/API alanları) + bilinmeyen alan log+onay; test: rastgele alan isteği bloklanır |
| V7 | P2 | Ekran görüntüsü gizliliği: banka/şifre sekmeleri açıkken görüntü sağlayıcıya gider | Hassas sekme farkındalığı, bölge kırpma | Çaba M · Kabul: tam ekran yerine `region`/`Snapshot` varsayılanı; hassas grup etiketli sekmeler çekilmez; screenshots saklanmaz |
| V8 | P2 | Windows pano geçmişi + bulut pano senkronu: yapıştırılan taslak/sır buluta gidebilir | Pano geçmişi/bulut senkronu kapalı | Çaba S · Kabul: pano geçmişi kapalı doğrulaması preflight'ta; uzun metinde yapıştır-sonra-temizle, kısa metinde `Type` |

## W. MCP 2026-07-28 + OpenCode/Console (somutlaştırılmış)

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| W1 | P0 | **OpenCode Console ihlali (16–17 Eki 2026)**: Console'da saklanan sağlayıcı anahtarları %1,4 kullanıcıda sızdı, $1000+ yetkisiz harcamalar — N1 bu dersten habersizdi | Anahtarı Console'a saklama; sert bütçe tavanı; olağandışı harcama alarmı | Çaba S · Kabul: Console'a anahtar koyma kuralı README'ye yazıldı; bütçe tavanı + alarm kurulu; "saklandıysa ilk 30 dk rotate" runbook'u (Z11) |
| W2 | P1 | M1/M2 genel: 2026-07-28 somut listesi yok | Stateless core (initialize yok), **header-based routing**, cacheable list results, OAuth sertleştirme (RFC 9207, CIMD), **MRTR** (`input_required`+`inputResponses`, `requestState`), **Tasks** | Çaba L · Kabul: MCP sarmalayıcı bu 6 maddeyle; MRTR onay akışı 1 araçta demo; uzun işler Tasks ile |
| W3 | P1 | MCP Registry yayın adımları yok | Resmî registry: `server.json` (açıklama ≤100 krk), sahiplik kanıtı (npm `mcpName`, PyPI `mcp-name:`), reverse-DNS namespace doğrulaması | Çaba M · Kabul: `agentd` MCP olursa `server.json` üretilmiş (yayın opsiyonel, kişisel kullanımda envanter olarak); kanıt alanları dolu |
| W4 | P1 | M3 araç pinleme yetersiz: tanım değişimi (rug pull) görülmez | Tool locking + gateway policy/audit | Çaba M · Kabul: `tools.lock.json` (araç adı + girdi şeması hash); değişimde `verify` FAIL + bildirim; gateway allowlist+rate limit+audit |
| W5 | P1 | N2 `opencode machine` belirsiz: deneysel (`machines` bayrağı arkada) | Üretime almadan önce GA kararı | Çaba S · Kabul: karar tarihi kondu: GA olana kadar kurma; GA'da Tailscale/pair akışıyla karşılaştırma testi |
| W6 | P1 | N3/N4 somut değil; `auth export` sır içeriyor riski yazılmamış | `stats --cost --json` → artefakt; `auth export` şifreli saklama | Çaba M · Kabul: haftalık maliyet raporu işi çalışıyor (stats JSON → artefakt, %80 bütçe alarmı); auth export yalnız DPAPI yedeğe |
| W7 | P2 | N7 ayar değerleri yok | `warming` (interval auto/TTL), `compaction`, `tool_output`/`media` limitleri | Çaba S · Kabul: değer tablosu config'e yazıldı (tool_output taşma kesme, warming auto, compaction politikası) |
| W8 | P2 | Model pin riski: `muse-ember-1.1` yerini yeni sürüme bırakırsa şema pin'i yükseltmeyi engeller; max effort kotası ölçülmüyor | Çeyreklik model/katalog gözden geçirmesi | Çaba S · Kabul: takvim girdisi (3 ayda bir): katalog kontrolü + 2 haftalık kota/maliyet baseline raporu; değişim ADR ile |

## X. Tarayıcı / computer-use (2026)

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| X1 | P1 | O1 WebMCP genel: deneme süresi + API adı değişikliği (`navigator.modelContext` → `document.modelContext`, 21 Tem 2026) yok | Chrome 149 origin trial, Gemini in Chrome, DevTools WebMCP paneli | Çaba M · Kabul: WebMCP'li test sitesinde çağrı logu + DevTools panel kanıtı artefakt; trial bitim tarihi takvime işli |
| X2 | P1 | O2 Gemini auto browse çakışması tanımsız: aynı profilde iki ajan | Birinci parti ajan + kendi ajanı aynı anda çalışmaz | Çaba S · Kabul: kural ADR'ye yazıldı: bir profilde tek ajan; hassas işte kimin duraklayıp onay isteyeceği net |
| X3 | P1 | O3 karar ölçütü yok: iki sunucu da aktif bakımlı (chrome-devtools-mcp v1.17.0 / playwright-mcp 0.0.86, Kasım 2026 güncel) | DevTools MCP: debug/perf/ağ; Playwright MCP: akış sürme, a11y ağacı, CLI token-verimli | Çaba M · Kabul: seçim tablosu: debug→DevTools MCP, form akışı→Browse/Playwright; kurulum yalnız tablo gerektirirse |
| X4 | P1 | Türkçe/unicode test matrisi yok (gerçek hata sınıfı) | TR başlat menüsü, TR WhatsApp etiketleri, ş/ğ/İ/ı/emoji yazımı | Çaba M · Kabul: 10 maddelik dil matrisi geçti (TR karakter+emoji mesaj, TR uygulama adı, TR arama); başarısızsa paste yolu zorunlu işareti |
| X5 | P1 | Chrome senkronu/telemetrisi: kişisel profil buluta senkronlanıyor | Profil izolasyonu + senkron politikası | Çaba S · Kabul: ajan profili: senkron/arama önerileri/şifre senkronu kapalı; ana profilden ayrı klasör |
| X6 | P1 | Golden computer-use seti yok; OSWorld 2.0 dersi: %85 benchmark ≠ uzun ufuklu gerçek iş | Final-state grading, sandboxed VM | Çaba L · Kabul: 15 görevlik kendi setimiz final-state ile; her prompt değişiminde koşulur (Z5 ile birleşik) |
| X7 | P2 | Browse eklentisi Web Store'dan otomatik güncellenir — sürüm pinlenemez | Eklenti tedarik zinciri riski | Çaba S · Kabul: kabul kaydı: güncelleme sonrası `browse status` + 1 smoke görevi zorunlu checklist'te |

## Y. Veri / hukuk / maliyet

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| Y1 | P1 | L8 tarihleri eksik olabilir | **EU AI Act**: Madde 50 şeffaflık 2 Ağu 2026'dan beri; işaretleme geçişi 2 Ara 2026'da bitti; **yüksek risk Ara 2027'ye ertelendi** (Digital Omnibus) | Çaba S · Kabul: `VERI-HARITASI.md` bu kesin tarihlerle; WhatsApp skill'ine otomatik asistan beyanı (Madde 50) |
| Y2 | P1 | KVKK: WhatsApp artefaktları üçüncü kişi verisi; silme/saklama yok | KVKK saklama sınırlaması + yok etme | Çaba M · Kabul: saklama 90 gün tanımı + `ajanctl purge-artifact` çalışıyor; purge sonrası TF-IDF indeksi yeniden kuruluyor (testli) |
| Y3 | P1 | OpenRouter gizliliği planda yok; özellikle `google-vertex/global` tek sağlayıcı | Provider data policy (`deny` eğitim), **ZDR** uçları, girdi/çıktı logu ≥3 ay (silme isteyene dek), Vertex'te işaretli içerik **90 gün** güvenlik saklaması (18 Eki 2026'dan beri) | Çaba S · Kabul: hesap ayarları denetlendi (training opt-out, ZDR uç listesi); yüksek gizlilik işlerinde yedeği kullanma kararı veri haritasında |
| Y4 | P1 | T2 Cloud API genel: fiyat + 2027 kırılımı yok | 1 Eki 2026 utility ücretli; **13 Eki 2027 Cloud API marketing sonu** → Marketing Messages API; utility/auth/service kalıyor | Çaba M · Kabul: fizibilite notu (şablon kategorileri, opt-in, ülke başına mesaj $ tablosu, 2027 ayrışma görevi); GUI otomasyonu yalnız düşük hacim kişisel kullanım |
| Y5 | P1 | "Max effort her zaman" maliyeti ölçülmüyor | Bütçe + kota telemetrisi | Çaba M · Kabul: 2 hafta baseline raporu (Go kotası + OpenRouter $/iş); iş başına token tavanı + %80 uyarı; trivial işte bile max kararı sabit, rapor görünür |

## Z. Operasyon, test, plan yönetimi

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| Z1 | P0 | Tehdit modeli + veri akışı/trust-boundary diyagramı yok | MAESTRO/STRIDE agentic threat model | Çaba M · Kabul: 2 sayfalık tehdit modeli dosyada: varlıklar (kimlik, sır, Chrome oturumu), sınırlar (telefon↔PC↔sağlayıcı), ASI eşlemesi |
| Z2 | P1 | ADR / "yapılmayacaklar" listesi yok; tartışmalar tekrarlanır | Architecture Decision Records | Çaba S · Kabul: ADR-01..06 yukarıda + ADR-07 yerel çıkarım yok (U9); yeni kararlar ADR numarasıyla |
| Z3 | P1 | Plan yönetimi: çaba/bağımlılık/sahip/kabul sütunları yoktu (PM6) | Planlanabilirlik | Çaba M · Kabul: Bölüm III formatı standart oldu; 5 KPI baseline'ı kurulum checklist'inde (setup dk, başarı %, fallback %, aylık $, MTTR) |
| Z4 | P1 | İnce istemciye yerel trace backend tuzağı: Langfuse ClickHouse ister | Langfuse (MIT, self-host) **uzak** sunucuda; OTLP HTTP; gen_ai + OpenInference eşlemesi | Çaba M · Kabul: backend uzak (bulut/kiralık); PC'lerde yalnız OTLP gönderimi; Development statüsü notu (P1) ile birlikte |
| Z5 | P1 | Eval altyapısı belirsiz: "altın senaryo" nasıl koşulur yok | **Inspect AI** / agentevals: bir kez kaydet, çok kez değerlendir (golden replay, token yakmadan) | Çaba L · Kabul: 15 görev kayıt seti + final-state grader; prompt/model değişiminde replay regresyonu yeşil |
| Z6 | P1 | Yedek somut değil: restic/kopia + object-lock + **3-2-1-1-0** (1 immutable + 0 hatalı) | Şifreli artımlı offsite + aylık izole restore tatbikatı | Çaba M · Kabul: araç seçildi (kopia/restic + S3 object lock), aylık tatbikat takvimde, RPO/RTO sayıları yazıldı |
| Z7 | P1 | Telefon tarafı sıfır: pil optimizasyonu uygulamayı öldürür; PC reboot sonrası 5 dk'lık pairing linkiyle kurtarma yapılamaz | Autostart whitelist, wakelock, uzun ömürlü el bağlanma (şifre + Serve/Tailscale adresi yer işareti) | Çaba M · Kabul: telefon maddeleri + "PC reboot → telefondan el ile bağlanma provası" checklist'te, prova artefaktı var |
| Z8 | P1 | Ofis ağı gerçekleri yok: kurumsal proxy/MITM CA, DNS, NTP, UDP blokajı | `NODE_EXTRA_CA_CERTS`, `HTTP_PROXY`, NTP (<2 dk kayma), DERP TCP yedeği | Çaba M · Kabul: preflight'a proxy/saat/DNS/DERP/MITM-CA testleri; hepsi yeşil veya bilinen istisna kaydı |
| Z9 | P1 | Kit OneDrive'da **çalışırken** senkron kilidi/smart-sync stub riski | Yerel kopya üstünde çalış | Çaba S · Kabul: kurulum kiti önce `%LOCALAPPDATA%` altına kopyalar; OneDrive dosyaları "her zaman bu cihazda" |
| Z10 | P2 | Git hijyeni eksik: gitleaks/push protection/Dependabot yok; "geçmiş değiştirilemez" dersi yok | Pre-commit gitleaks + push protection + Dependabot/Renovate | Çaba S · Kabul: `git init` ile gitleaks hook + push protection açık + bot kurulu; sızıntıda ilk 30 dk sırası runbook'ta |
| Z11 | P2 | Olay müdahale runbook'ları yok (asi davranışı, telefon kaybı, WhatsApp banı, anahtar sızıntısı) | Denenmiş IR playbook | Çaba M · Kabul: 4 tek-sayfalık runbook (adım numaralı, kanıt toplama dahil); ban itiraz paketi şablonu; 1 masaüstü tatbikatı |

## AA. İleri seviye platform kararları

| Kod | Öncelik | Tespit | 2026 standardı | Plan (somut + kabul) |
|---|---|---|---|---|
| AA1 | P2 | L3 "sandbox" genel; seçenekler karşılaştırılmamış | **MXC** (GA, Windows-native) vs **OpenSandbox** (AAIF, self-host, Apache-2.0) vs bulut E2B/Daytona (Daytona Haz 2026'da kapalı kaynak/arşiv) | Çaba M · Kabul: karar tablosu dosyada: yerel kod işleri MXC; bulutta sıfırdan ortam gerekirse OpenSandbox; Daytona bağımlılığı yok |
| AA2 | P2 | SLSA/attestation genel (Q4) | **SLSA 1.1**, Sigstore policy controller, GitHub immutable releases + artifact attestations (provenance + SBOM) | Çaba M · Kabul: release workflow'unda attestasyon adımı + `gh attestation verify` kanıtı; zip'ler immutable release'e |
| AA3 | P2 | AIBOM (L9) biçimsiz | CycloneDX AI-BOM (model + veri + araç envanteri) | Çaba S · Kabul: CI'da `aibom.cdx.json` üretiliyor; model/prompt/skill sürümleri oradan |
| AA4 | P2 | A2A ne zaman gerekir tanımsız | A2A (Linux Foundation): Agent Card + imzalı mesaj | Çaba S · Kabul: kural yazıldı: yalnız dış ajanla konuşulursa; iç komutlar için MCP yeterli — şimdilik yok kararı ADR'de |
| AA5 | P2 | OpenEnv/Harbor simülasyon ortamı planda yok | AAIF OpenEnv + Harbor backend'leri (OpenSandbox dahil) | Çaba S · Kabul: yalnız izleme kaydı; eval sandbox'ı gerekirse Harbor/OpenSandbox maddesi açılır |

---

# 3. Birleşik öncelik planı (fazlar) — v3 revize



**Dağılım (v3):** 190 ham madde − 5 birleştirilen tekrar = **185 aktif kod** (P0 = 25 · P1 = 87 · P2 = 73). **Faz 0 kapısı 13 maddeye indirildi** (PM2 düzeltmesi); kalan P0'lar Faz 1 başına çekildi.

**Uygulama sırası bağımlılıkları (PM7):** Z1 tehdit modeli → V1 mimari + V2 matris → E1 DPAPI → D2 politika hard-deny → B2 SQLite → B7 outbox; P1 OTel → D4/Z5 eval; U1 MXC pilotu → L3 sandbox kararı; K2/U3 ODR spike → M1 MCP sarmalayıcı.

| Faz | Kodlar | Tema / hedef | Çıkışta kabul kriteri (özet) |
|---|---|---|---|
| **Faz 0 – Kurulum öncesi kapısı (13 madde, revize)** | **E1, E2, E3, E4, B1, B5, D2, L1, L7, V1, V2, W1, Z1** | Güvenlik kapısı: sırlar + ağ + kimlik + ajan mimarisi | Sırlar DPAPI'de (düz metin yok, rotate edildi); OpenCode `127.0.0.1` + Tailscale Serve (ADR-02); SSH anahtar-only, RDP kapalı; `policies` hard-deny; failover sınıflandırmalı + devre kesicili, eylem işi metin yedeğiyle "completed" olmaz (ADR-04); masaüstü kilidi + kill switch; CaMeL iki aşamalı akış (V1) + araç matrisi (V2) canlı; Console'a anahtar yok kuralı (W1); tehdit modeli dosyada (Z1). **Kalan eski P0'lar (A3, A4, J1, J2, K1, Q1, PM1, PM2, PM4, PM8, U1, U2) Faz 1'e çekildi** |
| **Faz 1 – İlk sürüm (87 aktif P1 + Faz 1'e çekilen P0'lar)** | Bölüm I/II P1 kodları (A1, A2, B2, B3, B4, B6, B7, B8, C1, C2, C3, D3, D4, E5, E6, F1, F2, F3, G1, G2, H1, K2, K3, L2, L3, L6, L10, M1, M2, M3, N1, N2, N3, O1, O2, O3, P1, Q2, Q3, Q4, R1, R2, S1, S3) + çekilen P0'lar (A3, A4, J1, J2, K1, Q1) + Bölüm III P1'leri (PM3, PM5, PM6, PM7, PM9, U3–U8, V3–V6, W2–W6, X1–X6, Y1–Y5, Z2–Z9) | Dayanıklılık + 2026 standardı temel | SQLite/WAL + migration; log rotasyon/kota (B3); OpenAPI; HMAC outbox; rol token'ları; OpenRouter retry+maliyet+etkileşimli yedek (C1–C3); researcher izolasyonu (D3); OTEL+eval (D4/P1/Z5); browse probu/pin/ölçek (F1–F3); tailnet doğrulama (G1); MXC pilot + ODR spike + Trusted Signing kararı (U1, U3, U4); Recall/ASR/PS7.6/DSC kararları (U5–U8); trust etiketi + kill switch tabanı + onay kartı + egress (V3–V6); MCP 2026-07-28 somut checklist + registry + tool pin (W2–W4); WebMCP/Gemini/DevTools kararları + TR matrisi + golden set (X1–X6); AI Act tarihleri + KVKK purge + OpenRouter gizliliği + Cloud API + maliyet baseline (Y1–Y5); ADR + Langfuse uzak backend + restic 3-2-1-1-0 + telefon/ofis-ağı maddeleri (Z2–Z9); Sandbox smoke + git/CI/Pester (A4, J1, J2); Node 26 pin (Q1) |
| **Faz 2 – Olgunlaştırma (73 aktif P2)** | Bölüm I/II P2 kodları (A5, A6, B9, B10, B11, C4, C5, D5, D6, E7, E8, F4, F5, F6, G4, G5, H3, H4, I3, I4, J3, J4, J5, K4, K5, K6, L4, L5, L8, L9, M4, M5, M6, N4, N5, N6, N7, N8, O4, O5, P3, P4, P5, Q6, Q7, R3, R4, R5, R6, S4, S5, S6, S7, T1, T2, T3, T4, T5) + Bölüm III P2'leri (PM10, U9, U10, V7, V8, W7, W8, X7, Z10, Z11, AA1–AA5). **Emekli kodlar:** C6→E1, H2→B3, I2→P2, G3→S2, Q5→A2 | Konfor + ölçek + uyum | Profil otomatik eşleme + tek `VERSION` (A5/A6); cron/tz + tam CLI (B9–B11); token/stream + ikincil sağlayıcı (C4/C5); hafıza (D5); `exa` birincil (D6); revoke (E7); pano geri yükleme + CDP ikinci yol + çoklu monitör (F4–F6); WOL/API + RustDesk doğrulama (G4/G5); kademeli açılış + dinamik heap (H3/H4); bakım modu + model ping (I3/I4); TS/lint/coverage + CHANGELOG/LICENSE + `STATE.md` (J3–J5); Windows native yüzeyler + NPU gerekçesi + post-update healthcheck (K4–K6, U9, U10); memory trust + A2A kararı + AIBOM (L4, L5, L9, AA3, AA4); MCP Apps + sessionID audit (M4–M6); auth yedeği + plugin/ACP + oturum değerleri + sürüm takibi (N4–N8, W7, W8); WebMCP saha testi + profil izolasyonu (O4, O5, X7); hash-chain audit + alertler (P3–P5); hash pin + NOTICE (Q6/Q7); passkey + envanter + relay + WOL (R3–R6); Apprise + DR + cihaz sertleştirme (S4–S7); telefon PWA (T1); git hijyeni + IR runbook (Z10, Z11, T5); sandbox platform kararı + SLSA/attestation + OpenEnv izleme (AA1, AA2, AA5) |

### Faz 0 ayrıntılı kontrol listesi (kurulumdan önce)

- [x] **E1** (C6 birleştirildi): DPAPI sır deposu + taşıma, roundtrip 9/9 — 21 Ara 2026 (Ajan A). Rotate kurulumda ayrıca.
- [x] **E2:** OpenCode `127.0.0.1` pinli (şema enum) + Serve notu (ADR-02) — 21 Ara 2026 (Ajan A).
- [x] **E3:** OpenSSH `PasswordAuthentication no` sertleştirme kodu yazıldı; hedef sshd doğrulaması kurulumda — 21 Ara 2026 (Ajan A).
- [x] **E4:** `access.rdp=false` profilde — 21 Ara 2026 (Ajan A).
- [x] **D2:** 26 `tool.use` hard-deny policy renderda, testli — 21 Ara 2026 (Ajan A).
- [x] **L1 + V1 + V2:** CaMeL iki aşamalı akış + araç matrisi şablonlarda; kilit B5te — 21 Ara 2026 (Ajan C+B).
- [x] **L7:** `POST /v1/admin/kill` eklendi (koordinatör); devre kesici B1de — 21 Ara 2026.
- [x] **B1:** Sınıflandırma + devre kesici + `blocked` semantiği (ADR-04), testli — 21 Ara 2026 (Ajan B).
- [x] **B5:** İptal (`DELETE`) + SSE + masaüstü kilidi, testli — 21 Ara 2026 (Ajan B).
- [x] **W1:** Console anahtar yasağı README Bolum 10da — 21 Ara 2026 (Ajan A).
- [x] **Z1:** Tehdit modeli `docs/THREAT-MODEL.md` — 21 Ara 2026 (koordinatör).

---

# 4. Genel kabul kriterleri (definition of done – tüm fazlar)

| Alan | Kriter |
|---|---|
| Sırlar | Depoda/kit'te/logda/oneDrive'da düz metin sır yok; tüm sırlar DPAPI + kısa ömürlü token; `backup` sırları şifreli taşır |
| Erişim | OpenCode + agentd yalnız loopback veya Tailscale kimlikli arayüz; firewall arayüz+IPv6 kapsamlı; SSH anahtar; RDP kapalı |
| Ajan güvenliği | Araç politikası + trifecta kilidi + action-bound onay + kill switch + hash-chain audit + `researcher` salt-okunur izolasyon |
| Dayanıklılık | SQLite + migration + log rotasyonu + kota + kaynak guard + otomatik yedek + restore tatbikatı + harici heartbeat |
| Protokol | MCP 2026-07-28 uyumlu sarmalayıcı (stateless, header routing, cacheable list, Tasks/MRTR), `tools.lock.json`, MCP gateway |
| Gözlemlenebilirlik | OTel GenAI semconv span/metrikleri (Development stabilitesi bilinciyle), `/metrics`, alert kuralları, OTLP ihracı |
| Tedarik zinciri | Node 26 LTS, pin + hash + SBOM + attestation + imzalı PS1/zip, `versions.lock.json`, CVE taraması |
| Test/CI | Linux + Windows CI yeşil, Pester, 15+ yeni testler, Sandbox smoke, eval senaryoları |
| Uyum | AI Act/KVKK veri haritası, otomatik asistan şeffaflığı, AIBOM, lisans/NOTICE |

---

# 5. 2026 standartları kaynakları (erişim: 21 Aralık 2026)

**Windows / Agentic OS**
- MCP on Windows overview (ODR, contained MCP, odr.exe): https://learn.microsoft.com/en-us/windows/ai/mcp/overview
- Securely containing MCP servers on Windows: https://learn.microsoft.com/en-us/windows/ai/mcp/servers/mcp-containment
- odr.exe (Windows on-device agent registry CLI): https://learn.microsoft.com/en-us/windows/ai/mcp/odr-tool
- Windows 11 Agent Workspace / Agentic OS haberciliği: windowsforum.com (Agentic OS, Agent Workspace, MCP proxy başlıkları), petri.com, neowin.net, daily.dev
- Baseline Security Mode: thurrott.com/windows/windows-11/332526
- Smart App Control için kod imzalama: learn.microsoft.com/windows/apps/develop/smart-app-control/code-signing-for-smart-app-control
- Azure Trusted Signing (eski Azure Code Signing): techcommunity.microsoft.com (Azure Code Signing / Trusted Signing)

**Ajan güvenliği / yönetişim**
- OWASP Top 10 for Agentic Applications 2026: https://genai.owasp.org/top-10-for-agentic-applications-2026/ (ASI01–ASI10)
- OWASP Agentic Top 10 özetleri: cycode.com/blog/owasp-top-10-agentic-applications · auth0.com/blog/owasp-top-10-agentic-applications-lessons · deepeval.com/docs/frameworks/owasp-top-10-for-agentic-applications
- Microsoft Agent Governance Toolkit / OWASP ASI 2026 referans mimarisi: microsoft.github.io/agent-governance-toolkit/compliance/owasp-agentic-top10-architecture/
- Entra Agent ID / Agent 365 (Ignite 2026): zunkireelabs.com, thelettertwo.com, complexdiscovery.com
- EU AI Act Madde 50 şeffaflık (2 Ağu 2026) + Digital Omnibus: askdona.com, whisperly.ai, prighter.com; Türk şirketleri: digitalbridge.com.tr

**MCP / protokoller / açık standartlar**
- MCP 2026-07-28 specification duyurusu: https://blog.modelcontextprotocol.io/posts/2026-07-28/
- MCP 2026-07-28 değişiklik özetleri: appwrite.io/blog/post/mcp-goes-stateless-in-the-2026-07-28-specification · composio.dev · newsletter.victordibia.com
- Agent Skills (AAIF): https://agentskills.io/home · https://aaif.io/ · Anthropic duyurusu: anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation (22 Eki 2026)
- AGENTS.md: https://agents.md/
- AAIF yeni projeler (Agent Skills, Open Responses, OpenEnv, OpenSandbox) + A2A/ACP: linuxfoundation.org (22 Eki 2026) · aaif.io

**Gözlemlenebilirlik**
- OpenTelemetry GenAI semantic conventions: https://github.com/open-telemetry/semantic-conventions-genai · dash0.com/knowledge/opentelemetry-genai-semantic-conventions-explained · openlit.io/glossary/opentelemetry-genai-semantic-conventions · greptime.com (2026-05-09)

**Tarayıcı / Chrome**
- Chrome I/O 2026 (WebMCP origin trial Chrome 149, Gemini in Chrome auto browse, DevTools for agents, Skills in Chrome): https://developer.chrome.com/blog/chrome-at-io26
- WebMCP dokümanı: https://developer.chrome.com/docs/ai/webmcp · chromestatus.com/feature/5117755740913664
- Chrome DevTools for agents / chrome-devtools-mcp (v1.17.0, 17 Ara 2026): https://github.com/ChromeDevTools/chrome-devtools-mcp
- Gemini in Chrome auto browse (Oca 2026): blog.google/products-and-platforms/products/chrome/gemini-3-auto-browse/
- WebMCP `document.modelContext` değişikliği (21 Tem 2026): topuzas.medium.com, tabsprompt.com

**OpenCode V2 / Console**
- Changelog v2.6.0 (17 Ara 2026), v2.5.1 (9 Ara 2026): https://opencode.ai/changelog · https://github.com/anomalyco/opencode/blob/dev/CHANGELOG.md
- Console changelog (Policies & budgets 10 Eki 2026; personal API keys 22 Eki; reservations 27 Eki; Go Teams 28 Eki; coding agents 9 Kas; signed identity token 14 Kas): https://opencode.ai/console/changelog
- CLI komutları (`machine`, `stats --cost`, `auth export/import`, `plugin`, `acp`, `upgrade`, `session export --sanitize`): https://opencode.ai/docs/cli/commands/
- OpenCode sağlayıcıları / OpenRouter / OTEL: https://opencode.ai/docs/providers/ · https://opencode.ai/docs/troubleshooting/

**Node.js / Windows paketleri / tedarik zinciri**
- Node.js 26 LTS "Lithium" ve Node 24 Maintenance (20 Eki 2026): nodejs.org changelog · nodejs.org docs (Permission Model, `node:sqlite`, type stripping)
- WinGet Configuration v3 / DSC v3: learn.microsoft.com/windows/package-manager/configuration/create-v3 · learn.microsoft.com/windows/package-manager/winget/dscv3
- GitHub artifact attestations (Sigstore, SBOM, SLSA): https://docs.github.com/en/actions/concepts/security/artifact-attestations · slsa.dev

**Ağ / WhatsApp / izleme-yedek**
- Tailscale özellikleri (Tailscale SSH, ACL, Serve, Tailnet Lock): tailscale.com/docs · tailscale.com/docs/features/tailscale-ssh
- WhatsApp 2026: Ocak 2026 Business API genel amaçlı AI bot yasağı + 1 Eki 2026 yanıt ücretlendirmesi: amud.es, sumgenius.ai, ppc.land
- 3-2-1 yedek + restore testi, harici dead-man's switch, Beszel+Tailscale, Uptime Kuma: blog.osintph.info, sentinel.rootstuff.io, bdrshield.com

**Bölüm III (2. dalga) ek kaynakları**
- MXC GA (7 Eki 2026) + Agent Workspace: blogs.windows.com/windowsdeveloper (7 Eki 2026) · learn.microsoft.com/en-us/windows/apps/develop/mxc · github.com/microsoft/mxc · github.blog (Copilot MXC sandbox)
- OpenCode Console ihlali (17 Eki 2026): labs.cloudsecurityalliance.org (araştırma notu, 20 Eki 2026) · getfailsafe.com · safeguard.sh
- MCP 2026-07-28 + Registry: blog.modelcontextprotocol.io/posts/2026-07-28/ · registry.modelcontextprotocol.io (sahiplik kanıtı, server.json)
- CaMeL computer-use: arxiv.org/abs/2601.09923 · css.csail.mit.edu/6.5660/2026 (CaMeL reading)
- EU AI Act Omnibus tarihleri: article50.io · usercentrics.com · progress.com (Madde 50: 2 Ağu 2026; geçiş bitişi 2 Ara 2026; Annex III Ara 2027)
- Node 26: nodejs.org/en/blog/vulnerability/july-2026-security-releases (CVE-2026-56847) · versionlog.com/nodejs/26 (26.12.1 21 Eki, Active LTS 28 Eki, 26.15.1 17 Ara)
- PowerShell 7.6 LTS + DSC 3.3: learn.microsoft.com/en-us/powershell/scripting/whats-new/what-s-new-in-powershell-76 · devblogs.microsoft.com/powershell/announcing-dsc-v3-3-0
- Chrome DevTools MCP v1.17.0 vs Playwright MCP 0.0.86: github.com/ChromeDevTools/chrome-devtools-mcp · shuttlebrowser.com/guides/chrome-devtools-mcp-vs-playwright-mcp
- Langfuse/OTel: mlflow.org/top-5-agent-observability-tools · dash0.com/comparisons/best-llm-observability-tools · langfuse.com/docs/opentelemetry
- OpenSandbox (AAIF): aaif.io/blog/opensandbox-s-breakout-year · blaxel.ai (Daytona arşiv notu)
- OpenRouter gizlilik/ZDR: openrouter.ai/docs/guides/privacy/provider-logging · openrouter.ai/docs/guides/features/zdr · openrouter.ai/docs/guides/features/input-output-logging
- WhatsApp fiyatlandırma: developers.facebook.com/docs/whatsapp/pricing · help.twilio.com (Eki 2026 bildirimi: 1 Eki 2026 utility ücretli; 13 Eki 2027 marketing sonu)
- Recall/Defender ASR: support.microsoft.com (Recall & snapshots) · learn.microsoft.com/en-us/defender-endpoint/controlled-folder-access-configure
- Eval: inspect.aisi.org.uk · evalshift.dev (Inspect/OpenEnv bahsi) · github.com/anhermon/awesome-agent-observability
- Gizli tarama: aidtoolstack.com/blog/secret-scanning-for-git-repositories (gitleaks + push protection)
- Yedek: revisit.tech/blog/backups-in-2026 (restic/Borg/Kopia) · servercrate.net (3-2-1-1-0)

---

## Ek – Kod dizini (özet)

| Alan | Kodlar | P0 | P1 | P2 |
|---|---|---|---|---|
| A Kurulum/yapılandırma | A1–A6 | A3, A4 | A1, A2 | A5, A6 |
| B Kontrol düzlemi/API | B1–B11 | B1, B5 | B2, B3, B4, B6, B7, B8 | B9, B10, B11 |
| C Yedek zekâ (OpenRouter) | C1–C5 (C6 emekli → E1) | — | C1, C2, C3 | C4, C5 |
| D Ajan/OpenCode | D1–D6 | D2 | D3, D4 (D1 tamamlandı) | D5, D6 |
| E Güvenlik/gizlilik | E1–E8 | E1, E2, E3, E4 | E5, E6 | E7, E8 |
| F Tarayıcı/masaüstü | F1–F6 | — | F1, F2, F3 | F4, F5, F6 |
| G Ağ/uzaktan erişim | G1, G2, G4, G5 (G3 emekli → S2) | — | G1, G2 | G4, G5 |
| H İnce istemci/kaynak | H1, H3, H4 (H2 emekli → B3) | — | H1 | H3, H4 |
| I Dayanıklılık/izleme/yedek | I1, I3, I4 (I2 emekli → P2) | — | I1 | I3, I4 |
| J Test/CI/doküman/sürüm | J1–J5 | J1, J2 | — | J3, J4, J5 |
| K Windows Agentic OS | K1–K6 | — (K1 Faz 1'e çekildi) | K1, K2, K3 | K4, K5, K6 |
| L Ajan güvenliği/yönetişim | L1–L10 | L1, L7 | L2, L3, L6, L10 | L4, L5, L8, L9 |
| M MCP 2026-07-28 | M1–M6 | — | M1, M2, M3 | M4, M5, M6 |
| N OpenCode V2 yetenekleri | N1–N8 | — | N1, N2, N3 | N4, N5, N6, N7, N8 |
| O Tarayıcı 2026 | O1–O5 | — | O1, O2, O3 | O4, O5 |
| P Gözlemlenebilirlik | P1–P5 | — | P1, P2 | P3, P4, P5 |
| Q Tedarik zinciri/sürüm | Q1–Q4, Q6, Q7 (Q5 emekli → A2) | — (Q1 Faz 1'e çekildi) | Q1, Q2, Q3, Q4 | Q6, Q7 |
| R Kimlik/ağ/cihaz | R1–R6 | — | R1, R2 | R3, R4, R5, R6 |
| S İşletim/yedek/süreklilik | S1–S7 | — | S1, S2, S3 | S4, S5, S6, S7 |
| T Ürün/UX/veri/topluluk | T1–T5 | — | — | T1, T2, T3, T4, T5 |
| III (PM, U–AA) — v3'te eklendi | 64 ham / 64 aktif | 10 | 39 | 15 |
| **Toplam (v3 aktif)** | **185** | **25** | **87** | **73** |
| Emekli (birleştirildi, aktif değil) | C6→E1, H2→B3, I2→P2, G3→S2, Q5→A2 (5 kod) | — | — | — |

---

*Bu belge yalnızca planı kaydetmek için oluşturuldu (21 Aralık 2026); Bölüm III + ADR/birleştirme düzeltmeleriyle Plan v3 (21 Aralık 2026 revize) hâline getirildi. **Tur 1–6 uygulama tamamlandı (21 Ara 2026, 4+1 ajan yapısı):** tamamlanan kodlar Uygulama Kaydı tablosunda; kalan yalnız kullanıcı adımları — iki PC'de `BASLAT.cmd` kurulumu, OpenRouter anahtarı rotate, git remote+push, hedef makinelerde canlı kabul koşuları (sshd/MXC/restic/GUI golden). Önceki `README.md`, `MIMARI.md`, `RATTLE-ARASTIRMA.md`, `RATTLE-KARSILASTIRMA.md` ve `KONTROL-LISTESI.md` bu revizyonda değiştirilmedi.*



