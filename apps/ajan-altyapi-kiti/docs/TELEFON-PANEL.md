# Telefon Komuta Merkezi Paneli (`src/ui/panel.html` & `GET /panel`)

Bu belge, `ajan-agentd` kontrol düzleminin v3.0 mobil web kokpitini (`src/ui/panel.html`) açıklar. Panel sıfır harici bağımlılıklı, tek dosyalık ve sıkı CSP korumalıdır; `innerHTML` kullanmaz (XSS korumalı).

## Erişim (Önerilen: Same-Origin `/panel`)

`ajan-agentd` kurulduğunda `src/ui/panel.html` dosyası `%LOCALAPPDATA%\<agentRootName>\control-plane\panel.html` konumuna kopyalanır ve doğrudan `GET /panel` ucundan sunulur:

- Yerel PC'den: `http://127.0.0.1:28900/panel`
- Telefondan (Tailscale Serve HTTPS ile): `tailscale serve --bg --https 8443 http://127.0.0.1:28900` → `https://<makine>.<tailnet>.ts.net:8443/panel`
- `/panel` yalnızca sır içermeyen statik HTML kabuğunu döner; tüm API çağrıları (`Authorization: Bearer <token>`) yine zorunludur. Asla internete (Funnel/public) açma.

## v3.0 Özellikleri

- **Güvenli Token Yönetimi:** Varsayılan `sessionStorage` (sekme kapanınca silinir); isteğe bağlı *Bu cihazda hatırla* (`localStorage`) ve tek dokunuş *Tokeni sil*.
- **Canlı Sağlık + OpenCode Serve Bağlantısı:** `/v1/status` probları (`OpenCode`, `Chrome`, `Browse`, `Tailscale Serve`, RAM/Disk, yedek zekâ) ve doğrulanmış `https://*.ts.net` Serve adresine tek dokunuş geçiş.
- **Çok Makineli Filo (`GET /v1/fleet`):** `OFIS` ↔ `KISISEL` makinelerinin çevrimiçi durumunu ve gecikmesini tek ekrandan gösterir.
- **Canlı SSE İş Takibi + Görev Başlatma (`text` / `action`):** `Idempotency-Key` korumalı görev başlatma, canlı SSE akışı (`sessionId`, `model`, `toolCount`, `durationMs`) ve tek dokunuş iptal.
- **Acil Durdurma (Kill Switch):** İki aşamalı onayla `scope: "queue"` veya `scope: "all"` (`AbortSignal` + `taskkill /T /F`).
- **Masaüstü Kilidi (Hands-Off):** Canlı kilit sahibini gösterir; takılı kalan kilidi yönetici onayıyla serbest bırakır (`DELETE /v1/desktop-lock`).
- **Hafıza (`>90g` eskitme etiketli) + BM25 Arama + Doğrudan Yedek Zekâ (`/v1/ask`):** OpenCode erişilemezken bile doğrudan OpenRouter `meta/muse-ember-1.1#max` sorgusu.
- **Audit Zinciri Doğrulama (`GET /v1/audit`):** Hash-chain bütünlüğünü tek tıkla doğrular.
