//! `hj.exe` — Sub-5ms Native Rust 1.101.0 CLI, Async Discovery, Win32/CDP, TUI & MCP Runner.

use anyhow::Result;
use clap::{Parser, Subcommand};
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
use hajjbot_discovery::{archive::run_archive_mine, bandit::BanditState, run_tr_discovery};
use hajjbot_domain_guardian::DomainGuardian;
use hajjbot_events::{EventLedger, FleetEventKind};
use hajjbot_fresh_pulse::run_fresh_pulse;
use hajjbot_hygiene::{run_hygiene_sweep, sync_lists_zero_drift};
use hajjbot_jina_archive::{jina_read_url, run_archive_2026_mine};
use hajjbot_mcp::McpServer;
use hajjbot_neural_tr::NeuralTrEngine;
use hajjbot_nextjs_dir::run_nextjs_dir_crawl;
use hajjbot_nexus::probe_fleet_mesh;
use hajjbot_opencode_sse::{
    browser_stream_tunnel_status, list_opencode_machines, list_worktrees, probe_sse_stream,
    voice_commander_status,
};
use hajjbot_parse::fast_scan_bytes;
use hajjbot_query_mutator::mutate_weighted_queries;
use hajjbot_redb_store::FastRedbStore;
use hajjbot_rrf_search::RrfSearchEngine;
use hajjbot_security::{detect_plane, require_opencode_plane};
use hajjbot_sitemap_rss::run_sitemap_rss_crawl;
use hajjbot_smart_ingest::{
    ModalVerifiedInput, cleanup_pending_and_unchecked, drain_transient_retry_queue,
    ingest_verified_modal_items, pop_unvalidated_codes_for_modal, rescue_misclassified_db,
    smart_ingest_text,
};
use hajjbot_telegram_graph::run_telegram_mine;
use hajjbot_tui_hud::render_hud_frame;
use hajjbot_types::{ENGINE_VERSION, EXIT_CODE_PLANE_VIOLATION};
use hajjbot_uia_dxgi::smart_capture_semantic;
use hajjbot_vision::{classify_wa_visual_text, decode_qr_from_file};
use hajjbot_wasm::WasmSkillHost;
use hajjbot_win::{apply_ops_split, audit_layout};
use hajjbot_worker::serve_worker;
use hajjbot_wreq_spider::run_wreq_spider;
use hajjbot_youtube_deep::run_youtube_deep;
use hajjbot_youtube_miner::run_youtube_mine;
use hajjbot_zero_copy::run_zero_copy_benchmark;
use serde_json::{Value, json};
use std::env;
use std::path::PathBuf;
use std::process;
use std::time::Instant;

#[derive(Parser)]
#[command(name = "hj", version = ENGINE_VERSION, about = "HajjBot APEX-FLEET v3.0 Native Rust Engine")]
struct Cli {
    #[arg(long, env = "HAJJBOT_ROOT", default_value = r"C:\COMPUTERUSEAGENT\whatsapp-groups")]
    root: PathBuf,

    #[arg(long, default_value_t = false)]
    compact: bool,

    #[command(subcommand)]
    cmd: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Instant guard & counters snapshot (<5ms)
    Status,
    /// Guard + next priority candidates
    Tick,
    /// Live join funnel + already_member leak rate
    Funnel,
    /// Priority-ranked TR candidates with 3-layer already_member shield
    Next {
        #[arg(long, default_value_t = 10)]
        limit: usize,
        #[arg(long, default_value_t = true)]
        tr_only: bool,
    },
    /// Sub-ms invite code pre-dedupe against SQLite
    CheckCodes {
        #[arg(required = true)]
        codes: Vec<String>,
    },
    /// Tantivy BM25 + Character Trigram Cosine RRF hybrid search
    Search {
        query: String,
        #[arg(long)]
        status: Option<String>,
        #[arg(long)]
        lang: Option<String>,
        #[arg(long, default_value_t = 15)]
        limit: usize,
    },
    /// TR Islamic/Umre/Hac classifier + 3-layer already_member shield test
    Classify {
        name: String,
        #[arg(long, default_value = "")]
        hint: String,
        #[arg(long, default_value = "tr")]
        lang: String,
        #[arg(long, default_value = "")]
        source: String,
    },
    /// 0-LLM Async Turkish directory discovery + WASM parse + concurrent HTTP/2 validation + 3-layer shield
    Discover {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 40)]
        max_validate: usize,
    },
    /// 0-LLM Wayback CDX + CommonCrawl + Reddit + GitHub deep archive miner (#22 ARSIV-RS)
    ArchiveMine {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 80)]
        max_validate: usize,
    },
    /// Multi-Armed Bandit (Discounted Thompson Sampling) source ROI rankings
    Bandit,
    /// 384-dim SIMD semantic shield check or petgraph Source->Group PageRank graph (#24 HAFIZA-VEC)
    Vec {
        #[arg(long)]
        check: Option<String>,
        #[arg(long, default_value_t = false)]
        graph: bool,
    },
    /// Pure-Rust rqrr QR-code decoder (<5ms) + dHash + 5-state WA visual classifier (#23 GOZ-OCR / #31 GORSEL-AVCI)
    Vision {
        #[arg(long)]
        qr: Option<PathBuf>,
        #[arg(long)]
        ocr_text: Option<String>,
    },
    /// Zero-copy SIMD aho-corasick invite/channel/spam scanner
    ParseScan {
        text: String,
    },
    /// Distributed Tailscale Mesh probe (BASEMASKA <-> XBASEMX <-> IPHONE173) (#19 AG-KOPRU)
    Mesh {
        #[arg(long, default_value_t = true)]
        persist: bool,
    },
    /// SHA-256 hash-chained event ledger audit & event emission (#16 KALKAN)
    Security {
        #[arg(long, default_value_t = false)]
        verify_chain: bool,
        #[arg(long)]
        emit_note: Option<String>,
    },
    /// Autonomous Blood v0.0.26 Forge audit across all 4 formal packages (#25 DEMIRCI-BLD)
    Forge {
        #[arg(long, default_value_t = true)]
        tests: bool,
    },
    /// Native Win32/DWM screen layout audit or ops-split (0.0% overlap, never minimize Chrome)
    Win {
        #[arg(long, default_value_t = false)]
        ops_split: bool,
    },
    /// Passive Chrome/Browse WA tab health inspector (0 new tabs, 0 reload)
    Cdp,
    /// Terminal HUD cockpit snapshot (instant live fleet telemetry)
    Tui,
    /// wa-join tab lease status
    TabLease,
    /// Deterministic <1ms zero-LLM Code-Gate decision for a role
    ZeroLlm {
        #[arg(default_value = "join")]
        role: String,
    },
    /// Agent Bus (tail / post / resolve-alarm)
    Bus {
        #[command(subcommand)]
        sub: BusSub,
    },
    /// Embedded BI Analytics (source ROI, 7d trend, aging, breakdowns)
    Bi,
    /// Verify r16-strict-v1 control plane (use --require-opencode to test exit 42 enforcement)
    Plane {
        #[arg(long, default_value_t = false)]
        require_opencode: bool,
        #[arg(long, default_value = "cli.verify")]
        action: String,
    },
    /// Hot-reloadable Wasmtime .wasm skills
    Wasm {
        #[command(subcommand)]
        sub: WasmSub,
    },
    /// Run Blood v0.0.26 formal linear-type FSM verifier
    Blood {
        #[arg(long, default_value_t = false)]
        test: bool,
    },
    /// Launch native Rust MCP stdio server (protocol 2025-11-25)
    Mcp,
    /// SOVEREIGN COMMANDER v5.0 direct CLI (live|peek|steer|control|macro|pulse|notifications|vitals|som|missions|policy)
    Commander {
        #[command(subcommand)]
        sub: CommanderSub,
    },
    /// v6.0 Zero-Garbage HTTP/2 Pre-Validated Smart Ingest (Solves K-31)
    IngestSmart {
        #[arg(long)]
        file: Option<PathBuf>,
        #[arg(long)]
        text: Option<String>,
        #[arg(long, default_value = "cli-smart-ingest")]
        source: String,
        #[arg(long, default_value = "")]
        hint: String,
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 60)]
        max_check: usize,
    },
    /// v6.0 Purge K-31 garbage from pending_check & dead unchecked + sync lists_drift=0
    CleanupPending {
        #[arg(long, default_value_t = false)]
        apply: bool,
    },
    /// v7.0 (K-46 & K-54) Decode corrupted HTML entities in DB & rescue real TR Islamic groups
    IngestRescue {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 60)]
        max_recheck: usize,
    },
    /// v7.0 (K-48) Drain transient HTTP error retry queue (zero silent code loss)
    RetryDrain {
        #[arg(long, default_value_t = false)]
        apply: bool,
    },
    /// v7.0 Motor 2: Local 0-CAPTCHA SearXNG (:8888) 15-category Turkish metasearch miner
    SearxMine {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 4)]
        max_queries: usize,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v7.0 Motor 3: BoringSSL hybrid TR WhatsApp group directory & vakif/ilahiyat spider
    Spider {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 12)]
        max_seeds: usize,
        #[arg(long, default_value_t = 20)]
        max_follow: usize,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v7.0 Motor 4: Pure Rust 0-Quota YouTube Innertube TR Islamic/Umre/Hac description miner
    YoutubeMine {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 4)]
        max_queries: usize,
        #[arg(long, default_value_t = 24)]
        max_videos: usize,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v7.0 Motor 5: 100+ TR Islamic Telegram t.me/s/ BFS snowball graph miner
    TelegramMine {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 24)]
        batch_size: usize,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v7.0 Motor 7: 2-Hop Linktree/Beacons/Forum/Directory BoringSSL bio-hopper
    BioHop {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 16)]
        max_hop1: usize,
        #[arg(long, default_value_t = 12)]
        max_hop2: usize,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v7.0 Motor 8: Generate 15-category x 81-province freshness-filtered dynamic queries
    QueryGen {
        #[arg(long, default_value_t = 120)]
        limit: usize,
        #[arg(long)]
        write_to: Option<PathBuf>,
    },
    /// v7.0 Motor 10: Closed-loop Thompson Sampling 10x velocity optimizer & arm budgets
    HydraBandit {
        #[arg(long, default_value_t = 15)]
        top_n: usize,
    },
    /// v8.0 Crate #39: 3-Layer YouTube Deep Miner (Search + Descriptions + Pinned Comments + Channel Snowball)
    YoutubeDeep {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 6)]
        max_queries: usize,
        #[arg(long, default_value_t = 42)]
        max_videos: usize,
        #[arg(long, default_value_t = 10)]
        max_comment_videos: usize,
        #[arg(long, default_value_t = 80)]
        max_validate: usize,
    },
    /// v8.0 Crate #40: Verified TR Next.js Directory Crawler (whatsappgruplari.com/kategori/din + Jina L2 + /git/ queue)
    NextjsDir {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 6)]
        max_jina: usize,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v8.0 Crate #41: TR Islamic/Umre Portal Sitemap.xml & RSS/Atom Crawler (Sefernur + 16 portals)
    SitemapRss {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 12)]
        max_feeds: usize,
        #[arg(long, default_value_t = 14)]
        max_articles: usize,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v8.0 Crate #42: Tier-2 Free Jina Reader (r.jina.ai) & Tier-3 Wayback CDX 2026 + CommonCrawl 2026 Miner
    JinaArchive {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long)]
        url: Option<String>,
        #[arg(long, default_value_t = 60)]
        max_validate: usize,
    },
    /// v8.0 Crate #43: Autonomous Winning-Group Weighted Query Mutator (60% National/Bio + 30% Top-20 Hubs)
    QueryMutate {
        #[arg(long, default_value_t = 180)]
        limit: usize,
        #[arg(long)]
        write_to: Option<PathBuf>,
    },
    /// v8.5 (K-66): Select unvalidated codes (unchecked + transient_retry_queue) for Zero-429 WA-Web Modal Validator
    ModalBatch {
        #[arg(long, default_value_t = 5)]
        limit: usize,
    },
    /// v8.5 (K-66): Ingest authenticated WA-Web modal verdicts (JSON file or --json) through K-56 shield -> SQLite
    IngestVerified {
        #[arg(long)]
        file: Option<PathBuf>,
        #[arg(long)]
        json: Option<String>,
        #[arg(long, default_value_t = false)]
        apply: bool,
    },
    /// v6.0 CAPTCHA-immune DDG TR + Deep Page Follow + Live TR Telegram Crawler (Solves K-32)
    DeepCrawl {
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 8)]
        max_seeds: usize,
        #[arg(long, default_value_t = 12)]
        max_follow: usize,
        #[arg(long, default_value_t = 40)]
        max_validate: usize,
    },
    /// v6.0 Protected-PID Orphan Process Sweeper & RAM Governor (Solves K-36)
    Hygiene {
        #[arg(long, default_value_t = false)]
        apply: bool,
    },
    /// v6.0 Query-Yield BI Analytics & Dead Query Pruner
    AnalyticsYield {
        #[arg(long, default_value_t = 15)]
        top_n: usize,
    },
    /// v6.0 Smart UIA/DXGI Semantic Screen Capture (WhatsApp -> Chrome -> Foreground fallback, Solves K-35)
    SomSmart {
        #[arg(long, default_value = "WhatsApp")]
        window: String,
        #[arg(long, default_value_t = false)]
        save_png: bool,
    },
    /// v6.0 Low-RAM Sovereign Live Terminal HUD
    Hud,
    /// v6.0 OpenCode Native SSE (<50ms), Machines, Worktrees, Tunnel & Voice Inspector
    OcNative {
        #[arg(default_value = "sse")]
        what: String,
    },
    /// v6.0 HMAC-SHA256 Authenticated Remote Worker Daemon (for XBASEMX / BASEMASKA Tailscale Mesh)
    Worker {
        #[arg(long, default_value = "0.0.0.0")]
        host: String,
        #[arg(long, default_value_t = 8767)]
        port: u16,
        #[arg(long, env = "HAJJBOT_WORKER_SECRET", default_value = "")]
        secret: String,
    },
    /// v11.0 PHOENIX (K-99): Hybrid lexical + 384-dim centroid TR Islamic classifier
    NeuralClassify {
        title: String,
        #[arg(long, default_value = "")]
        desc: String,
    },
    /// v11.0 PHOENIX (K-100): Install SQLite WAL triggers & <5ms atomic zero-drift CSV sync
    ZeroDriftSync {
        #[arg(long, default_value_t = false)]
        force: bool,
    },
    /// v11.0 PHOENIX (K-101): Domain Guardian 3-state circuit breaker & hijack quarantine registry
    DomainHealth,
    /// v11.0 PHOENIX (K-103): YouTube Community Tab (/posts) + telegra.ph/notion/forms.gle 2026 miner
    FreshPulse {
        #[arg(long, default_value_t = 8)]
        max_channels: usize,
        #[arg(long, default_value_t = 4)]
        max_queries: usize,
        #[arg(long, default_value_t = false)]
        apply: bool,
        #[arg(long, default_value_t = 25)]
        max_validate: usize,
    },
    /// v11.5 HYPER-RUST: redb 2.4 pure-Rust ACID zero-copy KV stats, legacy migration & TTL sweep
    RedbStats {
        #[arg(long, default_value_t = false)]
        migrate: bool,
        #[arg(long, default_value_t = false)]
        sweep: bool,
    },
    /// v11.5 HYPER-RUST: tantivy 0.24 BM25 + 384-dim + daachorse 3-way RRF search
    RrfSearch {
        query: String,
        #[arg(long, default_value_t = 5)]
        top_k: usize,
    },
    /// v11.5 HYPER-BLOOD: Live wasmtime 31 Blood WASM scorer eval & <1ms hot-reload
    BloodHot {
        #[arg(long, default_value_t = false)]
        reload: bool,
        #[arg(long, default_value_t = 2)]
        pos: i32,
        #[arg(long, default_value_t = 0)]
        neg: i32,
        #[arg(long, default_value_t = 1)]
        is_tr: i32,
    },
    /// v11.5 HYPER-RUST: Cross-engine Rust 1.101 <-> Blood 0.0.26 differential audit
    DiffAudit,
    /// v13.5 UNIFIED-OS KERNEL: 69 crates + 34 Blood + 130 MCP benchmark
    BenchHyper,
    /// ADHAM AI AGENT v4.0: Invoke any of the 22 native adham_* tools directly from CLI
    Adham {
        /// Tool name (e.g., adham_ingest_offer, adham_search_offers, adham_digest_stats)
        tool: String,
        /// Inline JSON arguments string
        #[arg(long, default_value = "{}")]
        json: String,
        /// Path to JSON file containing arguments
        #[arg(long)]
        json_file: Option<std::path::PathBuf>,
    },
    /// v13.5 UNIFIED-OS KERNEL: Invoke any of the 10 native unified_* tools directly from CLI
    Unified {
        /// Tool name (e.g., unified_kernel_overview, unified_arbiter_status, unified_dual_backup)
        tool: String,
        /// Inline JSON arguments string
        #[arg(long, default_value = "{}")]
        json: String,
        /// Path to JSON file containing arguments
        #[arg(long)]
        json_file: Option<std::path::PathBuf>,
    },
    /// v16.0 BLOOD-FIRST HYPER-OS: Native Rust 32-Invariant Fleet Doctor (<20ms!)
    Doctor,
    /// v16.0 BLOOD-FIRST HYPER-OS: Invoke any of the 26 native blood_* tools directly from CLI
    BloodV16 {
        /// Tool name (e.g., blood_hyper_overview, blood_wasm_8_eval, blood_browse_markdown, blood_doctor_32)
        tool: String,
        /// Inline JSON arguments string
        #[arg(long, default_value = "{}")]
        json: String,
        /// Path to JSON file containing arguments
        #[arg(long)]
        json_file: Option<std::path::PathBuf>,
    },
}

#[derive(Subcommand)]
enum CommanderSub {
    Live,
    Peek {
        target: String,
        #[arg(long, default_value_t = 10)]
        depth: usize,
    },
    Steer {
        target: String,
        instruction: String,
        #[arg(long, default_value = "steer")]
        delivery: String,
    },
    Control {
        target: String,
        action: String,
    },
    Macro {
        name: String,
        arg: Option<String>,
        extra: Option<String>,
    },
    Pulse {
        #[arg(long, default_value_t = false)]
        push_live: bool,
    },
    Notifications {
        #[arg(long, default_value_t = 20)]
        limit: usize,
        #[arg(long, default_value_t = false)]
        unread_only: bool,
        #[arg(long, default_value_t = false)]
        ack_all: bool,
    },
    Vitals,
    Som {
        #[arg(long)]
        window: Option<String>,
        #[arg(long, default_value_t = false)]
        save_png: bool,
    },
    MissionCreate {
        goal: String,
    },
    Missions {
        #[arg(long, default_value_t = 10)]
        limit: usize,
    },
    Policy {
        #[arg(long)]
        quota_mode: Option<String>,
    },
}

#[derive(Subcommand)]
enum BusSub {
    Tail {
        #[arg(long, default_value_t = 15)]
        limit: usize,
    },
    Post {
        #[arg(long, default_value = "ANTIGRAVITY")]
        role: String,
        #[arg(long, default_value = "hj-cli")]
        session_id: String,
        #[arg(long, default_value = "BILGI")]
        tag: String,
        #[arg(long = "text")]
        text_flag: Option<String>,
        text_pos: Option<String>,
    },
    ResolveAlarm {
        content_hash: String,
        #[arg(long, default_value = "ANTIGRAVITY #f8365f")]
        resolver: String,
        #[arg(long, default_value = "resolved via hj")]
        note: String,
    },
}

#[derive(Subcommand)]
enum WasmSub {
    List,
    Run {
        skill: String,
        #[arg(default_value = "{}")]
        input_json: String,
    },
}

fn print_json(val: &Value, compact: bool) {
    if compact {
        println!("{}", serde_json::to_string(val).unwrap_or_default());
    } else {
        println!("{}", serde_json::to_string_pretty(val).unwrap_or_default());
    }
}

fn render_tui(db: &HajjDb) -> Result<()> {
    let g = db.guard_snapshot(false)?;
    let f = db.funnel_snapshot()?;
    let bi = db.analytics_bi()?;
    let win = audit_layout();
    let cdp = inspect_wa_tabs().ok();
    let wa_tabs = cdp.as_ref().map(|c| c.wa_tabs.len()).unwrap_or(0);
    println!("==============================================================================");
    println!("  HAJJBOT APEX-FLEET v{ENGINE_VERSION}  |  Rust 1.101.0 x Blood v0.0.26 x OpenCode");
    println!("==============================================================================");
    println!(
        "  STATE : paused={}  stop_file={}  guard={}  cap={}/{}  wait={}s",
        g.paused, g.stop_coordinator_file, g.reason, g.used, g.cap, g.wait_seconds
    );
    println!(
        "  FUNNEL: total={} | eligible_tr={} | pending={} | unchecked={} | joined={} | req={}",
        f.total_groups, f.eligible_tr, f.pending_check_total, f.unchecked_total, f.joined_total, f.requested_total
    );
    println!(
        "  SHIELD: already_member={} | 24h_attempts={} | 24h_joined={} | 24h_leak={}%",
        f.already_member_total, f.attempts_24h, f.joined_24h, f.already_member_leak_pct_24h
    );
    println!(
        "  SCREEN: {}x{} | chrome_wins={} | opencode_wins={} | overlap={}% | wa_tabs={} | alarms={}",
        win.screen_width, win.screen_height, win.chrome_windows.len(), win.opencode_windows.len(),
        win.overlap_pct, wa_tabs, bi.active_alarms
    );
    println!("------------------------------------------------------------------------------");
    println!("  TOP TR CANDIDATES:");
    if f.top_tr_candidates.is_empty() {
        println!("    (none — run `hj discover --apply` or TARAYICI-WA Links snowball)");
    } else {
        for c in f.top_tr_candidates.iter().take(5) {
            println!(
                "    [{:.1}] {} ({}) — {} [{}]",
                c.priority_score, c.name, c.code_masked, c.source, c.rationale
            );
        }
    }
    println!("==============================================================================");
    Ok(())
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    let root = if cli.root.exists() {
        cli.root
    } else {
        env::current_dir()?
    };

    match cli.cmd {
        Commands::Mcp => {
            let srv = McpServer::new(root)?;
            srv.serve_stdio()?;
            return Ok(());
        }
        Commands::Plane {
            require_opencode,
            action,
        } => {
            if require_opencode {
                match require_opencode_plane(&root, &action, None) {
                    Ok(proof) => {
                        print_json(&json!({"ok": true, "allowed": true, "detection": proof.detection}), cli.compact);
                        return Ok(());
                    }
                    Err(e) => {
                        print_json(&serde_json::to_value(&e)?, cli.compact);
                        process::exit(EXIT_CODE_PLANE_VIOLATION);
                    }
                }
            } else {
                print_json(&serde_json::to_value(detect_plane(None))?, cli.compact);
                return Ok(());
            }
        }
        Commands::Win { ops_split } => {
            let out = if ops_split {
                serde_json::to_value(apply_ops_split()?)?
            } else {
                serde_json::to_value(audit_layout())?
            };
            print_json(&out, cli.compact);
            return Ok(());
        }
        Commands::Cdp => {
            print_json(&serde_json::to_value(inspect_wa_tabs()?)?, cli.compact);
            return Ok(());
        }
        _ => {}
    }

    let db = HajjDb::open_root(&root)?;
    if matches!(cli.cmd, Commands::Tui) {
        return render_tui(&db);
    }

    let out: Value = match cli.cmd {
        Commands::Status => serde_json::to_value(db.guard_snapshot(false)?)?,
        Commands::Tick => serde_json::to_value(db.guard_snapshot(true)?)?,
        Commands::Funnel => serde_json::to_value(db.funnel_snapshot()?)?,
        Commands::Next { limit, tr_only } => {
            let t0 = Instant::now();
            let conn = db.conn()?;
            let items = db.select_candidates(&conn, limit, tr_only)?;
            json!({
                "ok": true,
                "engine": "rust-v3",
                "count": items.len(),
                "items": items,
                "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
            })
        }
        Commands::CheckCodes { codes } => serde_json::to_value(db.check_codes(&codes)?)?,
        Commands::Search {
            query,
            status,
            lang,
            limit,
        } => {
            let t0 = Instant::now();
            let conn = db.conn()?;
            let rows = db.load_all_groups(&conn)?;
            let idx = HybridSearchIndex::build_in_ram(&rows)?;
            let hits = idx.search_hybrid(&rows, &query, status.as_deref(), lang.as_deref(), limit)?;
            json!({
                "ok": true,
                "engine": "rust-v3-tantivy-rrf",
                "total_indexed": rows.len(),
                "count": hits.len(),
                "hits": hits,
                "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
            })
        }
        Commands::Classify {
            name,
            hint,
            lang,
            source,
        } => {
            let t0 = Instant::now();
            let cls = classify_tr_islamic(&name, &hint, "", &lang);
            let conn = db.conn()?;
            let shield = db.build_already_member_shield(&conn)?;
            let am = shield.check(&name, &source);
            json!({
                "ok": true,
                "engine": "rust-v3",
                "classification": cls,
                "already_member_shield": am,
                "shield_entries": shield.len(),
                "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
            })
        }
        Commands::Discover {
            apply,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_tr_discovery(&db, apply, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::ArchiveMine {
            apply,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_archive_mine(&db, apply, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::Bandit => {
            let st = BanditState::load(&root.join("data").join("bandit_state.json"));
            let ranked = st.ranked_arms();
            json!({
                "ok": true,
                "engine": "rust-v4.6-thompson-bandit",
                "gamma": st.gamma,
                "exploration_floor": st.exploration_floor,
                "total_runs": st.total_runs,
                "ranked_arms": ranked,
                "arms": st.arms,
            })
        }
        Commands::Vec { check, graph } => {
            let srv = McpServer::new(root)?;
            if let Some(name) = check {
                srv.call_tool("hajjbot_vec_check", &json!({ "name": name }))?
            } else if graph {
                srv.call_tool("hajjbot_vec_graph", &json!({}))?
            } else {
                srv.call_tool("hajjbot_vec_graph", &json!({}))?
            }
        }
        Commands::Vision { qr, ocr_text } => {
            if let Some(p) = qr {
                serde_json::to_value(decode_qr_from_file(&p)?)?
            } else if let Some(t) = ocr_text {
                json!({ "ok": true, "visual_state": classify_wa_visual_text(&t) })
            } else {
                json!({ "ok": true, "engine": "rust-v4.6-vision-rqrr-dhash", "ready": true })
            }
        }
        Commands::ParseScan { text } => serde_json::to_value(fast_scan_bytes(&text))?,
        Commands::Mesh { persist } => {
            let rt = tokio::runtime::Runtime::new()?;
            serde_json::to_value(rt.block_on(probe_fleet_mesh(&root, persist))?)?
        }
        Commands::Security {
            verify_chain,
            emit_note,
        } => {
            let ledger = EventLedger::open(&root)?;
            if let Some(note) = emit_note {
                let env = ledger.emit(
                    FleetEventKind::PluginIntervention,
                    "hj-cli",
                    json!({ "note": note }),
                )?;
                json!({ "ok": true, "emitted": env, "chain": ledger.verify_chain() })
            } else if verify_chain {
                serde_json::to_value(ledger.verify_chain())?
            } else {
                serde_json::to_value(ledger.verify_chain())?
            }
        }
        Commands::Forge { tests } => {
            let srv = McpServer::new(root)?;
            srv.call_tool("hajjbot_forge_audit", &json!({ "run_tests": tests }))?
        }
        Commands::TabLease => serde_json::to_value(tab_lease_status(&db)?)?,
        Commands::ZeroLlm { role } => serde_json::to_value(evaluate_zero_llm(&db, &role)?)?,
        Commands::Bus { sub } => match sub {
            BusSub::Tail { limit } => bus_tail(&db, limit)?,
            BusSub::Post {
                role,
                session_id,
                tag,
                text_flag,
                text_pos,
            } => {
                let msg = text_flag.or(text_pos).unwrap_or_default();
                bus_post(&db, &role, &session_id, &msg, &tag)?
            }
            BusSub::ResolveAlarm {
                content_hash,
                resolver,
                note,
            } => bus_resolve_alarm(&db, &content_hash, &resolver, &note)?,
        },
        Commands::Bi => serde_json::to_value(db.analytics_bi()?)?,
        Commands::Wasm { sub } => {
            let host = WasmSkillHost::new(root.join("skills").join("wasm"))?;
            match sub {
                WasmSub::List => json!({ "ok": true, "skills": host.list() }),
                WasmSub::Run { skill, input_json } => {
                    let inp: Value = serde_json::from_str(&input_json)
                        .unwrap_or_else(|_| Value::String(input_json.clone()));
                    serde_json::to_value(host.run_json(&skill, &inp)?)?
                }
            }
        }
        Commands::Blood { test } => {
            let srv = McpServer::new(root)?;
            srv.call_tool("hajjbot_blood_verify", &json!({ "run_tests": test }))?
        }
        Commands::Commander { sub } => {
            let srv = McpServer::new(root)?;
            match sub {
                CommanderSub::Live => srv.call_tool("commander_fleet_live", &json!({}))?,
                CommanderSub::Peek { target, depth } => {
                    srv.call_tool("commander_agent_peek", &json!({ "target": target, "depth": depth }))?
                }
                CommanderSub::Steer { target, instruction, delivery } => {
                    srv.call_tool("commander_agent_steer", &json!({ "target": target, "instruction": instruction, "delivery": delivery }))?
                }
                CommanderSub::Control { target, action } => {
                    srv.call_tool("commander_agent_control", &json!({ "target": target, "action": action }))?
                }
                CommanderSub::Macro { name, arg, extra } => {
                    srv.call_tool("commander_macro", &json!({ "name": name, "arg": arg, "extra": extra }))?
                }
                CommanderSub::Pulse { push_live } => {
                    srv.call_tool("commander_push_poll", &json!({ "push_live": push_live }))?
                }
                CommanderSub::Notifications { limit, unread_only, ack_all } => {
                    srv.call_tool("commander_notifications", &json!({ "limit": limit, "unread_only": unread_only, "ack_all": ack_all }))?
                }
                CommanderSub::Vitals => srv.call_tool("os_system_vitals", &json!({}))?,
                CommanderSub::Som { window, save_png } => {
                    srv.call_tool("os_screen_capture_som", &json!({ "window": window, "save_png": save_png }))?
                }
                CommanderSub::MissionCreate { goal } => {
                    srv.call_tool("commander_mission_create", &json!({ "goal": goal }))?
                }
                CommanderSub::Missions { limit } => {
                    srv.call_tool("commander_mission_status", &json!({ "limit": limit }))?
                }
                CommanderSub::Policy { quota_mode } => {
                    if let Some(m) = quota_mode {
                        srv.call_tool("commander_policy_set", &json!({ "quota_mode": m }))?
                    } else {
                        srv.call_tool("commander_policy_set", &json!({}))?
                    }
                }
            }
        }
        Commands::IngestSmart {
            file,
            text,
            source,
            hint,
            apply,
            max_check,
        } => {
            let raw = if let Some(fp) = file {
                std::fs::read_to_string(fp)?
            } else {
                text.unwrap_or_default()
            };
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(smart_ingest_text(&db, &raw, &source, &hint, apply, max_check))?;
            serde_json::to_value(rep)?
        }
        Commands::CleanupPending { apply } => {
            let rep = cleanup_pending_and_unchecked(&db, apply)?;
            if apply {
                let _ = sync_lists_zero_drift(&root);
            }
            serde_json::to_value(rep)?
        }
        Commands::IngestRescue { apply, max_recheck } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(rescue_misclassified_db(&db, apply, max_recheck))?;
            if apply {
                let _ = sync_lists_zero_drift(&root);
            }
            serde_json::to_value(rep)?
        }
        Commands::RetryDrain { apply } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(drain_transient_retry_queue(&db, apply))?;
            serde_json::to_value(rep)?
        }
        Commands::SearxMine { apply, max_queries, max_validate } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_searx_mine(&db, apply, max_queries, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::Spider { apply, max_seeds, max_follow, max_validate } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_wreq_spider(&db, &[], apply, max_seeds, max_follow, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::YoutubeMine { apply, max_queries, max_videos, max_validate } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_youtube_mine(&db, apply, max_queries, max_videos, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::TelegramMine { apply, batch_size, max_validate } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_telegram_mine(&db, apply, batch_size, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::BioHop { apply, max_hop1, max_hop2, max_validate } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_bio_hopper(&db, apply, max_hop1, max_hop2, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::QueryGen { limit, write_to } => {
            let qs = generate_dynamic_queries_15x81(limit);
            let cnt = qs.len();
            if let Some(p) = write_to {
                let txt = serde_json::to_string_pretty(&qs)?;
                std::fs::write(&p, txt)?;
                json!({ "ok": true, "count": cnt, "written_to": p.display().to_string() })
            } else {
                json!({ "ok": true, "count": cnt, "queries": qs })
            }
        }
        Commands::HydraBandit { top_n } => serde_json::to_value(compute_hydra_bandit(&db, top_n)?)?,
        Commands::YoutubeDeep {
            apply,
            max_queries,
            max_videos,
            max_comment_videos,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_youtube_deep(
                &db,
                apply,
                max_queries,
                max_videos,
                max_comment_videos,
                max_validate,
            ))?;
            serde_json::to_value(rep)?
        }
        Commands::NextjsDir {
            apply,
            max_jina,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_nextjs_dir_crawl(&db, apply, max_jina, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::SitemapRss {
            apply,
            max_feeds,
            max_articles,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_sitemap_rss_crawl(
                &db,
                apply,
                max_feeds,
                max_articles,
                max_validate,
            ))?;
            serde_json::to_value(rep)?
        }
        Commands::JinaArchive {
            apply,
            url,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            if let Some(u) = url {
                serde_json::to_value(rt.block_on(jina_read_url(&u))?)?
            } else {
                serde_json::to_value(rt.block_on(run_archive_2026_mine(&db, apply, max_validate))?)?
            }
        }
        Commands::QueryMutate { limit, write_to } => {
            serde_json::to_value(mutate_weighted_queries(&db, limit, write_to.as_deref())?)?
        }
        Commands::ModalBatch { limit } => {
            serde_json::to_value(pop_unvalidated_codes_for_modal(&db, limit)?)?
        }
        Commands::IngestVerified { file, json, apply } => {
            let raw = if let Some(fp) = file {
                std::fs::read_to_string(fp)?
            } else {
                json.unwrap_or_else(|| "[]".into())
            };
            let items: Vec<ModalVerifiedInput> = serde_json::from_str(&raw)?;
            serde_json::to_value(ingest_verified_modal_items(&db, &items, apply)?)?
        }
        Commands::DeepCrawl {
            apply,
            max_seeds,
            max_follow,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            let rep = rt.block_on(run_deep_crawl(&db, &[], apply, max_seeds, max_follow, max_validate))?;
            serde_json::to_value(rep)?
        }
        Commands::Hygiene { apply } => serde_json::to_value(run_hygiene_sweep(&root, apply)?)?,
        Commands::AnalyticsYield { top_n } => serde_json::to_value(analyze_query_yield(&db, top_n)?)?,
        Commands::SomSmart { window, save_png } => {
            serde_json::to_value(smart_capture_semantic(&root, Some(&window), save_png)?)?
        }
        Commands::Hud => {
            let frame = render_hud_frame(&root)?;
            println!("{frame}");
            return Ok(());
        }
        Commands::OcNative { what } => match what.as_str() {
            "machines" => list_opencode_machines()?,
            "worktrees" => list_worktrees()?,
            "tunnel" => json!({
                "ok": true,
                "browser_tunnel": browser_stream_tunnel_status().unwrap_or_else(|e| json!({"error": e.to_string()})),
                "voice_commander": voice_commander_status().unwrap_or_else(|e| json!({"error": e.to_string()})),
            }),
            _ => {
                let rt = tokio::runtime::Runtime::new()?;
                serde_json::to_value(rt.block_on(probe_sse_stream(1200, 5))?)?
            }
        },
        Commands::Worker { host, port, secret } => {
            let rt = tokio::runtime::Runtime::new()?;
            rt.block_on(serve_worker(root, &host, port, secret))?;
            return Ok(());
        }
        Commands::NeuralClassify { title, desc } => {
            let eng = NeuralTrEngine::from_db(&db).unwrap_or_else(|_| NeuralTrEngine::from_fallback());
            serde_json::to_value(eng.classify(&title, &desc, false))?
        }
        Commands::ZeroDriftSync { force } => {
            let _ = db.ensure_zero_drift_triggers();
            db.sync_link_registry_csv_if_needed(force)?
        }
        Commands::DomainHealth => {
            let mut g = DomainGuardian::load_default();
            let _ = g.save();
            serde_json::to_value(g.summary())?
        }
        Commands::FreshPulse {
            max_channels,
            max_queries,
            apply,
            max_validate,
        } => {
            let rt = tokio::runtime::Runtime::new()?;
            serde_json::to_value(rt.block_on(run_fresh_pulse(
                &db,
                max_channels,
                max_queries,
                apply,
                max_validate,
            ))?)?
        }
        Commands::RedbStats { migrate, sweep } => {
            let store = FastRedbStore::open_default()?;
            let mig = if migrate {
                Some(store.migrate_legacy_json(&root.join("data"))?)
            } else {
                None
            };
            let swept = if sweep {
                Some(store.sweep_expired_urls()?)
            } else {
                None
            };
            json!({
                "ok": true,
                "migrated": mig,
                "swept_expired": swept,
                "stats": store.stats()?,
            })
        }
        Commands::RrfSearch { query, top_k } => {
            let eng = RrfSearchEngine::build_from_db(&db)?;
            serde_json::to_value(eng.search(&query, top_k)?)?
        }
        Commands::BloodHot {
            reload,
            pos,
            neg,
            is_tr,
        } => {
            let bridge = BloodHotBridge::new_default();
            let rel = if reload { Some(bridge.try_reload()?) } else { None };
            let ev = bridge.evaluate(pos, neg, is_tr, 0, 200, 3, 1);
            json!({ "ok": true, "reload": rel, "eval": ev })
        }
        Commands::DiffAudit => serde_json::to_value(run_differential_audit())?,
        Commands::BenchHyper => {
            let zc = run_zero_copy_benchmark()?;
            let ac = run_ac_benchmark();
            let bridge = BloodHotBridge::new_default();
            let ev = bridge.evaluate(2, 0, 1, 0, 200, 3, 1);
            json!({
                "ok": true,
                "engine": "rust-1.101.0-x-blood-0.0.26-blood-first-hyper-os-v16.0",
                "crates": 80,
                "blood_packages": 60,
                "wasm_oracles": 8,
                "mcp_tools": 160,
                "doctor_invariants": 32,
                "quad_patterns": global_quad().pattern_count(),
                "zero_copy": zc,
                "daachorse": ac,
                "blood_bridge": ev,
            })
        }
        Commands::Adham { tool, json: raw_json, json_file } => {
            let payload_str = if let Some(fp) = json_file {
                std::fs::read_to_string(&fp)?
            } else {
                raw_json
            };
            let args: serde_json::Value = serde_json::from_str(&payload_str).unwrap_or_else(|_| json!({}));
            let tool_name = if tool.starts_with("adham_") { tool } else { format!("adham_{tool}") };
            match hajjbot_mcp::adham_tools::handle_adham_tool(&tool_name, &args) {
                Some(res) => res?,
                None => json!({ "ok": false, "error": format!("unknown adham tool: {tool_name}") }),
            }
        }
        Commands::Unified { tool, json: raw_json, json_file } => {
            let payload_str = if let Some(fp) = json_file {
                std::fs::read_to_string(&fp)?
            } else {
                raw_json
            };
            let args: serde_json::Value = serde_json::from_str(&payload_str).unwrap_or_else(|_| json!({}));
            let tool_name = if tool.starts_with("unified_") { tool } else { format!("unified_{tool}") };
            match hajjbot_mcp::unified_tools::handle_unified_tool(&tool_name, &args) {
                Some(res) => res?,
                None => json!({ "ok": false, "error": format!("unknown unified tool: {tool_name}") }),
            }
        }
        Commands::Doctor => {
            serde_json::to_value(hajjbot_doctor_native::run_native_doctor_32(&db.root)?)?
        }
        Commands::BloodV16 { tool, json: raw_json, json_file } => {
            let payload_str = if let Some(fp) = json_file {
                std::fs::read_to_string(&fp)?
            } else {
                raw_json
            };
            let args: serde_json::Value = serde_json::from_str(&payload_str).unwrap_or_else(|_| json!({}));
            let tool_name = if tool.starts_with("blood_") { tool } else { format!("blood_{tool}") };
            match hajjbot_mcp::blood_v16_tools::handle_blood_v16_tool(&tool_name, &args) {
                Some(res) => res?,
                None => json!({ "ok": false, "error": format!("unknown blood v16 tool: {tool_name}") }),
            }
        }
        Commands::Mcp | Commands::Plane { .. } | Commands::Win { .. } | Commands::Cdp | Commands::Tui => {
            unreachable!()
        }
    };
    print_json(&out, cli.compact);
    Ok(())
}
