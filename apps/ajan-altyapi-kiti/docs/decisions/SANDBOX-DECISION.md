# Sandbox Kararı (AA1) – MXC vs OpenSandbox vs E2B/Daytona

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 AA1 (L3/U1 ile ilişkili; ADR-01 iki-rejim kararı) · **Durum:** KARAR ÖNERİSİ — bu dosya hiçbir sandbox kurmadı, hiçbir işi sandbox altına almadı; `scripts/mxc-pilot.ps1`'in audit/enforce kapısı olduğu gibi durur.
> **İlgili kanıtlar:** `scripts/mxc-pilot.ps1` (audit varsayılanlı pilot kapısı), `docs/WORKSPACE-PILOT.md` (U2: iş sınıfı → oturum tablosu).

## 1. Bağlam

L3'ün sorusu "komut/kurulum işleri nerede koşacak?"dır. ADR-01 cevabı iki rejime böler: WhatsApp/Chrome insan oturumunda kalır; kod/dosya işleri izole oturuma gider. Bu dosya o izole kolun **hangi teknolojiyle** sağlanacağını karşılaştırır — rejim ayrımını değiştirmez.

Kitte hazır olan kapı: `scripts/mxc-pilot.ps1`

- Varsayılan `-Mode audit` (öğrenme modu): MXC varsa politika şablonunu üretir (`<agentRoot>\mxc\policy.example.json`, varsa üzerine yazmaz), yoksa "MXC yok" raporu verir.
- `-Mode enforce` yalnız `-Force` ile **ve** MXC gerçekten varsa çalışır (`policy.enforce.json`, varsayılanlar deny); MXC yoksa ya da `-Force` yoksa enforce uygulanmaz ve sebebi raporlanır.
- Hiçbir modda hiçbir iş/süreç MXC altına alınıp sandbox'lanmaz; gerçek pilot koşumu (1 pilot iş + ihlal logu, U1 kabulü) ayrı, onaylı bir adımdır.

## 2. Karşılaştırma tablosu

| Boyut | MXC (Microsoft Execution Containers) | OpenSandbox (AAIF) | E2B (bulut) | Daytona (bulut) |
|---|---|---|---|---|
| Tür / dağıtım | Microsoft'un Windows-native execution-container katmanı; **7 Eki 2026'da GA** (U1 kaydı) | AAIF projesi; **self-host** edilen sandbox platformu | Yönetilen bulut sandbox hizmeti (mikroVM tabanlı, API üzerinden sıfırdan ortam) | Bulut geliştirme/sandbox ortamı |
| Windows uygunluğu | **Birinci sınıf** — bu kitin hedef platformu Windows 11; politika/izin modeli Windows üzerinde tanımlı | Öncelikle Linux/container dünyasına dönük self-host modeli; Windows iş yükünde ek uyum katmanı gerekir | Bulut tarafında Linux ortamı sunar; Windows masaüstü/Chrome işlerine uygun değildir | Bulut tarafında ortama dönük; Windows masaüstü işlerine uygun değildir |
| Yerel kod işleri | Kod/dosya/komut işleri ajanın kendi makinesinde, politika altında koşabilir (bkz. §3 audit→enforce yolu) | Yerel makinede self-host ayrı bir sunucu/ihtiyaç demek; bu kitin ince-istemci ilkesiyle (yerel kaynak tüketimini düşük tut) gerilimli | Kod buluta gider; yerel dosya/sır sınırı API anahtarı ve ağ üzerinden yönetilir | Kod buluta gider; aynı sınır notu |
| Lisans / kaynak durumu | Microsoft bileşeni; koşulları Microsoft'un MXC dağıtım şartlarına tabi (bu dosyada lisans iddiası yapılmaz) | **Apache-2.0** (AA1 kaydı: AAIF, self-host, Apache-2.0) — kaynak + kendi altyapında çalıştırma | Ticari bulut hizmeti; şartlar sağlayıcıya tabi | **Haz 2026'da kapalı kaynak / arşive alındı** (AA1 kaydı) — yeni bağımlılık için uygun değil |
| Politika / egress kontrolü | Dosya sistemi + ağ politikası (bizde taslak hazır: write yalnız agentRoot+reportDir, net yalnız TCP 443; enforce'da varsayılan deny) | Self-host'ta egress/politika tamamen operatörde; kurulum + bakım yükü bizde | Politika sağlayıcı API'si kadar; dışa çıkış ve veri sınırı sözleşme/kullanımla tanımlanır | Aynı; ayrıca arşiv durumu nedeniyle yol haritası belirsizliği |
| Bu kitteki hazırlık | **Hazır kapı var:** `mxc-pilot.ps1` audit→enforce akışı + politika şablonları (şema EXAMPLE/taslak notuyla) | Sıfır — kurulum, imaj, ağ tasarımı ayrıca gerekir | Sıfır — hesap, anahtar, maliyet ve veri politikası kararı ayrıca gerekir | Sıfır ve **istenmiyor** (§3) |
| Bilinen riskler / olgunluk notları | Intune yönetimi henüz yok; microVM backend deneysel; backend'ler arası uygulama farkı var (U1 kaydı) — bu yüzden geçiş audit'ten başlar (§3) | Genç AAIF projesi; Windows tarafında kanıtımız yok, izleme kaydı (§4) | Yönetilen rahatlık karşılığında sürekli maliyet + verinin makine dışına çıkması; WhatsApp/Chrome insan oturumu işlerine zaten uygun değil | Kapalı kaynak/arşiv: tedarikçi riski ve sürdürülebilirlik riski yüksek |
| Kilitlenme (lock-in) | Windows'a bağlı — ama kit zaten Windows'a bağlı; politika dosyaları bizde ve taşınabilir yazılı durumda | Düşük (Apache-2.0, self-host) | Yüksek (sağlayıcı API'sine bağımlılık) | Yüksek + arşiv riski |
| Rol önerisi | **Yerel kod/dosya/komut işlerinin birincil yolu** | Sıfırdan (Linux) ortam gereken kolun **ilk adayı** (§4 tetikleyicisi) | Yalnız yönetilen bulut esnekliği açıkça gerekirse ve veri politikası onaylanırsa (§4) | **Bağımlılık yok** — kullanılmaz |

## 3. Karar önerisi

1. **Yerel kod işleri MXC'de, audit → enforce sırasıyla.** Bu makinede MXC bulunana kadar mevcut rejim sürer (ayrı standart kullanıcı pilotu, `docs/WORKSPACE-PILOT.md` §4); MXC bulunduğunda önce audit modu koşulur, ihlal logu gözden geçirilir, sonra enforce yalnız `-Force` ile pilot işte açılır. WhatsApp/Chrome insan oturumunda kalmaya devam eder (ADR-01 değişmez) — MXC, masaüstü otomasyonunun yerine geçmez.
2. **Bulut/sıfırdan ortam sandbox'ı yalnız "sıfırdan ortam gerekir" durumunda devreye girer** ve ilk aday **OpenSandbox (self-host, Apache-2.0)**'dır: verimiz makineden/dışarı çıkmadan, kendi altyapımızda ephemeral ortam açar. E2B ancak "self-host ile uğraşamayız, yönetilen hizmet şart" denip veri/maliyet politikası ayrıca onaylanırsa değerlendirilir.
3. **Daytona bağımlılığı yok.** Haz 2026 kapalı-kaynak/arşiv notu nedeniyle Daytona ne yerel ne bulut kolunda aday değildir; mevcut hiçbir iş ona bağlanmaz.

Bu öneri AA1 kabulünün karşılığıdır: *karar tablosu dosyada; yerel kod işleri MXC; bulutta sıfırdan ortam gerekirse OpenSandbox; Daytona bağımlılığı yok.*

## 4. Tetikleyiciler

| Karar kolu | Tetikleyici (ne olunca bu kola geçilir/değerlendirilir) | İlk adım |
|---|---|---|
| MXC audit → enforce | Bu makinede `mxc` gerçekten bulunuyor (pilot scripti VAR diyor) **ve** audit koşumu + 1 pilot işin ihlal logu gözden geçirildi (U1 kabulü) | `.\scripts\mxc-pilot.ps1 -Mode audit -Unattended` → politika gözden geçirme → onaylı pilot iş |
| MXC varsayılanının yeniden gözden geçirilmesi | MXC backend'leri arası davranış farkı pilotu bozarsa, Intune yönetimi çıkarsa/çıkmazsa, ya da MXC şeması taslak şablonumuzdan ayrılırsa (§2 risk satırı) | Bu dosyaya sonuç işlenir; gerekirse ADR ile kol değişir — sessizce eski rejime dönülmez |
| OpenSandbox değerlendirmesi | Sıfırdan temiz (tercihen Linux/imaj tabanlı) ephemeral ortam ihtiyacı doğarsa: örn. bilinmeyen kodu taze ortamda koşma, CI-benzeri tek kullanımlık koşum, eval sandbox'ı (AA5 ile ilişkili) | Ayrı bir fizibilite maddesi açılır: self-host kurulumu + egress tasarımı + maliyet; bu dosyanın tablosu güncellenir |
| E2B değerlendirmesi | Self-host açıkça reddedilir ve yönetilen bulut esnekliği şart koşulur; kodun/sırların makine dışına çıkış politikası ayrıca onaylanır | Hesap/anahtar/maliyet incelemesi; veri politikası kararı olmadan anahtar girilmez |
| Daytona | **Tetikleyici yok.** Arşiv/kapalı-kaynak durumu değişse bile bu kitte bağımlılık kurulmaz; yalnız izleme notu tutulur | Yok |

Kaynak notu: GA tarihi, Intune/backend notları ve Daytona arşiv notu bu kitin kendi denetim kayıtlarındandır (`EKSIKLER-2026.md` U1 satırı, AA1 satırı ve Bölüm 5 kaynakları: MXC GA + Agent Workspace duyurusu, `learn.microsoft.com/.../mxc`, OpenSandbox AAIF kaydı). Bu dosya yeni ürün araştırması yapmaz; karar, o kayıtların kitimize uygulanışıdır.
