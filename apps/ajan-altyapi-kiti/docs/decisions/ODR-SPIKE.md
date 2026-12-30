# ODR Spike Raporu (U3) – `odr.exe` / contained MCP fizibilitesi

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 U3 (K2 ile ilişkili) · **Sonuç:** Bu makinede spike 0. adımda kilitli — `odr.exe` yok. Contained kayıt için MSIX sarmalama maliyeti aşağıda tahmin edildi; bizim iki MCP sunucumuz için ayrıca temel bir uyumsuzluk var (bkz. §4).
> **Kaynaklar:** Microsoft Learn — [odr.exe CLI](https://learn.microsoft.com/en-us/windows/ai/mcp/odr-tool), [mcp-manual](https://learn.microsoft.com/en-us/windows/ai/mcp/servers/mcp-manual), [mcp-containment](https://learn.microsoft.com/en-us/windows/ai/mcp/servers/mcp-containment), [mcp-windows-identity](https://learn.microsoft.com/en-us/windows/ai/mcp/servers/mcp-windows-identity). Belgeler "pre-release / önizleme" uyarısı taşıyor.

## 1. Bu makinede küçük spike sonucu (kanıt)

21 Ara 2026'da koşulan yoklama (salt-okuma):

```powershell
Get-Command odr.exe, odr        # -> (boş)
where.exe odr.exe               # -> INFO: Could not find files for the given pattern(s).
Test-Path $env:SystemRoot\System32\odr.exe              # False
Test-Path "$env:ProgramFiles\Microsoft\odr.exe"          # False
Test-Path "$env:LOCALAPPDATA\Microsoft\WindowsApps\odr.exe"  # False
(Get-CimInstance Win32_OperatingSystem)                  # Windows 11 Home Single Language, Build 26300
```

- **`odr.exe` bu makinede YOK.** Kayıt, listeleme veya `configure` testi yapılamadı; spike burada durdu.
- İşletim sürümü önkoşulu (Learn: build **26220.7262+**) sayısal olarak sağlanıyor (26300), ama sürüm önizleme aşamasında ve makine **Home** sürümünde — Home'da ODR kullanılabilirliği belgelerde açık değil, ayrıca test gerekir.
- `mxc` de aynı şekilde yok (bkz. `scripts/mxc-pilot.ps1` çıktısı, U1).

## 2. ODR nedir, contained koşul ne ister?

`odr.exe`, Windows On-Device Agent Registry'nin komut satırıdır: `odr mcp run|list|add|remove|configure`, ayrıca `--version`, `--verbose`.

Bir MCP sunucusunun **contained** (ayrı ajan oturumu/hesabında, izole) koşabilmesi için Learn'ün şartları:

1. Sunucu **binary (.exe)** olmalı — `uvx`/betik stdio servisleri bu haliyle contained koşamaz.
2. **Package identity** taşımalı ve **MSIX** paketi üzerinden, `AppxManifest.xml`'deki `uap3:AppExtension` (`com.microsoft.windows.ai.mcpServer`) girişiyle kaydedilmeli (+ `uap5:AppExecutionAlias`).
3. Geçerli bir `manifest.json` sunmalı: asgari alanlar `manifest_version, name, version, description, author, server, _meta`; `_meta.com.microsoft.windows` altında runtime ile birebir eşleşen `static_responses` (`initialize` + `tools/list`) tanımlı olmalı. (Bu, M3 "tool rug-pull" riskinin tersi: statik yanıtlar sunucunun gerçek araç listesiyle senkron tutulmak zorunda.)
4. Contained sunucu kendi ajan oturumunda koşar: kullanıcının dosyalarına, ayarlarına, kayıt defterine, kimlik bilgilerine, pencerelerine **doğrudan erişemez**; ek kaynak ancak paket manifestinde capability ilan edilirse ve **host uygulaması** (bizde OpenCode) kullanıcıya sorup onaylarsa açılır. İzin sunucu başına değil **host başına** verilir — bir host'a verilen capability, o host'un kullandığı tüm MCP sunucularına açılır.
5. Dikkat: contained sunucu **internete erişebilir** ("can access the internet"). Containment ≠ egress deny-by-default (V6 ile karıştırmayın).
6. MCP bundle (.mcpb) ve unpackaged uygulamalar contained **koşamaz**; onları koşturmak için "Reduce protections for agent connectors" ayarını açmak gerekir (Ayarlar > Sistem > Gelişmiş > AI components) — bu korumayı azaltır, contained sayılmaz.
7. Önizleme önkoşulları: build 26220.7262+, güncel SignTool (10.0.26100.4188+), üretimde Microsoft Trusted Root Program sertifikası (bkz. `docs/TRUSTED-SIGNING.md` — uygunluk sorunumuz orada).

## 3. MSIX sarmalama adımları ve maliyeti (tahmin)

Her sunucu için ayrı paketleme işi (U3 Çaba: L ≈ 1+ gün varsayımı doğrulandı):

1. Sunucuyu tek `.exe`'ye çevir (örn. windows-mcp için PyInstaller; browse zaten exe ama oturumu kullanıcı profilinde).
2. `manifest.json` yaz; `_meta` statik yanıtlarını sunucunun gerçek `tools/list` çıktısıyla üret (sunucu her sürümde değişirse manifest de güncellenmeli).
3. `AppxManifest.xml`'e `uap3` MCP uzantısı + `uap5` execution alias ekle; istenen capability'leri (documents/downloads vb.) ilan et.
4. MSIX'i derle (VS Windows Application Packaging projesi veya `makeappx`), imzala: yerelde test sertifikası; üretimde Trusted Root Program sertifikası (Artifact Signing uygunluğu ayrı sorun — U4).
5. Paketi kur → OS sunucuyu otomatik kaydeder; `odr.exe mcp list` ile doğrula; `odr.exe mcp configure <id>` ile izinleri/host'u ayarla.

Buradaki sürtünme: adım 2'deki statik yanıt senkronu (araç şeması her güncellemede kırılabilir) ve adım 4'teki imza uygunluğu. Maliyet yalnız "paketleme günü" değil; her MCP güncellemesinde manifest+imza tekrarı.

## 4. Karar önerisi: contained'i bizim sunuculara uygulama

**Uygulama (şimdilik) — ve U3'ün kabuldeki alternatif kolunu seçiyoruz: "contained değil" risk kaydı.**

Temel gerekçe uyumsuzluk: ADR-01 iki rejim diyor — WhatsApp/Chrome insan oturumunda, kod işleri izole. `windows-mcp` ve Browse tanımı gereği **insan oturumundaki masaüstünü/Chrome profilini** sürüyor. Contained modda ayrı ajan oturumu/ayrı masaüstü olur; kullanıcı pencerelerini göremez. Yani contained windows-mcp, işini yapamaz hâle gelir. Containment'in faydalı olacağı sınıf, **oturumdan bağımsız saf-API MCP sunucularıdır** (örn. ileride M1 kapsamında yazılacak bir `agentd` MCP sarmalayıcısı) — build 26220.7262+ ve `odr.exe` makinede belirince, öyle bir sunucuda yeniden değerlendirilir.

**Yeniden açma koşulu:** (a) `odr.exe` bu makinede/`odr mcp list` çalışır hâle gelir, (b) contained'e aday oturum-bağımsız bir MCP sunucusu vardır, (c) imza yolu çözülmüştür (U4).

**Kabul eşlemesi (U3):** spike raporu = bu dosya ✅ · MSIX maliyeti = §3 (L) ✅ · olmazsa risk kaydı = §4 ✅.
