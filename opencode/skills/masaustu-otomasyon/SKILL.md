---
name: Masaustu Otomasyon
description: Windows-MCP (0.9.x) bilgisayar kullanimi: UIA Snapshot onceligi, ajan_desktop_lock karsilikli dislama, F4/V8 pano protokolu ve RustDesk eskalasyonu
---

# Masaüstü Bilgisayar Kullanımı (Windows-MCP – BASEMASKA)

**Masaüstü yapılandırması:** Windows-MCP 0.9.1 (Python 3.14, ölçek 0.75, 1280x720, UIA Snapshot öncelikli, ajan_desktop_lock koordineli)

Bu skill, `windows_*` (CursorTouch/Windows-MCP) araçlarıyla fare, klavye, ekran görüntüsü ve pencere kontrolü yapılırken hız, token tasarrufu ve güvenliği bir arada tutar.

## 1. Hands-Off Politikası: `ajan_desktop_lock` Zorunluluğu
Aynı anda tek bir otomasyon fiziksel fare/klavyeye dokunabilir (zamanlanmış `agentd` işleri ile etkileşimli OpenCode Desktop/Mobile oturumları çarpışmamalıdır):
1. Çok adımlı `Click`, `Move`, `Type`, `Shortcut`, `Drag`, `Clipboard` dizisine başlamadan önce **`ajan_desktop_lock(action="acquire", owner="opencode:operator", ttlSec=180)`** çağır.
2. `acquired: false` (`conflict: true`) dönerse mevcut kilit sahibini gör; başka işin faresini bozma — kısa bekle ya da kullanıcıya bildir.
3. İş 2 dakikadan uzun sürerse `ajan_desktop_lock(action="heartbeat", owner="opencode:operator", ttlSec=180)` ile süreyi uzat.
4. İş bitince (hata veya iptal olsa bile!) **`ajan_desktop_lock(action="release", owner="opencode:operator")`** ile kilidi mutlaka bırak.

## 2. Gözlem Hiyerarşisi: UIA `Snapshot` Önce, `Screenshot` Sonra
1. **Önce `windows_Snapshot`:** Windows UI Automation (UIA) ağacı çok daha ucuz ve kesindir; buton/kutu koordinatlarını ve görünür metni buradan al. Chrome/Edge/Electron penceresi içindeysen mümkün olduğunda **`use_dom=True`** kullan (piksel maliyeti olmadan DOM öğelerini verir).
2. **Sonra `windows_Screenshot`:** UIA ağacının boş/eksik kaldığı grafik yüzeylerde, pencere düzenini görmek için veya **yüksek riskli eylem öncesi/sonrası görsel kanıt** (ör. WhatsApp mesaj gönderimi) gerektiğinde kullan.
3. Çoklu ekran düzeninden emin değilsen `windows_DisplayInventory` ile monitör koordinatlarını doğrula.

## 2.1 GUI Dayanıklılık Kuralları ve Tek Sahiplik Protokolü (G1–G10 — Kaynak Kod Kanıtlı)
- **Görev çubuğu & sabit koordinat YASAK (G1 / G2 / G10):** Açık pencere sayısı veya editör düzeni değiştiğinde eski görev çubuğu (`1249,1056`) ve input (`[705,840]`) koordinatları yanlış pencereye/editöre düşer. Görev çubuğuna koordinatla tıklama; odaklamada `windows_App(mode="switch")` veya `C:\COMPUTERUSEAGENT\whatsapp-groups\scripts\desktop-guard.ps1 focus -ProcessName ... -TitlePattern ...` kullan. Yapıştırma (`Ctrl+V`) öncesi taze `windows_Snapshot` / `windows_Screenshot` + `desktop-guard.ps1 verify-focus` ile doğru yüzeyi doğrula.
- **Odak kanıtı (G3):** `windows_App(mode="switch")` dönüş metni (`Switched to ...` / `Restored ...`) Win32 `GetForegroundWindow() == target_handle` doğrulamasından sonra üretilir — snapshot `Focused Window` satırı eksik olsa bile güvenilir kanıttır. Dinamik sohbet başlıkları için süreç adı + regex (`desktop-guard.ps1 verify-focus -ProcessName ...`) kullan.
- **`CONTROL_PREEMPTED` kesin durum makinesi (G4 — `windows_mcp/desktop/control.py`):**
  - `end_call()` durumu `"ai"`'den `"ready"`'ye döndürmez; `Snapshot`/`Screenshot` sırasında `pause_for_capture()` `_suppress=False` yapar veya görsel katman açılmazsa `state="ai", wait_seconds=0` iken bile sonraki `DIRECT` çağrıda (`Click`, `Type`, `Scroll`, `Move`, `Shortcut`, `App(switch|resize)`) `checkpoint()` **`CONTROL_PREEMPTED`** fırlatır.
  - **Kesin kurtarma:** `state="ai"` + `CONTROL_PREEMPTED` görünce veya her GUI iş dizisi bitince **`windows_ControlStatus(release=True)`** çağır (`ai → ready`, `generation += 1`). `state="user"` ise insan girişini bozma, `ceil(wait_seconds)+1` sn (`idle_timeout=10.0s`, maksimum 11 sn) bekle; hâlâ `user` ise kilidi bırak ve `browse_*`/`hajjbot_*` yoluna geç.
  - `relaxed` politikada **`Snapshot`, `Screenshot`, `PowerShell`, `Wait`, `WaitFor`, `FileSystem`, `Process(list)`, `Clipboard(get)`, `ControlStatus`** kapıya takılmaz (`DIRECT` araçlar takılır).
- **Tek Sahiplik Kilit Sırası (G8):**
  - **Katman 0:** Mümkünse GUI'ye hiç dokunma (`hajjbot_*` / `browse_*` MCP).
  - **Katman 1 (Ajan↔Ajan):** `ajan_desktop_lock(action="acquire", owner="opencode:operator", ttlSec=180)` (`agentd:*` arka plan işiyle çarpışmayı önler).
  - **Katman 2 (İnsan↔AI):** `windows_ControlStatus()` → gerekirse `release=True` ile temiz `ready` başlangıcı.
  - **Çıkış (`finally`):** Önce `windows_ControlStatus(release=True)`, sonra `ajan_desktop_lock(action="release", owner="opencode:operator")`.
- **Uzun metin devri (G7):** `>1500` karakterlik metinleri (ör. 4–6k devir notları) doğrudan sohbet kutusuna yapıştırma; `scripts\desktop-guard.ps1 handoff -Name <ad> -File <yol>` ile `logs\handoffs\*.md` dosyasına yaz ve tek satırlık dosya referansını gönder.
- **WhatsApp liste kayması, Restore ve taze ref (G5 / G6 / G9):** Liste sürekli yeniden sıralandığı için tıklama öncesi `elementFromPoint` + kesin `span[title]` + gönderim öncesi `#main header` doğrulaması zorunludur; Chrome `"Restore pages?"` sonrası boş/yeni sekme varsa ikinci WA sekmesi açmadan mevcut `wa-join` sekmesini kurtar; snapshot `ref`'lerini adım/tur arasında önbellekleme (`button` rolü dışındaki `textbox`/`searchbox` satırlarını dışla).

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
