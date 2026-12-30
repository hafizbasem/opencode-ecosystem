# Sekme Yonetimi (Chrome / browse araci) — v2.13.1 (KALICI KULLANICI KURALI)

Tarayici `tools.browse.*` (Code Mode `execute` icinden) ile kontrol edilir. Varsayilan sekmeler:

| Mantiksal ad | Grup | Amac | Not |
|---|---|---|---|
| `wa-web` | `wa-join` | WhatsApp Web oturumu (kullanicinin hesabi) | TEK WhatsApp sekmesi; `keepOpen:true`. Ayni anda ikinci WhatsApp sekmesi ACILMAZ ("WhatsApp is open in another window" kilidi + yavas reload). |
| `research` (opsiyonel) | `wa-research` | Google arastirmasi | Yalnizca websearch yetmezse; is bitince kapat. Captcha gelirse kapat, `websearch`e gec. |
| `fb` (opsiyonel) | `wa-fb` | Facebook'ta link avi (sadece kullanicinin oturumu, mesaj gondermeden) | Varsayilan olarak kullanma. |

## Sekme var mi kontrolu (KALICI KULLANICI KURALI — 2026-12-22)
1. `tools.browse.tabs({ action: "list" })` ciktisina bak.
2. **HİÇBİR AJAN gerekmedikçe yeni WhatsApp sekmesi AÇMAZ ve mevcut WhatsApp sekmesini YENİLEMEZ!**
   - `wa-web` (`wa-join`) yoksa veya boş/sağlıksız/QR ekranındaysa: sekme AÇMA ve YENİLEME — `wa.ps1 tab-lease observe --state missing|blank_or_wrong_url|qr --observer <rol>` (veya `hajjbot_tab_lease(action="observe", ...)`) ile Koordinatörü bilgilendir ve turu temiz kapat.
   - Link tıklama / telefon numarası yazma gibi tüm işlemler yeni sekme veya `accept?code=` URL navigasyonu ile DEĞİL, kurulu WhatsApp gruplarından birine (ör. `LINK`) yazılıp sohbet üzerinden tıklanarak yapılır (`FALLBACK_DIRECT = false`).
3. Arastirma sekmeleri: `tools.browse.navigate({ url, group: "research-<paket>" })` (tab parametresi yok) → donen `tab` id'si ile calis; is bitince `tools.browse.tabs({ action: "close", tab })`.

## Kurallar (v2.9 — bellek hijyeni)
- Sadece kendi actigin/verilen sekmeleri kullan. Baska sekmeleri kapatma; `wa-join` grubuna dokunma (yalnizca join akisi).
- **Arastirma ajanlari websearch oncelikli calisir.** Tarayici gerekirse EN FAZLA 1 sekme ac, ayni anda 2 sekme acma, is bitince/sekme basina ~30 sn icinde kapat. Tur sonunda acik sekme BIRAKMA.
- Acik kalan Google/Yandex/Instagram/TikTok/YouTube/DDG sekmeleri Chrome'u 6-8 GB'a cikarir; WhatsApp Web reload senkronu 2-3 dakikaya uzar, join gecikir.
- **WhatsApp Web yuklemesi:** "Your messages are downloading." ekrani reload sonrasi 100-160 sn surebilir; `join_flow.js` 160 sn bekler. Sabirla bekle; sayfayi tekrar tekrar yenileme (her reload senkronu bastan baslatir).
- **Iki WhatsApp sekmesi acma:** Ikinci sekme ana sekmede "WhatsApp is open in another window. Use here" kilidi olusturur; "Use here" tiklamak yeniden yukleme (2-3 dk) tetikler.
- Kullanici oturumu kapatmissa / QR istiyorsa: giris yapma, kullaniciya haber ver ve dur.
