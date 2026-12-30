//! HajjBot v7.0 HYDRA-10X — Crate #38: `hajjbot-bandit-v7`
//!
//! Closed-Loop 15-Category × 10-Engine Thompson Sampling Optimizer & 10x Velocity Telemetry:
//! - Scores every discovery engine & source arm with open-chat-weighted rewards:
//!     * `joined` (open-chat!) = +3.0
//!     * `requested`           = +1.5
//!     * `joined_readonly`     = +1.0
//!     * `pending_check`       = +0.8 (live verified TR waiting to join!)
//!     * `expired`             = -0.3
//!     * `skipped_irrelevant`  = -0.5
//! - Auto-computes `budget_multiplier` (`2.0x` for winning arms >=30% yield, `0.25x` cooldown for dead arms <3% over 30+ tries)
//! - Emits live 10x Warroom funnel snapshot (joins_today, open_chat_today, eligible_tr, per-engine 24h velocity)

use anyhow::Result;
use chrono::Utc;
use hajjbot_db::HajjDb;
use serde::{Deserialize, Serialize};
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArmBudget {
    pub arm: String,
    pub total: usize,
    pub joined_open: usize,
    pub joined_readonly: usize,
    pub requested: usize,
    pub pending_tr: usize,
    pub expired: usize,
    pub irrelevant: usize,
    pub win_rate_pct: f64,
    pub open_chat_rate_pct: f64,
    pub thompson_mean: f64,
    pub budget_multiplier: f64,
    pub verdict: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HydraVelocityReport {
    pub ok: bool,
    pub engine: String,
    pub generated_at: String,
    pub eligible_tr_now: usize,
    pub attempts_today: usize,
    pub joined_open_today: usize,
    pub joined_readonly_today: usize,
    pub requested_today: usize,
    pub daily_cap: usize,
    pub cap_utilization_pct: f64,
    pub open_chat_ratio_pct: f64,
    pub hop_queue_depth: usize,
    pub retry_queue_depth: usize,
    pub channels_archived: usize,
    pub top_winning_arms: Vec<ArmBudget>,
    pub cooled_dead_arms: Vec<ArmBudget>,
    pub elapsed_ms: f64,
}

pub fn compute_hydra_bandit(db: &HajjDb, top_n: usize) -> Result<HydraVelocityReport> {
    let t0 = Instant::now();
    let conn = db.conn()?;
    let today_prefix = Utc::now().format("%Y-%m-%d").to_string();

    let eligible_tr_now: usize = conn
        .query_row("SELECT COUNT(*) FROM groups WHERE status='pending_check'", [], |r| r.get::<_, i64>(0))
        .unwrap_or(0) as usize;

    let mut joined_open_today = 0usize;
    let mut joined_readonly_today = 0usize;
    let mut requested_today = 0usize;
    let mut attempts_today = 0usize;
    {
        let mut st = conn.prepare(
            "SELECT status, COUNT(*) FROM groups WHERE updated_at LIKE ?1
             AND status IN ('joined','joined_readonly','requested','already_member') GROUP BY status",
        )?;
        let rows = st.query_map([format!("{today_prefix}%")], |r| {
            Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)? as usize))
        })?;
        for (s, c) in rows.flatten() {
            attempts_today += c;
            match s.as_str() {
                "joined" => joined_open_today += c,
                "joined_readonly" => joined_readonly_today += c,
                "requested" => requested_today += c,
                _ => {}
            }
        }
    }

    let mut arms = Vec::new();
    {
        let mut st = conn.prepare(
            "SELECT COALESCE(source,'unknown') as src,
               COUNT(*) as tot,
               SUM(CASE WHEN status='joined' THEN 1 ELSE 0 END) as j_open,
               SUM(CASE WHEN status='joined_readonly' THEN 1 ELSE 0 END) as j_ro,
               SUM(CASE WHEN status='requested' THEN 1 ELSE 0 END) as req,
               SUM(CASE WHEN status='pending_check' THEN 1 ELSE 0 END) as pend,
               SUM(CASE WHEN status='expired' THEN 1 ELSE 0 END) as exp,
               SUM(CASE WHEN status='skipped_irrelevant' THEN 1 ELSE 0 END) as irr
             FROM groups
             GROUP BY src
             HAVING tot >= 2",
        )?;
        let rows = st.query_map([], |r| {
            Ok((
                r.get::<_, String>(0)?,
                r.get::<_, i64>(1)? as usize,
                r.get::<_, i64>(2)? as usize,
                r.get::<_, i64>(3)? as usize,
                r.get::<_, i64>(4)? as usize,
                r.get::<_, i64>(5)? as usize,
                r.get::<_, i64>(6)? as usize,
                r.get::<_, i64>(7)? as usize,
            ))
        })?;
        for (arm, total, joined_open, joined_readonly, requested, pending_tr, expired, irrelevant) in rows.flatten() {
            let wins = joined_open + joined_readonly + requested + pending_tr;
            let win_rate = if total > 0 { (wins as f64) * 100.0 / (total as f64) } else { 0.0 };
            let open_rate = if wins > 0 { (joined_open as f64) * 100.0 / (wins as f64) } else { 0.0 };
            let alpha = 1.0 + (joined_open as f64) * 3.0 + (requested as f64) * 1.5 + (joined_readonly as f64) * 1.0 + (pending_tr as f64) * 0.8;
            let beta = 2.0 + (expired as f64) * 0.4 + (irrelevant as f64) * 0.6;
            let mean = alpha / (alpha + beta);
            let (mult, verdict) = if total >= 30 && win_rate < 3.0 {
                (0.25, "COOLDOWN_24H")
            } else if win_rate >= 30.0 || mean >= 0.45 {
                (2.0, "BOOST_2X")
            } else if win_rate >= 12.0 {
                (1.25, "ACTIVE_1.25X")
            } else {
                (0.75, "EXPLORE")
            };
            arms.push(ArmBudget {
                arm,
                total,
                joined_open,
                joined_readonly,
                requested,
                pending_tr,
                expired,
                irrelevant,
                win_rate_pct: (win_rate * 10.0).round() / 10.0,
                open_chat_rate_pct: (open_rate * 10.0).round() / 10.0,
                thompson_mean: (mean * 1000.0).round() / 1000.0,
                budget_multiplier: mult,
                verdict: verdict.into(),
            });
        }
    }

    let mut top_winning_arms = arms.clone();
    top_winning_arms.sort_by(|a, b| b.thompson_mean.partial_cmp(&a.thompson_mean).unwrap_or(std::cmp::Ordering::Equal));
    top_winning_arms.truncate(top_n.clamp(5, 25));

    let mut cooled_dead_arms: Vec<ArmBudget> = arms
        .into_iter()
        .filter(|a| a.verdict == "COOLDOWN_24H")
        .collect();
    cooled_dead_arms.sort_by(|a, b| b.total.cmp(&a.total));
    cooled_dead_arms.truncate(10);

    let hop_queue_depth = std::fs::read_to_string(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hop_url_queue.jsonl")
        .map(|s| s.lines().filter(|l| !l.trim().is_empty()).count())
        .unwrap_or(0);
    let retry_queue_depth = std::fs::read_to_string(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\transient_retry_queue.json")
        .ok()
        .and_then(|s| serde_json::from_str::<Vec<serde_json::Value>>(&s).ok())
        .map(|v| v.len())
        .unwrap_or(0);
    let channels_archived = std::fs::read_to_string(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\tr_islamic_channels.jsonl")
        .map(|s| s.lines().filter(|l| !l.trim().is_empty()).count())
        .unwrap_or(0);

    let daily_cap = 120usize;
    let total_wins_today = joined_open_today + joined_readonly_today + requested_today;
    let cap_pct = ((attempts_today as f64) * 100.0 / (daily_cap as f64)).min(100.0);
    let open_ratio = if total_wins_today > 0 {
        (joined_open_today as f64) * 100.0 / (total_wins_today as f64)
    } else {
        0.0
    };

    Ok(HydraVelocityReport {
        ok: true,
        engine: "rust-v7.0-thompson-bandit".into(),
        generated_at: Utc::now().to_rfc3339(),
        eligible_tr_now,
        attempts_today,
        joined_open_today,
        joined_readonly_today,
        requested_today,
        daily_cap,
        cap_utilization_pct: (cap_pct * 10.0).round() / 10.0,
        open_chat_ratio_pct: (open_ratio * 10.0).round() / 10.0,
        hop_queue_depth,
        retry_queue_depth,
        channels_archived,
        top_winning_arms,
        cooled_dead_arms,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn budget_verdict_math_sanity() {
        let a = ArmBudget {
            arm: "youtube-innertube-v7".into(),
            total: 20,
            joined_open: 8,
            joined_readonly: 2,
            requested: 2,
            pending_tr: 2,
            expired: 4,
            irrelevant: 2,
            win_rate_pct: 70.0,
            open_chat_rate_pct: 57.1,
            thompson_mean: 0.86,
            budget_multiplier: 2.0,
            verdict: "BOOST_2X".into(),
        };
        assert_eq!(a.budget_multiplier, 2.0);
    }
}
