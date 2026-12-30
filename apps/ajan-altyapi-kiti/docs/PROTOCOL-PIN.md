# MCP Protokol Pin Kararı (M6) – Timeout Pinli, Protocol Auto Probe

> **Tarih:** 21 Aralık 2026 · **Kapsam:** `docs/archive/EKSIKLER-2026.md` M6 (`mcp.servers.windows` için `protocol`, `timeout`, `codemode` tanımlı değildi) · **Uygulama:** `src/lib/render.mjs` → `servers.windows` (render çıktısı `opencode/opencode.jsonc`) · **Kaynak:** OpenCode MCP docs (https://opencode.ai/docs/mcp-servers/) ve config şeması (`Mcp.LocalConfigEncoded`, `Mcp.Protocol`).

## 1. Pinned timeout değerleri

Render çıktısında `servers.windows.timeout` nesnesi olarak yazılır (pozitif tamsayı **milisaniye**):

| Alan | Değer | Açıklama |
|---|---|---|
| `startup` | `45000` (45 sn) | Transport bağlantısı + sunucu başlatma. OpenCode varsayılanı 30 sn; `uvx` ile soğuk başlayan `windows-mcp@0.9.1` için 45 sn'ye çıkarıldı. Not: startup süresi model isteğinin araç bekleme süresini uzatmaz (OpenCode her sunucu kurulumundan en çok ~2 sn bekler, gerisi arka planda hazır olur) |
| `catalog` | `30000` (30 sn) | Araç/prompt/kaynak listeleme. OpenCode varsayılanı ile aynı, açıkça pinlendi |
| `execution` | `600000` (600 sn) | Araç çağrısı yürütme. Kontrol düzlemi iş zaman aşımı (`jobTimeoutMs: 600000`) ile hizalı: tek MCP çağrısı iş sınırını sessizce aşamaz |

## 2. Karar: `protocol` alanı EKLENMEDİ (auto probe sürüyor)

`servers.windows`'a `protocol` yazılmaz; alan yokluğu OpenCode'da **`auto` varsayılanı** demektir: istemci önce `server/discover` ile MCP **2026-07-28** revizyonunu yoklar, sunucu desteklemiyorsa klasik `initialize` el sıkışmasına (legacy, ≤2025-11-25) düşer.

Gerekçe:

1. `windows-mcp@0.9.1`'in 2026-07-28 destekleyip desteklemediği bu makinede kanıtlanmış değildir. `protocol: "2026-07-28"` pinlemek, sunucu legacy ise bağlantıyı **fail** eder — bilinmeyen sunucuda güvensiz.
2. Tersi pin (`legacy`) probe'u atlar ama 2026 yeteneklerini ve gelecek sürüm uyumunu baştan kapatır; kazancı yalnız kısa bir probe sürecidir.
3. Auto probe bilinmeyen sunucularda güvenlidir: destekleyen sunucuda yeni revizyon, desteklemeyende legacy ile devam edilir. Pin ancak **kanıtla** konur.

**Yeniden açma koşulu:** Pinli `windows-mcp` sürümünün 2026-07-28'i `server/discover` ile gerçekten konuştuğu bir kanıt artefaktıyla gösterilirse `protocol: "2026-07-28"` pinlemesi ayrı görev olarak değerlendirilir. Bilinen eski sunucu için `legacy` pini yalnız o sunucunun kanıtlı kaydıyla eklenir.

## 3. `pool` varsayılanı (alan yazılmadı)

`pool` alanı da yazılmaz. OpenCode dokümanına göre **yerel (local) sunucularda `pool` varsayılanı `false`**: sunucu dizin başına bir kez koşar; paylaşılan tek bağlantı ancak `pool: true` **ve** 2026-07-28 bağlantısı **ve** eşleşen `cwd`/ortam/komut ile kurulur. Kitin modelinde `windows-mcp` tek insan masaüstünü sürer; dizin başına ayrı süreç zaten istenen davranıştır ve paylaşım için sabit `cwd` pinlemek bu görevin kapsamı dışındadır. Varsayılan bilinçli olarak korunuyor, değiştirilmiyor.

## 4. `codemode`

M6'nın üçüncü başlığı olan `codemode`'a dokunulmadı: alan yazılmaz, OpenCode varsayılanı (Code Mode) sürer. Bu turda yalnız timeout pinlendi; codemode davranış değişikliği ayrı görevdir.

## 5. Kabul eşlemesi (M6)

- Timeout'lar belirli: `startup/catalog/execution` = 45000/30000/600000 ms render çıktısında (testli) ✅
- Protokol sürümü bilinçli seçilmiş durumda: auto probe kararı + gerekçe = bu belge ✅
- Pool varsayılanı dokümante: §3 ✅ (alan yok → local varsayılanı `false`)
