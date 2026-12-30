# Bildirim Kanalları ve Eskalasyon (S4)

> Amaç: **S4 (P2) + P5 uyarı kuralları.** Bugün agentd'nin tek bildirim yolu
> yapılandırılmış giden webhook'lardır (`settings.controlPlane.webhooks[]` +
> `AJAN_WEBHOOK_URL`); kanal/önem/eskalasyon mantığı bu belgede **alıcı taraf
> (relay) kuralı** olarak tanımlanır — agentd'nin içinde sayaç yoktur (§4'teki
> dürüstlük notuna bak). Harici heartbeat ilişkisi `docs/BESZEL-KUMA.md` (S2/S3)
> ile birlikte okunur.

## 1. Bugün çalışan yol (kodda var olan)

`src/lib/webhooks.mjs` (`WebhookDispatcher`):

- Hedefler: `AJAN_WEBHOOK_URL` ortam değişkeni (tek hedef, `events: ["*"]`) +
  `settings.controlPlane.webhooks[]` dizisi. İkisi birden kullanılabilir.
- Hedef alanları: `url` (zorunlu), `events` (olay listesi ya da `["*"]`),
  `headers` (ek başlıklar), `secret` (hedef başına HMAC anahtarı; yoksa
  `AJAN_WEBHOOK_SECRET` ortam değişkeni).
- Teslim: hedefe `POST` JSON gövde `{ event, sentAt, ...payload }`,
  `content-type: application/json`. `secret` tanımsa `x-ajan-signature:
  sha256=<hmac>` başlığı eklenir (gövde üzerinden HMAC-SHA256).
- Dayanıklılık: hedef başına 2 retry, üstel geri çekilme + jitter, 8 sn timeout;
  teslim geçmişi state'de saklanır (son 200 kayıt, restart'ta korunur;
  `/v1/status` son webhook'ları gösterir).
- Olaylar: `job.completed`, `job.failed`, `schedule.triggered`, `notify`
  (`POST /v1/notify` ile elle), `admin.kill`.

Örnek `settings.json` parçası (profildeki `controlPlane` altında):

```json
{
  "controlPlane": {
    "port": 28900,
    "webhooks": [
      { "url": "https://ntfy.sh/<rastgele-konu-adi>", "events": ["job.completed", "job.failed"] },
      { "url": "http://<relay-host>/notify/telegram", "events": ["job.failed", "notify"], "secret": "<hmac-anahtari>" },
      { "url": "http://<relay-host>/notify/pushover", "events": ["job.failed"], "secret": "<hmac-anahtari>" },
      { "url": "http://<relay-host>/notify/email", "events": ["*"], "secret": "<hmac-anahtari>" }
    ]
  }
}
```

> Profil şeması `webhooks` alanını serbest dizi olarak kabul eder
> (`profiles/profile.schema.json`); alanlar yukarıdaki gibi `url/events/
> headers/secret` olmalı. **Gerçek token/chat-id/konu adını settings'e yazma**
> — onlar relay tarafında ortam değişkeninde durur (§3).

## 2. Neden relay? (zarf çevirme sorunu)

agentd her hedefe **kendi JSON zarfını** (`{event, sentAt, ...}`) gönderir.
Telegram/Pushover/ntfy/entegre e-posta API'lerinin beklediği gövde biçimi
farklıdır (`chat_id`/`text`, `token`/`user`/`message` vb.); zarfı olduğu gibi
onlara göndermek çalışmaz. Bu yüzden mimari iki katmanlıdır:

```
agentd  --{event,...}-->  relay (ayni PC degil; VPS/ayri makine onerilir)
                              |   +-- ntfy      (konu JSON yayini)
                              |   +-- Telegram  (bot API)
                              |   +-- Pushover  (mesaj API)
                              +-- e-posta       (SMTP gonderici)
```

Relay'in işi: `event` + `title`/`message` alanlarını okuyup kanal API'sine
çevirmek, HMAC'i doğrulamak (§1'deki `secret`), ve §4'teki önem/eskalasyon
kuralını uygulamak. Tek dosyada küçük bir HTTP sunucusu yeterlidir; bu kitin
kapsamı dışındadır (relay kodu bu repoda yoktur, bilinçli).

## 3. Kanal örnekleri (relay tarafı çevirileri)

Aşağıdakiler **relay'in** ilgili servise göndereceği örneklerdir; token'lar
relay ortamında tutulur, bu belgeye gerçek değer yazılmaz.

### ntfy

ntfy telefon uygulamasına konu adı abone olunur. Hassas bilgi gönderme ve
**tahmin edilemez konu adı** kullan (herkese açık ntfy.sh'de konu adını bilen
yayını okur/görür); kendi ntfy sunucun varsa onu tercih et.

```json
POST https://ntfy.sh/
{ "topic": "<konu>", "title": "Ajan: is basarisiz", "message": "...", "priority": 4, "tags": ["warning"] }
```

Doğrudan agentd hedefi olarak `https://ntfy.sh/<konu>` da kullanılabilir
(README örneği); ancak gövde zarfı ntfy JSON biçimine uymadığı için relay
üzerinden çevirmek güvenilir yoldur (§2).

### Telegram

```json
POST https://api.telegram.org/bot<TOKEN>/sendMessage
{ "chat_id": "<kullanici-grup-id>", "text": "Ajan: is basarisiz\n..." }
```

Token relay ortam değişkeninde (`TELEGRAM_BOT_TOKEN`); botun hedef sohbete
mesaj atabildiğini ilk kurulumda test mesajıyla doğrula.

### Pushover

```json
POST https://api.pushover.net/1/messages.json
{ "token": "<app-token>", "user": "<user-key>", "title": "Ajan: kritik", "message": "...", "priority": 2 }
```

`priority: 2` acil demektir ve Pushover tarafında `retry`/`expire` ister
(süresinde onaylanmazsa tekrar çalar) — eskalasyonun son halkası için uygundur.

### E-posta

Tek başına API yoktur; relay SMTP ile gönderir (kendi sunucun veya izinli bir
sağlayıcı). E-posta en yavaş/çalınmayan kanaldır; `info` özetleri için sakla,
kritik alarmı yalnızca ona bırakma.

## 4. Önem ve eskalasyon kuralları

| Seviye | Olay | Kanal | Açıklama |
|---|---|---|---|
| `info` | `job.completed`, `schedule.triggered` | ntfy (priority 2–3, sessiz) | Günlük akış; telefonda titreşim yok |
| `warn` | `job.failed` **ilk kez**, `notify` (elle) | ntfy (priority 4) + Telegram | Bir hata; kendiliğinden geçmiş olabilir |
| `critical` | `job.failed` **ard arda 2 kez** (aynı iş/etiket, ~10 dk içinde) | Pushover `priority: 2` (acil) + Telegram + ntfy priority 5 | Telefona çalan alarm |
| `critical` | Heartbeat kesildi (Kuma down) | Kuma → telefon kanalı (§5) | PC/internet offline: agentd mesajı gidemez, alarm dışarıdan üretilir |
| `critical` | `admin.kill` | Telegram + ntfy priority 5 | Kill switch basıldı; yanlışlıkla basılmadığını doğrula |

**Dürüstlük notu (uygulama sınırı):** "ard arda 2 kez" sayacı bugün
agentd'de **yoktur**. agentd her olayı hedeflerine birer kez (retry'lı) yollar;
sayma ve seviye yükseltme relay'de (veya Kuma'da) yapılır. Plan maddesindeki
`notify.channels[]` şeması ileride kodlanırsa bu kurallar oraya taşınır;
o zamana kadar bu tablo relay'in kural defteridir, kitin davranışı değildir.

Susturma: bakım/güncelleme pencerelerinde (`scripts/update-check.ps1` raporu
sonrası) `warn` bildirimlerini geçici durdur; `critical` heartbeat alarmını
asla susturma, önce PC'yi kontrol et.

## 5. Watchdog heartbeat ile ilişki (S2/S3, BESZEL-KUMA)

İki yönlü bir hat vardır, ikisini karıştırma:

1. **Olay bildirimi (bu belge):** agentd → webhook hedefleri.
   PC çalışırken iş olaylarını taşır. PC kapanırsa/internet giderse bu yol
   **susturulmuş olamaz** — mesajı atacak kimse yoktur.
2. **Canlılık nabzı:** `runtime/agent-watchdog.ps1` her koşuda (5 dk)
   `AJAN_HEARTBEAT_URL`'yi GET ile ping'ler (tanımlı değilse sessizce atlanır).
   Karşı tarafta Uptime Kuma / healthchecks.io gibi bir **push** izlemesi ile
   dead-man's switch kurulur (`docs/BESZEL-KUMA.md` §2–3).

Yani "PC offline" alarmı **dışarıdan** üretilir: ping kesilir → Kuma down →
Kuma'nın kendi bildirim kanalı (telefon/e-posta) çalar. Heartbeat URL bir
gizlidir; git'e/dokümana yazılmaz. Alarm testi adımları BESZEL-KUMA §3'tedir.

## 6. Test adımları

1. **Elle notify:** `POST /v1/notify` (Bearer token) →
   `{ "title": "Test", "message": "bildirim testi", "event": "notify" }`.
   Yanıt `delivered` sayısı ≥1 ve relay/kanal tarafında mesaj görünür olmalı.
2. **Başarısız iş:** kasıtlı hatalı bir iş ver; `job.failed` olayının relay'e
   düştüğünü, `/v1/status` çıktısındaki son webhook kayıtlarında `ok: true`
   olduğunu gör.
3. **HMAC doğrula:** relay, `x-ajan-signature` başlığını gövde üzerinden
   doğrulasın; yanlış anahtarla gelen istek reddedilsin.
4. **Eskalasyon:** iki `job.failed`'i arka arkaya üret; ikinci olayda
   `critical` kanalının (Pushover acil) tetiklendiğini gör (relay kuralı).
5. **Heartbeat negatif test:** BESZEL-KUMA §3 adım 3 (URL'yi boşalt, bekle,
   Kuma down + telefon alarmı).

## 7. Güvenlik notları

- Webhook/relay token'ları ve ntfy konu adları **gizlidir**: settings'e düz
  token yazma, dokümana/git'e koyma; relay tarafında ortam değişkeni kullan.
- Olay yükünde iş sonucu/hata metni olabilir; mesajlara sır, parola veya
  kişisel veri (telefon/WhatsApp içeriği) koyma.
- Relay'i herkese açık internete açma: ya tailnet üzerinden dinle ya da
  HMAC + kaynak kısıtıyla koru.
- Bildirim gelmiyorsa önce `/v1/status` webhook geçmişine ve agentd loguna
  bak; sessiz hedef tanımı en sık sebeptir (`events` filtresi olayı dışarıda
  bırakıyor olabilir).

**Kabul eşlemesi (S4):** kanallar (ntfy/Telegram/Pushover/e-posta) = §3 ✅ ·
`controlPlane.webhooks` örnek JSON'u = §1 ✅ · önem/eskalasyon (2×failed →
telefon) = §4 ✅ · heartbeat ilişkisi = §5 ✅.
