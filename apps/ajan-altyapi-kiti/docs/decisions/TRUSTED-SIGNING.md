# Azure Trusted Signing (Artifact Signing) – Uygunluk, Fiyat ve Karar (U4)

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 U4 (K3/Q4 ile ilişkili) · **Karar önerisi: ŞİMDİ İMZALAMA** — coğrafi uygunluk yok (bkz. §2); kitin mevcut kullanımı da imzayı gerektirmiyor (bkz. §4). U4 kabulündeki alternatif kol seçildi: **"SAC kapalı PC varsayımı" kararı.**
> **Kaynaklar (webfetch ile 21 Ara 2026'da okundu):** [Overview](https://learn.microsoft.com/en-us/azure/trusted-signing/overview), [Quickstart](https://learn.microsoft.com/en-us/azure/trusted-signing/quickstart), [Code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options), [Artifact Signing ürün sayfası (fiyat FAQ)](https://azure.microsoft.com/en-us/products/artifact-signing), [Pricing sayfası](https://azure.microsoft.com/en-us/pricing/details/artifact-signing/).

## 1. Servis ne oldu?

**Trusted Signing → Azure Artifact Signing olarak yeniden adlandırıldı.** İşlev aynı: Microsoft'un yönettiği CA'lar (Trusted Root Program), FIPS 140-2/3 Seviye 3 HSM'de anahtarlar, donanım token'ı yok, Azure kaynağı + CI entegrasyonu (GitHub Actions/Azure DevOps), digest signing (dosya uçtan ayrılmaz). Mevcut Trusted Signing hesapları kesintisiz sürüyor. Sertifika tipleri: Public Trust, Private Trust, VBS Enclave, Test.

## 2. Uygunluk — kritik kısıt: coğrafya

Quickstart ve code-signing-options sayfalarına göre **Public Trust**:

| Başvuru sahibi | Uygun bölgeler |
|---|---|
| Organizasyon | ABD, Kanada, AB, Birleşik Krallık, Avustralya, Yeni Zelanda, Japonya, Güney Kore, Singapur, İsviçre, Norveç, İsrail |
| **Bireysel geliştirici** | **Yalnız ABD ve Kanada** |

- **Türkiye'de ikamet eden bir bireysel geliştirici Public Trust bireysel doğrulamasına uygun değil.** Türkiye bir organizasyon bölgesi olarak da listede yok.
- Bireysel doğrulama ek olarak: Azure aboneliğinin faturalama hesabı "Individual" tipinde olmalı; fatura üzerindeki yasal ad/adres, devlet kimliğiyle (AU10TIX üzerinden Verified ID) birebir eşleşmeli; destekleyici belgeler son 12 ayda düzenlenmiş olmalı; doğrulama yalnız Azure portalından yapılır, süre 1–30 iş günü yazıyor.
- Organizasyon doğrulaması: yasal tüzel kişi, kendi alan adında web sitesi + o alan adından birincil e-posta, iş tanımlayıcısı vb. ister. Yani Türkiye'de şirket kurmak tek başına yetmez — AB/ABD/UK vb. listede bir tüzel kişilik gerekir.
- **Private Trust**'ta coğrafi kısıt yok ama o sertifikalar herkese açık güven zinciri değildir (kurum içi dağıtım / CI politikası içindir); SmartScreen/SAC'ın istediği genel güveni vermez. "Türkiye'den bireysel olarak Private Trust alıp SAC'ı geçmek" bu yüzden bir çözüm değil.

## 3. Fiyat (21 Ara 2026 itibarıyla)

| Plan | Liste fiyatı | Kota | Kota aşımı |
|---|---|---|---|
| Basic | **$9.99 / ay** | 5.000 imza/ay | $0.005 / imza |
| Premium | **$99.99 / ay** | 100.000 imza/ay | $0.005 / imza |

- Faturalama hesap oluşturulduğu anda başlar, prorate yok.
- Pricing sayfası bugün kota tablosunu veriyor (5.000 / 100.000; Basic 1, Premium 10 profil tipi) ama dolar tutarları sayfada render olmadı (`$-`); tutarlar ürün sayfasındaki güncel FAQ ve code-signing-options tablosundan ("~$9.99/month") teyit edildi.
- Karşılaştırma (code-signing-options): OV sertifika $150–300/yıl (dünya geneli, ama CA doğrulaması + HSM token ister), EV $400+/yıl ve **2024'ten beri SmartScreen'i anında atlamıyor** (OV ile aynı itibar süreci). Microsoft Store MSIX yolu ücretsiz (Store yeniden imzalar) ama dağıtım Store'a bağımlı.
- Önemli beklenti yönetimi: Artifact Signing de **anında SmartScreen güveni vermez**; güven, tutarlı yayıncı kimliğiyle zamanla biriken itibarla gelir. Yani imza = "SAC/Baseline modunda çalışabilirlik ve bütünlük" kazandırır; sihirli "uyarısız ilk gün" değil.

## 4. Bu kit için durum ve karar gerekçesi

**Karar: İMZALAMA (şimdi). "SAC kapalı PC'ler" varsayımıyla sür.**

1. **Uygunluk yok:** Başvuran Türkiye'de bireysel geliştirici konumunda; Public Trust bireysel yolu ABD/Kanada ile sınırlı (§2). ABD'de yaşayan biri gibi başvurmak sahte beyan olur — yapılmaz.
2. **İhtiyaç da zayıf:** Kit iki kişisel PC'de, içeriden kullanılan bir kurulum seti; halka dağıtılmıyor. Bu makinede SAC sorgusu `VerifiedAndReputablePolicyState: 0` verdi (SAC etkin görünmüyor; Windows Güvenlik uygulamasından elle doğrulanmalı). İmzalanmamış PS1'ler, kendi makinelerimizde, kendi ürettiğimiz dosyalar olarak çalışıyor.
3. **Alternatiflerin maliyeti kazancından büyük:** OV ($150–300/yıl + token/HSM süreci) yalnız imza için; üstelik o da SmartScreen'de anında güven vermiyor.
4. İleride halka açık dağıtım (veya açık kaynak) söz konusu olursa SignPath Foundation'ın ücretsiz OSS imzalama programı ve Microsoft Store MSIX yolu yeniden değerlendirilir (bkz. code-signing-options).

**Yeniden açma koşulu (biri yeter):**

- Kit/araçlar kamuya dağıtılmaya başlanır (indirme sayfası, başka PC'lere kurulum),
- Hedef PC'lerden birinde Smart App Control / Baseline Security Mode etkinleşirse ve imzasız dosyalar bloklanırsa,
- ABD/Kanada'da bireysel veya listede bir ülkede organizasyon başvuru zemini oluşursa → o zaman Basic plan ($9.99/ay) + Public Trust profil ile başlanır; PS1/zip imzalama pilotu yapılır.

**İmza günü geldiğinde akış (ön bilgi):** Azure'da `Microsoft.CodeSigning` sağlayıcısını kaydet → Artifact Signing hesabı (3–24 karakter, küresel benzersiz) → portalda kimlik doğrulama → certificate profile (PublicTrust) → SignTool/AzureSignTool ile CI'dan imza. Not (Learn uyarısı): **ajanlara sertifika/anahtar üretme, dışa aktarma veya commit etme asla yaptırılmaz**; anahtarlar secrets manager / build sistemi kasasında durur.

**Kabul eşlemesi (U4):** uygunluk + fiyat notu = bu dosya ✅ · karar = "imzalama / SAC kapalı PC varsayımı" gerekçeli ✅.
