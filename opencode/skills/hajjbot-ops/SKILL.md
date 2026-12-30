---
name: HajjBot Operasyonlari
description: HajjBot v2.11+ (C:\COMPUTERUSEAGENT\whatsapp-groups) icin dusuk gecikmeli MCP-oncelikli operasyon, watchdog/self-healing, staging join (~21sn), oncelikli kuyruk ve cok-kanalli WhatsApp yonetimi
---

# HajjBot Operasyonları (MCP Öncelikli — `hajjbot_*`)

Tüm HajjBot işlemleri kanonik `C:\COMPUTERUSEAGENT\whatsapp-groups` dizininde yürür. Kabuk açmak yerine doğrudan bağlı **`hajjbot_*` MCP araçlarını** kullan (~5–30 ms).

## 1. Hızlı Durum ve Watchdog
- Genel sağlık + kuyruk + cap + kilit: `hajjbot_status(include_watchdog=true)`
- Otomasyon tetik sağlığı / split-brain / eski yol kontrolü: `hajjbot_watchdog()`
- Bayat kilit/sahipsiz running ajan temizliği: `hajjbot_watchdog(heal=true)`
- Gecikmiş oturumları dürtme: `hajjbot_watchdog(heal=true, rearm=true)` (yalnız `paused=false` iken)
- Canlı 5 oturum aktivitesi: `hajjbot_live()` (~100 ms; asla `opencode-cli session export` kullanma)

## 2. Kuyruk, Araştırma ve Ön-Dedupe
- Öncelik puanlı sıradaki adaylar: `hajjbot_next(limit=6, scores=true)`
- Araştırma sonrası DB ön-dedupe: `hajjbot_check_codes(codes=[...])` veya `hajjbot_check_codes(text="...")`
- Grup arama: `hajjbot_groups_search(status="pending_check", lang="tr", limit=20)`
- Hızlı yedek / bakım: `hajjbot_cli(args=["backup", "--tag", "manual"])` veya `hajjbot_cli(args=["maintain"])`

## 3. Staging-First Join (~21 sn/tur)
1. `hajjbot_cli(args=["claim", "--note", "auto"])` — `claimed: false` ise hemen dur!
2. `C:\COMPUTERUSEAGENT\whatsapp-groups\browser\join_flow.js` (v3.0, `MODE="staging"`, `STAGING_CHAT="LINK"`) dosyasını oku ve `CODES = [next_codes[0].code]` ile çalıştır.
3. Sonucu `whatsapp-groups\result.json` yazıp `wa.ps1 apply result.json` uygula; retry/timeout ise ASLA `already_member` işaretleme, `hajjbot_cli(args=["release", "--note", "retry", "--defer", CODE, "--defer-seconds", "900"])` çağır.
4. `min_interval_seconds=120` ve `daily_cap=100` guard'larını asla aşma.

## 4. Çok-Kanallı WhatsApp (CompTIA Emekli)
- `hajjbot_channels(action="list")` ile 6 kanalın (`staging`, `celebrations`, `status`, `alerts`, `command`, `research`) durumunu ve `%TEMP%\opencode\hajjbot-icons\icon-*.png` yollarını gör.
- Eksik grupları oluşturmak için `whatsapp-groups\browser\create_groups_flow.js` akışını çalıştır; kurulan her grubu `hajjbot_channels(action="configure", channel="<ad>", created=true)` ile işaretle.
- Belirli kanala mesaj kuyruklamak için: `hajjbot_channels(action="send", channel="alerts", text="...", kind="alert")`.
