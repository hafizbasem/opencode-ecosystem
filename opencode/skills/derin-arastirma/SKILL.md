---
name: Derin Arastirma
description: Paralel researcher subagent'lari, websearch/webfetch ve gercek tarayici ile kaynakli derin arastirma yapma ve raporlama akisi
---

# Derin Araştırma Akışı (BASEMASKA)

## 1. Kapsamı netleştir
- Soruyu 3-6 araştırma açısına böl (ör. pazar, fiyat, teknik, hukuk, rakip, güncel haber, risk).
- Kullanıcı bir format/derinlik istediyse not et; istemediyse yönetici özeti + detay + kaynaklar ver.

## 2. Paralel araştırma
- Her açı için `researcher` subagent'ını `subagent` aracıyla başlat (aynı anda 2-5 tane). Promptta açıyı, kapsamı, dil ve kaynak tercihini (resmi/akademik/güncel) net yaz.
- Giriş gerektiren siteler veya araştırmacının okuyamadığı dinamik sayfalar için sen `browse_*` ile arka plan sekmesinde aç, `snapshot` ile oku; bulguları ilgili açıya ekle.
- Gerekirse ikinci tur: ilk turda eksik kalan noktalar için hedefli takip sorusu gönder.

## 3. Sentez ve doğrulama
- Kritik iddiaları (sayı, tarih, fiyat, mevzuat) en az iki bağımsız kaynakla doğrula.
- Bilgilerin tarihini kontrol et; eski kaynağı belirt.
- Çelişkileri ve emin olunmayan noktaları ayrı bölümde yaz.

## 4. Rapor
- Türkçe; başlıklar ve maddeler; her önemli iddianın yanında kaynak numarası.
- Sonda numaralı kaynak listesi (tam URL, sayfa başlığı, erişim tarihi).
- Kullanıcı istediyse raporu `C:\Users\Public\Documents\BASEMASKA-Raporlari` altına `.md` olarak kaydet (gerekirse `browse` PDF aracıyla PDF üret) ve dosya yolunu bildir.
- Kullanıcı "WhatsApp'tan gönder" dediyse raporun kısa özetini WhatsApp'ta "Kendine mesaj" sohbetine gönder (`whatsapp-kontrol` adımları).
