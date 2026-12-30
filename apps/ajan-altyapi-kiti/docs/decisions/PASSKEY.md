# Passkey / Windows Hello Geçiş Checklist'i (R3)

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 R3 (Tailscale/OpenRouter/yerel admin için passkey-2FA; Windows Hello zorunlu yönü) · **Durum:** CHECKLIST — bu dosya hiçbir hesabı değiştirmedi, hiçbir passkey tanımlamadı; adımlar insan onayıyla, sırayla uygulanır.

## 0. Ön ilke — yedek erişim uyarısı (önce bunu oku)

> ⚠️ **Tek başına parolasız kalma.** Passkey/Hello geçişi parolayı **silmek** değildir; parola ve kurtarma yolları, passkey'in çalıştığı kanıtlanana kadar ve sonrasında yedek olarak durur.
>
> - Her hesapta en az **iki bağımsız giriş yolu** korunur (passkey + parola, veya passkey + ikinci passkey/cihaz).
> - Kurtarma kodları (varsa) basılı/şifreli yedekte durur; tek kopya tarayıcı profilinde bırakılmaz.
> - Geçiş, hesabın **kendisinden** ikinci bir tarayıcı/cihazda test edilmeden "bitti" sayılmaz.
> - Passkey bir cihazı kaybederse hesap da gider; yedek anahtar (ikinci passkey, yedek telefon/cihaz) geçişin parçasıdır, sonradan düşünülecek iş değildir.
> - Yerel admin için: Hello PIN'i cihazda yaşar — PIN unutulsa bile parola yolu durur. **Parolayı kaldırma; zayıflatma.**

## 1. Windows Hello'yu hazırla (yerel temel)

- [ ] Donanımı doğrula: TPM + Secure Boot durumu `scripts/06-verify.ps1` (S7) bölümünde görünür; TPM yoksa Hello yüz/parmak yerine PIN ağırlıklı ilerle.
- [ ] **Ayarlar → Hesaplar → Oturum açma seçenekleri** içinde Windows Hello'yu kur: PIN oluştur, destekleniyorsa yüz/parmak ekle.
- [ ] Güvenilir cihazlarda "gelişmiş oturum açma güvenliği" (Enhanced Sign-in Security) seçeneği varsa açık bırak.
- [ ] Hello ile iki kez giriş yapıldığını, kilit ekranından dönüşte de çalıştığını göster (kanıt: ekran görüntüsü/aday kaydı).
- [ ] Parolanın durduğunu doğrula: oturumu kapatıp parola ile de giriş yapılabildiğini test et (§0).

Not: Windows Hello PIN'i **yerel cihaz** kimliğidir; Microsoft hesabı parolasının yerine geçmez, onu tamamlar. Bu kitte yerel admin hesabı + Hello; bulut hesapları için passkey (§2–§3) ayrı katmandır.

## 2. Tailscale hesabı

Tailscale'e giriş, hesabın bağlı olduğu kimlik sağlayıcısı (IdP) üzerinden olur (Google/Microsoft/GitHub/Apple vb.). Passkey tanımı o IdP'de yapılır; Tailscale anahtar süresi (device key expiry) passkey'den **ayrı** bir disiplindir.

- [ ] Hesabın hangi IdP'ye bağlı olduğunu netleştir (Admin Console → hesap/billing görünümü); şifreleme o IdP'nin güvenlik ayarlarında yapılır.
- [ ] IdP'de passkey tanımla: IdP → Güvenlik → Passkey/Oturum açma anahtarı → yeni passkey ekle (Windows Hello destekleniyorsa tarayıcıda "Windows Hello ile kaydet" yolu).
- [ ] **Yedek yolu koru:** IdP parolasını ve varsa kurtarma seçeneklerini (yedek e-posta/telefon, kurtarma kodu) olduğu gibi bırak (§0). Passkey tek başına bırakılmaz.
- [ ] Test: başka tarayıcıda/gizli pencerede Tailscale'e passkey ile giriş yap; oturumu kapatıp tekrar aç.
- [ ] Tailnet tarafında ayrı kontrolleri karıştırma: cihaz tag'leri ve ACL için `docs/TAILNET-ACL.md`; anahtar süresi (key expiry) takibi `06-verify.ps1`'in Tailscale derin bloğundadır. Passkey geçişleri bu ikisini değiştirmez.

## 3. OpenRouter hesabı

- [ ] OpenRouter hesabı güvenlik ayarlarında passkey seçeneği var mı bak: varsa tarayıcıda Windows Hello ile passkey kaydet ve **ikinci tarayıcıda giriş testini** yap.
- [ ] Passkey **yoksa**: yerine TOTP/2FA (varsa) etkinleştir; yoksa en az güçlü parola + hesap kurtarma e-postası/telefonunu güncel tut. "Passkey yok" bir engel değil, kayda geçecek bir sınırdır.
- [ ] **API anahtarı passkey değildir.** Kitin OpenRouter anahtarı DPAPI ile saklanır (E1); passkey geçişi anahtar rotasyonunu değiştirmez. Anahtar sızıntısı durumunda bilinen sıra: anahtarı iptal et → yenisini üret → DPAPI deposunu güncelle (bkz. IR akışı).
- [ ] Yedek erişim (§0): parola + (varsa) kurtarma yolu durur; passkey tek yol bırakılmaz.

## 4. Yerel admin hesabı

- [ ] Windows Hello PIN'i §1'de kuruldu; yönetici hesabında yüz/parmak varsa ekle.
- [ ] İkinci bir yönetici yolu bırak: ikinci admin hesabı **veya** parola+kurtarma senaryosu; tek Hello PIN'i tek giriş kapısı olamaz.
- [ ] Oturum kilidi politikasıyla birlikte düşün: kilit ekranında Hello çalışıyor mu, parola yolu hâlâ listede mi, kontrol et.
- [ ] Ajan hesabı ayrıdır (WORKSPACE-PILOT §4): yerel admin passkey/Hello'su ajan hesabına **paylaşılmaz**; insan hesabı ile ajan hesabının kimlikleri ayrı kalır (R1).

## 5. Geçiş sonrası kayıt (bitirme ölçütü)

Her hesap için aşağıdaki tablo dolmadan geçiş "tamam" sayılmaz:

| Hesap | Passkey/Hello yolu çalışıyor mu? (test kanıtı) | Yedek yol duruyor mu? | Kayıt tarihi |
|---|---|---|---|
| Windows Hello (yerel admin) | ☐ | ☐ parola korundu | |
| Tailscale (IdP) | ☐ | ☐ IdP parolası + kurtarma korundu | |
| OpenRouter | ☐ | ☐ parola/2FA korundu (API anahtarı ayrı) | |

Kırmızı satır, hesabı "geçildi" saydırmaz; hangi adımın neden kaldığı tabloya işlenir.

**Kabul eşlemesi (R3):** Tailscale + OpenRouter + yerel admin için adım adım passkey/Hello checklist'i = §1–§4 ✅ · yedek erişim uyarısı (tek başına parolasız kalma) = §0 + her bölümde ✅ · gerçek geçişler = bu değişikliğin **kapsamı dışında**, insan onayıyla yukarıdaki sırayla.
