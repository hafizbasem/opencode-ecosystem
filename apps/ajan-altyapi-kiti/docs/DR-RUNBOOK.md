# Felaket Kurtarma Koşu Kitabı (DR Runbook) — S6

> **Kapsam:** Bu kitin çalıştığı tek PC'nin başına gelebilecek felaketlerde
> (PC açılmıyor, disk ölü, hırsızlık, Windows bozuldu) izlenecek tek sıra:
> **güvenlik → donanım → restic restore → `apply.ps1` verify → kabul testleri**.
> Kaynak maddeler: **S6** (test edilmiş DR + BitLocker kurtarma anahtarı
> saklama), **S1/I1** (şifreli artımlı yedek + restore tatbikatı), **R4**
> (cihaz envanteri). Yedek/restore mekaniğinin kaynağı
> `scripts/backup-restic.ps1` başlığındaki RESTORE ADIMLARI'dır; bu belge onu
> tekrar yazmaz, felaket anında hangi sırayla ve hangi kanıtlarla
> uygulanacağını söyler.
>
> Bu belgeyi felaket anında PC'den okuyamayacağını varsay: **basılı kopya veya
> telefonda açılabilen bir kopya kasada/teknik çekmecede dursun.** Restic
> parolası ve BitLocker kurtarma anahtarı bu belgenin bilgilerindendir —
> belgeyle aynı zarfta taşınmazlar (§3).

## 0. Hedefler: RPO / RTO (bu kit için)

| Hedef | Değer | Açıklama |
|---|---|---|
| **RPO** | **24 saat** (hedef) | Kabul edilebilir veri kaybı penceresi; günlük yedek varsayımıyla. Yeni yedek hedefi, repo/saklama: `scripts/backup-restic.ps1` (3-2-1-1-0, retention 7 günlük / 4 haftalık / 6 aylık). |
| **RTO** | **4 saat** (hedef) | Donanım (yedek PC veya yeni disk) hazırsa, olay başlangıcından kabul testleri geçene kadar. Kırılım: güvenlik iptalleri ≤30 dk (§2 Faz 0) + donanım/Windows ≤60 dk (Faz 1) + restic restore ≤90 dk (Faz 2) + verify/kabul ≤60 dk (Faz 3-4). |

Fiili değerler olay kaydına yazılır (§2 Faz 5): **fiili RPO = son başarılı
restic snapshot'ının yaşı**, fiili RTO = gerçek kurtarma süresi. Kritik tuzak:
kayıtlı görev haftalık kurulmuşsa (`<taskPrefix>-Backup`, Pazar 03:00 —
`backup-restic.ps1 -InstallTask`) fiili RPO 7 güne kadar çıkabilir; hedef
24 saat için günlük görev önerilir. Görevin gerçek sıklığını olay anında
tahmin etme, `restic snapshots` çıktısından oku.

## 1. Senaryolar ve ilk ayrım

Dört senaryonun da omurgası aynıdır (§2); fark, Faz 0'ın uzunluğu ve Faz 1'in
şeklinde olur. Önce senaryoyu kesinleştir, sonra Faz 0'a gir.

| Senaryo | Belirti | İlk soru | Sapma noktası |
|---|---|---|---|
| **PC açılmıyor** | Güç yok / açılışta takılma / BitLocker PIN-Tpm ekranında kalma | Disk BIOS'ta görünüyor mu? | Recovery key (§3) → WinRE → disk sağlam mı; disk görünmüyorsa "disk ölü" yoluna geç |
| **Disk ölü** | BIOS'ta disk yok, tıklama sesi, Windows açılışı diski bulamıyor | Yedek disk/PC var mı? | Temiz Windows kurulumu + Faz 2-4; ölü disk kurtarma servisine gitmek şart değil, veri restic'ten gelir |
| **Hırsızlık** | Cihaz yerinde yok | Uzaktan ne iptal edilebilir? | Faz 0 en uzun sürer (§4.3); BitLocker + restic parolası makine dışında olduğu için veri sızıntısı kapısı büyük ölçüde kapalıdır |
| **Windows bozuldu** | Açılış döngüsü, mavi ekran, güncellemede takılma; disk/BIOS sağlam | System Restore / WinRE onarımı yetiyor mu? | Önce WinRE/System Restore (hızlı yol); yetmezse temiz kurulum + Faz 2-4 |

## 2. Genel sıra (tüm senaryolarda)

### Faz 0 — Güvenlik (ilk ~30 dakika; veri kurtarmadan ÖNCE)

Sıra kuralı: **önce saldırganın/geçmiş erişimin kapılarını kapat, sonra veriyi
kurtar.** Hırsızlık senaryosunda Faz 0 olayın büyük kısmıdır.

1. **Uzaktan iptal edilebilenleri telefondan hemen yap:**
   - Tailscale: admin console'da çalınan/kayıp cihazı kaldır (veya key
     expiry'yi öne çek). Tailnet'teki diğer cihazlar bu makineye güvenmeyi
     bıraksın.
   - OpenRouter: anahtarı panelden rotate et (eski anahtar yeni makinede
     kullanılmayacak).
   - Microsoft hesabı: parolayı değiştir; BitLocker recovery key sayfasına
     başka cihazdan hâlâ erişilebildiğini gör (§3 erişim testi).
   - WhatsApp: telefondan *Bağlı cihazlar*'da bu PC'nin oturumunu kaldır.
2. **Erişilebilen makinede yerel iptaller** (yeni makinede kurulum sonrası da
   tekrarlanır):
   - `node src\bin\ajanctl.mjs revoke` — yalnız agent tokeni iptal eder;
     admin/control token'a dokunmaz.
   - `node src\bin\ajanctl.mjs token rotate` — admin tokeni yenile
     (şüphen varsa ikisini de: önce `revoke`, sonra `token rotate`).
   - Windows kullanıcı parolası + OpenCode parolası yenile.
3. **Restic parolası dosyası** (`RESTIC_PASSWORD_FILE`) makineyle birlikte
   gitmediyse dokunma; sızdığından şüpheleniyorsan yeni repo + yeni parola
   yolu §6'dadır. Parola kaybolursa yedekler kurtarılamaz — bu yüzden parola
   makine dışında da tutulur (§3), buraya onu **taşıma**, sadece varlığını
   doğrula.
4. **Kayıt tut:** Faz 0'da yapılan iptallerin listesini olay kaydına yaz
   (hangi token, ne zaman, hangi kanaldan). Kabul testinde "iptaller
   tamamlandı" maddesi bu liste olmadan geçmez.

### Faz 1 — Donanım

1. Hedef: yedek PC **veya** aynı PC'ye yeni disk. BIOS'ta kontrol et:
   AC Power Loss = Power On, Secure Boot açık, TPM etkin.
2. Windows'u kur/güncelle. BitLocker açacaksan **hemen** recovery key'i
   yedekle (§3) — kurulumun ilk işlerinden biri budur, sonraya bırakılmaz.
3. Yeni makinenin envanterini çıkar ve sakla (R4 baz çizgisi):
   ```powershell
   .\scripts\inventory.ps1 -OutFile "$env:USERPROFILE\Documents\envanter-dr.json"
   ```
   Eski makinenin envanteri varsa karşılaştır: disk modeli/seri numarası,
   BIOS üretici/sürüm, TPM, Secure Boot, tailnet IP, RustDesk ID farkları
   **beklenen** farklardır; olay kaydına yaz. Envanter dosyası kişisel cihaz
   bilgisi içerir — kit deposuna/git'e koyma.

### Faz 2 — Restic restore

Kaynak desen `scripts/backup-restic.ps1` başlığıdır; felaket anında kısaltmak
için sırası burada aynen uygulanır:

```powershell
winget install --id restic.restic --exact
$env:RESTIC_REPOSITORY   = 's3:https://<endpoint>/<bucket>/ajan-<pc>'   # aynı değerler
$env:RESTIC_PASSWORD_FILE = '<parola-dosyasinin-tam-yolu>'
restic snapshots                 # repo + parola dogru mu?
restic check                     # tutarlilik (yeni makinede ilk kurulumda 1 kez)
.\scripts\backup-restic.ps1 -Restore -DryRun -SnapshotId latest -RestoreTarget "$env:LOCALAPPDATA\restore-ajan"
                                 # DRY-RUN: yalniz plan; once bunu gozden gecir
.\scripts\backup-restic.ps1 -Restore -SnapshotId latest -RestoreTarget "$env:LOCALAPPDATA\restore-ajan"
                                 # gercek restore (etkilesimli ortamda EVET onayi; otomasyonda -Force)
```

Sonra dosyaları yerine koy: `%LOCALAPPDATA%\<agentRootName>\{settings.json,
state, artifacts}` ve `~\.config\opencode` (restore yolları hedef altında
aynı yapıda açılır). **Stale `state\*.pid` dosyalarını sil** — eski pid yeni
makinede çöp değer taşıyabilir. İki önemli sınır:

- **`secrets\` yedek kapsamı dışındadır** (DPAPI sırları eski makineye bağlıdır;
  restore ile gelmez, yeniden üretilir — kontrol düzlemi adımı token üretir).
  Restore sonrası eski tokenlara güvenme; Faz 0'daki rotasyonlar zaten bunu
  gerektirir.
- Çok uzun kalan stale restic kilidi restore'u kilitlerse `restic unlock`
  (backup başlığındaki not). Restore'u canlı kökün üstüne doğrudan yapma;
  önce geçici hedefe aç, doğrula, sonra yerine koy.

### Faz 3 — Kit + verify

- **Yeni PC:** kiti taze kopyala (git/zip), profilinle tam kurulum
  (`.\BASLAT.cmd` veya `.\apply.ps1 -Profile <profil>`), restore edilmiş
  `settings.json/state/artifacts` ve `~\.config\opencode` Faz 2'de yerine
  konmuş olmalı.
- **Aynı PC, Windows bozuldu senaryosu:** WinRE/System Restore yettiyse
  kurulumu tekrarlama; doğrudan verify + aşağıdaki kabul testleri.
- Verify koş: `.\apply.ps1 -Profile <profil> -Steps verify` (veya
  `scripts\06-verify.ps1`). **Kabul ölçütü: FAIL = 0.** Bir FAIL kalırsa
  kök adımını onar (örn. kontrol düzlemi FAIL ise `controlplane` adımı);
  körlemesine tüm kurulumu tekrar koşma.
- `node src\bin\ajanctl.mjs doctor` ve `status` çıktısı sakla
  (kontrol düzlemi `/health` 200 olmalı).

### Faz 4 — Kabul testleri

Kanıt şartı: maddeler yalnız kanıt dosyasıyla/çıktıyla "geçti" sayılır
(kitin golden-runbook ilkesiyle aynı). Kanıtsız madde = kalmadı sayılır.

| # | Test | Nasıl | Kanıt |
|---|---|---|---|
| 1 | Verify yeşil | Faz 3 çıktısı, FAIL=0 | Terminal çıktısı olay kaydında |
| 2 | Kontrol düzlemi + doctor | `ajanctl doctor`, `ajanctl status` | Çıktı + `/health` 200 |
| 3 | Envanter karşılaştırması | `inventory.ps1 -OutFile ...` (Faz 1'de çıktı) + eski envanterle fark listesi | Yeni envanter dosyası + fark notu |
| 4 | Watchdog kurtarma (kaos) | Önce dry-run: `.\scripts\chaos-drill.ps1`; sonra onaylı: `.\scripts\chaos-drill.ps1 -Execute -ConfirmTasks` — script agentd'yi durdurur, watchdog'un kaldırma süresini ölçer, Chrome görevini tetikler (kapatmaz) | `logs\chaos-drill-*.json` raporunda `result: PASS` + `recoverySeconds` dolu |
| 5 | İlk yeni yedek | `.\scripts\backup-restic.ps1 -DryRun` planı, sonra gerçek yedek; `restic snapshots --last 1` yeni snapshot'ı gösterir | Snapshot listesi (DR sonrası yeni baseline) |
| 6 | Telefon/WhatsApp yolu | `docs\TELEFON-KURULUM.md` provası; WhatsApp Web oturumu telefondan bağlı cihazlarla doğrula | Ekran görüntüsü / kontrol notu |
| 7 | Heartbeat (varsa) | `AJAN_HEARTBEAT_URL` tanımlıysa harici servis tarafında makine yeşil görünür | Harici panel notu |

### Faz 5 — Kapanış

Olay kaydını kapat: tarih, senaryo, Faz 0 iptal listesi, fiili RPO
(son snapshot yaşı), fiili RTO, kök neden, alınan dersler. Envanter dosyasını
baz çizgisi olarak sakla (sonraki DR'de karşılaştırma buradan yapılır).
Restic için DR sonrası ilk yedek (Faz 4 #5) yeni baseline'dır — eski
snapshot'lar retention'a göre yaşamaya devam eder, silme.

## 3. BitLocker kurtarma anahtarı saklama (S6)

BitLocker recovery key (48 haneli sayı grubu), açılışta PIN/TPM uyumsuzluğunda
diski açan tek anahtardır. **Anahtar yoksa sağlam disk bile açılamaz.** Bu
yüzden anahtar, yedekten bile önce gelir.

**Kurulumda (BitLocker açılırken / DR Faz 1'de):**

1. Anahtarı yedekle — yönetici PowerShell'de:
   ```powershell
   manage-bde -protectors -get C: -type RecoveryPassword
   ```
   Çıktıdaki recovery password değerini kopyala. `inventory.ps1` BitLocker
   **durumunu** gösterir ama anahtarı göstermez; anahtar envantere girmez.
2. İki bağımsız kopya sakla:
   - **Microsoft/Entra hesabı:** recovery key sayfası
     (*Cihazlar → Kurtarma anahtarları*) — başka cihazdan erişilebilir.
   - **Basılı kopya kasada** (veya sağlanan güvenli fiziksel yer).
3. Restic parolası da makine dışında durur (şifre yöneticisi + basılı kasa
   kopyası). İki anahtar da "kasa"da olabilir ama **aynı zarfta/çantada
   taşınmazlar ve yedek medyasıyla birlikte saklanmazlar** — hırsızlık
   senaryosunda çalınan tek çanta hem diski hem anahtarları verirse BitLocker
   ve restic şifrelemesinin anlamı kalmaz.

**Yasaklar:** anahtarı aynı diskte düz metin dosyada tutma (açılamayan
diskin içindeki anahtarsız anahtar işe yaramaz), telefon fotoğrafı/bulut
senkronuna koyma, kit deposuna/git'e yazma.

**Erişilebilirlik testi (6 ayda bir, §5):** başka cihazdan Entra sayfasına
girebildiğini ve basılı kopyanın hâlâ okunaklı olduğunu doğrula; disk
değişirse eski anahtar yeni disk için geçersizdir — yeni kurulumda yeni
anahtar üretip eskiyi saklama listesinden düş (olay kaydına not et).

## 4. Senaryoya özel sapmalar

### 4.1 PC açılmıyor

Güç kablosu/BIOS AC-On kontrolü → BIOS'ta disk görünüyor mu? Açılış
BitLocker ekranında kalıyorsa recovery key (§3) ile aç. Disk görünüyorsa
WinRE onarımı dene (System Restore/başlangıç onarımı); onarım bitince kit
verisi yerindeyse Faz 3 verify + Faz 4 yeter. Disk görünmüyorsa disk ölü
yoluna geç.

### 4.2 Disk ölü

Yeni disk/yedek PC → temiz Windows → Faz 1 (BitLocker anahtarı **hemen**) →
Faz 2 restic restore → Faz 3-4. Ölü diski kurtarma servisine vermek şart
değil: yedekler zaten şifreli ve güncel (RPO içindeyse veri kaybı
penceresindedir, diskte değil). Servis kullanılırsa BitLocker anahtarı
servisin eline geçmez; veri kopyası isteniyorsa anahtarı kimseye verme,
kurtarmayı senin gözetiminde yap.

### 4.3 Hırsızlık

Faz 0 uzundur ve telefondan yapılır (bkz. Faz 0 madde 1): Tailscale cihaz
kaldırma, OpenRouter rotate, Microsoft parolası, WhatsApp bağlı cihaz
kaldırma. Polis için seri numaraları **envanterden** gelir (BIOS + disk seri
numarası, Faz 1 dosyası) — seri numaraları olaydan önce saklanmış envanterde
vardıysa kayıp bildirimini dakikalar içinde yaparsın. Yeni makinede Faz 0
madde 2 (token iptal/rotasyon) kurulumdan hemen sonra tekrarlanır. Not:
BitLocker açık ve recovery key makine dışında kasada ise çalınan disk
başkası için açılamaz; restic repo parolası da makinede değilse yedekler
ele geçirilemez. Bu iki koşul sağlanmıyorsa Faz 0'a yeni repo + yeni
anahtarlar da eklenir.

### 4.4 Windows bozuldu

Önce hızlı yol: WinRE / System Restore. Yeterse veri yerinde, Faz 3-4 ile
devam. Yetmezse temiz Windows kurulumu (aynı diskte sağlam bölüm varsa eski
kullanıcı dosyaları kit dışı kişisel veridir; kit verisi restic'ten gelir,
diskten değil). Updates sonrası ilk açılışta verify koşulması (post-update
doğrulama) bu senaryoda da geçerlidir.

## 5. Tatbikat takvimi

"Restore edilemeyen yedek yedek değildir." Tatbikatlar felaketden önce
yapılır; felaket anında ilk kez denenmez.

| Sıklık | Tatbikat | Kriter |
|---|---|---|
| Ayda 1 | İzole restic restore: `-DryRun` planı + geçici hedefe gerçek restore (canlı köke YERLEŞTİRME yok), `restic snapshots/check` | Snapshot açılıyor, `settings.json` okunuyor; süre olay kaydına |
| Çeyrekte 1 | Kaos tatbikatı: önce `.\scripts\chaos-drill.ps1` (dry-run), sonra onaylı `-Execute -ConfirmTasks` | `logs\chaos-drill-*.json` PASS + watchdog kurtarma süresi ölçülemeyen değil, **ölçülmüş** |
| 6 ayda 1 | BitLocker recovery key erişim testi (§3) + `inventory.ps1` tazeleme | Entra'ya başka cihazdan giriş OK; basılı kopya okunaklı; yeni envanter dosyası saklı |

## 6. Sık hatalar / tuzaklar

| Tuzak | Sonuç | Önlem |
|---|---|---|
| Restic parolası kayıp | Yedekler kurtarılamaz (repo şifrelidir) | Parola makine dışında (şifre yöneticisi + kasa); §3 |
| Restic parolası sızdı | Repo el değiştirir | Yeni repo + yeni parola + Faz 0'a ekle; eski repo güvenlik olayı sayılır |
| Haftalık yedek görevini günlük sanmak | Fiili RPO 7 gün olur | `restic snapshots` yaşını oku (§0) |
| Restore'u canlı köke doğrudan yazmak | Çalışan kurulumu bozar | Önce geçici hedef (§2 Faz 2) |
| Stale `state\*.pid` bırakmak | Watchdog yanlış pid'e bakabilir | Restore sonrası pid dosyalarını sil |
| `secrets\`'i restore'dan beklemek | DPAPI sırları eski makineye bağlı | Sırlar yeniden üretilir; token rotasyonu Faz 0'da (§2 Faz 2) |
| Stale restic kilidi | Restore/backup takılır | `restic unlock` (backup başlığı notu) |
| Recovery key'i yedek medyasıyla aynı çantada taşımak | Hırsızlıkta hem disk hem anahtar | Kasa ile çanta ayrımı (§3) |
| Kanıtsız "tamamlandı" demek | Bozuk kurtarma fark edilmez | Faz 4 kanıt tablosu |

## Kabul eşlemesi

- **S6:** DR tatbikatı takvimi = §5 ✅ · BitLocker recovery key prosedürü =
  §3 ✅ · senaryo yolları = §1, §4 ✅ · sıra (güvenlik → donanım → restic
  restore → verify → kabul) = §2 ✅ · RPO/RTO hedefleri = §0 ✅.
- **R4 bağlantısı:** envanter DR öncesinde baz çizgisi, Faz 1 ve Faz 4'te
  karşılaştırma kanıtı (`scripts/inventory.ps1`).
- **S1 bağlantısı:** restore adımları `scripts/backup-restic.ps1` başlığındaki
  desenle birebir (dry-run önce, EVET onayı, stale pid temizliği).
