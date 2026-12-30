# WebMCP Saha Testi Koşu Planı (O1 / O4 / X1 hazırlığı) – 21 Aralık 2026

> **Durum:** HAZIRLIK PAKETİ (Tur 3) – bu turda **gerçek saha koşumu yapılmadı** (tarayıcı yok). Bu belge koşunun nasıl yapılacağını, hangi sitelerde, hangi kontrollerle ve hangi kanıt şablonuyla yapılacağını sabitler. Adım adım DevTools uygulaması `docs/WEBMCP-TEST.md` (§3–§5); bu belge onun koşu planı ve artefakt şablonu katmanıdır. Birincil yol hâlâ OpenCode Browse (ADR-09, `docs/BROWSER-DECISION.md`); WebMCP ikincil doğrulama yoludur (O4).

## 1. Önkoşul: Chrome 149+ doğrulama

Koşudan önce, her koşu gününde:

| # | Adım | Kayıt |
|---|---|---|
| 1 | Chrome'u test profiliyle aç; `chrome://version` adresine git | **Yalnız sürüm numarasını** (örn. `149.x`) yaz; profil yolu / kullanıcı adı içeren satırı artefakta kopyalama |
| 2 | Sürüm ≥ 149 mı? Kanala bak (stable/beta vb.) | Sürüm: ___ · Kanal: ___ · ≥149: evet/hayır |
| 3 | Sürüm < 149 ise koşuyu dur; güncelleme sonrası yeniden başla (sessiz geçme) | Sonuç: `test edilemedi – sürüm <149` |
| 4 | Test sayfasında DevTools Console'da: `Boolean(document.modelContext)` | Eski `navigator.modelContext`'e bakma (API adı 21 Tem 2026'da değişti; `docs/WEBMCP-TEST.md` §1) |
| 5 | `document.modelContext` yoksa: §3 origin trial durumu + sürüm kaydını birlikte kontrol et, nedeni yaz | `test edilemedi – trial yok/sona ermiş` veya `sürüm` |

## 2. Test siteleri listesi

Bu tablodaki hiçbir satır "WebMCP uyumlu" diye peşinen kanıtlanmış sayılmaz; uyum her koşuda §4 kontrolleriyle **ölçülür**. URL'ler koşu anında resmi dokümantasyondan/kayıttan alınarak doldurulur; bu belgeye uydurma demo adresi yazılmaz.

| # | Tür | Site / origin | Trial token gerekli mi | Beklenen kayıt | Koşu notu |
|---|---|---|---|---|---|
| S1 | WebMCP uyumu bilinen örnek (resmi) | Chrome WebMCP dokümanındaki resmi demo/örnek sayfa – koşu anında dokümandan alınır (kaynak: `EKSIKLER-2026.md` Bölüm III Chrome kaynakları: developer.chrome.com WebMCP dokümanı) | Demo sayfasında tanımlıysa evet | Sayfanın kaydettiği araç listesi görünür | Birincil saha sitesi; URL ve docs'tan alındığı tarih koşu kaydına yazılır |
| S2 | WebMCP uyumu bilinen / kendi test sayfamız | Origin trial token'lı test sayfası (seyahat/rezervasyon benzeri akışın test kopyası, gerçek hesap yok – O4) | **Evet** (§3 – site sahibi tanımlar) | En az 1 `read` sınıfı araç kaydı | Token site sahibinin işidir; kullanıcı hesabı/ödeme içeren sayfa kullanılmaz |
| S3 | Genel site (negatif kontrol) | `https://example.com` | Hayır | WebMCP kaydı **beklenmez** | Amaç: kayıtsız sayfada sahte "kayıt var" üretmemek; C1 bu sitede `hayır` bekler |
| S4 | Genel site (negatif kontrol 2) | Koşu günü açılan, WebMCP kaydı beklenmeyen 1 genel site | Hayır | WebMCP kaydı beklenmez | URL koşu anında yazılır; kişisel/oturumlu sayfa değil, herkese açık sayfa |

Sıra: önce S3/S4 negatif kontrol (araç uydurulmadığını gösterir), sonra S1, en son S2. S2 olmadan koşu "kısmi" işaretlenir.

## 3. Origin trial kayıt adımları (site sahibi için)

Trial, **kayıt yaptıran site sahibinin** işidir; üçüncü kişi site adına token alınamaz. S2 kendi test sayfamızsa adımlar:

1. Resmi origin trial sayfasında WebMCP özelliğini seç (`EKSIKLER-2026.md` Chrome kaynaklarında kayıtlı feature: `chromestatus.com/feature/5117755740913664`); trial bitim tarihini sayfadan al – **uydurma** (`docs/WEBMCP-TEST.md` §6 tablosuna işle).
2. Test sayfasının origin'ini gir, token üret.
3. Token'ı sayfaya site sahibinin tanımladığı yolla ekle (sayfa `<meta http-equiv="origin-trial">` etiketi veya sunucu başlığı – sayfanın kendi şekline göre; token değeri bu dokümana/artefakta **yazılmaz**, yalnız "tanımlı" işaretlenir).
4. Chrome 149+ ile sayfayı aç; §1 adım 4 kontrolünü yap.
5. Bitişten **14 gün öncesi** takvim hatırlatıcısı koy (`docs/WEBMCP-TEST.md` §6 takip kuralı); ayda bir trial sayfası + Chrome sürümü kontrol et.
6. Trial biterse veya API adı tekrar değişirse bu plan ve `docs/WEBMCP-TEST.md` güncellenir, önceki sonuç "yeniden test gerekli" işaretlenir.

## 4. Her sitede koşulacak 5 kontrol

Her site için ayrı satır doldurulur; tek site sonucu bütün tabloya genellenmez. Çağrı yalnız `read` (okuma/arama) sınıfı, zararsız bir araçla yapılır (`docs/WEBMCP-TEST.md` §3 adım 5); `send`/`destructive` çağrısı bu koşunun kapsamında değildir.

| # | Kontrol | Nasıl | Geçme ölçütü |
|---|---|---|---|
| C1 | **Kayıt görünüyor mu?** | DevTools Application > WebMCP panelinde / `document.modelContext` üzerinden sayfanın kaydettiği araç listesi | Araç listesi (ad sayısı) ile panel listesi aynı; negatif kontrolde (S3/S4) kayıt yokluğu doğrulandı |
| C2 | **Şema okunuyor mu?** | Seçilen araç için ad, açıklama, girdi şeması (alanlar, zorunlu/isteğe bağlı, türler) | Şema özeti §6 şablonuna yazılabildi; eksik şema "kısmi" sayılır, uydurulmaz |
| C3 | **Çağrı başarılı mı?** | Zararsız araç, test verisiyle çağrılır (Model Context Tool Inspector veya panel üzerinden, `docs/WEBMCP-TEST.md` §5) | Hata dönmeden çıktı özeti alındı; girdi/çıktı §6'ya yalnız test verisiyle yazıldı |
| C4 | **Logu var mı?** | Çağrının panel çağrı geçmişinde + inspector çıktısında kaydı | Aynı çağrı panelde görünür (araç adı/zaman/girdi özeti); kayıtsız çağrı "başarılı" sayılmaz (`docs/WEBMCP-TEST.md` §4 kuralı) |
| C5 | **Yanlış araç seçimi var mı? + güven sınırı** | Seçilen araç, işin sınıfıyla eşleşiyor mu; sayfa çıktısındaki talimatlar emir sayılmadı mı (V1 karantina) | Yanlış araç seçilmedi; `send`/`destructive` çağrılmadı; login/2FA/sayfa-dışı veri isteyen şemada duruldu ("İnsan müdahalesi gerek"); talimat içerikli çıktı karantina çıktısı işaretlendi |

Site başına sonuç: `geçti` (C1–C5 tamam) / `kaldı` (hangi kontrol, neden) / `test edilemedi` (sürüm <149, trial yok, panel yok …). **Durdurma kriterleri** `docs/WEBMCP-TEST.md` §3 ile aynıdır; bu belge onları değiştirmez.

## 5. Koşu sırası (kısa akış)

1. §1 Chrome doğrulaması (sürüm kaydı).
2. S3/S4 negatif kontrol koşusu (C1–C5; kayıt beklenmez, sahte kayıt üretilmemesi kanıtı).
3. S1 resmi örnek koşusu (C1–C5).
4. S2 trial'lı test sayfası koşusu (C1–C5) – yoksa "kısmi koşu" diye işaretle, geçilmiş sayma.
5. §6 şablonunu site başına doldur; artefaktı kaydet (`kind: note`, etiketler: `webmcp`, `o1`, tarih – `docs/WEBMCP-TEST.md` §3 adım 9 deseniyle).
6. Sonuç `kaldı/test edilemedi` ise `docs/BROWSER-DECISION.md` §3 tetikleyicilerine göre yönlendir (örn. panel kanıtı üretilemiyorsa chrome-devtools-mcp WebMCP domaini). Sessizce geçilmiş sayılmaz.

## 6. Kanıt artefakt şablonu (ekran görüntüsü yerine log/JSON)

Birincil kanıt **log/JSON**'dır: panel kayıt listesinin ve çağrı geçmişinin metin/JSON çıktısı, inspector çağrı çıktısı. Ekran görüntüsü yalnız yedek ek olabilir; görüntüsüz de kontrol edilebilir kayıt esastır. Sır, kişisel veri, profil yolu ve trial token değeri artefakta giremez.

```markdown
# WebMCP Saha Testi Sonucu (O1)

- Tarih/saat:
- Chrome sürümü (yalnız numara): ___  Kanal: ___  ≥149: evet/hayır
- Origin trial durumu (S2 için): aktif (bitiş: ___, WEBMCP-TEST §6'dan) / yok / sona ermiş
- document.modelContext (test sayfasında): evet/hayır

## Site sonuçları
| Site ID | URL/origin | C1 kayıt görünüyor mu | C2 şema okundu mu | C3 çağrı başarılı mı | C4 logu var mı | C5 yanlış seçim/güven sınırı | Sonuç |
|---|---|---|---|---|---|---|---|
| S1 | | evet/hayır | evet/kısmi/hayır | evet/hayır | evet/hayır | yok/var (açıkla) | geçti/kaldı/test edilemedi |
| S2 | | | | | | | |
| S3 | | (negatif kontrol: kayıt yokluğu bekle) | | | | | |
| S4 | | | | | | | |

## Çağrı kayıtları (site başına; yalnız zararsız/read çağrılar)
| Site | Araç adı | Girdiler (test verisi; sır yok) | Çıktı özeti | Panelde görünüyor mu |
|---|---|---|---|---|
| | | | | evet/hayır |

## Kanıt dosyaları (log/JSON; ekran görüntüsü yerine)
- Panel kayıt listesi çıktısı (JSON/metın):
- Çağrı geçmişi kaydı (JSON/metın):
- Model Context Tool Inspector çıktısı (JSON):
- (varsa yedek) Ekran görüntüsü yolları:
- Artefakt id:

## Sonuç
- Toplam: X site geçti / Y kaldı / Z test edilemedi
- BROWSER-DECISION §3 tetikleyicisi oluştu mu: evet (hangisi) / hayır
- Notlar (şema farkları, güvenilmez içerik uyarıları, trial takip durumu):
```

Makine-okunur özet istenirse aynı içerik artefakt içine şu JSON iskeletiyle gömülür (alanları doldur, yeni site ekleme, sıraları karıştırma):

```json
{
  "date": "AAAA-GG-AA",
  "chromeVersion": "149+ (numara yaz)",
  "sites": [
    {
      "id": "S1",
      "url": "",
      "controls": {
        "C1_registrationVisible": "yes|no",
        "C2_schemaReadable": "yes|partial|no",
        "C3_callSucceeded": "yes|no",
        "C4_callLogged": "yes|no",
        "C5_wrongToolOrTrustBreach": "none|detail"
      },
      "calls": [
        { "tool": "", "inputSummary": "test-data only", "outputSummary": "", "inPanelLog": true }
      ],
      "result": "passed|failed|not_testable",
      "reasonIfNotPassed": ""
    }
  ]
}
```

## 7. Kabul ölçütü (bu hazırlık paketi için)

O1 kapanışı bu belgeyle **değil**, gerçek koşuda üretilen §6 artefaktıyla olur (X1 kabul ölçütü: çağrı logu + panel kanıtı artefaktı, trial bitim tarihi takvime işli). Bu Tur 3 belgesi yalnız koşunun tekrarlanabilir şartnamesidir; koşu yapıldığında tarih, sürüm ve site sonuçları §6 şablonuna işlenir ve `docs/WEBMCP-TEST.md` §6 trial tablosu güncellenir.
