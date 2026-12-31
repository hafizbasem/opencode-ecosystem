//! v16.0.0 BLOOD-FIRST HYPER-OS — 26 New Native MCP Tools (#135–#160 → 160 Total!).
use anyhow::Result;
use hajjbot_blood_browser::{blood_browse_url, url_allowed};
use hajjbot_blood_ffi::{cuckoo_fingerprint_u64, decimal_price_drop_bps, eval_all_8_blood_oracles};
use hajjbot_blood_wa_bridge::{default_wa_truth_path, read_wa_truth, trinity_status};
use hajjbot_doctor_native::run_native_doctor_32;
use hajjbot_telemetry_otel::{build_snapshot, render_prometheus};
use hajjbot_unified_bus_v2::{compute_merkle_root, default_bus_v2_path, post_v2, tail_v2};
use hajjbot_unified_outbox::{default_outbox_v2_path, enqueue_v2, list_v2, purge_zero_noise};
use hajjbot_unified_prefs::{default_prefs_path, load_or_init_prefs, set_pref};
use hajjbot_universal_vision::{VISUAL_AGENTS, hamming_distance_u64, plan_vision_for_agent};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};

pub fn blood_v16_tool_definitions() -> Vec<Value> {
    vec![
        json!({"name": "blood_browse_markdown", "description": "v16 #135: Zero-Chromium Blood Browser v0.1.14 Markdown + WA codes/phones/emails extractor.", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}, "chrome_ua": {"type": "boolean", "default": false}}}}),
        json!({"name": "blood_browse_links", "description": "v16 #136: Zero-Chromium Blood Browser JSON links extractor.", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}}}),
        json!({"name": "blood_browse_text", "description": "v16 #137: Zero-Chromium Blood Browser plain text extractor.", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}, "chrome_ua": {"type": "boolean", "default": false}}}}),
        json!({"name": "blood_browse_guard_check", "description": "v16 #138: Blood Browser URL security guard check.", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}}}),
        json!({"name": "blood_wa_trinity_status", "description": "v16 #139: BLOOD-WA Trinity status (blood-browser v0.1.14 + hajjbot-bloodd :8767 + WA-TRUTH).", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "blood_wa_truth_get", "description": "v16 #140: Single-source-of-truth WhatsApp session state (data/wa_truth.json).", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "blood_wasm_8_eval", "description": "v16 #141: Live Wasmtime-31 execution of all 8 Blood-parity WASM Oracles.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "blood_decimal_drop_bps", "description": "v16 #142: Exact integer-scaled decimal price-drop calculator (basis points).", "inputSchema": {"type": "object", "properties": {"old_amount": {"type": "number"}, "new_amount": {"type": "number"}}}}),
        json!({"name": "blood_cuckoo_fp", "description": "v16 #143: Sub-microsecond Cuckoo/FNV-64 invite code pre-dedupe fingerprint.", "inputSchema": {"type": "object", "properties": {"code": {"type": "string"}}}}),
        json!({"name": "blood_outbox_enqueue", "description": "v16 #144: Priority P0..P3 Unified Outbox v2 enqueue with zero-noise suppression & idempotency.", "inputSchema": {"type": "object", "properties": {"idempotency_key": {"type": "string"}, "priority": {"type": "integer", "default": 2}, "channel": {"type": "string"}, "domain": {"type": "string", "default": "hajjbot_public"}, "text": {"type": "string"}, "outbox_path": {"type": "string"}}}}),
        json!({"name": "blood_outbox_list", "description": "v16 #145: List Unified Outbox v2 pending items sorted by P0..P3.", "inputSchema": {"type": "object", "properties": {"outbox_path": {"type": "string"}}}}),
        json!({"name": "blood_outbox_purge_noise", "description": "v16 #146: Purge zero-code OMNISCOUT research noise from Unified Outbox v2.", "inputSchema": {"type": "object", "properties": {"outbox_path": {"type": "string"}}}}),
        json!({"name": "blood_prefs_get", "description": "v16 #147: Read shared global_user_preferences for all 21 OpenCode agents.", "inputSchema": {"type": "object", "properties": {"prefs_path": {"type": "string"}}}}),
        json!({"name": "blood_prefs_set", "description": "v16 #148: Persist a shared preference across all 21 OpenCode agents.", "inputSchema": {"type": "object", "properties": {"key": {"type": "string"}, "value": {"type": "string"}, "prefs_path": {"type": "string"}}}}),
        json!({"name": "blood_doctor_32", "description": "v16 #149: Native Rust 32-Invariant Fleet Doctor (<20ms!).", "inputSchema": {"type": "object", "properties": {"root": {"type": "string"}}}}),
        json!({"name": "blood_bus_v2_post", "description": "v16 #150: Post Merkle-sealed Unified Bus v2 envelope across all 21 agents.", "inputSchema": {"type": "object", "properties": {"from": {"type": "string"}, "to": {"type": "string"}, "domain": {"type": "string", "default": "hajjbot_public"}, "kind": {"type": "string", "default": "info"}, "priority": {"type": "string", "default": "P2"}, "correlation_id": {"type": "string", "default": "c0"}, "payload": {"type": "string"}, "bus_path": {"type": "string"}}}}),
        json!({"name": "blood_bus_v2_tail", "description": "v16 #151: Read latest Merkle-sealed Unified Bus v2 envelopes.", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 15}, "bus_path": {"type": "string"}}}}),
        json!({"name": "blood_merkle_root", "description": "v16 #152: Compute cryptographic Merkle Root of Unified Bus v2.", "inputSchema": {"type": "object", "properties": {"bus_path": {"type": "string"}}}}),
        json!({"name": "blood_vision_route", "description": "v16 #153: Native multimodal vision route plan (deepseek-v4.1-flash#high + muse-ember-1.1, 0 OCR) for any of the 7 visual agents.", "inputSchema": {"type": "object", "properties": {"agent": {"type": "string", "default": "adham-vekil"}}}}),
        json!({"name": "blood_vision_dhash_diff", "description": "v16 #154: Compute 64-bit dHash Hamming distance for zero-waste visual change detection.", "inputSchema": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}}}),
        json!({"name": "blood_telemetry_prometheus", "description": "v16 #155: Export Prometheus metrics for the 80-crate / 60-Blood / 21-agent Hyper-OS.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "blood_telemetry_json", "description": "v16 #156: Export structured OTel JSON telemetry snapshot.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "blood_supply_governor_check", "description": "v16 #157: Evaluate Blood #43 Supply Governor floor (eligible_tr < 25 -> keep discovering!).", "inputSchema": {"type": "object", "properties": {"eligible_tr": {"type": "integer"}, "min_floor": {"type": "integer", "default": 25}}}}),
        json!({"name": "blood_fleet_matrix_21", "description": "v16 #158: Audit all 21 OpenCode agents for unified ONE-ROOT PREAMBLE & vision compliance.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "blood_hyper_overview", "description": "v16 #159: Complete v16.0.0 BLOOD-FIRST HYPER-OS status (80 Rust crates, 60 Blood pkgs, 8 WASM, 160 MCP, 32 Doctor).", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "blood_visual_agents_list", "description": "v16 #160: List all 7 visual agents enabled with native deepseek-v4.1-flash#high + muse-ember-1.1.", "inputSchema": {"type": "object", "properties": {}}}),
    ]
}

pub fn handle_blood_v16_tool(name: &str, args: &Value) -> Option<Result<Value>> {
    if !name.starts_with("blood_") {
        return None;
    }
    Some(dispatch(name, args))
}

fn dispatch(name: &str, args: &Value) -> Result<Value> {
    let root = PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups");
    match name {
        "blood_browse_markdown" => {
            let url = args.get("url").and_then(|v| v.as_str()).unwrap_or("");
            let ua = args.get("chrome_ua").and_then(|v| v.as_bool()).unwrap_or(false);
            Ok(serde_json::to_value(blood_browse_url(url, "markdown", ua)?)?)
        }
        "blood_browse_links" => {
            let url = args.get("url").and_then(|v| v.as_str()).unwrap_or("");
            Ok(serde_json::to_value(blood_browse_url(url, "links", false)?)?)
        }
        "blood_browse_text" => {
            let url = args.get("url").and_then(|v| v.as_str()).unwrap_or("");
            let ua = args.get("chrome_ua").and_then(|v| v.as_bool()).unwrap_or(false);
            Ok(serde_json::to_value(blood_browse_url(url, "text", ua)?)?)
        }
        "blood_browse_guard_check" => {
            let url = args.get("url").and_then(|v| v.as_str()).unwrap_or("");
            Ok(json!({"ok": true, "url": url, "allowed": url_allowed(url)}))
        }
        "blood_wa_trinity_status" => Ok(serde_json::to_value(trinity_status()?)?),
        "blood_wa_truth_get" => Ok(read_wa_truth(&default_wa_truth_path())),
        "blood_wasm_8_eval" => Ok(serde_json::to_value(eval_all_8_blood_oracles()?)?),
        "blood_decimal_drop_bps" => {
            let old_a = args.get("old_amount").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let new_a = args.get("new_amount").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let bps = decimal_price_drop_bps(old_a, new_a);
            Ok(json!({"ok": true, "old_amount": old_a, "new_amount": new_a, "drop_bps": bps, "drop_pct": (bps as f64) / 100.0}))
        }
        "blood_cuckoo_fp" => {
            let code = args.get("code").and_then(|v| v.as_str()).unwrap_or("");
            Ok(json!({"ok": true, "code": code, "fp64": cuckoo_fingerprint_u64(code)}))
        }
        "blood_outbox_enqueue" => {
            let p = args.get("outbox_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_outbox_v2_path);
            let key = args.get("idempotency_key").and_then(|v| v.as_str()).unwrap_or("k0");
            let prio = args.get("priority").and_then(|v| v.as_u64()).unwrap_or(2) as u8;
            let ch = args.get("channel").and_then(|v| v.as_str()).unwrap_or("status");
            let dom = args.get("domain").and_then(|v| v.as_str()).unwrap_or("hajjbot_public");
            let txt = args.get("text").and_then(|v| v.as_str()).unwrap_or("");
            Ok(serde_json::to_value(enqueue_v2(&p, key, prio, ch, dom, txt)?)?)
        }
        "blood_outbox_list" => {
            let p = args.get("outbox_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_outbox_v2_path);
            let items = list_v2(&p)?;
            Ok(json!({"ok": true, "count": items.len(), "items": items}))
        }
        "blood_outbox_purge_noise" => {
            let p = args.get("outbox_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_outbox_v2_path);
            let removed = purge_zero_noise(&p)?;
            Ok(json!({"ok": true, "removed_zero_noise": removed}))
        }
        "blood_prefs_get" => {
            let p = args.get("prefs_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_prefs_path);
            Ok(serde_json::to_value(load_or_init_prefs(&p)?)?)
        }
        "blood_prefs_set" => {
            let p = args.get("prefs_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_prefs_path);
            let k = args.get("key").and_then(|v| v.as_str()).unwrap_or("");
            let v = args.get("value").and_then(|v| v.as_str()).unwrap_or("");
            Ok(serde_json::to_value(set_pref(&p, k, v)?)?)
        }
        "blood_doctor_32" => {
            let r = args.get("root").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or(root);
            Ok(serde_json::to_value(run_native_doctor_32(&r)?)?)
        }
        "blood_bus_v2_post" => {
            let p = args.get("bus_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_bus_v2_path);
            let ev = post_v2(
                &p,
                args.get("from").and_then(|v| v.as_str()).unwrap_or("ANTIGRAVITY"),
                args.get("to").and_then(|v| v.as_str()).unwrap_or("KOMUTAN"),
                args.get("domain").and_then(|v| v.as_str()).unwrap_or("hajjbot_public"),
                args.get("kind").and_then(|v| v.as_str()).unwrap_or("info"),
                args.get("priority").and_then(|v| v.as_str()).unwrap_or("P2"),
                args.get("correlation_id").and_then(|v| v.as_str()).unwrap_or("c0"),
                args.get("payload").and_then(|v| v.as_str()).unwrap_or(""),
            )?;
            Ok(json!({"ok": true, "event": ev}))
        }
        "blood_bus_v2_tail" => {
            let p = args.get("bus_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_bus_v2_path);
            let lim = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
            let evs = tail_v2(&p, lim);
            Ok(json!({"ok": true, "count": evs.len(), "events": evs}))
        }
        "blood_merkle_root" => {
            let p = args.get("bus_path").and_then(|v| v.as_str()).map(PathBuf::from).unwrap_or_else(default_bus_v2_path);
            let (cnt, mroot) = compute_merkle_root(&p)?;
            Ok(json!({"ok": true, "leaves": cnt, "merkle_root": mroot}))
        }
        "blood_vision_route" => {
            let ag = args.get("agent").and_then(|v| v.as_str()).unwrap_or("adham-vekil");
            Ok(serde_json::to_value(plan_vision_for_agent(ag))?)
        }
        "blood_vision_dhash_diff" => {
            let a = args.get("a").and_then(|v| v.as_u64()).unwrap_or(0);
            let b = args.get("b").and_then(|v| v.as_u64()).unwrap_or(0);
            let d = hamming_distance_u64(a, b);
            Ok(json!({"ok": true, "hamming_distance": d, "changed": d >= 6}))
        }
        "blood_telemetry_prometheus" => {
            let truth = read_wa_truth(&default_wa_truth_path());
            let wa_ok = truth.get("healthy").and_then(|v| v.as_bool()).unwrap_or(false);
            let bb_ok = Path::new(r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe").exists();
            let txt = render_prometheus(&build_snapshot(wa_ok, bb_ok));
            Ok(json!({"ok": true, "prometheus": txt}))
        }
        "blood_telemetry_json" => {
            let truth = read_wa_truth(&default_wa_truth_path());
            let wa_ok = truth.get("healthy").and_then(|v| v.as_bool()).unwrap_or(false);
            let bb_ok = Path::new(r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe").exists();
            Ok(serde_json::to_value(build_snapshot(wa_ok, bb_ok))?)
        }
        "blood_supply_governor_check" => {
            let elig = args.get("eligible_tr").and_then(|v| v.as_i64()).unwrap_or(0);
            let floor = args.get("min_floor").and_then(|v| v.as_i64()).unwrap_or(25);
            Ok(json!({"ok": true, "eligible_tr": elig, "min_floor": floor, "should_discover": elig < floor}))
        }
        "blood_fleet_matrix_21" => {
            let adir = Path::new(r"C:\Users\BasemAska\.config\opencode\agents");
            let mut total = 0usize;
            let mut unified = 0usize;
            let mut visual = 0usize;
            if let Ok(rd) = std::fs::read_dir(adir) {
                for ent in rd.flatten() {
                    if ent.path().extension().and_then(|x| x.to_str()) == Some("md") {
                        total += 1;
                        let s = std::fs::read_to_string(ent.path()).unwrap_or_default();
                        if s.contains("ONE-ROOT BLOOD-FIRST PREAMBLE") { unified += 1; }
                        if s.contains("deepseek-v4.1-flash") { visual += 1; }
                    }
                }
            }
            Ok(json!({"ok": total >= 21, "total_agents": total, "unified_preamble": unified, "visual_multimodal_agents": visual}))
        }
        "blood_hyper_overview" => {
            let wasm = eval_all_8_blood_oracles()?;
            let tr = trinity_status()?;
            Ok(json!({
                "ok": true,
                "version": "16.0.0",
                "codename": "BLOOD-FIRST HYPER-OS",
                "crates": 80,
                "blood_packages": 60,
                "wasm_oracles": wasm.loaded,
                "mcp_tools": 160,
                "pinned_agents": 21,
                "doctor_invariants": 32,
                "blood_browser_version": "0.1.14",
                "blood_wa_trinity": tr,
            }))
        }
        "blood_visual_agents_list" => Ok(json!({"ok": true, "count": VISUAL_AGENTS.len(), "agents": VISUAL_AGENTS})),
        other => Ok(json!({"ok": false, "error": format!("unknown blood v16 tool: {other}")})),
    }
}
