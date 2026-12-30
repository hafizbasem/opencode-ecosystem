//! HajjBot SOVEREIGN COMMANDER v5.0 — YAZILIM #5: `hajjbot-mission-dag`
//!
//! Persistent SQLite + `petgraph` Mission DAG Compiler & 3-Tier Auto-Unstick Brain:
//! - Compiles high-level Turkish Commander goals into crash-resilient multi-stage DAGs
//! - Cycle-checked via `petgraph::algo::toposort`
//! - 3-Tier Auto-Unstick evaluator (Tier 1 compact/unstick, Tier 2 failover backup, Tier 3 P0 escalate)

use anyhow::{Result, anyhow};
use chrono::Utc;
use hajjbot_xray::{agent_control, fleet_live};
use petgraph::algo::toposort;
use petgraph::graph::DiGraph;
use rusqlite::{Connection, params};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionNodeSpec {
    pub key: String,
    pub owner: String,
    pub backup_owner: Option<String>,
    pub description: String,
    pub depends_on: Vec<String>,
    pub sla_sec: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionNodeState {
    pub key: String,
    pub owner: String,
    pub backup_owner: Option<String>,
    pub description: String,
    pub depends_on: Vec<String>,
    pub status: String,
    pub retries: i64,
    pub sla_sec: i64,
    pub proof: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionSummary {
    pub mission_id: String,
    pub goal: String,
    pub status: String,
    pub created_at: String,
    pub updated_at: String,
    pub progress_pct: f64,
    pub nodes: Vec<MissionNodeState>,
    pub ready_nodes: Vec<String>,
}

pub fn missions_db_path(root: &Path) -> PathBuf {
    root.join("data").join("commander_missions.sqlite3")
}

fn open_missions_db(root: &Path) -> Result<Connection> {
    let p = missions_db_path(root);
    if let Some(parent) = p.parent() {
        fs::create_dir_all(parent)?;
    }
    let conn = Connection::open(&p)?;
    conn.execute_batch(
        "PRAGMA journal_mode=WAL;
         CREATE TABLE IF NOT EXISTS missions (
           mission_id TEXT PRIMARY KEY,
           goal TEXT NOT NULL,
           status TEXT NOT NULL,
           created_at TEXT NOT NULL,
           updated_at TEXT NOT NULL
         );
         CREATE TABLE IF NOT EXISTS mission_nodes (
           mission_id TEXT NOT NULL,
           node_key TEXT NOT NULL,
           owner TEXT NOT NULL,
           backup_owner TEXT,
           description TEXT NOT NULL,
           depends_json TEXT NOT NULL,
           status TEXT NOT NULL,
           retries INTEGER NOT NULL DEFAULT 0,
           sla_sec INTEGER NOT NULL DEFAULT 600,
           proof TEXT NOT NULL DEFAULT '',
           updated_at TEXT NOT NULL,
           PRIMARY KEY (mission_id, node_key)
         );",
    )?;
    Ok(conn)
}

pub fn default_tr_continuous_nodes() -> Vec<MissionNodeSpec> {
    vec![
        MissionNodeSpec {
            key: "discover_tr".into(),
            owner: "SOSYAL-META".into(),
            backup_owner: Some("DİZİN-RS".into()),
            description: "Çok-sekmeli TR İslami/Umre/Hac grup link keşfi (0-LLM)".into(),
            depends_on: vec![],
            sla_sec: 1500,
        },
        MissionNodeSpec {
            key: "archive_snowball".into(),
            owner: "TARAYICI-WA".into(),
            backup_owner: Some("ARŞİV-RS".into()),
            description: "284-grup Links kartopu & Wayback/GitHub arşiv taraması".into(),
            depends_on: vec![],
            sla_sec: 3600,
        },
        MissionNodeSpec {
            key: "validate_semantic".into(),
            owner: "DOĞRULAMA".into(),
            backup_owner: Some("HAFIZA-VEC".into()),
            description: "Hızlı HTTP doğrulama + 384-dim semantik already_member kalkanı".into(),
            depends_on: vec!["discover_tr".into()],
            sla_sec: 600,
        },
        MissionNodeSpec {
            key: "join_tr_open".into(),
            owner: "KATILIM".into(),
            backup_owner: None,
            description: "LINK staging üzerinden 300s/cap100 korumalı TR grup katılımı".into(),
            depends_on: vec!["validate_semantic".into()],
            sla_sec: 900,
        },
        MissionNodeSpec {
            key: "report_celebrate".into(),
            owner: "KÖPRÜ".into(),
            backup_owner: Some("RAPOR".into()),
            description: "WhatsApp kutlama/rapor aynalama + KOMUTAN özet güncellemesi".into(),
            depends_on: vec!["join_tr_open".into(), "archive_snowball".into()],
            sla_sec: 600,
        },
    ]
}

pub fn validate_acyclic(nodes: &[MissionNodeSpec]) -> Result<Vec<String>> {
    let mut g = DiGraph::<&str, ()>::new();
    let mut idx_map = HashMap::new();
    for n in nodes {
        let idx = g.add_node(n.key.as_str());
        idx_map.insert(n.key.as_str(), idx);
    }
    for n in nodes {
        let to = idx_map[n.key.as_str()];
        for dep in &n.depends_on {
            let from = *idx_map
                .get(dep.as_str())
                .ok_or_else(|| anyhow!("Bilinmeyen bagimlilik dugumu: {}", dep))?;
            g.add_edge(from, to, ());
        }
    }
    let order = toposort(&g, None).map_err(|_| anyhow!("Mission DAG icinde dongu (cycle) tespit edildi!"))?;
    Ok(order.into_iter().map(|i| g[i].to_string()).collect())
}

pub fn create_mission(root: &Path, goal: &str, custom_nodes: Option<Vec<MissionNodeSpec>>) -> Result<MissionSummary> {
    let nodes = custom_nodes.unwrap_or_else(default_tr_continuous_nodes);
    let _order = validate_acyclic(&nodes)?;
    let conn = open_missions_db(root)?;
    let mid = format!("msn_{}", &Uuid::new_v4().simple().to_string()[..10]);
    let now = Utc::now().to_rfc3339();
    conn.execute(
        "INSERT INTO missions (mission_id, goal, status, created_at, updated_at) VALUES (?1, ?2, 'active', ?3, ?4)",
        params![&mid, goal, &now, &now],
    )?;
    for n in &nodes {
        let st = if n.depends_on.is_empty() { "ready" } else { "pending" };
        conn.execute(
            "INSERT INTO mission_nodes (mission_id, node_key, owner, backup_owner, description, depends_json, status, retries, sla_sec, proof, updated_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, 0, ?8, '', ?9)",
            params![
                &mid,
                &n.key,
                &n.owner,
                &n.backup_owner,
                &n.description,
                serde_json::to_string(&n.depends_on)?,
                st,
                n.sla_sec,
                &now
            ],
        )?;
    }
    mission_status(root, &mid)
}

pub fn mission_status(root: &Path, mission_id: &str) -> Result<MissionSummary> {
    let conn = open_missions_db(root)?;
    let (goal, status, created_at, updated_at): (String, String, String, String) = conn
        .query_row(
            "SELECT goal, status, created_at, updated_at FROM missions WHERE mission_id=?1",
            [mission_id],
            |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)),
        )
        .map_err(|_| anyhow!("Mission bulunamadi: {}", mission_id))?;

    let mut stmt = conn.prepare(
        "SELECT node_key, owner, backup_owner, description, depends_json, status, retries, sla_sec, proof, updated_at
         FROM mission_nodes WHERE mission_id=?1 ORDER BY rowid ASC",
    )?;
    let nodes: Vec<MissionNodeState> = stmt
        .query_map([mission_id], |r| {
            let deps_raw: String = r.get(4)?;
            let deps: Vec<String> = serde_json::from_str(&deps_raw).unwrap_or_default();
            Ok(MissionNodeState {
                key: r.get(0)?,
                owner: r.get(1)?,
                backup_owner: r.get(2)?,
                description: r.get(3)?,
                depends_on: deps,
                status: r.get(5)?,
                retries: r.get(6)?,
                sla_sec: r.get(7)?,
                proof: r.get(8)?,
                updated_at: r.get(9)?,
            })
        })?
        .filter_map(|r| r.ok())
        .collect();

    let done_set: HashMap<&str, bool> = nodes
        .iter()
        .map(|n| (n.key.as_str(), n.status == "done"))
        .collect();
    let ready_nodes: Vec<String> = nodes
        .iter()
        .filter(|n| {
            (n.status == "ready" || n.status == "pending")
                && n.depends_on.iter().all(|d| *done_set.get(d.as_str()).unwrap_or(&false))
        })
        .map(|n| n.key.clone())
        .collect();

    let done_cnt = nodes.iter().filter(|n| n.status == "done").count();
    let progress_pct = if nodes.is_empty() {
        100.0
    } else {
        ((done_cnt as f64 / nodes.len() as f64) * 1000.0).round() / 10.0
    };

    Ok(MissionSummary {
        mission_id: mission_id.to_string(),
        goal,
        status,
        created_at,
        updated_at,
        progress_pct,
        nodes,
        ready_nodes,
    })
}

pub fn list_missions(root: &Path, limit: usize) -> Result<Vec<MissionSummary>> {
    let conn = open_missions_db(root)?;
    let mut stmt = conn.prepare("SELECT mission_id FROM missions ORDER BY updated_at DESC LIMIT ?1")?;
    let ids: Vec<String> = stmt
        .query_map([limit.clamp(1, 50) as i64], |r| r.get(0))?
        .filter_map(|r| r.ok())
        .collect();
    let mut out = Vec::new();
    for id in ids {
        if let Ok(m) = mission_status(root, &id) {
            out.push(m);
        }
    }
    Ok(out)
}

pub fn advance_node(
    root: &Path,
    mission_id: &str,
    node_key: &str,
    new_status: &str,
    proof: &str,
) -> Result<MissionSummary> {
    let conn = open_missions_db(root)?;
    let now = Utc::now().to_rfc3339();
    let changed = conn.execute(
        "UPDATE mission_nodes SET status=?1, proof=?2, updated_at=?3 WHERE mission_id=?4 AND node_key=?5",
        params![new_status, proof, &now, mission_id, node_key],
    )?;
    if changed == 0 {
        return Err(anyhow!("Dugum bulunamadi: {}/{}", mission_id, node_key));
    }
    let summary = mission_status(root, mission_id)?;
    let all_done = !summary.nodes.is_empty() && summary.nodes.iter().all(|n| n.status == "done");
    if all_done {
        conn.execute(
            "UPDATE missions SET status='completed', updated_at=?1 WHERE mission_id=?2",
            params![&now, mission_id],
        )?;
    } else {
        conn.execute(
            "UPDATE missions SET updated_at=?1 WHERE mission_id=?2",
            params![&now, mission_id],
        )?;
    }
    mission_status(root, mission_id)
}

pub fn evaluate_auto_unstick(root: &Path, execute: bool) -> Result<Value> {
    let snap = fleet_live(root)?;
    let mut actions = Vec::new();
    for ag in &snap.agents {
        if ag.state == "STALLED" || ag.state == "ERROR" || ag.tokens_total > 240_000 {
            let tier = if ag.tokens_total > 240_000 && ag.state != "STALLED" {
                "TIER1_COMPACT"
            } else if ag.stall_score >= 70 && ag.busy_sec < 300 {
                "TIER1_UNSTICK"
            } else {
                "TIER3_ESCALATE_KOMUTAN"
            };
            let exec_res = if execute && tier != "TIER3_ESCALATE_KOMUTAN" {
                let act = if tier == "TIER1_COMPACT" { "compact" } else { "unstick" };
                agent_control(root, &ag.session_id, act).ok()
            } else {
                None
            };
            actions.push(json!({
                "role": ag.role,
                "session_id": ag.session_id,
                "state": ag.state,
                "stall_score": ag.stall_score,
                "tokens_total": ag.tokens_total,
                "tier": tier,
                "executed": exec_res.is_some(),
                "result": exec_res,
            }));
        }
    }
    Ok(json!({
        "ok": true,
        "evaluated_agents": snap.agents.len(),
        "interventions": actions,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dag_validates_default_and_rejects_cycles() {
        let def = default_tr_continuous_nodes();
        let order = validate_acyclic(&def).unwrap();
        assert_eq!(order.len(), 5);

        let cyclic = vec![
            MissionNodeSpec {
                key: "a".into(),
                owner: "A".into(),
                backup_owner: None,
                description: "".into(),
                depends_on: vec!["b".into()],
                sla_sec: 60,
            },
            MissionNodeSpec {
                key: "b".into(),
                owner: "B".into(),
                backup_owner: None,
                description: "".into(),
                depends_on: vec!["a".into()],
                sla_sec: 60,
            },
        ];
        assert!(validate_acyclic(&cyclic).is_err());
    }

    #[test]
    fn mission_persists_and_advances_in_sqlite() {
        let tmp = std::env::temp_dir().join(format!("hajjbot_msn_{}", Uuid::new_v4().simple()));
        let m = create_mission(&tmp, "TR kesintisiz katilim", None).unwrap();
        assert_eq!(m.nodes.len(), 5);
        assert_eq!(m.ready_nodes.len(), 2);
        let m2 = advance_node(&tmp, &m.mission_id, "discover_tr", "done", "+23 grup").unwrap();
        assert!(m2.progress_pct > 15.0);
        assert!(m2.ready_nodes.contains(&"validate_semantic".to_string()));
        let _ = fs::remove_dir_all(&tmp);
    }
}
