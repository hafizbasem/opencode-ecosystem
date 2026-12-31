//! Crate #90 (v19.0.0): Single Source of Truth UNIFIED_BRAIN_STATE & Mandatory 3-Stage Sync Engine.
use anyhow::Result;
use chrono::Utc;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentAckState {
    pub last_ack_epoch: u64,
    pub last_ack_at: Option<String>,
    pub last_sync_id: Option<String>,
    pub status: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SyncRecord {
    pub sync_id: String,
    pub epoch: u64,
    pub stage: String, // Stage1Intent | Stage2Propagated | Stage3AckPending | Verified3of3 | EscalatedDrift
    pub author_plane: String,
    pub title: String,
    pub scope: Vec<String>,
    pub target_agents: Vec<String>,
    pub acked_agents: Vec<String>,
    pub delta_summary: String,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UnifiedBrainState {
    pub version: String,
    pub brain_epoch: u64,
    pub merkle_root: String,
    pub updated_at: String,
    pub last_antigravity_action: String,
    pub last_opencode_action: String,
    pub active_services: Vec<String>,
    pub retired_forbidden_legacy: Vec<String>,
    pub permanent_rules_locked: Vec<String>,
    pub agent_sync_matrix: BTreeMap<String, AgentAckState>,
    pub recent_syncs: Vec<SyncRecord>,
}

pub fn brain_state_path(root: &Path) -> PathBuf {
    root.join("data").join("UNIFIED_BRAIN_STATE.json")
}

fn sha256_hex(bytes: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(bytes);
    format!("{:x}", h.finalize())
}

fn discover_21_agents(root: &Path) -> Vec<String> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir(root.join(".opencode").join("agents")) {
        for e in rd.flatten() {
            let p = e.path();
            if p.extension().and_then(|x| x.to_str()) == Some("md") {
                if let Some(stem) = p.file_stem().and_then(|x| x.to_str()) {
                    out.push(stem.to_string());
                }
            }
        }
    }
    out.sort();
    out
}

pub fn load_or_init_brain(root: &Path) -> UnifiedBrainState {
    let p = brain_state_path(root);
    if let Ok(raw) = fs::read_to_string(&p) {
        if let Ok(mut st) = serde_json::from_str::<UnifiedBrainState>(&raw) {
            for a in discover_21_agents(root) {
                st.agent_sync_matrix.entry(a).or_insert(AgentAckState {
                    last_ack_epoch: st.brain_epoch,
                    last_ack_at: None,
                    last_sync_id: None,
                    status: "INITIALIZED".into(),
                });
            }
            return st;
        }
    }
    let mut matrix = BTreeMap::new();
    for a in discover_21_agents(root) {
        matrix.insert(a, AgentAckState {
            last_ack_epoch: 1,
            last_ack_at: Some(Utc::now().to_rfc3339()),
            last_sync_id: Some("SYNC-INIT-v19".into()),
            status: "SYNCED".into(),
        });
    }
    let mut st = UnifiedBrainState {
        version: "19.0.0".into(),
        brain_epoch: 1,
        merkle_root: String::new(),
        updated_at: Utc::now().to_rfc3339(),
        last_antigravity_action: "v19.0.0 Phoenix + Evolver + 3-Stage Unified Brain Sync initialized".into(),
        last_opencode_action: "21-agent fleet active under ONE-ROOT BLOOD-FIRST".into(),
        active_services: vec![
            "hajjbotd:8766 (93 Rust crates, 14 WASM, 190 MCP)".into(),
            "hajjbot-bloodd:8767 (Live Deck + 9-Platform Account Vault + WSL2 MAX proxy)".into(),
            "web-panel:8765 (pythonw zero-flash)".into(),
            "searxng-hydra:8888 (local zero-CAPTCHA search)".into(),
            "phoenix-boot:bin/hajjbot-phoenix.exe (0ms flash cold-boot + shutdown freeze)".into(),
        ],
        retired_forbidden_legacy: vec![
            "scripts/browse-doctor.ps1".into(),
            "scripts/hajjbot-supervisor.ps1".into(),
            "scripts/comptia_bridge_code.js".into(),
            "scripts/comptia_bridge_loader.js".into(),
            "scripts/qa-v4..v115.ps1".into(),
            "scripts/run-web-panel.ps1".into(),
        ],
        permanent_rules_locked: vec![
            "r16-strict-v1: Antigravity=Infra/Engineering, OpenCode=21-Agent Execution".into(),
            "Permanent WA Bot Phone: +90 553 174 46 17 (Chrome wa-main bridge)".into(),
            "ADHAM VIP: 0 masking, 0 PNG generation, 0 sample data, 1 offer = 1 message, 100% Arabic".into(),
            "Zero-Flash: CREATE_NO_WINDOW + silent-exec.exe + pythonw.exe".into(),
            "Mandatory 3-Stage Brain Sync: Stage1Intent -> Stage2Propagated -> Stage3Ack".into(),
        ],
        agent_sync_matrix: matrix,
        recent_syncs: vec![],
    };
    st.merkle_root = compute_brain_merkle(&st);
    let _ = save_brain(root, &mut st);
    st
}

pub fn compute_brain_merkle(st: &UnifiedBrainState) -> String {
    let mut c = st.clone();
    c.merkle_root.clear();
    sha256_hex(&serde_json::to_vec(&c).unwrap_or_default())
}

pub fn save_brain(root: &Path, st: &mut UnifiedBrainState) -> Result<()> {
    st.updated_at = Utc::now().to_rfc3339();
    st.merkle_root = compute_brain_merkle(st);
    let p = brain_state_path(root);
    if let Some(par) = p.parent() { fs::create_dir_all(par)?; }
    let tmp = p.with_extension("json.tmp");
    fs::write(&tmp, serde_json::to_vec_pretty(st)?)?;
    fs::rename(&tmp, &p)?;
    Ok(())
}

fn append_sync_ledger(root: &Path, ev: &Value) {
    let p = root.join("data").join("brain_sync_ledger.jsonl");
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(p) {
        let _ = writeln!(f, "{}", ev);
    }
}

pub fn stage1_intent(root: &Path, author_plane: &str, title: &str, scope: Vec<String>, target_agents: Vec<String>) -> Result<SyncRecord> {
    let mut st = load_or_init_brain(root);
    let sync_id = format!("SYNC-{}", &Uuid::new_v4().to_string()[..8].to_uppercase());
    let now = Utc::now().to_rfc3339();
    let targets = if target_agents.is_empty() { vec!["komutan".into()] } else { target_agents };
    let rec = SyncRecord {
        sync_id: sync_id.clone(),
        epoch: st.brain_epoch + 1,
        stage: "Stage1Intent".into(),
        author_plane: author_plane.into(),
        title: title.into(),
        scope,
        target_agents: targets,
        acked_agents: vec![],
        delta_summary: format!("Pre-flight maintenance/change intent: {title}"),
        created_at: now.clone(),
        updated_at: now,
    };
    st.recent_syncs.insert(0, rec.clone());
    st.recent_syncs.truncate(30);
    save_brain(root, &mut st)?;
    append_sync_ledger(root, &json!({"event": "STAGE1_INTENT", "record": rec}));
    Ok(rec)
}

pub fn stage2_publish(root: &Path, sync_id: Option<&str>, title: &str, delta_summary: &str, target_agents: Vec<String>) -> Result<SyncRecord> {
    let mut st = load_or_init_brain(root);
    st.brain_epoch += 1;
    let epoch = st.brain_epoch;
    let now = Utc::now().to_rfc3339();
    st.last_antigravity_action = format!("[epoch #{epoch}] {title}: {delta_summary}");

    let rec = if let Some(sid) = sync_id.and_then(|id| st.recent_syncs.iter_mut().find(|r| r.sync_id == id)) {
        sid.epoch = epoch;
        sid.stage = "Stage3AckPending".into();
        sid.delta_summary = delta_summary.into();
        sid.updated_at = now;
        if !target_agents.is_empty() { sid.target_agents = target_agents; }
        sid.clone()
    } else {
        let sid = format!("SYNC-{}", &Uuid::new_v4().to_string()[..8].to_uppercase());
        let targets = if target_agents.is_empty() { vec!["komutan".into()] } else { target_agents };
        let r = SyncRecord {
            sync_id: sid,
            epoch,
            stage: "Stage3AckPending".into(),
            author_plane: "ANTIGRAVITY".into(),
            title: title.into(),
            scope: vec!["unified_stack".into()],
            target_agents: targets,
            acked_agents: vec![],
            delta_summary: delta_summary.into(),
            created_at: now.clone(),
            updated_at: now,
        };
        st.recent_syncs.insert(0, r.clone());
        st.recent_syncs.truncate(30);
        r
    };

    for t in &rec.target_agents {
        st.agent_sync_matrix.entry(t.clone()).and_modify(|e| {
            if e.last_ack_epoch < epoch { e.status = "PENDING_ACK".into(); }
        }).or_insert(AgentAckState {
            last_ack_epoch: epoch.saturating_sub(1),
            last_ack_at: None,
            last_sync_id: Some(rec.sync_id.clone()),
            status: "PENDING_ACK".into(),
        });
    }

    save_brain(root, &mut st)?;
    append_sync_ledger(root, &json!({"event": "STAGE2_PROPAGATED", "epoch": epoch, "record": rec}));
    Ok(rec)
}

pub fn stage3_ack(root: &Path, sync_id: &str, agent: &str, understood_summary: &str) -> Result<Value> {
    let mut st = load_or_init_brain(root);
    let now = Utc::now().to_rfc3339();
    let epoch = st.brain_epoch;
    let mut matched_stage = "Verified3of3".to_string();

    if let Some(rec) = st.recent_syncs.iter_mut().find(|r| r.sync_id == sync_id) {
        if !rec.acked_agents.iter().any(|a| a.eq_ignore_ascii_case(agent)) {
            rec.acked_agents.push(agent.to_string());
        }
        let all_acked = rec.target_agents.iter().all(|t| rec.acked_agents.iter().any(|a| a.eq_ignore_ascii_case(t)));
        rec.stage = if all_acked { "Verified3of3".into() } else { "Stage3AckPending".into() };
        rec.updated_at = now.clone();
        matched_stage = rec.stage.clone();
    }

    st.agent_sync_matrix.insert(agent.to_string(), AgentAckState {
        last_ack_epoch: epoch,
        last_ack_at: Some(now.clone()),
        last_sync_id: Some(sync_id.into()),
        status: "SYNCED".into(),
    });
    st.last_opencode_action = format!("[ACK {sync_id}] {agent}: {understood_summary}");
    save_brain(root, &mut st)?;
    append_sync_ledger(root, &json!({"event": "STAGE3_ACK", "sync_id": sync_id, "agent": agent, "stage": matched_stage, "understood": understood_summary}));
    Ok(json!({
        "ok": true,
        "sync_id": sync_id,
        "agent": agent,
        "brain_epoch": epoch,
        "stage": matched_stage,
        "merkle_root": st.merkle_root,
    }))
}

pub fn verify_brain_merkle(root: &Path) -> Value {
    let st = load_or_init_brain(root);
    let recomputed = compute_brain_merkle(&st);
    json!({
        "ok": recomputed == st.merkle_root,
        "brain_epoch": st.brain_epoch,
        "merkle_root": st.merkle_root,
        "agents_tracked": st.agent_sync_matrix.len(),
        "recent_syncs": st.recent_syncs.len(),
    })
}
