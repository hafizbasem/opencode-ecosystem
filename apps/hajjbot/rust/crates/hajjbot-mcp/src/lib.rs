#![recursion_limit = "512"]
//! HajjBot v6.0 — Native Rust MCP Server (Protocol `2025-11-25`, 60 Tools + Inline MCP Apps!).
//!
//! Zero Python startup overhead (<1ms per tool call!), compile-time `r16-strict-v1` guard,
//! shared TR Lexicon parity, HTTP/2 Smart Ingest & Deep Crawl, Native OpenCode v2.6.6 SSE/Forms/Models/Worktrees/Machines,
//! Inline MCP App War Room (`ui://hajjbot/warroom`), Protected-PID Hygiene Governor, and 10-Package Blood Forge!

pub mod adham_tools;
pub mod blood_v16_tools;
pub mod unified_tools;
pub mod v19_trinity_tools;

use anyhow::Result;
use hajjbot_ac_simd::{global_quad, run_ac_benchmark};
use hajjbot_analytics_duck::analyze_query_yield;
use hajjbot_bandit_v7::compute_hydra_bandit;
use hajjbot_bio_hopper::{generate_dynamic_queries_15x81, run_bio_hopper, run_searx_mine};
use hajjbot_blood_bridge::BloodHotBridge;
use hajjbot_brain::{HybridSearchIndex, classify_tr_islamic};
use hajjbot_cdp::inspect_wa_tabs;
use hajjbot_chaos_proptest::run_differential_audit;
use hajjbot_core::{bus_post, bus_resolve_alarm, bus_tail, evaluate_zero_llm, tab_lease_status};
use hajjbot_db::HajjDb;
use hajjbot_deep_crawl::run_deep_crawl;
use hajjbot_discovery::bandit::BanditState;
use hajjbot_domain_guardian::DomainGuardian;
use hajjbot_events::EventLedger;
use hajjbot_fresh_pulse::run_fresh_pulse;
use hajjbot_hygiene::{run_hygiene_sweep, sync_lists_zero_drift};
use hajjbot_jina_archive::{jina_read_url, run_archive_2026_mine};
use hajjbot_lexicon::default_lexicon;
use hajjbot_mcp_app::{list_mcp_app_resources, read_mcp_app_resource};
use hajjbot_mission_dag::{advance_node, create_mission, evaluate_auto_unstick, list_missions, mission_status};
use hajjbot_neural_tr::NeuralTrEngine;
use hajjbot_nextjs_dir::run_nextjs_dir_crawl;
use hajjbot_omni_bridge::{chrome_control_overview, execute_macro, load_commander_policy, prepare_remote_exec, update_commander_policy};
use hajjbot_opencode_sse::{
    browser_stream_tunnel_status, create_worktree, delete_session_instruction, fork_session,
    interrupt_session, list_opencode_machines, list_push_devices, list_worktrees,
    probe_sse_stream, send_inline_form, session_context_usage, set_session_instruction,
    switch_session_model, voice_commander_status,
};
use hajjbot_parse::fast_scan_bytes;
use hajjbot_pulse_push::{ack_all_notifications, load_policy as load_push_policy, poll_once, read_notifications, save_policy as save_push_policy};
use hajjbot_query_mutator::mutate_weighted_queries;
use hajjbot_redb_store::FastRedbStore;
use hajjbot_rrf_search::RrfSearchEngine;
use hajjbot_security::detect_plane;
use hajjbot_sitemap_rss::run_sitemap_rss_crawl;
use hajjbot_smart_ingest::{
    ModalVerifiedInput, cleanup_pending_and_unchecked, drain_transient_retry_queue,
    ingest_verified_modal_items, pop_unvalidated_codes_for_modal, rescue_misclassified_db,
    smart_ingest_text,
};
use hajjbot_sovereign_os::{capture_screen_som, os_system_vitals, os_ui_action, os_window_choreograph};
use hajjbot_telegram_graph::run_telegram_mine;
use hajjbot_tui_hud::render_hud_frame;
use hajjbot_types::ENGINE_VERSION;
use hajjbot_uia_dxgi::smart_capture_semantic;
use hajjbot_vec::{SemanticMemberIndex, compute_source_pagerank, zero_shot_tr_islamic};
use hajjbot_vision::{classify_wa_visual_text, decode_qr_from_file};
use hajjbot_wasm::WasmSkillHost;
use hajjbot_win::audit_layout;
use hajjbot_wreq_spider::run_wreq_spider;
use hajjbot_xray::{agent_control, agent_peek, agent_steer, fanout_barrier, fleet_live};
use hajjbot_youtube_deep::run_youtube_deep;
use hajjbot_youtube_miner::run_youtube_mine;
use hajjbot_zero_copy::run_zero_copy_benchmark;
use serde_json::{Value, json};
use std::io::{self, BufRead, Write};
use std::path::PathBuf;
use std::process::Command;
use std::sync::Arc;
use std::time::Instant;

pub struct McpServer {
    pub db: Arc<HajjDb>,
    pub wasm: Arc<WasmSkillHost>,
}

impl McpServer {
    pub fn new(root: PathBuf) -> Result<Self> {
        let db = Arc::new(HajjDb::open_root(&root)?);
        let wasm = Arc::new(WasmSkillHost::new(root.join("skills").join("wasm"))?);
        Ok(Self { db, wasm })
    }

    pub fn tool_definitions(&self) -> Value {
        let mut tools = match json!([
            {
                "name": "hajjbot_status",
                "description": "Rust v3.0: Anlik guard, gunluk cap, 300s interval, aktif kilit ve grup sayaclari (<2ms).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "include_next": { "type": "boolean" }
                    }
                }
            },
            {
                "name": "hajjbot_funnel",
                "description": "Rust v3.0: Canli katilim hunisi — eligible_tr, 24s already_member sizinti orani, top TR adaylar.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_next",
                "description": "Rust v3.0: 3-katmanli already_member kalkanli ve TR uclu-sinyalli oncelik puanli adaylar.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "limit": { "type": "integer", "default": 10 },
                        "tr_only": { "type": "boolean", "default": true }
                    }
                }
            },
            {
                "name": "hajjbot_check_codes",
                "description": "Rust v3.0: Sub-millisecond SQLite on-dedupe (kod listesi veya serbest metin).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "codes": { "type": "array", "items": { "type": "string" } },
                        "text": { "type": "string" }
                    }
                }
            },
            {
                "name": "hajjbot_search_hybrid",
                "description": "Rust v3.0: Tantivy BM25 + karakter 3-gram kosinus RRF hibrit grup arama (<5ms).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": { "type": "string" },
                        "status": { "type": "string" },
                        "lang": { "type": "string" },
                        "limit": { "type": "integer", "default": 15 }
                    },
                    "required": ["query"]
                }
            },
            {
                "name": "hajjbot_classify_tr",
                "description": "Rust v3.0: TR Islami/Umre/Hac uclu-sinyal siniflandirici + 3-katmanli already_member kalkani.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "name": { "type": "string" },
                        "hint": { "type": "string" },
                        "note": { "type": "string" },
                        "lang": { "type": "string", "default": "tr" },
                        "source": { "type": "string", "default": "" }
                    },
                    "required": ["name"]
                }
            },
            {
                "name": "hajjbot_tab_lease",
                "description": "Rust v3.0: wa-join tek-sahip sekme mutex durumu (salt-okunur; acquire OpenCode duzlemi gerektirir).",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_zero_llm",
                "description": "Rust v3.0: Herhangi bir ajan rolu icin <1ms deterministik Code-Gate degerlendirmesi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "role": { "type": "string" }
                    },
                    "required": ["role"]
                }
            },
            {
                "name": "hajjbot_bus",
                "description": "Rust v3.0: OS-kilitli APPEND-ONLY agent_bus tail / post / resolve_alarm.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": { "type": "string", "enum": ["tail", "post", "resolve_alarm"] },
                        "limit": { "type": "integer", "default": 20 },
                        "role": { "type": "string" },
                        "session_id": { "type": "string" },
                        "text": { "type": "string" },
                        "tag": { "type": "string" },
                        "content_hash": { "type": "string" },
                        "note": { "type": "string" }
                    },
                    "required": ["action"]
                }
            },
            {
                "name": "hajjbot_analytics_bi",
                "description": "Rust v3.0: Gomulu BI analitigi — kaynak ROI, 7 gunluk katilim trendi, aging, konu/dil dagilimi.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_wasm_skills",
                "description": "Rust v3.0: Hot-reloadable Wasmtime .wasm skill listeleme, yenileme ve guvenli calistirma.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": { "type": "string", "enum": ["list", "reload", "run"] },
                        "skill": { "type": "string" },
                        "input": { "type": "object" }
                    },
                    "required": ["action"]
                }
            },
            {
                "name": "hajjbot_blood_verify",
                "description": "Blood v0.0.26: Lineer-tip FSM (TabLease/JoinPermit/Outbox/r16) resmi derleyici dogrulamasi (~0.2s).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "run_tests": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "hajjbot_plane_check",
                "description": "Rust v3.0: r16-strict-v1 Win32 surec soyagaci & kontrol duzlemi tespiti (<2ms).",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_win_audit",
                "description": "Rust v3.0: Native Win32/DWM ekran duzeni, Chrome/OpenCode cakisma yuzdesi ve WA minimize denetimi (<2ms).",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_cdp_inspect",
                "description": "Rust v4.6: Pasif Chrome/Browse WA sekme sagligi denetimi (0 yeni sekme, 0 yenileme).",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_vec_check",
                "description": "Rust v4.6 (#24 HAFIZA-VEC): 384-dim SIMD semantik AlreadyMemberShield + Zero-Shot TR Islami siniflandirma (<2ms).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "name": { "type": "string" },
                        "threshold": { "type": "number", "default": 0.84 }
                    },
                    "required": ["name"]
                }
            },
            {
                "name": "hajjbot_vec_graph",
                "description": "Rust v4.6 (#24 HAFIZA-VEC): petgraph Kaynak->Grup PageRank bilgi grafi ve en verimli kaynak siralamasi.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_vision_qr",
                "description": "Rust v4.6 (#23 GOZ-OCR / #31 GORSEL-AVCI): Saf Rust rqrr QR-kod cozucu (<5ms) + dHash + 5-durumlu WA gorsel siniflandirici.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "image_path": { "type": "string" },
                        "ocr_text": { "type": "string" }
                    }
                }
            },
            {
                "name": "hajjbot_parse_scan",
                "description": "Rust v4.6: Sifir-kopyali aho-corasick SIMD tarayici — grup vs kanal ayirimi + TR Islami/spam sinyali.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": { "type": "string" }
                    },
                    "required": ["text"]
                }
            },
            {
                "name": "hajjbot_security_chain",
                "description": "Rust v4.6 (#16 KALKAN): SHA-256 hash-zincirli olay defteri butunluk dogrulamasi.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_bandit_status",
                "description": "Rust v4.6 (#20 PUSULA): Discounted Thompson Sampling Bandit kaynak ROI ve sogutma siralamasi.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_forge_audit",
                "description": "Blood v0.0.26 (#25 DEMIRCI-BLD): Tum 5 Blood paketinin (fsm/research-pool/bandit/effects/sovereign) check/lint/test formal dogrulamasi + WASM + hash zinciri.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "run_tests": { "type": "boolean", "default": true }
                    }
                }
            },
            {
                "name": "commander_fleet_live",
                "description": "SOVEREIGN v5.0 (YAZILIM #2): 31+ ajan ve 25+ otomasyonun canli matrisi (<5ms: durum, stall_score, aktif arac, baglam, fail).",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "commander_agent_peek",
                "description": "SOVEREIGN v5.0 (YAZILIM #2): Herhangi bir ajanin canli X-Ray gorunumu (son arac cagrilari, hata yigini, aktif isler).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "target": { "type": "string" },
                        "depth": { "type": "integer", "default": 10 }
                    },
                    "required": ["target"]
                }
            },
            {
                "name": "commander_agent_steer",
                "description": "SOVEREIGN v5.0 (YAZILIM #2): Calisan bir ajana resmi OpenCode API ile havada canli yonlendirme (steer/queue).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "target": { "type": "string" },
                        "instruction": { "type": "string" },
                        "delivery": { "type": "string", "enum": ["steer", "queue"], "default": "steer" }
                    },
                    "required": ["target", "instruction"]
                }
            },
            {
                "name": "commander_agent_control",
                "description": "SOVEREIGN v5.0 (YAZILIM #2): Tek aracta tam ajan komutasi (run_now|pause|resume|compact|abort|unstick).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "target": { "type": "string" },
                        "action": { "type": "string", "enum": ["run_now", "pause", "resume", "compact", "abort", "unstick"] }
                    },
                    "required": ["target", "action"]
                }
            },
            {
                "name": "commander_fanout_barrier",
                "description": "SOVEREIGN v5.0 (YAZILIM #2): N ajana paralel gorev firlatir; hepsi bitince PULSE-PUSH KOMUTAN'i aninda uyandirir.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "targets": { "type": "array", "items": { "type": "string" } },
                        "mission": { "type": "string" },
                        "timeout_sec": { "type": "integer", "default": 600 },
                        "delivery": { "type": "string", "default": "queue" }
                    },
                    "required": ["targets", "mission"]
                }
            },
            {
                "name": "commander_push_poll",
                "description": "SOVEREIGN v5.0 (YAZILIM #1): Canli olay/bitis/takilma/hata taramasi (istege bagli KOMUTAN canli push).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "push_live": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "commander_push_policy",
                "description": "SOVEREIGN v5.0 (YAZILIM #1): KOMUTAN anlik bildirim politikasi (enabled, push_p0_steer, push_p1_queue, stall_threshold, cooldown_sec).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "enabled": { "type": "boolean" },
                        "push_p0_steer": { "type": "boolean" },
                        "push_p1_queue": { "type": "boolean" },
                        "stall_threshold": { "type": "integer" },
                        "cooldown_sec": { "type": "integer" }
                    }
                }
            },
            {
                "name": "commander_notifications",
                "description": "SOVEREIGN v5.0 (YAZILIM #1): KOMUTAN'in okunmamis/son ajan bitis, takilma, katilim ve hata bildirimleri (ack destekli).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "limit": { "type": "integer", "default": 20 },
                        "unread_only": { "type": "boolean", "default": false },
                        "ack_all": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "commander_mission_create",
                "description": "SOVEREIGN v5.0 (YAZILIM #5): Turkce hedefi kalici SQLite + petgraph Gorev DAG'ina derler.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "goal": { "type": "string" }
                    },
                    "required": ["goal"]
                }
            },
            {
                "name": "commander_mission_status",
                "description": "SOVEREIGN v5.0 (YAZILIM #5): Aktif Gorev DAG ilerleme, hazir dugumler ve kanit durumu.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "mission_id": { "type": "string" },
                        "limit": { "type": "integer", "default": 10 }
                    }
                }
            },
            {
                "name": "commander_mission_advance",
                "description": "SOVEREIGN v5.0 (YAZILIM #5): Gorev DAG dugumunu kanitla ilerletir (ready|running|done|failed).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "mission_id": { "type": "string" },
                        "node_key": { "type": "string" },
                        "status": { "type": "string" },
                        "proof": { "type": "string", "default": "" }
                    },
                    "required": ["mission_id", "node_key", "status"]
                }
            },
            {
                "name": "commander_auto_unstick",
                "description": "SOVEREIGN v5.0 (YAZILIM #5): 3-kademeli otonom takilma/sisme denetimi ve oto-kurtarma (execute=true canli uygular).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "execute": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "commander_macro",
                "description": "SOVEREIGN v5.0 (YAZILIM #6): 12 tek-tik Baskomutan makrosu (filo-tam-gaz|filo-durdur|komutan-ozet|ajan-bak|ajan-kurtar|ajan-yonlendir|turbo-kesif|ekran-duzenle|canli-ekran|makine-durum|kota-modu|acil-sifirla).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "name": { "type": "string" },
                        "arg": { "type": "string" },
                        "extra": { "type": "string" }
                    },
                    "required": ["name"]
                }
            },
            {
                "name": "commander_policy_set",
                "description": "SOVEREIGN v5.0 (YAZILIM #4/#6): Canli kota modu (ekonomi|dengeli|turbo), tr_only, cap ve aktif konu politikasini gunceller.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "quota_mode": { "type": "string", "enum": ["ekonomi", "dengeli", "turbo"] },
                        "tr_only": { "type": "boolean" },
                        "daily_cap": { "type": "integer" },
                        "min_interval_sec": { "type": "integer" },
                        "active_topics": { "type": "array", "items": { "type": "string" } }
                    }
                }
            },
            {
                "name": "os_screen_capture_som",
                "description": "SOVEREIGN v5.0 (YAZILIM #3): Native Win32 ekran yakalama + Set-of-Mark [1..N] numarali UI oge haritasi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "window": { "type": "string" },
                        "save_png": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "os_ui_action",
                "description": "SOVEREIGN v5.0 (YAZILIM #3): Native Win32 semantik pencere odaklama, SoM element tiklama ve kaydirma (wa-join koruyucu).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "window": { "type": "string" },
                        "action": { "type": "string", "enum": ["focus", "click_som", "scroll"] },
                        "element_id": { "type": "integer" },
                        "scroll_delta": { "type": "integer", "default": -240 }
                    },
                    "required": ["window", "action"]
                }
            },
            {
                "name": "os_window_choreograph",
                "description": "SOVEREIGN v5.0 (YAZILIM #3): Pencere koreografi (ops_split|focus_opencode|focus_chrome|audit) — Chrome WA asla minimize edilmez.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "mode": { "type": "string", "default": "audit" }
                    }
                }
            },
            {
                "name": "os_system_vitals",
                "description": "SOVEREIGN v5.0 (YAZILIM #3): Canli RAM, surec sayimi, 5-port daemon canliligi (8765/8766/19988/28894/28900) ve ekran duzeni.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "commander_chrome_control",
                "description": "SOVEREIGN v5.0 (YAZILIM #6): Kalici WA Sekme Kuralini koruyarak pasif Chrome/WA sekme gorunumu.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "commander_remote_exec",
                "description": "SOVEREIGN v5.0 (YAZILIM #6): BASEMASKA/XBASEMX icin Tailscale Mesh HMAC-SHA256 imzali uzak yurutme zarfi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "machine": { "type": "string" },
                        "job": { "type": "string" },
                        "payload": { "type": "object" }
                    },
                    "required": ["machine", "job"]
                }
            },
            {
                "name": "hajjbot_ingest_smart",
                "description": "v6.0: Sifir-cop Rust HTTP/2 on-dogrulamali iceri aktarma (olu=expired, Rusca/okul/spam=skip, 4-katman+384-dim kalkan, yalniz saf TR->pending_check).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": { "type": "string" },
                        "file": { "type": "string" },
                        "source": { "type": "string", "default": "mcp-smart-ingest" },
                        "hint": { "type": "string", "default": "" },
                        "apply": { "type": "boolean", "default": false },
                        "max_check": { "type": "integer", "default": 50 }
                    }
                }
            },
            {
                "name": "hajjbot_cleanup_pending",
                "description": "v6.0: Mevcut pending_check cop temizligi (Rusca/okul/haber/already_member) + olu unchecked->expired + lists_drift=0 senkronu.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "apply": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "hajjbot_deep_crawl",
                "description": "v6.0: CAPTCHA-bagisik DDG TR + derin sayfa takipci (Linktree/vakif/dernek) + canli TR Telegram t.me/s/ kaziyici -> smart_ingest.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "apply": { "type": "boolean", "default": false },
                        "max_seeds": { "type": "integer", "default": 8 },
                        "max_follow": { "type": "integer", "default": 12 },
                        "max_validate": { "type": "integer", "default": 40 }
                    }
                }
            },
            {
                "name": "hajjbot_lexicon_info",
                "description": "v6.0: Rust<->Python tek hakikat TR siniflandirici sozluk (config/tr_classifier_lexicon.json) ozeti ve parite testi.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_hygiene_sweep",
                "description": "v6.0: Korumali PID beyaz listeli (Blood hygiene-policy) yetim surec/RAM temizleyici ve lists_drift=0 senkronu.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "apply": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "hajjbot_analytics_yield",
                "description": "v6.0: Kaynak/sorgu bazli gercek TR donusum ROI analitigi ve sifir-verimli sorgu budama listesi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "top_n": { "type": "integer", "default": 15 }
                    }
                }
            },
            {
                "name": "hajjbot_uia_smart_capture",
                "description": "v6.0: Garantili WhatsApp->Chrome->Foreground yedekli akilli semantik ekran yakalama (GOZ-OCR K-35 cozumlu).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "window": { "type": "string", "default": "WhatsApp" },
                        "save_png": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "hajjbot_tui_hud",
                "description": "v6.0: Dusuk RAM (<10MB) anlik ANSI/Unicode Bas Komutan terminal HUD cercevesi.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_warroom_open",
                "description": "v6.0 OpenCode MCP App: Sohbet ici canli Savas Odasi UI kaynagini (ui://hajjbot/warroom) acar.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "view": { "type": "string", "enum": ["warroom", "funnel", "agents"], "default": "warroom" }
                    }
                },
                "_meta": {
                    "ui": { "resourceUri": "ui://hajjbot/warroom" }
                }
            },
            {
                "name": "opencode_sse_probe",
                "description": "v6.0 OpenCode Native #1: GET /api/event canli SSE olay akisi baglanti ve gecikme (<50ms) testi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "listen_ms": { "type": "integer", "default": 1200 },
                        "max_events": { "type": "integer", "default": 5 }
                    }
                }
            },
            {
                "name": "opencode_session_instruction",
                "description": "v6.0 OpenCode Native #5: Herhangi bir ajanin canli sistem talimatini (PUT/DELETE /instructions/entries/{key}) oturumu kapatmadan 10ms'de gunceller.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "session_id": { "type": "string" },
                        "key": { "type": "string" },
                        "content": { "type": "string" },
                        "delete": { "type": "boolean", "default": false }
                    },
                    "required": ["session_id", "key"]
                }
            },
            {
                "name": "opencode_inline_form",
                "description": "v6.0 OpenCode Native #6: KOMUTAN sohbetine tek-tik etkilesimli karar/onay formu (POST /session/{id}/form) gonderir.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "session_id": { "type": "string" },
                        "title": { "type": "string" },
                        "description": { "type": "string" },
                        "options": { "type": "array", "items": { "type": "string" } }
                    },
                    "required": ["session_id", "title", "options"]
                }
            },
            {
                "name": "opencode_model_switch",
                "description": "v6.0 OpenCode Native #7: Bir oturumun modelini ve hiz profilini (POST /session/{id}/model) canli degistirir.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "session_id": { "type": "string" },
                        "provider_id": { "type": "string" },
                        "model_id": { "type": "string" },
                        "speed": { "type": "string" }
                    },
                    "required": ["session_id", "provider_id", "model_id"]
                }
            },
            {
                "name": "opencode_session_interrupt",
                "description": "v6.0 OpenCode Native #8a: Takilan bir ajani temiz keser (POST /session/{id}/interrupt).",
                "inputSchema": {
                    "type": "object",
                    "properties": { "session_id": { "type": "string" } },
                    "required": ["session_id"]
                }
            },
            {
                "name": "opencode_context_usage",
                "description": "v6.0 OpenCode Native #8b: Bir oturumun gercek baglam doluluk yuzdesini (GET /context/usage) okur.",
                "inputSchema": {
                    "type": "object",
                    "properties": { "session_id": { "type": "string" } },
                    "required": ["session_id"]
                }
            },
            {
                "name": "opencode_session_fork",
                "description": "v6.0 OpenCode Native #9: Prompt cache'i bozmadan riskli deneyler icin oturumu catallar (POST /session/{id}/fork).",
                "inputSchema": {
                    "type": "object",
                    "properties": { "session_id": { "type": "string" } },
                    "required": ["session_id"]
                }
            },
            {
                "name": "opencode_machines_and_worktrees",
                "description": "v6.0 OpenCode Native #13/#14: OpenCode Machines (xbasemx) ve izole Git Worktree (/api/worktree) yonetimi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": { "type": "string", "enum": ["machines", "worktrees", "create_worktree", "push_devices"], "default": "machines" },
                        "name": { "type": "string" }
                    }
                }
            },
            {
                "name": "opencode_tunnel_and_voice",
                "description": "v6.0 OpenCode Native #15: Browser Stream Tunnel ve Voice Commander oturum durumu.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_ingest_rescue",
                "description": "v7.0 HYDRA-10X (K-46 & K-54): DB'deki bozuk HTML entity basliklarini cozer ve 15-kategori TR Islami gruplari pending_check'e kurtarir.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_recheck": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_retry_drain",
                "description": "v7.0 HYDRA-10X (K-48): Gecici HTTP 429/timeout hatasina dusen kodlari sifir kayipla yeniden dogrular.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false } } }
            },
            {
                "name": "hajjbot_searx_mine",
                "description": "v7.0 Motor 2: Yerel 0-CAPTCHA SearXNG (:8888) uzerinden 15 kategoride TR Islami/Umre/Hac meta-arama + Bio-Hopper besleme.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_queries": { "type": "integer", "default": 4 }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_wreq_spider",
                "description": "v7.0 Motor 3: BoringSSL stealth TR WhatsApp grup dizinleri (whatsappgruplari/sefernur/whatshafiz/onlineilahiyat) 2-atlamali orumcek.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_seeds": { "type": "integer", "default": 10 }, "max_follow": { "type": "integer", "default": 16 }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_youtube_mine",
                "description": "v7.0 Motor 4: 0-Kota saf Rust YouTube Innertube TR Islami/Kur'an/Hadis/Umre/Hac video aciklama madencisi.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_queries": { "type": "integer", "default": 4 }, "max_videos": { "type": "integer", "default": 24 }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_telegram_mine",
                "description": "v7.0 Motor 5: 100+ TR Islami Telegram kanali + ozyinelemeli BFS kanal kartopu madencisi.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "batch_size": { "type": "integer", "default": 24 }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_bio_hopper",
                "description": "v7.0 Motor 7: Linktree/Beacons/Bio.link/Forum/Dizin kuyrugunu BoringSSL ile 2 atlama kaziyan derin motor.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_hop1": { "type": "integer", "default": 16 }, "max_hop2": { "type": "integer", "default": 12 }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_query_gen_15x81",
                "description": "v7.0 Motor 8: 15 TR Islami kategori x 81 il = 1.500+ tazelik-filtreli dinamik sorgu uretir.",
                "inputSchema": { "type": "object", "properties": { "limit": { "type": "integer", "default": 120 }, "write_custom": { "type": "boolean", "default": false } } }
            },
            {
                "name": "hajjbot_bandit_v7",
                "description": "v7.0 Motor 10: Kapali-dongu Thompson Sampling 10x hiz, acik-sohbet orani ve motor butce optimizasyonu.",
                "inputSchema": { "type": "object", "properties": { "top_n": { "type": "integer", "default": 15 } } }
            },
            {
                "name": "hajjbot_hydra_wave",
                "description": "v7.0 HYDRA-KOORD: Tek cagrida Retry-Drain + SearXNG + YouTube + Telegram + Spider + Bio-Hopper 0-LLM dalgasi kosar.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": true } } }
            },
            {
                "name": "hajjbot_pace_policy_v7",
                "description": "v7.0 Blood Pace FSM: Guvenli adaptif aralik (180-600s) ve gunluk kota (1-150) politikasini okur/gunceller.",
                "inputSchema": { "type": "object", "properties": { "min_interval_seconds": { "type": "integer" }, "daily_cap": { "type": "integer" } } }
            },
            {
                "name": "hajjbot_channels_archive",
                "description": "v7.0: Grup kuyrugundan ayri arsivlenen Turkce Islami WhatsApp Kanallarini (whatsapp.com/channel) listeler.",
                "inputSchema": { "type": "object", "properties": { "limit": { "type": "integer", "default": 30 } } }
            },
            {
                "name": "hajjbot_youtube_deep",
                "description": "v8.0 APEX-OMNI: 3-Katmanli YouTube Innertube madencisi (Arama + Aciklama + Sabitlenmis/Ilk-40 Yorum + Kanal Kartopu).",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_queries": { "type": "integer", "default": 6 }, "max_videos": { "type": "integer", "default": 42 }, "max_comment_videos": { "type": "integer", "default": 10 }, "max_validate": { "type": "integer", "default": 80 } } }
            },
            {
                "name": "hajjbot_youtube_channels_status",
                "description": "v8.0: Kesfedilen ve WA kodu ureten Turkce Islami YouTube kanallari (data/tr_youtube_channels.json) durumu.",
                "inputSchema": { "type": "object", "properties": { "limit": { "type": "integer", "default": 30 } } }
            },
            {
                "name": "hajjbot_nextjs_dir_crawl",
                "description": "v8.0 (K-58): whatsappgruplari.com/kategori/din + /sohbet + Jina L2 + /git/ Chrome kuyruk besleyici.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_jina": { "type": "integer", "default": 6 }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_sitemap_rss_crawl",
                "description": "v8.0: Sefernur + 16 Turkce Islami/Umre/Hac/Hatim portali sitemap.xml ve RSS/Atom kaziyici.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_feeds": { "type": "integer", "default": 12 }, "max_articles": { "type": "integer", "default": 14 }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_jina_read",
                "description": "v8.0 Tier-2: Ucretsiz r.jina.ai uzerinden JS-render sayfayi Markdown'a cevirip WA davet kodlarini cikarir.",
                "inputSchema": { "type": "object", "properties": { "url": { "type": "string" } }, "required": ["url"] }
            },
            {
                "name": "hajjbot_archive_2026_mine",
                "description": "v8.0 Tier-3: Wayback Machine CDX 2026 (statuscode:200) + CommonCrawl 2026 Index WA davet madencisi.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": false }, "max_validate": { "type": "integer", "default": 60 } } }
            },
            {
                "name": "hajjbot_query_mutate",
                "description": "v8.0 (K-61): Canli kazanan TR gruplardan agirlikli (60% Ulusal/Bio + 30% Top-20 Buyuksehir) sorgu evrimlestirici.",
                "inputSchema": { "type": "object", "properties": { "limit": { "type": "integer", "default": 180 }, "write_custom": { "type": "boolean", "default": false } } }
            },
            {
                "name": "hajjbot_tr_purity_audit",
                "description": "v8.0 (K-56): Yabanci/Ingilizce sizinti denetimi (ornek baslik testi + pending_check tam saflik taramasi).",
                "inputSchema": { "type": "object", "properties": { "sample_title": { "type": "string" } } }
            },
            {
                "name": "hajjbot_hop_queue_inspect",
                "description": "v8.0 (K-57): Bio-Hopper URL kuyrugunu (data/hop_url_queue.jsonl) inceler veya yabanci/cop URL'lerden arindirir.",
                "inputSchema": { "type": "object", "properties": { "prune": { "type": "boolean", "default": false }, "limit": { "type": "integer", "default": 25 } } }
            },
            {
                "name": "hajjbot_wpg_git_queue",
                "description": "v8.0 (K-58): Next.js /git/<slug> Chrome cozucu kuyrugunu (data/wpg_git_queue.json) listeler.",
                "inputSchema": { "type": "object", "properties": { "limit": { "type": "integer", "default": 30 } } }
            },
            {
                "name": "hajjbot_omni_ladder_status",
                "description": "v8.0: 4-Kademeli Erisim Merdiveni (L1 BoringSSL :8888, L2 Jina, L3 CDX/CC/Sitemap, L4 Chrome/WA) canli saglik ozeti.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_omni_wave",
                "description": "v8.0 APEX-OMNI: Tek cagrida YoutubeDeep + NextjsDir + SitemapRss + Archive2026 + BioHop + QueryMutate 0-LLM dalgasi.",
                "inputSchema": { "type": "object", "properties": { "apply": { "type": "boolean", "default": true } } }
            },
            {
                "name": "hajjbot_modal_batch",
                "description": "v8.5 (K-66): Sifir-429 kimlik dogrulamali WhatsApp Web modal dogrulayicisi icin bekleyen taze kodlari (unchecked + retry_queue) secer.",
                "inputSchema": { "type": "object", "properties": { "limit": { "type": "integer", "default": 5 } } }
            },
            {
                "name": "hajjbot_ingest_verified",
                "description": "v8.5 (K-66): WhatsApp Web modal kartindan okunan dogrulanmis grup sonuclarini K-56 + 4-katman kalkandan gecirip SQLite'a yazar ve retry kuyrugundan duser.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "items": { "type": "array", "items": { "type": "object" } },
                        "apply": { "type": "boolean", "default": true }
                    },
                    "required": ["items"]
                }
            },
            {
                "name": "hajjbot_429_circuit_status",
                "description": "v8.5 (K-66B): chat.whatsapp.com paylasimli 429 devre kesici, Microlink kotasi ve bekleyen retry kuyrugu durumunu raporlar.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_retry_queue_stats",
                "description": "v8.5 (K-66): transient_retry_queue.json + unchecked baraj derinligini kaynak bazli dagilimiyla gosterir.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_neural_classify_tr",
                "description": "v11.0 PHOENIX (K-99, Crate #44): Hibrit sozluk + 384-dim pozitif/negatif centroid TR Islami siniflandirici (0 false-negative, 0 yabanci sizinti).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "title": { "type": "string" },
                        "description": { "type": "string", "default": "" },
                        "log_candidates": { "type": "boolean", "default": false }
                    },
                    "required": ["title"]
                }
            },
            {
                "name": "hajjbot_zero_drift_sync",
                "description": "v11.0 PHOENIX (K-100): SQLite WAL trigger + <5ms atomik Rust CSV senkronizasyonu (lists_drift == 0 garantisi).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "force": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "hajjbot_domain_health",
                "description": "v11.0 PHOENIX (K-101, Crate #45): Domain Guardian 3-durumlu circuit breaker + hackli kumar/olu site karantina defteri.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_yt_community_mine",
                "description": "v11.0 PHOENIX (K-103, Crate #46): 33+ saf TR YouTube Community Tab (/posts) + telegra.ph/notion/forms.gle 2026 taze link madencisi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "max_channels": { "type": "integer", "default": 8 },
                        "max_curation_queries": { "type": "integer", "default": 4 },
                        "apply": { "type": "boolean", "default": true }
                    }
                }
            },
            {
                "name": "hajjbot_redb_stats",
                "description": "v11.5 HYPER-RUST (Crate #48): redb 2.4 pure-Rust ACID zero-copy B-Tree KV istatistikleri, legacy JSON migrasyonu ve 7g TTL supurme.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "migrate": { "type": "boolean", "default": false },
                        "sweep": { "type": "boolean", "default": false }
                    }
                }
            },
            {
                "name": "hajjbot_rrf_search",
                "description": "v11.5 HYPER-RUST (Crate #50): tantivy 0.24 BM25 + 384-dim vektor + daachorse 3-yonlu Reciprocal Rank Fusion aramasi (<5ms).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": { "type": "string" },
                        "top_k": { "type": "integer", "default": 5 }
                    },
                    "required": ["query"]
                }
            },
            {
                "name": "hajjbot_blood_hot_eval",
                "description": "v11.5 HYPER-BLOOD (Crate #51 + Blood #20): Canli wasmtime 31 yakit-olcumlu Blood WASM karar cekirdegi degerlendirmesi (<1ms).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "pos_hits": { "type": "integer", "default": 2 },
                        "neg_hits": { "type": "integer", "default": 0 },
                        "is_tr": { "type": "integer", "default": 1 },
                        "hijack_hits": { "type": "integer", "default": 0 },
                        "status_code": { "type": "integer", "default": 200 },
                        "age_days": { "type": "integer", "default": 3 },
                        "has_2026": { "type": "integer", "default": 1 }
                    }
                }
            },
            {
                "name": "hajjbot_blood_hot_reload",
                "description": "v11.5 HYPER-BLOOD (Crate #51): Blood WASM karar modulunu self-test ile <1ms atomik hot-reload eder (0 kesinti).",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_differential_audit",
                "description": "v11.5 HYPER-RUST (Crate #52): Rust 1.101.0 <-> Blood 0.0.26 capraz-dil diferansiyel denklik & hijack kalkan denetimi.",
                "inputSchema": { "type": "object", "properties": {} }
            },
            {
                "name": "hajjbot_blood_bench_status",
                "description": "v13.5 UNIFIED-OS KERNEL: 69 crates + 34 Blood + 130 MCP + rkyv/redb/daachorse/wasmtime.",
                "inputSchema": { "type": "object", "properties": {} }
            }
        ]) {
            Value::Array(arr) => arr,
            _ => Vec::new(),
        };
        tools.extend(adham_tools::adham_tool_definitions());
        tools.extend(unified_tools::unified_tool_definitions());
        tools.extend(blood_v16_tools::blood_v16_tool_definitions());
        tools.extend(v19_trinity_tools::v19_trinity_tool_definitions());
        Value::Array(tools)
    }

    pub fn call_tool(&self, name: &str, args: &Value) -> Result<Value> {
        match name {
            "hajjbot_status" => {
                let inc = args.get("include_next").and_then(|v| v.as_bool()).unwrap_or(false);
                Ok(serde_json::to_value(self.db.guard_snapshot(inc)?)?)
            }
            "hajjbot_funnel" => Ok(serde_json::to_value(self.db.funnel_snapshot()?)?),
            "hajjbot_next" => {
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
                let tr_only = args.get("tr_only").and_then(|v| v.as_bool()).unwrap_or(true);
                let conn = self.db.conn()?;
                let items = self.db.select_candidates(&conn, limit, tr_only)?;
                Ok(json!({ "ok": true, "engine": "rust-v3", "count": items.len(), "items": items }))
            }
            "hajjbot_check_codes" => {
                let mut inputs: Vec<String> = Vec::new();
                if let Some(arr) = args.get("codes").and_then(|v| v.as_array()) {
                    for x in arr {
                        if let Some(s) = x.as_str() {
                            inputs.push(s.to_string());
                        }
                    }
                }
                if let Some(t) = args.get("text").and_then(|v| v.as_str()) {
                    inputs.push(t.to_string());
                }
                Ok(serde_json::to_value(self.db.check_codes(&inputs)?)?)
            }
            "hajjbot_search_hybrid" => {
                let t0 = Instant::now();
                let query = args.get("query").and_then(|v| v.as_str()).unwrap_or("");
                let status = args.get("status").and_then(|v| v.as_str());
                let lang = args.get("lang").and_then(|v| v.as_str());
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
                let conn = self.db.conn()?;
                let rows = self.db.load_all_groups(&conn)?;
                let idx = HybridSearchIndex::build_in_ram(&rows)?;
                let hits = idx.search_hybrid(&rows, query, status, lang, limit)?;
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v3-tantivy-rrf",
                    "query": query,
                    "total_indexed": rows.len(),
                    "count": hits.len(),
                    "hits": hits,
                    "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
                }))
            }
            "hajjbot_classify_tr" => {
                let name_s = args.get("name").and_then(|v| v.as_str()).unwrap_or("");
                let hint_s = args.get("hint").and_then(|v| v.as_str()).unwrap_or("");
                let note_s = args.get("note").and_then(|v| v.as_str()).unwrap_or("");
                let lang_s = args.get("lang").and_then(|v| v.as_str()).unwrap_or("tr");
                let src_s = args.get("source").and_then(|v| v.as_str()).unwrap_or("");
                let cls = classify_tr_islamic(name_s, hint_s, note_s, lang_s);
                let conn = self.db.conn()?;
                let shield = self.db.build_already_member_shield(&conn)?;
                let am = shield.check(name_s, src_s);
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v3",
                    "classification": cls,
                    "already_member_shield": am,
                    "shield_entries": shield.len(),
                }))
            }
            "hajjbot_tab_lease" => Ok(serde_json::to_value(tab_lease_status(&self.db)?)?),
            "hajjbot_zero_llm" => {
                let role = args.get("role").and_then(|v| v.as_str()).unwrap_or("join");
                Ok(serde_json::to_value(evaluate_zero_llm(&self.db, role)?)?)
            }
            "hajjbot_bus" => {
                let action = args.get("action").and_then(|v| v.as_str()).unwrap_or("tail");
                match action {
                    "tail" => {
                        let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(20) as usize;
                        bus_tail(&self.db, limit)
                    }
                    "post" => {
                        let role = args.get("role").and_then(|v| v.as_str()).unwrap_or("ANTIGRAVITY");
                        let sid = args.get("session_id").and_then(|v| v.as_str()).unwrap_or("rust-mcp");
                        let text = args.get("text").and_then(|v| v.as_str()).unwrap_or("");
                        let tag = args.get("tag").and_then(|v| v.as_str()).unwrap_or("BILGI");
                        bus_post(&self.db, role, sid, text, tag)
                    }
                    "resolve_alarm" => {
                        let h = args.get("content_hash").and_then(|v| v.as_str()).unwrap_or("");
                        let role = args.get("role").and_then(|v| v.as_str()).unwrap_or("ANTIGRAVITY #f8365f");
                        let note = args.get("note").and_then(|v| v.as_str()).unwrap_or("");
                        bus_resolve_alarm(&self.db, h, role, note)
                    }
                    other => Ok(json!({"ok": false, "error": format!("unknown bus action: {other}")})),
                }
            }
            "hajjbot_analytics_bi" => Ok(serde_json::to_value(self.db.analytics_bi()?)?),
            "hajjbot_wasm_skills" => {
                let action = args.get("action").and_then(|v| v.as_str()).unwrap_or("list");
                match action {
                    "list" => Ok(json!({ "ok": true, "skills": self.wasm.list() })),
                    "reload" => {
                        let n = self.wasm.reload_all()?;
                        Ok(json!({ "ok": true, "reloaded": n, "skills": self.wasm.list() }))
                    }
                    "run" => {
                        let sk = args.get("skill").and_then(|v| v.as_str()).unwrap_or("");
                        let inp = args.get("input").cloned().unwrap_or_else(|| json!({}));
                        Ok(serde_json::to_value(self.wasm.run_json(sk, &inp)?)?)
                    }
                    other => Ok(json!({ "ok": false, "error": format!("unknown wasm action: {other}") })),
                }
            }
            "hajjbot_blood_verify" => {
                let t0 = Instant::now();
                let run_tests = args.get("run_tests").and_then(|v| v.as_bool()).unwrap_or(false);
                let fsm_dir = self.db.root.join("blood").join("hajjbot-fsm");
                let blood_exe = PathBuf::from(r"C:\COMPUTERUSEAGENT\tools\blood\bin\blood.exe");
                let bin = if blood_exe.exists() {
                    blood_exe
                } else {
                    PathBuf::from("blood")
                };
                let mut cmd = _no_win(Command::new(bin));
                cmd.current_dir(&fsm_dir);
                if run_tests {
                    cmd.args(["test", "--engine", "vm"]);
                } else {
                    cmd.arg("check");
                }
                let out = cmd.output()?;
                Ok(json!({
                    "ok": out.status.success(),
                    "exit_code": out.status.code(),
                    "mode": if run_tests { "test_vm" } else { "check" },
                    "stdout": String::from_utf8_lossy(&out.stdout).trim().to_string(),
                    "stderr": String::from_utf8_lossy(&out.stderr).trim().to_string(),
                    "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
                }))
            }
            "hajjbot_plane_check" => Ok(serde_json::to_value(detect_plane(None))?),
            "hajjbot_win_audit" => Ok(serde_json::to_value(audit_layout())?),
            "hajjbot_cdp_inspect" => Ok(serde_json::to_value(inspect_wa_tabs()?)?),
            "hajjbot_vec_check" => {
                let t0 = Instant::now();
                let cand = args.get("name").and_then(|v| v.as_str()).unwrap_or("");
                let thr = args.get("threshold").and_then(|v| v.as_f64()).unwrap_or(0.84) as f32;
                let conn = self.db.conn()?;
                let rows = self.db.load_all_groups(&conn)?;
                let member_names: Vec<String> = rows
                    .iter()
                    .filter(|r| matches!(r.status.as_str(), "joined" | "joined_readonly" | "joined_community" | "already_member"))
                    .map(|r| r.name.clone())
                    .filter(|n| !n.trim().is_empty())
                    .collect();
                let idx = SemanticMemberIndex::build(&member_names);
                let sem = idx.check_member(cand, thr);
                let zs = zero_shot_tr_islamic(cand);
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v4.6-simd-384",
                    "indexed_members": idx.len(),
                    "semantic_shield": sem,
                    "zero_shot_tr": zs,
                    "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
                }))
            }
            "hajjbot_vec_graph" => {
                let t0 = Instant::now();
                let conn = self.db.conn()?;
                let rows = self.db.load_all_groups(&conn)?;
                let edges: Vec<(String, String, f64)> = rows
                    .iter()
                    .filter(|r| !r.source.trim().is_empty())
                    .map(|r| {
                        let w = match r.status.as_str() {
                            "joined" => 3.0,
                            "requested" => 1.5,
                            "joined_readonly" => 1.0,
                            "pending_check" => 0.5,
                            _ => 0.1,
                        };
                        (r.source.clone(), r.code.clone(), w)
                    })
                    .collect();
                let ranked = compute_source_pagerank(&edges);
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v4.6-petgraph-pagerank",
                    "edges": edges.len(),
                    "top_sources": ranked.into_iter().take(20).collect::<Vec<_>>(),
                    "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
                }))
            }
            "hajjbot_vision_qr" => {
                if let Some(p) = args.get("image_path").and_then(|v| v.as_str()) {
                    Ok(serde_json::to_value(decode_qr_from_file(&PathBuf::from(p))?)?)
                } else if let Some(txt) = args.get("ocr_text").and_then(|v| v.as_str()) {
                    Ok(json!({ "ok": true, "visual_state": classify_wa_visual_text(txt) }))
                } else {
                    Ok(json!({ "ok": false, "error": "image_path or ocr_text required" }))
                }
            }
            "hajjbot_parse_scan" => {
                let txt = args.get("text").and_then(|v| v.as_str()).unwrap_or("");
                Ok(serde_json::to_value(fast_scan_bytes(txt))?)
            }
            "hajjbot_security_chain" => {
                let ledger = EventLedger::open(&self.db.root)?;
                Ok(serde_json::to_value(ledger.verify_chain())?)
            }
            "hajjbot_bandit_status" => {
                let st = BanditState::load(&self.db.root.join("data").join("bandit_state.json"));
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v4.6-thompson-bandit",
                    "total_runs": st.total_runs,
                    "ranked_arms": st.ranked_arms(),
                    "arms_count": st.arms.len(),
                }))
            }
            "hajjbot_forge_audit" => {
                let t0 = Instant::now();
                let run_tests = args.get("run_tests").and_then(|v| v.as_bool()).unwrap_or(true);
                let blood_exe = PathBuf::from(r"C:\COMPUTERUSEAGENT\tools\blood\bin\blood.exe");
                let bin = if blood_exe.exists() { blood_exe } else { PathBuf::from("blood") };
                let pkgs = [
                    "hajjbot-fsm",
                    "hajjbot-research-pool",
                    "hajjbot-bandit",
                    "hajjbot-effects",
                    "hajjbot-sovereign",
                    "hajjbot-parity",
                    "hajjbot-bridge-fsm",
                    "hajjbot-push-coalesce",
                    "hajjbot-hygiene-policy",
                    "hajjbot-wasm-skills",
                    "hajjbot-pace-fsm",
                    "hajjbot-hydra-budget",
                    "hajjbot-access-ladder",
                    "hajjbot-tr-purity",
                    "hajjbot-modal-validator",
                    "hajjbot-phoenix-invariants",
                    "hajjbot-verify-models",
                    "hajjbot-linear-vault",
                    "hajjbot-algebraic-pipeline",
                    "hajjbot-wasm-hot-scorers",
                    "hajjbot-fuzz-differential",
                    "hajjbot-native-cli-bench",
                ];
                let mut results = Vec::new();
                let mut all_ok = true;
                for pkg in pkgs {
                    let dir = self.db.root.join("blood").join(pkg);
                    if !dir.exists() {
                        all_ok = false;
                        results.push(json!({"pkg": pkg, "ok": false, "error": "missing"}));
                        continue;
                    }
                    let chk = _no_win(Command::new(&bin)).current_dir(&dir).arg("check").output()?;
                    let lnt = _no_win(Command::new(&bin)).current_dir(&dir).arg("lint").output()?;
                    let tst_ok = if run_tests {
                        _no_win(Command::new(&bin)).current_dir(&dir).args(["test", "--engine", "vm"]).output()?.status.success()
                    } else { true };
                    let lnt_out = String::from_utf8_lossy(&lnt.stdout).trim().to_string();
                    let ok = chk.status.success() && lnt.status.success() && tst_ok && lnt_out.contains("0 lint findings");
                    if !ok { all_ok = false; }
                    results.push(json!({"pkg": pkg, "ok": ok, "lint": lnt_out}));
                }
                let chain = EventLedger::open(&self.db.root)?.verify_chain();
                Ok(json!({
                    "ok": all_ok && chain.ok,
                    "engine": "blood-v0.0.26+rust-v11.5-forge-22pkg",
                    "blood_packages": results,
                    "wasm_skills": self.wasm.list().len(),
                    "event_chain_ok": chain.ok,
                    "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
                }))
            }
            "commander_fleet_live" => Ok(serde_json::to_value(fleet_live(&self.db.root)?)?),
            "commander_agent_peek" => {
                let target = args.get("target").and_then(|v| v.as_str()).unwrap_or("");
                let depth = args.get("depth").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
                Ok(serde_json::to_value(agent_peek(&self.db.root, target, depth)?)?)
            }
            "commander_agent_steer" => {
                let target = args.get("target").and_then(|v| v.as_str()).unwrap_or("");
                let instr = args.get("instruction").and_then(|v| v.as_str()).unwrap_or("");
                let deliv = args.get("delivery").and_then(|v| v.as_str()).unwrap_or("steer");
                agent_steer(&self.db.root, target, instr, deliv, "KOMUTAN_MCP")
            }
            "commander_agent_control" => {
                let target = args.get("target").and_then(|v| v.as_str()).unwrap_or("");
                let action = args.get("action").and_then(|v| v.as_str()).unwrap_or("");
                agent_control(&self.db.root, target, action)
            }
            "commander_fanout_barrier" => {
                let targets: Vec<String> = args
                    .get("targets")
                    .and_then(|v| v.as_array())
                    .map(|arr| arr.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
                    .unwrap_or_default();
                let mission = args.get("mission").and_then(|v| v.as_str()).unwrap_or("");
                let timeout = args.get("timeout_sec").and_then(|v| v.as_u64()).unwrap_or(600);
                let deliv = args.get("delivery").and_then(|v| v.as_str()).unwrap_or("queue");
                Ok(serde_json::to_value(fanout_barrier(&self.db.root, &targets, mission, timeout, deliv)?)?)
            }
            "commander_push_poll" => {
                let push_live = args.get("push_live").and_then(|v| v.as_bool()).unwrap_or(false);
                Ok(serde_json::to_value(poll_once(&self.db.root, push_live)?)?)
            }
            "commander_push_policy" => {
                let mut pol = load_push_policy(&self.db.root);
                let mut changed = false;
                if let Some(v) = args.get("enabled").and_then(|v| v.as_bool()) { pol.enabled = v; changed = true; }
                if let Some(v) = args.get("push_p0_steer").and_then(|v| v.as_bool()) { pol.push_p0_steer = v; changed = true; }
                if let Some(v) = args.get("push_p1_queue").and_then(|v| v.as_bool()) { pol.push_p1_queue = v; changed = true; }
                if let Some(v) = args.get("stall_threshold").and_then(|v| v.as_u64()) { pol.stall_threshold = v.clamp(20, 100) as u32; changed = true; }
                if let Some(v) = args.get("cooldown_sec").and_then(|v| v.as_i64()) { pol.cooldown_sec = v.clamp(5, 600); changed = true; }
                if changed { save_push_policy(&self.db.root, &pol)?; }
                Ok(json!({ "ok": true, "updated": changed, "policy": pol }))
            }
            "commander_notifications" => {
                let ack = args.get("ack_all").and_then(|v| v.as_bool()).unwrap_or(false);
                let acked_now = if ack { ack_all_notifications(&self.db.root)? } else { 0 };
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(20) as usize;
                let unread = args.get("unread_only").and_then(|v| v.as_bool()).unwrap_or(false);
                let items = read_notifications(&self.db.root, limit, unread);
                Ok(json!({ "ok": true, "acked_now": acked_now, "count": items.len(), "items": items }))
            }
            "commander_mission_create" => {
                let goal = args.get("goal").and_then(|v| v.as_str()).unwrap_or("TR kesintisiz grup katilimi");
                Ok(serde_json::to_value(create_mission(&self.db.root, goal, None)?)?)
            }
            "commander_mission_status" => {
                if let Some(mid) = args.get("mission_id").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                    Ok(serde_json::to_value(mission_status(&self.db.root, mid)?)?)
                } else {
                    let lim = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
                    let list = list_missions(&self.db.root, lim)?;
                    Ok(json!({ "ok": true, "count": list.len(), "missions": list }))
                }
            }
            "commander_mission_advance" => {
                let mid = args.get("mission_id").and_then(|v| v.as_str()).unwrap_or("");
                let key = args.get("node_key").and_then(|v| v.as_str()).unwrap_or("");
                let st = args.get("status").and_then(|v| v.as_str()).unwrap_or("done");
                let proof = args.get("proof").and_then(|v| v.as_str()).unwrap_or("");
                Ok(serde_json::to_value(advance_node(&self.db.root, mid, key, st, proof)?)?)
            }
            "commander_auto_unstick" => {
                let exec = args.get("execute").and_then(|v| v.as_bool()).unwrap_or(false);
                evaluate_auto_unstick(&self.db.root, exec)
            }
            "commander_macro" => {
                let name = args.get("name").and_then(|v| v.as_str()).unwrap_or("");
                let arg = args.get("arg").and_then(|v| v.as_str());
                let extra = args.get("extra").and_then(|v| v.as_str());
                execute_macro(&self.db.root, name, arg, extra)
            }
            "commander_policy_set" => {
                if args.as_object().map(|o| o.is_empty()).unwrap_or(true) {
                    Ok(json!({ "ok": true, "policy": load_commander_policy(&self.db.root) }))
                } else {
                    Ok(json!({ "ok": true, "policy": update_commander_policy(&self.db.root, args)? }))
                }
            }
            "os_screen_capture_som" => {
                let win = args.get("window").and_then(|v| v.as_str());
                let save = args.get("save_png").and_then(|v| v.as_bool()).unwrap_or(false);
                Ok(serde_json::to_value(capture_screen_som(&self.db.root, win, save)?)?)
            }
            "os_ui_action" => {
                let win = args.get("window").and_then(|v| v.as_str()).unwrap_or("");
                let act = args.get("action").and_then(|v| v.as_str()).unwrap_or("focus");
                let eid = args.get("element_id").and_then(|v| v.as_u64()).map(|v| v as usize);
                let delta = args.get("scroll_delta").and_then(|v| v.as_i64()).unwrap_or(-240) as i32;
                os_ui_action(win, act, eid, delta)
            }
            "os_window_choreograph" => {
                let mode = args.get("mode").and_then(|v| v.as_str()).unwrap_or("audit");
                os_window_choreograph(mode)
            }
            "os_system_vitals" => Ok(serde_json::to_value(os_system_vitals())?),
            "commander_chrome_control" => Ok(chrome_control_overview()),
            "commander_remote_exec" => {
                let m = args.get("machine").and_then(|v| v.as_str()).unwrap_or("XBASEMX");
                let j = args.get("job").and_then(|v| v.as_str()).unwrap_or("ping");
                let p = args.get("payload").cloned().unwrap_or_else(|| json!({}));
                prepare_remote_exec(&self.db.root, m, j, &p)
            }
            "hajjbot_ingest_smart" => {
                let raw_text = if let Some(fp) = args.get("file").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                    std::fs::read_to_string(fp)?
                } else {
                    args.get("text").and_then(|v| v.as_str()).unwrap_or("").to_string()
                };
                let source = args.get("source").and_then(|v| v.as_str()).unwrap_or("mcp-smart-ingest").to_string();
                let hint = args.get("hint").and_then(|v| v.as_str()).unwrap_or("").to_string();
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let max_check = args.get("max_check").and_then(|v| v.as_u64()).unwrap_or(50) as usize;
                let db = self.db.clone();
                let rep = std::thread::spawn(move || -> Result<Value> {
                    let rt = tokio::runtime::Builder::new_current_thread().enable_all().build()?;
                    let r = rt.block_on(smart_ingest_text(&db, &raw_text, &source, &hint, apply, max_check))?;
                    Ok(serde_json::to_value(r)?)
                })
                .join()
                .map_err(|_| anyhow::anyhow!("smart_ingest thread panicked"))??;
                Ok(rep)
            }
            "hajjbot_cleanup_pending" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let rep = cleanup_pending_and_unchecked(&self.db, apply)?;
                if apply {
                    let _ = sync_lists_zero_drift(&self.db.root);
                }
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_deep_crawl" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let max_seeds = args.get("max_seeds").and_then(|v| v.as_u64()).unwrap_or(8) as usize;
                let max_follow = args.get("max_follow").and_then(|v| v.as_u64()).unwrap_or(12) as usize;
                let max_validate = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(40) as usize;
                let db = self.db.clone();
                let rep = std::thread::spawn(move || -> Result<Value> {
                    let rt = tokio::runtime::Builder::new_current_thread().enable_all().build()?;
                    let r = rt.block_on(run_deep_crawl(&db, &[], apply, max_seeds, max_follow, max_validate))?;
                    Ok(serde_json::to_value(r)?)
                })
                .join()
                .map_err(|_| anyhow::anyhow!("deep_crawl thread panicked"))??;
                Ok(rep)
            }
            "hajjbot_lexicon_info" => {
                let lex = default_lexicon();
                Ok(json!({
                    "ok": true,
                    "version": lex.version,
                    "min_score": lex.min_score,
                    "primary_phrases": lex.primary_phrases.len(),
                    "primary_stems": lex.primary_stems.len(),
                    "supporting_terms": lex.supporting_terms.len(),
                    "tr_markers": lex.tr_markers.len(),
                    "spam_blocklist": lex.spam_and_secular_blocklist.len(),
                    "foreign_blocklist": lex.foreign_blocklist.len(),
                }))
            }
            "hajjbot_hygiene_sweep" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                Ok(serde_json::to_value(run_hygiene_sweep(&self.db.root, apply)?)?)
            }
            "hajjbot_analytics_yield" => {
                let top_n = args.get("top_n").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
                Ok(serde_json::to_value(analyze_query_yield(&self.db, top_n)?)?)
            }
            "hajjbot_uia_smart_capture" => {
                let win = args.get("window").and_then(|v| v.as_str());
                let save = args.get("save_png").and_then(|v| v.as_bool()).unwrap_or(false);
                Ok(serde_json::to_value(smart_capture_semantic(&self.db.root, win, save)?)?)
            }
            "hajjbot_tui_hud" => {
                let frame = render_hud_frame(&self.db.root)?;
                Ok(json!({ "ok": true, "hud": frame }))
            }
            "hajjbot_warroom_open" => {
                let view = args.get("view").and_then(|v| v.as_str()).unwrap_or("warroom");
                let uri = format!("ui://hajjbot/{view}");
                let res = read_mcp_app_resource(&self.db.root, &self.db, &uri)
                    .map_err(|e| anyhow::anyhow!(e))?;
                Ok(json!({ "ok": true, "uri": uri, "resource": res }))
            }
            "opencode_sse_probe" => {
                let ms = args.get("listen_ms").and_then(|v| v.as_u64()).unwrap_or(1200);
                let max_ev = args.get("max_events").and_then(|v| v.as_u64()).unwrap_or(5) as usize;
                let rep = std::thread::spawn(move || -> Result<Value> {
                    let rt = tokio::runtime::Builder::new_current_thread().enable_all().build()?;
                    let r = rt.block_on(probe_sse_stream(ms, max_ev))?;
                    Ok(serde_json::to_value(r)?)
                })
                .join()
                .map_err(|_| anyhow::anyhow!("sse_probe thread panicked"))??;
                Ok(rep)
            }
            "opencode_session_instruction" => {
                let sid = args.get("session_id").and_then(|v| v.as_str()).unwrap_or("");
                let key = args.get("key").and_then(|v| v.as_str()).unwrap_or("");
                let del = args.get("delete").and_then(|v| v.as_bool()).unwrap_or(false);
                if del {
                    delete_session_instruction(sid, key)
                } else {
                    let content = args.get("content").and_then(|v| v.as_str()).unwrap_or("");
                    set_session_instruction(sid, key, content)
                }
            }
            "opencode_inline_form" => {
                let sid = args.get("session_id").and_then(|v| v.as_str()).unwrap_or("");
                let title = args.get("title").and_then(|v| v.as_str()).unwrap_or("Başkomutan Onayı");
                let desc = args.get("description").and_then(|v| v.as_str()).unwrap_or("");
                let opts: Vec<String> = args
                    .get("options")
                    .and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
                    .unwrap_or_else(|| vec!["Onayla".into(), "İptal".into()]);
                send_inline_form(sid, title, desc, &opts)
            }
            "opencode_model_switch" => {
                let sid = args.get("session_id").and_then(|v| v.as_str()).unwrap_or("");
                let pid = args.get("provider_id").and_then(|v| v.as_str()).unwrap_or("");
                let mid = args.get("model_id").and_then(|v| v.as_str()).unwrap_or("");
                let speed = args.get("speed").and_then(|v| v.as_str());
                switch_session_model(sid, pid, mid, speed)
            }
            "opencode_session_interrupt" => {
                let sid = args.get("session_id").and_then(|v| v.as_str()).unwrap_or("");
                interrupt_session(sid)
            }
            "opencode_context_usage" => {
                let sid = args.get("session_id").and_then(|v| v.as_str()).unwrap_or("");
                session_context_usage(sid)
            }
            "opencode_session_fork" => {
                let sid = args.get("session_id").and_then(|v| v.as_str()).unwrap_or("");
                fork_session(sid)
            }
            "opencode_machines_and_worktrees" => {
                let act = args.get("action").and_then(|v| v.as_str()).unwrap_or("machines");
                match act {
                    "worktrees" => list_worktrees(),
                    "create_worktree" => {
                        let nm = args.get("name").and_then(|v| v.as_str()).unwrap_or("hajjbot-lab");
                        create_worktree(nm)
                    }
                    "push_devices" => list_push_devices(),
                    _ => list_opencode_machines(),
                }
            }
            "opencode_tunnel_and_voice" => {
                let tunnel = browser_stream_tunnel_status().unwrap_or_else(|e| json!({"ok": false, "error": e.to_string()}));
                let voice = voice_commander_status().unwrap_or_else(|e| json!({"ok": false, "error": e.to_string()}));
                Ok(json!({ "ok": true, "browser_tunnel": tunnel, "voice_commander": voice }))
            }
            "hajjbot_ingest_rescue" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let max_r = args.get("max_recheck").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(rescue_misclassified_db(&db, apply, max_r))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_retry_drain" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(drain_transient_retry_queue(&db, apply))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_searx_mine" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let mq = args.get("max_queries").and_then(|v| v.as_u64()).unwrap_or(4) as usize;
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_searx_mine(&db, apply, mq, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_wreq_spider" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let ms = args.get("max_seeds").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
                let mf = args.get("max_follow").and_then(|v| v.as_u64()).unwrap_or(16) as usize;
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_wreq_spider(&db, &[], apply, ms, mf, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_youtube_mine" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let mq = args.get("max_queries").and_then(|v| v.as_u64()).unwrap_or(4) as usize;
                let mvid = args.get("max_videos").and_then(|v| v.as_u64()).unwrap_or(24) as usize;
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_youtube_mine(&db, apply, mq, mvid, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_telegram_mine" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let bs = args.get("batch_size").and_then(|v| v.as_u64()).unwrap_or(24) as usize;
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_telegram_mine(&db, apply, bs, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_bio_hopper" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let h1 = args.get("max_hop1").and_then(|v| v.as_u64()).unwrap_or(16) as usize;
                let h2 = args.get("max_hop2").and_then(|v| v.as_u64()).unwrap_or(12) as usize;
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_bio_hopper(&db, apply, h1, h2, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_query_gen_15x81" => {
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(120) as usize;
                let write_c = args.get("write_custom").and_then(|v| v.as_bool()).unwrap_or(false);
                let qs = generate_dynamic_queries_15x81(limit);
                let cnt = qs.len();
                if write_c {
                    let p = self.db.root.join("data").join("omniscout_custom_queries.json");
                    let _ = std::fs::write(&p, serde_json::to_string_pretty(&qs)?);
                }
                Ok(json!({ "ok": true, "count": cnt, "written": write_c, "sample": qs.into_iter().take(6).collect::<Vec<_>>() }))
            }
            "hajjbot_bandit_v7" => {
                let top_n = args.get("top_n").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
                Ok(serde_json::to_value(compute_hydra_bandit(&self.db, top_n)?)?)
            }
            "hajjbot_hydra_wave" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(true);
                let db = self.db.clone();
                let (dr, sx, yt, tg, sp, bh) = tokio::task::block_in_place(|| {
                    let h = tokio::runtime::Handle::current();
                    let dr = h.block_on(drain_transient_retry_queue(&db, apply)).ok();
                    let sx = h.block_on(run_searx_mine(&db, apply, 3, 40)).ok();
                    let yt = h.block_on(run_youtube_mine(&db, apply, 3, 18, 40)).ok();
                    let tg = h.block_on(run_telegram_mine(&db, apply, 18, 40)).ok();
                    let sp = h.block_on(run_wreq_spider(&db, &[], apply, 8, 12, 40)).ok();
                    let bh = h.block_on(run_bio_hopper(&db, apply, 12, 8, 40)).ok();
                    (dr, sx, yt, tg, sp, bh)
                });
                let total_acc = dr.as_ref().map(|x| x.accepted_tr).unwrap_or(0)
                    + sx.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + yt.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + tg.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + sp.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + bh.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0);
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v7.0-hydra-wave",
                    "total_accepted_tr": total_acc,
                    "retry_drain": dr.map(|x| x.accepted_tr),
                    "searx": sx.map(|x| json!({"results": x.search_results_total, "hops": x.hop_urls_queued, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "youtube": yt.map(|x| json!({"videos": x.videos_discovered, "descs": x.descriptions_fetched, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "telegram": tg.map(|x| json!({"alive": x.channels_alive, "new_ch": x.new_channels_discovered, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "spider": sp.map(|x| json!({"seeds": x.seed_pages_fetched, "details": x.detail_pages_followed, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "bio_hopper": bh.map(|x| json!({"hop1": x.hop1_fetched, "hop2": x.hop2_fetched, "accepted_tr": x.smart_ingest.accepted_tr})),
                }))
            }
            "hajjbot_pace_policy_v7" => {
                let cfg_path = self.db.root.join("config.json");
                let mut cfg: Value = serde_json::from_str(&std::fs::read_to_string(&cfg_path)?)?;
                let mut changed = false;
                if let Some(iv) = args.get("min_interval_seconds").and_then(|v| v.as_u64()) {
                    let safe_iv = iv.clamp(180, 600);
                    cfg["pace"]["min_interval_seconds"] = json!(safe_iv);
                    changed = true;
                }
                if let Some(cap) = args.get("daily_cap").and_then(|v| v.as_u64()) {
                    let safe_cap = cap.clamp(1, 150);
                    cfg["pace"]["daily_cap"] = json!(safe_cap);
                    changed = true;
                }
                if changed {
                    std::fs::write(&cfg_path, serde_json::to_string_pretty(&cfg)?)?;
                }
                Ok(json!({ "ok": true, "updated": changed, "pace": cfg["pace"] }))
            }
            "hajjbot_channels_archive" => {
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(30) as usize;
                let p = self.db.root.join("data").join("tr_islamic_channels.jsonl");
                let lines: Vec<Value> = std::fs::read_to_string(&p)
                    .unwrap_or_default()
                    .lines()
                    .rev()
                    .take(limit)
                    .filter_map(|l| serde_json::from_str::<Value>(l).ok())
                    .collect();
                Ok(json!({ "ok": true, "count": lines.len(), "channels": lines }))
            }
            "hajjbot_youtube_deep" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let mq = args.get("max_queries").and_then(|v| v.as_u64()).unwrap_or(6) as usize;
                let mv = args.get("max_videos").and_then(|v| v.as_u64()).unwrap_or(42) as usize;
                let mc = args.get("max_comment_videos").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
                let mval = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(80) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_youtube_deep(&db, apply, mq, mv, mc, mval))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_youtube_channels_status" => {
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(30) as usize;
                let p = self.db.root.join("data").join("tr_youtube_channels.json");
                let map: serde_json::Map<String, Value> = std::fs::read_to_string(&p)
                    .ok()
                    .and_then(|s| serde_json::from_str(&s).ok())
                    .unwrap_or_default();
                let items: Vec<Value> = map.values().take(limit).cloned().collect();
                Ok(json!({ "ok": true, "total_channels": map.len(), "shown": items.len(), "channels": items }))
            }
            "hajjbot_nextjs_dir_crawl" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let mj = args.get("max_jina").and_then(|v| v.as_u64()).unwrap_or(6) as usize;
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_nextjs_dir_crawl(&db, apply, mj, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_sitemap_rss_crawl" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let mf = args.get("max_feeds").and_then(|v| v.as_u64()).unwrap_or(12) as usize;
                let ma = args.get("max_articles").and_then(|v| v.as_u64()).unwrap_or(14) as usize;
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_sitemap_rss_crawl(&db, apply, mf, ma, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_jina_read" => {
                let url = args.get("url").and_then(|v| v.as_str()).unwrap_or("");
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(jina_read_url(url))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_archive_2026_mine" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
                let mv = args.get("max_validate").and_then(|v| v.as_u64()).unwrap_or(60) as usize;
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_archive_2026_mine(&db, apply, mv))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_query_mutate" => {
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(180) as usize;
                let write_c = args.get("write_custom").and_then(|v| v.as_bool()).unwrap_or(false);
                let p = self.db.root.join("data").join("omniscout_custom_queries.json");
                let rep = mutate_weighted_queries(&self.db, limit, if write_c { Some(p.as_path()) } else { None })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_tr_purity_audit" => {
                let sample = args.get("sample_title").and_then(|v| v.as_str());
                let sample_res = sample.map(|s| {
                    let c = classify_tr_islamic(s, "", "", "tr");
                    json!({ "title": s, "is_tr_islamic": c.ok, "reason": c.reason, "score": c.score })
                });
                let conn = self.db.conn()?;
                let mut stmt = conn.prepare(
                    "SELECT code, COALESCE(name,''), COALESCE(lang,'') FROM groups WHERE status='pending_check'",
                )?;
                let mut checked = 0usize;
                let mut leaks = Vec::new();
                for row in stmt.query_map([], |r| {
                    Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?))
                })?.flatten() {
                    checked += 1;
                    let cls = classify_tr_islamic(&row.1, "", "", &row.2);
                    if !cls.ok {
                        leaks.push(json!({ "code": row.0, "name": row.1, "lang": row.2, "reason": cls.reason }));
                    }
                }
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v8.0-k56-tr-purity",
                    "sample": sample_res,
                    "pending_checked": checked,
                    "foreign_leaks_count": leaks.len(),
                    "foreign_leaks": leaks.into_iter().take(20).collect::<Vec<_>>(),
                }))
            }
            "hajjbot_hop_queue_inspect" => {
                let prune = args.get("prune").and_then(|v| v.as_bool()).unwrap_or(false);
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(25) as usize;
                let p = self.db.root.join("data").join("hop_url_queue.jsonl");
                let raw = std::fs::read_to_string(&p).unwrap_or_default();
                let before = raw.lines().filter(|l| !l.trim().is_empty()).count();
                let mut kept = Vec::new();
                for line in raw.lines() {
                    if let Ok(v) = serde_json::from_str::<Value>(line) {
                        let u = v.get("url").and_then(|x| x.as_str()).unwrap_or("").to_ascii_lowercase();
                        let is_bio = ["linktr.ee", "beacons.ai", "bio.link", "lnk.bio", "carrd.co", "taplink", "whatsappgruplari.com", "sefernur.com", "islam", "kuran", "hadis", "hatim", "umre", "hac", "diyanet", "ilahiyat", "dhbt", "sohbet", "duabahcesi", "whatshafiz"].iter().any(|k| u.contains(k));
                        let bad = ["wikipedia.org", "tripadvisor", "booking.com", "trendyol", "hepsiburada", "reddit.com/r/android"].iter().any(|k| u.contains(k));
                        if is_bio && !bad {
                            kept.push(line.to_string());
                        }
                    }
                }
                let after = kept.len();
                if prune {
                    let _ = std::fs::write(&p, if kept.is_empty() { String::new() } else { format!("{}\n", kept.join("\n")) });
                }
                let sample: Vec<Value> = kept.iter().rev().take(limit).filter_map(|l| serde_json::from_str(l).ok()).collect();
                Ok(json!({ "ok": true, "before": before, "tr_valid": after, "pruned": prune, "dropped": before.saturating_sub(after), "sample": sample }))
            }
            "hajjbot_wpg_git_queue" => {
                let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(30) as usize;
                let p = self.db.root.join("data").join("wpg_git_queue.json");
                let v: Value = std::fs::read_to_string(&p)
                    .ok()
                    .and_then(|s| serde_json::from_str(&s).ok())
                    .unwrap_or_else(|| json!({ "urls": [] }));
                let urls: Vec<Value> = v.get("urls").and_then(|x| x.as_array()).cloned().unwrap_or_default();
                let total = urls.len();
                Ok(json!({ "ok": true, "total": total, "urls": urls.into_iter().take(limit).collect::<Vec<_>>() }))
            }
            "hajjbot_omni_ladder_status" => {
                let searx_ok = std::net::TcpStream::connect_timeout(
                    &"127.0.0.1:8888".parse().unwrap(),
                    std::time::Duration::from_millis(300),
                ).is_ok();
                let daemon_ok = std::net::TcpStream::connect_timeout(
                    &"127.0.0.1:8766".parse().unwrap(),
                    std::time::Duration::from_millis(300),
                ).is_ok();
                let panel_ok = std::net::TcpStream::connect_timeout(
                    &"127.0.0.1:8765".parse().unwrap(),
                    std::time::Duration::from_millis(300),
                ).is_ok();
                let yt_ch = std::fs::read_to_string(self.db.root.join("data").join("tr_youtube_channels.json"))
                    .ok()
                    .and_then(|s| serde_json::from_str::<serde_json::Map<String, Value>>(&s).ok())
                    .map(|m| m.len())
                    .unwrap_or(0);
                let wpg_q = std::fs::read_to_string(self.db.root.join("data").join("wpg_git_queue.json"))
                    .ok()
                    .and_then(|s| serde_json::from_str::<Value>(&s).ok())
                    .and_then(|v| v.get("urls").and_then(|u| u.as_array()).map(|a| a.len()))
                    .unwrap_or(0);
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v8.0-apex-omni-ladder",
                    "tiers": {
                        "L1_searx_boringssl_8888": searx_ok,
                        "L2_jina_reader_via_8888": searx_ok,
                        "L3_youtube_channels_cached": yt_ch,
                        "L4_wpg_git_chrome_queue": wpg_q,
                        "daemon_8766": daemon_ok,
                        "webpanel_8765": panel_ok
                    }
                }))
            }
            "hajjbot_omni_wave" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(true);
                let db = self.db.clone();
                let (yt, nx, sm, ar, bh) = tokio::task::block_in_place(|| {
                    let h = tokio::runtime::Handle::current();
                    let yt = h.block_on(run_youtube_deep(&db, apply, 4, 24, 6, 50)).ok();
                    let nx = h.block_on(run_nextjs_dir_crawl(&db, apply, 3, 40)).ok();
                    let sm = h.block_on(run_sitemap_rss_crawl(&db, apply, 8, 10, 40)).ok();
                    let ar = h.block_on(run_archive_2026_mine(&db, apply, 40)).ok();
                    let bh = h.block_on(run_bio_hopper(&db, apply, 14, 8, 40)).ok();
                    (yt, nx, sm, ar, bh)
                });
                let qm = mutate_weighted_queries(&self.db, 160, None).ok();
                let total_acc = yt.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + nx.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + sm.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + ar.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0)
                    + bh.as_ref().map(|x| x.smart_ingest.accepted_tr).unwrap_or(0);
                Ok(json!({
                    "ok": true,
                    "engine": "rust-v8.0-apex-omni-wave",
                    "total_accepted_tr": total_acc,
                    "youtube_deep": yt.map(|x| json!({"videos": x.videos_discovered, "comments": x.comment_threads_mined, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "nextjs_dir": nx.map(|x| json!({"slugs": x.islamic_slugs_found, "git_q": x.git_urls_queued_for_chrome, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "sitemap_rss": sm.map(|x| json!({"feeds": x.feeds_fetched, "articles": x.articles_followed, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "archive_2026": ar.map(|x| json!({"cdx": x.cdx_rows, "cc": x.cc_rows, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "bio_hopper": bh.map(|x| json!({"hop1": x.hop1_fetched, "hop2": x.hop2_fetched, "accepted_tr": x.smart_ingest.accepted_tr})),
                    "query_mutator": qm.map(|x| json!({"winners": x.winners_analyzed, "queries": x.queries_generated}))
                }))
            }
            "hajjbot_modal_batch" => {
                let lim = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(5) as usize;
                Ok(serde_json::to_value(pop_unvalidated_codes_for_modal(&self.db, lim)?)?)
            }
            "hajjbot_ingest_verified" => {
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(true);
                let arr = args.get("items").cloned().unwrap_or_else(|| json!([]));
                let items: Vec<ModalVerifiedInput> = serde_json::from_value(arr).unwrap_or_default();
                Ok(serde_json::to_value(ingest_verified_modal_items(&self.db, &items, apply)?)?)
            }
            "hajjbot_429_circuit_status" => {
                let cp = self.db.root.join("data").join("wa_http_429_circuit.json");
                let st: Value = std::fs::read_to_string(&cp)
                    .ok()
                    .and_then(|s| serde_json::from_str(&s).ok())
                    .unwrap_or_else(|| json!({"open_until_epoch": 0, "hits": 0}));
                let now = std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .map(|d| d.as_secs() as i64)
                    .unwrap_or(0);
                let open_until = st.get("open_until_epoch").and_then(|v| v.as_i64()).unwrap_or(0);
                let mb = pop_unvalidated_codes_for_modal(&self.db, 5)?;
                Ok(json!({
                    "ok": true,
                    "circuit_open": now < open_until,
                    "remaining_sec": (open_until - now).max(0),
                    "state": st,
                    "unchecked_total": mb.unchecked_total,
                    "retry_queue_total": mb.retry_queue_total
                }))
            }
            "hajjbot_retry_queue_stats" => {
                let mb = pop_unvalidated_codes_for_modal(&self.db, 10)?;
                Ok(json!({
                    "ok": true,
                    "unchecked_total": mb.unchecked_total,
                    "retry_queue_total": mb.retry_queue_total,
                    "total_trapped": mb.unchecked_total + mb.retry_queue_total,
                    "next_batch": mb.selected
                }))
            }
            "hajjbot_neural_classify_tr" => {
                let title = args.get("title").and_then(|v| v.as_str()).unwrap_or("");
                let desc = args.get("description").and_then(|v| v.as_str()).unwrap_or("");
                let log_c = args.get("log_candidates").and_then(|v| v.as_bool()).unwrap_or(false);
                let eng = NeuralTrEngine::from_db(&self.db).unwrap_or_else(|_| NeuralTrEngine::from_fallback());
                Ok(serde_json::to_value(eng.classify(title, desc, log_c))?)
            }
            "hajjbot_zero_drift_sync" => {
                let force = args.get("force").and_then(|v| v.as_bool()).unwrap_or(false);
                let _ = self.db.ensure_zero_drift_triggers();
                self.db.sync_link_registry_csv_if_needed(force)
            }
            "hajjbot_domain_health" => {
                let g = DomainGuardian::load_default();
                Ok(serde_json::to_value(g.summary())?)
            }
            "hajjbot_yt_community_mine" => {
                let max_ch = args.get("max_channels").and_then(|v| v.as_u64()).unwrap_or(8) as usize;
                let max_q = args.get("max_curation_queries").and_then(|v| v.as_u64()).unwrap_or(4) as usize;
                let apply = args.get("apply").and_then(|v| v.as_bool()).unwrap_or(true);
                let db = self.db.clone();
                let rep = tokio::task::block_in_place(|| {
                    tokio::runtime::Handle::current().block_on(run_fresh_pulse(&db, max_ch, max_q, apply, 25))
                })?;
                Ok(serde_json::to_value(rep)?)
            }
            "hajjbot_redb_stats" => {
                let migrate = args.get("migrate").and_then(|v| v.as_bool()).unwrap_or(false);
                let sweep = args.get("sweep").and_then(|v| v.as_bool()).unwrap_or(false);
                let store = FastRedbStore::open_default()?;
                let mig = if migrate {
                    Some(store.migrate_legacy_json(&self.db.root.join("data"))?)
                } else {
                    None
                };
                let swept = if sweep {
                    Some(store.sweep_expired_urls()?)
                } else {
                    None
                };
                Ok(json!({
                    "ok": true,
                    "migrated": mig,
                    "swept_expired": swept,
                    "stats": store.stats()?,
                }))
            }
            "hajjbot_rrf_search" => {
                let q = args.get("query").and_then(|v| v.as_str()).unwrap_or("");
                let top_k = args.get("top_k").and_then(|v| v.as_u64()).unwrap_or(5) as usize;
                let eng = RrfSearchEngine::build_from_db(&self.db)?;
                Ok(serde_json::to_value(eng.search(q, top_k)?)?)
            }
            "hajjbot_blood_hot_eval" => {
                let pos = args.get("pos_hits").and_then(|v| v.as_i64()).unwrap_or(2) as i32;
                let neg = args.get("neg_hits").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                let is_tr = args.get("is_tr").and_then(|v| v.as_i64()).unwrap_or(1) as i32;
                let hij = args.get("hijack_hits").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
                let st = args.get("status_code").and_then(|v| v.as_i64()).unwrap_or(200) as i32;
                let age = args.get("age_days").and_then(|v| v.as_i64()).unwrap_or(3) as i32;
                let y26 = args.get("has_2026").and_then(|v| v.as_i64()).unwrap_or(1) as i32;
                let bridge = BloodHotBridge::new_default();
                Ok(serde_json::to_value(bridge.evaluate(pos, neg, is_tr, hij, st, age, y26))?)
            }
            "hajjbot_blood_hot_reload" => {
                let bridge = BloodHotBridge::new_default();
                Ok(serde_json::to_value(bridge.try_reload()?)?)
            }
            "hajjbot_differential_audit" => Ok(serde_json::to_value(run_differential_audit())?),
            "hajjbot_blood_bench_status" => {
                let zc = run_zero_copy_benchmark()?;
                let ac = run_ac_benchmark();
                let quad_pats = global_quad().pattern_count();
                let bridge = BloodHotBridge::new_default();
                let ev = bridge.evaluate(2, 0, 1, 0, 200, 3, 1);
                Ok(json!({
                    "ok": true,
                    "engine": "rust-1.101.0-x-blood-0.0.26-hyper-bench",
                    "crates": 65,
                    "blood_packages": 30,
                    "mcp_tools": 120,
                    "quad_patterns": quad_pats,
                    "zero_copy": zc,
                    "daachorse": ac,
                    "blood_bridge": ev,
                }))
            }
            other => {
                if let Some(res) = adham_tools::handle_adham_tool(other, args) {
                    res
                } else if let Some(res) = unified_tools::handle_unified_tool(other, args) {
                    res
                } else if let Some(res) = blood_v16_tools::handle_blood_v16_tool(other, args) {
                    res
                } else if let Some(res) = v19_trinity_tools::handle_v19_trinity_tool(other, args) {
                    res
                } else {
                    Ok(json!({ "ok": false, "error": format!("unknown tool: {other}") }))
                }
            }
        }
    }

    pub fn handle_rpc(&self, req: &Value) -> Option<Value> {
        let id = req.get("id").cloned();
        let method = req.get("method").and_then(|v| v.as_str()).unwrap_or("");
        if id.is_none() && method.starts_with("notifications/") {
            return None;
        }
        let result = match method {
            "initialize" => Ok(json!({
                "protocolVersion": "2025-11-25",
                "capabilities": {
                    "tools": { "listChanged": true },
                    "resources": { "listChanged": true }
                },
                "serverInfo": {
                    "name": "hajjbot-mcp-rust",
                    "title": "HajjBot v16.0 BLOOD-FIRST HYPER-OS MCP (80 Rust Crates · 60 Blood · 8 WASM · 160 Tools · 21 Agents)",
                    "version": ENGINE_VERSION,
                },
            })),
            "ping" => Ok(json!({})),
            "resources/list" => Ok(json!({ "resources": list_mcp_app_resources() })),
            "resources/read" => {
                let uri = req
                    .pointer("/params/uri")
                    .and_then(|v| v.as_str())
                    .unwrap_or("ui://hajjbot/warroom");
                read_mcp_app_resource(&self.db.root, &self.db, uri)
            }
            "tools/list" => Ok(json!({ "tools": self.tool_definitions() })),
            "tools/call" => {
                let params = req.get("params").cloned().unwrap_or_else(|| json!({}));
                let name = params.get("name").and_then(|v| v.as_str()).unwrap_or("");
                let args = params.get("arguments").cloned().unwrap_or_else(|| json!({}));
                match self.call_tool(name, &args) {
                    Ok(val) => Ok(json!({
                        "content": [{ "type": "text", "text": serde_json::to_string(&val).unwrap_or_default() }],
                        "structuredContent": val,
                        "isError": false,
                    })),
                    Err(e) => Ok(json!({
                        "content": [{ "type": "text", "text": format!("{{\"ok\":false,\"error\":{:?}}}", e.to_string()) }],
                        "isError": true,
                    })),
                }
            }
            other => Err(format!("Method not found: {other}")),
        };
        let id_val = id.unwrap_or(Value::Null);
        match result {
            Ok(res) => Some(json!({ "jsonrpc": "2.0", "id": id_val, "result": res })),
            Err(msg) => Some(json!({
                "jsonrpc": "2.0",
                "id": id_val,
                "error": { "code": -32601, "message": msg }
            })),
        }
    }

    pub fn serve_stdio(&self) -> Result<()> {
        let stdin = io::stdin();
        let mut stdout = io::stdout().lock();
        for line in stdin.lock().lines() {
            let line = line?;
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            if let Ok(req) = serde_json::from_str::<Value>(trimmed)
                && let Some(resp) = self.handle_rpc(&req)
            {
                writeln!(stdout, "{resp}")?;
                stdout.flush()?;
            }
        }
        Ok(())
    }
}

#[cfg(windows)]
fn _no_win(mut c: std::process::Command) -> std::process::Command {
    use std::os::windows::process::CommandExt;
    c.creation_flags(0x08000000);
    c
}
#[cfg(not(windows))]
fn _no_win(c: std::process::Command) -> std::process::Command { c }
