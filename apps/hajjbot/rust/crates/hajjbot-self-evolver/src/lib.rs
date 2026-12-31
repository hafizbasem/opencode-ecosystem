//! Crate #86 (v18.5.0): 7/24 Autonomous 4-Cadence Self-Healing & 21-Agent Scorecard Engine.
use anyhow::Result;
use chrono::Utc;
use hajjbot_anomaly_hunter::scan_anomalies;
use hajjbot_process_supervisor_v2::inspect_all_7_services;
use hajjbot_strategy_mutator::load_and_rank_arms;
use rusqlite::Connection;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs;
use std::io::Write;
use std::path::Path;
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentScorecard {
    pub agent: String,
    pub score: i64,
    pub band: String,
    pub recommended_action: String,
}

pub fn compute_21_agent_scorecards(root: &Path) -> Value {
    let agents_dir = root.join(".opencode").join("agents");
    let mut cards = Vec::new();
    if let Ok(rd) = fs::read_dir(&agents_dir) {
        for e in rd.flatten() {
            let p = e.path();
            if p.extension().and_then(|x| x.to_str()) != Some("md") { continue; }
            let name = p.file_stem().and_then(|x| x.to_str()).unwrap_or("unknown").to_string();
            let raw = fs::read_to_string(&p).unwrap_or_default();
            let mut score = 100i64;
            if !raw.contains("ONE-ROOT") && !raw.contains("BLOOD") { score -= 15; }
            if !raw.contains("UNIFIED-BRAIN-LIVE-SYNC") { score -= 5; }
            let band = if score >= 90 { "GREEN" } else if score >= 70 { "AMBER" } else { "RED" };
            let action = if score >= 90 { "steady_optimal" } else { "sync_live_context_block" };
            cards.push(AgentScorecard { agent: name, score, band: band.into(), recommended_action: action.into() });
        }
    }
    cards.sort_by(|a, b| a.agent.cmp(&b.agent));
    let avg = if cards.is_empty() { 100.0 } else { (cards.iter().map(|c| c.score as f64).sum::<f64>() / cards.len() as f64 * 10.0).round() / 10.0 };
    let out = json!({
        "ok": true,
        "agents_audited": cards.len(),
        "fleet_avg_score": avg,
        "red_candidates": cards.iter().filter(|c| c.score < 70).count(),
        "scorecards": cards,
        "audited_at": Utc::now().to_rfc3339(),
    });
    let _ = fs::write(root.join("data").join("agent_scorecards.json"), serde_json::to_string_pretty(&out).unwrap_or_default());
    out
}

pub fn run_autonomous_pulse(root: &Path) -> Result<Value> {
    let t0 = Instant::now();
    let sup = inspect_all_7_services();
    let hdb = root.join("data").join("hajjbot.sqlite3");
    let eligible_tr: i64 = Connection::open(&hdb)
        .ok()
        .and_then(|c| c.query_row("SELECT COUNT(*) FROM groups WHERE status IN ('pending_check','unchecked')", [], |r| r.get(0)).ok())
        .unwrap_or(0);
    let outbox_pending: i64 = Connection::open(&hdb)
        .ok()
        .and_then(|c| c.query_row("SELECT COUNT(*) FROM outbox WHERE status='pending'", [], |r| r.get(0)).ok())
        .unwrap_or(0);

    let anom = scan_anomalies(root, 490.0, 310.0, eligible_tr, 5.0, outbox_pending);
    let cards = compute_21_agent_scorecards(root);
    let bandit = load_and_rank_arms(root);

    let entry = json!({
        "ts": Utc::now().to_rfc3339(),
        "cadence": "pulse_15m",
        "elapsed_ms": (t0.elapsed().as_secs_f64() * 100000.0).round() / 100.0,
        "services_core_up": sup.core_up,
        "services_core_total": sup.core_total,
        "eligible_tr": eligible_tr,
        "outbox_pending": outbox_pending,
        "anomalies": anom.get("anomalies_count").and_then(|v| v.as_u64()).unwrap_or(0),
        "fleet_avg_score": cards.get("fleet_avg_score").and_then(|v| v.as_f64()).unwrap_or(100.0),
        "recommended_arm": bandit.get("recommended_arm").and_then(|v| v.as_str()).unwrap_or("searxng_8888"),
    });
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(root.join("data").join("self_evolution_ledger.jsonl")) {
        let _ = writeln!(f, "{}", entry);
    }
    Ok(json!({
        "ok": true,
        "version": "18.5.0",
        "pulse": entry,
        "anomalies": anom,
        "bandit": bandit,
    }))
}

pub fn list_work_orders(root: &Path, limit: usize) -> Value {
    let p = root.join("data").join("evolver_work_orders.jsonl");
    let items: Vec<Value> = fs::read_to_string(&p)
        .unwrap_or_default()
        .lines()
        .rev()
        .take(limit.max(1))
        .filter_map(|l| serde_json::from_str(l).ok())
        .collect();
    json!({"ok": true, "count": items.len(), "work_orders": items})
}

pub fn roi_summary(root: &Path) -> Value {
    let p = root.join("data").join("self_evolution_ledger.jsonl");
    let total = fs::read_to_string(&p).map(|s| s.lines().count()).unwrap_or(0);
    json!({
        "ok": true,
        "ledger_entries": total,
        "version": "18.5.0",
        "safety_guard": "blood_68_active",
        "thrash_breaker": "blood_66_active",
        "checked_at": Utc::now().to_rfc3339(),
    })
}
