# Tailscale Tailnet Politikası (R2, v3.2) – Modern `grants` Örneği ve Doğrulama

> **Tarih:** 21 Aralık 2026 · **Kapsam:** R2 (G1/E2/E3; ADR-02: loopback + Tailscale Serve HTTPS birincil yol) · **Dosya:** `tailnet-policy.example.json` · **Durum:** ÖRNEK — gerçek tailnet'e insan onayıyla, adım adım uygulanır.
> **İlgili kanıtlar:** `scripts/06-verify.ps1` (Tailscale `BackendState`, key expiry, Serve özeti), `scripts/01-connectivity.ps1` (firewall'da varsayılan yalnızca SSH 22; ham `28894` kapalı).

## 1. Modern Tailscale `grants` Örneği Ne Yapar?

v3.2 itibarıyla `tailnet-policy.example.json`, eski `"acls"` sözdizimi yerine Tailscale'in modern **`"grants"`** + deklaratif **`"tests"`** yapısını kullanır:

| Bölüm | İçerik | Anlamı |
|---|---|---|
| `groups.group:operators` | Örnek operatör hesapları (**uygulamadan önce gerçek hesaplarla değiştirin**) | Tailnet'te hangi insan hesaplarının operatör sayılacağı. |
| `tagOwners` | `tag:office-agent`, `tag:personal-agent` → `group:operators` | Cihazları ajan etiketiyle **yalnız operatörler** işaretleyebilir. |
| `grants` | `group:operators` → `tag:office-agent`, `tag:personal-agent`, `ip: ["tcp:22", "tcp:443", "tcp:8443"]` | **22** = OpenSSH (anahtar-only, E3), **443** = Tailscale Serve HTTPS (OpenCode), **8443** = Tailscale Serve HTTPS (`agentd` `/panel` + `/mcp`). Ham `28894` / `28900` / `3389` portları **kapalıdır**. |
| `ssh` | `action: "check"`, `group:operators` → iki tag | Tailscale SSH (yeniden doğrulamalı `check` kipi); host OpenSSH'ten ayrıdır. |
| `tests` | Deklaratif kabul/red testleri | Operatörün `22/443/8443` erişimini, ham `28894/28900/3389` reddini ve `tag:office-agent` ↔ `tag:personal-agent` yatay erişim yasağını Admin Console kayıt öncesinde otomatik doğrular. |

Kapsam dışı her şey **varsayılan deny**'dır:

- Ajan cihazları birbirine erişemez (`tag:office-agent` ↔ `tag:personal-agent` kapalı; filo sağlık kontrolü yalnız açıkça izin verilirse 8443/443 üzerinden açılır).
- Operatör olmayan hiçbir cihaz `22/443/8443` portlarına erişemez.
- Tailscale Funnel **kapalıdır** (trafik tailnet dışına / internete çıkmaz).

## 2. Neden Eski `acls` Yerine `grants`?

| Boyut | Eski `"acls"` | Modern `"grants"` (v3.2) |
|---|---|---|
| Hedef ve port ayrımı | `"tag:office-agent:22,443"` tek string | `dst: ["tag:office-agent"]` + `ip: ["tcp:22", "tcp:443", "tcp:8443"]` ayrı ve okunabilir |
| Varsayılan eylem | Her kuralda tekrarlanan `"action": "accept"` | Kaldırıldı (varsayılan deny, grant = eklemeli izin) |
| İleri yetenekler | Yalnız L3/L4 | Hem L3/L4 (`ip`) hem uygulama yetenekleri (`app`) ve cihaz duruşu (`srcPosture`) |
| Doğrulama | Çoğunlukla manuel | Aynı dosyada deklaratif `"tests"` bloğu ile kaydetmeden önce otomatik kanıt |

## 3. Uygulama Sırası

> Sıra önemli: **önce etiketle, sonra daralt.**

1. `tailnet-policy.example.json` içindeki `kullanici1@ornek.com` adreslerini gerçek tailnet hesaplarınla değiştir.
2. Admin Console → **Machines** üzerinden ofis PC'ye `tag:office-agent`, kişisel PC'ye `tag:personal-agent` ver.
3. Admin Console → **Access Controls** editörüne `groups`, `tagOwners`, `grants`, `ssh` ve `tests` bloklarını mevcut politikanla birleştirerek ekle; `tests` bloğu yeşil geçmeden kaydetme.
4. Machines sayfasında **Device approval** açık olsun; `KeyExpiry` sürelerini `06-verify.ps1` ile takip et.

## 4. Doğrulama

1. Ajan PC'de `tailscale status --json` (`BackendState: Running`, `Self.Tags`, `Self.KeyExpiry`) ve `tailscale serve status` çalıştır.
2. Operatör cihazdan `443` (OpenCode) ve `8443` (`/panel`) HTTPS erişimini doğrula; doğrudan `:28894` ve `:28900` bağlantılarının reddedildiğini teyit et.
3. Operatör olmayan cihazdan ve ajan → ajan yönünde erişimin reddedildiğini doğrula.
