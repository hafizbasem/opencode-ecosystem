# CI-REMOTE Runbook — git remote + ilk push + ilk CI koşusu (J1)

> Amaç: `.github/workflows/ci.yml` dosyasını **gerçekten çalışır duruma** getirmek.
> Kit klasörü yerel bir git deposudur ancak **henüz ilk commit atılmadı ve remote
> tanımlı değildir** (21 Ara 2026 itibarıyla). Bu adımlar **kullanıcının kendi
> kimliğiyle** (kendi GitHub hesabı / kendi anahtarı) yapılır; token/parola bu
> dokümana veya git remote URL'sine **asla** yazılmaz.

## 0. Önkoşullar

- Git kurulu: `git --version`
- (Tercihen) GitHub CLI: `gh --version` — yoksa adımlar tarayıcı + SSH/HTTPS ile de yapılır.
- GitHub hesabı ve özel (private) bir remote deposu oluşturma yetkisi.
  Kit; sır içermemesi gereken dosyalar, `.gitignore` (`secrets/`, `*.log`, `.env`,
  `rendered/*/runtime/settings.json`, yedekler) ve gitleaks yapılandırmasıyla gelir —
  yine de ilk sürümde **private** repo önerilir.

## 1. Kimlik ve dal adı (yerel, yalnız bu depoda)

```powershell
cd C:\Users\progr\AJAN-ALTYAPI-KITI
git rev-parse --is-inside-work-tree        # "true" bekleniyor (degilse: git init)
git config user.name  "<kendi-adin>"        # ornek: "Ad Soyad"
git config user.email "<kendi-epostan>"
git branch -M main                          # ilk dal adini main yap (henuz commit yoksa ise yarar)
```

## 2. Sahnelemeden önce sır taraması

```powershell
git status --short                          # beklenen: kaynak/docs/scriptler "??"; secrets/log OLMAYACAK
# gitleaks kuruluysa (bkz. .gitleaks.toml):  gitleaks detect --no-git -s .
# Elle hizli kontrol:                        git ls-files --others --exclude-standard
```

`secrets/`, `*.log`, `.env`, restic parola dosyası, heartbeat URL'si içeren hiçbir
dosya listede görünmemeli. Görünürse **commit etme** — önce `.gitignore`'a ekle.

## 3. İlk commit

> **İlk push öncesi tek blokta (J1 hazırlık, Tur 3 D3):** Aşağıdaki sıra Bölüm 1–2'deki adımların
> özetidir. Commit'i ve push'u **kullanıcı kendi kimliğiyle** atar; ajan bu repoda commit atmaz,
> remote eklemez. Bölüm 1'deki kimlik bilgi kutusu (yalnız bu depoda `user.name`/`user.email`)
> aynen korunur — kimliği dokümana yazma.

```powershell
cd C:\Users\progr\AJAN-ALTYAPI-KITI
git rev-parse --is-inside-work-tree        # "true" bekleniyor (degilse: git init + Bolum 1)
git config user.name; git config user.email   # Bolum 1'de kendi kimliginle set edildiyse bos OLMAMALI
git status --short                          # beklenen: kaynak/docs/scriptler "??"; secrets/log OLMAYACAK
git status                                  # ayrintili durum + takip edilmeyen dosyalar
# (Bolum 2) sir taramasi: gitleaks kuruluysa  gitleaks detect --no-git -s .
git add -A
git diff --cached --stat                    # icerigi gozden gecir (sır/parola dosyasi VARSA DUR)
git commit -m "feat: ajan altyapi kiti v2.0.0 (Tur 1 + Tur 2 D2)"
git log --oneline -1
git status --short                          # beklenen: bos (temiz); degilse kalan dosyalari gozden gecir
```

## 4. Remote oluşturma ve ilk push

Seçenek A — GitHub CLI ile (private depo + push):

```powershell
gh auth login                               # tarayici/cihaz akisiyla kendi hesabinla gir
gh repo create <repo-adi> --private --source=. --remote=origin --push
```

Seçenek B — önce tarayıcıdan boş private depo oluştur, sonra SSH ile bağla:

```powershell
git remote add origin git@github.com:<kullanici>/<repo-adi>.git
git remote -v                               # token/parola icermemeli (SSH adresi kullan)
git push -u origin main
```

HTTPS kullanacaksan kimlik doğrulamayı Git Credential Manager / `gh auth` üzerinden yap;
**parolayı veya PAT'i remote URL'sine gömme** (`https://token@github.com/...` biçimi yasak).

## 5. İlk CI koşusu doğrulaması

Push, `ci.yml`'deki `validate` işini tetikler (ubuntu + windows, Node 26:
zero-dependency kontrolü, lint (`node bin/lint.mjs`), `node --test`, work/personal render, doctor).

```powershell
gh run list --limit 5                       # veya GitHub > repo > Actions sekmesi
gh run watch                                # macerayi canli izle (kimlik ayni)
```

Kontrol listesi:

- [ ] İki runner'da da (ubuntu-latest, windows-latest) `validate` **yeşil**
- [ ] Lint, test, render ve doctor adımları geçti (kırmızı adımın logunu sakla)
- [ ] Release işi yalnız tag/dispatch'te koşar — ilk push'ta koşmaması **normaldir**

Kırmızı çıkarsa: düzeltmeyi yeni commit olarak push'la; `CI-REMOTE` adımlarını
(local `git push`) tekrar etme gerekmez, her push CI'ı yeniden tetikler.

## 6. Sorun giderme

| Belirti | Çözüm |
|---|---|
| `Permission denied (publickey)` | `ssh -T git@github.com` ile testi yap; anahtarı `gh auth login` / ssh-agent ile ekle |
| Kimlik soruluyor (HTTPS) | `gh auth login` veya Credential Manager; parolayı sohbete/dokümana yazma |
| pre-commit/gitleaks durdurdu | Uyarıyı oku; sır gerçekse dosyayı geçmişten çıkar, anahtarı **rotate** et |
| CI'da Node sürüm hatası | `engines >=26` ve workflow `node-version: 26` — runner matrisi logunu kontrol et |
| Render farkı (Windows/Unix) | Render çıktısını iki runner logunda karşılaştır; satır sonu/ yol ayracı varsayımı ara |

## 7. Sonrası (koordinatör işi)

- Bu koşunun tarihini ve sonucunu `STATE.md` "Doğrulama durumu" bölümüne işle.
- İstersen README'ye CI badge ekle (remote adresi kesinleşince).
- `lint` adımı CI'a eklendi (Tur 3 D3): validate işi `node --test` öncesinde
  `node bin/lint.mjs` koşar; uzakta ilk koşusu Bölüm 5'teki ilk CI sonucuyla doğrulanacak.
