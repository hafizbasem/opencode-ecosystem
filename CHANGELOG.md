# 📜 Değişiklik Günlüğü (`CHANGELOG.md`)

## `v11.5.0` — `PHOENIX · HYPER-RUST 1.101 × BLOOD 0.0.26 ENGINE` (`2026-12-30`)
- **`K-99` (P0) — Nöral TR İslami Sınıflandırıcı (`#44 hajjbot-neural-tr`) & `Lexicon v11.0`:** Hibrit leksikal + 384-dim pozitif/negatif centroid + `lexicon_candidates.jsonl` otomatik kök logger + `#[optimize(speed)]`. Canlı `ingest-rescue --apply` ile **6 saf TR İslami grup kurtarıldı** (`TÜRKİYE İLİTAMLILAR 80.0`, `Ahmet Hazım Uluşahin İHO 84.0`, `EHAD DERS ve BİLGİLENDİRME GRUBU 86.0 +24 open`, `AGD KOCAELİ`, `Hz. Mahmud Sami Sevenleri 2`, `Telâkki Duyuru`).
- **`K-100` (P0) — SQLite WAL Sıfır-Sapma Tetikleyicileri & Reaktif CSV Daemon:** `zero_llm.py` `dry_run=False` fix + `hajjbot-db` `3/3` WAL tetikleyicisi (`trg_groups_seq_ins/upd/del`) + `hajjbotd` 3 sn reaktif `<15 ms` UTF-8-BOM atomik CSV yazıcı (**`db=3008 / csv=3008 / drift=0 / seq=15`**).
- **`K-101` (P0) — Dizin Sağlık Koruyucusu (`#45 hajjbot-domain-guardian`) & `DİZİN-RS v11`:** `Closed|HalfOpen|QuarantinedHijacked|Dead` + K-90 SHA-256 ledger alarmı (`gruplinkleri.com` otomatik `QuarantinedHijacked: duniatogel` karantinası, 5 ölü dizin izole, `wpg_git_done.json` 7 günlük TTL).
- **`K-102` (P1) — Paralel `SEARX-RS` (`6.85x`), Derin `TELEGRAM-RS` & AÖF-İlahiyat `BIO-HOPPER`:** `run_searx_mine` `buffer_unordered(4)` (**`69.0s → 10.07s`**), Telegram kanal açıklaması + `?before=<min_id>` derin sayfalama, AÖF-İlahiyat kalkanı.
- **`K-103` (P0) — Tazelik-Öncelikli Keşif (`#46 hajjbot-fresh-pulse`) & `TAZE-NABIZ`:** YouTube Community Tab (`/posts` `backstagePostRenderer`, canlı `ch=4, posts=32, 12.4s`) + `telegra.ph`/`notion.site`/`forms.gle`/`medium.com`/`padlet.com` + `%100` tazelik operatörlü Mutator & YouTube + yeni aktif **`TAZE-NABIZ`** otomasyonu (`36/36` aktif, `0` fail).
- **`K-104` (P1) — `WA-DOGRULA v11` & Open-Chat Fast-Lane:** `modal_desc` + `open_chat_prob` çıkarımı + `hajjbot-smart-ingest` `NeuralTrEngine` & `fast_lane` puan bonusu.
- **`K-105` (P1) — Context Governor v11:** `KOMUTAN` `coordinator` (`220K`, korumalı), 98-MCP kalibrasyonu + `--auto-compact` + `logs/compact-episodes.jsonl` (canlı `KATILIM` `161.5K → 61.4K`, **`compliance 80% → 95.0%`**).
- **HYPER-RUST `1.101.0` (`#47–#52`, Toplam `52` Crate, `0` Uyarı, ThinLTO + `trim-paths="object"`):** `#47 hajjbot-zero-copy` (`rkyv 0.8` `70.3 µs` + `simd-json`), `#48 hajjbot-redb-store` (`redb 2.4` ACID KV `13.1 µs`), `#49 hajjbot-ac-simd` (`daachorse` `484` kalıp, **`29.01x` hızlanma**), `#50 hajjbot-rrf-search` (`tantivy 0.24` BM25+384d+SIMD RRF `1.9 ms`), `#51 hajjbot-blood-bridge` (`wasmtime 31` canlı `blood_hot_scorers.wasm` `21.9 µs`, `<1 ms` hot-reload), `#52 hajjbot-chaos-proptest` (`proptest` + `!` never type, `133` durum, **`0` Rust↔Blood farkı**).
- **BLOOD `0.0.26` (`#16–#22`, Toplam `22/22` Paket, `66/66` VM PASS, `36,696` `--fuzz` PASS, `0` Lint):** `hajjbot-phoenix-invariants`, `hajjbot-verify-models`, `hajjbot-linear-vault`, `hajjbot-algebraic-pipeline` (`needs/fails/provide { MemFs }`), `hajjbot-wasm-hot-scorers` (`@export("hb_*")`), `hajjbot-fuzz-differential`, `hajjbot-native-cli-bench`.
- **`98` Yerel MCP Aracı (`#89–#98`) & `72/72` QA (`scripts/qa-v115.ps1`):** `72/72 PASS | 0 FAIL` (`105/105` kusur %100 kapalı!).

## `v10.0.0` — `SUPPLY-EXPLOSION · OPEN-CHAT ENGINE · ZERO-429-BYPASS` (`2026-12-30`)
- **`K-90` (P1):** `hajjbot-events` SHA-256 olay zinciri eşzamanlı yazım yarışı süreç-içi `Mutex` + süreçler-arası **`fs4` exclusive file lock** (`logs/fleet-events-chain.lock`) + 80-yazım stres testiyle kökten çözüldü (`227/227 ok=True`).
- **`K-91` & `K-92` (P0):** `hajjbot-nextjs-dir` `slug_islamic_score` + sert oyun/PDF/spam bloklisti + `wpg_git_done` elemesi + `21` sayfalanmış TR dizin + `SOSYAL-DERIN v10` (`6/tur` Tier-0 `/git/` + kesin 22-kar + açık-sohbet SERP).
- **`K-93` (P0):** `hajjbot-youtube-deep v10` (`64` sorgu + `6 sa` kanal soğuma + otomatik saf TR kanal hasadı `2→6+`, `150` tavan); `hajjbot-telegram-graph v10` (`scans==0` önceliği + 2-hop bio URL → `hop_url_queue.jsonl`).
- **`K-94` (P0):** `hajjbot-bio-hopper v10` (`rust-v10.0-bio-hopper-2hop-jina`): esnaf/mobilya gürültü filtresi + JS-ağır Facebook/Forum/BioHub URL'leri için otomatik `:8888/fetch_jina` L2 yükseltmesi + `36` SearX sorgusu.
- **`K-95` (P1):** Zero-429-Bypass — `hicaz.md`, `kasif.md` & OpenCode `HİCAZ`/`KAŞİF` wake promptlarında doğrudan `chat.whatsapp.com` HTTP/1.1 isteği kesin yasaklandı; `GLOBAL_HTTP_MIN_GAP_MS=3500ms`, `direct_http_budget=3`.
- **`K-96` (P1):** Sohbet-Açık Motoru v10 — `tr_classifier_lexicon v10.0` (`47` açık-sohbet terimi), `compute_open_chat_bonus` **`+35/-20`**, `hajjbot-query-mutator` `184` sorgu (`24` özel `open-*`), Blood `#15` `SlugSignal` + `OpenChatSignal` (**`49/49` VM PASS, `0` lint**). İlk turda canlı açık-sohbet TR katılımı (`DGS İLAHİYAT İLİTAM`, `joined=136`)!
- **`K-97` & `K-98` (P1/P2):** `ENVANTER v10` doğrudan `wa.ps1` subprocess'ine alındı (**`DENEY 8/8`, `lists_drift=0`**, `Pre-Resume 10/10`, `Doctor 96/100`), `\u{0300}..=\u{036F}` şapkalı Türkçe harf katlama (`â/î/û`) ve **48-kapılı `scripts/qa-v10.ps1` (`48/48 PASS`)**!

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
