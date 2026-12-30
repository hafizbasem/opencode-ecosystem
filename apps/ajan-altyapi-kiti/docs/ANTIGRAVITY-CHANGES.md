# Antigravity İyileştirme ve Sertleştirme Raporu

> **Tarih:** 21 Aralık 2026  
> **Kapsam:** Ajan Altyapı Kiti v2.0.0 — Node kontrol düzlemi (`src/`), PowerShell kurulum/çalışma zamanı (`runtime/`, `scripts/`), profil şeması (`profiles/`), mobil panel (`docs/telefon-panel.html`), testler ve CI kapıları.  
> **Korunan sert kurallar:** `work`/`personal` profilleri çalışır (`ajanctl render` hatasız) · ince istemci ilkesi (sıfır harici bağımlılık, yerel model yok, düşük bellek) · sırlar asla düz metin dosyaya yazılmaz (Windows DPAPI + dar ACL) · tüm `.ps1` dosyaları PowerShell 5.1 uyumlu ve saf ASCII · birincil model pini (`opencode-go/muse-ember-1.1#max` / `meta/muse-ember-1.1`) değiştirilmedi.

---

## Doğrulama Özeti (Önce / Sonra)

| Kontrol | Önce (Baz Çizgisi) | Sonra |
|---|---|---|
| `node --test` (`src/`) | 90 / 90 PASS (1331 ms) | **100 / 100 PASS** (+10 yeni güvenlik/eşzamanlılık/sözleşme testi; SSE testi 795 ms → 31 ms) |
| `Invoke-Pester` (`tests/pester`) | 8 / 8 PASS | **11 / 11 PASS** (+ASCII-only, +runtime script varlığı, +gerçek Windows DPAPI döngüsü) |
| `node src/bin/lint.mjs` | 35 `.mjs` parse | **42 `.mjs` + 26 `.ps1` (ASCII) + 7 `.json` + `VERSION` paritesi** |
| `ajanctl render` (`work` + `personal`) | OK | **OK** (her iki profil yeniden render edildi) |
| `ajanctl doctor` | OK | **OK** (`VERSION` paritesi ve zorunlu `runtime/*.ps1` kontrolü dahil) |
| `src/package.json` bağımlılıkları | `0` | **`0`** (sıfır harici bağımlılık korundu) |

---

## Değişiklik Kataloğu (Ne Buldum · Ne Yaptım · Neden · Riski Ne)

### A. Kritik Güvenlik ve Gizlilik Bulguları

#### 1. `POST /v1/artifacts {path}` üzerinden `secrets/` ve `audit/` okuma açığı (T11 / D2)
- **Ne buldum:** `src/agentd.mjs` (eski satır 267) `artifactRoots` listesine ham ajan kökünü (`root`, yani `%LOCALAPPDATA%\AjanInfra`) ekliyordu. `secrets/` (`control-token.txt`, `agent-token.txt`, `opencode-password.txt`, `openrouter-key.txt`) ve `audit/audit.jsonl` doğrudan `root` altında olduğu için `POST /v1/artifacts { path: "...\\secrets\\control-token.txt" }` isteği 201 dönüp sırrı artefakta kopyalıyor, bilgi indeksine ekliyor ve salt-okunur (`read`) token'la okunabilir hâle getiriyordu. Ayrıca dosya boyutu okunmadan önce kontrol edilmiyordu (160 MB heap'li ince istemcide büyük dosya OOM riski).
- **Ne yaptım:**
  - `src/agentd.mjs`: `artifactRoots` yalnızca `[path.join(root, 'artifacts'), settings.paths.reportDir, skillsDir]` olarak daraltıldı (ham `root` çıkarıldı).
  - `src/lib/server.mjs`: Savunma derinliği olarak `isSensitiveArtifactPath()` eklendi; hem çözümlenmiş yol hem `realpath` üzerinde `secrets`, `.ssh`, `audit` klasör segmentleri ve `.env*`, `control-token*`, `agent-token*`, `opencode-password*`, `openrouter-key*`, `*.pem/pfx/p12/key` dosyaları allowlist içinde olsalar bile **403 `forbidden_path`** ile reddedilir.
  - `src/lib/server.mjs`: `fsp.readFile` öncesinde `fsp.stat` ile klasör kontrolü ve **1 MB** (`MAX_ARTIFACT_FILE_BYTES`) tavanı eklendi (aşarsa **413 `payload_too_large`**).
- **Neden:** Admin→read yetki yükseltmesi/sır sızmasını ve ince istemci bellek taşmasını kalıcı olarak engellemek.
- **Riski ne:** Meşru bir dosya adı `.key` ile bitiyorsa veya `secrets` adlı klasördeyse `{path}` ile artefakta alınamaz; istenirse içerik doğrudan `{title, content}` ile gönderilebilir.

#### 2. Bozuk DPAPI↔Node birlikte çalışabilirliği ve `ajanctl token rotate` düz metin yazımı (E1)
- **Ne buldum:** Üç parçalı kritik kırık vardı:
  1. `scripts/07-controlplane.ps1`, `control-token.txt` ve `openrouter-key.txt` dosyalarını Windows DPAPI ile şifreliyordu; ancak `ajanctl status`, `ajanctl ask`, `ajanctl acceptance`, `ajanctl mcp-serve`, `scripts/eval-replay.mjs` ve doğrudan başlatılan `agentd.mjs` bu dosyaları ham `fs.readFile` ile okuyup `01000000...` DPAPI şifreli hex metnini `Authorization: Bearer` başlığına koyuyordu (üretimde tüm CLI komutları 401 verirdi).
  2. `ajanctl token rotate`, yeni ürettiği 48 karakterlik token'ı **düz metin** olarak `secrets/` klasörüne yazıyordu (E1 kuralı ihlali).
  3. `runtime/Start-ControlPlane.ps1`, `secrets\agent-token.txt` dosyasını hiç çözüp ortama aktarmıyordu; dolayısıyla DPAPI'li `agent-token.txt` çalışmıyor, ortamdan geçilse bile `mtime` tabanlı L2 token süresi (`AJAN_AGENT_TOKEN_TTL_HOURS`) devre dışı kalıyordu.
- **Ne yaptım:**
  - Yeni modül **`src/lib/secrets.mjs`**: `isDpapiBlob()`, `readSecretFile()`, `writeSecretFile()`. Windows'ta şifreleme/çözme `powershell.exe` alt sürecinin **stdin/stdout borusu** üzerinden yapılır (sır asla komut satırı argümanına/`argv` veya süreç listesine girmez) ve yazılan dosyaya `scripts/secret-store.ps1` ile aynı dar NTFS ACL (yalnız mevcut kullanıcı + `SYSTEM`, miras kapalı) uygulanır. POSIX'te `0600` kipiyle atomik yazılır. Eski düz metin dosyalar/test fixture'ları geriye uyumlu okunur.
  - `src/bin/ajanctl.mjs`, `src/bin/acceptance.mjs`, `src/lib/mcp-server.mjs`, `scripts/eval-replay.mjs`, `src/agentd.mjs`: Tüm sır okumaları `readSecretFile`, `ajanctl token rotate` ise `writeSecretFile` kullanacak şekilde güncellendi.
  - `runtime/Start-ControlPlane.ps1` + `scripts/07-controlplane.ps1` + `src/agentd.mjs`: `secrets\agent-token.txt` DPAPI ile çözülüp `AJAN_AGENT_TOKEN` + `AJAN_AGENT_TOKEN_FILE` olarak aktarılır; böylece L2 `mtime + TTL` süresi DPAPI ile tam çalışır.
- **Neden:** E1 kuralını gerçek anlamda uçtan uca çalışan hâle getirmek; CLI/MCP/eval araçlarının DPAPI'li üretim kurulumunda 401 almamasını sağlamak.
- **Riski ne:** Windows'ta `readSecretFile`/`writeSecretFile` DPAPI blob'u gördüğünde ~200–400 ms tek seferlik `powershell.exe` başlatma maliyeti vardır (uzun ömürlü `agentd` zaten başlangıçta bir kez veya `Start-ControlPlane.ps1` üzerinden okur).

#### 3. `opencode.cmd` npm shim üzerinden Windows `cmd.exe` komut enjeksiyonu ve `agent` parametresi enjeksiyonu
- **Ne buldum:** `src/agentd.mjs` içinde `cli` yolu `.cmd`/`.bat` ise `execFile` için `opts.shell = true` açılıyor ve kullanıcı/webhook kaynaklı `job.prompt` ile doğrulanmamış `job.agent` kaçışsız `cmd.exe`'ye veriliyordu. Prompt içindeki `&`, `|`, `%OPENROUTER_API_KEY%`, `>` gibi karakterler yükseltilmiş (`Admin`) süreçte komut enjeksiyonuna veya bozulmaya yol açabiliyordu.
- **Ne yaptım:**
  - `src/agentd.mjs`: `resolveNpmCmdShim()` eklendi — npm `.cmd` shim'i içindeki gerçek `.js/.mjs/.cjs` hedefini çözüp `process.execPath` (`node.exe`) ile `shell: false` çalıştırır (`cmd.exe` tamamen devreden çıkar). npm dışı `.cmd/.bat` kalırsa `escapeCmdArg` ile kaçışlanır.
  - `src/lib/jobs.mjs` + `src/lib/server.mjs`: `isValidAgentName()` ile `agent` alanı `^[a-z0-9][a-z0-9_-]{0,63}$` desenine kilitlendi (`--server=...` gibi bayrak enjeksiyonu 400 ile reddedilir).
  - `src/agentd.mjs`: V4 iptal/zaman aşımında Windows'ta `taskkill /PID <pid> /T /F` ile tüm çocuk süreç ağacı da sonlandırılır (yetim süreç bırakmaz).
- **Neden:** Yükseltilmiş çalışan kontrol düzleminde RCE/komut enjeksiyonu riskini sıfırlamak ve V4 `<5 sn` iptal garantisini gerçek süreç ağacında sağlamak.
- **Riski ne:** Alışılmadık biçimli özel bir `.cmd` wrapper'ı varsa `resolveNpmCmdShim` onu tanımayıp kaçışlı `shell: true` yedeğine düşer.

#### 4. Log, Audit ve Webhook geçmişinde sır maskeleme eksikliği (E6 / T11)
- **Ne buldum:** `THREAT-MODEL.md` içinde T11 karşılığı olarak listelenen E6 maskelemesi kodda yoktu. Hata mesajlarındaki `Bearer ...`, `sk-or-v1-...`, DPAPI blob'ları veya Telegram bot token'lı / `?token=...` sorgulu webhook URL'leri düz metin olarak `logs/agentd.jsonl`, `audit/audit.jsonl`, `state/state.json` ve read-token'la okunabilen `/v1/status` yanıtına sızabiliyordu.
- **Ne yaptım:**
  - Yeni modül **`src/lib/redact.mjs`**: `redactString`, `redactUrl`, `redactValue` (döngüsel referans güvenli). Operasyonel hata metinlerini (`ECONNREFUSED`, `401 unauthorized` vb.) bozmadan sır desenlerini `[REDACTED]` ile maskeler.
  - `src/lib/logger.mjs`, `src/lib/audit.mjs`, `src/lib/jobs.mjs`, `src/lib/webhooks.mjs`, `src/agentd.mjs` içine entegre edildi. Webhook teslimi gerçek URL'ye giderken `history`, `state.deliveries` ve loglar yalnızca maskelenmiş URL saklar.
- **Neden:** Sırların kalıcı loglara, değiştirilemez audit zincirine ve `/v1/status` çıktısına sızmasını engellemek.
- **Riski ne:** Çok özel bir hata metninde `Bearer <8+ karakter>` veya `sk-<16+ karakter>` gibi bir alt dizi geçerse `[REDACTED]` olur (istenen güvenlik davranışı).

#### 5. Prototype pollution koruması (`schema.mjs`, `config.mjs`, `server.mjs`)
- **Ne buldum:** `setPath`, `deepMerge` ve `fillTemplate`, `__proto__`/`constructor`/`prototype` anahtarlarını engellemiyor ve `in` operatörüyle prototip zincirine bakıyordu.
- **Ne yaptım:** `isSafeKey()` + `Object.hasOwn()` tüm yol/birleştirme/şablon doldurma noktalarına uygulandı.
- **Neden:** `--set` veya webhook JSON gövdeleriyle nesne prototipinin kirletilmesini önlemek.
- **Riski ne:** Yok (meşru hiçbir yapılandırma anahtarı `__proto__`/`constructor`/`prototype` değildir).

---

### B. Kritik Windows / PowerShell Çalışma Zamanı Hataları

#### 6. Eksik `runtime/Start-OpenCodeElevated.ps1` oluşturuldu
- **Ne buldum:** `scripts/02-opencode.ps1` (satır 100), `<taskPrefix>-OpenCode` yükseltilmiş açılış görevini `%LOCALAPPDATA%\<agentRootName>\runtime\Start-OpenCodeElevated.ps1` dosyasına bağlıyordu ve `README.md` de bu dosyayı belgeliyordu — ancak dosya depoda **hiç yoktu**. Her açılışta zamanlanmış görev dosya bulunamadığı için başarısız oluyordu.
- **Ne yaptım:** PS 5.1 uyumlu, saf ASCII **`runtime/Start-OpenCodeElevated.ps1`** yazıldı (PATH yenileme, `opencode-path.txt` + standart yol çözümleme, `secret-store.ps1` ile DPAPI çözme, `service start` + `/api/info` sağlık kontrolü + `service restart` yedeği, 2 MB log rotasyonu). `doctorKit()` ve Pester testleri artık bu dosyanın varlığını doğrular.
- **Neden:** Yeniden başlatma sonrası OpenCode servisinin yükseltilmiş yetkiyle gerçekten ayağa kalkması için.
- **Riski ne:** Düşük; mevcut `agent-watchdog.ps1` ile aynı `opencode service start` / `/api/info` arayüzünü kullanır.

#### 7. `scripts/05-system.ps1` `powercfg` tek-argüman hatası düzeltildi
- **Ne buldum:** `foreach ($c in @('standby-timeout-ac 0', ...)) { & powercfg /change $c }` ifadesi PowerShell'de `"standby-timeout-ac 0"` metnini tek bir tırnaklı argüman olarak `powercfg.exe`'ye geçirdiğinden Windows'ta her zaman `Invalid Parameters` ile başarısız oluyordu; AC güçte uyku/hibernate hiç kapanmıyordu.
- **Ne yaptım:** Ayar adı ve `0` değeri ayrı argümanlar olarak geçirildi (`& powercfg /change $setting 0`).
- **Neden:** Uzaktan yönetilen PC'nin uyku moduna girip erişilemez kalmasını gerçekten engellemek.
- **Riski ne:** Yok.

#### 8. 3 PowerShell dosyasında PS 5.1 ASCII-only ihlali giderildi + otomatik CI/Pester kapısı eklendi
- **Ne buldum:** `scripts/backup-restic.ps1` (satır 29), `scripts/restore-drill.ps1` (satır 26) ve `scripts/versions-lock.ps1` (satır 1–2) dosyalarında UTF-8 BOM'suz Türkçe non-ASCII karakterler (`ı`, `İ`, `ş`, `ü`) vardı. Windows PowerShell 5.1'de BOM'suz UTF-8 dosyalar sistem yerel kod sayfasıyla okunduğu için kırılma/bozuk çıktı riski doğuruyordu.
- **Ne yaptım:** 3 dosya saf ASCII'ye temizlendi; `src/bin/lint.mjs` ve `tests/pester/Kit.Tests.ps1` tüm `.ps1` dosyaları için bayt düzeyinde (`>127`) otomatik ASCII kapısı eklendi.
- **Neden:** PS 5.1 ASCII-only sert kuralını geriye dönüşsüz güvenceye almak.
- **Riski ne:** Yok.

#### 9. `agent-watchdog.ps1` & `07-controlplane.ps1` PID yeniden kullanım koruması, log rotasyonu ve `kit-root.txt`
- **Ne buldum:**
  - `agent-watchdog.ps1` ve `07-controlplane.ps1`, `state\agentd.pid` içindeki PID'i doğrulamadan `Stop-Process -Force` yapıyordu (yeniden başlatma sonrası aynı PID başka bir sisteme/uygulamaya atanmışsa yanlış süreci öldürme riski).
  - `Start-ControlPlane.ps1`, `agentd`'nin `console.log` çıktısını `controlplane-start.log` dosyasına rotasyonsuz sonsuza kadar ekliyordu (`agentd.jsonl` zaten 5 MB dönerek log tuttuğu için her HTTP isteği iki kez yazılıp diski şişiriyordu).
  - `agent-watchdog.ps1` U10 post-update doğrulaması için yalnızca `$env:AJAN_KIT_ROOT` değişkenine bakıyordu (zamanlanmış görev ortamında genelde tanımsız).
  - `scripts/03-tools.ps1`, `render.mjs`'deki `windows-mcp@0.9.1` pini yerine pinsiz `windows-mcp` ön-indiriyordu.
- **Ne yaptım:**
  - `Stop-Process` öncesi `Win32_Process` ile sürecin `node` olduğu ve komut satırında `agentd.mjs` geçtiği doğrulanır.
  - `Start-ControlPlane.ps1` başlangıçta >2 MB logu `.1` olarak döndürür ve `$env:AJAN_LOG_CONSOLE = '0'` ayarlar (fatal stderr yine `controlplane-start.log`'a düşer, yapılandırılmış HTTP/uygulama logları dönen `agentd.jsonl`'da kalır).
  - `02-opencode.ps1` ve `07-controlplane.ps1`, `$root\kit-root.txt` dosyasını yazar; `agent-watchdog.ps1` ve `Start-ControlPlane.ps1` bunu yedek olarak okur.
  - `07-controlplane.ps1`, `docs\telefon-panel.html` dosyasını `control-plane\panel.html` olarak kopyalar (doğrudan `GET /panel` sunumu için).
  - `03-tools.ps1`, `windows-mcp@0.9.1` pinli sürümünü ön-indirir.
- **Neden:** Uzun süre gözetimsiz çalışan Windows 11 makinelerinde disk taşması, yanlış süreç sonlandırma ve sürüm kaymasını önlemek.
- **Riski ne:** `Get-CimInstance Win32_Process` çağrısı yükselmiş oturumda sorunsuz çalışır; erişim yoksa `try/catch` içinde sessizce atlanır ve `Stop-ScheduledTask` yine görevi durdurur.

---

### C. Eşzamanlılık, Veri Bütünlüğü, Performans ve Mimari İyileştirmeler

#### 10. Windows-sertleştirilmiş atomik dosya yazımı (`src/lib/fs-atomic.mjs`) + yarış koşulu giderimleri
- **Ne buldum:**
  - `StateStore`, `ArtifactStore` ve `DesktopLock` sabit `.tmp` dosya adı kullanıyordu ve Windows Defender / dosya kilidi kaynaklı geçici `EPERM`/`EBUSY` rename hatalarında hemen çöküyordu.
  - `ArtifactStore` içinde yazma serileştirme kuyruğu yoktu (eşzamanlı `save`/`remove` aynı `index.json.tmp` üzerinde yarışıyordu) ve `read(id)` dizin dışına çıkış kontrolü yapmıyordu.
  - `DesktopLock.acquire()`/`release()` içinde süreç-içi mutex yoktu (iki eşzamanlı `POST /v1/desktop-lock` isteği TOCTOU ile ikisi birden `acquired: true` alabiliyordu!).
  - `StateStore.load()` bozuk `state.json` görünce dosyayı boş durumla ezip kalıcı olarak yok ediyordu.
- **Ne yaptım:**
  - Yeni modül **`src/lib/fs-atomic.mjs`**: PID + rastgele hex'li benzersiz `.tmp`, 5 denemeli `EPERM`/`EBUSY`/`EACCES` jitter'lı rename ve hata anında `.tmp` temizliği.
  - `ArtifactStore`: yazma kuyruğu (`_chain`), O(1) `_byId` Map indeksi, `isInsideDir` yol geçişi koruması ve bozuk `index.json` karantinası.
  - `DesktopLock`: süreç-içi mutex kuyruğu (`_chain`) + `atomicWriteFile`.
  - `StateStore`: `flush()` eklendi, bozuk `state.json` silinmeden önce `state.json.corrupt-<zaman>` olarak karantinaya alınır.
- **Neden:** Windows 11'de gerçek zamanlı antivirüs açıkken veri kaybını ve eşzamanlı istek yarışlarını ortadan kaldırmak.
- **Riski ne:** Çok düşük; tek ek etki bozuk dosya oluşursa yanında `.corrupt-*` kopyası saklanmasıdır.

#### 11. `JobQueue` bellek/state yetim sızıntısı, eşzamanlılık, saat tutarlılığı ve kurtarma akışı
- **Ne buldum:**
  1. `jobs.mjs` satır 133'teki `if (d.jobOrder.length > 500) d.jobOrder = d.jobOrder.slice(-500)` satırı, `StateStore._prune()` çalışmadan önce `jobOrder`'ı kestiği için `StateStore._prune()` eski işleri `d.jobs` haritasından **hiç silemiyordu** — `d.jobs` sonsuza kadar büyüyordu (160 MB thin-client heap'te ciddi sızıntı!).
  2. `concurrency > 1` durumunda `_pump()` aynı `queued` işi `state.mutate` tamamlanmadan ikinci kez başlatabiliyordu.
  3. `jobs.mjs` içinde bazı zaman damgaları `this.now()`, bazıları `new Date()` kullanıyordu.
  4. `C4` kuralına aykırı olarak `errorCode === 'truncated'` hatası `retries > 0` ise yeniden deneniyordu.
  5. `agentd.mjs`, `await queue.recover()` sonrasında `queue.pump()` çağırmadığı için çökmeden kurtarılan `queued` işler yeni iş gelene kadar bekliyordu.
  6. `waitIdle()` zaman aşımında `_idleWaiters` dizisinden kendi dinleyicisini temizlemiyordu.
- **Ne yaptım:**
  - `jobs.mjs`'deki erken `jobOrder` kesmesi kaldırıldı; `StateStore._prune()` artık hem `jobOrder` hem `d.jobs` hem de yetim tamamlanmış işleri budar, aktif `queued`/`running` işleri korur.
  - `_claimed` kümesiyle çift başlatma engellendi; tüm zaman damgaları `_nowIso()` üzerinden tek saatle üretilir; `truncated` yeniden denenmez; `queue.pump()` ve `cancelActive({ scope })` eklendi; `agentd.mjs` açılışta `queue.pump()` çağırır ve kapanışta aktif işleri temizce iptal edip `audit`/`store`/`logger` flush + `agentd.pid` silme yapar.
- **Neden:** Uzun süre açık kalan ince istemcide bellek şişmesini ve çökme sonrası takılı kalan kuyrukları gidermek.
- **Riski ne:** Yok; tüm mevcut `JobQueue` test sözleşmeleri korundu.

#### 12. Push tabanlı SSE (`/v1/jobs/:id/events`) ve istemci iptalinde `/v1/ask` durdurma
- **Ne buldum:**
  - `GET /v1/jobs/:id/events` 750 ms aralıklarla polling yapıyordu (CPU uyanması + ~750 ms gecikme + `durationMs` alanı eksikti + eşzamanlı SSE sınırı yoktu).
  - `POST /v1/ask` çağrısında telefon/istemci bağlantıyı keserse OpenRouter reasoning çağrısı 90 sn boyunca arkada çalışmaya, kota tüketmeye ve semafor slotu işgal etmeye devam ediyordu.
- **Ne yaptım:**
  - `JobQueue.subscribe()` eklendi; `server.mjs` SSE uç noktası anlık push ile yayın yapar (10 sn `: keepalive`, 25 sn tavan, 20 eşzamanlı SSE sınırı, `withJobDuration` dahil). `server B5` SSE testi **795 ms → 31 ms**'ye indi.
  - `POST /v1/ask`, `res.on('close')` olayıyla `AbortController` tetikleyip `fallback.chat(..., { signal })` çağrısını anında keser.
- **Neden:** Hem mobil UX'te anlık tepki hem de ince istemci ve OpenRouter kota tasarrufu.
- **Riski ne:** `subscribe` metodu olmayan özel test mock'ları için 750 ms polling yedeği korundu.

#### 13. Gerçek BM25 + alan ağırlıklı + artımlı `KnowledgeIndex` ve hedefli önbellek temizliği
- **Ne buldum:**
  - Her artefakt kaydında/silinmesinde `knowledge.rebuild()` diskteki **tüm** artefakt dosyalarını baştan okuyordu ve `POST /v1/artifacts` sonrası `search:*` önbelleğini temizlemiyordu (15 sn bayat sonuç).
  - `DELETE /v1/artifacts/:id` ise `cache.clear()` ile `probes` önbelleğini de gereksiz siliyordu.
  - `normalizeTr()` içinde `İ` dönüşümü `.toLowerCase()` sonrasına kaldığı için etkisizdi ve skor formülünde belge uzunluğu normalizasyonu yoktu.
- **Ne yaptım:**
  - `src/lib/knowledge.mjs`: Ters indeks (`postings`), O(1) `docsById`, artımlı `addDoc()` / `removeDoc()`, atomik `rebuild()`, başlık (3x) / etiket (2x) / gövde (1x) ağırlıklı gerçek BM25 (`k1=1.2, b=0.75`), düzeltilmiş Türkçe karakter katlama ve arama sonucunda `snippet` üretimi.
  - `src/lib/cache.mjs`: `wrap()` içinde **singleflight** (eşzamanlı miss birleştirme — paralel `/v1/status` istekleri artık tek kez Windows alt süreç probu açar), gerçek LRU dokunuşu ve `deleteByPrefix('search:')`.
  - `src/lib/server.mjs` + `src/agentd.mjs`: Artefakt ekleme/silmede artımlı indeksleme + yalnızca `search:*` temizliği.
- **Neden:** Artefakt sayısı büyüdükçe disk I/O ve gecikmenin O(N)'den O(1)'e inmesi ve arama kalitesinin belirgin artması.
- **Riski ne:** Bellek bütçesini korumak için her belgenin snippet önizlemesi 1600 karakterle sınırlıdır.

#### 14. Paralel Windows probları (`probes.mjs`), tek geçişli asenkron audit (`audit.mjs`), `scheduler.mjs` eşzamanlılık + `tz` düzeltmesi
- **Ne buldum:**
  - `collectProbes`, `httpPing`, `statfs`, `tasklist`, 3× `sc.exe` ve `browse` çağrılarını tamamen seri bekliyordu (kötü durumda >8.5 sn).
  - `GET /v1/audit`, dosyayı bir kez `readAll()` ile asenkron, bir kez de `verifyChain(file)` ile **event-loop'u bloklayan `fs.readFileSync`** üzerinden okuyordu.
  - `DailyScheduler.tick()` yeniden giriş kilidine sahip değildi ve `agentd.mjs` idempotency anahtarı için zamanlamanın kendi `tz` tarihi yerine UTC tarihini kullanıyordu (İstanbul'da 00:00–02:59 arası görevler bir önceki günle çakışıp düşebiliyordu).
- **Ne yaptım:**
  - `probes.mjs`: Bağımsız problar `Promise.all` ile paralel çalışır; `statfs` için `bavail ?? bfree` kullanılır.
  - `audit.mjs`: Tek geçişli asenkron `readAndVerify()` eklendi; `GET /v1/audit` dosyayı tek kez ve bloklamadan okur/doğrular.
  - `scheduler.mjs` + `agentd.mjs`: `_ticking` kilidi + `state.mutate` içinde atomik kontrol-ve-işaret + `onDue(s, { dateKey })` ile `tz` tarihinin idempotency anahtarına taşınması.
- **Neden:** `/v1/status` ve `/v1/audit` yanıt sürelerini düşürmek, olay döngüsü bloklamasını kaldırmak ve gece yarısı zamanlama kaybını önlemek.
- **Riski ne:** Yok.

#### 15. HTTP kontrol düzlemi hataları, OpenAPI tam paritesi, MCP zaman aşımı, `openrouter.mjs` temizliği
- **Ne buldum:**
  - `POST /v1/admin/kill`, `{ scope: 'queue' }` gönderilse bile çalışan işleri de iptal ediyordu (`scope` yok sayılıyordu).
  - `POST` uçlarına `null` veya dizi JSON (`[1,2]`) ya da bozuk URL kodlaması (`%E0%A4%A`) gönderildiğinde 400 yerine 500 dönüyordu.
  - `POST /v1/hooks/:name` duplicate `Idempotency-Key` durumunda `200` yerine `202` dönüyordu.
  - `openapi.mjs`, `DELETE /v1/artifacts/{id}` ve `GET /v1/audit` uçlarını ve `durationMs`/`circuit`/expiry alanlarını hiç içermiyordu.
  - `mcp-server.mjs`, senkron `ask` için 30 sn zaman aşımı kullanıyordu; `muse-ember-1.1` max-effort reasoning sıkça >30 sn düşündüğü için erken zaman aşımına düşüyordu.
  - `openrouter.mjs`, `signal` üzerindeki abort dinleyicisini `finally`'de temizlemiyordu ve akış iptalinde `reader.cancel()` çağırmıyordu.
  - `Logger`, `this.level` filtresini hiç uygulamıyordu ve her satırda `fsp.stat` syscall'ı yapıyordu.
- **Ne yaptım:**
  - `server.mjs`: `scope: 'queue'` düzeltildi; nesne olmayan JSON ve bozuk URL → 400; yanlış HTTP yöntemi → 405 + `Allow`; `HEAD /health` → 200; hook duplicate → 200; `/v1/status` içinde `jobs.circuit` ve `/metrics` içinde `ajan_circuit_open` + `ajan_ask_active`; soket zaman aşımları (`headersTimeout=15s`, `keepAliveTimeout=5s`, `requestTimeout=120s`); isteğe bağlı same-origin `GET /panel` (sıkı CSP + `X-Frame-Options: DENY`).
  - `openapi.mjs`: Eksik tüm yollar ve şemalar eklendi + `hardening.test.mjs` içine `SERVER_ENDPOINT_SPEC ↔ buildOpenAPI()` otomatik sözleşme testi kondu (bir daha sapma olamaz).
  - `mcp-server.mjs`: Senkron `ask` zaman aşımı 95 sn'ye çıkarıldı (OpenRouter 90 sn ile uyumlu); stdout `EPIPE` güvenli hâle getirildi.
  - `openrouter.mjs`: `removeEventListener` + `reader.cancel()` temizliği + maskeli metin hata okuması.
  - `logger.mjs`: Gerçek seviye filtresi + bellek içi `_currentSize` takibi + döngüsel nesne güvenliği.
- **Neden:** API sağlamlığını, OpenAPI doğruluğunu ve uzun reasoning çağrılarının güvenilirliğini artırmak.
- **Riski ne:** Yanlış HTTP yöntemine artık `404` yerine RFC 9110 uyumlu `405 Method Not Allowed` dönülür (mevcut tüm testler yeşil).

---

### D. CLI, Tek Sürüm Kaynağı, Şema, Lint ve Mobil Kokpit

#### 16. Tek sürüm kaynağı (`version.mjs`), ortak çözümleyici (`resolve.mjs`) ve `ajanctl` yetenekleri
- **Ne buldum:** `'2.0.0'` sürümü 5+ dosyada sabit kodluydu; ayar/kök/token çözümleme 4 ayrı dosyada kopya-yapıştır tekrarlanıyordu; `ajanctl jobs` SQLite backend'e geçildiğinde çalışmıyordu; çevrimdışı hash-chain audit doğrulama komutu yoktu; `ajanctl` `--flag=value` sözdizimini tanımıyordu; `profile.schema.json`, `schedules[]` öğelerini (`at: "HH:MM"`, `days: [0..6]`) ve `tailnetCidr` desenini doğrulamıyordu.
- **Ne yaptım:**
  - **`src/lib/version.mjs`** + **`src/lib/resolve.mjs`** oluşturuldu; sürüm tek kaynak (`src/package.json`) ve `VERSION` dosyası paritesi hem `lint.mjs` hem `doctorKit()` tarafından denetleniyor.
  - `src/bin/ajanctl.mjs`: `--flag=value` desteği, yeni **`ajanctl audit [--tail N] [--verify]`** çevrimdışı hash-chain doğrulama komutu (bozuksa exit 1), SQLite + JSON destekli **`ajanctl jobs --status <durum>`**, büyük logda son parçayı okuyan **`ajanctl logs --level <seviye>`**, `--root`/`--profile` duyarlı ve `audit/` içeren `backup`.
  - `profiles/profile.schema.json`: `schedules[]`, `webhooks[]`, `concurrency`/`retries`/`jobTimeoutMs`/`rateLimit*` ve `tailnetCidr` şema kuralları sıkılaştırıldı.
  - `src/bin/lint.mjs`: `src/**/*.mjs` + `scripts/*.mjs` + tüm `*.ps1` ASCII + tüm kit JSON'ları + `VERSION` paritesi tek komutta doğrulanır.
- **Neden:** Tekrarlı kodu temizlemek, SQLite geçişini CLI'da tamamlamak, çevrimdışı adli denetim kazandırmak ve yapılandırma hatalarını `render` aşamasında yakalamak.
- **Riski ne:** Özel bir profilde hatalı biçimli zamanlama (`"8:30"` gibi) veya geçersiz CIDR varsa `ajanctl render` artık bunu sessizce yutmak yerine açık hatayla reddeder.

#### 17. Mobil Panel (`docs/telefon-panel.html` & `GET /panel`) yükseltmesi
- **Ne buldum:** Panelde uzaktan yönetilen yükseltilmiş bir PC için en kritik acil kontrol olan **Kill Switch**, canlı SSE iş izleme, tek dokunuş iş iptali, arşiv araması ve audit zinciri kontrolü yoktu; ayrıca token her zaman `localStorage`'da kalıcı saklanıyordu ve ayrı reverse proxy gerekiyordu.
- **Ne yaptım:**
  - `docs/telefon-panel.html`: Acil Durdurma (`queue` / `all`, iki aşamalı onay), canlı kimlikli SSE akışı (`fetch` reader ile), iş kartları + iptal düğmesi, Masaüstü Kilidi ve Audit Zinciri kontrolü, BM25 arşiv araması, `Idempotency-Key` çift dokunuş koruması, istek zaman aşımı, sıfır `innerHTML` (XSS koruması) ve varsayılan `sessionStorage` + isteğe bağlı "Bu cihazda hatırla (`localStorage`)" seçeneği eklendi.
  - `agentd` artık `GET /panel` üzerinde bu tek dosyalık statik HTML kabuğunu sıkı CSP başlıklarıyla same-origin sunar (ek proxy / CORS ayarı gerekmez; API uçları yine Bearer token korumalıdır).
  - `docs/TELEFON-PANEL.md` güncellendi.
- **Neden:** Telefondan gerçek operasyonel kontrolü (özellikle acil durdurma ve canlı izlemeyi) ek bağımlılık veya proxy kurmadan güvenli hâle getirmek.
- **Riski ne:** `GET /panel` yalnızca halka açık repo kaynağı olan statik HTML kabuğunu döndürür (sır veya makine bilgisi içermez); yine de yalnızca `127.0.0.1` / Tailscale tailnet içinde açılmalı, internete (Funnel/public) açılmamalıdır.

---

## Yeni / Değiştirilen Dosyalar Listesi

- **Yeni dosyalar:**
  - `src/lib/version.mjs`
  - `src/lib/fs-atomic.mjs`
  - `src/lib/redact.mjs`
  - `src/lib/secrets.mjs`
  - `src/lib/resolve.mjs`
  - `runtime/Start-OpenCodeElevated.ps1`
  - `src/test/hardening.test.mjs`
  - `docs/ANTIGRAVITY-CHANGES.md`
- **Güncellenen dosyalar:**
  - `src/agentd.mjs`
  - `src/lib/schema.mjs`, `src/lib/config.mjs`, `src/lib/state.mjs`, `src/lib/artifacts.mjs`, `src/lib/desktop-lock.mjs`, `src/lib/knowledge.mjs`, `src/lib/cache.mjs`, `src/lib/logger.mjs`, `src/lib/audit.mjs`, `src/lib/jobs.mjs`, `src/lib/scheduler.mjs`, `src/lib/probes.mjs`, `src/lib/webhooks.mjs`, `src/lib/openrouter.mjs`, `src/lib/server.mjs`, `src/lib/openapi.mjs`, `src/lib/mcp-server.mjs`, `src/lib/render.mjs`
  - `src/bin/ajanctl.mjs`, `src/bin/acceptance.mjs`, `src/bin/lint.mjs`
  - `scripts/eval-replay.mjs`, `scripts/02-opencode.ps1`, `scripts/03-tools.ps1`, `scripts/05-system.ps1`, `scripts/07-controlplane.ps1`, `scripts/backup-restic.ps1`, `scripts/restore-drill.ps1`, `scripts/versions-lock.ps1`
  - `runtime/Start-ControlPlane.ps1`, `runtime/agent-watchdog.ps1`
  - `profiles/profile.schema.json`
  - `rendered/work/*`, `rendered/personal/*` (`ajanctl render` ile taze üretildi)
  - `docs/telefon-panel.html`, `docs/TELEFON-PANEL.md`
  - `tests/pester/Kit.Tests.ps1`


---

# Faz 2 — Aralık 2026 Araştırmasına Dayalı Köklü Mimari Yenileme (`v2.0.0` → `v2.1.0`)

## Web Araştırması Temel Bulguları (Aralık 2026)

1. **OpenCode Desktop & Paylaşılan Servis (`opencode.ai`):**
   - TUI, Desktop uygulaması, Web UI ve CLI aynı yerel arka plan servisini (`127.0.0.1:28894`, `opencode service`) paylaşır.
   - `opencode run --format json` yapısal NDJSON olay akışı üretir (oturum kimliği, model, araç çağrıları, token kullanımı).
   - Uzak OpenCode Desktop bağlantısı `tailscale serve --bg http://127.0.0.1:28894` + `opencode pair --url https://<host>.<tailnet>.ts.net` (5 dk tek kullanımlık link → 30 günlük oturum jetonu, *Settings → Connection → Add connection*) üzerinden yapılır.
   - MCP sunucularında `initialize.instructions` modeli otomatik yönlendirir; `policies` kuralları `read`/`grep`/`glob`/`shell` için `secrets/` erişimini tüm modlarda ezer.
2. **OpenCode Mobile (`opencode.ai`):**
   - Kod ve araçlar PC'de kalır; telefon oturumları yönetir, onay verir ve canlı **Voice Call** (sesli arama) ile konuşur.
   - OpenTunnel (`opencode pair --remote --yes`), aynı LAN (`opencode pair`) veya özel Tailscale ağı (`opencode pair --url https://...ts.net`) ile eşleşir.
3. **Masaüstü Fare/Ekran Kullanımı (`CursorTouch/Windows-MCP` 0.9.x):**
   - En hızlı ve en az maliyetli döngü: önce Windows UI Automation **`Snapshot`** (tarayıcı yüzeyinde `use_dom=True`), sonra gerektiğinde ölçekli **`Screenshot`** (`WINDOWS_MCP_SCREENSHOT_SCALE`, `WINDOWS_MCP_MAX_IMAGE_SIZE`).
   - `--exclude-tools` / `WINDOWS_MCP_EXCLUDE_TOOLS` ile gereksiz veya yüksek riskli araçlar sunucu tarafında kapatılabilir.
   - Fiziksel fare/klavye paylaşımı için katı **Hands-Off Policy** (karşılıklı dışlama kilidi) şarttır.
4. **Tarayıcı Kullanımı (`OpenCode Browse` + `WebMCP` + Chrome 144+):**
   - **OpenCode Browse:** Gerçek, oturumu açık Chrome profilinde daraltılmış `"Agents"` sekme grubu, **Lend a Tab** (araç çubuğundan sekme devri) ve **Human-in-the-Loop Handoff** (`browse_handoff`) ile çalışır.
   - **WebMCP (Aralık 2026):** API adı `document.modelContext.registerTool` (eski `navigator.modelContext` değil) + deklaratif HTML formları; Permissions Policy `tools` ile denetlenir.
   - **Chrome 144+ Yedekler:** `chrome-devtools-mcp --autoConnect` artık `chrome://inspect/#remote-debugging` kullanıcı onayıyla **ayrı profil gerekmeden** canlı Chrome'a bağlanabiliyor; `@playwright/mcp --extension` (Playwright MCP Bridge) de gerçek açık sekmelere köprü kuruyor.

## Faz 2 Doğrulama Özeti (v2.0.0 Faz 1 → v2.1.0 Faz 2)

| Denetim | Faz 1 Sonu (`2.0.0`) | Faz 2 Sonu (`2.1.0`) |
|---|---|---|
| `npm run lint` | 42 `.mjs`, 26 `.ps1` (ASCII), 7 `.json` | **44 `.mjs`, 26 `.ps1` (ASCII), 7 `.json`, `VERSION=2.1.0` PASS** |
| `node --test` | 100 / 100 PASS | **105 / 105 PASS** (+5 kapsamlı Aralık 2026 testi) |
| `ajanctl render --all` | ayrı ayrı `work` + `personal` (11 şablon) | **Tek komut `render --all` — 15 şablon + `opencode.jsonc`, `work` & `personal` PASS** |
| `ajanctl doctor` | `ok: true` (11 şablon) | **`ok: true` (15 şablon, 0 sorun)** |
| `Invoke-Pester` | 11 / 11 PASS | **12 / 12 PASS** (+ `pair.ps1` parametre sözleşmesi) |

---

## Faz 2 Değişiklikler — Ne Buldum, Ne Yaptım, Neden, Riski Ne

### 18. Kritik Mimari Kopukluk Giderildi: Yerel `ajan` MCP Köprüsü (`mcp.servers.ajan` + `ajan-mcp` PATH Shimi)
- **Ne buldum:** `src/lib/mcp-server.mjs` yazılmıştı ama `render.mjs` bunu `opencode.jsonc` içine **hiç kaydetmiyordu**. Buna karşın `operator.md.tpl` ve `memory/SKILL.md.tpl`, ajana `secrets\control-token.txt` dosyasını okuyup ham HTTP `POST http://127.0.0.1:28900/v1/artifacts` yapmasını söylüyordu — oysa `opencode.jsonc` `policies` bunu sert biçimde engelliyor ve dosya zaten DPAPI şifreliydi. Üstelik `memory/SKILL.md.tpl` hâlâ yanlış biçimde *"HTTP silme ucu yoktur"* diyordu (`DELETE /v1/artifacts/:id` mevcut olmasına rağmen).
- **Ne yaptım:**
  - `src/lib/mcp-server.mjs` 6 araçtan **11 araca** genişletildi: `memory_search` (otomatik `ageDays` + >90 gün `stale90d` uyarısı + `trust` ayrıştırması), `memory_save` (zorunlu `trust: user|agent|web`, yapısal başlık ve `hasSensitiveSecret()` sır sızıntı engeli), `artifact_save` (sır korumalı), `artifact_get` ve `desktop_lock` (`status|acquire|heartbeat|release`, 409 çakışmasında çökmeden yapısal dönüş).
  - MCP `initialize` cevabına OpenCode'un otomatik bağlama aldığı `instructions` eklendi; çift kapsamlı DPAPI token çözümü (`resolveMcpTokens`: GET için `readToken`, POST/DELETE için `adminToken`) eklendi — LLM hiçbir zaman token veya `secrets/` görmez.
  - `src/lib/render.mjs`: `features.controlPlane` açıkken `opencode.jsonc` içine `mcp.servers.ajan` (`command: ["ajan-mcp"]`) otomatik eklenir ve `policies` kurallarına `*agent-token*` da eklendi.
  - `scripts/07-controlplane.ps1`: `%LOCALAPPDATA%\<agentRootName>\bin\ajan-mcp.cmd` ve `ajanctl.cmd` shim'lerini üretip kullanıcı `PATH`'ine idempotent ekler.
  - `scripts/06-verify.ps1`: `ajan-mcp` shim varlığını ve `PATH` erişilebilirliğini doğrular.
  - `templates/agents/researcher.md.tpl`: salt-okunur izolasyonu korumak için `ajan_memory_save`, `ajan_artifact_save`, `ajan_desktop_lock`, `ajan_confirm_action`, `ajan_ask` ve yedek tarayıcı yazma araçlarını frontmatter'da `deny` eder.
- **Neden:** Ajanın kalıcı hafıza, artefakt arşivi ve masaüstü kilidini güvenlik sınırlarını delmeden üretimde gerçekten kullanabilmesi için.
- **Riski ne:** Mevcut makinelerde `ajan-mcp` shim'inin `PATH`'e girmesi için `apply.ps1 -Profile <ad> -Steps config,controlplane` çalıştırılmalı ve yeni oturum/servis yenilenmelidir. `server-b3.test.mjs` ve `server-b4.test.mjs`'deki sabit 6 araçlık liste iddiaları yeni 11 araçlık katalogla güncellendi.

### 19. Yapısal OpenCode CLI Çalıştırıcı (`src/lib/opencode-runner.mjs`)
- **Ne buldum:** `src/agentd.mjs`, `opencode run --agent <agent> <prompt>` çıktısını düz metin olarak alıyor; oturum kimliği (`sessionId`), model adı, token kullanımı ve kaç araç çağrıldığı kayboluyordu.
- **Ne yaptım:**
  - Yeni modül **`src/lib/opencode-runner.mjs`** oluşturuldu (`buildOpenCodeRunArgs` + `parseOpenCodeOutput`).
  - `agentd.mjs` artık varsayılan olarak `opencode run --format json` çalıştırır (`controlPlane.opencodeJsonFormat !== false`), NDJSON olay akışından temiz yanıt metni, `sessionId`, `model`, `usage` ve `toolCount`/`toolNames` çıkarır; çıktı NDJSON değilse (eski CLI veya test stub'ı) otomatik olarak düz metne düşer.
  - `jobs.mjs` ve `openapi.mjs` `Job` kaydına `sessionId`, `usage`, `toolCount` alanları eklendi — böylece CLI işlerinin OpenCode `sessionId` bilgisi doğrudan hash-chain audit defterine de bağlandı.
- **Neden:** Zamanlanmış ve API üzerinden tetiklenen işlerde tam gözlemlenebilirlik, maliyet/token izleme ve audit korelasyonu.
- **Riski ne:** Çok eski bir OpenCode CLI `--format json` desteklemiyorsa profilde `controlPlane.opencodeJsonFormat: false` ile tek satırda kapatılabilir.

### 20. Ölü `features.browserCdp` Kaldırıldı → Birinci Sınıf `desktop` ve `browser` Profil Blokları
- **Ne buldum:** `profiles/_defaults.json` içindeki `features.browserCdp: false` hiçbir yerde kullanılmayan ölü bir bayraktı; `windows-mcp@0.9.1`, Python `3.14` ve ekran görüntüsü ölçek ayarları hem `render.mjs` hem `03-tools.ps1` içinde ayrı ayrı sabit kodluydu. `docs/BROWSER-DECISION.md` ise Chrome 136 ayrı profil kısıtını yazıyor, Chrome 144+ `--autoConnect` gerçekliğini yansıtmıyordu.
- **Ne yaptım:**
  - `features.browserCdp` kaldırıldı; `profiles/_defaults.json` ve `profiles/profile.schema.json`'a şema doğrulamalı **`desktop`** (`provider`, `version`, `pythonVersion`, `screenshotScale`, `maxImageSize`, `preferUiaSnapshot`, `coordinateLock`, `excludeTools[]`) ve **`browser`** (`engine`, `tabGroup`, `webmcp`, `fallback: "none"|"chrome-devtools-autoconnect"|"playwright-bridge"`) blokları eklendi.
  - `render.mjs`: `desktop.*` ayarlarını doğrudan `mcp.servers.windows`'a (`--exclude-tools` dâhil) işler; `browser.fallback` seçildiğinde `mcp.servers.chrome_devtools` (`chrome-devtools-mcp@latest --autoConnect`) veya `mcp.servers.playwright` (`@playwright/mcp@latest --extension`) kaydını üretir.
  - `scripts/03-tools.ps1`: `desktop.version` ve `desktop.pythonVersion` değerlerini artık `settings.json`'dan okur ve `browser.fallback` açıksa ilgili Chrome 144+ / Bridge kurulum notunu basar.
  - `docs/BROWSER-DECISION.md` Aralık 2026 gerçeklerine göre baştan güncellendi.
- **Neden:** Tek doğruluk kaynağı, ölü ayarların temizlenmesi ve gerektiğinde tek satırlık profil değişikliğiyle Chrome 144+ canlı profil hata ayıklamasına veya Windows-MCP araç kısıtlamasına geçiş.
- **Riski ne:** Özel profil dosyaları `_defaults.json` ile derin birleştirildiği için mevcut `work.json`/`personal.json` bozulmaz; yalnızca `features.browserCdp`'yi elle izleyen harici bir script varsa yeni `browser.fallback` alanına geçmelidir.

### 21. Skill & Komut Yeniden İsimlendirme, Yeni Beceriler ve Aralık 2026 Bilgisayar Kullanımı Disiplini
- **Ne buldum:** `templates/skills/` altında 3 Türkçe skill (`whatsapp-kontrol`, `derin-arastirma`, `uygulama-kur`) yanında tek İngilizce skill (`memory`) vardı ve `memory` yanlışlıkla `features.research` bayrağına bağlıydı. Tarayıcı (`Browse` `"Agents"` grubu, Lend a Tab, WebMCP `document.modelContext`) ve masaüstü (`Windows-MCP` UIA `Snapshot` önceliği, `desktop_lock`) için özel beceri dosyaları yoktu.
- **Ne yaptım:**
  - **Yeniden adlandırıldı ve silindi:** `templates/skills/memory/` silinip **`templates/skills/hafiza-yonetimi/SKILL.md.tpl`** olarak yeniden oluşturuldu (`features.controlPlane` bayrağına bağlandı, ham curl yerine `ajan_memory_*` MCP araçları).
  - **Eklendi:** **`templates/skills/tarayici-kontrol/SKILL.md.tpl`** (Browse `"Agents"` grubu, Lend a Tab, `browse_handoff`, WebMCP `document.modelContext`, X2 tek-ajan kuralı, Chrome 144+ yedek), **`templates/skills/masaustu-otomasyon/SKILL.md.tpl`** (UIA `Snapshot` + `use_dom=True` önce, `Screenshot` sonra, `ajan_desktop_lock` Hands-Off, F4/V8 pano protokolü, RustDesk eskalasyonu).
  - **Eklendi:** **`templates/commands/tarayici.md.tpl`** (`/tarayici`) ve **`templates/commands/durum.md.tpl`** (`/durum` — OpenCode Mobile sesli/metin hızlı sağlık özeti).
  - `AGENTS.md.tpl`, `operator.md.tpl`, `whatsapp-kontrol/SKILL.md.tpl` ve `uygulama-kur/SKILL.md.tpl` Aralık 2026 hiyerarşisi, `ajan_desktop_lock` koordinasyonu ve OpenCode Mobile sesli arama onay kurallarıyla güncellendi.
- **Neden:** Tutarlı Türkçe kebab-case isimlendirme, daha düşük görsel token maliyeti (Snapshot-first), sıfır imleç çarpışması ve gerçek tarayıcı/WebMCP akışlarının standartlaşması.
- **Riski ne:** Önceki `rendered/*/opencode/skills/memory` dizini yeni `ajanctl render` sırasında temizlenip `hafiza-yonetimi` ile değiştirilir (`config-apply.ps1` kopyalama öncesinde hedefte eski `skills\memory` klasörü kalırsa isteğe bağlı silinebilir).

### 22. Uzak Eşleştirme (`pair.ps1 -Tailscale`), `tailscaleServe` Probu ve `ajanctl render --all`
- **Ne buldum:** Kitin ADR-02 birincil uzak erişimi `127.0.0.1` + Tailscale Serve HTTPS olmasına rağmen `pair.ps1` yalnızca `-Local` ve OpenTunnel (`--remote --yes`) destekliyordu; ayrıca `apply.ps1 -Unattended` çağrısında `-Unattended` parametresi eksikti. `probes.mjs` Tailscale Serve durumunu raporlamıyordu.
- **Ne yaptım:**
  - `pair.ps1`: `-Tailscale`, `-ConfigureServe`, `-Url`, `-Local`, `-Unattended` parametreleri eklendi (`tailscale serve status` çıktısından `https://...ts.net` adresini otomatik yakalayıp `opencode pair --url <url>` çalıştırır — hem uzak OpenCode Desktop hem Tailnet Mobile için 30g oturum jetonu).
  - `src/lib/probes.mjs`: paralel `tailscaleServe` probu ve testlenebilir `parseTailscaleServeStatus()` ayrıştırıcısı eklendi.
  - `src/bin/ajanctl.mjs` + `src/package.json` + `.github/workflows/ci.yml`: tek komutla tüm profilleri üreten `ajanctl render --all` ve Windows CI runner'ında otomatik Pester kapısı eklendi.
- **Neden:** OpenCode Desktop/Mobile eşleştirme deneyimini ADR-02 güvenlik mimarisiyle birebir örtüştürmek ve CI'da PowerShell tarafını da otomatik kilitlemek.
- **Riski ne:** Yok; eski `.\pair.ps1` (OpenTunnel) ve `.\pair.ps1 -Local` çağrıları aynen çalışmaya devam eder.

### 23. Kök Klasör Temizliği, Arşivleme, Yeniden İsimlendirme ve Doküman Doğruluğu
- **Ne buldum:** Kök dizinde 7 adet planlama/karşılaştırma/eski durum dokümanı birikmişti (`UYGULAMA-DURUMU.md`, `RATTLE-ARASTIRMA.md`, `RATTLE-KARSILASTIRMA.md`, `EKSIKLER-2026.md`, `STATE.md`, `MIMARI.md`, `KONTROL-LISTESI.md`). `README.md` hâlâ `opencode.hostname: 0.0.0.0`, düz metin `opencode-password.txt` ile HTTP `100.x:28894` bağlantısı ve "12 test" gibi hatalı bilgiler içeriyordu; `docs/BEHAVIOR-BASELINE.md` hâlâ V4 koşan iş iptalinin "bugün karşılanmadığını" iddia ediyordu.
- **Ne yaptım:**
  - **Silindi:** `UYGULAMA-DURUMU.md` (eski koordinatör panosu), `RATTLE-ARASTIRMA.md` ve `RATTLE-KARSILASTIRMA.md` (ince istemci Windows kitinde kullanılmayan 32 GiB Linux Rattle notları).
  - **Arşivlendi:** `EKSIKLER-2026.md` → `docs/archive/EKSIKLER-2026.md`, `STATE.md` → `docs/archive/STATE.md`.
  - **Taşındı ve yeniden adlandırıldı:** `MIMARI.md` → `docs/ARCHITECTURE.md`, `KONTROL-LISTESI.md` → `docs/CHECKLIST.md` (v2.1 Aralık 2026 içeriğiyle yenilendi).
  - **Güncellendi:** `README.md`, `docs/BROWSER-DECISION.md`, `docs/BEHAVIOR-BASELINE.md`, `CHANGELOG.md` (`2.1.0`), `VERSION` (`2.1.0`), `src/package.json` (`2.1.0`).
- **Neden:** Kök dizini yalnızca gerçek çalıştırılabilir giriş noktaları ve temel proje dosyalarına indirmek, çelişkili/yanlış yönlendiren eski belgeleri ayıklamak.
- **Riski ne:** Eski dış bağlantılar `MIMARI.md`/`KONTROL-LISTESI.md`/`STATE.md` arıyorsa yeni konumlar (`docs/ARCHITECTURE.md`, `docs/CHECKLIST.md`, `docs/archive/STATE.md`) bu dosyada ve `README.md` içinde açıkça listelenmiştir. Hiçbir otomatik test veya script silinen/taşınan kökteki belgelere bağımlı değildir (doğrulandı).

### Faz 2 Dosya Envanteri
- **Oluşturulanlar:** `src/lib/opencode-runner.mjs`, `templates/skills/hafiza-yonetimi/SKILL.md.tpl`, `templates/skills/tarayici-kontrol/SKILL.md.tpl`, `templates/skills/masaustu-otomasyon/SKILL.md.tpl`, `templates/commands/tarayici.md.tpl`, `templates/commands/durum.md.tpl`, `src/test/dec2026-overhaul.test.mjs`, `docs/ARCHITECTURE.md`, `docs/CHECKLIST.md`
- **Silinenler:** `UYGULAMA-DURUMU.md`, `RATTLE-ARASTIRMA.md`, `RATTLE-KARSILASTIRMA.md`, `templates/skills/memory/SKILL.md.tpl`, `MIMARI.md` (yerine `docs/ARCHITECTURE.md`), `KONTROL-LISTESI.md` (yerine `docs/CHECKLIST.md`)
- **Taşınanlar (arşiv):** `EKSIKLER-2026.md` → `docs/archive/EKSIKLER-2026.md`, `STATE.md` → `docs/archive/STATE.md`
- **Güncellenenler:** `VERSION`, `CHANGELOG.md`, `README.md`, `pair.ps1`, `profiles/_defaults.json`, `profiles/profile.schema.json`, `src/package.json`, `src/agentd.mjs`, `src/bin/ajanctl.mjs`, `src/lib/{version,mcp-server,render,jobs,openapi,probes}.mjs`, `scripts/{03-tools,06-verify,07-controlplane}.ps1`, `templates/{manifest.json,AGENTS.md.tpl,agents/operator.md.tpl,agents/researcher.md.tpl,skills/whatsapp-kontrol/SKILL.md.tpl,skills/uygulama-kur/SKILL.md.tpl}`, `docs/{BROWSER-DECISION,BEHAVIOR-BASELINE,ANTIGRAVITY-CHANGES}.md`, `.github/workflows/ci.yml`, `src/test/{server-b3,server-b4}.test.mjs`, `tests/pester/Kit.Tests.ps1`, `rendered/{work,personal}/*`


---

# Faz 3 — Köklü Mimari Dönüşüm (`v2.1.0` → `v3.0.0`)

## Neden Faz 3 Gerekti? (Derin Yapısal Bulgular)

Faz 2 sonrası sistem çok daha temizdi ama derine inildiğinde hâlâ **5 köklü mimari sınır** duruyordu:

1. **Windows-MCP Sır Atlatma Açığı + Sadece Metin Tabanlı Güvenlik:** `opencode.jsonc` `policies` kuralları `read`/`grep`/`glob`/`shell` için `secrets/` erişimini engelliyordu, fakat **`windows_PowerShell`, `windows_FileSystem` ve `windows_Registry` bu kuralda yoktu!** Ayrıca V4 döngü sınırları, Hands-Off masaüstü kilidi ve E6 çıktı redaksiyonu yalnızca prompt metnine ("yapma") emanetti; çalışma zamanında zorlayan kod yoktu.
2. **Soğuk `opencode run` Kopukluğu:** `agentd`, her zamanlanmış/API işinde paylaşılan `127.0.0.1:28894` servisine bağlanmadan bağımsız `opencode run` başlatıyordu — hem her seferinde `windows-mcp` soğuk başlıyor hem işler OpenCode Desktop ve Mobile'da canlı görünmüyordu.
3. **Ek Node Süreç Yükü (MCP):** Yalnız stdio `ajan-mcp` vardı; ince istemci (12 GB RAM) makinede OpenCode her dizin için yeni bir Node süreci açabiliyordu.
4. **Tek Makine Körlüğü ve Monolitik `server.mjs`:** Kit iki PC (`work` + `personal`) için tasarlanmasına rağmen makineler birbirinin durumunu göremiyordu; `server.mjs` 1081 satırlık tek bloktu; `telefon-panel.html` kaynak kodu `docs/` içinde duruyordu.
5. **`docs/` ve `scripts/` Yığılması:** `docs/` kökünde 33 belge (çoğu eski spike/kilitli pilot/eski `GIT-DURUM.md`), `scripts/` içinde bu makinelerde olmayan MXC için ölü `mxc-pilot.ps1` vardı.

---

## Faz 3 Değişiklikler — Ne Buldum, Ne Yaptım, Neden, Riski Ne

### 24. Yerel OpenCode Güvenlik & Davranış Koruyucu Eklentisi (`templates/plugins/ajan-guardian.mjs.tpl` → `opencode/plugins/ajan-guardian.mjs`) + Windows-MCP Politikaları
- **Ne yaptım:**
  - OpenCode'un yerel eklenti API'sine (`"plugins": ["./plugins/ajan-guardian.mjs"]`, `tool.execute.before` / `tool.execute.after`) uygun, sıfır bağımlılıklı saf ESM **`ajan-guardian.mjs`** eklentisi oluşturuldu ve profilde `guardian.*` bloğuyla şema doğrulamasına bağlandı.
  - `tool.execute.before`: (a) `read`, `grep`, `glob`, `shell`, `bash`, `windows_PowerShell`, `windows_FileSystem`, `windows_Registry`, `windows_Clipboard`, `browse_eval` dâhil tüm araç argümanlarında `secrets/`, `.env`, token, `.ssh` ve DPAPI çözme (`ProtectedData`, `secret-store.ps1`, `Get-SecretFile`) denemelerini engeller; (b) gerçek zamanlı V4 döngü/adım tavanını (`maxConsecutiveSameTool`, `maxSessionToolCalls`) uygular; (c) sıfır token ve <1 ms gecikmeyle `state/desktop-lock.json` okuyarak arka plan `agentd:` işi aktifken fiziksel fare/klavyeyi (`windows_Click`/`Type`/`Shortcut`...) anında durdurur (`AJAN_JOB_OWNER` ile işin kendi oturumuna izin verir).
  - `tool.execute.after`: (d) E6 sır redaksiyonuyla API anahtarı/Bearer/DPAPI/özel anahtar sızıntılarını bulut modeline çıkmadan temizler; (e) `browse_snapshot`, `webmcp`, `webfetch`, `websearch` çıktılarına `[V1-KARANTINA]` sınır etiketi ekler.
  - Ek savunma katmanı: `render.mjs` `opencode.jsonc` `policies` listesine `windows_PowerShell`, `windows_FileSystem` ve `windows_Registry` için `tool.use` `deny` kuralları eklendi.
  - `lint.mjs` artık render edilmiş `rendered/**/plugins/*.mjs` dosyalarını da sözdizimi denetiminden geçirir.
- **Neden:** Prompt enjeksiyonuna karşı güvenliği "metin ricasından" iki katmanlı deterministik çalışma zamanı koduna (Policies + Plugin Hook) taşımak.
- **Riski ne:** Çok uzun tek bir oturumda 60 araç çağrısı aşılırsa eklenti durdurur; gerekirse profilde `guardian.maxSessionToolCalls` veya `guardian.enabled` ayarlanabilir.

### 25. Sıfır Ek Süreçli Streamable HTTP MCP (`POST /mcp`) + `mcpTransport` Seçeneği
- **Ne yaptım:**
  - `src/lib/server.mjs` içine doğrudan **`POST /mcp`** Streamable HTTP JSON-RPC 2.0 ucu eklendi (tek mesaj + en fazla 25'li batch, bildirimde `202 Accepted`, `GET /mcp` → `405 Allow: POST`, read token ile okuma araçları çalışır, mutasyon araçları içeride `/v1/*` tarafından 403 ile reddedilir).
  - `profiles/_defaults.json` ve `render.mjs`: `controlPlane.mcpTransport` (`"stdio"` varsayılan | `"http"`) eklendi. `"http"` seçildiğinde OpenCode `opencode.jsonc` içinde `type: "remote"`, `url: "http://127.0.0.1:28900/mcp"`, `oauth: false`, `headers: { Authorization: "Bearer {env:AJAN_CONTROL_TOKEN}" }` üretilir — ek Node süreci sıfıra iner.
  - `openapi.mjs` ve `metrics.mjs` (`ajan_mcp_requests_total`, `ajan_desktop_locked`) güncellendi.
- **Neden:** İnce istemci bellek bütçesini korumak ve harici/uzak MCP istemcilerine standart Streamable HTTP erişimi vermek.
- **Riski ne:** `mcpTransport: "http"` modunda OpenCode servisinin ortamında `AJAN_CONTROL_TOKEN` tanımlı olmalıdır; varsayılan `"stdio"` (`ajan-mcp`) sıfır ek ayar gerektirir.

### 26. Paylaşılan OpenCode Servisine Canlı Bağlantı (`controlPlane.attachToService: true`)
- **Ne yaptım:**
  - `src/lib/opencode-runner.mjs`: `--attach <url>`, `--session`, `buildOpenCodeRunEnv()` (`OPENCODE_PASSWORD`, `OPENCODE_SERVER_PASSWORD`, `AJAN_JOB_OWNER` yalnızca çocuk `env`'de — asla argv'de değil) ve `isAttachFallbackError()` eklendi.
  - `src/agentd.mjs`: İş başlamadan `127.0.0.1:<opencodePort>/api/info` hızla yoklanır; servis ayaktaysa DPAPI şifresiyle `--attach` kullanılır (işler OpenCode Desktop + Mobile'da canlı görünür, `windows-mcp` soğuk başlamaz); servis kapalıysa veya `--attach` hatası gelirse bağımsız koşuma otomatik düşülür.
- **Neden:** Zamanlanmış işler, webhook'lar ve telefon paneli komutlarını OpenCode Desktop/Mobile deneyimiyle tek paylaşılan oturum düzleminde birleştirmek.
- **Riski ne:** Servis çakışırsa otomatik bağımsız koşuma düşme koruması vardır; istenirse profilde `controlPlane.attachToService: false` yapılabilir.

### 27. Çok Makineli Filo (`src/lib/fleet.mjs`, `GET /v1/fleet`, `fleet_status` MCP Aracı, `ajanctl fleet`) + Çekirdek Modülerleştirme
- **Ne yaptım:**
  - 1081 satırlık `src/lib/server.mjs` monolitinden **`src/lib/http-utils.mjs`** ve **`src/lib/metrics.mjs`** ayrıştırıldı.
  - **`src/lib/fleet.mjs`** oluşturuldu; profil `fleet.peers[]` tanımıyla `OFIS` ↔ `KISISEL` makineleri paralel yoklanır (`GET /v1/fleet`, 12. MCP aracı **`fleet_status`**, **`ajanctl fleet`**, `/durum` komutu ve v3 Mobil Panel).
- **Neden:** İki PC'li altyapının gerçek filo görünürlüğüne kavuşması ve `server.mjs`'in okunabilir/testlenebilir modüllere ayrılması.
- **Riski ne:** Varsayılan `fleet.peers: []` olduğu için mevcut kurulumlarda sıfır ağ trafiği üretir; yalnızca kullanıcı peer URL'leri eklediğinde yoklar.

### 28. v3.0 Mobil Komuta Merkezi (`src/ui/panel.html`) + Ölü Dosya ve `docs/` Temizliği
- **Ne yaptım:**
  - `docs/telefon-panel.html` silinip gerçek kaynak yeri olan **`src/ui/panel.html`** altına v3.0 Komuta Merkezi olarak taşındı ve yeniden yazıldı (Tailscale Serve tek dokunuş bağlantısı, Filo paneli, Canlı SSE iş akışı + `text`/`action` başlatma + iptal, iki aşamalı Kill Switch, Masaüstü Kilidi acil bırakma, >90g etiketli Hafıza + BM25 arama, doğrudan `/v1/ask` yedek zekâ sohbeti, Audit zinciri doğrulama; sıfır `innerHTML`, sıkı CSP).
  - `scripts/07-controlplane.ps1` ve `src/agentd.mjs` yeni `src/ui/panel.html` yoluna bağlandı.
  - **Silindi:** `scripts/mxc-pilot.ps1` (bu makinelerde olmayan MXC ölü pilotu), `docs/GIT-DURUM.md` (eski Tur 6 git anlık kaydı), `docs/telefon-panel.html`.
  - **Düzenlendi:** 13 tarihsel ADR/spike/opsiyonel entegrasyon belgesi `docs/decisions/` altına taşındı (`docs/` kökü sadeleştirildi).
- **Neden:** Kaynak kodun (`panel.html`) `src/` altında yaşaması, ölü kodun kaldırılması ve dokümantasyonun bulunabilir hâle gelmesi.
- **Riski ne:** `07-controlplane.ps1` ve `agentd.mjs` güncellendi; hiçbir test silinen dosyalara bağımlı değildir.


---

# Faz 4 — Eski Yöntemlerin Tam Modernizasyonu ve Güvenlik Sertleştirmesi (`v3.0.0` → `v3.1.0`)

> **Tarih:** 21 Aralık 2026  
> **Kapsam:** Kod tabanında adli taramayla tespit edilen 28 eski yöntem, 2024–2025 protokol/kurulum kalıntısı ve gizli hatanın tamamı (MCP `2025-11-25`, varsayılan SQLite WAL, Sıfır-Registry DPAPI kasası, OpenSSH `Match` düzeltmesi, Tailscale `grants`, atomik kurulum, watchdog/verify yükseltmeleri, CI/doküman/kök temizliği).

## Faz 4 Doğrulama Özeti (`v3.0.0` → `v3.1.0`)

| Denetim | Faz 3 Sonu (`3.0.0`) | Faz 4 Sonu (`3.1.0`) |
|---|---|---|
| `npm run lint` | PASS (`50 .mjs`, `25 .ps1`, `7 .json`) | **PASS (`51 .mjs`, `25 .ps1`, `9 .json`, `VERSION=3.1.0`)** |
| `node --test` | **108 / 108 PASS** | **114 / 114 PASS** (+6 yeni v3.1 testi) |
| `Invoke-Pester` | **12 / 12 PASS** | **17 / 17 PASS** (+5 yeni PS 5.1/DPAPI/lib/parametre testi) |
| `ajanctl render --all` + `doctor` | PASS (2 profil, 16 şablon, 0 sorun) | **PASS** (2 profil, 16 şablon, 0 sorun) |
| OpenAPI 3.1 paritesi | 28 uç | **29 uç** (`DELETE /mcp` + `MCP-Protocol-Version` eklendi) |

---

### 29. MCP `2025-11-25` Protokol Müzakeresi, `annotations`, `outputSchema`, `structuredContent` ve Streamable HTTP Korumaları
- **Ne buldum:** `src/lib/mcp-server.mjs` 2 yıllık `2024-11-05` sürümüne donmuştu, istemci `protocolVersion` müzakeresi yoktu, araçlarda `annotations`/`outputSchema`/`structuredContent` yoktu; `POST /mcp` ucunda DNS-rebinding `Origin` koruması, `MCP-Protocol-Version` başlığı ve `DELETE /mcp` yoktu; `scripts/tools-lock.ps1` `2025-03-26` sabitliyor ve `type: "remote"` HTTP MCP sunucularını tamamen atlıyordu.
- **Ne yaptım:**
  - `src/lib/mcp-server.mjs`: `SUPPORTED_MCP_PROTOCOLS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05']`, `negotiateProtocolVersion()`, tüm 12 araç için `title`, davranışsal `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) + `outputSchema` ve nesne yanıtlarında otomatik `structuredContent` eklendi.
  - `src/lib/server.mjs` & `src/lib/openapi.mjs`: `/mcp` ucuna DNS-rebinding `Origin` koruması (`127.0.0.1`/`localhost`/`::1` ve `https://*.ts.net` dışı → `403 invalid_origin`), `MCP-Protocol-Version` başlık doğrulama/yanıt başlığı ve `DELETE /mcp` (`204 No Content`) eklendi.
  - `scripts/tools-lock.ps1`: `2025-11-25`'e yükseltildi, yerel Streamable HTTP (`127.0.0.1`/`localhost`, opsiyonel `-ProbeRemote`) sondalama eklendi ve `annotations`/`outputSchema` `toolsHash` içine dâhil edildi.
- **Neden:** Güncel MCP 2025-11-25 uyumu, DNS-rebinding saldırılarının kesilmesi ve uzak HTTP MCP rug-pull koruması.
- **Riski ne:** Eski `2024-11-05` istemcileri `negotiateProtocolVersion` ve ikili `content` + `structuredContent` yanıtıyla tam geriye uyumludur.

### 30. Varsayılan `node:sqlite` WAL Durum Deposu & Node 24 LTS+ Hizalaması
- **Ne buldum:** `StateStore` varsayılanı hâlâ her yazmada tam dosya yeniden yazan düz `state.json`'dı; `src/package.json` `engines.node >=26` diyordu (yerel makine Node `v24.22.3`); `jsconfig.json` `ES2022` idi; `src/agentd.mjs:168` silinmiş `docs/telefon-panel.html` yolunu arıyordu; 3 dosyada gereksiz "eski Node" `AbortSignal.timeout` try/catch kalıntıları vardı.
- **Ne yaptım:**
  - `src/lib/state.mjs`: Varsayılan `'auto'` (`node:sqlite` WAL + `busy_timeout=5000` + `temp_store=MEMORY` + mevcut `state.json`'dan tek seferlik şeffaf göç; `AJAN_STATE_BACKEND=json` veya `node:sqlite` yoksa güvenli JSON yedek).
  - `src/agentd.mjs`, `src/lib/server.mjs`, `src/bin/ajanctl.mjs`, `profiles/profile.schema.json`, `profiles/_defaults.json`: `controlPlane.stateBackend` (`auto|sqlite|json`), `/v1/status.stateBackend`, `ajanctl jobs` otomatik `state.db` tespiti, ölü `docs/telefon-panel.html` silindi.
  - `src/package.json` (`>=24.0.0`), `jsconfig.json` (`ES2024`/`NodeNext`), `fleet.mjs`/`mcp-server.mjs`/`acceptance.mjs` temiz `AbortSignal.timeout`.
- **Neden:** Çökme-dayanıklı ACID durum yönetimi, sıfır bağımlılıkla modern Node 24 LTS+ uyumu.
- **Riski ne:** Mevcut `state.json` ilk açılışta otomatik `state.db`'ye taşınır; istenirse `AJAN_STATE_BACKEND=json` ile eski davranışa dönülebilir.

### 31. Sıfır-Registry DPAPI Sır Kasası, Bellek-İçi Önbellek ve Türkçe Locale (`tr-TR`) Regex Düzeltmesi
- **Ne buldum:** `scripts/04-research.ps1` API anahtarlarını düz-metin Windows Registry (`HKCU\Environment`) içine yazıyordu; `02-opencode.ps1` bunları `argv` ile aktarıyordu; `secret-store.ps1` ve `src/lib/secrets.mjs` düz-metin dosyaları sessizce okuyordu; `Start-ControlPlane.ps1` DPAPI kodunu kopyalamıştı; `secrets.mjs` her okumada soğuk `powershell.exe` başlatıyordu; `lib.ps1` `New-RandomPassword` modulo bias içeriyordu. Ayrıca Pester doğrulaması sırasında Windows Türkçe (`tr-TR`) yerel ayarında PowerShell'in `-replace`/`-match` operatörlerinin büyük/küçük `I`/`i` harfini bozduğu (ör. `EXA_API_KEY` → `EXA_AP__KEY`) yakalandı.
- **Ne yaptım:**
  - `scripts/secret-store.ps1`: `Get-SecretKeyFilePath` (`-creplace` ile Türkçe locale güvenli!), `Import-VaultSecretsToEnv`, `-StrictDpapi` ve düz-metin uyarısı eklendi; atomik tmp+move yazım.
  - `scripts/04-research.ps1`: Tüm API anahtarlarını DPAPI kasasına (`secrets\openrouter-key.txt`, `secrets\env-*.txt`) yazar, eski Registry anahtarlarını taşır ve `-PurgePlainEnv` ile temizler (`env/api-keys.env.example` `OPENROUTER_API_KEY` eklendi).
  - `runtime/Start-ControlPlane.ps1` & `runtime/Start-OpenCodeElevated.ps1`: Kopya DPAPI kodu kaldırıldı; `Import-VaultSecretsToEnv` ile tüm sırları yalnızca süreç belleğine yükler.
  - `src/lib/secrets.mjs`: `(path, mtimeMs, size)` çözüm önbelleği + `clearSecretCache()` + `strictDpapi` + `onLegacyPlaintext` uyarısı.
  - `scripts/lib.ps1`: `New-RandomPassword` rejection sampling + `Dispose()`, `Get-KitVersion`, `Invoke-ProcessWithTimeout`, ölü `rune-opencode.stable` kaldırıldı.
- **Neden:** Sıfır düz-metin sır ilkesini API anahtarlarına kadar eksiksiz uygulamak, soğuk DPAPI gecikmesini azaltmak ve Türkçe Windows'ta `I`/`i` sessiz veri bozulmasını önlemek.
- **Riski ne:** Eski Registry anahtarları otomatik kasaya kopyalanır, kullanıcı onayı/bayrağı (`-PurgePlainEnv`) olmadan silinmez.

### 32. OpenSSH `Match` Düzeltmesi, Firewall/Tailscale `grants`, Atomik Kurulum, İzleme ve `eval-replay`
- **Ne buldum:** `01-connectivity.ps1` `sshd_config` sonuna yazarak direktifleri `Match Group administrators` içine düşürüyordu ve hâlâ ham TCP `28894` açıyordu; `tailnet-policy.example.json` eski `"acls"` + `28894` kullanıyordu; `02-opencode.ps1` `winget Anomaly.OpenCode.Desktop` denemiyordu; `03-tools.ps1` doğrulamasız `irm | iex` koşuyordu ve `winctl-mcp` öneriyordu; `05-system.ps1` koşulsuz `Autologon.exe` indirip açıyordu; `07-controlplane.ps1` çalışan `agentd`'yi durdurmadan klasörü silip `src/test/` dahil kopyalıyor ve `-RestartCount` kurmuyordu; `apply.ps1` hardcoded `v2` basıyor, OneDrive kopyasını temizlemiyor ve UAC `-Verb RunAs` altında profil ortamını kaybedebiliyordu; `update-check.ps1` `opencode-path.txt`'yi yanlış dizinde arıyordu; `00-preflight.ps1` ağır `Start-Job` açıyordu; `wake-on-lan.ps1` şemada olmayan alanlar okuyordu; `eval-replay.mjs` yalnız `/v1/ask` test ediyordu.
- **Ne yaptım:**
  - `scripts/01-connectivity.ps1`: `PasswordAuthentication no` + `PubkeyAuthentication yes` artık ilk `Match` bloğundan **önce** yazılır; ham TCP `28894` varsayılan kapalı (yalnız `-AllowDirectOpenCodePort`).
  - `tailnet-policy.example.json` & `docs/TAILNET-ACL.md`: Modern Tailscale **`grants`** (`tcp:22,443,8443`, `28894` kapalı) + deklaratif **`tests`** bloğu.
  - `scripts/02-opencode.ps1` & `03-tools.ps1`: İmzalı `winget` (`Anomaly.OpenCode.Desktop`, `astral-sh.uv`) birincil; `irm | iex` yalnız `-AllowRemoteScript`; `winctl-mcp` silindi; `browse install` config-drift hash kontrolü eklendi; OpenCode görevinde `-RestartCount 3 / 1dk`.
  - `scripts/05-system.ps1`: `Autologon.exe` varsayılan kapalı (yalnız `-EnableAutologon`); Watchdog süresiz repetition tetikleyicisi.
  - `scripts/07-controlplane.ps1`: Güncelleme öncesi zarif `/v1/admin/kill` + `Stop-ScheduledTask`, `test/` hariç atomik staging swap, `-RestartCount 5 / 1dk`, tam v3.1 uç özeti.
  - `apply.ps1` & `BASLAT.cmd`: Dinamik `Get-KitVersion`, `robocopy /MIR` temiz OneDrive aynalama, UAC `-EncodedCommand` ile profil/settings ortam aktarımı, tırnaklı + 4 seçenekli etkileşimli `BASLAT.cmd`.
  - `runtime/agent-watchdog.ps1`, `00-preflight.ps1`, `06-verify.ps1`, `update-check.ps1`, `wake-on-lan.ps1`: Tailscale Serve rota onarımı + `browse` eşleşme uyarısı, hafif `Invoke-ProcessWithTimeout`, canlı `/mcp` + Guardian + SQLite + DPAPI hijyen doğrulaması, doğru `opencode-path.txt`, şema doğrulamalı `access.wakeOnLan` ve `websearch.provider: "exa"`.
  - `scripts/eval-replay.mjs`: `--flag=value` ve `--mode ask|job|mcp` çoklu değerlendirme hattı.
- **Neden:** Güvenlik açıklarını kapatmak, kesintisiz güncelleme/çökme kurtarma sağlamak ve her bileşeni Aralık 2026 standardına çekmek.
- **Riski ne:** `Autologon`, `irm | iex` ve ham `28894` artık opt-in bayraklarla (`-EnableAutologon`, `-AllowRemoteScript`, `-AllowDirectOpenCodePort`) kontrollü açılır.

### 33. Kök Dizin, CI/Pre-commit ve Dokümantasyon Hizalaması
- **Ne buldum:** `.gitignore`'da olmasına rağmen kökte bozuk kişisel `versions.lock.json` ve boş `tools-lock.json` duruyordu; `docker-compose.langfuse.example.yml` kökte yetimdi; `.github/workflows/ci.yml` `checkout@v4`/`setup-node@v4` ve CJS `require()` kullanıyordu; aktif `docs/*.md` dosyalarında `v2.1`, `Node 26`, `15/15 test` ve taşınan `EKSIKLER-2026.md` / `CI-REMOTE.md` / `TRUSTED-SIGNING.md` kırık yolları kalmıştı.
- **Ne yaptım:**
  - **Silindi:** `versions.lock.json`, `tools-lock.json`.
  - **Taşındı:** `docker-compose.langfuse.example.yml` → `docs/decisions/docker-compose.langfuse.example.yml` (iç bağlantılar düzeltildi).
  - **Güncellendi:** `.github/workflows/ci.yml` (`checkout@v5`, `setup-node@v5`, Node `24` + `26` matrisi, saf ESM kontrolleri), `.pre-commit-config.yaml` (`ajan-lint` kancası), `src/bin/lint.mjs` (`jsconfig.json` + `tailnet-policy.example.json` eklendi), `README.md`, `CHANGELOG.md`, `docs/CHECKLIST.md`, `docs/BROWSER-DECISION.md`, `docs/TAILNET-ACL.md`, `docs/TELEFON-KURULUM.md`, `docs/RELEASE.md`, `docs/SANDBOX-TEST.md`, `docs/THREAT-MODEL.md`, `docs/BEHAVIOR-BASELINE.md`, `docs/CLOUD-API.md`, `docs/PROTOCOL-PIN.md`.
- **Neden:** Tek sürüm kaynağı (`VERSION=3.1.0`), sıfır kırık belge bağlantısı ve temiz kök dizin.
- **Riski ne:** Yok; tüm referanslar ve testler doğrulandı.


### 34. Cihaz Tanıma, `XBASEMX` Şahsi Base Laptop Kaydı (Max Erişim) ve Çift-PC Taşıma Otomasyonu
- **Ne buldum:** `apply.ps1` ve `BASLAT.cmd` profil verilmediğinde körü körüne `work` seçiyordu; profillerde cihaz donanımı/hostname/base kimliği (`machine.hostname`, `isBase`, `formFactor`, `model`, `osEdition`, `cpu`, `ramGb`, `gpu`, `tailscaleHost`) tanımlı değildi; kiti şahsi laptoptan iş PC'sine taşırken ikinci makineyi otomatik tanıyıp iki yönlü filo (`fleet.peers`) kuran bir kayıt akışı yoktu; `07-controlplane.ps1` yönetici yetkisi olmadan kullanıcı alanı kurulumunu (`control-plane\`, `bin\ajan-mcp.cmd`, DPAPI `control-token.txt`) ayıramıyordu.
- **Ne yaptım:**
  - `profiles/profile.schema.json`, `profiles/_defaults.json`, `src/lib/render.mjs`, `templates/AGENTS.md.tpl`: Sıfır-sır donanım/kimlik alanları (`hostname`, `formFactor`, `isBase`, `model`, `osEdition`, `cpu`, `ramGb`, `gpu`, `tailscaleHost`, `enrolledAt`) eklendi; ajan `AGENTS.md` içinde hangi makinede ve filo eşleriyle çalıştığını doğrudan bilir.
  - **`scripts/enroll-device.ps1`** oluşturuldu (PS 5.1, saf ASCII, sıfır sır): Mevcut PC'nin donanım/OS/RDP yeteneği/MAC/Chrome/Tailscale MagicDNS bilgilerini okuyup profil JSON'una 2-boşluklu temiz biçimde yazar, karşı profilin `fleet.peers` kaydını çift yönlü günceller ve `ajanctl render --all` + `doctor` çalıştırır.
  - **`detectProfileForHost()`** (`src/lib/config.mjs`), **`ajanctl detect`** (`src/bin/ajanctl.mjs`), **`Find-ProfileForHost`** (`scripts/lib.ps1`), `apply.ps1` ve `BASLAT.cmd` (5. menü seçeneği): Mevcut şahsi base laptop **`XBASEMX`** (`HUAWEI FLMH-XX`, Core Ultra 5 125H, 15.5 GB RAM, Win 11 Home, Chrome 159) **`personal`** olarak tam yetkiyle (`permissionMode: "max"`, `whatsapp.mode: "auto"`, `excludeTools: []`, `chrome-devtools-autoconnect`) kaydedildi; kit iş PC'sine taşındığında otomatik olarak yeni cihaz algılanır ve boş `work` profili önerilir.
  - `scripts/07-controlplane.ps1` (`-SkipTask` kullanıcı modu) ve `scripts/config-apply.ps1` (canlı `opencode reload`) eklendi; `XBASEMX` üzerinde canlı kurulum + doğrulama yapıldı.
- **Neden:** Kiti iki PC arasında sürtünmesiz taşıyabilmek, her PC'yi donanımına ve rolüne göre otomatik tanımak ve şahsi base laptopta maksimum erişimi güvenle ayağa kaldırmak.
- **Riski ne:** Profil dosyalarına hiçbir şifre/token/anahtar yazılmaz (yalnız donanım/hostname/MAC/MagicDNS); yönetici gerektiren sistem/servis/firewall adımları hâlâ açık UAC onayıyla çalışır.

---

# Faz 5 — İleri Seviye Sertleştirme, Güvenlik Telemetrisi, Canlı Problar ve Sıfır-Sır Aktarım (`v3.1.0` → `v3.2.0`)

> **Tarih:** 21 Aralık 2026  
> **Kapsam:** Canlı `XBASEMX` kurulumu ve derin denetimde yakalanan son gizli hatalar (`browse 0.5.1` ayrıştırma hatası, Windows `.cmd` shim `ENOENT`, Guardian DPAPI hex kör noktası, PowerShell Türkçe `tr-TR` regex sızıntıları, `.config\opencode` `.bak-*` kirliliği, `versions-lock` UTF-8 mojibake/BOM) + ileri seviye operasyon yetenekleri (Guardian katastrofik komut engeli & `guardian.jsonl` telemetrisi, `GET /v1/guardian`, 13. MCP aracı `guardian_events`, canlı OpenCode `/api/mcp` & bellek probları, v3.2 Mobil Komuta Merkezi, dual-port `443`+`8443` `pair.ps1 -IncludePanel`, sıfır-sır taşınabilir aktarım paketleyici `ajanctl bundle` / `scripts/export-kit.ps1`).

## Faz 5 Doğrulama Özeti (`v3.1.0` → `v3.2.0`)

| Denetim | Faz 4 Sonu (`3.1.0`) | Faz 5 Sonu (`3.2.0`) |
|---|---|---|
| `npm run lint` | `51 .mjs`, `26 .ps1` ASCII, `9 .json` | **`53 .mjs`, `27 .ps1` ASCII + `tr-TR` regex koruması, `9 .json`, `VERSION=3.2.0` PASS** |
| `node --test` | 115 / 115 PASS | **119 / 119 PASS** (+4 kapsamlı v3.2 testi) |
| `Invoke-Pester` | 18 / 18 PASS | **19 / 19 PASS** (+`pair -IncludePanel`, `export-kit`, `versions-lock` BOM-suz UTF-8) |
| OpenAPI 3.1 / MCP araç sayısı | 29 uç / 12 MCP aracı | **30 uç** (`GET /v1/guardian`) / **13 MCP aracı** (`guardian_events`) |
| `ajanctl doctor` | `ok: true` | **`ok: true` + `hostDetection` (`XBASEMX` → `personal`, `isBase: true`)** |

---

### 35. Guardian v3.2: Gerçek DPAPI Hex Redaksiyonu, Katastrofik Komut Blokajı ve Canlı Güvenlik Telemetrisi (`logs/guardian.jsonl`)
- **Ne buldum:** `templates/plugins/ajan-guardian.mjs.tpl` ve `src/lib/mcp-server.mjs` yalnızca sahte `AJAN-DPAPI-V1:` önekini maskeliyordu; gerçek Windows DPAPI hex bloğunu (`01000000[0-9a-fA-F]{192,}`), Tavily/Firecrawl/Perplexity/Slack/GitHub/AWS anahtarlarını, `secrets\env-*.txt` kasa dosyalarını ve `service.json` / `ConvertTo-SecureString` / `cmdkey` çağrılarını kaçırıyordu. Ayrıca `max` izin kipinde geri dönüşsüz disk/OS komutlarına (`Format-Volume`, `Clear-Disk`, `bcdedit`, `diskpart`, `vssadmin delete shadows`, `Remove-Item -Recurse C:\Windows`, `reg delete HKLM\SYSTEM`) karşı çalışma zamanı engeli ve engellenen olayların merkezi telemetrisi yoktu.
- **Ne yaptım:**
  - `templates/plugins/ajan-guardian.mjs.tpl`, `src/lib/redact.mjs` ve `src/lib/mcp-server.mjs`: Gerçek Windows DPAPI hex (`01000000...`) ve tam sağlayıcı anahtar kataloğu (`sk-or-v1-`, `sk-ant-`, `tvly-`, `fc-`, `pplx-`, `xox*-`, `gh*_`, `github_pat_`, `AKIA*`) tek standarda getirildi; `env-*.txt`, `service.json`, `ConvertTo-SecureString`, `SecureStringToBSTR`, `cmdkey`, `vaultcmd` engellendi.
  - Katman 2 (**`isCatastrophicCommand`**): Shell/PowerShell araçlarında geri dönüşsüz disk/OS/gölge kopya/kayıt defteri silme ve kapatma komutları `max` modda bile hard-block edilir.
  - Katman 7 (**`logs/guardian.jsonl`**) + yeni **`src/lib/guardian-log.mjs`** + **`GET /v1/guardian`** + **13. MCP aracı `guardian_events`** + **`ajanctl guardian`** + Prometheus **`ajan_guardian_events_total`**: Her güvenlik engeli ve redaksiyon sıfır sırla kaydedilir; CLI, OpenCode ajanı ve Mobil Komuta Merkezi'nden canlı izlenir.
- **Neden:** `max` erişimli şahsi/ofis PC'de bile felaket düzeyinde komut hatalarını ve gerçek DPAPI/anahtar sızıntılarını çalışma zamanında durdurup görünür kılmak.
- **Riski ne:** Testlerdeki sabit 12 MCP araç iddiaları (`server-b3`, `server-b4`, `v3-architecture`, `v31-modernization`) 13. araç `guardian_events` ile güncellendi. Katastrofik engeli geçici kapatmak gerekirse yalnızca plugin `overrides.blockCatastrophicCommands: false` ile bilinçli açılabilir.

### 36. Canlı `browse 0.5.1` Probu Düzeltmesi, OpenCode `/api/mcp` & Bellek Probları, v3.2 Mobil Komuta Merkezi
- **Ne buldum:** `src/lib/probes.mjs` yalnızca eski `/paired/i` metnini arıyordu; gerçek `@opencode/browse 0.5.1` (`XBASEMX`'te `Extension: connected`) çıktısında yanlışlıkla `ok: null, detail: 'bilinmiyor'` veriyordu ve Windows'ta npm `.cmd` shimi `execFile('browse')` ile `ENOENT` atıyordu. Ayrıca `/v1/status` canlı OpenCode MCP sunucu sağlığını (`/api/mcp`), `agentd` RSS/heap kullanımını ve makine kimliğini (`hostname`, `isBase`, `formFactor`) dönmüyordu.
- **Ne yaptım:**
  - `src/lib/probes.mjs`: Saf, testlenebilir **`parseBrowseStatus()`** (`Extension: connected`, `disconnected`, `Relay: running`, eski `paired`) + Windows `browse.exe`/`.cmd` çözücü, **`probeOpenCodeMcp()`** (`GET 127.0.0.1:<port>/api/mcp` bağlı/hatalı sunucu özetleri), **`collectProcessStats()`** (`rssMB`, `heapUsedMB`, `heapBudgetMB`) ve çoklu URL destekli **`parseTailscaleServeStatus()`** (`url` 443 + `panelUrl` 8443) eklendi.
  - `src/lib/server.mjs`, `src/lib/metrics.mjs`, `src/lib/openapi.mjs`: `/v1/status` artık `version`, `machine`, `guardian` özetini döner; `/metrics` `ajan_process_rss_bytes`, `ajan_process_heap_used_bytes`, `ajan_guardian_events_total` metriklerini verir (OpenAPI 30 uç paritesi).
  - `src/ui/panel.html` (**v3.2**): Üst çubukta cihaz kimliği (`XBASEMX [BASE]`), `v3.2.0` + `DB: SQLITE`, canlı `MCP`, `agentd RSS/Heap` ve `Guardian` hapları; **Guardian Güvenlik** akışı, tek tık **MCP 2025-11-25 Canlı Test** (batch `initialize`+`tools/list`), dual **443 + 8443** Serve butonları ve tek tık görev preset çipleri eklendi (sıfır `innerHTML`, sıkı CSP korundu).
- **Neden:** Telefondan ve `/durum` komutundan gerçek makine/MCP/Browse/bellek/güvenlik resmini tek bakışta sıfır yanlış alarmla görmek.
- **Riski ne:** Yok; tüm yeni alanlar geriye uyumludur.

### 37. PowerShell Türkçe Locale (`tr-TR`) Regex Koruması, Sıfır-Sır Aktarım Paketi (`export-kit.ps1` / `ajanctl bundle`) ve Operasyon Betikleri Yenilemesi
- **Ne buldum:** Tüm `.ps1` taramasında `apply.ps1`, `scripts/restore-drill.ps1` ve özellikle `scripts/tools-lock.ps1` içinde case-insensitive `-match`/`-replace` `[A-Z]` ve `(?i)api-key` kalıpları yakalandı — Türkçe (`tr-TR`) Windows'ta `I`/`i` katlama farkı nedeniyle `--API-KEY` maskelemesi atlanabiliyordu! Ayrıca `pair.ps1` yalnız 443 OpenCode Serve açıp 8443 `/panel` & `/mcp` Serve açmıyordu; `versions-lock.ps1` `lib.ps1` kullanmadığı için OpenCode'u bulamıyor, `winget` UTF-8 mojibake ve BOM üretiyordu ve ölü `bun` soruyordu; `config-apply.ps1` `.bak-*` yedeklerini canlı `.config\opencode\` içine yığıyordu; `inventory.ps1` GPU/pil/MAC/araç sürümü/DPAPI kasa denetimini içermiyordu; `chaos-drill.ps1` `Win32_Process.CommandLine` ve kurtarma sonrası SQLite/Audit doğrulaması yapmıyordu; `07-controlplane.ps1` yeni `PATH` sonrası OpenCode servisini yenilemiyordu.
- **Ne yaptım:**
  - **Türkçe locale koruması:** `apply.ps1`, `scripts/restore-drill.ps1`, `scripts/tools-lock.ps1` (CultureInvariant regex + tam anahtar önekleri) düzeltildi ve **`src/bin/lint.mjs`** içine otomatik **`tr-TR` regex kapısı** eklendi (bir daha kaçak olursa CI/lint anında yakalar).
  - **Sıfır-sır aktarım paketi:** **`ajanctl bundle`** + **`scripts/export-kit.ps1`** (`-Zip`) + **`BASLAT.cmd` [6]** — tüm log/yedek/sır/lock dosyalarını dışlayıp her metin dosyasında gerçek anahtar/DPAPI taraması yapar, `SHA256SUMS.txt` ve 3 adımlı `IS-PC-KURULUM.txt` rehberiyle iş PC'sine temiz aktarım paketi üretir.
  - **`pair.ps1`:** `-IncludePanel` (hem `443` OpenCode hem `8443` `/panel` & `/mcp` Tailscale Serve) + `-SyncProfile` (keşfedilen `*.ts.net` URL'sini otomatik profil ve filo peer'larına yazar).
  - **`scripts/versions-lock.ps1`:** `lib.ps1` (`Find-OpenCode`/`Find-Browse`/`Find-Chrome`), `[Console]::OutputEncoding = UTF8` mojibake düzeltmesi, ölü `bun` kaldırıldı, `chrome` + `windowsMcp` eklendi, UTF-8 BOM'suz yazım.
  - **`scripts/inventory.ps1` (schema v2):** `hardware` (formFactor, GPU, pil/AC), `network` (aktif MAC'ler), `tools` (Node/OpenCode/uv/browse/Chrome), `tailnet` (MagicDNS + Serve URL'leri), `vault` (yalnız şifreleme bool'ları, sıfır sır), UTF-8 BOM'suz.
  - **`scripts/chaos-drill.ps1` (schema v2):** `Win32_Process.CommandLine -like '*agentd.mjs*'` PID doğrulaması, hızlı `ScheduledTask-RestartCount` vs `Watchdog` ayrımı ve kurtarma sonrası SQLite + `/v1/audit` zincir doğrulaması.
  - **`scripts/config-apply.ps1`, `03-tools.ps1`, `07-controlplane.ps1`:** Yedekler `%LOCALAPPDATA%\<agentRootName>\backups\opencode-<stamp>\` altına taşınır (eski `.bak-*` kalıntıları da temizlenir); çift `browse.cmd`/`browse.exe` çakışması uyarılır; yeni `PATH` eklendiğinde OpenCode servisi temizce yenilenir.
- **Neden:** Şahsi base laptoptan iş PC'sine sıfır sürtünme ve sıfır sır riskiyle geçiş, Türkçe Windows'ta %100 deterministik güvenlik maskelemesi ve kurumsal düzey gözlemlenebilirlik.
- **Riski ne:** Yok; tüm mevcut bayraklar geriye uyumludur. `BASLAT.cmd` seçeneği 5'ten 6'ya çıktı.

### 38. Canlı `XBASEMX` Kurulumunda Yakalanan `01-connectivity.ps1` `Write-Host -f` Hatası Düzeltildi
- **Ne buldum:** `scripts/01-connectivity.ps1:243` satırındaki `Write-Host "5) BG ... {0} ..." -f $ocPort` ifadesinde parantez eksikti; Windows PowerShell 5.1 `-f` operatörünü `-ForegroundColor` parametresi sanarak `Cannot convert value "28894" to type "System.ConsoleColor"` hatası verdi (SSH ve firewall kuralları tamamlandıktan hemen sonra son özet satırında).
- **Ne yaptım:** `scripts/01-connectivity.ps1:243` parantez içine alındı (`Write-Host ("..." -f $ocPort)`), tüm `.ps1` dosyaları tarandı (başka örnek yok) ve **`src/bin/lint.mjs`** içine otomatik **`write-host-f`** kapısı eklendi.
- **Neden:** Aynı hatanın hem bu cihazda tekrar çalıştırmada hem de iş PC kurulumunda oluşmasını kalıcı olarak engellemek.
- **Riski ne:** Yok.

### 39. `apply.ps1` `Tee-Object` Daemon Pipe Kilitlenmesi Düzeltildi
- **Ne buldum:** Canlı `XBASEMX` kurulumunda `02-opencode.ps1` `13:48:57`'de tamamen bitip çıkış yaptığı hâlde (`opencode.log` transcript end), `apply.ps1:208` içindeki `& powershell.exe @stepArgs 2>&1 | Tee-Object` satırı, `opencode-cli.exe` arka plan servisi stdout pipe tutamacını miras aldığı için EOF bekleyerek kilitlendi.
- **Ne yaptım:** `apply.ps1:208` içindeki `| Tee-Object` kaldırıldı; her adım betiği zaten kendi `Start-KitTranscript` dosyasını (`logs\<step>.log`) eksiksiz yazdığı için `apply.ps1` artık yalnızca adım betiğinin çıkış kodunu bekler.
- **Neden:** `opencode` / `controlplane` / `system` gibi kalıcı servis başlatan adımların hem bu cihazda hem iş PC'de asla askıda kalmaması için.
- **Riski ne:** Yok; loglar her adımın kendi `logs\<step>.log` dosyasına yazılmaya devam eder.

### 40. Canlı OpenCode `v2.6.6` Düzeltmeleri: Guardian Dizin Paketi ve MCP Mutlak İkili Yolları
- **Ne buldum:** Telefon OpenCode Mobile'dan `XBASEMX`'e bağlandığında `opencode.log` içinde iki gerçek çalışma zamanı uyarısı görüldü: (1) OpenCode `v2.6.6` `"plugins": ["./plugins/ajan-guardian.mjs"]` için `"configured plugin path must be a directory"` uyarısı veriyordu; (2) OpenCode Desktop eski Explorer `PATH` ortamıyla servisi başlattığı için çıplak `"uvx"` ve `"ajan-mcp"` komutları `not recognized` hatası alıyordu (`browse` ve `chrome_devtools` mutlak/sistem yolunda olduğu için çalışıyordu).
- **Ne yaptım:**
  - Guardian eklentisi OpenCode v2.6+ paket dizini standardına geçirildi: `templates/plugins/ajan-guardian.package.json.tpl` + `templates/manifest.json` → `opencode/plugins/ajan-guardian/{package.json,index.mjs}` ve `render.mjs` → `"plugins": ["./plugins/ajan-guardian"]`.
  - `scripts/config-apply.ps1`: Taşınabilir `rendered/` dosyalarını bozmadan, canlı `%USERPROFILE%\.config\opencode\opencode.jsonc` hedefine yazarken makineye özel gerçek `uvx.exe` ve `node.exe + control-plane\lib\mcp-server.mjs` mutlak yollarını otomatik yerleştirir ve eski tek-dosya `plugins\ajan-guardian.mjs` kalıntısını yedek klasörüne taşır.
- **Neden:** Telefondan bağlanıldığında `ajan` (13 araç), `windows` (21 araç), `browse` (26 araç) ve `chrome_devtools` (38 araç) MCP sunucularının ve Guardian eklentisinin her iki PC'de de sıfır `PATH`/dizin uyarısıyla kesin bağlanması için.
- **Riski ne:** Yok; `rendered/` dosyaları makine bağımsız kalır, mutlak yollar yalnız hedef makinedeki `config-apply.ps1` adımında çözülür.

### 41. OpenCode `v2.6.6` `/api/mcp` Zarf Ayrıştırıcısı (`parseOpenCodeMcpPayload`)
- **Ne buldum:** OpenCode `v2.6.6` `/api/mcp` yanıtını `{ location, data: [{ name, status: { status: "connected" } }] }` zarfında dönüyor; `probes.mjs` bunu düz nesne sanıp `0/2 bagli (location/data: unknown)` raporluyordu.
- **Ne yaptım:** `src/lib/probes.mjs` içine hem `v2.6.6` dizi zarfını hem eski nesne haritasını destekleyen **`parseOpenCodeMcpPayload()`** eklendi ve `v32-sovereign.test.mjs` ile test edildi.
- **Neden:** `/v1/status` ve Mobil Komuta Merkezi'nde canlı `MCP: 4/4 bagli` durumunun doğru görünmesi için.
- **Riski ne:** Yok.

### 42. İş PC Aktarım Paketi Eksiksiz Hâle Getirildi (UTF-8 Mojibake, RustDesk İmzalı MSI, İlk-Kurulum MCP Yolu, `pair.ps1 -QrImage`)
- **Ne buldum:** Aktarım ZIP denetiminde iş PC kurulumunu etkileyecek 5 somut eksik/hata yakalandı: (1) `enroll-device.ps1` `Write-PrettyJsonFile` Node stdout'unu PowerShell 5.1 konsol kod sayfasıyla yakaladığı için `profiles/work.json` ve `personal.json` içindeki Türkçe zamanlama metinlerini bozmuştu (`okunmamış` → mojibake); (2) `01-connectivity.ps1` `winget RustDesk.RustDesk` bulunamayınca RustDesk kurulumunu atlıyordu; (3) yeni PC'de `apply.ps1` `config` adımını `tools`/`controlplane`'den önce koştuğu için canlı `opencode.jsonc` ilk seferde `uvx`/`ajan-mcp` mutlak yolunu alamıyordu; (4) `pair.ps1` yalnızca koyu-tema terminal QR'ı basıyordu (iPhone kamerada okunması zor); (5) `AjanTransfer` klasöründe 6 eski ara paket birikmişti.
- **Ne yaptım:**
  - `scripts/enroll-device.ps1`: Node artık doğrudan hedef dosyaya UTF-8 yazar (zero-mojibake) ve `isBase` değerini `displayName`'de korur; `profiles/work.json` ve `personal.json` Türkçe UTF-8 metinleri onarıldı.
  - `scripts/01-connectivity.ps1`: `winget` başarısız olursa resmi GitHub Releases (`rustdesk/rustdesk`) `x86_64.msi` paketini indirir, `Get-AuthenticodeSignature` `Valid` dijital imza doğrulamasıyla sessiz kurar.
  - `scripts/03-tools.ps1` & `scripts/07-controlplane.ps1`: Kurulum sonrası `config-apply.ps1 -Unattended` tetiklenerek yeni PC'de ilk seferde `uvx.exe` ve `node.exe + mcp-server.mjs` mutlak yolları canlı `opencode.jsonc`'ye işlenir.
  - `pair.ps1` & `BASLAT.cmd [3]`: Dahili **`-QrImage`** desteği eklendi (net siyah-beyaz PNG QR görseli otomatik açılır); `IS-PC-KURULUM.txt` 4 adımlı eksiksiz rehberle güncellendi.
- **Neden:** İş PC'ye taşınacak tek ZIP dosyasının sıfır sürtünme, sıfır mojibake ve tam otomatik ilk kurulumla çalışması için.
- **Riski ne:** Yok; RustDesk MSI yalnız dijital imzası `Valid` ise kurulur.


### 43. Final Kit Tamamlama, Watchdog `8443` Panel Onarımı, `tools-lock` Windows `.cmd` Çözümü ve `D:\COMPUTERUSEAGENT` Ana Klasör Geçişi
- **Ne buldum:** Son paket/ZIP derin denetiminde 7 gerçek eksik daha tespit edildi: (1) `runtime/agent-watchdog.ps1` yalnız `443` OpenCode Serve rotasını onarıyor, `8443` `/panel` Tailscale Serve rotasını izlemiyor ve `browse` kontrolünde `tr-TR` locale-duyarlı `-match` + `.ps1` shim riski taşıyordu; (2) `scripts/tools-lock.ps1` `Resolve-Executable` Windows PS 5.1'de `npx` için `npx.ps1` döndürdüğü için `chrome_devtools` MCP sondası `not a valid application for this OS platform` hatasıyla başarısız oluyordu; (3) `scripts/06-verify.ps1` `/v1/status` için `3s` zaman aşımı soğuk probe'da kesilebiliyor, `/v1/guardian` ve `probes.opencodeMcp` kontrolünü yapmıyor ve `tools-lock.json` dosyasını taşınabilir kiti kirletmeden `%LOCALAPPDATA%\AjanInfra\` altında aramıyordu; (4) `scripts/04-research.ps1` yeni DPAPI anahtarı kaydettikten sonra çalışan `ControlPlane` görevini yenilemiyordu; (5) `BASLAT.cmd` içinde Yeni İş PC için tek tıkla `[7]` (`enroll work -MaxAccess` + `apply work`) akışı yoktu; (6) `ajanctl bundle` / `export-kit.ps1` içinde `transfer/` dizini dışlanmadığı için ana klasör içinde transfer ZIP saklamak mümkün değildi; (7) aktif belgelerde (`ARCHITECTURE.md`, `CHECKLIST.md`, `BEHAVIOR-BASELINE.md`, `BROWSER-DECISION.md`, `TAILNET-ACL.md`, `SANDBOX-TEST.md`, `templates/AGENTS.md.tpl`) eski `plugins/ajan-guardian.mjs` / `v3.1` referansları kalmıştı.
- **Ne yaptım:**
  - `runtime/agent-watchdog.ps1`: `8443` Panel Tailscale Serve (`state\tailscale-serve-panel-expected.txt`) kendi kendine onarımı eklendi; `browse` araması `.exe/.cmd` öncelikli ve `CultureInvariant` regex ile güvenli hâle getirildi.
  - `scripts/tools-lock.ps1`: `Resolve-Executable` `.exe/.cmd/.bat/.com` önceliği ve `.local\bin` / `%APPDATA%\npm` / `ProgramFiles\nodejs` taraması eklendi; `.cmd` için `cmd.exe /d /c`, `.ps1` için `powershell.exe -File` sarmalayıcısı eklendi (`chrome_devtools` artık Windows'ta hatasız sondalanır).
  - `scripts/06-verify.ps1`: Canlı `/v1/status` zaman aşımı `10s`, `/mcp` `8s` yapıldı; `probes.opencodeMcp` (`4/4`) + `/v1/guardian` canlı kontrolü + `OPENROUTER_API_KEY` zorunlu DPAPI kontrolü + `%LOCALAPPDATA%\AjanInfra\tools-lock.json` öncelikli arama eklendi.
  - `scripts/04-research.ps1`, `07-controlplane.ps1`, `01-connectivity.ps1`: Anahtar kaydı sonrası `ControlPlane` otomatik yenileme, `/v1/guardian` uç özeti ve `pair.ps1 -QrImage` + SSH `administrators_authorized_keys` kılavuzu eklendi.
  - `src/bin/ajanctl.mjs`, `scripts/export-kit.ps1`, `BASLAT.cmd`: `'transfer'` klasörü `BUNDLE_SKIP_DIRS` içine eklendi; `export-kit.ps1` içine `-ZipOnly`, otomatik ZIP girişi/sıfır-sır doğrulaması ve `.zip.sha256` çıktısı eklendi; `BASLAT.cmd`'ye **`[7]` Tek tıkla Yeni İş PC tam kurulumu** eklendi.
  - Tüm aktif belgeler ve `templates/AGENTS.md.tpl` `v3.2` + `plugins/ajan-guardian/` yapısına eşitlendi; tüm ana kit **`D:\COMPUTERUSEAGENT`** klasörüne aynalandı, `%LOCALAPPDATA%\AjanInfra\kit-root.txt` güncellendi ve son sıfır-sır İş PC ZIP'i `D:\COMPUTERUSEAGENT\transfer\AJAN-ALTYAPI-KITI-v3.2.0-IS-PC.zip` olarak üretilip doğrulandı.
- **Neden:** Tüm ana dosyaların tek, OneDrive dışı, temiz ve kalıcı merkezde (`D:\COMPUTERUSEAGENT`) toplanması ve İş PC'ye gidecek ZIP'in hiçbir eksik/uyarı barındırmadan tek tıkla kurulabilmesi için.
- **Riski ne:** Yok; `rendered/` yeniden üretildi, tüm `lint` / `node --test` / `doctor` / `Invoke-Pester` ve canlı `06-verify.ps1` kapıları `D:\COMPUTERUSEAGENT` üzerinden yeşille doğrulandı.
