# STATE — Kitin Mevcut Durumu

> Tek durum panosu (J5). **Sahibi: koordinatör** (günceller); ilk sürüm AJAN D2 (Tur 2),
> Tur 3 başlangıcı AJAN D3 (Ops), Tur 6 final hazırlık AJAN D6 tarafından güncellendi.
> Detaylı pano: `UYGULAMA-DURUMU.md` · Plan: `EKSIKLER-2026.md` (Plan v3, 185 aktif madde).

- **Kit sürümü:** `2.0.0` (`VERSION` kök dosyası; `src/package.json` ile aynı)
- **Lisans:** MIT (`LICENSE`)
- **Son güncelleme:** 21 Aralık 2026 (AJAN D6, Tur 6 final hazırlık)
- **Aktif tur:** Tur 6 final hazırlık — AJAN D6 (Ops): `restore-drill.ps1` restore tatbikatı,
  STATE Tur 3+4+5 bölümleri, `docs/GIT-DURUM.md` (kod tamam; J1 ilk push + gerçek restic koşumu açık)
- **Test ilerlemesi:** Tur 1 **27** → Tur 2 **42** → Tur 3 **51** → Tur 4 **66** → Tur 5 **76**
  (her tur sonu `npm run ci` / `node --test` yeşil; ayrıntılar tur bölümlerinde)

## Tur/aJan özeti

| Tur | Ajan | Kapsam | Durum |
|---|---|---|---|
| 1 | A – Güvenlik/OS | E1, E2, E3, E4, D2, W1 | ✅ tamamlandı |
| 1 | B – Kontrol düzlemi | B1, B5, B7, B8, B2-kısmi | ✅ tamamlandı |
| 1 | C – Ajanlar/Tarayıcı | V1/V2, D3, F1, X4, X6 (+F2/F3 koordinatör) | ✅ tamamlandı |
| 1 | D – Ops/CI | Q1, J1, J2, Z6, Z7, Z9, S2, Q4, Z10 | ✅ tamamlandı (kod); J1 remote adımı açık |
| 1 | Koordinatör | L7 kill switch, Z1 tehdit modeli, entegrasyon | ✅ tamamlandı |
| 2 | D2 – Ops/Verify | G1+S7 verify, I1 restic görev+restore, S3 Beszel/Kuma, J3 lint, J4/J5 sürüm dosyaları, CI-REMOTE | ✅ tamamlandı (kod) |
| 3 | D3 – Ops (+ A3/B3/C3) | CI lint adımı, S1 restic `-DryRun` doğrulama, J1 ilk-push hazırlığı, SANDBOX Hyper-V snapshot hazırlığı, STATE/CHANGELOG güncelleme (+ L3/R2/U2, B9/B11/L2/M1, N1/O1/M5) | ✅ tamamlandı (kod) |
| 4 | A4/B4/C4/D4 – Ölçüm+entegrasyon | W4 tools.lock+rug-pull, V4 davranış tabanı · M2 MCP Tasks/MRTR, P3 hash-chain audit · D4 eval-replay, Y4 Cloud API, X6 golden runbook · Z4 Langfuse uzak compose, Q6 versions-lock | ✅ tamamlandı (kod) |
| 5 | A5/B5/C5/D5 – Faz 2 genişletme | AA1/Q7/R3/R6/R5 · V4 gerçek kill, B10 problar, C4 truncated, B11 `doctor --fix` · F4/K4/L5/M6 · AA2 release sertleştirme, I3 update-check, S4 bildirim, T1 telefon paneli | ✅ tamamlandı (kod) |
| 6 | D6 – Final hazırlık | `scripts/restore-drill.ps1` (restore tatbikatı), STATE Tur 3+4+5 bölümleri, `docs/GIT-DURUM.md` | 🟢 çalışıyor (bu tur) |

## Tamamlanan kodlar (özet)

- **Faz 0 kapısı (13):** E1 DPAPI · E2 loopback pin · E3 SSH anahtar (hedef doğrulama kurulumda) ·
  E4 RDP kapalı · D2 policies hard-deny · B1 failover+blocked · B5 iptal/SSE/masaüstü kilidi ·
  L1/V1/V2 politika+onay · L7 kill switch · W1 Console notu · Z1 tehdit modeli.
- **Diğer tamamlananlar:** D1 model pinleme · B2-kısmi (prune) · B7 webhook HMAC/outbox ·
  B8 token kapsam · D3 researcher izolasyon · F1 browse probu · F2/F3 pin+screenshot env ·
  Q1 Node 26 · Q4 SBOM/attestation · J2 Pester+Sandbox doc · S2 heartbeat ·
  X4/X6 · Z6/Z7/Z9/Z10.

## Tur 1+2 tamamlananlar (kod listesi özet)

- **Tur 1:** Faz 0 kapısı 13 kod (E1–E4, D2, B1, B5, L1/L7, V1/V2, W1, Z1) + D1, B2-kısmi,
  B7, B8, D3, F1–F3, Q1, Q4, J1-yerel/J2-doküman, S2, X4/X6, Z6/Z7/Z9/Z10 (yukarıdaki özet).
- **Tur 2 (D2, aşağıda tablo):** G1+S7 verify derinleştirme · I1 restic görev+restore ·
  S3 Beszel/Kuma runbook · J3 lint iskeleti · J4/J5 `VERSION`/`CHANGELOG`/`LICENSE`/`STATE` ·
  CI-REMOTE runbook.
- **Tur 2 notları (koordinatör entegrasyonunda ayrıntı):** `windows-mcp@0.9.1` pin teyidi ·
  SQLite opsiyonel yolu · MCP hazırlığı. Bu pano ayrıntıyı şişirmez; kısa kayıt `CHANGELOG.md` içinde.

## Tur 3 tamamlananlar (D3 başlangıcı + tur geneli A3/B3/C3/D3)

- **CI lint:** `.github/workflows/ci.yml` validate işine test öncesi `node bin/lint.mjs` adımı eklendi (J3 takibi kapandı, kod).
- **S1 doğrulama:** `scripts/backup-restic.ps1 -DryRun` eklendi — `-InstallTask -DryRun` görev
  yazmadan planı raporlar, `-Restore -DryRun` restic çağırmadan/klasör açmadan raporlar
  (gerçek `-InstallTask`/`-Restore` koşumu restic'li makinede/Sandbox'ta yapılacak).
- **J1 hazırlık:** `docs/CI-REMOTE.md`'ye ilk push öncesi `git status`/first-commit bloğu eklendi
  (commit atılmadı, remote eklenmedi — kullanıcı kendi kimliğiyle yapacak).
- **Sandbox hazırlık:** `docs/SANDBOX-TEST.md`'ye Hyper-V snapshot al/koş/geri-dön adımları + kabul kutusu eklendi (koşum henüz yapılmadı).
- **Tur geneli (A3/B3/C3):** L3 MXC modu, R2 ACL, U2 pilot dokümanı (A3) · B9 tz zamanlayıcı,
  B11 CLI (jobs/logs/revoke/restore), artifact DELETE, L2 token expiry, M1 MCP stdio iskeleti (B3) ·
  N1 Console tasarımı, O1 WebMCP hazırlık, M5 onay kartı (C3).
- **Doğrulama kanıtı (Tur 3):** `npm run ci` **51/51** + lint 29 dosya + PS parse 18/0.
  Test ilerlemesi: 27 (Tur 1) → 42 (Tur 2) → **51 (Tur 3)**.

## Tur 4 tamamlananlar (A4/B4/C4/D4 — Ölçüm + entegrasyon gücü)

- **A4:** W4 tools.lock + rug-pull check, V4 davranış tabanı.
- **B4:** M2 MCP Tasks/MRTR, P3 hash-chain audit.
- **C4:** D4 eval-replay altyapısı (`scripts/eval-replay.mjs`, golden fixture), Y4 Cloud API
  tasarımı (`docs/CLOUD-API.md`), X6 golden runbook (`docs/GOLDEN-RUNBOOK.md`).
- **D4:** Z4 Langfuse uzak compose (`docker-compose.langfuse.example.yml`, `docs/LANGFUSE-REMOTE.md`),
  Q6 versions-lock (`scripts/versions-lock.ps1` + CI smoke adımı; lock JSON'ları `.gitignore`'da).
- **Doğrulama kanıtı (Tur 4):** `npm run ci` **66/66** (tek koşumda geçici 1 fail, tekrar yeşil)
  + lint 32 dosya. Test ilerlemesi: 51 → **66 (Tur 4)**.

## Tur 5 tamamlananlar (A5/B5/C5/D5 — Faz 2 genişletme)

- **A5:** AA1 sandbox kararı, Q7 NOTICE, R3 passkey, R6 WOL (`scripts/wake-on-lan.ps1`),
  R5 RustDesk verify.
- **B5:** V4 gerçek kill (AbortSignal, <5 sn testli), B10 zengin problar, C4 truncated ayrımı,
  B11 `doctor --fix`.
- **C5:** F4 pano protokolü, K4 native yüzeyler, L5 A2A kararı (`docs/A2A-DECISION.md`),
  M6 timeout pin (protocol auto probe bilinçli).
- **D5:** AA2 release sertleştirme/runbook (`release` işi `needs: validate` + tag↔sürüm eşleşmesi
  adımı, `docs/RELEASE.md`), I3 update-check (`scripts/update-check.ps1`), S4 bildirim,
  T1 telefon paneli (`docs/TELEFON-PANEL.md`, `docs/telefon-panel.html`).
- **Koordinatör düzeltmesi:** admin/kill fallback-aktif işleri de kapsıyor.
- **Doğrulama kanıtı (Tur 5):** `npm run ci` **76/76** + lint 33 dosya + PS parse 22/0.
  Test ilerlemesi: 66 → **76 (Tur 5)**.

## Tur 2 (D2) teslimleri — kodlar

| Kod | Teslim | Dosyalar |
|---|---|---|
| G1 | Tailscale derin doğrulama (`status --json`: BackendState + key expiry + Serve özeti) | `scripts/06-verify.ps1` |
| S7 | Sertleştirme kontrolleri (SecureBoot, TPM, HVCI/DeviceGuard, LSASS PPL, Defender RT) — hepsi best-effort OK/WARN | `scripts/06-verify.ps1` |
| I1 | `-InstallTask` (haftalık `<taskPrefix>-Backup`) + `-Restore` (snapshot+hedef, interactive EVET onayı, `-Force`) | `scripts/backup-restic.ps1` |
| S3 | Beszel Hub + Uptime Kuma runbook (ayrı makine compose + `AJAN_HEARTBEAT_URL` + alarm testi) | `docs/BESZEL-KUMA.md` |
| J3 | `node --check` lint iskeleti (tüm `src/**/*.mjs`) + `jsconfig.json` (checkJs false) | `src/bin/lint.mjs`, `src/package.json`, `jsconfig.json` |
| J4/J5 | `VERSION` 2.0.0, `CHANGELOG.md`, MIT `LICENSE`, bu `STATE.md` | kök dosyalar |
| CI-REMOTE | git remote + ilk push + ilk CI koşusu runbook'u | `docs/CI-REMOTE.md` |

## Açık blokajlar / sonraki adımlar

- **J1:** Git deposu yerel ve ilk commit yok; remote tanımlı değil, CI uzakta hiç koşmadı
  → `docs/CI-REMOTE.md` adımlarıyla kullanıcı kimliğiyle yapılacak
  (Tur 6 anlık durumu + yapılacak tek işlemler listesi: `docs/GIT-DURUM.md`).
- **E3:** SSH yalnız-anahtar hedef sunucuda kurulum sırasında doğrulanacak.
- **Tur 2 sonrası:** koordinatör bu panoyu ve `EKSIKLER-2026.md` işaretlerini güncelleyecek;
  `VERSION` ↔ `package.json` drift kontrolü takip işi. (Lint adımının CI'a eklenmesi Tur 3 D3'te yapıldı;
  uzakta koşması J1 ilk push'una bağlı.)
- **Ortam notu:** `engines.node >=26` hedefleniyor; koşu makinesinde ölçülen Node sürümü
  doğrulama raporunda ayrıca belirtilir.

## Doğrulama durumu (AJAN D2 koşuları, 21 Ara 2026)

- **PowerShell parse:** 17 `*.ps1` dosyasının tamamı sözdizimi hatasız.
- **`06-verify.ps1 -Unattended`:** yeni G1/S7 segmentleri hatasız koştu (yalnız OK/WARN ürettiler).
  Koşu makinesinde kit uygulanmadığı için önceden var olan kontrollerde FAIL'ler mevcuttur
  (config dosyaları, control-plane vb.) — yeni segmentlere ait FAIL yoktur.
  Tailscale derin bloğu sahte `tailscale` ile iki senaryoda doğrulandı
  (Running+uzak expiry → OK; Stopped+yakın expiry → WARN). LSASS `RunAsPPL=2` bu makinede OK.
- **`node --test` (src/):** 32/32 test geçti. **`npm run lint`:** 25 `.mjs` dosyası parse OK.
- **Ortam notu:** bu koşu makinesinde Node v24.x ölçüldü (`engines >=26` hedefiyle farklılık);
  testler yine de yeşil. Restic bu makinede kurulu değil; `-InstallTask`/`-Restore`
  yolları parse + parametre bağlama düzeyinde doğrulandı, gerçek koşu restic'li makinede yapılacak.

## Doğrulama durumu (AJAN D3 koşuları, 21 Ara 2026, Tur 3 başlangıcı)

- **PowerShell parse:** `scripts/backup-restic.ps1` sözdizimi hatasız; depodaki tüm `*.ps1` parse OK.
- **`-InstallTask -DryRun`:** görev nesneleri kuruldu, plan raporlandı (`AjanInfra-Backup`,
  Pazar 03:00, `-ApplyRetention`), `Register-ScheduledTask` çağrılmadı; kuru koşu sonrası
  bu adda görev **yok** (yazılmadı). Eksik restic/repo/parola yalnız `[UYARI]` üretti.
- **`-Restore -DryRun`:** snapshot/hedef/komut raporlandı; hedef klasör oluşmadı, restic çağrılmadı.
- **Kalan:** gerçek `-InstallTask`/`-Restore` ve Sandbox/VM koşumu restic'li + temiz ortamda yapılacak (J1/J2).

## Doğrulama durumu (AJAN D6 koşuları, 21 Ara 2026, Tur 6 final hazırlık)

- **PowerShell parse:** `scripts/restore-drill.ps1` sözdizimi hatasız; depodaki tüm `*.ps1`
  (**24 dosya**, son koşum) parse OK (0 hata).
- **`restore-drill.ps1 -DryRun`:** plan yazdırıldı (snapshot/hedef/rapor yolu + adım listesi),
  restic çağrılmadı, hedef klasör **oluşmadı** (koşu sonrası `%TEMP%\ajan-restore-drill-*` yokluğu doğrulandı).
- **`restore-drill.ps1` (DryRun'sız, bu makinede restic yok):** net `[RAPOR]` + kurulum komutu
  basıldı, dry gibi davranıldı, **exit 0**, klasör oluşmadı. Gerçek restore + SHA256 karşılaştırma
  yolu restic'li makinede koşulacak (script hedefi silmez, rapor yolunu yazdırır).
- **`node --test` (src/):** **76/76** (ilk koşum) → paralel Tur 6 testleriyle **79/79** (son koşum),
  fail yok (bu makinede Node v24.22.3; `engines >=26` hedefi CI'da). Tur 3–5 kayıtlarındaki
  51 → 66 → 76 ilerlemesiyle tutarlı; bozulma yok. Nihai sayı koordinatör entegrasyon koşumunda sabitlenir.
- **Git durumu:** bkz. `docs/GIT-DURUM.md` (0 commit, remote yok, son ölçümde 154 untracked dosya,
  ignore kontrolü `git check-ignore -v` ile doğrulandı).
