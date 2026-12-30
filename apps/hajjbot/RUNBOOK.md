# RUNBOOK — HajjBot 2.11 (Çok-Ajanlı, MCP + Watchdog + Çok-Kanallı WhatsApp)

Proje kökü: `C:\COMPUTERUSEAGENT\whatsapp-groups`
MCP: `hajjbot_*` (öncelikli, ~2–30 ms) · CLI: `scripts\wa.ps1` · Web panel: `http://127.0.0.1:8765` · Ajanlar sayfası: panel → **🤖 Ajanlar**

---

## 0. Amaç, ilkeler ve TEK-UÇUŞ KİLİDİ
- Hac/Umre ile ilgili, **sohbet edilebilir (mesaj atılabilir)** WhatsApp gruplarına katılmak veya admin onaylı gruplara istek göndermek.
- **Hız:** en az 120 sn arayla 1 gerçek katılım/istek (join tetiği 4 dk; WhatsApp Web reload senkronu 100-160 sn sürebildiği için turlar 4 dk arayla). Günlük cap 100 (`min_interval_seconds=120`).
- **Güvenlik:** Yeni katılınan gruplara/DM'lere mesaj YOK; ödeme YOK; hesap ayarı/çıkış YOK; QR/2FA sadece kullanıcının işi. **Çok-kanallı bildirim:** Eski **CompTIA** grubu emeklidir (`channels.comptia_retired=true`); bildirimler `LINK` (staging), `HajjBot · Katılımlar`, `HajjBot · Durum & Rapor`, `HajjBot · Uyarı & Watchdog`, `HajjBot · Komut` ve `HajjBot · Araştırma` gruplarına gider. Ban/limit sinyalinde (`too many requests`, `try again later`, `banned`) link `rate_limited` olur ve sistem otomatik 6 saat durur (`stop_until`).
- **Tek-uçuş kilidi:** Join ajanı her turda ilk komut olarak `wa.ps1 claim` (veya `hajjbot_cli(args=["claim"])`) çalıştırır; kilit + kod listesi (`next_codes`) o tura aittir (kira **420 sn**, uzun turlarda 60 sn'de bir otomatik heartbeat). Kilit doluyken gelen tetik `claimed:false, reason:"busy"` alır ve **hiçbir şey yapmadan biter.** `apply` kilidi otomatik bırakır; retry/boş turda `finally` garantisiyle `wa.ps1 release` çağrılır.
- **Idempotent apply:** Aynı `result.json` ikinci kez uygulanamaz (imza kontrolü); kilit kapsamı dışındaki kodlar reddedilir; zaten aynı durumda olan kayıt atlanır.
- Topluluk (community) ve geçersiz davetler cap harcamaz; aynı turda en fazla 6 koda kadar atlanabilir.
- **Global duraklatma:** `wa.ps1 pause` (veya panel → Kontrol → Duraklat) **tüm ajanları** durdurur; tüm claim'ler `claimed:false, reason:"paused"` döner.

### 0.1 Çok-ajanlı mimari (v2.2) — ayrı ajanlar, ayrı kilitler, tek panel
| Ajan | Rol | Kaynak / kilidi | Görevi |
|---|---|---|---|
| `join` | 🤝 Katılım | `run_lock` + **wa-web** sekmesi (yalnızca bu ajan) | Sıradaki ilk koda katılım/istek (v2.9: tek kod/tur; `join_flow.js` DOM durum makinesi); `claim` bu ajanı kilitler |
| `research-<paket>` (16 adet) | 🧭 Araştırma | `agent_lock:research-<paket>`, **kendi outbox dosyası** `inbox\outbox\<ajan>__<run_id>.txt`; websearch öncelikli, tarayıcıda en fazla 1 sekme (iş bitince kapat) | Dil/tema paketine özel sosyal medya + Google/site/websearch araştırması; çıktı yalnız kendi outbox dosyasına |
| `validate` | 🧪 Doğrulama | `agent_lock:validate` | `validate-inbox` (outbox → içe al + doğrula + arşivle) + `validate --all` |
| `report` | 📄 Rapor | `agent_lock:report` | `report --write --history` |

Kurallar:
- Her ajan yalnızca **kendi kilidi** ve **kendi kaynağıyla** çalışır. `join` dışındaki ajanlar `wa-web`'e dokunmaz; araştırma ajanları **websearch** aracını önceler; tarayıcı şartsa en fazla 1 sekme açar ve işi bitince `tools.browse.tabs({action:"close", tab})` ile kapatır (açık sekme bırakmak yasak; Chrome belleği). `wa-web` / `wa-join` / kullanıcı sekmelerine ASLA dokunmaz; ikinci WhatsApp sekmesi açılmaz.
- Dosya çakışması yok: her araştırma ajanı yalnız kendi outbox dosyasına yazar. DB'ye yazma sadece `ingest`, `validate`, `apply`, `research take`, `agent ...` komutlarıyla olur (SQLite WAL + 30 sn busy timeout).
- Tüm ajanlar `agents` + `agent_runs` tablolarında izlenir: durum (`running/idle/paused/error`), kilit/token, görev, heartbeat, çalışma/başarı/hata sayıları, son sonuç. Panel → **🤖 Ajanlar**: canlı tablo, bireysel "Duraklat/Devam", "🔓 Kilidi Bırak", zamanlanmış görev listesi ve son ajan çalışmaları.
- Bireysel duraklatma: `wa.ps1 agent pause <ajan>` / `agent resume <ajan>`. Takılan kilit: `wa.ps1 agent reset <ajan>` veya panelden "🔓 Kilidi Bırak". Eski/takılı kalan çalışma: `agent finish <ajan> --status error --summary "..."`.
- Join ajanı `apply` (done) / `release` (skipped) ile otomatik kapanır. Araştırma ajanı (subagent) çalışırken `agent hb <ajan> --token <t> --task "..."`, bitirince `agent finish <ajan> --token <t> --status done --summary "<N kod, M gecerli>"` çağırır (kira 900 sn; hata: `--status error`). Süresi dolan kilitlerde eski çalışma `stale` kapanır, ajan tekrar müsait olur.

## 1. Dosya haritası
```
whatsapp-groups\
  RUNBOOK.md (bu dosya)          README.md           PLAYBOOK.md (yönlendirme)
  config.json                    data\hajjbot.sqlite3  (groups, attempts, events, research_recipes, state, agents, agent_runs)
  scripts\wa.ps1                 scripts\web-start.ps1  scripts\web-stop.ps1
  browser\join_flow.js           browser\research_google.js  browser\tabs.md
  research\AGENT_TEMPLATE.md     inbox\  (batch-*.txt, agent-*.txt, outbox\, archive\)
  logs\log.txt                   logs\events.jsonl  logs\research-log.jsonl  logs\web.log  logs\report-latest.md
  reports\ (tarihli raporlar, legacy arşiv)          src\hajjbot\ (config, db, core, agents, validate, ingest, research, report, cli, web, migrate)
  result.json (join turu sonucu — geçici)
```

## 2. Zamanlanmış ajan görevleri — HER AJAN AYRI OTURUMDA (Tek Kaynak: `config.json → agent_schedules`)
**Önemli:** Otomasyon promptları kullanıcı sohbetine gelmez; her ajan kendi ayrı OpenCode oturumunda çalışır. Tüm ajanlar tek panelden izlenir: `http://127.0.0.1:8765` → **🤖 Ajanlar** (veya `hajjbot_automations(action="spec")`).

| Otomasyon | Güncel ID (`config.json`) | Ajan Oturumu (session) | Aralık | Ne yapar |
|---|---|---|---|---|
| **HajjBot · Join Ajanı** | `aut_29850e3af001b8X9dCCC5TwW9y` | `ses_d808f3536ffeFBHJ1jq64L6Tc6` | 4 dk | `claim` → `join_flow.js` v3.1 (`MODE="staging"` `LINK` ~21 sn, `direct` yedeği + 60 sn otomatik heartbeat) → `result.json` → `apply`. Retry'da `finally` ile `release --defer <kod> --defer-seconds 900`. |
| **HajjBot · Araştırma Koordinatörü** | `aut_29850e3b5001WLEx5VfWUz75Dg` | `ses_d80d625e4ffeM1BCe1dLMGV0ve` | 4 dk | `agents next-research` ile en fazla 4 paket kilitle, `subagent(general)` başlat; outbox öncesi `hajjbot_check_codes` ön-dedupe + `finally` `agent finish`. |
| **HajjBot · Doğrulama Ajanı** | `aut_29850e3ba001dH6JTNIyCiJ6ir` | `ses_d80d60061ffemUFCWXdoYE7DHY` | 3 dk | `agent claim validate` → `validate-inbox` → `validate --all` (429/timeout `validated_at=NULL` + backoff + alarm) → `finally` `agent finish validate`. |
| **HajjBot · Rapor Ajanı** | `aut_29850e3d5001RlWbKUgDPoTsOa` | `ses_d80d5f75cffecv4jaKnRLMNfBm` | 30 dk | `agent claim report` → `report --write --history` → `finally` `agent finish report`. |
| **HajjBot · Çok-Kanallı WhatsApp Köprüsü** | `aut_29850e3ed0017s9f5KXBPXFvPX` | (kod otomasyonu) | 1 dk | `scripts/comptia_bridge_code.js` v3.1 (CompTIA emekli): `Komut` grubundan kullanıcı mesajı okur, `Katılımlar`/`Durum & Rapor`/`Uyarı & Watchdog`/`Komut`/`Araştırma` gruplarına hızlı `insertText` ile iletir. |
| **HajjBot · Komut Sohbet Ajanı** | `aut_29850e3dc001A7jwqJlyhZ3fGp` | `ses_d67c511b3ffevr8Rm76NlbZEvG` | 1 dk | `comptia chat-job` → gelen komutları `hajjbot_*` MCP ile uygula → yanıtı `command` kanalına kuyrukla → `ack`. |

Tümü `config.json → agent_schedules` (tek kaynak) içinde eşlenir; kanonik `C:\COMPUTERUSEAGENT` geçiş spec'i için `hajjbot_automations(action="spec")` veya `wa.ps1 automations spec`, yeni ID bağlamak için `wa.ps1 automations bind --key <k> --id <aut_id>` kullanılır. OpenCode CLI tek kanonik yol: `%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-cli.exe` (`opencode_client.find_opencode_cli()` ile otomatik keşfedilir).

## 3. JOIN AJANI — her tetikte adımlar (SIRAYLA)

### Adım 0 — Claim (ilk ve tek komut)
```powershell
& "C:\COMPUTERUSEAGENT\whatsapp-groups\scripts\wa.ps1" claim
```
- `"claimed": false` → **BAŞKA HİÇBİR KOMUT/ARAÇ ÇAĞIRMA.** Tek satır yaz, bitir:
  - `busy` → `⏳ atlandı — önceki tur sürüyor (<busy_seconds> sn)`
  - `paused` → `⏸ atlandı — duraklatılmış`
  - `stop_until` → `⛔ atlandı — limit stopu`
  - `cap_reached` → `⏹ atlandı — günlük cap doldu (<used>/<cap>)`
- `"claimed": true` → kilit sende: `token`, `run_id`, `lease_until`, `reason` (`ok`/`wait`), `wait_seconds`, `next_codes` (bu turun kodları, en fazla 6). `claim`'i tekrar çağırma.

### Adım 1 — Guard bekleme / doğrulama
- `reason = "wait"` → `wait_seconds <= 45` ise tek seferde `Start-Sleep -Seconds (wait_seconds+1)` sonra **salt-okuma** `wa.ps1 tick`:
  - `reason="ok"` → Adım 2 (claim'deki `next_codes[0]` ile).
  - `reason="paused" | "stop_until"` → deneme yapma; `wa.ps1 release --note "..."` çağır, kısa raporla bitir.
  - `wait_seconds > 45` → SAKIN UYUMA; `wa.ps1 release --note "pacing"` çağır, tek satır raporla bitir (sonraki tetikte sıra gelir).
- `reason = "ok"` → doğrudan Adım 2.
- `wa-web` sekmesi yoksa `browser\tabs.md`'ye göre aç (`keepOpen:true`, group `wa-join`). Oturum düşmüş/QR istiyorsa giriş yapma; kullanıcıya haber ver, `release` çağır, dur.

### Adım 2 — Katılım denemesi (wa-web sekmesi, Code Mode `execute`)
1. `browser\join_flow.js` dosyasını **her turda `read` ile YENİDEN oku** (önceki turlardaki/sohbet geçmişindeki kopyayı kullanma; dosya güncellenmiş olabilir — v2.9 DOM durum makinesi bu dosyadadır).
2. `const CODES = ["..."]` satırını **claim çıktısındaki `next_codes[0].code`** ile doldur (v2.9: tek kod/tur; WhatsApp Web reload senkronu 100-160 sn sürebiliyor).
3. Scripti `execute` içinde çalıştır. `"wa-web"` sekmesi `wa-join` grubundan otomatik çözülür; sekme yoksa açılır. Akış: `accept?code=` → DOM durumları (loading/login/checking/popup/pane) → popup butonları (Join group / Request to join / Join community / Cancel / OK) → sohbet kutusu doğrulama. "Archived" metni beklenmez; yükleme ekranı 160 sn'ye kadar tolere edilir.
4. Çıktı: `[{code, name, ms, status|action, res, ...}]`. `status` varsa apply; `action` (`retry`/`login_required`) varsa apply etme.

### Adım 3 — Sonucu kaydet (hemen!)
`whatsapp-groups\result.json` dosyasını `write` aracıyla UTF-8 yaz:
```json
{
  "kind": "auto",
  "updates": [
    {"code": "CODE", "status": "skipped_community", "name": "...", "note": "topluluk/community daveti; Cancel ile gecildi", "attempt": false, "duration_ms": 21000},
    {"code": "CODE2", "status": "requested", "name": "...", "note": "Request to join gonderildi (admin onayi bekliyor); onay sonrasi sohbet testi", "attempt": true, "duration_ms": 22000}
  ]
}
```
- `status`: `joined`, `requested`, `joined_readonly`, `joined_unknown`, `skipped_community`, `expired`, `rate_limited`, `already_member`, `joined_community`.
- `already_member`: yalnızca `join_flow.js` ana ekranın **tam yüklendiğini** doğrulayıp (`#pane-side`, loading yok, popup yok, URL `/accept` değil) döndürdüğünde kullanılır (`attempt:true`, cap harcamaz). Retry/timeout sonrası **ASLA** `already_member` işaretleme; `release --note "retry: ..." --defer <kod> --defer-seconds 900` çağır (kod 15 dk cooldown'a alınır, kuyruk tıkanmaz).
- `--defer`: `release` veya `wa.ps1 defer <kod> --seconds 900 --note "..."`; kod `code_cooldowns` state'inde tutulur, `next_candidates` cooldown'daki kodları atlar; apply/mark/skip cooldown'u temizler.
- `attempt: true` → deneme sayılır; `joined`/`requested` cap'i 1 artırır, `last_attempt_at` güncellenir; `rate_limited` otomatik `stop_until = +6 saat` yazar. `skipped_community`/`expired` → `attempt: false`.
- `note` örnekleri: `auto join (Join group); mesaj kutusu dogrulandi` · `Request to join gonderildi (admin onayi bekliyor); +N uye` · `salt-okunur (Only admins can send messages)` · `davet gecersiz/sifirlanmis`.
- `updates` kodları claim'deki `next_codes` içinden olmalı (kilit dışı kod → apply reddeder).
```powershell
& "...\scripts\wa.ps1" apply result.json
```
- Başarılı apply `lock_released` döndürür, join ajanını `done` kapatır; **ayrıca release çağırma.**
- **retry** → `apply` ETME; `wa.ps1 release --note "retry"`; kısa raporla bitir (sonraki tetik aynı kodla tekrar dener). Israrla takılan kod: `wa.ps1 mark CODE expired --note "..."` veya `wa.ps1 skip CODE`.
- **rate_limited** → apply stop'u yazar ve kilidi bırakır; ek deneme yapma; kullanıcıya kısaca bildir.
- Beklenmeyen hata/timeout → `wa.ps1 release --note "hata"`; raporda belirt.

### Adım 4 — Kısa rapor (3–5 satır)
```
Bu tur: <katıldım — "Grup" (dil, sohbet doğrulandı) | istek gönderildi — "Grup" (admin onayı bekliyor) | topluluk atlandı | atlandı (busy)>
Kuyruk: <pendingCheck> doğrulanmış, <unchecked> aday | Bugün otomatik: <used>/100 | Sohbet edilebilir: <joinedChat>, istek bekleyen: <requested> | Sonraki deneme ~2 dk sonra
```
Sayıları `apply`/`tick` çıktısındaki `counts`/`guard` alanlarından al. Join ajanı **araştırma yapmaz** (araştırma ayrı ajanlarda).

## 4. ARAŞTIRMA AJANLARI (koordinatör + subagent)
Koordinatör her 6 dk'da:
1. `wa.ps1 agents next-research` → `{claimed, agent:"research-<paket>", pack, token, run_id, lease_until, outbox_file, outbox_abs}`; `claimed:false` ise tek satır yaz, bitir (`paused`/`none_available`).
2. `wa.ps1 research agent-prompt <pack> --outbox <outbox_file> --agent <agent> --token <token>` → çıkan **düz metin** promptu `subagent(agent="general", prompt=...)` ile başlat (arka planda; bekleme yok). Turda en fazla 2 ajan.
3. Subagent (kendi sekmesinde, farklı motor/site yöntemleriyle) çalışır; **yalnız kendi outbox dosyasına** kanonik satırları yazar:
```
tr|google-t.me|TR, AZ, BA, AL, DE, SE|site:t.me "chat.whatsapp.com" umre grubu|20261216-160803|CODE1,CODE2
```
   çalışırken `wa.ps1 agent hb research-<paket> --token <t> --task "..."`, bitince `agent finish research-<paket> --token <t> --status done --summary "<N kod, M gecerli>"` çağırır.
4. Koordinatör kısa rapor: başlatılan ajan/paket/outbox dosyası.
- Paketler (10): tr-balkan, ar-gulf, id-malay, en-ur-hi, ru-cis, fr-afrique, bn-southasia, eu-diaspora, cross-platform, engines-alt.
- Manuel/yardımcı komutlar: `wa.ps1 research take --count 5 [--pack P]`, `wa.ps1 research stats`, `wa.ps1 research packs`, `wa.ps1 agent list`, `wa.ps1 agent runs - --limit 30`.

## 5. DOĞRULAMA & INBOX AJANI (her 4 dk)
1. `wa.ps1 agent claim validate --task "outbox + HTTP dogrulama"` → `claimed:false` ise tek satır atlandı yaz, bitir.
2. `wa.ps1 validate-inbox` → `inbox\outbox\*.txt` (en az 3 sn eski, daha önce işlenmemiş) dosyalarını kanonik olarak içe alır, HTTP ile doğrular, `inbox\archive\` altına taşır. Çıktı JSON: `processed[], skipped[], total_added, total_valid, total_promoted`.
3. `wa.ps1 validate --all` → doğrulanmamış (`unchecked`) adayları HTTP og:title ile doğrular ve `pending_check`e terfi ettirir.
4. `wa.ps1 agent finish validate --status done --summary "<dosya>, +<added> aday, <valid> gecerli, <promoted> kuyruğa"` (hata: `--status error`).
5. Kısa rapor. Alakasız VALID adayları otomatik ELEME; `wa.ps1 skip CODE... --note "..."` kararı join ajanı/panel içindir.

## 6. RAPOR AJANI (her 30 dk)
`agent claim report` → `wa.ps1 report --write --history | Out-Null` → `agent finish report --status done --summary "rapor guncellendi"` → tek satır rapor.

## 7. Komut referansı
| Komut | Ne yapar |
|---|---|
| `wa.ps1 claim [--note]` | Join ajanı kilidi (`run_lock` + `agent_lock:join`); busy/paused/stop/cap → `claimed:false` |
| `wa.ps1 release [--note]` | Join ajanı kilidini bırak, ajanı `skipped` kapat |
| `wa.ps1 tick` | Salt-okuma: guard + limit + sıradaki kodlar + kilit durumu |
| `wa.ps1 next --limit 6` | Sıradaki `pending_check` adayları |
| `wa.ps1 apply result.json` | Sonucu uygula (kilit kapsamı + imza kontrolü, attempt, cap, stop, join ajanını kapat) |
| `wa.ps1 skip CODE... [--note]` | Bekleyen/doğrulanmamış kodu `skipped_irrelevant` yap |
| `wa.ps1 mark CODE STATUS [--name] [--note]` | Tek kodu elle durumlandır |
| `wa.ps1 validate --all [--retry-failed]` / `validate CODE...` | HTTP og:title doğrulama + terfi |
| `wa.ps1 ingest FILE...` | Kanonik dosya ekle + doğrula (`--raw` serbest metin) |
| `wa.ps1 validate-inbox` | Outbox ajan çıktılarını içe al + doğrula + arşivle |
| `wa.ps1 agent list` / `agent runs [ad|-] [--limit N]` | Ajanların canlı durumu / çalışma geçmişi |
| `wa.ps1 agent claim <ad>` / `hb <ad> --token --task` / `finish <ad> --token --status --summary` | Ajan kilidi al / kira tazele / bitir |
| `wa.ps1 agent pause <ad>` / `resume <ad>` / `reset <ad>` | Bireysel duraklat / devam / kilidi zorla bırak |
| `wa.ps1 agents next-research` | Sıradaki müsait araştırma paketi ajanını (round-robin) kilitle |
| `wa.ps1 research take [--count N] [--pack P]` | Round-robin sorgu partisi al |
| `wa.ps1 research agent-prompt PACK [--outbox F] [--agent A] [--token T]` | O paket için ajan promptu (outbox + hb/finish talimatlı) |
| `wa.ps1 research stats` / `packs` | Recipe kullanım istatistikleri / paket listesi |
| `wa.ps1 report [--write] [--history]` | Markdown tam rapor |
| `wa.ps1 pause [--note]` / `resume` | Global duraklat / devam (tüm ajanlar) |
| `wa.ps1 stop --hours 6` / `clear-stop` | WhatsApp limit molası / kaldır |
| `wa.ps1 status` / `selftest` | Özet JSON / iç tutarlılık testleri |
| `wa.ps1 watchdog [--heal] [--rearm]` | Otomasyon tetik sağlığı, split-brain tespiti, bayat kilit temizliği ve oturum re-arm |
| `wa.ps1 check-codes CODE... [--file F]` | Araştırma öncesi hızlı DB ön-dedupe (`known` / `new` / `dupe_rate`) |
| `wa.ps1 backup [--keep N]` / `maintain` | Tutarlı SQLite yedekleme + `integrity_check` + log rotasyonu |
| `wa.ps1 next --limit 6 [--scores]` | Önceliklendirilmiş `pending_check` adayları (dil/tazelik/verim/çeşitlilik puanlı) |
| `wa.ps1 channels list / mark-created / send` | Çok-kanallı WhatsApp grupları ve `%TEMP%\opencode\hajjbot-icons\` yönetimi |
| `wa.ps1 automations spec / bind` | 6 kanonik `C:\COMPUTERUSEAGENT` otomasyon tanımı ve yeni ID bağlama |
| `wa.ps1 archive-invalid [--older-days 14] [--apply]` | Kalıcı geçersiz kayıt arşiv politikası (varsayılan salt-okuma `dry-run`) |
| `wa.ps1 web` | Web panelini ön planda başlat |

## 8. Web panel (localhost) — tek izleme noktası
- `http://127.0.0.1:8765` · Başlat: `scripts\web-start.ps1` · Durdur: `scripts\web-stop.ps1` · Oturum açılışında Başlangıç klasöründeki `HajjBotWeb.vbs` otomatik başlatır.
- Sayfalar (v2.5 modern arayüz): **Genel Bakış** (KPI kartları, dönüşüm hunisi, durum donut'u, saatlik deneme grafiği, dil dağılımı) · **Canlı** (4 sn'de bir yenilenen "şu an ne oluyor?" ekranı: her ajan oturumunun son araç çağrıları/adımları, ajan durumları, olay akışı, outbox) · **Gruplar** · **İstekler** · **Kuyruk** · **Ajanlar** (rol kartları, 13 ajanın canlı durumu/kilit/görev/heartbeat/çalışma-başarı-hata sayıları, bireysel Duraklat/Devam, 🔓 Kilidi Bırak, zamanlanmış ajan görevleri tablosu, son ajan çalışmaları) · **Araştırma** · **Olaylar & Log** · **Rapor** · **Kontrol** (Duraklat/Devam/6 saat durdur/Stop kaldır/Tur Kilidini Bırak, hız-limit ayarları, manuel doğrulama).
- API: `GET /api/health, /api/status, /api/stats, /api/agents, /api/groups, /api/groups/<code>, /api/requests, /api/attempts, /api/research, /api/events, /api/log, /api/config, /api/report` · `POST /api/pause, /api/resume, /api/stop, /api/clear-stop, /api/release, /api/agents/pause, /api/agents/resume, /api/agents/reset, /api/config/pace, /api/mark, /api/skip, /api/validate`.

## 8.1 Yeniden başlatma dayanıklılığı (v2.6)
- Başlangıç klasöründeki `HajjBotWeb.vbs` artık `scripts\boot-start.ps1` çağırır: web panelini başlatır → Chrome kapalıysa WhatsApp Web ile açar → `wa.ps1 boot-check --source logon` çalıştırır (logs\boot.log, logs\boot-last.json).
- `wa.ps1 boot-check`: Windows açılış zamanını (uptime) önceki kayıtla karşılaştırır → yeni yeniden başlatma algılar; süresi dolmuş kilitleri ve sahipsiz "running" ajan çalışmalarını temizler; DB bütünlüğü, web paneli, Chrome, tarayıcı köprüsü (port 19988), OpenCode CLI, disk, RAM, kuyruk ve kontrol durumunu kontrol eder; `logs\boot-report-*.md` raporu + `boot_detected`/`boot_check` olayı yazar.
- `wa.ps1 analyze`: kuyruk/ajan/araştırma sağlığını ve önerileri içeren `logs\analysis-*.md` raporu üretir.
- Panel → **Sistem**: çalışma süresi, açılış sayısı, 9 canlı kontrol, uyarılar, "Analiz çalıştır" ve "Açılış kontrolünü çalıştır" düğmeleri, geçmiş raporlar. API: `GET /api/diagnostics`, `POST /api/analyze`, `POST /api/boot-check`.

## 9. Sorun giderme
- **Kilit takıldı:** 300 sn (join) / 900 sn (araştırma) sonra kendiliğinden düşer; acele için `wa.ps1 agent reset <ad>` veya panel → Ajanlar → "🔓 Kilidi Bırak".
- **`claimed:false (busy)`:** normaldir — önceki tur sürüyor; hiçbir şey yapma, tek satır yaz, bitir.
- **`SYNC_TIMEOUT` / `retry`:** WhatsApp Web reload sonrası "Your messages are downloading" 100-160 sn sürebilir; `join_flow.js` 160 sn bekler. Yine olmazsa apply etme; `wa.ps1 release --note "retry: <res>" --defer <kod> --defer-seconds 900` çağır; kod 15 dk sonra tekrar denenir, kuyruk tıkanmaz. **Retry sonrası already_member işaretleme yok.**
- **WhatsApp "Use here" / ikinci sekme:** Aynı anda ikinci WhatsApp Web sekmesi açmak oturumu kilitler ("WhatsApp is open in another window") ve reload'u yavaşlatır. `wa-join` dışında WhatsApp sekmesi açma; yanlışlıkla açıldıysa kapat, ana sekmede "Use here" tıkla (sayfa yeniden yüklenir, 2-3 dk bekle).
- **RAM/Chrome şişmesi:** Araştırma ajanları websearch öncelikli çalışır; tarayıcı şartsa 1 sekme açıp hemen kapatır. Açık kalan arama/sosyal medya sekmeleri Chrome'u 6-8 GB'a çıkarıp WhatsApp yüklemesini yavaşlatır; sekme hijyeni zorunludur.
- **Google captcha:** o sekmeyi kapat, `websearch` aracına geç; aynı motoru zorlama. Subagent'ler farklı motorları dener.
- CLI hatası: `wa.ps1 selftest`. Tutarsızlık: `wa.ps1 report`, `wa.ps1 status`, `wa.ps1 agent list`.

## 10. Sürüm
- **v2.11 (21 Ara 2026 — Antigravity kökten iyileştirme):** Kanonik konum `C:\COMPUTERUSEAGENT\whatsapp-groups`. Yeni modüller: `opencode_client.py` (dinamik CLI keşfi + ~70ms salt-okunur `opencode.db` okuma — ~266x hız), `watchdog.py` (split-brain pause, gecikmiş tetik, yol sapması ve sahipsiz running ajan tespiti + `--heal`/`--rearm`), `priority.py` (çok-faktörlü kuyruk önceliklendirme + dil çeşitliliği), `maintenance.py` (online SQLite yedek + `integrity_check` + log rotasyonu + davet kodu maskeleme). `validate.py`: HTTP 429/5xx/timeout geçici hataları `validated_at=NULL` bırakır + üstel backoff + `%25` alarm. `join_flow.js` v3.0: staging-first (`LINK` sohbeti + tek-seferlik `insertText` + doğrulanmış popup kapatma + eval-free snapshot-ref fallback + `direct` fallback). `wa.ps1` → yerel Panel `/api/cli` hızlı yolu (`HAJJBOT_FAST_API=0` ile kapatılabilir) + `web.py` Host/Origin CSRF koruması + opsiyonel `HAJJBOT_WEB_TOKEN` + `tests/` regresyon paketi. Ayrıntı: `ANTIGRAVITYBULGULAR.md`.
- **v2.10 (16 Ara 2026):** CompTIA WhatsApp köprüsü: `src/hajjbot/comptia.py` + CLI `wa.ps1 comptia init/sync/chat-job/send-file/ack/goal`; `logs/comptia_state.json` (hedef takibi: yeni 15 sohbet açık katılım), `comptia_outbox.json` (kutlama/durum/yanıt kuyruğu), `comptia_inbox.json` (kullanıcı mesajları); `scripts/comptia_bridge_code.js` (1 dk kod köprüsü, wa-web I/O, join kilidi aktifken atlar) + CompTIA Sohbet Ajanı (1 dk, ayrı oturum `ses_d804e232effeIHJxujosCVB1eA`). Join flow'da `Request sent` popup'ı gerçek fare tıklamasıyla kapatılır; her yeni `joined` için tek kutlama mesajı (grup adı, kod, link, süre, güncel sayılar) ve 3 dk'da bir durum mesajı gönderilir. Kullanıcı CompTIA'dan komut verebilir; yanıt 1-2 dk içinde gider. `config.json → agent_schedules.comptia_bridge/comptia_chat`. **21 Ara 2026 devam:** 16 Ara'daki CompTIA pause/stop'u kaldırıldı (`resume`+`clear-stop`), CompTIA hedefi sıfırlandı (0/15 taban 62); 6 otomasyon bitişi 21 Ara 2027'ye uzatıldı (hiç durma modu; güncel id'ler `config.json → agent_schedules` içinde) ile yenilendi (join `aut_298323e15001g6qxnI0YZYee5X`, araştırma `aut_298323e18001B274L1HuPXBBjX`, doğrulama `aut_298323e1b001K8NwkpkkxkCgvT`, rapor `aut_298323e1e001C5HJvEP4QfUoXu`, köprü `aut_298323e56001rlgkHb6zSZsiwE`); takılı CompTIA sohbet oturumu (5066 mesaj) yerine temiz oturum `ses_d67c511b3ffevr8Rm76NlbZEvG` + `aut_2983afb9b001MMpYgrXCh6Im0b`. İlk canlı sonuçlar: SnS Tourism Zone `requested` 13:50:48, Khidmat-e-Ujra `joined` 13:55:51. **16:26 sunucu restart sonrası:** browse relay süreci bayatladı (durum 'connected' dese de tüm sekme işlemleri 'extension is not connected' verdi; 3 deneme SYNC_TIMEOUT+defer oldu). Kök çözüm: 19988 dinleyen `browse` relay süreci yenilendi (yeni pid ile eklenti ~10 sn'de yeniden bağlandı); masaüstü GUI kontrolü kullanıcıda olduğu için GUI denenmedi. Sonraki tur normale döndü (16:37:36 BCR7... `requested`).
- **v2.9 (16 Ara 2026):** Join kökten yenilendi: `join_flow.js` DOM durum makinesi (loading/login/checking/popup/pane; "Archived" beklemesi kaldırıldı; 160 sn sync toleransı; tek kod/tur; `already_member` yalnızca tam yüklenmiş ana ekranda). Retry cooldown (`wa.ps1 defer` / `release --defer`; `code_cooldowns`; kuyruk tıkanmaz). Retry/timeout sonrası yanlış `already_member` işaretleme kaldırıldı; yanlış işaretlenen 3 kod geri alındı. *(Eski otomasyon ID'leri `config.json → agent_schedules` içinde `aut_29850...` ile güncellendi; kanonik geçiş için `wa.ps1 automations spec`.)* Araştırma: 16 paket / 459 reçete / 19 ajan; koordinatör 4 dk × en fazla 4 ajan; doğrulama 3 dk. `AGENT_TEMPLATE.md` v2.9: websearch öncelikli, en fazla 1 sekme + anında kapatma (Chrome bellek hijyeni).
- **v2.6 (16 Ara 2026):** Yeniden başlatma tespiti + açılış kontrolü (`boot-check`), sistem analizi (`analyze`), otomatik açılış zinciri (`boot-start.ps1` + Startup VBS → web paneli + Chrome/WhatsApp Web + kontrol), panelde **Sistem** sayfası ve tanılama API'leri.
- **v2.5 (16 Ara 2026):** Modern panel tasarımı (10 sayfa; yeni **Canlı** izleme + `/api/live`), SVG infografikler, sosyal medya odaklı araştırma: 11 paket / 305 sorgu (yeni `social-radar` paketi + her pakette sosyal platform dalgası; Instagram, Facebook, TikTok, X, YouTube, Threads, Snapchat, Telegram öncelikli). 14 ajan (yeni `research-social-radar`).
- **v2.3 (16 Ara 2026):** Otomasyonlar kullanıcı sohbetinden ayrıldı: her ajan kendi ayrı OpenCode oturumunda (ayrı sohbet) çalışır (Join · Araştırma Koordinatörü · Doğrulama · Rapor). Kullanıcı sohbeti artık yalnızca kullanıcıyla konuşur; ajan mesajları buraya gelmez. Panelden tümü izlenir/yönetilir. `opencode-cli.exe run --session <yeni>` ile oluşturulan 4 oturum `config.json → agent_schedules.session` alanlarında kayıtlıdır.
- **v2.2 (16 Ara 2026):** Çok-ajanlı mimari — `join` + 10 `research-<paket>` + `validate` + `report` ajanları; `agents`/`agent_runs` tabloları; `agent claim/hb/finish/pause/resume/reset/list/runs`, `agents next-research`, `validate-inbox` komutları; `inbox\outbox` + `inbox\archive` akışı; 4 ayrı zamanlanmış otomasyon (join 2 dk · araştırma koordinatörü 6 dk · doğrulama 4 dk · rapor 30 dk); panelde **🤖 Ajanlar** sayfası ve ajan API'leri.
- **v2.1:** Tek-uçuş kilidi (`claim`/`release`, `run_lock`), busy tetiklerin atlanması, idempotent `apply`.
- **v2.0:** SQLite + modüler paket + tek CLI + 175 sorguluk 10 paketli araştırma + web paneli + otomatik başlangıç.
