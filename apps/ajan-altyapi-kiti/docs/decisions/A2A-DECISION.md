# A2A / ACP Kararı (L5, AA4) – Şimdilik Yok

> **Tarih:** 21 Aralık 2026 · **Kapsam:** EKSIKLER-2026 L5 (ASI07/ASI08: imzasız subagent/webhook/hook mesajları, zincirleme hata bütçesi, A2A/ACP yokluğu) + AA4 (A2A ne zaman gerekir) · **Bağlantılı:** N6 (`opencode acp` editör entegrasyonu, ayrı konu), B1 devre kesici, B7 webhook HMAC, L4/V3 trust etiketi, `docs/THREAT-MODEL.md` T7/T8.

## 1. Soru

A2A (Linux Foundation Agent2Agent: Agent Card + imzalı mesaj) / ACP ne zaman gerekir — dış ajanlarla konuşma ancak hangi noktada iç mekanizmamızın yerine geçer?

## 2. Bugünkü durum (imzalı değil, ama kaynak + şema var)

| Kanal | İmza | Var olan telafi |
|---|---|---|
| **İç subagent** (`researcher` vb., OpenCode içinde) | Yok | Aynı süreç/trust sınırı içinde koşar. Girdi V1 karantina şemasıyla yapılandırılmış veridir (kim/ne/tarih/tür; belirsiz alan `belirsiz` işaretlenir). Çıktı artefakta **kaynak + trust etiketi** ile yazılır (`trust: user\|agent\|web` + kaynak + tarih, L4/V3); `trust:agent/web` notu sonraki oturumda doğru sanılmaz, kritik işte doğrulanır |
| **Webhook'lar** (dışa giden olay bildirimi) | **Var** — `X-Ajan-Signature: sha256=…` HMAC (B7) | Dışa açık kanal imzasız değildir; iç subagent kanalı imzasızdır |
| **agentd işleri** (asinkron komut) | Bearer token / rol kapsamları (B8) | Kaynak alanı (`source`) ve idempotency ile izlenir |

**Kabul edilmiş risk (THREAT-MODEL T7):** Aynı oturumu ele geçiren bir saldırgan subagent çıktısını taklit edebilir. Telafiler: `researcher` salt-okunur izolasyonu (`send`/`destructive` deny, D3), karantina çıktısı eyleme dönüşmeden V2 onay matrisi, zincirleme hatada B1 devre kesicisi (3 ardışık sağlayıcı hatasında birincilin atlanması — ASI08 karşılığı) ve kill switch.

## 3. Karar: Şimdilik A2A/ACP yok

AA4 kabul ölçütü aynen uygulanır: **yalnız dış ajanla konuşulursa A2A gerekir; iç komutlar için MCP yeterli.**

Gerekçe:

1. Konuştuğumuz "dış ajan" yok: subagent'lar aynı makinede, aynı OpenCode süreci içinde, aynı güven sınırında. Agent Card keşfi ve mesaj imzalama bu sınırda ek güvence sağlamaz, yalnız anahtar yönetimi yükü ekler.
2. Araç/komut katmanı zaten MCP üzerinde (M1 sarmalayıcısı + `tools.lock.json` pinleri); agentlar arası görev devri bugün subagent + agentd iş kuyruğuyla yapılıyor ve şema + kaynak etiketi taşıyor.
3. ACP (`opencode acp`, N6) ayrı bir konudur: editör/istemci entegrasyonu gereksinimi çıkarsa o madde üzerinden açılır; A2A kararını sürüklemez.

## 4. Tetikleyiciler (biri oluşursa karar yeniden açılır)

| Tetikleyici | Ne değişir |
|---|---|
| Başka makinedeki / başka sağlayıcının / başka organizasyonun ajanıyla görev devri gerekir | Güven sınırı gezinir; karşı tarafın kimliği Agent Card ile doğrulanamazsa iş kabul edilmez |
| Üçüncü taraf, gelen mesajın bizden geldiğini kriptografik olarak doğrulamak ister | Kaynak+şema yetmez; imzalı mesaj (ve anahtar rotasyonu) zorunlu hâle gelir |
| Birden çok bağımsız ajan sürecinin birbirine iş verdigi çok-ajan topolojisi kurulur | Kimlik, yetenek ilanı ve mesaj bütünlüğü için A2A (Agent Card + imzalı mesaj) değerlendirilir |
| Editör dışı bir istemci (ACP) üzerinden aynı ajanlara erişim istenir | N6 üzerinden ACP ayrı karar olarak açılır (bu belgenin tetikleyicisidir, A2A yerine geçmez) |

Tetikleyici oluşmadan A2A bileşeni kurulmaz; oluşursa bu belgeye tarih + tetik kanıtı işlenir ve imzalama anahtarları DPAPI kasasında tutularak (E1) ayrı uygulama görevi açılır.

## 5. Kabul eşlemesi (L5 / AA4)

- Subagent girdi/çıktı şeması + kaynak: V1 karantina şeması + artefakt trust etiketi (mevcut, §2) ✅
- Zincirleme hata / devre kesici: B1 devre kesici (mevcut) ✅
- "A2A gerekirse" kuralı: §3 karar + §4 tetikleyiciler ✅
