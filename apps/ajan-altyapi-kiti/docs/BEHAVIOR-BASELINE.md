# Davranış Tabanı ve Tavanlar (V4 / L7 – ASI10)

Bu belge, ajanın "normal" davranışının sayısal tabanını ve aşımda yapılacakları tanımlar. İlgili tehditler: `docs/THREAT-MODEL.md` T10 (başına buyruk ajan / uzun oturum sapması) ve T14 (döngü/token şişmesiyle kota bitirme). Bu belge **tavanları ve ölçüm yöntemini** verir; sayaçları işleyen ve aşımda işi otomatik durduran kod `src/` tarafındadır (başka turun kapsamı) — bu belgede "bugün uygulanıyor" ve "ölçüm boşluğu" ayrımı açıkça yazılmıştır, varsayılan gibi sunulan hiçbir sayı yoktur.

İlke (mevcut belgelerle aynı): `docs/CONSOLE-POLICY.md` §2'deki gibi sayılar **kalibrasyon öncesi başlangıç önerisidir**; her sayının dayanağı/formülü tabloda gösterilir ve `docs/EVALS.md` §6'daki kural geçerlidir ("sayı uydurulmaz": baseline ölçülür, hedef sonra işlenir). %50/%80/%100 alarm kademeleri `docs/CONSOLE-POLICY.md` §4 ve W6'daki %80 precedanından alınır.

## 1. Zaten kodda zorunlu olan tavanlar (dayanaklar)

| Tavan | Değer (varsayılan) | Kaynak |
|---|---|---|
| İş başına süre | 600 sn (`jobTimeoutMs`); şema tavanı 3600 sn | `profiles/_defaults.json` → `controlPlane.jobTimeoutMs`; `src/lib/server.mjs` iş oluşturmada `timeoutMs` 1000..3600000 doğrulaması; `src/agentd.mjs` koşuda `job.timeoutMs \|\| cp.jobTimeoutMs \|\| 600000` |
| İş başına deneme | En fazla 2 (`maxAttempts = retries + 1`, `retries` varsayılan 1) | `profiles/_defaults.json`; `src/lib/jobs.mjs` (`maxAttempts`) |
| Eşzamanlı iş | 1 (seri kuyruk) | `profiles/_defaults.json` → `concurrency`, `resources.maxParallelHeavyJobs` |
| HTTP hız sınırı | Burst 120, sürekli 2/sn | `profiles/_defaults.json` → `rateLimitBurst/rateLimitPerSec`; `src/lib/rate-limit.mjs` (TokenBucket) |
| Yedek yol token tavanı | Çağrı başına en fazla 16384 (varsayılan `maxTokens` 8192) | `src/agentd.mjs` yedek koşucuda `Math.min(maxTokens \|\| 8192, 16384)` |
| `/v1/ask` token aralığı | 16..32000 | `src/lib/server.mjs` ve `src/lib/openapi.mjs` |
| Ardışık sağlayıcı hatası | 3 ardışık hata → devre kesici 60 sn | `src/lib/jobs.mjs` (`circuitThreshold=3`, `circuitCooldownMs=60000`; test: `src/test/core.test.mjs` "devre kesici 3 ardışık…") |
| İş kaydı saklama | Son 500 iş | `src/lib/jobs.mjs` (`jobOrder` 500 ile sınırlı) |
| İş sonucu boyutu | 4000 karaktere kırpılır | `src/agentd.mjs` (`result.slice(0, 4000)`) |

## 2. Davranış tabanı tavanları (başlangıç önerisi)

Tablo kalibrasyon öncesi başlangıç değerlerini verir; "Dayanak/formül" sütunu her sayının nereden geldiğini söyler. Ölçüm altyapısı eklenince aynı ölçütler korunur, sayılar 2 haftalık baseline ile güncellenir (§5).

| Ölçüt | WARN | HARD (dur) | Dayanak / formül | Bugün uygulanıyor mu? |
|---|---|---|---|---|
| İş başına süre | Sürenin %80'i (varsayılan 480 sn) | Sürenin %100'ü (600 sn; en çok 3600 sn) | §1 `jobTimeoutMs`; %80 alarmı CONSOLE-POLICY §4 / W6 precedanı | HARD zaten zorunlu (koşucu timeout'u); WARN ölçümü log `ms` alanından (§3) |
| İş başına deneme | — | 2 | §1 `retries+1` | Zorunlu |
| Ardışık aynı araç + aynı argüman | 3 | 6 | WARN = mevcut devre kesici eşiği `circuitThreshold` (3 ardışık olay precedanı); HARD = 3 × `maxAttempts` (2) | Hayır — araç çağrısı logu yok (§3 boşluk); sayaç src turunda |
| İş başına toplam araç çağrısı | 20 | 40 | Golden görevler (`docs/GOLDEN-TASKS.md` G01–G15) görev metinlerinden sayıldığında zorunlu çağrı kabaca 2–8/iş aralığındadır (en uzunları G10 kurulum ve G12 çok alanlı form); WARN ≈ üst sınır ×2,5, HARD ≈ ×5 pay | Hayır — ölçüm boşluğu (§3) |
| İş başına adım (model turu) | 25 | 50 | Araç HARD'ı (40) + araçsız tur payı; adım sayısı araç çağrısından küçük olamaz, tavan ona göre yukarıda | Hayır — ölçüm boşluğu (§3) |
| Token / iş (yedek yol) | 13107 | 16384 | HARD = §1'deki mevcut çağrı cap'i (16384 = varsayılan 8192 ×2); WARN = %80'i | HARD zorunlu (cap); WARN yalnızca raporlama |
| Token / iş (birincil yol) | — | Öneri: 16384 | Birincil koşucunun token kullanımı agentd meta'sına dönmüyor; ölçüm eklenince yedek yoldaki 16384 tavanı aynen önerilir (ayrı sayı uydurulmaz) | Hayır — ölçüm boşluğu (§3) |
| Saatlik iş başlangıcı | 60 | 120 | HARD = `rateLimitBurst` (120): tek burstte kuyruğa girebilecek azami iş sayısı bugün budur; saatte 120 başlangıç, kuyruğun hiç boşalmadığı anlamına gelir. WARN = bunun %50'si (CONSOLE-POLICY §4 bilgi alarmı kademesi) | Hayır — başlangıç sayımı logdan yapılır (§3), otomatik fren yok |
| Saatlik toplam koşu süresi | 2880 sn | 3600 sn kesintisiz | Seri kuyrukta (`concurrency=1`) bir saatte en fazla 3600 sn iş koşabilir (fiziki üst sınır); WARN = %80'i, HARD = %100'ü | Hayır — raporlama (§3) |
| Kanıt kaybı sınırı | — | 500 başlangıç/saat | State son 500 işi tutar (§1); saatte 500 başlangıç aşılırsa eski iş kayıtları gün içinde üzerine yazılır, adli iz kaybolur | Saklama zorunlu; alarm yok |

Notlar:

- "Ardışık aynı araç" ölçütü aynı **argümanla** sayılır. Aynı aracın farklı argümanlarla ardışık çağrısı (örn. formda alan alan yazma, G12) meşru olabilir; aynı argümanın tekrarı döngü belirtisidir.
- Saatlik başlangıç sayarken aynı işin denemeleri (retry) tek başlangıç sayılır; aksi hâlde 2 denemeli bir iş iki iş gibi görünür (§3).

## 3. Ölçüm yöntemi (agentd loglarından)

### Kaynaklar

- `%LOCALAPPDATA%\AjanInfra\logs\agentd.jsonl` — JSONL, her satır `{ts, level, msg, ...meta}` (`src/lib/logger.mjs`). Boyut rotasyonu varsayılanı 5 MB × 3 yedek (`.1/.2/.3`) — yani geriye dönük pencere yaklaşık 20 MB ile sınırlıdır; 2 haftalık baseline için loglar günlük arşive alınmalıdır (B3 rotasyon işiyle birlikte), yoksa ölçüm penceresi dolmadan eski satırlar düşer.
- `state/state.json` — iş kayıtları (son 500); başlangıç/bitiş zamanları, deneme sayısı, durum.
- `GET /metrics` (Prometheus) — `ajan_jobs_total`, `ajan_jobs_by_status` vb. sayaçlar (`src/lib/server.mjs`); anlık durum için, geçmiş saatlik dağılım için log tercih edilir.

### Bugün sayılabilenler

| Ölçüt | Log satırı / alan |
|---|---|
| İş başlangıcı (saatlik sayım) | `job tamamlandi` / `job hata` satırındaki `id` + `ts`; deneme tekrarını ele: iş başına ilk satır (veya `attempt=1`) |
| İş süresi | `job tamamlandi` meta: `ms` (`src/lib/jobs.mjs`) |
| Deneme sayısı | `job hata` meta: `attempt`; iş kaydında `attempts/maxAttempts` |
| Ardışık sağlayıcı hatası | "devre kesici acildi" warn satırı meta: `consecutive`, `errorCode` |
| Yedek oranı | "job yedek modelle tamamlandi" satırları / tamamlanan işler |
| Kill switch kullanımı | "kill switch tetiklendi" warn satırı meta: `scope`, `cancelled`, `stopRequested` |

Örnek saatlik başlangıç sayımı (PowerShell):

```powershell
$log = Join-Path $env:LOCALAPPDATA 'AjanInfra\logs\agentd.jsonl'
$rows = Get-Content -LiteralPath $log -Encoding UTF8 | ForEach-Object {
    try { $_ | ConvertFrom-Json } catch {}
} | Where-Object { $_.msg -in 'job tamamlandi', 'job hata' }
$first = $rows | Group-Object id | ForEach-Object { $_.Group | Sort-Object ts | Select-Object -First 1 }
$first | Group-Object { ([datetime]$_.ts).ToString('yyyy-MM-ddTHH') } |
    Sort-Object Name | Select-Object Name, Count
```

### Ölçüm boşlukları (src turuna iş)

Birincil yolda (`opencode run`) **adım sayısı, araç çağrısı sayısı ve token kullanımı agentd loguna/meta'sına yazılmıyor**: koşucu yalnız metin çıktıyı alıyor. Bu yüzden §2'deki adım/araç/token (birincil) tavanları bugün otomatik uygulanamaz; yalnız yukarıdaki vekil ölçütler (süre, deneme, saatlik başlangıç) bugün sayılabilir. Eklenmesi gerekenler (öneri, bu belge bunları kodlamaz):

- İş özet satırına (`job tamamlandi`) `steps`, `toolCalls`, `tokens` alanları — kaynak: oturum/istatistik çıktısı (`opencode stats --cost --json` yönü N3/W6'da zaten tanımlı). Araç başına ayrı log satırı **önerilmez** (log şişer); iş başına tek özet satırı yeterlidir.
- Ardışık aynı araç sayacı için iş özetinde yalnız azami seri uzunluğu (`maxConsecutiveSameTool`) ve o aracın adı.
- Sayaç aşımında işin `blocked` durumuna alınması + `errorCode: behavior_limit` benzeri kod; metin yedeğiyle "tamamlandı" gösterilmemesi (ADR-04 ilkesiyle aynı).

## 4. Aşımda yapılacaklar

### WARN aşımı

İş sürer. Bildirim gider (webhook kanalı varsa `job.failed`/`admin.kill` olayları mevcut dağıtımla iletilir), olay iş kaydına/loga işlenir ve haftalık gözden geçirmede (§5) biriken WARN'lar incelenir. Tek başına WARN işi durdurmaz.

### HARD aşımı — adım adım

1. **Durdurma çağrısı:** Yönetici token'ıyla `POST /v1/admin/kill {"scope":"all"}` (yalnız bekleyenler için `{"scope":"queue"}`). Yanıt `{cancelled, stopRequested}` döner; olay loga (`kill switch tetiklendi`) ve webhook'a yazılır.
2. **Koşan işin gerçek iptali (V4 — uygulandı ve testli):** Kuyruktaki işler anında `cancelled` olur; koşan `opencode run` veya OpenRouter yedek isteği `AbortController` sinyali ile kesilir ve Windows'ta `taskkill /PID <pid> /T /F` ile tüm alt süreç ağacı sonlandırılır (`src/agentd.mjs` + `src/lib/jobs.mjs`, <5 sn kabul testi `server-b5.test.mjs` içinde geçer). Yine de süreç beklenmedik biçimde asılı kalırsa yedek adım olarak kontrol düzlemi servisi yeniden başlatılabilir.
3. **Doğruluğu kanıtla:** Terminal olmayan iş kalmadığını doğrula (iş listesi / `GET /v1/jobs/:id/events` akışı). Kalan iş varsa 1. adımı tekrarla.
4. **Kayıt bırak:** Hangi tavanın, hangi işte, hangi zaman aralığında aşıldığını sır içermeden artefaka yaz (iş id, ajan, süre/adım sayısı, `cancelled/stopRequested` özeti). Log satırları kanıt olarak saklanır; rotasyon penceresi (§3) dolmadan arşive alınır.
5. **Kök nedeni görmeden yeniden açma:** Döngü (ardışık aynı araç) ise görevi golden koşuda final-state ile tekrarla; saatlik aşım ise enqueue kaynağını logdaki `source`/HTTP satırlarından bul. Tavan bilinçli değiştirilecekse §5 kuralıyla tarih + gerekçe yazılır; sessiz yükseltme yapılmaz.
6. **Saatlik HARD aşımında:** Önce kuyruğu durdur (`scope:"queue"`), sonra 3–5 adımlarını uygula. HTTP tarafındaki TokenBucket (burst 120, 2/sn) isteği zaten sınırlar ama kuyruğa girmiş işleri durdurmaz; ikisi farklı katmandır.

## 5. Kalibrasyon ve sahiplik

- İlk 2 hafta bu tavanlar **yalnız raporlanır** (WARN/HARD iş durdurmaz); süre hesabı §3'teki sayımla yapılır. Bu, Y5 ("2 hafta baseline raporu") ve `docs/decisions/CONSOLE-POLICY.md` §2'deki gözden geçirme kuralıyla aynıdır.
- 2. hafta sonunda her ölçüt için gözlenen dağılım çıkarılır; WARN/HARD, gözlenen baskın değerin üzerinde, §2'deki mevcut sabitlere dayalı formüller korunarak güncellenir (örn. ardışık aynı araç eşiği devre kesici sabitinden türemeye devam eder). Değişiklik bu belgeye tarih + gerekçe ile işlenir; `docs/EVALS.md` §4 ilkesindeki gibi baseline sessizce güncellenmez.
- Sahibi: insan operatör. Gözden geçirme aralığı: ilk kalibrasyonda 2 hafta, sonra aylık maliyet/istatistik gözden geçirmesiyle birlikte (W6 raporu).
- İzleme metrikleri (`/metrics` genişletme, P2) ve işlem başına token maliyeti (C2/Y5) bu tavanların ölçüm kaynağı olacak işlerdir; tamamlandıkça §3 güncellenir.

## 6. Kabul durumu (bu belgeyle sınırlı)

| V4 kabul maddesi (`docs/archive/EKSIKLER-2026.md`) | Durum |
|---|---|
| Davranış tabanı tanımlı | Bu belge (§1–§2, dayanaklı sayılar) |
| Ölçüm yöntemi | §3 (bugün sayılabilenler + boşluklar açıkça yazılı) |
| Aşımda otomatik dur + bildirim | V4 gerçek kill (`AbortSignal` + `taskkill /T /F`, <5 sn), `POST /v1/admin/kill` (`scope: queue\|all`) ve **`plugins/ajan-guardian/`** canlı adım/döngü tavanı (`maxConsecutiveSameTool`, `maxSessionToolCalls`) uygulandı ve testli |
