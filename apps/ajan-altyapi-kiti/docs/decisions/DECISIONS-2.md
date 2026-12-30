# Kararlar 2 (ADR-07 … ADR-09) – Koordinatör, 21 Aralık 2026

> Önceki kararlar: `EKSIKLER-2026.md` v3 başlığındaki ADR-01…ADR-06.

## ADR-07 – Yerel çıkarım / NPU kullanılmayacak (U9/K5)

- **Karar:** İki PC'de de yerel LLM/embedding/NPU çıkarımı **yok**. Gerekçe çift: (1) İnce istemci ilkesi (RAM ~10/9 GB kullanılabilir, paylaşımlı entegre GPU ~2 GB); (2) donanım zaten uygun değil — Windows AI API'leri/Foundry Local "Copilot+ PC" için **40 TOPS NPU** ister, Core Ultra 5 125H sınıfı NPU bunun altında kalır.
- **Sonuç:** Phi Silica / Aion Instruct / Foundry Local kurulum listesinde yok. OCR/dikte gibi Windows AI API işleri gerekirse ayrı kararla, varsayılan kapalı opsiyon olarak ele alınır.
- **Yeniden açma koşulu:** 40 TOPS+ NPU'lu makine veya uzak GPU sunucusu geldiğinde.

## ADR-08 – `opencode machine` GA olana kadar kullanılmayacak (W5)

- **Karar:** Uzak makine yönetimi bugün Tailscale + SSH + RustDesk + `opencode pair` ile yapılır. `opencode machine` (deneysel, `machines` bayrağı arkasında) GA olunca aynı senaryo karşılaştırma testiyle değerlendirilir.
- **Yeniden açma koşulu:** Komutun deneysel bayraksız çalıştığı sürüm + pair akışıyla çakışma analizi.

## ADR-09 – İkinci tarayıcı otomasyon yolu şimdilik yok (F5/X3)

- **Karar:** Birincil yol OpenCode Browse (gerçek Chrome). Chrome DevTools MCP (v1.17.0) / Playwright MCP (0.0.86) ikisi de aktif bakımlı olduğu için **ikincil yol ancak tetikleyici olursa** kurulur: Browse'ın üst üste kopması, WebMCP debug ihtiyacı veya ağ/konsol kanıtı gerektiren hata ayıklama.
- **Kural:** Aynı Chrome profilinde iki ajan (örn. Gemini auto browse + Browse) aynı anda çalışmaz (X2).

## ADR-10 – Plan sürümü ve gözden geçirme (PM10)

- Plan sürümü: **v3** (21 Aralık 2026). İnceleme kadansı: **aylık** standart taraması (OpenCode changelog, MCP spec, Chrome sürümü, Node LTS) — her ayın ilk haftası 1 saat; bulgular yeni kodlarla Bölüm III'e eklenir.
- Kod kapanışı: madde ancak kabul testi kanıtıyla ✅ işaretlenir (test çıktısı veya artefakt yolu ile).
