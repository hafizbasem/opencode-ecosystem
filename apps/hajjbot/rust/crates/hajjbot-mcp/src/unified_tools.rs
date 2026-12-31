//! v13.5 UNIFIED-OS KERNEL — 10 Native Unified MCP Tools (#121–#130 → 130 Total!).
//! Unifies HajjBot Fleet (20 agents) + ADHAM AI AGENT (#21 ADHAM-VEKIL) onto ONE shared Rust+Blood kernel.

use anyhow::Result;
use hajjbot_adham_memory::AdhamMemory;
use hajjbot_unified_bridge::{BusEnvelope, default_unified_bus_path, dispatch_unified_message};
use hajjbot_unified_kernel::{
    DomainScope, WaSessionState, arbiter_acquire, arbiter_release, arbiter_status,
    default_arbiter_path, enforce_domain_firewall, update_wa_session_state,
};
use hajjbot_unified_search::search_adham_rrf;
use hajjbot_unified_storage::{default_redb_path, redb_get, redb_put, run_dual_db_backup};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};

pub fn unified_tool_definitions() -> Vec<Value> {
    vec![
        json!({"name": "unified_arbiter_acquire", "description": "UNIFIED #121: P0(ADHAM)>P1(KOPRU/KOMUT)>P2(KATILIM)>P3(WA-DOGRULA) oncelikli WA sekme hakemi (fencing_token + >90s anti-starvation).", "inputSchema": {"type": "object", "properties": {"owner": {"type": "string"}, "role": {"type": "string", "default": "katilim"}, "domain": {"type": "string", "default": "hajjbot_public"}, "target_chat": {"type": "string", "default": "LINK"}, "arbiter_path": {"type": "string"}}}}),
        json!({"name": "unified_arbiter_release", "description": "UNIFIED #122: Fencing token veya sahip adiyla WA-ARBITER kilidini serbest birakir.", "inputSchema": {"type": "object", "properties": {"owner": {"type": "string"}, "fencing_token": {"type": "integer"}, "arbiter_path": {"type": "string"}}}}),
        json!({"name": "unified_arbiter_status", "description": "UNIFIED #123: Canli WA-ARBITER durumu, aktif sahip, fencing_token ve bekleme kuyrugu.", "inputSchema": {"type": "object", "properties": {"arbiter_path": {"type": "string"}}}}),
        json!({"name": "unified_session_state", "description": "UNIFIED #124: Merkezi WhatsApp Web oturum durumu (+90 553 174 46 17, QR/UseHere circuit breaker).", "inputSchema": {"type": "object", "properties": {"action": {"type": "string", "default": "get"}, "status": {"type": "string"}, "arbiter_path": {"type": "string"}}}}),
        json!({"name": "unified_domain_firewall_check", "description": "UNIFIED #125: DomainScope guvenlik duvari (ADHAM sifir-maskeleme/izolasyon + HajjBot capraz-sizinti engeli).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "target_chat": {"type": "string", "default": ""}, "payload": {"type": "string", "default": ""}}}}),
        json!({"name": "unified_search_rrf", "description": "UNIFIED #126: Arapca+Turkce+Ingilizce+IATA+Dogu-rakam Tantivy BM25 + Daachorse SIMD + Trigram RRF arama (<2ms).", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "top_k": {"type": "integer", "default": 10}, "db_path": {"type": "string"}}}}),
        json!({"name": "unified_dual_backup", "description": "UNIFIED #127: Hem hajjbot.sqlite3 hem adham_offers.sqlite3 icin atomik VACUUM INTO 3-2-1 yedegi + K-90 SHA-256 muhru.", "inputSchema": {"type": "object", "properties": {"root": {"type": "string"}}}}),
        json!({"name": "unified_bus_send", "description": "UNIFIED #128: Tipli agent_bus v4 mesaji (hop_depth<=3 dongu kirici, 10dk QR dedupe, DomainScope kontrolu) veya tail.", "inputSchema": {"type": "object", "properties": {"action": {"type": "string", "default": "tail"}, "from_agent": {"type": "string"}, "to_agent": {"type": "string"}, "domain": {"type": "string", "default": "hajjbot_public"}, "target_chat": {"type": "string", "default": ""}, "kind": {"type": "string", "default": "SAGLIK"}, "hop_depth": {"type": "integer", "default": 1}, "correlation_id": {"type": "string", "default": "c0"}, "payload": {"type": "string", "default": ""}, "limit": {"type": "integer", "default": 15}, "bus_path": {"type": "string"}}}}),
        json!({"name": "unified_omni_sentinel_state", "description": "UNIFIED #129: Tek-gecisli 8-grup WhatsApp omni sentinel durumu (data/omni_sidebar_state.json) + shared redb 2.4 KV kontrolu.", "inputSchema": {"type": "object", "properties": {"kv_key": {"type": "string"}, "kv_val": {"type": "string"}, "redb_path": {"type": "string"}}}}),
        json!({"name": "unified_kernel_overview", "description": "UNIFIED #130: UNIFIED-OS v13.5 tam filo ozeti + canli wasmtime 31 Blood #34 unified_slo_oracle.wasm degerlendirmesi.", "inputSchema": {"type": "object", "properties": {"doctor_passed": {"type": "integer", "default": 24}, "doctor_total": {"type": "integer", "default": 24}, "conflicts": {"type": "integer", "default": 0}, "qr_down": {"type": "integer", "default": 0}, "days_to_holy": {"type": "integer", "default": 15}}}}),
    ]
}

fn parse_domain(s: &str) -> DomainScope {
    match s.to_ascii_lowercase().as_str() {
        "adham" | "adham_commercial" | "adhamcommercial" => DomainScope::AdhamCommercial,
        _ => DomainScope::HajjBotPublic,
    }
}

fn parse_session_state(s: &str) -> WaSessionState {
    match s.to_ascii_lowercase().as_str() {
        "ready" | "logged_in" => WaSessionState::Ready,
        "syncing" => WaSessionState::Syncing,
        "modal_blocked" => WaSessionState::ModalBlocked,
        "use_here" | "use_here_conflict" => WaSessionState::UseHere,
        "qr" | "qr_required" | "qr_logged_out" => WaSessionState::QrRequired,
        _ => WaSessionState::Missing,
    }
}

fn eval_unified_slo_wasm(doc_pass: i64, doc_tot: i64, conflicts: i64, qr_down: i64, days_holy: i64) -> Option<Value> {
    let wasm_path = Path::new(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wasm\unified_slo_oracle.wasm");
    if !wasm_path.exists() {
        return None;
    }
    let engine = wasmtime::Engine::default();
    let module = wasmtime::Module::from_file(&engine, wasm_path).ok()?;
    let mut store = wasmtime::Store::new(&engine, ());
    let inst = wasmtime::Instance::new(&mut store, &module, &[]).ok()?;
    let f_health = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "uni_fleet_health_score").ok()?;
    let f_prio = inst.get_typed_func::<(i64, i64), i64>(&mut store, "uni_arbiter_eff_prio").ok()?;
    let f_rrf = inst.get_typed_func::<(i64, i64, i64), i64>(&mut store, "uni_rrf_rank_score").ok()?;
    let f_boost = inst.get_typed_func::<i64, i64>(&mut store, "uni_seasonal_boost_pct").ok()?;
    let health = f_health.call(&mut store, (doc_pass, doc_tot, conflicts, qr_down)).ok()?;
    let aged_prio = f_prio.call(&mut store, (2, 95)).ok()?;
    let rrf_top = f_rrf.call(&mut store, (1, 1, 1)).ok()?;
    let boost_pct = f_boost.call(&mut store, days_holy).ok()?;
    Some(json!({
        "engine": "wasmtime-31-unified-blood-wasm-34",
        "fleet_health_score": health,
        "aged_p2_at_95s": aged_prio,
        "rrf_top_fixed": rrf_top,
        "seasonal_boost_pct": boost_pct,
    }))
}

pub fn handle_unified_tool(name: &str, args: &Value) -> Option<Result<Value>> {
    if !name.starts_with("unified_") {
        return None;
    }
    Some(dispatch(name, args))
}

fn dispatch(name: &str, args: &Value) -> Result<Value> {
    let root = PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups");
    match name {
        "unified_arbiter_acquire" => {
            let ap = args
                .get("arbiter_path")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(default_arbiter_path);
            let owner = args.get("owner").and_then(|v| v.as_str()).unwrap_or("unknown");
            let role = args.get("role").and_then(|v| v.as_str()).unwrap_or("katilim");
            let domain = parse_domain(args.get("domain").and_then(|v| v.as_str()).unwrap_or("hajjbot_public"));
            let target_chat = args.get("target_chat").and_then(|v| v.as_str()).unwrap_or("LINK");
            let out = arbiter_acquire(&ap, owner, role, domain, target_chat)?;
            Ok(serde_json::to_value(out)?)
        }
        "unified_arbiter_release" => {
            let ap = args
                .get("arbiter_path")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(default_arbiter_path);
            let owner = args.get("owner").and_then(|v| v.as_str()).unwrap_or("");
            let tok = args.get("fencing_token").and_then(|v| v.as_u64());
            let released = arbiter_release(&ap, owner, tok)?;
            let st = arbiter_status(&ap)?;
            Ok(json!({ "ok": true, "released": released, "state": st }))
        }
        "unified_arbiter_status" => {
            let ap = args
                .get("arbiter_path")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(default_arbiter_path);
            Ok(serde_json::to_value(arbiter_status(&ap)?)?)
        }
        "unified_session_state" => {
            let ap = args
                .get("arbiter_path")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(default_arbiter_path);
            let action = args.get("action").and_then(|v| v.as_str()).unwrap_or("get");
            let st = if action == "set" {
                let ns = parse_session_state(args.get("status").and_then(|v| v.as_str()).unwrap_or("ready"));
                update_wa_session_state(&ap, ns)?
            } else {
                arbiter_status(&ap)?
            };
            Ok(json!({
                "ok": true,
                "bot_phone": "+90 553 174 46 17",
                "wa_session_state": st.wa_session_state,
                "wa_state_updated_at": st.wa_state_updated_at,
                "holder": st.holder,
                "fencing_token": st.fencing_token,
            }))
        }
        "unified_domain_firewall_check" => {
            let src = parse_domain(args.get("source").and_then(|v| v.as_str()).unwrap_or("adham_commercial"));
            let target_chat = args.get("target_chat").and_then(|v| v.as_str()).unwrap_or("");
            let payload = args.get("payload").and_then(|v| v.as_str()).unwrap_or("");
            match enforce_domain_firewall(src, target_chat, payload) {
                Ok(()) => Ok(json!({ "ok": true, "allowed": true, "source": src, "target_chat": target_chat })),
                Err(e) => Ok(json!({ "ok": true, "allowed": false, "reason": e.to_string(), "source": src, "target_chat": target_chat })),
            }
        }
        "unified_search_rrf" => {
            let mem = if let Some(p) = args.get("db_path").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                AdhamMemory::open(p)?
            } else {
                AdhamMemory::open_default()?
            };
            let q = args.get("query").and_then(|v| v.as_str()).unwrap_or("");
            let top_k = args.get("top_k").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
            Ok(serde_json::to_value(search_adham_rrf(&mem, q, top_k)?)?)
        }
        "unified_dual_backup" => {
            let r = args
                .get("root")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or(root);
            Ok(serde_json::to_value(run_dual_db_backup(&r)?)?)
        }
        "unified_bus_send" => {
            let bp = args
                .get("bus_path")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(default_unified_bus_path);
            let action = args.get("action").and_then(|v| v.as_str()).unwrap_or("tail");
            if action == "send" {
                let from_agent = args.get("from_agent").and_then(|v| v.as_str()).unwrap_or("ANTIGRAVITY");
                let to_agent = args.get("to_agent").and_then(|v| v.as_str()).unwrap_or("KOMUTAN");
                let domain = parse_domain(args.get("domain").and_then(|v| v.as_str()).unwrap_or("hajjbot_public"));
                let target_chat = args.get("target_chat").and_then(|v| v.as_str()).unwrap_or("");
                let kind = args.get("kind").and_then(|v| v.as_str()).unwrap_or("SAGLIK");
                let hop_depth = args.get("hop_depth").and_then(|v| v.as_u64()).unwrap_or(1) as u8;
                let corr = args.get("correlation_id").and_then(|v| v.as_str()).unwrap_or("c0");
                let payload = args.get("payload").and_then(|v| v.as_str()).unwrap_or("");
                let env = dispatch_unified_message(&bp, from_agent, to_agent, domain, target_chat, kind, hop_depth, corr, payload)?;
                Ok(json!({ "ok": true, "envelope": env }))
            } else {
                let lim = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
                let items: Vec<BusEnvelope> = std::fs::read_to_string(&bp)
                    .unwrap_or_default()
                    .lines()
                    .rev()
                    .take(lim)
                    .filter_map(|l| serde_json::from_str::<BusEnvelope>(l).ok())
                    .collect();
                Ok(json!({ "ok": true, "count": items.len(), "envelopes": items }))
            }
        }
        "unified_omni_sentinel_state" => {
            let omni_p = root.join("data").join("omni_sidebar_state.json");
            let sentinel: Value = std::fs::read_to_string(&omni_p)
                .ok()
                .and_then(|s| serde_json::from_str(&s).ok())
                .unwrap_or_else(|| json!({ "ok": false, "note": "omni_sidebar_state.json not yet written" }));
            let rp = args
                .get("redb_path")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(default_redb_path);
            let kv = if let Some(k) = args.get("kv_key").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                if let Some(val) = args.get("kv_val").and_then(|v| v.as_str()) {
                    let us = redb_put(&rp, k, val)?;
                    Some(json!({ "op": "put", "key": k, "elapsed_us": us }))
                } else {
                    let (v, us) = redb_get(&rp, k)?;
                    Some(json!({ "op": "get", "key": k, "value": v, "elapsed_us": us }))
                }
            } else {
                None
            };
            Ok(json!({ "ok": true, "sentinel": sentinel, "redb_kv": kv }))
        }
        "unified_kernel_overview" => {
            let doc_pass = args.get("doctor_passed").and_then(|v| v.as_i64()).unwrap_or(24);
            let doc_tot = args.get("doctor_total").and_then(|v| v.as_i64()).unwrap_or(24);
            let conflicts = args.get("conflicts").and_then(|v| v.as_i64()).unwrap_or(0);
            let qr_down = args.get("qr_down").and_then(|v| v.as_i64()).unwrap_or(0);
            let days_holy = args.get("days_to_holy").and_then(|v| v.as_i64()).unwrap_or(15);
            let wasm = eval_unified_slo_wasm(doc_pass, doc_tot, conflicts, qr_down, days_holy);
            let arb = arbiter_status(default_arbiter_path()).ok();
            Ok(json!({
                "ok": true,
                "version": "16.0.0",
                "codename": "BLOOD-FIRST HYPER-OS × ONE-ROOT FLEET",
                "crates": 80,
                "blood_packages": 60,
                "wasm_oracles": 8,
                "mcp_tools": 160,
                "pinned_agents": 21,
                "doctor_invariants": 32,
                "permanent_bot_phone": "+90 553 174 46 17",
                "blood_wasm_34_oracle": wasm,
                "wa_arbiter": arb,
            }))
        }
        other => Ok(json!({ "ok": false, "error": format!("unknown unified tool: {other}") })),
    }
}
