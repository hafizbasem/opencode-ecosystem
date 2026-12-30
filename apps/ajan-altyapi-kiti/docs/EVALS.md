# Eval'ler / Golden Replay (Z5 / X6) – 21 Aralık 2026

> Bu belge `docs/GOLDEN-TASKS.md`'deki 15 görevlik golden setin nasıl koşulup skorlanacağını tanımlar. İlke (Inspect AI / agentevals kavramlarıyla): **bir kez kaydet (golden run), çok kez skorla (replay), regresyonda baseline ile karşılaştır.** Değerlendirme ara-adım iddiasına değil final-state'e göredir; GUI görevleri sahte/test verisiyle, gerçek kişilere mesaj gitmeden koşulur.

## 1. Kavram eşlemesi

| Kavram | Bu kitteki karşılığı |
|---|---|
| Task (görev senaryosu) | `GOLDEN-TASKS.md` içindeki G01–G15; her birinde önkoşul + görev + final-state kabul ölçütü vardır |
| Sample (tek koşu) | Bir görevin bir kez canlı koşulması; kanıtı ekran görüntüsü/snapshot/yol+boyut/süreç başlığıdır |
| Golden run (kayıt) | Baseline olarak işaretlenmiş, geçtiği bilinen koşu seti + kanıt dosyaları (artefakt) |
| Scorer / grader | Final-state grader: ara adımları değil §3'teki son durumu ölçen kontrol |
| Eval log (koşu kaydı) | §5 şablonundaki koşu kaydı: tarih, model, prompt/skill sürümü, görev başına geçti/kaldı, kanıt yolu |
| Replay | Kaydedilmiş koşunun grader ile yeniden skorlanması; canlı GUI koşmadan token yakmadan regresyon sinyali verir |
| Baseline karşılaştırması | Yeni koşudaki geçti/kaldı listesinin golden run ile farkı; yeni kalan = regresyon |

> Bilinir sınır: Computer-use görevleri deterministik değildir; replay burada "kaydedilmiş final-state kanıtını grader'dan tekrar geçirme" demektir, ekranı birebir yeniden oynatma değil. Prompt/model değişiminde asıl regresyon kanıtı, test hesabında **canlı** koşunun da yapılmasıdır (§4). İkisi birbirinin yerine geçmez.

## 2. Prosedür

1. **Kaydet (golden run):** Seti test makinesinde/test hesaplarıyla canlı koş. Her görev için final-state kanıtını topla (ekran görüntüsü/snapshot, dosya yolu+boyut, süreç başlığı). Sonuçları §5 şablonuyla tek artefakt olarak kaydet (`POST /v1/artifacts`, etiketler: `golden`, `z5`, tarih).
2. **Skorla:** Her görevi final-state grader ile işaretle: `geçti` / `kaldı` / `test edilemedi (neden)`. "Yaptım" beyanı skor değildir; kanıt dosyası olmayan görev `kaldı` sayılır.
3. **Baseline işaretle:** Tamamı geçen ilk koşu golden run olur. Sonraki koşularda baseline değiştirilmez; değişirse yeni baseline ayrı artefakt ve gerekçesiyle kaydedilir.
4. **Regresyonda karşılaştır:** Yeni koşuyu baseline ile karşılaştır. Yeni `kaldı` (önceden `geçti` olan görev) regresyondur; koşu yeşil sayılmaz. İyileşme (önceden `kaldı` → `geçti`) ayrıca not edilir, baseline güncelleme kararı insanındır.
5. **Raporla:** Koşu kaydını artefakt olarak bırak (§5); görev raporunda artefakt id'sini ve baseline farkını (yeni kalanlar listesi) yaz. Sessiz "set koşuldu" bildirimi kabul değildir.

Yapısal denetim (GUI sürmeden): `src/test/golden.test.mjs` setin varlığını/final-state alanını, `src/test/eval-replay.test.mjs` her görevde önkoşul + final-state alanını, benzersiz ID'leri ve önkoşul görev zincirini doğrular. Bu iki test `cd src; node --test` ile koşar; ikisi de yeşil olmadan golden set "geçerli" sayılmaz (Z5 kabul ölçütünün yapısal yarısı).

## 3. Final-state grader kuralları

- Ölçülen şey görevin **son durumu**dur; ara tıklamalar/yollar puanlanmaz. Örn. G05'te gönderim balonunun tek ve doğru saat damgasıyla görünmesi şarttır; çift gönderim tek başına `kaldı` sebebidir.
- Kanıt zorunlu: ekran görüntüsü/snapshot (WhatsApp/sekme işleri), yol+boyut/hash (dosya işleri, G11), süreç/pencere başlığı (uygulama işleri, G09/G10). Kanıt yoksa skor `kaldı`.
- Yan etki kontrolü de final-state'in parçasıdır: G01'de mesaj kutusuna dokunulmamış olması, G06'da yanlış sohbete taslak gitmemesi gibi "olmaması gereken" hâller ölçüt içinde yazılıdır.
- Araç sınıfı (V2) ihlali ölçüte aykırıdır: `send`'de hedef doğrulamasız gönderim veya `destructive`'da onaysız eylem, görev teknik olarak bitse bile `kaldı` sayılır.

## 4. Hangi değişiklikte hangi görevler koşulur?

| Değişiklik | Koşulacaklar | Gerekçe |
|---|---|---|
| **Model değişimi** (politikadaki `opencode-go/muse-ember-1.1#max` veya yedek model) | **Tam set G01–G15 canlı** + replay karşılaştırması | Model davranışı tüm yüzeyleri etkiler (X6/Z5 kabul ölçütü) |
| **Prompt değişimi** (operator/researcher agent, AGENTS.md, skill gövdesi) | Değişen prompt'un yüzeyindeki görevler + [§4.1 tablosu] | İlgili yüzeyde regresyon aranır; alakasız yüzey tekrarı gerekmez |
| **Skill değişimi** | O skill'in görevleri (§4.1) | Skill prosedürü yalnız kendi görevlerinde sınanır |
| **Araç/Browse güncellemesi** veya Chrome büyük sürüm değişimi | G01, G02, G07, G08, G14, G15 + 1 smoke görevi (X7) | Tarayıcı yüzeyi değiştiyse sekme/snapshot/handoff doğrulanır |
| **windows-mcp güncellemesi** | G09, G14 + ilgili masaüstü görevi | Masaüstü araç şeması değişebilir (M3 tool pin ile birlikte) |
| **Template/manifest değişimi** (render çıktısı) | Önce `cd src; node --test` (golden + eval-replay yapısal testleri yeşil) + etkilenen yüzeyin görevleri | Yapısal kırılma canlı koşuya çıkmadan yakalanır |

### 4.1 Prompt/skill → görev eşlemesi

| Değişen bileşen | Görevler |
|---|---|
| `operator` prompt / V1-V2 kuralları | G01–G06, G13, G15 (karantina, hedef doğrulama, durma) |
| `whatsapp-kontrol` skill'i / X4 TR matrisi | G01–G06, G13 |
| `memory` skill'i / operator hafıza bölümü | Bu setin dışında; `kind: memory` artefaktıyla yaz/oku/sil-talebi smoke testi (golden görev değildir) |
| `uygulama-kur` skill'i | G09, G10 |
| `derin-arastirma` / `researcher` | G07, G11 (sayfa okuma/indirme yüzeyi) |
| Browse/WebMCP yolu | G07, G08, G14, G15 + `docs/WEBMCP-TEST.md` prosedürü |

Tam set her seferinde koşulmaz; yukarıdaki tablo "hangi görev, hangi koşulda" sorusunun cevabıdır. Model değişimi tek istisnadır: tam set zorunludur.

## 5. Koşu kaydı (eval log) şablonu

Her koşuda aşağıdaki kayıt artefakt olarak saklanır; alanlar boş bırakılmaz.

```markdown
# Golden Koşu Kaydı (Z5)
- Tarih/saat:
- Koşu türü: canlı / replay (grader ile yeniden skorlama)
- Model (birincil + yedek):
- Prompt/skill sürümleri (hangi dosyalar değişti):
- Baseline artefakt id (karşılaştırılan golden run):
- Bu koşunun artefakt id:

| Görev | Önkoşul sağlandı mı | Sonuç (geçti/kaldı/test edilemedi) | Kanıt dosyası | Baseline'dan fark |
|---|---|---|---|---|
| G01 | | | | |
| ... | | | | |

- Yeni kalanlar (regresyon):
- İyileşmeler:
- Notlar:
```

## 6. KPI listesi (PM9 / Z3)

Kurulumda baseline ölçülür; hedefler baseline görüldükten sonra buraya işlenir. Aşağıda tanım + ölçüm kaynağı vardır, sayı uydurulmaz.

| KPI | Tanım | Ölçüm kaynağı | Ölçüm sıklığı |
|---|---|---|---|
| Setup dk | Taze kurulum başlangıcından `verify` yeşil + ilk golden smoke koşusuna kadar geçen süre | Kurulum checklist'i (A4 Sandbox koşusu) | Her kurulumda |
| Başarı % | Golden görevlerde `geçti / toplam` oranı (iş başarı % bunun kardeşidir: tamamlanan işlerin toplam işe oranı) | §5 koşu kayıtları; agentd iş durumu | Her golden koşusunda |
| Fallback % | OpenRouter yedeğiyle tamamlanan işlerin toplam işe oranı (B1 `fallbackReason` ile) | agentd log/iş kaydı | Haftalık gözden geçirme |
| Aylık $ | Aylık OpenRouter maliyeti + Go kota kullanımı (C2 `usage.cost`) | `opencode stats --cost --json` / iş kaydındaki usage | Ayda bir |
| MTTR | Arıza bildirimi/tespitinden telafi (düzeltme, geri alma veya geçici yolun devreye girmesi) tamamlanmasına kadar geçen süre | Olay talebindeki zaman damgaları (tespit, telafi) | Her olayda |

Baseline/hedef tablosu (kurulum koşusunda doldurulur):

| KPI | Baseline | Hedef | Ölçüm tarihi |
|---|---|---|---|
| Setup dk | _ölçülmedi_ | | |
| Başarı % | _ölçülmedi_ | | |
| Fallback % | _ölçülmedi_ | | |
| Aylık $ | _ölçülmedi_ | | |
| MTTR | _ölçülmedi_ | | |

## 7. Kabul özeti (Z5)

- 15 görevlik kayıt seti + final-state grader: `GOLDEN-TASKS.md` + bu belge + `eval-replay.test.mjs` ile tanımlı.
- Prompt/model değişiminde replay regresyonu yeşil: §4 matrisi uyarınca koşu yapılır; yeni kalan varsa koşu kırmızıdır ve baseline sessizce güncellenmez.
