# ALT PLAN 2 (`Rev 3.0`) — BoringSSL Stealth HTTP/3, Blood `.wasm` Kazıyıcı Fabrikası, 3-Katman Dedupe & Zeki Doğrulama

> **Bağlı Ana Plan:** [ANA-PLAN-RUST-OPENCODE-2026.md](./ANA-PLAN-RUST-OPENCODE-2026.md) (`Dalga 3`)  
> **Sürüm:** `Rev 3.0` · **Kapsam Kotası:** **`6` Büyük Yazılım · `6` Büyük Skill · `6` Büyük Özellik · `7` Büyük Tool · `7` Aşama (`2.1 → 2.7`)**

---

## 1. Büyük Yazılımlar (`6` Adet — Rust `1.101.0` + Blood)

| # | Yazılım Adı | Dil / Yığın | Görevi & Eski Yazılımın Yerine Geçişi |
|---|---|---|---|
| **S2.1** | **`hajjbot-discovery` (Stealth HTTP/2/3 Keşif Motoru)** | **Rust `1.101.0`** (`wreq`/`rquest` BoringSSL Chrome146 + `lol_html` + `governor` GCRA) | `tr_discovery.py` + `tr_fresh_wave.py` + `search_accelerator.py` birleşimi; gerçek Chrome JA3/JA4/HTTP2/HTTP3 el sıkışmasıyla `403/429` duvarlarını aşar (0 LLM token!). |
| **S2.2** | **`hajjbot-validator` (Paralel Akıllı Doğrulayıcı)** | **Rust `1.101.0`** (`wreq` + `lol_html` streaming `og:title` + üstel retry FSM) | `validate.py` + `harvest_codes.py` yenilemesi; `50` kodu `<4 sn`'de doğrular, geçici `429`'u asla kalıcı dondurmaz, `639` ölü `unchecked` havuzunu arşivler. |
| **S2.3** | **`blood-scraper-sdk` (Hot-Reload `.wasm` Kazıyıcı Fabrikası)** | **Blood** (`--target wasm` + `needs { host.Http, host.Log }`, `0.2s blood check`) | Her Türkçe dizin, `t.me/s/` kanalı, `linktr.ee`/`heylink.me` ve yeni konu kaynağı için bağımsız `.wasm` kazıyıcıları! Rust'ın denetlenmiş `wreq` host fonksiyonunu çağırır (`0` TLS riski!). |
| **S2.4** | **`hajjbot-dedupe-shield` (3-Katmanlı `already_member` Kalkanı)** | **Rust `1.101.0`** (`unicode-normalization` NFKC + `moka` + `hajjbot-brain` `fastembed` cosine `>=0.92`) | Round-25B kendi-davet serabını (`%38.5` israf) **kod + NFKC ad + vektör benzerliği** ile `<%1`'e indirir (`289` mevcut katılınmış grupla tam kalkan). |
| **S2.5** | **`hajjbot-ranker` (Konu-Agnostik RRF Puanlayıcı)** | **Rust `1.101.0`** (`#[optimize(speed)]`, `fastembed` vektör prototipleri + tazelik + sohbet-açık bonusu) | `priority.py` (`767` satır) yerine regex'e boğulmayan, yeni konulara (`emlak`, `ticaret`, `bütçe`, `hac-umre`) anında adapte olan AI puanlayıcı + `selection_rationale`. |
| **S2.6** | **`blood-bscan` (Ultra-Hızlı Yerel Metin/HTML/JSONL Link Hasatçısı)** | **Blood** (`bgrep`/`bjq` çekirdeği, zero-unsafe, SIMD/LLVM) | Büyük HTML dökümleri, WA export/sohbet günlükleri, outbox ve arşiv dosyalarından milisaniyede tam 20–24 karakter `chat.whatsapp.com/` ayıklama (kanalları kesin eler!). |

---

## 2. Büyük Özellikler (`6` Adet)

1. **BoringSSL Gerçek Tarayıcı TLS/HTTP2/HTTP3 Taklidi:** Python `urllib` kaynaklı sahte `403` blokajları biter; Türkçe dizinler (`/git/` 302 zinciri dahil) ve `og:title` doğrulaması gerçek Chrome parmak iziyle akar.
2. **3-Katmanlı `already_member` Kalkanı:** (a) `wa-group-info*` → doğrudan `already_member` envanteri (asla `pending_check` olmaz!), (b) `289` mevcut grup adıyla NFKC tam eşleşme, (c) `fastembed` `>=0.92` vektör yakınlık filtresi.
3. **Blood Effect-İzole Hot-Reload Kazıyıcılar (`needs { host.Http }`):** Bir dizin HTML'i değiştiğinde OpenCode ajanı Blood'da 20 satır düzeltir → `0.2s blood check` → `blood test` (sahte HTTP ile!) → `.wasm` hot-reload (`<1 ms`).
4. **Ölü Kaynak Kesin Tasfiyesi & `governor` GCRA Pacing:** `websearch`, `ecosia`, `watmes.com`, `startpage`, `brave`, `tiktok`, `youtube` otomatik rotasyondan kalıcı silinir; Google/FB/IG saatte max `2–3` sorgu + `1×429 → 6 sa` soğuma ile 429'suz çalışır.
5. **WhatsApp `Media/Links` + Topluluk Kartopu (Snowball) Beslemesi:** Katılınan her yeni TR İslami/Umre/Hac grubu otomatik kartopu kuyruğuna girer; grup içindeki tüm geçmiş davet linkleri (`Links` sekmesi) 0-LLM kalkanıyla yeni gruplara dönüştürülür.
6. **Sıfır-Regex Çok-Konulu Vektör Genişlemesi:** Aktif konu `hac-umre` (TR İslami/Umre/Hac; sohbete açık öncelikli) iken kullanıcı tek komutla yeni konu eklediğinde 5 örnek başlıkla `fastembed` prototip vektörü oluşur ve anında yeni konuyu taramaya başlar.

---

## 3. Büyük Skills (`6` Adet)

1. **`blood-wasm-scraper-forge`:** Bozulmuş veya yeni keşfedilmiş bir dizin/forum/sosyal site için Blood dilinde `needs { host.Http }` efektli `.wasm` kazıyıcı yazma, mock-test etme ve canlıya sıcak yükleme.
2. **`stealth-http3-directory-crawler`:** `wreq` BoringSSL + `/git/` 302 takip + `t.me/s/` geriye sayfalamalı (`before=`) derin TR keşif yönetimi.
3. **`three-layer-dedupe-guardian`:** `already_member` serabını önleme, `kullanici-gruplari.csv` senkronu, vektör benzerlik eşiği kalibrasyonu ve ölü `unchecked` arşivi.
4. **`wa-snowball-campaign-driver`:** Yeni katılınan TR gruplarından `Links` sekmesi ve Topluluk alt-grupları üzerinden zincirleme (snowball) büyüme stratejisi.
5. **`slow-paced-social-hunter`:** `81-İl × 7-Avrupa-Diasporası × Mevsimsel (Ramazan/Hac 2027/Mukabele)` sorgu matrisiyle 429 yemeden Facebook/Instagram/Google avı.
6. **`multi-topic-vector-expansion`:** `hac-umre` dışında yeni konular (ör. `emlak-tr`, `ticaret-tr`, `egitim-tr`) için vektör prototipi, kaynak matrisi ve izole kampanya açma.

---

## 4. Büyük Tools (`7` Adet)

1. **`hajjbot_discovery_run`:** Seçili Rust + Blood `.wasm` keşif kollarını 0-LLM-token paralel çalıştırıp ham/yeni/dupe/429 telemetrisi döner (`r16` kalkanlı).
2. **`hajjbot_validate_fast`:** `wreq` + `lol_html` + `governor` ile taze kodları `<4 sn`'de doğrulayıp 3-katmanlı kalkandan geçirir.
3. **`hajjbot_semantic_classify`:** Herhangi bir grup adı/notu için `0`-LLM-token TR/İslami/Umre/Hac/Sohbet-Açık/Spam/Haber + `already_member` vektör kararı döner.
4. **`hajjbot_similar_groups`:** Bir grubun vektör komşularını (benzer TR grupları ve olası kopyaları) `<2 ms`'de listeler.
5. **`hajjbot_bscan_extract`:** `blood-bscan` ile büyük dosya/HTML/JSONL içinden milisaniyede tam 20–24 kar WhatsApp davet kodlarını (`channel/` hariç) ayıklar.
6. **`hajjbot_source_roi_audit`:** Her kaynak ve `.wasm` kazıyıcının gerçek `TR joined / 100 kod` dönüşümünü ve soğuma durumunu ölçer.
7. **`hajjbot_archive_invalid`:** Kalıcı ölü `unchecked` satırlarını yedekli arşivler ve `unchecked=0` hijyenini korur.

---

## 5. Aşamalı Derin Uygulama Planı (`Faz 2.1 → Faz 2.7`)

- **Faz 2.1 — Acil Veri Temizliği (Dalga 0):** `7` adet `wa-group-info-invite*` `pending_check` kaydı → `already_member`; `639` kalıcı ölü `unchecked` → `expired_archived` (`unchecked: 639 → 0`); ölü kaynak kara listesi kilidi.
- **Faz 2.2 — `hajjbot-dedupe-shield` (3-Katmanlı Kalkan):** `289` mevcut grup + DB `joined`/`already_member` NFKC + `fastembed` vektör indeksi; `wa-group-info*` → `pending_check` yasağı birim+`proptest` testleri.
- **Faz 2.3 — `hajjbot-discovery` & `hajjbot-validator` (`wreq` + `lol_html` + `governor`):** BoringSSL Chrome146 profili, `/git/` 302 çözücü, `og:title` streaming doğrulayıcı, üstel retry FSM.
- **Faz 2.4 — `blood-scraper-sdk` & İlk 6 Blood `.wasm` Kazıyıcısı:** `whatsappgruplari-din.wasm`, `kanallarim-din.wasm`, `grupbul-tr.wasm`, `groupsor-tr.wasm`, `tme-web-tr.wasm`, `linktree-heylink-tr.wasm` — her biri Blood `needs { host.Http }` + `0.2s blood check` + mock testli!
- **Faz 2.5 — `blood-bscan` Yerel Hasatçı & `snowball_queue`:** `bgrep`/`bjq` tabanlı süper-hızlı çıkarıcı + yeni katılınan TR gruplarının otomatik kartopu kuyruğuna eklenmesi.
- **Faz 2.6 — `hajjbot-ranker` (RRF + Sohbet-Açık + Çok-Konulu Prototipler):** `selection_rationale` şeffaflığı, tazelik+sohbet-açık ağırlıkları, tek-komut çok-konulu vektör geçişi.
- **Faz 2.7 — Gölge Parite & Canlı ROI Doğrulaması:** 0-LLM-token saatlik `DİZİN-RS` koşusu doğrulaması (`<8 sn`, `0` token), `already_member < %1`, `proptest` `1,000+` rastgele grup adında `%0` false-positive.
