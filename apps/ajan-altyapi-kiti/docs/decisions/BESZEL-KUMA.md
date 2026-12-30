# Harici Izleme: Beszel Hub + Uptime Kuma (S3)

> Amaç: **S2 dead-man's switch + S3 harici izleme.** Ajan PC'si kapanırsa, internet
> kesilirse ya da kuyruk tıkanırsa alarmın **ajan PC'sinin kendisinden gelmesi
> beklenemez** — bu yüzden izleme her zaman **ayrı bir makinede / VPS'te** çalışır.
> Beszel kaynak panosu (CPU/RAM/disk/sıcaklık/uptime), Uptime Kuma up/down ve
> push (heartbeat) izlemesi ile alarm üretir; ikisi aynı VPS'te yan yana koşabilir.

## 1. Ayrı makinede (VPS) docker-compose örnekleri

Örnekler tek `docker-compose.yml` içinde iki servisi de gösterir; yalnız birini
kullanacaksan ilgili bloğu sil. Portları dışarı açarken VPS firewall'ında yalnız
güvenilir ağa (örn. Tailscale) izin ver; yönetim arayüzlerini herkesin göreceği
şekilde internete açma.

```yaml
services:
  # --- Beszel Hub: kaynak panosu + alarm (hub) ---
  beszel:
    image: henrygd/beszel:latest
    container_name: beszel
    restart: unless-stopped
    ports:
      - "8090:8090"
    volumes:
      - ./beszel_data:/beszel

  # --- Uptime Kuma: up/down + push (heartbeat) izlemesi + bildirim ---
  uptime-kuma:
    image: louislam/uptime-kuma:1
    container_name: uptime-kuma
    restart: unless-stopped
    ports:
      - "3001:3001"
    volumes:
      - ./kuma_data:/app/data
```

Başlatma: `docker compose up -d` → Beszel: `http://<vps>:8090`, Kuma: `http://<vps>:3001`.
İlk girişte hesap/şifre oluştur, **hemen test bildirimi** gönder
(Kuma: Settings > Notifications > Test; Beszel: Settings > Alerts üzerinden eşik testi).

### Beszel ajanı (ajan PC'sinde)

Beszel Hub tek başına ajan PC'sini göremez; ajan PC'sine de ajan kur:
Hub'da **Add System** ekranının verdiği değerleri (`KEY`/`TOKEN` vb.) ajanın
ortamına yaz. Docker'lı kurulumda ajan PC'sinde koşacak compose:

```yaml
services:
  beszel-agent:
    image: henrygd/beszel-agent:latest
    container_name: beszel-agent
    restart: unless-stopped
    network_mode: host
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
    environment:
      PORT: 45876                 # ajan dinleme portu (hub buraya baglanir)
      KEY: "<Hub Add System ekranindaki KEY degeri>"
      TOKEN: "<Hub Add System ekranindaki TOKEN degeri>"
      HOST_NAME: "ajan-pc"        # Beszel panosunda gorunen ad
```

> Windows'lu ajan PC'sinde Docker yoksa Beszel'in resmî **agent binary** kurulumuna
> bak (aynı KEY/TOKEN/HOST_NAME değerleriyle). Ajanın hub'a ulaşabilmesi için
> VPS portu / Tailscale ağı açık olmalıdır.

## 2. Ajan tarafı bağlantısı: `AJAN_HEARTBEAT_URL`

`runtime/agent-watchdog.ps1` her koşuda (profildeki `watchdog.intervalMinutes`)
şu ortam değişkenini **GET** ile ping'ler; değişken yoksa adım sessizce atlanır:

```powershell
$env:AJAN_HEARTBEAT_URL   # watchdog gorevinin oturumunda gorunmeli (User scope)
```

Uptime Kuma'da **Push** tipinde bir izleme oluştur, Kuma'nın verdiği push URL'sini
(`https://<kuma-adresi>/api/push/<token>` biçimi) **User** ortam değişkeni yap:

```powershell
[Environment]::SetEnvironmentVariable('AJAN_HEARTBEAT_URL', 'https://<kuma>/api/push/<token>', 'User')
# veya: setx AJAN_HEARTBEAT_URL "https://<kuma>/api/push/<token>"
```

Ardından watchdog görevini yeniden başlat / oturumu yenile (görev, oturum açılışındaki
ortamı görür). Aynı URL biçimi healthchecks.io gibi servislerle de çalışır.

Notlar:

- Push URL bir **gizli değerdir**: URL'yi bilen biri ping atarak alarmı bastırabilir.
  URL'yi git'e / dokümana yazma, Kuma panelini de herkese açma.
- Kuma push izlemesinde **heartbeat aralığını** watchdog sıklığının üstüne ayarla
  (örn. watchdog 5 dk ise heartbeat ~10 dk) ki normal gecikmelerde alarm düşmesin.
- İsteğe bağlı ek izlemeler: ajan PC'sine ICMP ping, varsa Tailscale Serve üzerinden
  agentd/OpenCode sağlık adresine HTTP(s) izlemesi.
- Beszel tarafında alarm eşikleri: Settings > Alerts ile disk/RAM eşiklerinde uyarı tanımla.

## 3. Alarm testi adımları

1. **Normal akış:** `AJAN_HEARTBEAT_URL` tanımlı iken watchdog'u elle tetikle
   (`Start-ScheduledTask <taskPrefix>-Watchdog`) veya bir interval bekle.
   → Kuma push izlemesi **Up** (son ping taze görünür); Beszel'de ajan-PC sistemi
   çevrimiçi ve CPU/RAM/disk değerleri akıyor olmalı.
2. **Bildirim testi:** Kuma Settings > Notifications'ta kanalına **Test** gönder;
   telefonuna/e-postana gerçekten ulaştığını gör.
3. **Negatif test (heartbeat kes):** `AJAN_HEARTBEAT_URL`'yi geçici boşalt
   (`[Environment]::SetEnvironmentVariable('AJAN_HEARTBEAT_URL', $null, 'User')`),
   watchdog'u tetikle, heartbeat aralığı + grace süresi kadar **bekle**.
   → Kuma izlemesi **Down** olmalı ve bildirim gelmeli.
4. **İyileşme testi:** URL'yi geri yaz, watchdog'u tetikle.
   → İzleme **Up**'a döner, alarm kapanır.
5. **PC offline benzetimi (mümkünse):** Ajan PC'sini kapat/uyut veya Tailscale'i
   durdur, bekle. → Beszel "offline" + Kuma down alarmı eşik süresi içinde gelmeli.
   (Bu adım gerçek dead-man's switch kanıtıdır; makineyi geri açınca alarmın
   kendiliğinden kapandığını da doğrula.)

Test sonuçları ve kullanılan eşikleri `STATE.md` güncelleme notuna işle
(değerlerin kendisini — URL/token — yazma).
