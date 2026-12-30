# 📜 Değişiklik Günlüğü (`CHANGELOG.md`)

## `v9.5.0` — `ZERO-POISON · FULL-CHANNEL · MULTI-ENGINE TURBO-BREAKOUT` (`2026-12-30`)
- **`K-80` & `K-80B` (P0):** Zehir-kod (23–26 karakter yapışık sohbet zaman damgalı kodlar) sonsuz `modal_rl_cooldown` kilidi tamamen kırıldı! `hajjbot-types` & `hajjbot-parse` kesin `22` karakter kuralına geçirildi (`fast_scan_bytes` 22-karakter kırpma + `MaskedInviteCode::normalize_22`); `wa_web_modal_validator.js v9.5` `HARD_RATE_RE` vs `SOFT_TRY_AGAIN_RE` (`>= 3` ardışık geçerli 22-karakter kod eşiği) ayrımı eklendi; `hajjbot-smart-ingest` zehir-kod karantinası (`logs/poison_codes_quarantine.jsonl`); `TARAYICI-WA v9.5` kesin `{22}` regex; Blood `#15` `is_global_modal_rl` + `should_quarantine_code` (**`47/47` VM PASS, `0` lint**).
- **`K-82` (P1):** `liste.py::export_lists_incremental()` gerçek `lists/link-kayit-defteri.csv` yazımına bağlandı → **`lists_drift: 359 → 0`** ve **`DENEY` E2E Simülasyonu `8/8` (`100%`)**!
- **`K-83` (P1):** `hajjbot-smart-ingest` içine süreçler-arası **`fs4` global HTTP hız kilidi** (`data/wa_http_pacing.lock`, `>= 2200 ms` aralık, en fazla `5` doğrudan HTTP probu/tur) eklendi.
- **`K-84B` (P1):** `hajjbot-bio-hopper` `>= 2` belirgin TR İslami sinyal kuralı + `hajjbot-telegram-graph` 15 taze Türkçe İslami Telegram tohum kanalı.
- **`K-85` & `K-86` (P1):** `comptia.py` bayat `validate_alarm` (`> 2 sa` veya `unchecked == 0`) otomatik temizliği + `4 sa` (`14400 sn`) uyarı tekilleştirme (30 dk'lık `HTTP 429=3` spamı bitti!); durum mesajına canlı `WA-DOGRULA` kuyruk telemetrisi + en az `25 dk` periyodik aralık eklendi.
- **`K-87` & `K-88` & `K-89` (P2):** `[OMNISCOUT v9.5]` canlı kuyruk telemetrisi, `HajjBot · Katılımlar` davet kodu maskeleme (`****SON6`, sıfır ham kod sızıntısı), `HajjBot · Komut` v9.5 rehberi ve **42-kapılı `scripts/qa-v95.ps1` (`42/42 PASS`)**!

## `v9.0.0` — `ZERO-BOTTLENECK TURBO-JOIN` (`2026-12-30`)
- **`K-72` (P0):** `transient_retry_queue` kapasitesi `600 → 2000` yükseltildi, ROI-öncelikli tahliye + kaynak koruma (`drain_transient_retry_queue` açık devrede `0` sürtünme & orijinal kaynak koruma) + `bio-hopper` TR İslami sayfa sinyali & `12` kod/tur tavanı.
- **`K-73` (P0):** `WA-DOGRULA v9.0` — `4` kod / `6` dk, `4,2 sn` tıklama aralığı, `18 dk` deterministik modal soğuma, 3-kademeli Tier-0 ROI sıralama + Blood `#15` `modal_pace_safe(4,6)` (`46/46` VM testi, `0` lint).
- **`K-74` (P0):** `hajjbotd /api/validate_og` simetrik Tailscale eş doğrulama uç noktası + `XBASEMX` otomatik algılama.
- **`K-75` (P1):** `TARAYICI-WA v9.0` Mikro-Eval (`a[href]` + son 25 mesaj satırı `<15ms`, sıfır `30s eval timeout`).
- **`K-76` (P1):** `tr_classifier_lexicon.json v9.0` (`ehad`, `evrensel hafiz`, `manevi rehberlik`, `telakki`, `ihl`, `mekteb`) + `hajjbot-youtube-deep` sıkı TR İslami kanal filtresi.
- **`K-77/78/79` (P1/P2):** `SOSYAL-DERIN v9.0` hızlı SERP, `HİCAZ`/`KAŞİF` `highRoiRetry >= 15` Smart Starvation-Gate, `Doctor 96/100`, `Pre-Resume 10/10`, 36-kapılı `scripts/qa-v9.ps1` (`36/36 PASS`).

## `v8.5.0` — `ZERO-429 BREAKOUT` (`2026-12-30`)
- **`K-66` (P0):** `WA-DOGRULA` (`browser/wa_web_modal_validator.js`), Rust `hj modal-batch` & `hj ingest-verified`, Blood `#15 hajjbot-modal-validator` (`ModalLease` lineer kilit), üstel 429 devre kesici (`10m→30m→2h→6h`), 4 yeni MCP aracı (`84 → 88`).
- **`K-67`:** `hajjbot-nextjs-dir` 6 Türkçe WhatsApp grup dizinine genişletildi + `wpg_git_done` 7g TTL + `SOSYAL-DERIN` 4x sosyal yedek tarama.
- **`K-68`:** `BIO-HOPPER` yalnızca Bio-Hub / Dizin / Telegram / WhatsApp URL filtresine yükseltildi.
- **`K-69`:** `hajjbot-query-mutator` gerçek 4-havuz Round-Robin + `6/6` farklı şehir harmanlaması.
- **`K-70`:** `WPJSON-RS` — WordPress JSON REST API (`/wp-json/wp/v2/posts`) + 6-dizin Jina L2 + Reddit-TR madencisi.
- **`K-71`:** `GÖZ-OCR` konsol/daemon pencere dışlaması, `DEMİRCİ-BLD` `15-Paket`, SHA-256 olay zinciri onarımı ve 32-kapılı `scripts/qa-v85.ps1` (`32/32 PASS`).

## `v8.0.0` — `APEX-OMNI-15X` (`2026-12-29`)
- `43` Rust crate, `14` Blood paketi, `84` MCP aracı, `34/35` OpenCode otomasyonu.
- `K-56` sıfır yabancı sızıntı kalkanı (`exact-match "islami"`, Rust↔Python parite, Blood `#14`).
- `SearXNG Hydra v8.0.0` (`:8888`, 6 temiz motor, `primp` BoringSSL, `r.jina.ai` L2 429→primp yedekleme).
- `YOUTUBE-RS` 3-katmanlı derin madenci, `SITEMAP-RS`, `TARAYICI-WA v8` `5×9.5s` bekleme.

## `v7.0.0` — `HYDRA-10X` (`2026-12-29`)
- `tr_classifier_lexicon.json v7`, HTML entity çözücü (`K-46`), `transient_retry_queue.json` (`K-48`), `hajjbot-wreq-spider` (`K-49`), `hajjbot-youtube-miner`, `hajjbot-telegram-graph`, `hajjbot-bio-hopper`, Blood `#11 hajjbot-pace-fsm`.

## `v5.0.0 – v6.0.0` — `SOVEREIGN COMMANDER & PARITY` (`2026-12-28 → 2026-12-29`)
- `hajjbot-xray`, `hajjbot-pulse-push`, `hajjbot-lexicon`, `hajjbot-smart-ingest`, `wa_channel_bridge_v5.js`, 0-UAC Windows daemon süpervizörü, `hajjbot-native` OpenCode eklentisi.

## `v2.12 – v4.6` — `FOUNDATION & r16-strict-v1` (`2026-12-21 → 2026-12-28`)
- Çok-kanallı WhatsApp mimarisi, `LINK` staging katılımı, `tab_lease`, `agent_bus`, `r16-strict-v1` kontrol düzlemi ayrımı, ilk Rust + Blood çekirdeği.
