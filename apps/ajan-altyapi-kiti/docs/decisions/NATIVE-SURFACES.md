# Windows Yerleşik Ajan Yüzeyleri (K4) – Çakışma / Ortak Çalışma Analizi

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 K4 (Copilot Actions, Agent Connectors, dosya gezgini MCP) · **Bağlı kararlar:** ADR-01 (iki rejim), ADR-09 (bir yüzeyde tek ajan), `docs/ODR-SPIKE.md` (U3 kanıtı), `docs/BROWSER-DECISION.md` §1 (Gemini çakışma kuralı).
> **Durum:** Analiz + sınır kararıdır; bu belgede hiçbir yerleşik yüzey kurulmadı/açılmadı. Bu makinede `odr.exe` yok (ODR-SPIKE §1) — "yüzey belgelerde var" ≠ "bu makinede çalışır durumda".

## 1. Yüzeyler ve bizdeki karşılıkları

| Yerleşik yüzey | Ne iddia ediyor | Bizdeki mevcut yol | Çakışma biçimi |
|---|---|---|---|
| **Agent Connectors / ODR yerleşik connector'ler** (`odr.exe`, contained MCP) | MCP sunucusunu OS'e kaydetme, ayrı ajan oturumunda izole koşturma, host başına capability onayı | OpenCode config'inde elle stdio kaydı (`windows-mcp`, Browse) | Aynı sunucuyu iki host (OpenCode stdio + ODR) çalıştırırsa çift süreç, çift araç listesi, çift denetim hattı olur. Ayrıca contained sunucu insan oturumundaki pencere/Chrome profilini göremez (ODR-SPIKE §2/§4) |
| **Copilot Actions (pencerede)** | Copilot'un aynı masaüstü/pencere üzerinde tıklama-yazma eylemleri | `windows-mcp` (`Snapshot`/`Click`/`Type`/…) + V1 karantina + V2 araç sınıfı matrisi | Aynı pencere/masaüstünde iki ajan = odak, imleç ve form adımlarında yarış (Gemini auto browse çakışmasının masaüstü karşılığı; BROWSER-DECISION §1) |
| **File Explorer MCP** | Dosya gezgini bağlamını MCP host'una açma (listeleme/arama adayları) | `windows_FileSystem` / PowerShell / `Snapshot` ile gezgin sürme | Düşük: okuma ağırlıklı dosyada çakışma yerine devir adayı; ama Explorer insan oturumundadır, ADR-01 sınırı değişmez |

## 2. Devredilebilecek işler (adaylar — kurulum değil, spike sırası)

| İş | Aday yüzey | Gerekçe | Koşul |
|---|---|---|---|
| Dosya listeleme / salt-okunur arama (insan oturumundaki klasörler) | File Explorer MCP | Ekran görüntüsü + gezinme token'ı yerine doğrudan liste; `read` sınıfında | Host entegrasyonu bu makinede kanıtlanır (ODR/Explorer MCP yoklaması artefaktı); dönen içerik yine güvenilmeyen sayılır → V1 karantina çıkarımı uygulanır |
| Bildirim gösterme (toast) | Yerleşik bildirim yüzeyi | Gösterme işi risksizdir; karar bizde kalır | **Bildirme kararı** (hangi olay, hangi kanal, eskalasyon — S4) agentd'de kalır; yüzey yalnız gösterir. Kanıt/audit agentd logunda tutulur, toast kanıt sayılmaz |
| Takvim okuma (salt-okunur) | Yerleşik connector (varsa) | `read` sınıfı; ekran sürme gerekmez | Connector bu makinede yoksa aday olarak kalır; içerik V1'den geçer, ajana yazdırma yapılmaz |

Devretme kuralı: **görev bütünüyle devredilir, parçalı eşzamanlı çalışma yapılmaz.** Devredilen işte bizim ajan o yüzeye (`windows-mcp` ile aynı pencereye, Browse ile aynı profile) müdahale etmez.

## 3. Bizde kalması gerekenler (devredilemez)

| İş | Neden bizde kalır |
|---|---|
| WhatsApp Web okuma/yazma/gönderme | V2 `send` matrisi (hedefi ekrandan doğrulama + özet onay), profil politikası (`auto`/`draft`/`readonly`), ekran görüntüsü kanıtı ve F4 pano protokolü bizim `windows-mcp` + skill akışımızda tanımlı; yerleşik yüzey bu kontrolleri sunmuyor. Ayrıca ADR-01: WhatsApp insan oturumunda, bizim ajanımızla |
| Chrome otomasyonu (Browse, WebMCP, form/okuma) | ADR-09 tek-ajan kuralı + golden görev kanıtı (`docs/GOLDEN-TASKS.md`) bizim hatta. Copilot/Gemini aynı profilde eşzamanlı çalışmaz |
| PowerShell, kurulum, sistem ayarları, silme/ödeme/toplu değişiklik (`destructive`) | Onay kartı (ne/kime/tutar/geri alınabilir mi), kill switch ve audit bizim kontrol düzleminde; contained/yapılandırılmış yüzey yükseltilmiş oturum eylemini zaten üstlenemez (ODR-SPIKE §4) |
| MCP sunucularımızın contained ODR kaydı | U3 kararı sürer: `windows-mcp`/Browse insan oturumunu sürmek zorunda; contained aday ancak oturum-bağımsız sunuculardır (örn. ileride `agentd` MCP sarmalayıcısı). Yeniden açma koşulu ODR-SPIKE §4'te |

## 4. Çift-ajan kuralı (ADR-09 ile bağlantı)

ADR-09'daki "aynı Chrome profilinde iki ajan aynı anda çalışmaz" kuralı bu belgeyle masaüstü yüzeylerine genişletilir:

1. **Bir yüzeyde tek sorumlu ajan.** Bir pencere/masaüstü/profile hangi ajan (bizim operator, Copilot Actions, Gemini auto browse, yerleşik connector) görevdeyse diğeri o yüzeye dokunmaz. Sıra, görev üzerinden devredilir; profil/pencere paylaşımı = oturum paylaşımıdır, sekme/pencere bazlı "biri buraya, öteki oraya" ayrımı yapılmaz.
2. **Hassas işte tek onay sorumlusu.** Bizim hatta V2 matrisi (özet onay / onay kartı) geçerlidir. İş bütünüyle yerleşik yüzeye devredildiyse onayları o yüzey verir ve bizim ajan o işin yüzeyinden tamamen çekilir (BROWSER-DECISION §1 ile aynı ilke).
3. **Şüphede dur.** Odak/imleç kendiliğinden değişiyorsa veya başka ajanın aktif olduğu sanılıyorsa ajan durup bildirir: "İnsan müdahalesi gerek: yüzeyde başka ajan aktif olabilir".

## 5. Sonuç

- **Şimdilik kurulum yok.** Devredilebilecek işler §2'de aday olarak kayıtlıdır; hiçbiri bu makinede kanıtlanmış değildir (`odr.exe` yok, Explorer MCP host entegrasyonu ölçülmedi).
- **Tetikleyiciler:** (a) `odr.exe` bu makinede belirir ve `odr mcp list` çalışırsa, (b) File Explorer MCP'nin bir host üzerinden salt-okunur listeleme verdiği kanıtlanırsa, (c) Copilot Actions'ın onay + kanıt modeli V2 matrisine eşlenebilirse — biri oluşursa ilgili iş için ayrı spike açılır, bu belgeye tarih + kanıt yolu işlenir.
- **Kabul eşlemesi (K4):** entegrasyon/çakışma analizi = bu dosya ✅ · bildirim/dosya/takvim devir adayları = §2 ✅ (kurulum değil, aday kaydı — koşulsuz devir bu makinede kanıt olmadan yapılmaz).
