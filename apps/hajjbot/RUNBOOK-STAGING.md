# Staging yontemi (2026-12-21 pilot dogrulandi)

Grup: LINK | WhatsApp Grup Linkleri (katilimci: +905448993706). Amac: her link icin yeni sekme/sync (100-160sn) yerine ayni sekmede sohbetten tiklamak.

Tur adimlari:
1. wa.ps1 claim (tek ucus kilidi; claimed:false ise dur)
2. Staging sohbetine linki gonder: `TUR#<run> | <grup adi hint> | https://chat.whatsapp.com/<KOD>`
3. Sohbet icindeki linke tikla -> accept popup -> Join group / Request to join (community ise Cancel)
4. Sonucu staging'e yaz: `SONUC TUR#<run> | <STATUS> | <grup adi> | kod ...<son6> | <not>`
5. result.json yaz + wa.ps1 apply (retry: release --defer <kod> --defer-seconds 900)

Notlar: Join/istek beklemesi (120sn) ve gunluk cap (100) RUNBOOK guard ile aynidir; staging'e yazilan mesajlar kullanicinin kendi grubundadir, baska gruplara mesaj atilmaz.

Dersler (pilot tur#513, 2026-12-21):
- Sohbetten tiklama yeni sekme sync'ini kaldirir: tur ~21sn surdu (yeni sekme tasarimi 100-160sn).
- Popup, eval b.click() ile her zaman kapanmayabiliyor (topluluk Cancel sonrasi dialog kaldi). Sonuc mesaji oncesi snapshot ref ile gercek tiklama ile Close/Cancel yap ve popup'in kapandigini dogrula.
- Topluluk daveti atlanirsa cap harcanmaz (attempt:false); sonuc yine staging'e yazilir.
- YAZMA HIZI (2026-12-21 olculdu): 115 karakter browse.type ile 14.7sn, pano yapistirma (Ctrl+V) ile 1.1sn (x12.9). Uzun mesajlarda karakter-karakter yazma YOK: pano yapistir (V8: gecmis/bulut senkron kapali olmali) veya tek seferlik insertText; browse.type yalniz kisa metinde. Bridge/join kodlarinda tam-body innerText yerine #main kapsami kullanilir.
- v3.0 KODA BAGLANDI (2026-12-21): `browser/join_flow.js` varsayilan olarak `MODE = "staging"` ve `STAGING_CHAT = "LINK"` ile calisir; tek seferlik `insertText` ile yazar, sohbet icinden linke tiklar, popup kapanisini dogrular, sonucu `LINK` sohbetine maskeli kodla (`...<son6>`) yazar ve staging sohbeti bulunamazsa/hata verirse otomatik `direct` (`accept?code=`) moduna duser. Eval kirilirsa snapshot-ref yedegi devreye girer.
