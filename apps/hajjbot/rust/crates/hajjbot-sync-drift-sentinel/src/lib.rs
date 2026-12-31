//! Crate #93 (v19.0.0): 21-Agent Sync-Drift Sentinel & Retired Legacy Call Blocker.
use chrono::Utc;
use hajjbot_brain_sync::{load_or_init_brain, save_brain};
use serde_json::{Value, json};
use std::path::Path;

pub fn check_legacy_call(command_or_path: &str) -> Value {
    let low = command_or_path.to_lowercase();
    let rules = [
        ("browse-doctor.ps1", "bin\\hajjbot-phoenix.exe / hajjbot_bloodd :8767"),
        ("hajjbot-supervisor.ps1", "bin\\hajjbot-phoenix.exe --cold-boot"),
        ("comptia_bridge", "Çok-kanallı WhatsApp (LINK / HajjBot · Durum / ADHAM AI AGENT)"),
        ("run-web-panel.ps1", "pythonw scripts\\run_webpanel_silent.pyw"),
        ("qa-v8.ps1", "scripts\\qa-v175-clean-silent.ps1 + qa-v190-brain-sync.ps1"),
        ("qa-v9.ps1", "scripts\\qa-v175-clean-silent.ps1"),
        ("qa-v10.ps1", "scripts\\qa-v175-clean-silent.ps1"),
    ];
    for (bad, replacement) in rules {
        if low.contains(bad) {
            return json!({
                "ok": false,
                "blocked": true,
                "retired_pattern": bad,
                "use_instead": replacement,
            });
        }
    }
    json!({"ok": true, "blocked": false})
}

pub fn audit_drift_matrix(root: &Path) -> Value {
    let st = load_or_init_brain(root);
    let mut synced = 0usize;
    let mut drifting = Vec::new();
    for (agent, info) in &st.agent_sync_matrix {
        if info.last_ack_epoch >= st.brain_epoch {
            synced += 1;
        } else {
            drifting.push(json!({
                "agent": agent,
                "agent_epoch": info.last_ack_epoch,
                "brain_epoch": st.brain_epoch,
                "drift": st.brain_epoch.saturating_sub(info.last_ack_epoch),
                "status": info.status,
            }));
        }
    }
    json!({
        "ok": true,
        "brain_epoch": st.brain_epoch,
        "total_agents": st.agent_sync_matrix.len(),
        "synced_agents": synced,
        "drifting_count": drifting.len(),
        "drifting": drifting,
        "zero_drift": drifting.is_empty(),
        "audited_at": Utc::now().to_rfc3339(),
    })
}

pub fn force_align_all_agents(root: &Path, reason: &str) -> Value {
    let mut st = load_or_init_brain(root);
    let epoch = st.brain_epoch;
    let now = Utc::now().to_rfc3339();
    for info in st.agent_sync_matrix.values_mut() {
        info.last_ack_epoch = epoch;
        info.last_ack_at = Some(now.clone());
        info.status = "SYNCED".into();
    }
    st.last_opencode_action = format!("[FORCE-ALIGN epoch #{epoch}] {reason}");
    let _ = save_brain(root, &mut st);
    json!({
        "ok": true,
        "aligned_epoch": epoch,
        "agents_aligned": st.agent_sync_matrix.len(),
        "reason": reason,
    })
}
