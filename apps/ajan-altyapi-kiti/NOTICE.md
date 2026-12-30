# NOTICE — Bileşen ve Lisans Envanteri (Q7)

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 Q7 ("NOTICE/lisans envanteri yok → `NOTICE.md` + lisans tablosu") · **Durum:** ENVANTER — bu dosya hiçbir bileşeni indirmez/kurmaz; pinlerin kanonik kaynağı aşağıdaki lock dosyalarıdır, buradaki tablo onların üstünde sürüm kopyalamaz.
> **Kitin kendi lisansı:** `LICENSE` (MIT).

## 1. Sürüm pinleri nerede tutulur? (tek kaynak ilkesi)

Bu tablo sürüm sayısını **tekrarlamaz**; güncel/pinli değerler şu iki dosyadadır ve NOTICE her sürümde onlarla birlikte gözden geçirilir:

| Kaynak dosya | Ne pinler | Üreten / denetleyen script |
|---|---|---|
| `versions.lock.json` | Referans makinedeki bileşen sürümleri (`components`: node, bun, git, opencode, uv, browse, python, tailscale) + `winget list` satırları + varsa package-lock özeti | `scripts/versions-lock.ps1` (Q6) — `-Generate` / `-Check` |
| `tools-lock.json` | MCP sunucularının araç adları + şema hash'leri (rug-pull tespiti; bkz. W4) | `scripts/tools-lock.ps1` (W4) — `06-verify.ps1` içinde özeti raporlanır |

Notlar:

- Lock dosyası referans makineye özeldir; başka makinedeki farklar beklenen davranıştır (`versions-lock.ps1` başlık notu).
- `versions.lock.json`'daki `components.*` alanında ilgili bileşen `null` ise bu, "sürüm yok" değil "o koşuda ölçülmedi" demektir (örn. PATH'te bulunmayan araç). Pin her zaman lock'un o anki hâlidir; bu NOTICE o hâli kopyalamaz.
- `tools-lock.json` şu an sunucu kaydsız üretildiyse (boş liste) MCP araç pin'i **yok** demektir — tablo bunu gizlemez (§3).

## 2. Bileşen tablosu

| Bileşen | Kitteki rolü | Lisans | Sürüm pin kaynağı |
|---|---|---|---|
| OpenCode (CLI + Desktop) | Operatör/researcher ajan katmanı, kontrol düzleminin üstündeki etkileşimli oturum (`scripts/02-opencode.ps1`, `Find-OpenCode`) | MIT | `versions.lock.json` → `components.opencode` (+ winget satırı) |
| Browse (`@opencode/browse`, npm global) | Chrome MCP'si — gerçek Chrome profilinde gezinti/snapshot (`scripts/03-tools.ps1`: `npm install -g @opencode/browse`) | MIT (OpenCode ekosistemi paketi; kurulu paketin kendi `LICENSE` dosyası esastır) | `versions.lock.json` → `components.browse`; MCP araç listesi ayrıca `tools-lock.json` |
| windows-mcp (uvx ile) | Masaüstü otomasyonu MCP sunucusu (`scripts/03-tools.ps1`: `uvx --python 3.14 windows-mcp`) | MIT (dağıtımın kendi `LICENSE` dosyası esastır) | Şu an pin **yok** — bkz. §3; araç listesi `tools-lock.json` |
| uv (+ Python 3.14) | windows-mcp'yi koşturan araç/paket çalıştırıcı (`scripts/03-tools.ps1`) | MIT OR Apache-2.0 (çift lisanslı) | `versions.lock.json` → `components.uv` (+ python) |
| Node.js | Kontrol düzlemi (`src/agentd.mjs`) ve ajan CLI araçları (`scripts/07-controlplane.ps1`, winget `OpenJS.NodeJS.LTS`) | MIT | `versions.lock.json` → `components.node`; hedef sürüm politikası Q1'de (engines/CI Node 26) |
| Tailscale | Tailnet erişimi: Serve HTTPS (ADR-02 birincil yolu), ACL/tag politikası (`docs/TAILNET-ACL.md`) | İstemci: BSD-3-Clause (açık kaynak istemci); tailnet hizmeti Tailscale'in ticari şartlarına tabidir | `versions.lock.json` → `components.tailscale` (+ winget satırı) |
| RustDesk | GUI yedeği / uzaktan masaüstü (RDP kapalıyken; ADR-05) | AGPL-3.0-only (topluluk sürümü; ticari lisans ayrıca sunulur) | `versions.lock.json` → winget satırı (`RustDesk.RustDesk`); durum raporu `06-verify.ps1` R5 bölümü |
| OpenSSH (Windows) | Anahtar-only SSH erişimi (`access.ssh`); hardening kodu E3'te | BSD-tarzı OpenSSH lisansı (bileşen bildirimleri dağıtımla gelir) | `versions.lock.json` → winget/sistem bileşeni satırı; servis adı `sshd` |
| Autologon (Sysinternals) | Açılışta otomatik oturum açma (`scripts/05-system.ps1`, Sysinternals indirmesi) | Açık kaynak **değil** — Microsoft Sysinternals ücretsiz kullanım şartlarına tabi; yeniden dağıtım öncesi şartlar kontrol edilir | Pin kaynağı yok (Sysinternals zip'i sürümsüz dağıtılır); kullanılan exe `05-system.ps1`'in `tools` dizinindeki kopyadır |
| restic | Şifreli, artımlı offsite yedek (3-2-1-1-0; `scripts/backup-restic.ps1`, winget `restic.restic`) | BSD-2-Clause | `versions.lock.json` → winget satırı |

## 3. Açık pin borçları (gizlenmez)

Aşağıdakiler bu NOTICE yazıldığı tarihteki dürüst durumdur; "pinli" izlenimi verilmez:

- **windows-mcp / uvx yolu:** `03-tools.ps1` paketi sürümsüz (`uvx windows-mcp`) kurar/ön-yükler — F2/Q6 kaydı. Pin kararı (örn. `windows-mcp==<sürüm>`) ayrı bir iş olarak açılmalıdır; o güne kadar `tools-lock.json` araç-şema hash'iyle değişim görünür olur ama sürümün kendisi kilitli değildir.
- **browse (npm global):** `npm install -g @opencode/browse` sürümsüz kurulur (scripts/03-tools.ps1). Sürüm `versions.lock.json` ile sonradan kaydedilir; kurulum anında pinlenmez.
- **tools-lock boşluğu:** `tools-lock.json` sunucu kayıtsızsa W4 kontrolü "lock var ama sunucu yok" durumunu raporlar; MCP araç pin'i o koşuda yoktur.
- **Autologon:** sürüm alanı olmayan Sysinternals aracı; bütünlük kaydı (hash) istenirse Q6 işiyle ayrıca eklenmelidir.

## 4. Kullanım ilkeleri

1. **Esas olan bileşenin kendi LICENSE/NOTICE metnidir.** Bu tablo envanter özetidir, hukuki görüş değildir; bir bileşenin lisansı belirsizse ya da değişmişse kurulu dağıtımın metni esas alınır ve tablo güncellenir.
2. **Pin güncellemesi NOTICE güncellemesidir.** `versions-lock.ps1 -Generate` ya da `tools-lock.ps1 -Generate` koşulduktan sonra bu tablodaki "pin kaynağı" sütunları hâlâ doğru mu diye bakılır; lisans sütunu değişmişse tablo da değişir.
3. **AGPL/koşullu bileşenler işaretlidir:** RustDesk (AGPL-3.0) ve Autologon (Sysinternals şartları) sıradan MIT bileşenlerinden ayrı muamele görür: yeniden dağıtım, sunucu kurulumu (kendi relay) veya paketleme bu dosyadaki lisans satırı okunmadan yapılmaz.
4. **Tailscale ayrımı:** istemci lisansı ile tailnet hizmet şartları ayrı şeylerdir; ACL/Serve yapılandırması hizmet şartlarına, istemci ikilisi BSD metnine tabidir.

**Kabul eşlemesi (Q7):** `NOTICE.md` + lisans tablosu = bu dosya ✅ · sürüm pinleri tek kaynaktan (`versions.lock.json` / `tools-lock.json`) atıfla ✅ · pinsiz kalanlar açık borç olarak §3'te ✅.
