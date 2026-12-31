//! Crate #78: Lightweight Prometheus & OpenTelemetry Fleet Metrics Exporter.
use chrono::Utc;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TelemetrySnapshot {
    pub ts: String,
    pub version: String,
    pub crates: usize,
    pub blood_packages: usize,
    pub wasm_oracles: usize,
    pub mcp_tools: usize,
    pub agents_unified: usize,
    pub wa_healthy: bool,
    pub blood_browser_present: bool,
}

pub fn render_prometheus(snap: &TelemetrySnapshot) -> String {
    format!(
        "# TYPE hajjbot_crates gauge\nhajjbot_crates {}\n# TYPE hajjbot_blood_packages gauge\nhajjbot_blood_packages {}\n# TYPE hajjbot_wasm_oracles gauge\nhajjbot_wasm_oracles {}\n# TYPE hajjbot_mcp_tools gauge\nhajjbot_mcp_tools {}\n# TYPE hajjbot_agents_unified gauge\nhajjbot_agents_unified {}\n# TYPE hajjbot_wa_healthy gauge\nhajjbot_wa_healthy {}\n# TYPE hajjbot_blood_browser_present gauge\nhajjbot_blood_browser_present {}\n",
        snap.crates, snap.blood_packages, snap.wasm_oracles, snap.mcp_tools,
        snap.agents_unified, if snap.wa_healthy { 1 } else { 0 }, if snap.blood_browser_present { 1 } else { 0 }
    )
}

pub fn build_snapshot(wa_healthy: bool, bb_present: bool) -> TelemetrySnapshot {
    TelemetrySnapshot {
        ts: Utc::now().to_rfc3339(),
        version: "16.0.0".into(),
        crates: 80,
        blood_packages: 60,
        wasm_oracles: 8,
        mcp_tools: 160,
        agents_unified: 21,
        wa_healthy,
        blood_browser_present: bb_present,
    }
}
