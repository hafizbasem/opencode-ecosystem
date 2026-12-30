# Tarayıcı Kararları (X2 / X3 / F5) – Aralık 2026 Güncellemesi (v3.2)

> Bu belge üç tarayıcı mimarisi kararını tek yerde toplar: (1) Gemini in Chrome auto browse ile OpenCode Browse'ın aynı profilde çakışmaması (X2), (2) `chrome-devtools-mcp` (`--autoConnect`) ile `@playwright/mcp` (`--extension`) seçim ölçütü (X3), (3) profildeki **`browser.fallback`** alanı üzerinden ikinci yolun isteğe bağlı etkinleştirilmesi (F5, eski ölü `features.browserCdp` bayrağının yerini aldı).

## 1. Birincil Yol: OpenCode Browse + WebMCP (`browser.engine: "browse"`)

Aralık 2026 itibarıyla kitin birincil tarayıcı otomasyon yolu **OpenCode Browse** (`@opencode/browse` + Chrome eklentisi) olmaya devam eder:

- Kullanıcının **gerçek, oturumu açık Chrome profiline** bağlanır (headless tarayıcı indirilmez, ince istemci ilkesi korunur).
- Ajan sekmeleri daraltılmış **`Agents`** (`browser.tabGroup`) arka plan sekme grubunda açılır; kullanıcının etkin sekmesi bozulmaz.
- **Lend a Tab:** Kullanıcı Chrome araç çubuğundan mevcut oturumu açık bir sekmesini doğrudan ajana devredebilir.
- **Human-in-the-Loop Handoff (`browse_handoff`):** Giriş, 2FA/passkey, CAPTCHA veya ödeme ekranında ajan durur; kullanıcı tamamlayıp *Continue* dediğinde görev sürer.
- **WebMCP (`document.modelContext`):** Aralık 2026 Chrome standardında siteler `document.modelContext.registerTool` veya deklaratif HTML formlarıyla yapılandırılmış araçlar sunar (Permissions Policy `tools`, varsayılan `self`). Browse bunu doğrudan tüketir; ancak araç açıklamaları ve çıktıları V1 karantina kuralına göre güvenilmez veri sayılır.

## 2. X2 — Gemini auto browse Çakışma Kuralı

1. **Bir profilde tek ajan:** Aynı Chrome profilinde Browse ajanı görevdeyse Gemini auto browse başlatılmaz; tersi de geçerlidir.
2. **Görev bazlı devir:** Profil paylaşımı oturum paylaşımıdır; aynı anda iki ajan aynı profilde sekme yarıştırmaz.
3. **Varsayılan sorumlu:** Kendi Browse ajanımız + V1/V2/M5 onay kartı. Gemini'ye devredilen görevde kendi ajanımız o sekmeye müdahale etmez.
4. Odak/imleç kendiliğinden kayıyorsa ajan durur: *"İnsan müdahalesi gerek: profilde başka ajan aktif olabilir."*

## 3. X3 — Aralık 2026 Yedek MCP Seçimi (`chrome-devtools-mcp --autoConnect` vs `@playwright/mcp --extension`)

Önceki Chrome 136 kısıtı (canlı profilde remote debugging engeli ve ayrı otomasyon profili zorunluluğu) **Chrome 144+ ile çözüldü**: artık `chrome://inspect/#remote-debugging` üzerinden kullanıcı onaylı canlı profil bağlantısı (`--autoConnect`) desteklenir. İki yedek sunucu da artık ayrı tarayıcı/profil kopyası kurmadan çalışabilir, ancak **ADR-09 gereği ikisi aynı anda açılmaz**; varsayılan `browser.fallback: "none"` kalır.

| Ölçüt | `chrome-devtools-autoconnect` (`chrome-devtools-mcp --autoConnect`) | `playwright-bridge` (`@playwright/mcp --extension`) |
|---|---|---|
| Birincil amaç | Canlı Chrome'da derin hata ayıklama: ağ, konsol, performans, WebMCP panel/çağrı doğrulaması | Karmaşık çok adımlı form ve erişilebilirlik (a11y) ağacı akışları |
| Gerçek profil bağlantısı (Ara 2026) | **Chrome 144+ `--autoConnect`**: `chrome://inspect/#remote-debugging` açılır, bağlantı anında kullanıcı izin kutusu onaylar — ayrı profil gerekmez | **Playwright MCP Bridge** Chrome eklentisiyle mevcut açık sekmelere bağlanır |
| Profil ayarı | `"browser": { "fallback": "chrome-devtools-autoconnect" }` | `"browser": { "fallback": "playwright-bridge" }` |
| `ajanctl render` çıktısı | `mcp.servers.chrome_devtools` otomatik eklenir | `mcp.servers.playwright` otomatik eklenir |
| Salt-okunur `researcher` koruması | Yazma/eval araçları `researcher.md` frontmatter'ında `deny` | Tıklama/yazma araçları `researcher.md` frontmatter'ında `deny` |

## 4. F5 — Ölü `browserCdp` Bayrağının Kaldırılması ve Tetikleyiciler

Eski `features.browserCdp: false` bayrağı hiçbir kod tarafından okunmayan ölü bir alandı; v2.1'de kaldırıldı ve yerine şema doğrulamalı **`browser`** bloğu (`engine`, `tabGroup`, `webmcp`, `fallback`) getirildi.

Varsayılan `browser.fallback: "none"` korunur. Aşağıdaki tetikleyicilerden biri oluşursa profilde tek satırla yedek etkinleştirilir ve `apply.ps1 -Profile <ad> -Steps config,tools` çalıştırılır:

| Tetikleyici | Önerilen `browser.fallback` |
|---|---|
| Browse relay/eklenti tekrarlı kopuyor veya ağ/konsol/WebMCP derin kanıtı gerekiyor | `chrome-devtools-autoconnect` |
| Çok adımlı dinamik form akışı Browse ile sürülemiyor | `playwright-bridge` |
| Normal günlük kullanım (Browse sağlıklı) | `none` (varsayılan, en düşük bellek/araç yükü) |
