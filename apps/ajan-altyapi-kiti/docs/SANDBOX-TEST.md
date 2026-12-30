# Windows Sandbox / VM Sıfırdan Kurulum Smoke Testi (J2 / A4)

**Amaç:** Kitin daha önce hiç kurulmamış, temiz bir Windows ortamında uçtan uca çalıştığını kanıtlamak.
Bu makinede (geliştirme PC'sinde) çalışan testler yeterli sayılmaz; kurulumun ilk kez gören bir
makinedeki davranışı — UAC reddi, `winget` yokluğu, Node yokluğu, internet yokluğu — burada doğrulanır.

**Geçiş ölçütü:** Aşağıdaki P0 maddelerinin tamamı tikli ve her maddenin "Kabul" satırındaki çıktı
görülmüş olmalı. P1 maddelerinden biri kalırsa test "şartlı geçiş" sayılır ve raporda açıkça yazılır.

---

## 0. Hazırlık

- [ ] **Ortam seçildi:** Windows Sandbox (Windows 11 Pro/Enterprise/Education gerekir; Home'da yoktur)
      veya kalıcı VM (Hyper-V / VirtualBox / VMware).
  - Kabul: Sandbox gerekiyorsa özellik açık: `Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All`
    (yönetici PowerShell, bir kez). VM kullanılıyorsa test öncesi anlık görüntü (snapshot) alındı.
- [ ] **Temiz başlangıç doğrulandı:** Ortamda `node.exe`, `opencode`, Tailscale ve Chrome **kurulu değil**
      varsayımı test ediliyor.
  - Kabul: `node --version` ve `opencode --version` "tanınmayan komut" hatası veriyor (ya da hangi
    araçların zaten geldiği raporda not edildi).
- [ ] **Kit kopyası Sandbox'a maplendi:** Kit klasörü, Sandbox `.wsb` dosyasında `MappedFolder`
      olarak (tercihen salt-okunur değilse yerel kopya adımının, bkz. Z9, tetikleneceğini bilerek)
      veya VM'ye elle kopyalandı.
  - Kabul: Sandbox içinde `%USERPROFILE%\Desktop\AJAN-ALTYAPI-KITI\BASLAT.cmd` (ya da maplenen yol) açılıyor.
- [ ] **Ana makine ile kanıt toplama yolu hazır:** Test sonunda `logs\` klasörü ve bu dosyanın tikli
      hâli ana makinedeki kopyaya geri alınacak (Sandbox atılırsa kanıt da uçar — önce dışa aktar).
  - Kabul: Dışa aktarılacak klasör biliniyor ve Sandbox kapanmadan kopyalama yapılacak.

## 0b. Hyper-V VM'de snapshot al / koş / geri dön (koşum hazırlığı, A4/J2)

Windows Sandbox her koşumda atıldığı için tekrarlanabilirlik için kalıcı VM + snapshot yolu
tercih edilir. Snapshot adı koşu boyunca **sabit** tutulur; geri dönüşten önce kanıt dışa aktarılır.

```powershell
# 0) On kontrol (yonetici PowerShell): Hyper-V modulu + VM var mi?
Get-Module -ListAvailable Hyper-V
Get-VM -Name "<VM-adi>"

# 1) Temiz baslangictan snapshot al (VM kapaliyken veya production checkpoint ile)
Stop-VM -Name "<VM-adi>" -ErrorAction SilentlyContinue   # calisiyorsa kapat (snapshot tutarli olsun)
Checkpoint-VM -Name "<VM-adi>" -SnapshotName "ajan-smoke-oncesi-2026-12-21"
Get-VMSnapshot -VMName "<VM-adi>" | Select-Object Name, CreationTime   # listede gorunmeli

# 2) VM'i baslat, Bolum 1-7'deki smoke adimlarini kos (kit VM'e kopyalanmis olmali, Bolum 0)
Start-VM -Name "<VM-adi>"
# ... test adimlari ...
# Kanitlari (logs\, doctor ciktisi, Pester ozeti) geri donmeden ONCE ana makineye disa aktar
```

Geri dönüş (test bittikten sonra):

```powershell
Stop-VM -Name "<VM-adi>" -ErrorAction SilentlyContinue
Restore-VMSnapshot -VMName "<VM-adi>" -Name "ajan-smoke-oncesi-2026-12-21" -Confirm:$false
Start-VM -Name "<VM-adi>"
# Temiz baslangici dogrula: node --version / opencode --version "taninmayan komut" vermeli (Bolum 0 kabulu)
```

İstersen Bölüm 7'de "smoke-sonrası" snapshot'ı bırakıp sonra temizle:
`Remove-VMSnapshot -VMName "<VM-adi>" -Name "<silinecek-snapshot>" -Confirm:$false`
(GUI karşılığı: Hyper-V Yöneticisi > VM > Anlık Görüntü; PowerShell cmdlet adları sürüme göre
`Checkpoint-VM`'dir, eski `Snapshot-VM` takma adını kullanma.)

**Kabul kutusu (Hyper-V snapshot koşumu):**

- [ ] **Snapshot alındı:** `Get-VMSnapshot` listesinde `ajan-smoke-oncesi-<tarih>` adı ve CreationTime görünüyor.
- [ ] **Koşu aynı snapshot'tan yapıldı:** Bölüm 1–7 bu snapshot'ın üzerine koşuldu; snapshot adı rapora yazıldı.
- [ ] **Kanıt geri dönüşten önce dışa aktarıldı:** `logs\` + doctor/Pester çıktıları ana makinede, VM'de değil.
- [ ] **Geri dönüldü ve temiz başlangıç doğrulandı:** VM kapatılıp snapshot'a dönüldü; Bölüm 0'daki
      "temiz başlangıç" kabul satırı yeniden sağlanıyor.
- [ ] **Snapshot temizliği net:** smoke-sonrası snapshot ya silindi ya da raporda "bırakıldı" diye etiketlendi.

## 1. Node kurulumu (Node 24 LTS+ / 26)

- [ ] **Node 24 LTS veya 26.x kuruldu.**
  - Komut (tercih edilen): `winget install --id OpenJS.NodeJS.LTS --exact`
  - Kabul: Yeni bir PowerShell penceresinde `node --version` çıktısı `v24.x.x` veya `v26.x.x` ile başlıyor (yerleşik `node:sqlite` destekli).
- [ ] **Sıfır bağımlılık doğrulandı:**
  - Komut: `cd <kit>\src; node --input-type=module -e "import fs from 'node:fs'; console.log(Object.keys(JSON.parse(fs.readFileSync('./package.json','utf8')).dependencies||{}).length)"`
  - Kabul: Çıktı `0`.

## 2. Pester (J2 birim testleri)

- [ ] **Pester mevcut mu kontrol edildi:** `Get-Module -ListAvailable Pester`
  - Yoksa taze makinede kuruldu: `Install-Module Pester -MinimumVersion 5.0 -Repository PSGallery -Scope CurrentUser -Force`
- [ ] **Testler koştu:**
  - Komut: `Invoke-Pester -Path <kit>\tests\pester -PassThru`
  - Kabul: `FailedCount` = 0 (tüm lib, DPAPI, ASCII, parse ve güvenlik testleri yeşil).

## 3. Kurulum adımlarının tek tek smoke'u

Her adım ayrı koşulur; bir adım kırmızıysa sonraki adımlara geçmeden önce hata not edilir.
Komut kalıbı: `powershell -ExecutionPolicy Bypass -File <kit>\apply.ps1 -Profile work -Steps <adim> -Unattended -NoPause`
(tercihen `BASLAT.cmd` ile etkileşimli akış da bir kez denenir.)

- [ ] **preflight** — Kabul: Çıktıda Node 24/26 bulundu; v3.2 profil özeti ve DPAPI kasa durumu listelendi, ölümcül hata yok.
- [ ] **config** — Kabul: `rendered\work\runtime\settings.json` oluştu/güncellendi ve kurulum çıktısında profil `work` yazdı.
- [ ] **research** — Kabul: Çıkış kodu 0; log dosyası `logs\research-<tarih>.log` oluştu.
- [ ] **connectivity** (yönetici/UAC ister) — Kabul: UAC penceresi açıldı; **Evet** denirse adım 0 kodu ile bitti.
- [ ] **UAC reddi yolu:** connectivity adımında UAC'de **Hayır** denir.
  - Kabul: Kurulum çökmez; adım "[HATA] ... basarisiz" olarak işaretlenir, diğer adımlar kilitlenmez, çıkış kodu 1.
- [ ] **opencode** — Kabul: OpenCode kurulu bulundu/indirildi; `opencode --version` çalışıyor;
      servis adımı `opencode api get /api/info` (veya eşdeğeri) ile yanıt veriyor.
- [ ] **tools** — Kabul: Chrome/var olan araçlar listelendi, eksikler kurulum komutlarıyla bildirildi; adım 0 kodu ile bitti.
- [ ] **controlplane** — Kabul: `ajanctl doctor` çıktısı `"ok": true` ve `problems: []` veriyor (bkz. Bölüm 4).
- [ ] **system** — Kabul: Planlı görevler oluştu: `Get-ScheduledTask -TaskName 'AjanInfra-*'`
      en az Watchdog ve ControlPlane görevlerini listeliyor.
- [ ] **verify** — Kabul: Doğrulama çıktısında kritik kontrol (health uç noktası) başarılı; başarısız kalem varsa raporda listelendi.
- [ ] **pair** — Kabul: Eşleştirme bilgisi üretildi (link/parola); linkin 5 dakikalık ömrü ve el ile
      bağlantı yolunun `docs/TELEFON-KURULUM.md`'de olduğu doğrulandı.

## 4. Kontrol düzlemi ve doctor

- [ ] `cd <kit>\src; node bin\ajanctl.mjs render --profile work` ve `--profile personal` koşuldu.
  - Kabul: İki profil de hatasız render edildi, çıktı JSON'unda hata yok.
- [ ] `node bin\ajanctl.mjs doctor`
  - Kabul: `"ok": true`, `"node": "v24.x.x"` (veya `v26.x.x`), `"problems": []`.
- [ ] Node test paketi: `npm run lint && node --test`
  - Kabul: Tüm testler geçti (`fail 0`).

## 5. Hata enjeksiyonu (J2)

- [ ] **Node yok yolu:** Node PATH'ten geçici kaldırılır (ya da taze Sandbox adımı 1'den önce bu test yapılır -
      sıralama notu rapora yazılır) ve `apply.ps1 -Steps config` çalıştırılır.
  - Kabul: `[UYARI] Node bulunamadi; onceden render edilmis ... kullanilacak` mesajı görünür;
      önceden render edilmiş `rendered\<profil>` varsa devam eder, yoksa anlaşılır `[HATA]` ile durur.
- [ ] **İnternet yok yolu:** Sandbox/VM ağı kapatılır, `apply.ps1 -Steps preflight` koşulur.
  - Kabul: İndirme denemeleri timeout ile sınırlı kalır, kurulum sonsuz beklemez (birkaç dakika içinde
    anlaşılır uyarı/hata ile döner); ağ geri açılınca tekrar koşmak başarılıdır.
- [ ] **winget yok yolu:** `winget` geçici olarak PATH dışına alınır, `tools` adımı koşulur.
  - Kabul: Adım çökmeden "winget bulunamadi" uyarısı verir ve elle kurulum komutunu gösterir.
- [ ] **OneDrive yolu (Z9):** Kit kopyası `%USERPROFILE%\OneDrive\...` altına taşınır ve `BASLAT.cmd` koşulur.
  - Kabul: `apply.ps1` kiti `%LOCALAPPDATA%\AjanKit-src\<profil>` altına kopyalayıp işlemi oradan
    yeniden başlatır; ikinci çalıştırma `AJAN_KIT_LOCAL=1` ile sonsuz döngüye girmez.

## 6. Telefon ve yeniden başlatma provası (Z7 ile birlikte)

- [ ] **PC reboot sonrası el ile bağlanma provası** yapıldı: Sandbox/VM yeniden başlatıldı, telefon
      uygulaması açıkken yalnızca yer işaretindeki Serve adresi + parola ile bağlanıldı
      (5 dakikalık pairing linki kullanılmadan). Ayrıntı: `docs/TELEFON-KURULUM.md`.
  - Kabul: Telefon arayüzü yeniden açıldı ve OpenCode oturumu yanıt verdi.
- [ ] **Watchdog provası:** OpenCode servisi durduruldu, Watchdog görevi elle tetiklendi
      (`Start-ScheduledTask -TaskName 'AjanInfra-Watchdog'`).
  - Kabul: Servis geri geldi; `logs\watchdog.log` olayı kaydetti.

## 7. Kanıt ve imza

- [ ] `logs\` klasörünün tamamı (adım logları + `watchdog.log`) ana makineye dışa aktarıldı.
- [ ] `node --version`, `doctor` çıktısı ve Pester özeti raporda saklandı.
- [ ] Sandbox ortamı atıldı / VM anlık görüntüsü silindi ya da "smoke-sonrası" etiketiyle bırakıldı.
- [ ] Bu dosya tikleriyle birlikte saklandı; kalan P1 maddeleri ve blokajlar aşağıya yazıldı.

**Blokajlar / notlar:**

-
