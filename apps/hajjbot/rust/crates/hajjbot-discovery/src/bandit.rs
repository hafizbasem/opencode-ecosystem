//! Discounted Thompson Sampling Multi-Armed Bandit (`γ = 0.92`, exploration floor `0.15`)
//! for adaptive discovery source allocation & automatic dead-source 24h cooldown.

use anyhow::Result;
use chrono::{DateTime, Duration, Utc};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArmStats {
    pub arm: String,
    pub alpha: f64,
    pub beta: f64,
    pub runs: u64,
    pub raw_codes: u64,
    pub verified_tr: u64,
    pub channels_seen: u64,
    pub zero_yield_streak: u32,
    pub cooldown_until: Option<String>,
    pub last_run_at: Option<String>,
}

impl ArmStats {
    pub fn new(arm: &str) -> Self {
        Self {
            arm: arm.to_string(),
            alpha: 1.5,
            beta: 1.5,
            runs: 0,
            raw_codes: 0,
            verified_tr: 0,
            channels_seen: 0,
            zero_yield_streak: 0,
            cooldown_until: None,
            last_run_at: None,
        }
    }

    pub fn mean_reward(&self) -> f64 {
        self.alpha / (self.alpha + self.beta).max(1e-9)
    }

    /// Deterministic UCB-smoothed Thompson priority score with guaranteed exploration floor >= 0.15.
    pub fn priority_score(&self, total_runs: u64) -> f64 {
        let mean = self.mean_reward();
        let bonus = ((total_runs.max(2) as f64).ln() / (self.runs.max(1) as f64)).sqrt() * 0.28;
        (mean + bonus).max(0.15)
    }

    pub fn is_cooled_down(&self, now: DateTime<Utc>) -> bool {
        if let Some(ref until) = self.cooldown_until
            && let Ok(dt) = DateTime::parse_from_rfc3339(until)
        {
            return dt.with_timezone(&Utc) > now;
        }
        false
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct BanditState {
    pub gamma: f64,
    pub exploration_floor: f64,
    pub total_runs: u64,
    pub updated_at: Option<String>,
    pub arms: HashMap<String, ArmStats>,
}

impl BanditState {
    pub fn load(path: &Path) -> Self {
        if let Ok(raw) = std::fs::read_to_string(path)
            && let Ok(mut st) = serde_json::from_str::<BanditState>(&raw)
        {
            if st.gamma <= 0.0 || st.gamma > 1.0 {
                st.gamma = 0.92;
            }
            if st.exploration_floor <= 0.0 {
                st.exploration_floor = 0.15;
            }
            return st;
        }
        Self {
            gamma: 0.92,
            exploration_floor: 0.15,
            total_runs: 0,
            updated_at: None,
            arms: HashMap::new(),
        }
    }

    pub fn save(&self, path: &Path) -> Result<()> {
        if let Some(p) = path.parent() {
            std::fs::create_dir_all(p)?;
        }
        let tmp = path.with_extension("json.tmp");
        std::fs::write(&tmp, serde_json::to_string_pretty(self)?)?;
        std::fs::rename(tmp, path)?;
        Ok(())
    }

    pub fn record_outcome(&mut self, arm: &str, raw_codes: u64, verified_tr: u64, channels_seen: u64) {
        let now = Utc::now();
        let gamma = self.gamma.clamp(0.5, 0.99);
        self.total_runs += 1;
        let entry = self
            .arms
            .entry(arm.to_string())
            .or_insert_with(|| ArmStats::new(arm));
        entry.runs += 1;
        entry.raw_codes += raw_codes;
        entry.verified_tr += verified_tr;
        entry.channels_seen += channels_seen;
        entry.last_run_at = Some(now.to_rfc3339());

        // Discounted Beta posterior update
        let reward = if verified_tr > 0 {
            (verified_tr as f64).min(5.0)
        } else if raw_codes > 0 {
            0.25
        } else {
            0.0
        };
        let penalty = if verified_tr == 0 { 1.0 } else { 0.1 };
        entry.alpha = (entry.alpha * gamma + reward).max(0.5);
        entry.beta = (entry.beta * gamma + penalty).max(0.5);

        if verified_tr == 0 && raw_codes == 0 {
            entry.zero_yield_streak += 1;
            if entry.zero_yield_streak >= 5 {
                entry.cooldown_until = Some((now + Duration::hours(24)).to_rfc3339());
            }
        } else {
            entry.zero_yield_streak = 0;
            entry.cooldown_until = None;
        }
        self.updated_at = Some(now.to_rfc3339());
    }

    pub fn ranked_arms(&self) -> Vec<(String, f64, bool)> {
        let now = Utc::now();
        let mut out: Vec<(String, f64, bool)> = self
            .arms
            .values()
            .map(|a| (a.arm.clone(), a.priority_score(self.total_runs), a.is_cooled_down(now)))
            .collect();
        out.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));
        out
    }
}
