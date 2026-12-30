# WhatsApp Business Cloud API Geçiş Tasarımı (Y4 / T2) – 21 Aralık 2026

> **Durum:** TASARIM / FİZİBİLİTE NOTU — bu turda numara taşınmadı, Meta hesabı açılmadı, ücretli mesaj gönderilmedi. Kabul ölçütü (`docs/archive/EKSIKLER-2026.md` Y4): şablon kategorileri + opt-in + ülke başına mesaj $ tablosu + 2027 ayrışma görevi dosyada; GUI otomasyonu yalnız düşük hacim kişisel kullanım.
>
> **Tarih kırılımları (Y4 kaydı, geçiş anında resmi Meta dokümanından yeniden teyit edilir):**
> - **1 Ekim 2026:** Utility mesajlar ücretli kategoriye geçti — "utility bedava" varsayımı artık yok.
> - **13 Ekim 2027:** Cloud API'de **marketing mesajlarının sonu**; marketing trafiği **Marketing Messages API** hattına taşınacak. Utility, authentication ve service (24 saat penceresi içi) hatları Cloud API'de kalıyor.

---

## 1. Kural özeti (hangi trafik nereye)

**GUI otomasyonu (WhatsApp Web, insan oturumu) yalnız düşük hacimli kişisel kullanım içindir** (Y4 kabul ölçütü + T2). İş mesajlaşması Cloud API'ye taşınır. Aynı telefon numarası aynı anda iki kanalda aktif işletilemez; geçiş kararı numara bazında tek kanalda verilir.

| Trafik | Kanal | Gerekçe |
|---|---|---|
| Pazarlama / kampanya / duyuru (broadcast) | Cloud API **marketing şablonu** → 13 Eki 2027 sonrası **Marketing Messages API** | Toplu gönderim GUI ile yapılmaz; ban + opt-in riski |
| Randevu hatırlatma, belge onayı, işlem bildirimi | Cloud API **utility şablonu** (1 Eki 2026'dan ücretli) | İşlemsel, kullanıcı beklentisi var; şablon kategorisi doğru seçilir |
| Tek kullanımlık kod (OTP) doğrulama | Cloud API **authentication şablonu** | Kod iletimi için ayrık kategori; kopyala butonu deseni |
| 24 saat müşteri hizmetleri penceresi içi yanıt | Cloud API **service** (pencere içi serbest metin) | Şablonsuz yanıt yalnız aktif pencere içinde |
| Tekil, insan gözüyle yazılan kişisel sohbet | WhatsApp Web GUI (insan oturumu) | Kişisel kullanım; ajan `draft` yazar, `send` onay ister (V2) |
| Genel amaçlı AI botu gibi sunum | **Yok** | T2 kaydı: Ocak 2026'da Business API'de genel amaçlı AI botları yasak; resmi API'de iş otomasyonu serbest — ürün dili "iş otomasyonu", bot persona değil |

Ajan tarafı ayrımı: Cloud API çağrıları kimlik (token) ve şablon yönetimi gerektirdiğinden **bu kitte GUI ajanından ayrı, insan onaylı bir görev** olarak kalır; `operator` promptuna "Cloud API'ye mesaj gönder" yetkisi varsayılan kapalıdır. Geçiş pilotu ayrı test numarasıyla yapılır (§2 adım 7).

## 2. Numara taşıma adımları (geçiş günü prosedürü)

Sıra ve onaylar sabittir; Meta konsolundaki güncel ekran adları geçiş gününde resmi dokümandan doğrulanır (bu belgeye ekran adı uydurulmaz).

1. **Envanter ve kanal kararı:** Mevcut GUI numarası, yeni test numarası ve hedef üretim numarası listelenir. Her numara için tek kanal yazılır: `GUI | Cloud API | test`. Karar tablosu değiştirilirse eski karar gerekçesiyle birlikte yazılır.
2. **Meta Business varlığı:** Business hesabı + WhatsApp Business Platform (Cloud API) uygulaması + WABA (WhatsApp Business Account) oluşturulur. 2FA açık, sahiplik kayıt altına alınır. Yetkili kullanıcı listesi dar tutulur.
3. **Numara kaydı / taşıma:** Üretim numarası API'ye kaydedilir (veya mevcut WhatsApp Business uygulamasındaki numara API'ye taşınır). Taşıma, numaranın GUI/uygulama tarafında kullanılabilirliğini değiştirebilir — taşıma öncesi **kesinti penceresi** ilan edilir (örn. gece yarısı–02.00), o pencerede GUI gönderimi durur. Geri dönüş yolu (§6) taşıma öncesi yazılı hazır olmadan adım 3 koşulmaz.
4. **Görünen ad ve profil:** Display name onayı ve iş profil alanları (açıklama, sektör, web sitesi) doldurulur; ad reddi durumunda profil tamamlanmadan mesajlaşmaya başlanmaz.
5. **Webhook ve olaylar:** Mesaj durumu olayları (gönderildi/okundu/başarısız) ve gelen mesaj webhook'ları bir uç noktaya bağlanır; imza doğrulaması açıktır. Webhook düşerse §6 fallback devreye girer — sessiz GUI'ye düşme yok.
6. **Limit ve kalite durumu teyidi:** Numaranın mesajlaşma limit kademesi ve kalite puanı konsoldan okunur ve koşu kaydına yazılır; düşük kademe ile toplu pazarlama koşulmaz.
7. **Pilot:** Ayrı **test numarası** ile §3'teki iki şablon (utility + authentication) onaylatılır, tek alıcıya test gönderimi yapılır, teslim/okundu olayları ve opt-out davranışı doğrulanır. Pilot geçmeden üretim numarası taşınmaz.
8. **Üretim taşıma + izleme:** Adım 3 penceresi açılır, taşıma yapılır, ilk utility gönderimi izlenir (teslim oranı, hata kodu). Hata kodu §6 tablosundaki tetikleyicilerden biriyse pencere içinde geri dönüş kararı verilir.

## 3. Şablon tasarımları (örnek TR metinleri)

Şablonlar Meta onayından geçer; metinler onay diline uygundur, alıcı değişkenleri `{{1}}` gibi yer tutuculardır. Onay için her değişkene örnek değer verilir.

### 3.1 Utility — randevu hatırlatma

- **Kategori:** Utility (işlemsel bildirim; pazarlama dili yok)
- **Dil:** tr
- **Gövde:**

  > Merhaba {{1}}, randevunuz {{2}} tarihinde, saat {{3}}'te planlanmıştır. Değişiklik için bize bu sohbetten yazabilirsiniz.

- **Örnek değerler:** `{{1}} = Ayşe Yılmaz` · `{{2}} = 24 Aralık 2026` · `{{3}} = 10.00`
- **Buton:** Yok (yalnız bilgi bildirimi). Yanıt istenirse "yanıt ücretsizdir" notu gövdeye eklenmez; service penceresi zaten yanıtı taşır.

### 3.2 Authentication — tek kullanımlık kod

- **Kategori:** Authentication
- **Dil:** tr
- **Gövde:**

  > Doğrulama kodunuz {{1}}. Kodu kimseyle paylaşmayın. Kod {{2}} dakika geçerlidir.

- **Örnek değerler:** `{{1}} = 482913` · `{{2}} = 10`
- **Buton deseni:** "Kodu kopyala" (metin kopyalama butonu); ek güvenlik için tek kullanımlık kod desteği konsoldaki güncel seçenekle doğrulanır.

### 3.3 Marketing — bilgilendirme (13 Eki 2027 öncesi Cloud API, sonrası Marketing Messages API)

- **Kategori:** Marketing (yalnız opt-in kaydı olan alıcıya; §4)
- **Dil:** tr
- **Gövde:**

  > Merhaba {{1}}, {{2}} için yeni dönem kayıtlarımız başladı. Detay için bize yazın ya da sitemizi ziyaret edin. Vazgeçmek için DUR yazmanız yeterlidir.

- **Örnek değerler:** `{{1}} = Ayşe Yılmaz` · `{{2}} = Umre programımız`
- **Not:** Pazarlama şablonları onayda en sık kategori itirazı alır; gövdeye fiyat/indirim vaadi eklenirse kategori marketing'de kalır, utility diye işaretlenmez. 2027 ayrışmasında bu şablon Marketing Messages API'ye taşınır (§5).

## 4. Opt-in akışı

1. **Açık rıza kaynağı kaydedilir:** Web formu, mağaza içi yazılı onay, telefonda sözlü onay kaydı vb. Her kayıtta: numara, zaman damgası, rıza metni sürümü, kaynak kanalı. Kaynağı olmayan numara pazarlama listesine giremez.
2. **Utility ≠ marketing rızası:** Randevusu olan kişiye utility hatırlatma gidebilir; aynı kişiye marketing ancak ayrı açık rıza varsa gider. Rıza kayıtları kategori bazında ayrı tutulur.
3. **Opt-out her mesajda çalışır:** DUR / STOP / "istemiyorum" içeren gelen mesaj numarayı pazarlama listesinden anında çıkarır ve onay mesajı gönderilir. Opt-out sonrası marketing gönderimi teknik olarak engellenir (liste kontrolü gönderimden hemen önce yapılır).
4. **Service penceresi:** Müşteri yazdığında 24 saat penceresi açılır; pencere içinde şablonsuz yanıt verilebilir. Pencere kapalıyken yalnız şablon gönderilir.
5. **Saklama:** Opt-in kayıtları §6'daki veri haritası/saklama politikasıyla aynı süreye tabidir; silme talebi hem listeyi hem rıza kaydını kapsar (KVKK, Y2).

## 5. Mesaj başı ücret notları

**Bu belgeye rakam yazılmaz; tablo geçiş ve her fiyat güncellemesinde resmi Meta fiyat sayfasından doldurulur.** Gerekçe: fiyatlar ülke + kategoriye göre değişir ve aylık güncellenebilir; uydurma sayı planı bozar.

| Ülke | Kategori | Mesaj başı ücret (resmi kaynaktan) | Tarih / kaynak |
|---|---|---|---|
| _(geçişte doldurulur)_ | Utility | _ölçülmedi_ | _Meta fiyat sayfası, kontrol tarihi:_ |
| _(geçişte doldurulur)_ | Authentication | _ölçülmedi_ | |
| _(geçişte doldurulur)_ | Marketing | _ölçülmedi_ | 13 Eki 2027 sonrası Marketing Messages API fiyatlandırması ayrıca çıkarılır |

Kesin bilinenler (Y4 kaydı):

- **1 Eki 2026:** Utility mesajlar ücretli — utility hacmi maliyet tablosuna girer, bütçe planı buna göre yapılır.
- **13 Eki 2027:** Cloud API marketing sonu → marketing trafiği Marketing Messages API'ye taşınır; utility/authentication/service Cloud API'de kalır. Bu tarih **2027 ayrışma görevi** olarak takvime işlenir: 2027 ortasında marketing şablon envanteri çıkarılır, Marketing Messages API fizibilitesi (onay süreci, fiyat, geçiş penceresi) ayrı not olarak yazılır.
- Maliyet takibi: aylık rapor kategori × ülke bazında (gönderilen, teslim edilen, ücretlendirilen) tutulur; EVALS KPI tablosundaki "Aylık $" satırının WhatsApp kalemi buradan beslenir.

## 6. Fallback (geri dönüş) planı

Cloud API her zaman hazır varsayılmaz; ama **sessizce GUI'ye düşmek fallback değildir** — aynı numara aynı anda iki kanalda çalışamaz ve GUI'ye toplu gönderim taşımak ban riskini geri getirir.

| Tetikleyici | Hemen yapılacak | Kalıcı çözüm |
|---|---|---|
| Şablon reddi / kategori itirazı | Gönderimi durdur; itiraz metnini kaydet; GUI ile aynı içeriği gönderme | Kategoriyi düzeltip yeniden onaylat (§3 örnekleri bu yüzden kategoriye sadık yazıldı) |
| Webhook kesintisi / olay gelmiyor | Kuyruğu biriktir, teslim durumu bilinmez diye yeniden gönderme (çift mesaj + çift ücret) | Uç noktayı onar; durum sorgusuyla kuyruğu uzlaştır |
| Limit / kalite puanı düşüşü | Marketing'i durdur; utility'ye öncelik ver | Kademe/puan teyidi (§2 adım 6) yükselene kadar hacmi kısmak |
| Numara taşıma sonrası kitlesel hata | Kesinti penceresi içindeyse **geri dönüş kararı**: numarayı API'den kaldırıp GUI'ye geri taşıma prosedürünü koş (pencere sonrası geri taşıma ayrı planlı iş olarak yazılır) | Kök neden bulunmadan yeniden taşıma yok |
| Opt-out / şikayet artışı | Pazarlama gönderimini anında durdur; listeyi gözden geçir | Rıza kaynaklarını denetle (§4); sorunlu kaynak listeden çıkarılır |

Geri taşıma (rollback) önkoşulu §2 adım 3'ten önce hazırlanır: kesinti penceresi, sorumlu kişi, GUI oturumunun (WhatsApp Web) geri dönüşte hemen çalışır durumda olması. Geri dönüş bir "sessiz failover" değil, ilan edilmiş kesinti olarak koşu kaydına yazılır.

## 7. Kabul özeti (Y4)

- ✅ Şablon kategorileri + TR örnek metinleri: §3 · opt-in akışı: §4 · ülke başına $ tablosu iskeleti + 1 Eki 2026 / 13 Eki 2027 kırılımları: §5.
- ✅ GUI birlikte çalışma kuralı (§1 trafik tablosu) ve geri dönüş planı (§6) yazılı.
- ⏳ Kalan iş (bu belgenin kapsamı dışı, geçiş günü): Meta konsolunda canlı fiyatların §5 tablosuna işlenmesi, test numarasıyla §2 pilotunun gerçekten koşulması, 2027 ortası Marketing Messages API ayrışma fizibilitesi.
