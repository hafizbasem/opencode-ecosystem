---
name: Uygulama Kur
description: Windows 11'de uygulama indirme, sessiz/arayuzlu kurulum, dogrulama ve kisa raporlama adimlari (winget + ajan_desktop_lock + Windows-MCP + browse)
---

# Uygulama İndirme ve Kurma (Windows 11 – {{machine.label}})

## 1. Kaynak belirle
- Önce `winget`: `windows_PowerShell` ile `winget search <ad>` çalıştır; resmi yayıncı paketini seç (`--id ... -e`).
- `winget`'te yoksa resmi siteyi `browse` ile `{{computed.browserTabGroup}}` sekme grubunda aç (`navigate`), resmi indirme bağlantısını doğrula ve indir (veya `windows_PowerShell` `Invoke-WebRequest` ile `%USERPROFILE%\Downloads` altına indir).
- Kaynağı belirsiz, reklam dolu, korsan veya crackli sitelerden indirme.

## 2. Kurulum
- **Sessiz `winget` (tercih edilen, fareye dokunmaz):** `winget install --id <id> -e --accept-package-agreements --accept-source-agreements` (gerekirse `--silent`). Çıktıyı ve çıkış kodunu kontrol et.
- **GUI kurulum (`.exe`/`.msi`):**
  1. Başlamadan önce `ajan_desktop_lock(action="acquire", owner="opencode:installer", ttlSec=300)` al (uzun sürerse `heartbeat`).
  2. `windows_App` ile kurulum dosyasını başlat; önce `windows_Snapshot` (gerekirse `windows_Screenshot`) ile sihirbaz adımlarını izle; `Click`/`Type`/`Shortcut` ile İleri/Next, lisans ve klasör seçeneklerini geç; gereksiz ek yazılım (toolbar, ek teklif) kutularını kaldır. Yükseltilmiş oturumda olduğun için normal kurulumlarda UAC beklenmez.
  3. Uzun kurulumlarda `windows_WaitFor` / `windows_Wait` kullan.
  4. Kurulum biter bitmez (hata olsa bile) `ajan_desktop_lock(action="release", owner="opencode:installer")` ile kilidi bırak.

## 3. Doğrula
- Kurulumun bittiğini `windows_Process` / dosya varlığıyla doğrula.
- Uygulamayı başlat (`windows_App`), açıldığını `windows_Snapshot` / `windows_Screenshot` ile teyit et.
- Mümkünse sürümü `windows_PowerShell` ile al (`(Get-Item <exe>).VersionInfo.ProductVersion`).
- Kullanıcı istediyse masaüstü kısayolu oluştur veya ayarlarını yap (fazlasını değil).

## 4. Rapor
Kısa Türkçe: uygulama adı + sürüm, kurulum yolu, nasıl kuruldu (`winget`/GUI), açılış doğrulandı mı, kısayol/ayar notu.
