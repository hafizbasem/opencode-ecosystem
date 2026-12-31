//! Crate #80: Twin-Kernel Bridge (hajjbotd :8766 <-> hajjbot-bloodd :8767) & Unified WA-TRUTH Reader.
use anyhow::Result;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};

pub const BLOODD_URL: &str = "http://127.0.0.1:8767";

pub fn default_wa_truth_path() -> PathBuf {
    PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wa_truth.json")
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BloodWaTrinityStatus {
    pub ok: bool,
    pub version: String,
    pub bloodd_url: String,
    pub blood_browser_present: bool,
    pub wa_truth: Value,
    pub selected_cdp_port: u16,
}

pub fn read_wa_truth(path: &Path) -> Value {
    std::fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .unwrap_or_else(|| json!({"status": "missing", "healthy": false, "bot_phone": "+90 553 174 46 17"}))
}

pub fn trinity_status() -> Result<BloodWaTrinityStatus> {
    let truth = read_wa_truth(&default_wa_truth_path());
    let bb_ok = Path::new(r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe").exists();
    let wa_ok = truth.get("healthy").and_then(|v| v.as_bool()).unwrap_or(false);
    Ok(BloodWaTrinityStatus {
        ok: bb_ok && wa_ok,
        version: "16.0.0".into(),
        bloodd_url: BLOODD_URL.into(),
        blood_browser_present: bb_ok,
        wa_truth: truth,
        selected_cdp_port: if bb_ok { 9222 } else { 9223 },
    })
}
