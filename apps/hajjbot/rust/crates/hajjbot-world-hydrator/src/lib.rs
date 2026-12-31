//! Crate #84 (v18.0.0): Cold-Boot World Hydrator & Role-Based BOOT-BRIEF Generator (<200ms).
use anyhow::Result;
use chrono::{DateTime, Utc};
use hajjbot_process_supervisor_v2::inspect_all_7_services;
use hajjbot_zero_copy_checkpoint::recover_best_slot;
use rusqlite::Connection;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs;
use std::path::Path;
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BootBrief {
    pub ok: bool,
    pub version: String,
    pub generated_at: String,
    pub elapsed_ms: f64,
    pub shutdown_kind: String,
    pub clean_shutdown: bool,
    pub downtime_minutes: i64,
    pub urgency_score: i64,
    pub wake_commander: bool,
    pub services_core_up: usize,
    pub services_core_total: usize,
    pub services_wsl_up: usize,
    pub wa_status: String,
    pub eligible_tr: i64,
    pub adham_offers: i64,
    pub pending_outbox: i64,
    pub priority_actions: Vec<String>,
    pub summary_tr: String,
}

fn count_query(db: &Path, sql: &str) -> i64 {
    let Ok(c) = Connection::open(db) else { return 0; };
    c.query_row(sql, [], |r| r.get::<_, i64>(0)).unwrap_or(0)
}

pub fn hydrate_world_brief(root: &Path) -> Result<BootBrief> {
    let t0 = Instant::now();
    let rec = recover_best_slot(root);
    let sup = inspect_all_7_services();

    let now = Utc::now();
    let downtime_min = rec
        .snapshot
        .as_ref()
        .and_then(|s| DateTime::parse_from_rfc3339(&s.created_at).ok())
        .map(|dt| (now - dt.with_timezone(&Utc)).num_minutes().max(0))
        .unwrap_or(0);

    let wa_status = fs::read_to_string(root.join("data").join("wa_truth.json"))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v.get("status").and_then(|x| x.as_str()).map(|x| x.to_string()))
        .unwrap_or_else(|| "unknown".into());

    let hdb = root.join("data").join("hajjbot.sqlite3");
    let adb = root.join("data").join("adham_offers.sqlite3");
    let eligible_tr = count_query(&hdb, "SELECT COUNT(*) FROM groups WHERE status IN ('pending_check','unchecked') AND COALESCE(language,'') IN ('tr','TR','')");
    let adham_offers = count_query(&adb, "SELECT COUNT(*) FROM offers");
    let pending_outbox = count_query(&hdb, "SELECT COUNT(*) FROM outbox WHERE status='pending'");

    let dirty = !rec.clean_shutdown;
    let mut score = 0i64;
    if dirty { score += 40; }
    if pending_outbox > 0 { score += 20; }
    if eligible_tr < 25 { score += 15; }
    if downtime_min >= 60 { score += 10; }
    if sup.core_up < sup.core_total { score += 25; }
    score = score.min(100);

    let mut actions = Vec::new();
    if sup.core_up < sup.core_total {
        actions.push("Eksik temel servisleri Phoenix Supervisor ile aninda kaldir".into());
    }
    if wa_status != "logged_in" {
        actions.push("WA_WAITING_FOR_CHROME: Chrome acildiginda wa-main (+905531744617) otomatik baglanacak".into());
    }
    if pending_outbox > 0 {
        actions.push(format!("KOPRU: {pending_outbox} bekleyen outbox mesajini oncelikli tahliye et"));
    }
    if eligible_tr < 25 {
        actions.push(format!("KASIF/RADAR: eligible_tr={eligible_tr} < 25 -> Blood + SearXNG kesif dalgasini hizlandir"));
    }
    if actions.is_empty() {
        actions.push("Tum servisler ve kuyruklar temiz; 21 ajan normal uretim akisina devam ediyor".into());
    }

    let shutdown_kind = rec.snapshot.as_ref().map(|s| s.shutdown_kind.clone()).unwrap_or_else(|| "cold_initial".into());
    let summary_tr = format!(
        "Phoenix Uyanis ({shutdown_kind}, kapali={downtime_min}dk, skor={score}/100): Servis {}/{}, WSL2 {}/3, WA={}, eligible_tr={}, ADHAM={} ilan, outbox={}",
        sup.core_up, sup.core_total, sup.wsl_up, wa_status, eligible_tr, adham_offers, pending_outbox
    );

    let brief = BootBrief {
        ok: true,
        version: "18.0.0".into(),
        generated_at: now.to_rfc3339(),
        elapsed_ms: (t0.elapsed().as_secs_f64() * 100000.0).round() / 100.0,
        shutdown_kind,
        clean_shutdown: rec.clean_shutdown,
        downtime_minutes: downtime_min,
        urgency_score: score,
        wake_commander: score >= 20 || downtime_min >= 10,
        services_core_up: sup.core_up,
        services_core_total: sup.core_total,
        services_wsl_up: sup.wsl_up,
        wa_status,
        eligible_tr,
        adham_offers,
        pending_outbox,
        priority_actions: actions,
        summary_tr,
    };

    let _ = fs::write(
        root.join("data").join("last_boot_brief.json"),
        serde_json::to_string_pretty(&brief)?,
    );
    Ok(brief)
}

pub fn load_last_boot_brief(root: &Path) -> Value {
    fs::read_to_string(root.join("data").join("last_boot_brief.json"))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_else(|| json!({"ok": false, "error": "no_boot_brief_yet"}))
}
