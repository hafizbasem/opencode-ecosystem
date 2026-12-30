# Release Runbook — tag → zip + SBOM + attestation (AA2 / Q4)

> Amaç: **AA2 (SLSA 1.1 / Sigstore attestation) + Q4'ün sürüm akışını tek yerden
> işletmek.** `.github/workflows/ci.yml` içindeki `release` işi (Tur 2 D1) tag
> push'unda CycloneDX SBOM + Sigstore build-provenance attestation üretir ve zip'i
> GitHub Release'e yükler. Bu belge akışı, doğrulamayı ve geri almayı adım adım
> verir; workflow'a Tur 5'te iki küçük sertleştirme eklendi (aşağıda §6).

## 1. Önkoşullar ve sürüm bump listesi

Sürümün **tek kaynağı** kökteki `VERSION` dosyasıdır; `src/package.json`
`version` alanı onunla aynı tutulur (`CHANGELOG.md` başlığı da bunu söyler).

Tag atmadan önce:

1. `VERSION` → yeni sürüm (örn. `3.1.0`), `src/package.json` → aynı değer.
2. `CHANGELOG.md` `[Unreleased]` bölümünü `[X.Y.Z] - <tarih>` başlığına çevir.
3. Yerelde yeşil: `cd src && npm run lint && npm run ci` (syntax/ASCII/JSON + test + render + doctor) ve Windows'ta `Invoke-Pester -Path .\tests\pester -PassThru`.
4. Temiz ağaç: `git status` boş; sır/log/yedek/lock dosyası sahnelenmemiş olmalı
   (zip hariç tutmaları zaten var, ama git geçmişine sır girmemeli — bkz.
   `docs/decisions/CI-REMOTE.md` §2).
5. **Validate yeşil olmadan tag atma.** Release işi `validate` işine bağlıdır
   (`needs: validate`, Tur 5 eki): ubuntu + windows matrisi kırmızıysa release
   başlamaz.

## 2. Akış: tag `vX.Y.Z` → Release

```powershell
git commit -am "release: v3.1.0"          # VERSION + package.json + CHANGELOG ayni commit'te
git tag -a v3.1.0 -m "AJAN ALTYAPI KITI v3.1.0"
git push origin main
git push origin v3.1.0                      # <- release'i yalniz bu tetikler
```

Tag push'u iki işi koşar (`.github/workflows/ci.yml`):

| Adım | Ne olur |
|---|---|
| `validate` (ubuntu + windows, Node 24 LTS & 26) | Zero-dependency (ESM), lint, `node --test`, work/personal render, doctor, Pester |
| `release` (`needs: validate`, ubuntu) | Aşağıdaki 5 adım |

`release` işi adım adım:

1. **Sürüm eşleşmesi (yalnız tag push)** — `v` sonrası değer `VERSION` ve
   `src/package.json` ile birebir eşleşmezse iş burada durur (Tur 5 eki).
2. **Zip üret** — `ajan-altyapi-kit-<tag>.zip`. Hariç tutulanlar:
   `.git/`, `logs/`, `backups/`, `secrets/`, `AjanYedek/`, `rendered/*/runtime/`,
   `src/node_modules/`, `*.log`, `*.bak-*`, `sbom.cdx.json`, zip'in kendisi.
3. **SBOM üret** — `anchore/sbom-action`, CycloneDX JSON → `sbom.cdx.json`
   (zip'in **içinde değil**, yanında ayrı doğrulanabilir dosya olarak).
4. **Attestation** — `actions/attest-build-provenance@v2`, subject: zip + SBOM.
   Bu, GitHub'ın Sigstore tabanlı build provenance'ıdır (SLSA provenance;
   hangi repo/dal/workflow'dan, hangi commit'ten üretildiğini kanıtlar).
5. **Artifact + Release** — önce koşum artifact'ı yüklenir; tag push'undaysa
   `softprops/action-gh-release` zip + SBOM'u GitHub Release'e ekler
   (release notları otomatik üretilir).

`workflow_dispatch` ile elle koşumda release **oluşturulmaz**: zip adı
`ajan-altyapi-kit-manual-<run>.zip` olur, yalnız artifact + attestation
üretilir (deneme sürümü için).

> **Immutable releases:** Depo ayarı (Settings > General > Immutable releases)
> workflow'dan açılmaz; istenirse depo sahibi elle açar. Açılırsa yayınlanmış
> bir release/tag sonradan değiştirilemez — geri alma yolu §4'teki "yeni patch
> sürümü" olur. Açık değilse §4B'deki silme yolu kullanılabilir.

## 3. Doğrulama komutları (kullanıcı tarafı)

İndirilen zip'in gerçekten bu repo/CI'dan çıktığını, üçüncü tarafın
derlemediğini kanıtlamak için:

```powershell
# Release asset'lerini indir
gh release download v3.1.0 --repo <sahip>/<repo>

# Sigstore attestation dogrulama (zip + SBOM ayri ayri)
gh attestation verify ajan-altyapi-kit-v3.1.0.zip --repo <sahip>/<repo>
gh attestation verify sbom.cdx.json --repo <sahip>/<repo>

# Saglamlik: sha256 karsilastirmasi (istege bagli)
Get-FileHash .\ajan-altyapi-kit-v3.1.0.zip -Algorithm SHA256
```

Ek kontrol — zip içinde sır olmamalı:

```powershell
Add-Type -AssemblyName System.IO.Compression.FileSystem
$z = [IO.Compression.ZipFile]::OpenRead("$PWD\ajan-altyapi-kit-v3.1.0.zip")
$z.Entries.FullName | Where-Object { $_ -match 'secret|token|\.log$|backups' }
$z.Dispose()   # bos cikti = temiz
```

`gh attestation verify` geçerse zip + SBOM, belirtilen repodaki belirtilen
workflow koşusundan üretilmiştir demektir. Attestation **Authenticode kod
imzası değildir** (bkz. §5) — Windows güven zinciri vermez, köken kanıtı verir.

## 4. Geri alma

### A. Yayınlanmamış / koşum sürerken (tercih edilen)

```powershell
# Actions sekmesinden kosumu iptal et, sonra:
git tag -d v3.1.0
git push origin :refs/tags/v3.1.0
```

Düzeltmeyi yap, aynı sürüm numarasıyla **yeniden** tag at (henüz indiren olmadıysa
sorun yok).

### B. Yayınlanmış sürüm hatalıysa

**Önce akla gelen yol: düzelt + yeni patch sürümü çıkar** (`v3.1.1`).
Yayınlanmış sürümü kullanan makineler varsa sessizce geri çekmek yerine patch
yayınlamak ve release notuna uyarı yazmak doğrudur.

İndirilen sürüm geri çekilmek zorundaysa (sır sızıntısı vb.):

```powershell
gh release delete v3.1.0 --repo <sahip>/<repo> --yes --cleanup-tag
#  (--cleanup-tag ayni anda tag'i de siler; uzaktaki tag kalintisi icin gerekirse:)
#  git push origin :refs/tags/v3.1.0
```

Notlar:

- Silme, **Sigstore transparency log'daki attestation kaydını silmez**; kayıt
  "bu artifact bir zamanlar bu koşudan çıktı" kanıtı olarak kalır. Bu beklenen
  davranıştır.
- Aynı sürüm numarasını sessizce yeniden kullanma: indirmiş biri eski zip ile
  yeni zip'i ayırt edemez. **Patch bump yap** (`v3.1.0` silindi → düzeltme
  `v3.1.1`).
- Immutable releases açıksa silme/değiştirme zaten engellenir; geri alma
  yalnız yeni patch sürümüyle olur.
- Kurulu makinelerde otomatik "sürüm düşürme" yoktur: önceki zip'i indirip
  kurulumu tazelemek gerekir (`docs/decisions/CI-REMOTE.md` + README kurulum adımları).

## 5. İmzasız PowerShell uyarısı (U4 kararı)

Kitin PS1'leri ve zip'i **Authenticode ile imzalı değildir** ve attestation bu
boşluğu kapatmaz. Karar `docs/decisions/TRUSTED-SIGNING.md`'dedir (Tur 2, U4): Azure
Artifact Signing Public Trust bireysel başvurusu Türkiye'den uygun değil;
kit iki kişisel PC'de içeriden kullanıldığı için **"SAC kapalı PC varsayımı"**
seçildi. Pratik sonuçları:

- Smart App Control / Baseline Security Mode **etkin** bir PC'de imzasız
  scriptler bloklanabilir. Hedef PC'lerden birinde SAC açılırsa U4'teki
  "yeniden açma koşulu" tetiklenir.
- İnternetten indirilen zip'te Windows SmartScreen/MOTW uyarısı görülebilir;
  bu, zip'in bozuk olduğu anlamına gelmez — ama zip'i **yalnız attestation
  doğrulamasından geçmiş** kaynaktan al (§3), başkasından gelen kopyayı
  çalıştırmadan önce hash'i sorgula.
- Scriptleri elle çalıştırırken politika mesajı görürsen toplu `Unblock-File`
  yapma; önce dosyanın doğrulanmış zip'ten geldiğini teyit et.

## 6. Tur 5'te ci.yml'ye eklenenler ve kalan öneriler

Tur 5 (D5) bu dosyayla birlikte `release` işine iki küçük adım ekledi:

1. `needs: validate` — test matrisi kırmızıysa release başlamaz.
2. **Sürüm eşleşmesi adımı** — tag ↔ `VERSION` ↔ `src/package.json` üçlüsü
   uyuşmazsa zip üretilmeden durur.

Kalan sertleştirme önerileri (bu turun kapsamı dışı, bilinçli kayıt):

| Öneri | Gerekçe |
|---|---|
| Action'ları SHA pinleme (`actions/checkout@v5` → tam SHA) | Tedarik zinciri: majör etiket hareket edebilir (AA2 ileri adım) |
| Depoda immutable releases'i açma | Yayınlanmış sürümün değiştirilemezliği (elle depo ayarı, §2) |
| SBOM'u zip için de ek dosya olarak değil özet olarak bağlama | Bugün SBOM zip dışında ayrı dosyadır; attestation ikisini de kapsar, yeterli |
| Sigstore policy controller ile doğrulama | AA2'nin ilerisi; bugün `gh attestation verify` yeterli |

**Kabul eşlemesi (AA2):** release workflow'unda attestation adımı = mevcut ✅ ·
`gh attestation verify` kanıt adımları = §3 ✅ · immutable release notu = §2 ✅ ·
geri alma = §4 ✅.
