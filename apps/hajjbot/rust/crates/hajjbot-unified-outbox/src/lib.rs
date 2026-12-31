//! Crate #73: Priority P0..P3 Unified Outbox v2 with zero-noise empty-tick suppression & idempotency.
use anyhow::Result;
use chrono::Utc;
use fs4::fs_std::FileExt;
use serde::{Deserialize, Serialize};
use std::fs::OpenOptions;
use std::path::{Path, PathBuf};

pub fn default_outbox_v2_path() -> PathBuf {
    PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\unified_outbox_v2.json")
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OutboxItemV2 {
    pub idempotency_key: String,
    pub priority: u8,
    pub channel: String,
    pub domain: String,
    pub text: String,
    pub ts: String,
    pub status: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EnqueueOutcome {
    pub ok: bool,
    pub enqueued: bool,
    pub suppressed_reason: Option<String>,
    pub pending_total: usize,
}

pub fn is_zero_noise_research(channel: &str, text: &str) -> bool {
    let ch = channel.to_ascii_lowercase();
    if ch == "research" || ch.contains("arastirma") {
        if (text.contains("yeni_kod:+0") || text.contains("saf TR:0")) && !text.contains("P0") {
            return true;
        }
    }
    false
}

pub fn enqueue_v2(path: &Path, idempotency_key: &str, priority: u8, channel: &str, domain: &str, text: &str) -> Result<EnqueueOutcome> {
    if is_zero_noise_research(channel, text) {
        let items = list_v2(path)?;
        return Ok(EnqueueOutcome { ok: true, enqueued: false, suppressed_reason: Some("zero_noise_empty_research_tick".into()), pending_total: items.len() });
    }
    if let Some(p) = path.parent() { std::fs::create_dir_all(p)?; }
    let lf = OpenOptions::new().create(true).read(true).write(true).open(path.with_extension("lock"))?;
    lf.lock_exclusive()?;
    let mut items: Vec<OutboxItemV2> = std::fs::read_to_string(path).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default();
    if items.iter().any(|x| x.idempotency_key == idempotency_key) {
        let _ = FileExt::unlock(&lf);
        return Ok(EnqueueOutcome { ok: true, enqueued: false, suppressed_reason: Some("duplicate_idempotency_key".into()), pending_total: items.len() });
    }
    items.push(OutboxItemV2 {
        idempotency_key: idempotency_key.to_string(),
        priority,
        channel: channel.to_string(),
        domain: domain.to_string(),
        text: text.to_string(),
        ts: Utc::now().to_rfc3339(),
        status: "pending".into(),
    });
    items.sort_by_key(|x| x.priority);
    let tmp = path.with_extension("json.tmp");
    std::fs::write(&tmp, serde_json::to_string_pretty(&items)?)?;
    let _ = std::fs::rename(&tmp, path);
    let _ = FileExt::unlock(&lf);
    Ok(EnqueueOutcome { ok: true, enqueued: true, suppressed_reason: None, pending_total: items.len() })
}

pub fn list_v2(path: &Path) -> Result<Vec<OutboxItemV2>> {
    Ok(std::fs::read_to_string(path).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default())
}

pub fn purge_zero_noise(path: &Path) -> Result<usize> {
    let mut items = list_v2(path)?;
    let before = items.len();
    items.retain(|x| !is_zero_noise_research(&x.channel, &x.text));
    let removed = before - items.len();
    if removed > 0 {
        if let Some(p) = path.parent() { std::fs::create_dir_all(p)?; }
        std::fs::write(path, serde_json::to_string_pretty(&items)?)?;
    }
    Ok(removed)
}
