# 🕋 HajjBot 2.11 — WhatsApp Hac/Umre Grup Sistemi

Hac/Umre WhatsApp gruplarını çok dilli/dinamik araştırma (16 paket, 459 reçete, 19 ajan) ile bulan, doğrulayan, en az 2 dk aralıkla katılım/istek deneyen (`MODE="staging"` `LINK` ~21 sn), çok-kanallı WhatsApp bildirimleri (CompTIA emekli), yerel **MCP sunucusu (`hajjbot_*`)**, Watchdog ve `http://127.0.0.1:8765` canlı paneli sunan sistem (`C:\COMPUTERUSEAGENT\whatsapp-groups`).

## Hızlı başlangıç
```powershell
cd "C:\COMPUTERUSEAGENT\whatsapp-groups"
& .\scripts\wa.ps1 status          # durum + guard
& .\scripts\wa.ps1 tick            # sıradaki kodlar / bekleme / limit
& .\scripts\wa.ps1 report          # tam rapor (markdown)
& .\scripts\web-start.ps1          # http://127.0.0.1:8765
```
Her otomatik çalıştırmada izlenecek adımlar: **`RUNBOOK.md`**.

## Mimari
```
browser/   join_flow.js, research_google.js, tabs.md   → tarayıcı (Chrome/browse) katmanı
research/  AGENT_TEMPLATE.md + (koddaki 16 paket)     → paralel araştırma ajanı promptları (websearch öncelikli, sekme hijyeni)
inbox/     batch-*.txt, agent-*.txt                   → kanonik aday beslemesi
src/hajjbot/
  config.py     ayarlar + zaman (UTC+3)
  db.py         SQLite bağlantısı, state kv
  core.py       guard/tick, aday seçimi, apply, skip, mark, pause/resume/stop, günlük cap
  validate.py   paralel HTTP og:title doğrulama + terfi
  ingest.py     kanonik satır / raw dosya alma + otomatik doğrulama
  research.py   459 reçete, 16 paket (sosyal medya paketleri dahil), round-robin batch, agent prompt render
  report.py     markdown rapor
  cli.py        wa.ps1 komutları
  web.py        localhost REST API + statik dashboard
  static/index.html  tek sayfa panel (bağımlılıksız)
  migrate.py    legacy queue.json/state.json → SQLite
  schema.sql    tablolar: groups, attempts, events, research_recipes, state
scripts/   wa.ps1, web-start.ps1, web-stop.ps1
data/      hajjbot.sqlite3 + imports/legacy-2026-12-16/ (arşiv)
logs/      log.txt, events.jsonl, research-log.jsonl, web.log, report-latest.md
reports/   tarihli raporlar ve legacy arşiv
```

## Veri modeli (SQLite)
- `groups`: ~640+ kayıt — `status`: `joined`(31) · `requested`(28) · `pending_check`(193) · `unchecked`(131) · `skipped_community`(15) · `expired`(9) · `skipped_irrelevant`(63) · `joined_community`(2) · `joined_readonly`(1) · `already_member`(1) + `lang, region, source, hint, note, found_at, validated_at, checked_at, validation_note`.
- `attempts`: her deneme (ts, kod, ad, kind, outcome, counted, süre, detay).
- `events`: tüm sistem olayları (migration, ingest, validate, update, research_take, pause/resume/stop, config_change…).
- `research_recipes`: 175 sorgu (10 paket × dil/site/motor); kullanım sayacı ve son kullanım zamanı.
- `state`: paused, stop_until, last_attempt_at, cap_date, auto_joins_today, research_cursor, last_research_batch, **run_lock** (tek-uçuş kilidi: token, kira, claim kodları), **applied_hashes** (idempotent apply), `agent_lock:<ajan>`, `agent_paused:<ajan>`, `research_agent_cursor`, `ingested_files`.
- `agents` + `agent_runs`: 19 ajanın kayıt defteri (join + 16 araştırma + validate + report; durum, görev, heartbeat, çalışma/başarı/hata) ve çalışma geçmişi.
- `code_cooldowns` (state): retry edilen kodların 15 dk cooldown'u (`wa.ps1 defer` / `release --defer`).

## Çok-ajanlı mimari (v2.9)
Ayrı ajanlar, ayrı kilitler, tek panel (`🤖 Ajanlar` sekmesi):
`join` (run_lock + wa-web; v2.9 DOM tabanlı `join_flow.js`, tek kod/tur, 160 sn sync toleransı) · 16 `research-<paket>` ajanı (sosyal medya paketleri dahil; websearch öncelikli, en fazla 1 tarayıcı sekmesi açıp hemen kapatır; kendi `inbox\outbox\<ajan>__<run_id>.txt` dosyaları + `agent_lock`) · `validate` (outbox içe alma + HTTP doğrulama) · `report` (markdown rapor). Zamanlanmış 4 otomasyon: Join 4 dk · Araştırma Koordinatörü 4 dk (en fazla 4 ajan/tur) · Doğrulama 3 dk · Rapor 30 dk — **her biri ayrı OpenCode oturumunda (ayrı sohbet) çalışır**; kullanıcı sohbetine otomasyon mesajı gelmez. Komutlar: `wa.ps1 agent ...`, `wa.ps1 agents next-research`, `wa.ps1 validate-inbox`, `wa.ps1 defer <kod>`. Ayrıntı: `RUNBOOK.md`.

## Tek-uçuş kilidi (v2.1)
Her otomatik tur ilk olarak `wa.ps1 claim` çalıştırır. Kilit boşsa tur `next_codes` ile birlikte kilidi alır (300 sn kira); kilit doluysa yeni tetik `claimed:false, reason:"busy"` alır ve hiçbir şey yapmadan biter. `apply` kilidi otomatik bırakır; retry/boş turda `wa.ps1 release --note ... --defer <kod> --defer-seconds 900` çağrılır (kod cooldown'a alınır; kuyruk tıkanmaz). Aynı `result.json` ikinci kez uygulanamaz; kilit kapsamı dışındaki kodlar reddedilir. Ayrıntı: `RUNBOOK.md`.

## Durum makinesi
`unchecked → (validate) → pending_check → (tur) → joined | requested | joined_readonly | already_member | skipped_community | expired | rate_limited | joined_unknown`
`pending_check/unchecked → (skip) → skipped_irrelevant`. Topluluk/geçersiz/skip adaylar cap harcamaz; `joined`/`requested` cap'i 1 artırır; `rate_limited` otomatik 6 saat `stop_until` yazar.

## Güvenlik
Yalnızca `127.0.0.1:8765` dinler; gruplara mesaj atılmaz; ödeme/hesap ayarı yok; kullanıcı oturumu kullanılır (QR/2FA kullanıcıda). Otomasyonu tek komutla durdurma: `wa.ps1 pause` veya panel → Kontrol. Eski sürüm dokümanı: `reports/PLAYBOOK-legacy.md`; eski veri: `data/imports/legacy-2026-12-16/`.
