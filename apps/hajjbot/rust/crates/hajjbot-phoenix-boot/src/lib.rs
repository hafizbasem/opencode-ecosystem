//! Crate #82 (v18.0.0): Immortal Phoenix Cold-Boot DAG & Zero-Flash Power/Shutdown Orchestrator.
use anyhow::Result;
use chrono::Utc;
use hajjbot_process_supervisor_v2::{ensure_service_running, inspect_all_7_services, reap_stale_locks};
use hajjbot_world_hydrator::{BootBrief, hydrate_world_brief};
use hajjbot_zero_copy_checkpoint::{checkpoint_sqlite_wal, recover_best_slot, write_ab_snapshot};
use petgraph::algo::is_cyclic_directed;
use petgraph::graph::DiGraph;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::Path;
use std::time::Instant;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ColdBootResult {
    pub ok: bool,
    pub boot_uuid: String,
    pub dag_acyclic: bool,
    pub dag_nodes: usize,
    pub wave0_wal_ok: bool,
    pub wave0_reaped: Value,
    pub wave1_actions: Vec<Value>,
    pub wave3_brief: BootBrief,
    pub total_elapsed_ms: f64,
}

pub fn verify_boot_dag() -> (bool, usize, Vec<&'static str>) {
    let mut g = DiGraph::<&str, ()>::new();
    let w0 = g.add_node("wave0_sqlite_wal_and_reaper");
    let hd = g.add_node("wave1_hajjbotd_8766");
    let bd = g.add_node("wave1_bloodd_8767");
    let wp = g.add_node("wave1_webpanel_8765");
    let sx = g.add_node("wave1_searxng_8888");
    let ws = g.add_node("wave2_wsl2_max_optional");
    let hy = g.add_node("wave3_world_hydrator_brief");
    for n in [hd, bd, wp, sx] {
        g.add_edge(w0, n, ());
        g.add_edge(n, hy, ());
    }
    g.add_edge(bd, ws, ());
    g.add_edge(ws, hy, ());
    let acyclic = !is_cyclic_directed(&g);
    let nodes: Vec<&str> = g.node_weights().copied().collect();
    (acyclic, g.node_count(), nodes)
}

pub fn execute_cold_boot(root: &Path, start_missing: bool) -> Result<ColdBootResult> {
    let t0 = Instant::now();
    let boot_uuid = Uuid::new_v4().to_string();
    let (acyclic, dag_nodes, _) = verify_boot_dag();

    // Wave 0: WAL quick-check + stale lock reap
    let h_ok = checkpoint_sqlite_wal(&root.join("data").join("hajjbot.sqlite3"));
    let a_ok = checkpoint_sqlite_wal(&root.join("data").join("adham_offers.sqlite3"));
    let reaped = reap_stale_locks(root, &boot_uuid);

    // Wave 1: Ensure core 4 silent services are up
    let mut wave1_actions = Vec::new();
    if start_missing {
        for svc in ["hajjbotd", "hajjbot-bloodd", "web-panel", "searxng-hydra"] {
            match ensure_service_running(root, svc) {
                Ok(v) => wave1_actions.push(v),
                Err(e) => wave1_actions.push(json!({"ok": false, "service": svc, "error": e.to_string()})),
            }
        }
    }

    // Wave 3: World hydrate + BOOT-BRIEF
    let brief = hydrate_world_brief(root)?;

    // Record clean boot snapshot
    let sup = inspect_all_7_services();
    let active: Vec<String> = sup.services.iter().filter(|s| s.up).map(|s| s.name.clone()).collect();
    let _ = write_ab_snapshot(
        root,
        &boot_uuid,
        true,
        "cold_boot_ready",
        active,
        brief.pending_outbox.max(0) as usize,
        brief.eligible_tr.max(0) as usize,
    );

    Ok(ColdBootResult {
        ok: acyclic && h_ok && a_ok,
        boot_uuid,
        dag_acyclic: acyclic,
        dag_nodes,
        wave0_wal_ok: h_ok && a_ok,
        wave0_reaped: reaped,
        wave1_actions,
        wave3_brief: brief,
        total_elapsed_ms: (t0.elapsed().as_secs_f64() * 100000.0).round() / 100.0,
    })
}

pub fn execute_pre_shutdown_freeze(root: &Path, kind: &str) -> Result<Value> {
    let boot_uuid = Uuid::new_v4().to_string();
    let sup = inspect_all_7_services();
    let active: Vec<String> = sup.services.iter().filter(|s| s.up).map(|s| s.name.clone()).collect();
    let snap = write_ab_snapshot(root, &boot_uuid, true, kind, active, 0, 25)?;
    Ok(json!({
        "ok": snap.hajjbot_wal_ok && snap.adham_wal_ok,
        "frozen_at": snap.created_at,
        "seq": snap.seq,
        "sha256": snap.sha256,
        "kind": kind,
    }))
}

pub fn simulate_power_loss_dry_run(root: &Path) -> Value {
    let rec = recover_best_slot(root);
    let (acyclic, dag_nodes, nodes) = verify_boot_dag();
    json!({
        "ok": acyclic && rec.ok,
        "simulation": "dirty_power_loss_ab_slot_recovery",
        "dag_acyclic": acyclic,
        "dag_nodes": dag_nodes,
        "nodes": nodes,
        "recovered_slot": rec.selected_slot,
        "seq": rec.seq,
        "elapsed_ms": rec.elapsed_ms,
        "tested_at": Utc::now().to_rfc3339(),
    })
}
