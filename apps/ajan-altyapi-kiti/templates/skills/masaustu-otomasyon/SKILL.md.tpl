---
name: Masaustu Otomasyon
description: Windows-MCP (0.9.x) bilgisayar kullanimi: UIA Snapshot onceligi, ajan_desktop_lock karsilikli dislama, F4/V8 pano protokolu ve RustDesk eskalasyonu
---

# Masaüstü Bilgisayar Kullanımı (Windows-MCP – {{machine.label}})

**Masaüstü yapılandırması:** {{computed.desktopSummary}}

Bu skill, `windows_*` (CursorTouch/Windows-MCP) araçlarıyla fare, klavye, ekran görüntüsü ve pencere kontrolü yapılırken hız, token tasarrufu ve güvenliği bir arada tutar.

## 1. Hands-Off Politikası: `ajan_desktop_lock` Zorunluluğu
Aynı anda tek bir otomasyon fiziksel fare/klavyeye dokunabilir (zamanlanmış `agentd` işleri ile etkileşimli OpenCode Desktop/Mobile oturumları çarpışmamalıdır):
1. Çok adımlı `Click`, `Move`, `Type`, `Shortcut`, `Drag`, `Clipboard` dizisine başlamadan önce **`ajan_desktop_lock(action="acquire", owner="opencode:{{opencode.agent}}", ttlSec=180)`** çağır.
2. `acquired: false` (`conflict: true`) dönerse mevcut kilit sahibini gör; başka işin faresini bozma — kısa bekle ya da kullanıcıya bildir.
3. İş 2 dakikadan uzun sürerse `ajan_desktop_lock(action="heartbeat", owner="opencode:{{opencode.agent}}", ttlSec=180)` ile süreyi uzat.
4. İş bitince (hata veya iptal olsa bile!) **`ajan_desktop_lock(action="release", owner="opencode:{{opencode.agent}}")`** ile kilidi mutlaka bırak.

## 2. Gözlem Hiyerarşisi: UIA `Snapshot` Önce, `Screenshot` Sonra
1. **Önce `windows_Snapshot`:** Windows UI Automation (UIA) ağacı çok daha ucuz ve kesindir; buton/kutu koordinatlarını ve görünür metni buradan al. Chrome/Edge/Electron penceresi içindeysen mümkün olduğunda **`use_dom=True`** kullan (piksel maliyeti olmadan DOM öğelerini verir).
2. **Sonra `windows_Screenshot`:** UIA ağacının boş/eksik kaldığı grafik yüzeylerde, pencere düzenini görmek için veya **yüksek riskli eylem öncesi/sonrası görsel kanıt** (ör. WhatsApp mesaj gönderimi) gerektiğinde kullan.
3. Çoklu ekran düzeninden emin değilsen `windows_DisplayInventory` ile monitör koordinatlarını doğrula.

## 2.1 GUI Dayanıklılık Kuralları (E1 / E2 / E3 — Ölçülmüş Dersler)
- **Sabit koordinat ezberi YASAK (E1):** Pencere boyutu veya sekme düzeni değiştiğinde eski koordinatlar yanlış yüzeye (ör. sohbet kutusu yerine kod editörüne) düşer. Yapıştırma (`Ctrl+V`) veya gönderim öncesinde mutlaka taze `windows_Snapshot` veya `windows_Screenshot` ile imlecin doğru hedef kutuda olduğunu doğrula.
- **Dinamik pencere başlığına güvenme (E2):** WhatsApp Web / Chrome pencere başlıkları aktif sohbet adıyla sürekli değişir. Pencere odaklamada başlık metni yerine **süreç adı** (`chrome`, `Antigravity`, `opencode`) veya `windows_App` / `windows_PowerShell` (`Get-Process`) kullan.
- **`CONTROL_PREEMPTED` ve `idle_timeout` protokolü (E3):** Kullanıcı fiziksel fare/klavyeye dokunduğunda Windows-MCP veya yerel kilit girişi anında keser (`CONTROL_PREEMPTED`, ~10 sn `idle_timeout`). Bu durumda aynı tıklamayı tekrarlayıp yarışa girme: hemen dur, mümkünse arka planda çalışan **`browse_*` / `hajjbot_*` MCP** yoluna geç; fiziksel giriş şartsa en az 10 sn kullanıcı boşluğu bekle veya kullanıcıya devret.

## 3. Metin Yazma ve Pano Protokolü (F4 / V8)
- **Kısa metin:** `windows_Type` kullan; kullanıcının panosuna dokunma.
- **Uzun metin / TR karakter veya emoji sorunlu yüzey:**
  1. `windows_Clipboard` ile mevcut panoyu oku ve yalnız bu iş süresince bellekte tut (loga/rapora/artefakta yazma).
  2. Metni `windows_Clipboard` ile yaz, `windows_Shortcut` (`ctrl+v`) ile yapıştır, ekranda doğrula.
  3. İş bitince (hata olsa bile) önceki pano içeriğini geri yükle.
- **V8 uyarısı:** Windows pano geçmişi veya bulut pano senkronu açıksa hassas veri/uzun metin yapıştırmadan önce dur ve bildir.

## 4. Araç Seçimi ve Kısayollar
- Uygulama açma/odaklama: kör tıklama yerine `windows_App` veya `windows_PowerShell` kullan.
- Dosya/sistem işi: GUI tıklamak yerine mümkünse `windows_PowerShell` / `windows_FileSystem` / `windows_Process` ile deterministik yap.
- Yavaş pencere/kurulum beklerken rastgele tıklama yapma; `windows_WaitFor` / `windows_Wait` kullan.

## 5. Aşılamayan Yüzeyler (Eskalasyon)
- Windows kilit ekranı, UAC güvenli masaüstü, Ctrl+Alt+Del, BitLocker/BIOS, banka/passkey doğrulaması: Windows-MCP buralara erişemez; deneme yapma.
- Kilidi bırak (`ajan_desktop_lock(action="release")`) ve net bildir: **"İnsan müdahalesi gerek: ... (RustDesk ile bağlanıp halledin)."**
