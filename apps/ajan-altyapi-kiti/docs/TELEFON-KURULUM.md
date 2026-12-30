# Telefon Kurulumu ve Pil / Pairing Kurtarma (Z7)

**Amaç:** Telefonun pil optimizasyonu tarafından öldürülmeden PC'deki ajan arayüzüne
bağlı kalması ve PC yeniden başladıktan sonra 5 dakikalık pairing linki **olmadan**,
yalnızca yer işareti + parola ile yeniden bağlanılabilmesi.

**Birincil yol (ADR-02):** OpenCode yalnız `127.0.0.1:28894` dinler; telefon ona Tailscale Serve HTTPS
adresi (`https://<makine>.<tailnet>.ts.net`) veya OpenTunnel üzerinden bağlanır; doğrudan `0.0.0.0` veya ham `28894` portu kullanılmaz.
Bu belgedeki adresler örnek biçimindedir; gerçek makine adı ve tailnet adresini kendi
kurulumunuzdan yazın (parolayı bu dosyaya **yazmayın**).

```
Serve HTTPS adresi (ornek): https://<makine-adi>.<tailnet-adiniz>.ts.net
Parola:                     OpenCode parolasi (sırlar kasasindan / DPAPI'den alinir)
```

---

## 1. Hazırlık (PC + telefon)

- [ ] PC'de Tailscale oturumu açık ve Serve yayında (PC tarafı kurulum adımları tamam).
- [ ] Telefonda Tailscale uygulaması aynı tailnet hesabıyla giriş yaptı ve bağlı görünüyor.
- [ ] Telefondaki tarayıcıya/uygulamaya Serve HTTPS adresi **yer işareti** olarak kaydedildi;
      yer işareti adı ayırt edilebilir (örn. "Ajan-Konsol").
- [ ] OpenCode parolasının telefondan erişilebileceği güvenli yer doğrulandı
      (parola yöneticisi uygulaması vb. — düz not uygulamasına yazılmadı).
- [ ] İlk bağlantı pairing linkiyle yapıldı ve arayüz telefonda açıldı.
  - Kabul: Telefonda oturum listesi/arayüz görünür ve basit bir test mesajına yanıt alınır.

## 2. Android — pil whitelist adımları

Her Android'de menü adları biraz farklıdır; amaç aynıdır: uygulamayı "kısıtlanmamış" yapın.

- [ ] **Pil kısıtı kaldırıldı:** Ayarlar → Uygulamalar → (kullandığınız konsol/Termux uygulaması)
      → Pil → **Kısıtlanmamış / Optimize etme** (markaya göre ad değişir).
- [ ] **Otomatik başlatma (autostart) açıldı:** Ayarlar → Uygulamalar → ... → Otomatik başlatmaya izin ver.
      (Xiaomi/Redmi, Huawei/Honor, Oppo/Realme, Vivo gibi agresif üreticilerde bu adım atlanırsa
      uygulama arka planda öldürülür.)
- [ ] **Arka plan verisi ve bildirimler açık:** Uygulama ayarlarında "Arka plan verisi"ne izin verin,
      bildirimleri açın (heartbeat/alarm uyarıları için gerekli).
- [ ] **Son uygulamalar kilidi:** Uygulamayı son kullanılanlar ekranında kilitleyin
      (bazı üreticilerde kaydırma menüsünden kilit simgesi) ki "tümünü kapat" dokunuşu öldürmesin.
- [ ] **Pil tasarrufu istisnası doğrulandı (geliştirici yolu, isteğe bağlı):**
      `adb shell dumpsys deviceidle whitelist` çıktısında uygulama paketi listeleniyor.
  - Kabul: Ekran kilitli 15–30 dakika bekledikten sonra uygulamaya dönüldüğünde oturum hâlâ açık
    ve yanıt veriyor (yeniden giriş/parola sorulmuyor).

## 3. iOS — pil / arka plan adımları

iOS Android'deki gibi gerçek bir whitelist sunmaz; uygulama arka planda askıya alınabilir.
Amaç, askıdan dönüşün hızlı ve yeniden girişsiz olmasıdır.

- [ ] **Arka planda yenileme açık:** Ayarlar → Genel → Arka Planda Uygulama Yenileme → uygulama için açık.
- [ ] **Düşük güç modu kapalı** (ya da test sırasında açıkken davranışın kabul edilebilir olduğu not edildi).
- [ ] **Bildirimlere izin verildi** ve Odak (Focus) modunda istisna eklendi (alarm/heartbeat görünsün diye).
- [ ] **Hücresel veri** kullanımı için izin var (Wi-Fi yokken de bağlanabilsin diye).
- [ ] Web arayüzü kullanılıyorsa Safari'de **Ana Ekrana Ekle** ile PWA kısayolu oluşturuldu ve
      yer işareti (Bölüm 1) orada da çalışıyor.
  - Kabul: Ekran kilitli bir süre sonra bile uygulamaya dönüldüğünde oturum açık;
    askıya alınmışsa bile tek dokunuşla (parola tekrarı olmadan) kaldığı yerden devam ediyor.

## 4. Termux kullanıyorsanız — wakelock notları

- [ ] Termux'un kendisi Bölüm 2'deki whitelist'ten geçti (**Kısıtlanmamış** pil + autostart).
- [ ] Termux:API eklentisi kuruldu ve `termux-wake-lock` çalıştırıldı; Termux bildiriminde
      "wake lock held" bildirimi görünüyor.
- [ ] Uzun işler `screen`/`tmux` oturumu içinde bırakıldı; wakelock iş bitince bırakılıyor:
      `termux-wake-unlock` (uygulamadan çıkarken bırakmayı unutmayın; pil yer).
- [ ] (SSH sunuyorsanız) `sshd` başlatıldı ve bağlantı için Termux adresi/portu not edildi;
      cihaz uyku modundayken de wakelock sayesinde bağlantının düşmediği doğrulandı.
  - Kabul: Ekran kapalıyken başlatılan uzun bir iş, wakelock açıkken yarıda kesilmeden bitti.

## 5. Pairing kurtarma — PC reboot sonrası telefondan el ile bağlanma provası

5 dakikalık pairing linki reboot sonrasında kullanılamaz; aşağıdaki yol kalıcıdır.

- [ ] PC yeniden başlatıldı ve açılışın tamamlanması için 1–2 dakika beklendi
      (Tailscale + Serve + OpenCode servislerinin ayağa kalkması).
- [ ] Telefonda Tailscale'in bağlı olduğu doğrulandı.
- [ ] Yer işareti açıldı (ya da Serve HTTPS adresi elle yazıldı) — **eski pairing linkine güvenilmedi**.
- [ ] Parola istendiğinde OpenCode parolası girildi ve oturum açıldı.
  - Kabul: Arayüz telefonda açıldı, oturum listesi ve basit bir test mesajı çalıştı.
- [ ] Adres değişmişse (Serve adresi yenilendiğinde): PC'den `tailscale status` ile güncel
      adres alınıp telefon yer işareti güncellendi; eski adres silindi.

**Prova kaydı:**

- [ ] Tarih: ______  Makine: ______  Sonuç: ☐ başarılı ☐ başarısız (nedeni: ____________)

## 6. Sorun giderme (kısa tablo)

| Belirti | İlk bakılacak yer |
|---|---|
| Telefon hiç bağlanamıyor | Tailscale telefonda bağlı mı? PC açık ve Serve yayında mı? |
| Parola kabul edilmiyor | Parola casından güncel parola mı? PC reboot sonrası parola değişti mi (DPAPI durumu)? |
| Uygulama bir süre sonra kapanıyor | Bölüm 2/3 whitelist eksik (özellikle üretici "pil" ayarları). |
| Bağlantı aralıklı kopuyor | Arka plan verisi kısıtı / veri tasarrufu; Termux wakelock (varsa). |
| Adres çalışmıyor | Serve adresi değişmiş olabilir; Bölüm 5 son madde. |

## 7. Kabul özeti

- [ ] Android adımları tamam ve 15–30 dk kilitli ekran testi geçti.
- [ ] iOS adımları tamam ve kilit sonrası dönüş testi geçti.
- [ ] Termux kullanılıyorsa wakelock testi geçti (kullanılmıyorsa "yok" işaretlendi).
- [ ] "PC reboot → telefondan el ile bağlanma provası" başarılı ve tarihi yukarıya yazıldı.
