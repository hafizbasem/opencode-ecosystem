# OpenCode Console Workspace Politika Tasarımı (N1 / W1) – 21 Aralık 2026

> **Durum:** TASARIM (Tur 3 hazırlığı) – bu belge Console workspace'in nasıl kurulması gerektiğini tanımlar; kurulumun yapıldığını veya Console şemasının birebir doğrulandığını kanıtlamaz. Alan adları Console UI/API'sinde kurulum anında eşlenir (§7 checklist).
> **Kaynaklar:** N1 (`EKSIKLER-2026.md` Bölüm II-N): Policies & budgets, reservations, service accounts, personal API keys, gateway'e imzalı kimlik jetonu, Go Teams, paylaşılan skill/instructions; workspace config (`model`, `compaction`, `tool_output`, `media`, `warming`, `agents`). W1 dersi aşağıda §1.
> **İlgili:** README Bölüm 10 (W1 yasağı), E1 (yerel DPAPI sırlar), ADR-06 (model pin), V2 (araç sınıfı matrisi – `templates/agents/operator.md.tpl`), Z11 (olay müdahale runbook'u).

## 1. W1 dersi: anahtar Console'a SAKLANMAZ

16–17 Ekim 2026 Console ihlalinde Console'da saklanan sağlayıcı anahtarları %1,4 kullanıcıda sızdı ve $1000+ yetkisiz harcama oldu (N1/W1). Bu yüzden:

1. **Sağlayıcı anahtarları (OpenRouter, arama API'leri vb.) Console workspace'ine ASLA yazılmaz.** Anahtar değeri Console'a, workspace config'ine, politika JSON'una veya artefakta girmez.
2. Anahtarlar yalnız yerel tarafta kalır: ortam değişkeni adı + DPAPI'li `secrets` dosyası (E1). Politikada en fazla **değişken adı** anılır (`OPENROUTER_API_KEY`), değer asla.
3. Console yalnız politika/bütçe/kimlik taşır: hangi model, hangi araç, aylık tavan, hangi service account. Bir ayar "anahtar istiyor" diye çıkarsa o alanı boş bırak ve yerel env/auth yoluna dön.
4. Workspace'te önceden saklanmış bir anahtar varsa §6 rotate prosedürü ilk 30 dakikada uygulanır (W1 kabul ölçütü).

## 2. Aylık bütçe tavanı (örnek sayılar)

Sayılar **örnektir**; iki PC'li kişisel kullanım ve ince istemci ilkesi için başlangıç noktasıdır. Kurulumda ilk 2 haftalık baseline (Y5/N3: `opencode stats --cost --json` özeti) ile gözden geçirilir; tavan bilinçli yükseltilmeden aşılmaz.

| Kapsam | Örnek aylık sert tavan | Not |
|---|---|---|
| **Workspace toplamı** | **$100 / ay** | Sert tavan: aşılırsa yeni iş/çağrı durur (§4 %100) |
| `operator` (birincil model kotası dışı ücretli kullanım) | $60 / ay | Birincil model pinli: `opencode-go/muse-ember-1.1#max` (ADR-06) |
| Yedek zekâ (OpenRouter) | $25 / ay | Yalnız `meta/muse-ember-1.1`, sağlayıcı `google-vertex/global` (§3) |
| `researcher` / araştırma API'leri | $15 / ay | Arama API anahtarları da Console'a girmez; yalnız yerel env'de |
| Günlük alt tavan (workspace) | $10 / gün | Anomali freni: tek günde aylık tavanın %10'u |
| İş başına tavan (agentd işi) | $2 / iş | Aşımda iş durur ve raporlanır; "tam yetki" tavanı kaldırmaz |

## 3. Model / araç politikası (örnek JSON)

Aşağıdaki blok bir **tasarım şablonudur**: değerler bu kitin pinleriyle aynıdır; Console tarafındaki gerçek şema adları kurulumda doğrulanır. Model politikası ADR-06 ile sabit: birincil her zaman `opencode-go/muse-ember-1.1#max`, yedek yalnız `google-vertex/global` üzerinden.

```json
{
  "workspace": "ajan-altyapi",
  "note": "ORNEK SABLON - saglayici anahtari degeri ICERMEZ; yalnizca degisken adlari anilir",
  "budgets": {
    "currency": "USD",
    "monthlyHardCapUsd": 100,
    "dailySoftCapUsd": 10,
    "perJobCapUsd": 2,
    "allocations": {
      "operator": 60,
      "operator-fallback-openrouter": 25,
      "researcher": 15
    },
    "alertThresholdsPercent": [50, 80, 100]
  },
  "models": {
    "defaultDeny": true,
    "allowed": [
      {
        "id": "opencode-go/muse-ember-1.1#max",
        "role": "primary",
        "agents": ["operator"],
        "note": "Kök model alani varyant tutmadigi icin #max ajan/komut tanimlarinda tasinir"
      },
      {
        "id": "openrouter/meta/muse-ember-1.1#max",
        "role": "fallback",
        "agents": ["operator-yedek"],
        "providerOnly": ["google-vertex/global"],
        "allowFallbacks": false,
        "envVarNameOnly": "OPENROUTER_API_KEY"
      }
    ]
  },
  "tools": {
    "defaultDeny": true,
    "classes": {
      "read": { "approval": "none" },
      "draft": { "approval": "none" },
      "send": { "approval": "target-verify + summary" },
      "destructive": { "approval": "card-every-time" }
    },
    "denyByAgent": {
      "researcher": ["send", "destructive"]
    }
  },
  "secretsPolicy": {
    "storeProviderKeysInConsole": false,
    "allowedReferences": ["environment variable names only", "local DPAPI secret store (E1)"],
    "forbidden": ["provider API key values", "control tokens", "passwords", "recovery codes"]
  }
}
```

### Örnek opencode workspace config JSON'u

N1'de sayılan workspace config alanlarıyla (`model`, `compaction`, `tool_output`, `media`, `warming`, `agents`) örnek – değerler örnek, şema kurulumda doğrulanır:

```json
{
  "model": "opencode-go/muse-ember-1.1",
  "compaction": {
    "enabled": true,
    "note": "Uzun oturumlarda bağlam sıkıştırma; politika W7 değer tablosuyla birlikte netleşir"
  },
  "tool_output": {
    "maxBytes": 32768,
    "note": "Büyük araç çıktısı taşma kesme (W7); ham çıktı bağlamı şişirmez"
  },
  "media": {
    "images": "allow",
    "note": "Ekran görüntüsü işleri için; hassas sekme kuralı V7 ayrica gecerlidir"
  },
  "warming": {
    "mode": "auto",
    "note": "Önbellek ısıtma oto; maliyet/gecikme dengesi kurulumda ölçülür"
  },
  "agents": {
    "operator": {
      "model": "opencode-go/muse-ember-1.1#max",
      "tools": ["read", "draft", "send", "destructive"],
      "approval": "V2 matrisi: send ozet onay, destructive her seferinde kart"
    },
    "researcher": {
      "model": "opencode-go/muse-ember-1.1#max",
      "tools": ["read", "draft"],
      "toolsDenied": ["send", "destructive"]
    }
  },
  "providers": {
    "openrouter": {
      "envVarNameOnly": "OPENROUTER_API_KEY",
      "body": {
        "provider": { "only": ["google-vertex/global"], "allow_fallbacks": false }
      },
      "note": "Anahtar degeri Console'a YAZILMAZ (W1); değer yalniz yerel env/DPAPI'dedir"
    }
  }
}
```

Tutarlılık notu: `templates/agents/operator.md.tpl` içindeki V2 matrisi ile yukarıdaki `tools.classes` aynı kuralı söyler; çakışırsa matris (ajan prompt'u) değil Console politikası güncellenir ve fark rapora yazılır.

## 4. Harcama alarmı eşikleri (%50 / %80 / %100)

Eşikler aylık sert tavana ($100 örnek) göre hesaplanır; yüzdeler her kapsam (workspace + tahsisler) için ayrı izlenir.

| Eşik | Örnek tutar ($100 tavanda) | Tepki |
|---|---|---|
| **%50** | $50 | Bilgi alarmı: haftalık maliyet kontrolü (`opencode stats --cost --json` özeti N3 ile). İşler sürer; kullanıcıya kısa bildirim. |
| **%80** | $80 | Uyarı: yeni `researcher`/araştırma işleri duraklatılır, yedek zekâ yalnız metin işlerinde sürer. Tavan yükseltilmeden aşılamaz; yükseltilirse tarih+gerekçe rapora yazılır (W6 %80 alarmıyla aynı eşik). |
| **%100** | $100 | **Sert durdurma:** yeni iş/çağrı engellenir, service account askıya alınır. Yeniden açma yalnız insan admin tarafından, harcama gözden geçirildikten sonra (gerekirse §6 ile). "Tam yetki" bu durdurmayı kaldırmaz. |

Ek anomali freni: günlük $10 (tavanın %10'u) aşımı veya tek saatte olağandışı sıçrama, yüzde eşiğine ulaşılmadan aynı gün bildirilir; gece yarısı başlayan ve hızla büyüyen harcama W1 kalıbıdır, sessiz geçilmez.

## 5. Service account modeli

İnsan hesabı ile ajan kimliği ayrılır (L2/R1; Console tarafındaki karşılığı service account):

| Hesap | Kimlik | Yapabilir | Yapamaz |
|---|---|---|---|
| İnsan admin (workspace sahibi) | Kişisel hesap + MFA/passkey | Politika/bütçe değiştirme, service account açma/dondurma, rotate (§6), üye davet | – (en yetkili hesap; yalnız insan kullanır) |
| `svc-agent-operator` (makine başına bir tane: örn. `svc-agent-ofis`) | Service account, gateway'e imzalı kimlik jetonu (14 Kas 2026 Console özelliği, N1) | Pinli modellerle (§3) iş koşma, kendi tahsisi içinde harcama | Bütçe/politika değiştirme, üye davet, başka service account açma, sağlayıcı anahtarı ekleme |
| `svc-agent-researcher` | Service account, imzalı jeton | `read`/`draft` araçları, araştırma tahsisi | `send`/`destructive` (V2/D3), bütçe değiştirme |

Kurallar:

1. **Personal API key ajan için kullanılmaz**; makine kimliği service account'tur. Anahtar/jeton süresi örnek **90 gün**: bitimde yeniden üretim insan admin işidir, ajan kendi jetonunu uzatamaz.
2. Service account jetonları da sağlayıcı anahtarı gibi **değer olarak** bu dokümana/artefakta yazılmaz; yalnız hesap adı ve bitiş tarihi kayıt altına alınır.
3. Hesap kapatılırken sırası: service account dondur → bağlı işler durur → jetonlar iptal → envanterde işaretle (N4 auth envanteri disiplini).
4. Go Teams / paylaşılan skill/instructions kullanılırsa bile §1 değişmez: paylaşılan içerik politika ve talimat taşır, sır taşımaz.

## 6. İhlal sonrası rotate prosedürü (W1 – ilk 30 dakika)

Tetikleyiciler: Console'da saklanmış anahtar tespiti, olağandışı harcama alarmı (§4 günlük fren), sağlayıcıdan "yetkisiz kullanım" bildirimi, service account jeton sızıntısı şüphesi.

| Süre | Adım |
|---|---|
| **0–5 dk** | **Kapat:** aylık tavanı geçici $0'a çek / service account'u dondur; bağlı kuyruk işlerini durdur (kill switch L7/V4). Console'dan yalnız anahtarı silmek yetmez – harcama sürüyor olabilir. |
| **5–15 dk** | **İptal et:** her etkilenen sağlayıcı panelinde (örn. OpenRouter) eski anahtarı **iptal et**, sonra yenisini üret. Sıra önemli: önce iptal, sonra üretim – yeni anahtar eskiyle aynı anda yaşamasın diye. |
| **15–30 dk** | **Yerelleştir:** yeni anahtarı yalnız yerel ortama/DPAPI'li `secrets`'a yaz (E1); kurulum adımlarını yenile (`research`/`controlplane` – README Bölüm 10'daki W1 rotasyon notu). Console'a değer yazma; politikada yalnız değişken adı kalır. |
| **30–60 dk** | **Denetle:** sağlayıcı kullanım geçmişini (anahtar başına tutar/zaman) ve Console aktivite kaydını çıkar; tavan/esik değerlerini gözden geçir; olayı tarihsiz artefakt notuyla kapat (sır yok, yalnız hesap adı + zaman aralığı + tutar özeti). |
| Sonra | Aynı anahtar başka makinede de varsa orada da iptal/yenile; 90 günlük service account döngüsünü ve §2 tavanlarını güncel baseline ile yeniden onayla. |

Bu prosedür Z11 olay müdahale runbook'larından "anahtar sızıntısı" başlığının Console karşılığıdır; tatbikatı masaüstü senaryosuyla birlikte yapılır (Z11 kabul ölçütü).

## 7. Kurulum doğrulama checklist'i (kanıt şeması)

Kurulum anında doldurulur; Console kurulmadan bu tablo "henüz kurulmadı" dışında işaretlenmez.

| # | Kontrol | Kanıt (değer içermez) |
|---|---|---|
| 1 | Console workspace'te sağlayıcı anahtarı alanı boş; hiçbir anahtar değeri saklanmamış | Kurulum tarihi + kontrol eden + "anahtar alanı boş" notu |
| 2 | Aylık sert tavan (§2) ve %50/%80/%100 alarmları tanımlı | Tavan tutarı + eşik listesi (ekran görüntüsü yerine ayar özeti) |
| 3 | Model politikası yalnız pinli modeller (§3, ADR-06) | İzinli model listesi |
| 4 | Service account'lar (§5) açılmış, jeton bitiş tarihi ≤90 gün | Hesap adları + bitiş tarihleri |
| 5 | `researcher`'da send/destructive kapalı (V2) | Politika özeti |
| 6 | Rotate prosedürü (§6) okundu; ilk 30 dk sorumlusu belli | Sorumlu adı (insan) |

## 8. Kapsam dışı / sonraki iş

- Console'un kendisinin kurulması ve şema alan adlarının doğrulanması ayrı kurulum işidir; bu belge onun **tasarım şartnamesidir**.
- Maliyet raporunun otomatik üretimi N3/W6 işidir (`ajanctl report`); bu belge yalnız eşikleri ve tepkiyi tanımlar.
- Anahtarların yerel DPAPI saklaması E1 işidir; Console politikası yerel saklamayı değiştirmez, yalnız "Console'a koyma" yasağını ekler.
