# Tehdit Modeli (Z1) – Ajan Altyapı Kiti

> Durum: v3.1 güncel, 21 Aralık 2026. Kapsam: kişisel PC + ofis PC (Windows 11, OpenCode + Guardian eklentisi) + telefon (OpenCode Mobile) + yerel kontrol düzlemi (`agentd`, SQLite WAL) + OpenRouter yedeği.
> Yöntem: MAESTRO katmanları + STRIDE; eşleme OWASP Agentic Top 10 2026 (ASI01–ASI10, `docs/archive/EKSIKLER-2026.md` Bölüm II/L).

---

## 1. Varlıklar (assets)

| Varlık | Neden kritik | Koruma (hedef) |
|---|---|---|
| İnsan kimliği (Windows hesabı, Tailscale hesabı, telefon) | Tüm yüzeylerin anahtarı | MFA/passkey (R3), ayrı ajan hesabı (L2/K1) |
| Sırlar: OpenCode şifresi, agentd token'ları, OpenRouter anahtarı, arama API anahtarları | Ele geçerse tam kontrol | DPAPI (E1), Console'a koyma yasağı (W1), rotasyon runbook'u (Z11) |
| Chrome oturumları (WhatsApp Web dahil) | Mesajlar, hesaplar, paraya dokunan siteler | Profil izolasyonu (X5), allowedOrigins |
| Ajan yetki yüzeyi (masaüstü, PowerShell, dosya) | Prompt injection → admin eylem | V1 karantina mimarisi, V2 araç matrisi, kill switch (V4) |
| Artefakt arşivi + loglar | Üçüncü kişi verisi (WhatsApp), dedektiflik kanıtı | KVKK saklama/silme (Y2), hash-chain audit (P3) |
| Kontrol düzlemi state'i (işler, idempotency) | İş kaybı / çift gönderim | Varsayılan `node:sqlite` WAL + atomik JSON yedek (B2/v3.1) |

## 2. Güven sınırları ve akışlar

```
TELEFON (OpenCode Mobile, sesli/yazılı)
   │  QR eşleşme (5 dk, tek kullanımlık) / OpenTunnel (uçtan uca)
   ▼
OFIS/KISISEL PC ── OpenCode arka plan servisi (127.0.0.1:28894) ──► model sağlayıcısı (OpenCode Go)
   │  ├─ windows MCP (ekran/fare/klavye, insan oturumunda)      (sağlayıcı = güven sınırı dışı: prompt+görüntü gider)
   │  ├─ browse MCP (gerçek Chrome profili)                      (sayfa içeriği = güvenilmeyen veri)
   │  └─ agentd (127.0.0.1:28900, Bearer token) ──► OpenRouter yedeği (metin işleri)
   ▼
İnternet (Tailscale mesh / LAN) ── RustDesk + OpenSSH (yalnız tailnet)
```

**Sınırlar:** S1 Telefon↔PC (eşleşme/oturum) · S2 PC↔sağlayıcı (veri çıkışı) · S3 Ajan↔işletim sistemi (yetki) · S4 Ajan↔web/WhatsApp içeriği (güvenilmeyen girdi) · S5 agentd istemcisi↔agentd (token kapsamı, B8).

## 3. Tehditler (STRIDE + ASI eşlemesi)

| # | Tehdit | Sınır | ASI | Kitteki karşılık / plan kodu |
|---|---|---|---|---|
| T1 | Dolaylı prompt injection: WhatsApp/web içeriği ajana sahte talimat verir | S4 | ASI01 | V1 karantina çıkarımı + V2 onay matrisi; D2 politika hard-deny |
| T2 | Araç kötüye kullanımı: meşru araç yıkıcı parametreyle zincirlenir | S3 | ASI02 | V2 araç sınıfları; researcher salt-okunur (D3); F2 sürüm pin |
| T3 | Kimlik/yetki suistimali: ajan insan hesabıyla aynı yetki | S3 | ASI03 | ADR-01 iki rejim, L2 agent identity, B8 token kapsamları |
| T4 | Tedarik zinciri: MCP aracı/eklenti/prompt şablonu ele geçirilir | S3/S4 | ASI04 | W4 tools.lock hash pin; Q4 attestation; X7 eklenti smoke testi |
| T5 | Beklenmedik kod çalıştırma: PowerShell/eval ile RCE | S3 | ASI05 | MXC pilotu (U1), egress (V6), `researcher`'da shell/edit deny |
| T6 | Bellek zehirlenmesi: yanlış bilgi artefakt/AGENTS'ta kalıcılaşır | S4 | ASI06 | V3 trust etiketi + provenance |
| T7 | Ajanlar arası sahtecilik: subagent/hook girdisi taklit edilir | S5 | ASI07 | B7 HMAC imza; subagent girdi şeması (L5) |
| T8 | Zincirleme hata: bir işin hatası kuyruğu kilitler | S3/S5 | ASI08 | Devre kesici (B1), kill switch (V4), kuyruk tavanları (H1) |
| T9 | İnsan onayı sömürüsü: onay kartı alışkanlıkla geçiştirilir | S1 | ASI09 | V5 action-bound onay (ne/kime/tutar), sesle onay yasağı |
| T10 | Başına buyruk ajan: kapsam dışı davranış, uzun oturum sapması | S3 | ASI10 | V4 davranış tabanı + tavanlar; sahiplik/bitiş (bu belge) |
| T11 | Sır sızıntısı: log/artefakt/ekran görüntüsünde anahtar/parola | S2/S4 | — (LLM01) | E6 redaction; V7 ekran kısıtı; D2 `secrets` deny |
| T12 | Uzak erişim ele geçirme: telefon kaybolur, tailnet cihazı çalınır | S1 | ASI03 | R1/R2 kapsamlı token + ACL; `ajanctl revoke` (E7) |
| T13 | Veri çıkışı: ekran görüntüsü/WhatsApp içeriği sağlayıcıya gider | S2 | — (gizlilik) | Y2/Y3 veri haritası + saklama; V7 bölge kırpma |
| T14 | Maliyet saldırısı: döngü/token şişmesi kotayı bitirir | S2/S3 | — (unbounded consumption) | V4 tavanlar; Y5 bütçe alarmı; P2 metrikleri |

## 4. Kabul edilen riskler (bilinçli kararlar)

| Risk | Karar | Telafi |
|---|---|---|
| Ajan yükseltilmiş çalışır (kullanıcı kararı: tam yetki) | ADR-03 | V1/V2 politika + kill switch + audit; researcher izolasyonu |
| WhatsApp Web GUI otomasyonu (resmi API değil) | Düşük hacim + insan profili | V2 send onayı; kanıt saklama (Z11 ban paketi); Cloud API fizibilitesi (Y4) |
| Yedek model masaüstü aracı yok | ADR-04 | Eylem işleri `blocked`, metin işleri tamamlanır |
| Tam ekran görüntüsü sağlayıcıya gider | V7 varsayılanları | Bölge/Snapshot önceliği; hassas sekme kuralı |

## 5. Doğrulama izleri

Bu tehdit modeli, `docs/archive/EKSIKLER-2026.md` Bölüm I/II/III maddelerinin öncelik ve kabul testlerinin dayanağıdır. Her Faz 0 kapı maddesi bir tehdide karşılık gelir: E1→T11, E2→T12, E3/E4→T12, D2→T11, B1→T8/T14, B5→T8, L1/V1/V2→T1/T2, L7/V4→T10, W1→T11, Z1→bu belge.
