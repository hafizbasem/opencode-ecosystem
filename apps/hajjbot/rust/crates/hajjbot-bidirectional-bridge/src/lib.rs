//! Crate #92 (v19.0.0): Bidirectional Antigravity <-> OpenCode Feed & Targeted Delta-Brief Router.
use chrono::Utc;
use hajjbot_brain_sync::load_or_init_brain;
use serde_json::{Value, json};
use std::fs;
use std::io::Write;
use std::path::Path;

pub fn route_target_agents(touches_research: bool, touches_join: bool, touches_adham: bool, touches_infra: bool) -> Vec<String> {
    let mut out = vec!["komutan".to_string()];
    if touches_research {
        for r in ["kasif", "radar", "hicaz", "siber", "youtube", "telegram"] { out.push(r.into()); }
    }
    if touches_join {
        for r in ["katilim", "dogrula"] { out.push(r.into()); }
    }
    if touches_adham {
        out.push("adham-vekil".into());
    }
    if touches_infra {
        for r in ["denetci", "demirci", "kopru", "nabiz"] { out.push(r.into()); }
    }
    out.sort();
    out.dedup();
    out
}

pub fn report_opencode_to_antigravity(root: &Path, agent: &str, kind: &str, summary: &str, urgency: &str) -> Value {
    let p = root.join("data").join("opencode_to_antigravity_feed.jsonl");
    let rec = json!({
        "ts": Utc::now().to_rfc3339(),
        "from_plane": "OPENCODE",
        "agent": agent,
        "kind": kind,
        "urgency": urgency,
        "summary": summary,
    });
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(&p) {
        let _ = writeln!(f, "{}", rec);
    }
    json!({"ok": true, "delivered_to_antigravity": true, "record": rec})
}

pub fn antigravity_startup_brief(root: &Path, limit: usize) -> Value {
    let st = load_or_init_brain(root);
    let p = root.join("data").join("opencode_to_antigravity_feed.jsonl");
    let feed: Vec<Value> = fs::read_to_string(&p)
        .unwrap_or_default()
        .lines()
        .rev()
        .take(limit.max(1))
        .filter_map(|l| serde_json::from_str(l).ok())
        .collect();
    json!({
        "ok": true,
        "brain_epoch": st.brain_epoch,
        "merkle_root": st.merkle_root,
        "last_antigravity_action": st.last_antigravity_action,
        "last_opencode_action": st.last_opencode_action,
        "opencode_feed_count": feed.len(),
        "opencode_recent_reports": feed,
        "recent_syncs": st.recent_syncs.iter().take(5).collect::<Vec<_>>(),
    })
}
