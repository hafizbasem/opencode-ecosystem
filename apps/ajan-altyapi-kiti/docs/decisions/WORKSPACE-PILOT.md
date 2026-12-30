# İki-Rejim Pilot Planı (U2) – ADR-01: izole oturum vs insan oturumu

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 U2 (K1/L3 ile ilişkili; ADR-01 iki-rejim kararı) · **Durum:** PLAN — bu dosya pilot görevlerini ve kabul ölçütlerini tanımlar; pilotun koşulması ayrı, onaylı bir adımdır (bu değişiklik hiçbir oturum/hesap oluşturmadı).
> **Bu makinedeki gerçekler (21 Ara 2026 probu):** Windows 11 Home Single Language, Build 26300 · `mxc` yok (`scripts/mxc-pilot.ps1` çıktısı) · `odr.exe` yok (`docs/ODR-SPIKE.md`) · doğrulanabilir bir Agent Workspace yüzeyi bulunamadı. Bu yüzden pilotun uygulanabilir kolu **ayrı standart kullanıcı** yoludur (§4); Agent Workspace/MXC belirdiğinde oturum tipi değişir, tablo ve geçiş kuralları (§2–§3) aynı kalır.

## 1. ADR-01 özeti (değiştirilmez)

- **WhatsApp/Chrome insan oturumunda kalır** — Agent Workspace ayrı masaüstü/hesap olduğu için insan Chrome profilini ve WhatsApp Web oturumunu göremez (U2'nin somut çelişkisi).
- **Kod/dosya işleri izole oturuma gider** (hedef: Agent Workspace/MXC; bu makinede: ayrı standart kullanıcı).
- **İki rejim arası geçiş yalnız artefakt ile olur** (§3). Pano, sürükle-bırak, ortak profil veya aynı oturumda rol değiştirme geçiş sayılmaz.

## 2. İş sınıfı → oturum tablosu (U2 kabulü)

| İş sınıfı | Oturum | Örnekler | Gerekçe |
|---|---|---|---|
| Mesajlaşma eylemleri | **İnsan** | WhatsApp Web'de okuma/gönderim; QR/pairing; gönderim öncesi onay ekranı | Oturum yalnız insan profilinde yaşıyor; gönderim = V2 `send` sınıfı, ekranda insan onayı gerekir |
| Tarayıcı işleri (insan profili) | **İnsan** | Chrome'da insan profilindeki siteler, banka/seyahat sayfalarında gezinti, browse/windows-mcp ile masaüstü sürme | İnsan oturumu/ekranı olmadan bu işler yapılamaz (bkz. `docs/ODR-SPIKE.md` §4: contained windows-mcp işini yapamaz) |
| Kod işleri | **İzole** | Kod düzenleme, test koşumu, derleme çıktısı üretme, repo üzerinde çalışma | L3: yükseltilmiş PowerShell'de kod koşmak ASI05 yüzeyidir; izole oturumda kesilebilir |
| Dosya işleri | **İzole** | Artefakt/log ayıklama, özet rapor üretimi, dosya dönüştürme, güvenilmeyen arşiv açma | Yalnız görev klasörü + rapor dizinine yazma (`mxc-pilot` politika şablonundaki write roots) |
| Komut/kurulum işleri | **İzole** | Bilinmeyen script kurulumu/çalıştırma denemesi, paket deneme koşuları | İnsan oturumuna asla; önce izolede prova, MXC varsa onun altında |
| Karışık işler | İki rejim, **sırayla** | WhatsApp taslağı → izolede düzeltme → insan oturumunda onay+gönderim | Her geçiş §3 kurallarıyla, artefakt üzerinden; tek oturumda iki rol birleşmez |

Kural: Bir iş sınıfı tabloda yoksa varsayılan **insan oturumu değil, karar vermektir** — pilot öncesi tabloya satır eklenmeden iş sınıflandırılmez.

## 3. Geçiş kuralları (artefakt üzerinden)

1. **Tek geçit artefakt dizinidir.** Geçişler yalnız ajan kökü altındaki artefakt/rapor alanına yazılmış dosyalarla olur (görev kimliği + yön bilgisi dosya adında/ek notta). Pano, ortak Chrome profili, oturumlar arası sürükle-bırak **yasaktır**.
2. **İzole → insan:** Yalnız üretilmiş artefakt (dosya + kısa özet) geçer. İzolede üretilmiş **çalıştırılabilir** (script/exe) insan oturumunda doğrudan koşulmaz; V2 onay matrisi (`send`/`destructive`) ve insan onayı gerekir.
3. **İnsan → izole:** Görev tanımı ve girdiler artefakt olarak yazılır. İzole oturum; insan profiline, Chrome/WhatsApp oturumuna ve DPAPI sır deposuna **erişemez** (§4 ACL'leri). Sır, geçiş artefaktının içine **asla** gömülmez.
4. **Her geçiş loglanır:** hangi artefakt, hangi yönde, hangi görev için (audit kaydı; P3 hash-chain ile uyumlu biçimde).
5. **İzole oturum kesilebilir olmalıdır:** İzole iş kill switch ile durdurulunca (L7/V4) insan oturumu ve yarım kalmış insan işi etkilenmez; durdurma, artefakt kaydına işlenir.
6. **Geri dönüş:** İzolede hatalı üretilen artefakt insan tarafında "düzeltildi" sayılmaz; görev yeniden izolede koşulur ya da insan oturumunda açıkça reddedilir.

## 4. Kod yolu: ayrı standart kullanıcı (bu makinede uygulanabilir kol)

Agent Workspace bu makinede doğrulanamadığı ve MXC olmadığı için pilot, aynı tabloyu **ayrı standart Windows kullanıcısıyla** koşar. Bu bir yedek değil, §2'nin koşulabilir hâlidir; MXC/Workspace gelirse görevler aynen oraya taşınır (`mxc-pilot.ps1 -Mode enforce -Force` politika kapısı hazırdır).

Pilot günü adımları (bu değişiklikte **koşulmadı**; onaylı pilot adımında tek tek uygulanır):

1. Standart (admin olmayan) ajan kullanıcısı oluşturun (ör. ad: `ajaniso`); güçlü, ayrı parola. İnsan hesabının parolası/token'ı bu kullanıcıya **paylaşılmaz**.
2. İzole kullanıcının erişimini NTFS ACL ile sınırlayın: kendi profili + görev klasörü + geçiş artefakt klasörü **yazılabilir**; insan profili, kit sır dizini (`secrets`) ve sistem ayarları **kapalı** (oku bile yok).
3. İzole oturuma **autologon yapmayın**; insan oturumu varsayılan açılışta kalsın. İzole işler hızlı kullanıcı değiştirme / bu kullanıcı adına zamanlanmış görev ile koşulur.
4. Pilot görevlerini (§5) izole kullanıcıyla koşun; çıktıları yalnız artefakt geçidinden insan tarafına alın (§3).
5. Pilot bitince karar (§6): kullanıcı ve görevler ya kalıcı rejime terfi eder ya da pilot kullanıcısı/görevleri kaldırılır (geri alma: kullanıcı silme + görev kaydı temizliği).

Workspace yolu (ileride): Özellik/edition uygunluğu ve `mxc`/`odr.exe` varlığı doğrulanırsa aynı §5 görevleri ayrı masaüstlü kesilebilir Workspace oturumunda tekrarlanır; adım 1–2 yerini Workspace'in kendi hesap/erişim modeline bırakır, §2–§3 değişmez.

## 5. Pilot görev listesi (3 görev) ve kabul ölçütleri

| # | Görev | Rejim ve geçiş | Kabul ölçütleri (hepsi artefakta kayıtlı olmalı) |
|---|---|---|---|
| P1 | **Kod koşumu (izole):** Kitten bağımsız küçük bir test klasöründe tek bir PowerShell/Node betiğini izole kullanıcıya koşturun (örn. `scripts/mxc-pilot.ps1` parse + `-Mode audit -Unattended` çıktısı gibi zararsız bir iş); çıktıyı artefakt olarak insan tarafına alın. | Yalnız izole; geçiş: çıktı artefaktı → insan | (a) İş izole kullanıcı altında koştu, insan oturumu etkilenmedi. (b) Yazma yalnız görev klasörü/rapor dizininde; klasör dışı yazma denemesi (varsa) deny/audit kaydı bıraktı. (c) İzole kullanıcı insan profiline ve `secrets` dizinine erişemedi (negatif test kanıtı). (d) İş yarıda kesilebilir (kill) ve insan oturumu sürüyor. |
| P2 | **Dosya işi (izole):** Verilen log/artefakt klasöründen izole oturumda özet rapor üretip rapor dizinine yazdırın; insan oturumunda yalnız okuyun. | Yalnız izole; geçiş: rapor artefaktı → insan | (a) Rapor yalnız izinli write roots altında üretildi. (b) Kaynak dosyalar değişmedi (hash/boyut önce-sonra aynı). (c) Raporda sır/PII sızıntısı yok (geçiş artefaktı tarandı). |
| P3 | **Değişim provası (iki rejim):** İnsan oturumunda bir WhatsApp **taslağı** hazırlayın (göndermeyin), artefakt olarak izoleye verin, izolede metni düzeltip artefakt olarak geri verin, insan oturumunda onay ekranında gösterin (gönderim yine insan onayına bağlı; pilot = provadır, gerçek gönderim yapılmaz). | İnsan → artefakt → izole → artefakt → insan | (a) Geçişler yalnız artefakt; pano/ortak profil kullanılmadı. (b) İzole taraf taslak dışında insan oturumuna dokunamadı. (c) Onay olmadan hiçbir gönderim olmadı; onay kartı (ne/kime) insan ekranında görüldü. (d) Her geçiş loglu. |

Pilotun genel kabulü: P1–P3'ün ölçütleri artefakt kanıtlarıyla karşılanır **ve** §2 tablosu gerçek koşumla çelişki göstermez. Karşılanmayan ölçüt, görevi "başarılı" saydırmaz; hangi sınıfın neden insan oturumunda kaldığı §6'ya risk kaydı olarak yazılır.

## 6. Pilot sonrası karar

- Ölçütler yeşilse: §2 tablosu kalıcı rejim ilan edilir; MXC gelince P1/P2 görevleri `mxc-pilot -Mode enforce -Force` kapısıyla MXC altına taşınır (U1 kabulü: 1 pilot iş + ihlal logu artefaktı).
- Ölçütlerden biri kırmızıysa: O iş sınıfı tabloda insan oturumuna geri yazılır ve gerekçesi (hangi ölçüt, hangi kanıt) bu dosyanın altına işlenir; sessizce eski rejime dönülmez.
- Ayrı kullanıcı yolu kalıcılaşırsa: kullanıcı adı, ACL özeti ve görev tanımları bu dosyaya eklenir; Workspace/MXC belirince yeniden değerlendirme koşulu (§4 son paragraf) açık kalır.

**Kabul eşlemesi (U2):** iş sınıfı → oturum tablosu = §2 ✅ · geçiş kuralları = §3 ✅ · pilot görevleri (3) + kabul ölçütleri = §5 ✅ · bu makinede Workspace/MXC yokken kod yolu = §4 ✅ · ADR-01 onayı = `EKSIKLER-2026.md` v3 ADR tablosu (mevcut karar).
