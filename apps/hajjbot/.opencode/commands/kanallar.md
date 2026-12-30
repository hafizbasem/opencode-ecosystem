---
description: Cok-kanalli WhatsApp gruplarini listele veya eksikleri ikonlariyla (CompTIA yerine) kur
agent: operator
model: opencode-go/hy4-flash#high
---

HajjBot çok-kanallı WhatsApp gruplarını yönet (CompTIA grubu emeklidir). İstek: $ARGUMENTS

1. Önce `hajjbot_channels(action="list")` çağır; hangi grupların hazır (`created: true`), hangilerinin eksik (`missing_groups`) olduğunu ve `%TEMP%\opencode\hajjbot-icons\icon-*.png` dosya durumunu gör.
2. Kullanıcı "kur" / "oluştur" dediyse:
   - `C:\COMPUTERUSEAGENT\whatsapp-groups\browser\create_groups_flow.js` dosyasını oku ve OpenCode Browse (`wa-web` sekmesi) üzerinden eksik grupları tek tek oluştur, her birine kendi `%TEMP%\opencode\hajjbot-icons\icon-*.png` profil fotoğrafını yükle.
   - Her grup açıldığında `hajjbot_channels(action="configure", channel="<kanal>", created=true)` ile işaretle.
   - `eval` hatası veya OS dosya penceresi çıkarsa `whatsapp-kontrol` skill'indeki yedek yola geç.
3. İstek boşsa veya "durum" ise yalnızca kanal tablosunu ve bekleyen outbox sayılarını kısa Türkçe raporla.
