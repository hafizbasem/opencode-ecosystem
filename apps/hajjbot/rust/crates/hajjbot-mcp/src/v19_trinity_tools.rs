//! v18.0 Phoenix + v18.5 Self-Healing Evolver + v19.0 3-Stage Unified Brain Sync
//! 30 New Native MCP Tools (#161..#190 -> 190 Total MCP Tools!).
use anyhow::Result;
use hajjbot_agent_prompt_compiler::compile_all_21_agent_prompts;
use hajjbot_anomaly_hunter::scan_anomalies;
use hajjbot_bidirectional_bridge::{
    antigravity_startup_brief, report_opencode_to_antigravity, route_target_agents,
};
use hajjbot_blood_ffi::eval_all_14_blood_oracles;
use hajjbot_brain_sync::{
    load_or_init_brain, stage1_intent, stage2_publish, stage3_ack, verify_brain_merkle,
};
use hajjbot_canary_patcher::{
    CanaryProposal, evaluate_canary_safety, record_postmortem, search_postmortems,
};
use hajjbot_phoenix_boot::{
    execute_cold_boot, execute_pre_shutdown_freeze, simulate_power_loss_dry_run, verify_boot_dag,
};
use hajjbot_process_supervisor_v2::{
    ensure_service_running, inspect_all_7_services, reap_stale_locks,
};
use hajjbot_self_evolver::{
    compute_21_agent_scorecards, list_work_orders, roi_summary, run_autonomous_pulse,
};
use hajjbot_strategy_mutator::load_and_rank_arms;
use hajjbot_sync_drift_sentinel::{
    audit_drift_matrix, check_legacy_call, force_align_all_agents,
};
use hajjbot_world_hydrator::{hydrate_world_brief, load_last_boot_brief};
use hajjbot_zero_copy_checkpoint::{read_boot_journal, recover_best_slot};
use serde_json::{Value, json};
use std::path::PathBuf;

pub fn v19_trinity_tool_definitions() -> Vec<Value> {
    vec![
        // --- PLAN 1: v18.0 PHOENIX COLD-BOOT OS (#161..#170) ---
        json!({"name": "phoenix_status", "description": "v18 #161: Phoenix Cold-Boot A/B slot recovery state, DAG validity and 7-service supervisor status.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "phoenix_snapshot_now", "description": "v18 #162: Execute atomic Pre-Shutdown Freeze (Dual-SQLite WAL checkpoint + SHA-256 A/B snapshot).", "inputSchema": {"type": "object", "properties": {"kind": {"type": "string", "default": "manual_clean_freeze"}}}}),
        json!({"name": "phoenix_cold_boot_run", "description": "v18 #163: Run full 4-wave Phoenix Cold-Boot sequence (WAL check, stale lock reap, service check, BOOT-BRIEF).", "inputSchema": {"type": "object", "properties": {"start_missing": {"type": "boolean", "default": false}}}}),
        json!({"name": "phoenix_boot_brief", "description": "v18 #164: Hydrate or read Cold-Boot World BOOT-BRIEF (downtime, urgency, queues, WA, priority actions).", "inputSchema": {"type": "object", "properties": {"refresh": {"type": "boolean", "default": true}}}}),
        json!({"name": "phoenix_boot_history", "description": "v18 #165: Read persistent Phoenix boot/shutdown journal entries.", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 15}}}}),
        json!({"name": "phoenix_supervisor_health", "description": "v18 #166: Probe all 7 stack services (:8765/:8766/:8767/:8888 + WSL2 :9222/:8768/:8769) with latency.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "phoenix_ensure_service", "description": "v18 #167: Ensure a named local service is running with 0ms flash (hajjbotd/hajjbot-bloodd/web-panel/searxng-hydra).", "inputSchema": {"type": "object", "properties": {"service": {"type": "string"}}}}),
        json!({"name": "phoenix_reap_stale_locks", "description": "v18 #168: Reap stale locks belonging to previous OS boot epochs (Blood #63 policy).", "inputSchema": {"type": "object", "properties": {"boot_uuid": {"type": "string", "default": "current"}}}}),
        json!({"name": "phoenix_simulate_power_loss", "description": "v18 #169: Isolated dry-run simulation of dirty power-loss A/B slot recovery & Boot DAG check.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "phoenix_dag_verify", "description": "v18 #170: Verify petgraph 4-wave Cold-Boot DAG is strictly acyclic and list all nodes.", "inputSchema": {"type": "object", "properties": {}}}),

        // --- PLAN 2: v18.5 OTONOM SELF-HEALING EVOLVER OS (#171..#180) ---
        json!({"name": "evolver_run_pulse", "description": "v18.5 #171: Execute 0-LLM-token 15-minute autonomous self-healing pulse (anomalies, 21-agent scorecards, bandit).", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "evolver_agent_scorecards", "description": "v18.5 #172: Compute live 0..100 health & efficiency scorecards for all 21 OpenCode agents.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "evolver_scan_anomalies", "description": "v18.5 #173: Run EWMA/Z-score proactive anomaly scan across RAM, Disk, eligible_tr, HTTP 429 and outbox.", "inputSchema": {"type": "object", "properties": {"stack_ram_mb": {"type": "number", "default": 490.0}, "project_disk_mb": {"type": "number", "default": 310.0}, "eligible_tr": {"type": "integer", "default": 25}, "rate429_pct": {"type": "number", "default": 5.0}, "outbox_pending": {"type": "integer", "default": 0}}}}),
        json!({"name": "evolver_bandit_rank", "description": "v18.5 #174: Rank discovery channels (SearXNG, Blood Browser, fcb, Telegram, YouTube, Social) via UCB1 Bandit.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "evolver_work_orders", "description": "v18.5 #175: Read Antigravity 5-hour autonomous root-engineering work orders queue.", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 15}}}}),
        json!({"name": "evolver_canary_safety_check", "description": "v18.5 #176: Validate an autonomous patch proposal against Blood #68 Red-Line Safety Guard (r16, ADHAM, 100% QA, backups>=7).", "inputSchema": {"type": "object", "properties": {"title": {"type": "string", "default": "canary-check"}, "violates_r16": {"type": "boolean", "default": false}, "touches_personal_files": {"type": "boolean", "default": false}, "violates_adham_zero_mask": {"type": "boolean", "default": false}, "qa_passed": {"type": "integer", "default": 380}, "qa_total": {"type": "integer", "default": 380}, "backups_remaining": {"type": "integer", "default": 7}}}}),
        json!({"name": "evolver_postmortem_record", "description": "v18.5 #177: Record a root-cause postmortem entry into persistent self-learning memory.", "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}, "root_cause": {"type": "string"}, "fix": {"type": "string"}}}}),
        json!({"name": "evolver_postmortem_search", "description": "v18.5 #178: Search persistent postmortem memory to avoid repeating past mistakes.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string", "default": ""}, "limit": {"type": "integer", "default": 10}}}}),
        json!({"name": "evolver_roi_summary", "description": "v18.5 #179: Read self-evolution ledger count, safety guard & thrash-breaker status.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "evolver_wasm_14_eval", "description": "v19 #180: Live Wasmtime-31 execution of ALL 14 Blood-parity WASM Oracles (v16 #1..#8 + v19 #9..#14).", "inputSchema": {"type": "object", "properties": {}}}),

        // --- PLAN 3: v19.0 3-STAGE UNIFIED BRAIN SYNC (#181..#190) ---
        json!({"name": "brain_sync_state", "description": "v19 #181: Read canonical UNIFIED_BRAIN_STATE.json (brain_epoch, Merkle root, 21-agent ACK matrix, locked rules).", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "brain_sync_intent", "description": "v19 #182: STAGE-1 Pre-Flight Intent announcement before any Antigravity/OpenCode change (zero false alarms).", "inputSchema": {"type": "object", "properties": {"author_plane": {"type": "string", "default": "ANTIGRAVITY"}, "title": {"type": "string"}, "scope": {"type": "array", "items": {"type": "string"}}, "target_agents": {"type": "array", "items": {"type": "string"}}}}}),
        json!({"name": "brain_sync_publish", "description": "v19 #183: STAGE-2 Live Propagation (increments brain_epoch, updates UNIFIED_BRAIN_STATE & marks target agents PENDING_ACK).", "inputSchema": {"type": "object", "properties": {"sync_id": {"type": "string"}, "title": {"type": "string"}, "delta_summary": {"type": "string"}, "target_agents": {"type": "array", "items": {"type": "string"}}}}}),
        json!({"name": "brain_sync_ack", "description": "v19 #184: STAGE-3 Comprehension & Activation ACK by KOMUTAN or any OpenCode agent -> Verified3of3.", "inputSchema": {"type": "object", "properties": {"sync_id": {"type": "string"}, "agent": {"type": "string"}, "understood_summary": {"type": "string"}}}}),
        json!({"name": "brain_sync_verify_merkle", "description": "v19 #185: Verify cryptographic SHA-256 Merkle integrity of UNIFIED_BRAIN_STATE.json.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "brain_sync_compile_prompts", "description": "v19 #186: Deterministically compile live UNIFIED-BRAIN-LIVE-SYNC context blocks across all 21 OpenCode agent .md files.", "inputSchema": {"type": "object", "properties": {}}}),
        json!({"name": "brain_sync_route_impact", "description": "v19 #187: Compute exact target OpenCode agent list via Blood #72 Impact Router (KOMUTAN always included).", "inputSchema": {"type": "object", "properties": {"touches_research": {"type": "boolean", "default": false}, "touches_join": {"type": "boolean", "default": false}, "touches_adham": {"type": "boolean", "default": false}, "touches_infra": {"type": "boolean", "default": true}}}}),
        json!({"name": "brain_sync_report_to_ag", "description": "v19 #188: Reverse sync (OpenCode -> Antigravity): submit field findings, blockers or rules to Antigravity startup feed.", "inputSchema": {"type": "object", "properties": {"agent": {"type": "string"}, "kind": {"type": "string", "default": "finding"}, "summary": {"type": "string"}, "urgency": {"type": "string", "default": "P2"}}}}),
        json!({"name": "brain_sync_ag_brief", "description": "v19 #189: Antigravity instant startup brief summarizing brain_epoch + all recent OpenCode agent reports (<50ms).", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 15}}}}),
        json!({"name": "brain_sync_drift_matrix", "description": "v19 #190: Audit 21-agent epoch drift, check retired legacy calls, or force-align all 21 agents after prompt compilation.", "inputSchema": {"type": "object", "properties": {"action": {"type": "string", "default": "audit"}, "command_or_path": {"type": "string", "default": ""}, "reason": {"type": "string", "default": "prompt_compiled_live"}}}}),
    ]
}

pub fn handle_v19_trinity_tool(name: &str, args: &Value) -> Option<Result<Value>> {
    if !(name.starts_with("phoenix_") || name.starts_with("evolver_") || name.starts_with("brain_sync_")) {
        return None;
    }
    Some(dispatch(name, args))
}

fn str_array(args: &Value, key: &str) -> Vec<String> {
    args.get(key)
        .and_then(|v| v.as_array())
        .map(|arr| arr.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
        .unwrap_or_default()
}

fn dispatch(name: &str, args: &Value) -> Result<Value> {
    let root = PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups");
    match name {
        // Phoenix (#161..#170)
        "phoenix_status" => {
            let rec = recover_best_slot(&root);
            let sup = inspect_all_7_services();
            let (acyclic, nodes, _) = verify_boot_dag();
            Ok(json!({"ok": rec.ok && acyclic, "dag_acyclic": acyclic, "dag_nodes": nodes, "recovery": rec, "supervisor": sup}))
        }
        "phoenix_snapshot_now" => {
            let kind = args.get("kind").and_then(|v| v.as_str()).unwrap_or("manual_clean_freeze");
            execute_pre_shutdown_freeze(&root, kind)
        }
        "phoenix_cold_boot_run" => {
            let start = args.get("start_missing").and_then(|v| v.as_bool()).unwrap_or(false);
            Ok(serde_json::to_value(execute_cold_boot(&root, start)?)?)
        }
        "phoenix_boot_brief" => {
            let refresh = args.get("refresh").and_then(|v| v.as_bool()).unwrap_or(true);
            if refresh {
                Ok(serde_json::to_value(hydrate_world_brief(&root)?)?)
            } else {
                Ok(load_last_boot_brief(&root))
            }
        }
        "phoenix_boot_history" => {
            let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
            let items = read_boot_journal(&root, limit);
            Ok(json!({"ok": true, "count": items.len(), "entries": items}))
        }
        "phoenix_supervisor_health" => Ok(serde_json::to_value(inspect_all_7_services())?),
        "phoenix_ensure_service" => {
            let svc = args.get("service").and_then(|v| v.as_str()).unwrap_or("hajjbotd");
            ensure_service_running(&root, svc)
        }
        "phoenix_reap_stale_locks" => {
            let bu = args.get("boot_uuid").and_then(|v| v.as_str()).unwrap_or("current");
            Ok(reap_stale_locks(&root, bu))
        }
        "phoenix_simulate_power_loss" => Ok(simulate_power_loss_dry_run(&root)),
        "phoenix_dag_verify" => {
            let (acyclic, count, nodes) = verify_boot_dag();
            Ok(json!({"ok": acyclic, "dag_acyclic": acyclic, "node_count": count, "nodes": nodes}))
        }

        // Evolver (#171..#180)
        "evolver_run_pulse" => run_autonomous_pulse(&root),
        "evolver_agent_scorecards" => Ok(compute_21_agent_scorecards(&root)),
        "evolver_scan_anomalies" => {
            let ram = args.get("stack_ram_mb").and_then(|v| v.as_f64()).unwrap_or(490.0);
            let disk = args.get("project_disk_mb").and_then(|v| v.as_f64()).unwrap_or(310.0);
            let tr = args.get("eligible_tr").and_then(|v| v.as_i64()).unwrap_or(25);
            let r429 = args.get("rate429_pct").and_then(|v| v.as_f64()).unwrap_or(5.0);
            let ob = args.get("outbox_pending").and_then(|v| v.as_i64()).unwrap_or(0);
            Ok(scan_anomalies(&root, ram, disk, tr, r429, ob))
        }
        "evolver_bandit_rank" => Ok(load_and_rank_arms(&root)),
        "evolver_work_orders" => {
            let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
            Ok(list_work_orders(&root, limit))
        }
        "evolver_canary_safety_check" => {
            let p = CanaryProposal {
                title: args.get("title").and_then(|v| v.as_str()).unwrap_or("canary-check").into(),
                violates_r16: args.get("violates_r16").and_then(|v| v.as_bool()).unwrap_or(false),
                touches_personal_files: args.get("touches_personal_files").and_then(|v| v.as_bool()).unwrap_or(false),
                violates_adham_zero_mask: args.get("violates_adham_zero_mask").and_then(|v| v.as_bool()).unwrap_or(false),
                qa_passed: args.get("qa_passed").and_then(|v| v.as_i64()).unwrap_or(380),
                qa_total: args.get("qa_total").and_then(|v| v.as_i64()).unwrap_or(380),
                backups_remaining: args.get("backups_remaining").and_then(|v| v.as_i64()).unwrap_or(7),
            };
            Ok(evaluate_canary_safety(&p))
        }
        "evolver_postmortem_record" => {
            let t = args.get("title").and_then(|v| v.as_str()).unwrap_or("event");
            let rc = args.get("root_cause").and_then(|v| v.as_str()).unwrap_or("");
            let fx = args.get("fix").and_then(|v| v.as_str()).unwrap_or("");
            Ok(record_postmortem(&root, t, rc, fx))
        }
        "evolver_postmortem_search" => {
            let q = args.get("query").and_then(|v| v.as_str()).unwrap_or("");
            let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(10) as usize;
            Ok(search_postmortems(&root, q, limit))
        }
        "evolver_roi_summary" => Ok(roi_summary(&root)),
        "evolver_wasm_14_eval" => Ok(serde_json::to_value(eval_all_14_blood_oracles()?)?),

        // 3-Stage Brain Sync (#181..#190)
        "brain_sync_state" => Ok(serde_json::to_value(load_or_init_brain(&root))?),
        "brain_sync_intent" => {
            let plane = args.get("author_plane").and_then(|v| v.as_str()).unwrap_or("ANTIGRAVITY");
            let title = args.get("title").and_then(|v| v.as_str()).unwrap_or("maintenance");
            let scope = str_array(args, "scope");
            let targets = str_array(args, "target_agents");
            Ok(serde_json::to_value(stage1_intent(&root, plane, title, scope, targets)?)?)
        }
        "brain_sync_publish" => {
            let sid = args.get("sync_id").and_then(|v| v.as_str());
            let title = args.get("title").and_then(|v| v.as_str()).unwrap_or("update");
            let delta = args.get("delta_summary").and_then(|v| v.as_str()).unwrap_or("");
            let targets = str_array(args, "target_agents");
            Ok(serde_json::to_value(stage2_publish(&root, sid, title, delta, targets)?)?)
        }
        "brain_sync_ack" => {
            let sid = args.get("sync_id").and_then(|v| v.as_str()).unwrap_or("");
            let agent = args.get("agent").and_then(|v| v.as_str()).unwrap_or("komutan");
            let sum = args.get("understood_summary").and_then(|v| v.as_str()).unwrap_or("ack");
            stage3_ack(&root, sid, agent, sum)
        }
        "brain_sync_verify_merkle" => Ok(verify_brain_merkle(&root)),
        "brain_sync_compile_prompts" => compile_all_21_agent_prompts(&root),
        "brain_sync_route_impact" => {
            let res = args.get("touches_research").and_then(|v| v.as_bool()).unwrap_or(false);
            let join = args.get("touches_join").and_then(|v| v.as_bool()).unwrap_or(false);
            let adham = args.get("touches_adham").and_then(|v| v.as_bool()).unwrap_or(false);
            let infra = args.get("touches_infra").and_then(|v| v.as_bool()).unwrap_or(true);
            let targets = route_target_agents(res, join, adham, infra);
            Ok(json!({"ok": true, "target_count": targets.len(), "target_agents": targets}))
        }
        "brain_sync_report_to_ag" => {
            let agent = args.get("agent").and_then(|v| v.as_str()).unwrap_or("komutan");
            let kind = args.get("kind").and_then(|v| v.as_str()).unwrap_or("finding");
            let sum = args.get("summary").and_then(|v| v.as_str()).unwrap_or("");
            let urg = args.get("urgency").and_then(|v| v.as_str()).unwrap_or("P2");
            Ok(report_opencode_to_antigravity(&root, agent, kind, sum, urg))
        }
        "brain_sync_ag_brief" => {
            let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
            Ok(antigravity_startup_brief(&root, limit))
        }
        "brain_sync_drift_matrix" => {
            let act = args.get("action").and_then(|v| v.as_str()).unwrap_or("audit");
            match act {
                "legacy_check" => Ok(check_legacy_call(args.get("command_or_path").and_then(|v| v.as_str()).unwrap_or(""))),
                "force_align" => Ok(force_align_all_agents(&root, args.get("reason").and_then(|v| v.as_str()).unwrap_or("aligned"))),
                _ => Ok(audit_drift_matrix(&root)),
            }
        }
        _ => Ok(json!({"ok": false, "error": format!("unknown_v19_tool:{name}")})),
    }
}
