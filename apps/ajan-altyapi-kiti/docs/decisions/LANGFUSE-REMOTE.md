# Langfuse Uzak Sunucu (VPS) + OpenCode OTLP (Z4)

> Amaç: **P1 gözlemlenebilirlik için trace backend'i ince istemciye kurma**
> tuzağından kaçmak. Langfuse self-host ClickHouse ister; bu yüzden backend
> **uzak bir VPS'te** çalışır, kit PC'lerinde **hiçbir şey kurulmaz** — PC'ler
> yalnız OpenTelemetry (OTLP HTTP) ile trace gönderir. Yerel `agentd` JSONL
> logları ops kaynağı olarak kalmaya devam eder; Langfuse onun yerini almaz.

## 1. İlke: ince istemciye hiçbir şey kurulmaz

- Langfuse + ClickHouse + Redis + Postgres (+ MinIO) yalnız VPS'te koşar
  (`docs/decisions/docker-compose.langfuse.example.yml`).
- Ajan PC'sine Docker imajı, servis veya paket **kurulmaz**. Yapılan tek şey,
  OpenCode servis ortam değişkenleriyle OTLP endpoint'ini göstermektir
  (Bölüm 3). Değişkenleri kaldırırsan PC eski hâline döner.
- Not: OTel **GenAI / OpenInference semantik şeması Development statüsünde**
  (P1 notu) — alan adları değişebilir; trace'leri uyum/audit kanıtı sayma,
  audit kaydı telemetriden bağımsız tutulur (P3).

## 2. VPS'te kurulum

Önkoşullar: VPS'te Docker + Compose v2 ve Tailscale (uzaktan erişim Bölüm 5).

```bash
cp docker-compose.langfuse.example.yml docker-compose.langfuse.yml
# .env olustur (gitignore'da; repo'ya/commit'e girmez, VPS'te tut):
#   LANGFUSE_NEXTAUTH_SECRET / LANGFUSE_SALT / LANGFUSE_ENCRYPTION_KEY
#     -> openssl rand -hex 32   (ENCRYPTION_KEY: 64 hex karakter)
#   LANGFUSE_POSTGRES_PASSWORD / LANGFUSE_CLICKHOUSE_PASSWORD
#   LANGFUSE_MINIO_ROOT_USER / LANGFUSE_MINIO_ROOT_PASSWORD -> guclu degerler
#   LANGFUSE_BIND=<vps-tailscale-ip>          (orn. 100.x.y.z; bkz. Bolum 5)
#   LANGFUSE_NEXTAUTH_URL=http://<vps-tailscale-ip>:3000
docker compose -f docker-compose.langfuse.yml up -d
docker compose -f docker-compose.langfuse.yml ps   # tum servisler healthy olmali
```

Başlatma: Langfuse UI `http://<vps-tailscale-ip>:3000` üzerinden açılır;
ilk girişte hesap/organizasyon oluştur, sonra Settings > API Keys'ten proje
(public/secret) anahtarlarını al (Bölüm 3'teki header bunlarla kurulur).

Notlar:

- **MinIO opsiyoneldir:** harici S3 uyumlu depo kullanacaksan compose'daki
  `minio` servisini ve `langfuse_minio_data` volume'unu sil,
  `LANGFUSE_S3_EVENT_UPLOAD_*` değişkenlerini harici S3'e göre ayarla
  (compose başlığı "KALDIRMA / OPSIYONEL BILESENLER" bölümüne bak).
- Web portu compose'da yalnız `LANGFUSE_BIND` adresine bağlanır; iç servislerin
  (ClickHouse/Redis/Postgres/MinIO) portları yayınlanmaz, yalnız compose içi
  ağda konuşurlar.
- İmzalara (image tag) dikkat: örnek `:3` ana sürüm pinidir; gerçek kurulu
  sürümü `versions.lock.json` notlarına işle, yükseltmeyi planlı yap.

## 3. OTLP endpoint ve OpenCode ortam değişkenleri

Langfuse OTLP **HTTP** endpoint'i (protobuf):

```
http://<vps-tailscale-ip>:3000/api/public/otel
```

Kimlik, standart OTLP header'ıyla taşınır: `Authorization: Basic <base64>`
burada base64 = `publicKey:secretKey` birleşiminin kodlanmış hâlidir.
Anahtarlar Langfuse UI'dan (Settings > API Keys) alınır; **bu dokümana,
git'e veya sohbete asla yazılmaz.**

Ajan PC'sinde (User ortam değişkeni; sonra OpenCode servisini/oturumunu
yeniden başlat — görev, oturum açılışındaki ortamı görür):

```powershell
$env:OTEL_EXPORTER_OTLP_ENDPOINT = 'http://<vps-tailscale-ip>:3000/api/public/otel'
$env:OTEL_EXPORTER_OTLP_PROTOCOL = 'http/protobuf'
$env:OTEL_EXPORTER_OTLP_HEADERS  = 'Authorization=Basic <base64(pk-lf-...:sk-lf-...)>'
# Kalici (User scope) ornek:
[Environment]::SetEnvironmentVariable('OTEL_EXPORTER_OTLP_ENDPOINT', 'http://<vps-tailscale-ip>:3000/api/public/otel', 'User')
[Environment]::SetEnvironmentVariable('OTEL_EXPORTER_OTLP_PROTOCOL', 'http/protobuf', 'User')
[Environment]::SetEnvironmentVariable('OTEL_EXPORTER_OTLP_HEADERS', 'Authorization=Basic <base64(pk-lf-...:sk-lf-...)>', 'User')
```

Notlar:

- Endpoint'e tam yol `/api/public/otel` yazılır; yol yazılmazsa trace'ler
  Langfuse'a ulaşmaz.
- `OTEL_EXPORTER_OTLP_HEADERS` bir **gizli değerdir** (proje secret anahtarı
  taşır): User ortamı/DPAPI tarafında tut, kit dosyalarına yazma.
- Kapatmak için değişkenleri boşalt (`SetEnvironmentVariable(..., $null, 'User')`)
  ve servisi yeniden başlat; PC tarafında kaldırılacak başka bir şey yoktur.
- VPS'e Tailscale Serve ile HTTPS yayınlıyorsan endpoint'i
  `https://<serve-adi>/api/public/otel` yaz; mantık aynıdır.

## 4. `agentd` loglarıyla ilişkisi

- `agentd` JSONL logları **yerel ops kaynağı olmaya devam eder** ve Langfuse'a
  log gönderilmez (21 Ara 2026 itibarıyla `src/` altında OTLP gönderimi yoktur;
  trace gönderen yalnız OpenCode tarafıdır). İş/oturum takibi, hata ve
  fallback (`fallbackReason`) izleri agentd logundan okunur.
- Langfuse tarafı yalnız LLM/araç trace'leridir (oturum, model çağrısı, araç
  span'leri). Korelasyon, zaman damgası ve varsa oturum/iş bilgisinin trace
  attribute'larıyla **insan gözüyle** kurulur; otomatik iş-id eşlemesi P1
  kapsamı tamamlanana kadar varsayılmamalıdır.
- Loglar/trace'ler hassas içerik (kullanıcı isteği, araç girdisi) taşıyabilir:
  VPS ve tailnet erişimini Bölüm 5'teki gibi tut, Langfuse tarafında veri
  saklama (retention) ayarını gözden geçir.

## 5. Güvenlik: remote erişim yalnız Tailscale/VPN

- Langfuse UI ve OTLP portu **internete açılamaz.** Erişim yalnız Tailscale
  (veya eşdeğer VPN) üzerinden olur: `LANGFUSE_BIND`'ye yalnız Tailscale IP'si
  ya da `127.0.0.1` (+ gerekirse `tailscale serve`) yaz; VPS firewall'ında
  3000'i yalnız tailnete aç.
- Compose örneği ClickHouse/Redis/Postgres/MinIO portlarını yayınlamaz; bu
  portları "sorun giderme" için bile kalıcı olarak açma.
- `.env` (anahtarlar/parolalar) VPS'te kalır, repo'ya girmez (`.gitignore`
  `.env*` dosyalarını yok sayar). İlk Langfuse hesabı güçlü parolayla açılır;
  proje secret anahtarı sızarsa **rotate** et (yeni anahtar üret, PC'deki
  `OTEL_EXPORTER_OTLP_HEADERS`'yi güncelle, servisi yeniden başlat).
- Yedek: VPS tarafında volume'leri (Postgres/ClickHouse/MinIO) yedek planına
  al; trace deposu kaybolursa geçmiş trace'ler geri gelmez (agentd logları
  yine yerelde durur).

## 6. Doğrulama adımları

1. **Kurulum:** VPS'te compose'u kaldır, `ps` çıktısında web/worker/ClickHouse/
   Redis/Postgres (+ MinIO) servislerinin sağlıklı olduğunu gör.
2. **UI erişimi:** tailnet içinden `http://<vps-tailscale-ip>:3000` açılmalı;
   **tailnet dışından** aynı adrese ulaşılamamalı (negatif test).
3. **Trace akışı:** PC'de Bölüm 3'teki değişkenleri User scope'a yaz, OpenCode
   servisini yeniden başlat, kısa bir iş koş (örn. tek turluk soru).
   → Langfuse > Traces'te yeni trace görünmeli. Görünmüyorsa sırayla bak:
   endpoint tam yolu, Basic header, PC'den VPS'e Tailscale erişimi.
4. **agentd etkilenmedi:** `agentd` logları akmaya devam etmeli; OTLP kapalı
   iken önceki davranış (log + iş kuyruğu) aynen sürmeli.
5. **Kapatma testi:** `OTEL_EXPORTER_OTLP_*` değişkenlerini boşalt, servisi
   yeniden başlat → yeni trace gitmemeli; PC'de kaldırılacak başka öğe yok.

Kaldırma (VPS): önce Bölüm 5'teki yedek notunu uygula, sonra
`docker compose -f docker-compose.langfuse.yml down -v` ve VPS'teki `.env`'i
güvenli sil. MinIO'yu harici S3 ile değiştirme adımları compose başlığındadır.
