//! Crate #88 (v18.5.0): Safe Canary Patch Validator (Blood #68 Red-Line Guard) & Postmortem Search.
use chrono::Utc;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs;
use std::io::Write;
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CanaryProposal {
    pub title: String,
    pub violates_r16: bool,
    pub touches_personal_files: bool,
    pub violates_adham_zero_mask: bool,
    pub qa_passed: i64,
    pub qa_total: i64,
    pub backups_remaining: i64,
}

pub fn evaluate_canary_safety(p: &CanaryProposal) -> Value {
    let mut reasons = Vec::new();
    if p.violates_r16 { reasons.push("BLOCKED: violates r16-strict-v1 plane separation"); }
    if p.touches_personal_files { reasons.push("BLOCKED: touches personal user files"); }
    if p.violates_adham_zero_mask { reasons.push("BLOCKED: violates ADHAM zero-mask / zero-PNG contract"); }
    if p.qa_total <= 0 || p.qa_passed < p.qa_total { reasons.push("BLOCKED: QA suite below 100% PASS -> auto-rollback required"); }
    if p.backups_remaining < 7 { reasons.push("BLOCKED: fewer than 7 atomic backups remaining"); }
    let allowed = reasons.is_empty();
    json!({
        "ok": true,
        "allowed": allowed,
        "decision": if allowed { "ALLOW_CANARY_MERGE" } else { "REJECT_AND_ROLLBACK" },
        "reasons": reasons,
        "title": p.title,
        "evaluated_at": Utc::now().to_rfc3339(),
    })
}

pub fn record_postmortem(root: &Path, title: &str, root_cause: &str, fix: &str) -> Value {
    let p = root.join("data").join("postmortem_ledger.jsonl");
    let rec = json!({
        "ts": Utc::now().to_rfc3339(),
        "title": title,
        "root_cause": root_cause,
        "fix": fix,
    });
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(&p) {
        let _ = writeln!(f, "{}", rec);
    }
    json!({"ok": true, "recorded": rec})
}

pub fn search_postmortems(root: &Path, query: &str, limit: usize) -> Value {
    let p = root.join("data").join("postmortem_ledger.jsonl");
    let q = query.to_lowercase();
    let hits: Vec<Value> = fs::read_to_string(&p)
        .unwrap_or_default()
        .lines()
        .rev()
        .filter(|l| q.is_empty() || l.to_lowercase().contains(&q))
        .take(limit.max(1))
        .filter_map(|l| serde_json::from_str(l).ok())
        .collect();
    json!({"ok": true, "query": query, "count": hits.len(), "hits": hits})
}
