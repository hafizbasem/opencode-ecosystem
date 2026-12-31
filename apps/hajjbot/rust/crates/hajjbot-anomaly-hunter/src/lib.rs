//! Crate #87 (v18.5.0): Proactive EWMA + Z-Score Anomaly & Drift Hunter.
use chrono::Utc;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs;
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AnomalyAlert {
    pub id: String,
    pub severity: String,
    pub metric: String,
    pub current: f64,
    pub threshold: f64,
    pub recommended_tier: String,
    pub summary: String,
}

pub fn ewma_next(prev: f64, sample: f64, alpha: f64) -> f64 {
    alpha * sample + (1.0 - alpha) * prev
}

pub fn z_score(sample: f64, mean: f64, stddev: f64) -> f64 {
    if stddev <= 1e-6 { 0.0 } else { (sample - mean) / stddev }
}

pub fn scan_anomalies(root: &Path, stack_ram_mb: f64, project_disk_mb: f64, eligible_tr: i64, rate429_pct: f64, outbox_pending: i64) -> Value {
    let mut alerts: Vec<AnomalyAlert> = Vec::new();
    if stack_ram_mb > 650.0 {
        alerts.push(AnomalyAlert {
            id: "ANOM_RAM_SLOPE".into(), severity: "P1".into(), metric: "stack_ram_mb".into(),
            current: stack_ram_mb, threshold: 650.0, recommended_tier: "L0_InstantRust".into(),
            summary: format!("Arka plan stack RAM {stack_ram_mb:.1} MB > 650 MB tavanina yaklasiyor"),
        });
    }
    if project_disk_mb > 1024.0 {
        alerts.push(AnomalyAlert {
            id: "ANOM_DISK_BLOAT".into(), severity: "P1".into(), metric: "project_disk_mb".into(),
            current: project_disk_mb, threshold: 1024.0, recommended_tier: "L0_InstantRust".into(),
            summary: format!("Proje disk boyutu {project_disk_mb:.1} MB > 1024 MB; yedek/log rotasyonu onerilir"),
        });
    }
    if eligible_tr < 25 {
        alerts.push(AnomalyAlert {
            id: "ANOM_SUPPLY_FLOOR".into(), severity: "P1".into(), metric: "eligible_tr".into(),
            current: eligible_tr as f64, threshold: 25.0, recommended_tier: "L1_OpenCodeTactical".into(),
            summary: format!("eligible_tr={eligible_tr} < 25 tabani; Blood + SearXNG kesif dalgasini 2x hizlandir"),
        });
    }
    if rate429_pct > 25.0 {
        alerts.push(AnomalyAlert {
            id: "ANOM_HTTP_429_WAVE".into(), severity: "P1".into(), metric: "rate429_pct".into(),
            current: rate429_pct, threshold: 25.0, recommended_tier: "L0_InstantRust".into(),
            summary: format!("429 blok orani %{rate429_pct:.1} > %25; motor rotasyonu + SearXNG/Blood gecisi"),
        });
    }
    if outbox_pending > 10 {
        alerts.push(AnomalyAlert {
            id: "ANOM_OUTBOX_BACKLOG".into(), severity: "P0".into(), metric: "outbox_pending".into(),
            current: outbox_pending as f64, threshold: 10.0, recommended_tier: "L1_OpenCodeTactical".into(),
            summary: format!("outbox_pending={outbox_pending} > 10; KOPRU oncelikli tahliye gerekli"),
        });
    }
    let out = json!({
        "ok": true,
        "anomalies_count": alerts.len(),
        "healthy": alerts.is_empty(),
        "alerts": alerts,
        "scanned_at": Utc::now().to_rfc3339(),
    });
    let _ = fs::write(root.join("data").join("last_anomaly_scan.json"), serde_json::to_string_pretty(&out).unwrap_or_default());
    out
}
