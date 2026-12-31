//! Crate #89 (v18.5.0): Multi-Armed UCB1 Strategy Mutator for Discovery Channels & Queries.
use chrono::Utc;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs;
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BanditArm {
    pub name: String,
    pub pulls: u64,
    pub rewards: f64,
    pub rate429_hits: u64,
    pub ucb1_score: f64,
    pub status: String,
}

fn default_arms() -> Vec<BanditArm> {
    let names = [
        ("searxng_8888", 12u64, 9.5f64, 0u64),
        ("blood_browser_v0114", 10, 8.8, 0),
        ("fcb_wsl_v060", 4, 3.6, 0),
        ("telegram_public_tme", 8, 6.4, 0),
        ("youtube_deep_miner", 6, 4.2, 1),
        ("social_blood_profiles", 5, 4.0, 0),
    ];
    names
        .into_iter()
        .map(|(n, p, r, h)| BanditArm {
            name: n.into(), pulls: p, rewards: r, rate429_hits: h, ucb1_score: 0.0, status: "active".into(),
        })
        .collect()
}

pub fn load_and_rank_arms(root: &Path) -> Value {
    let p = root.join("data").join("bandit_arms_v185.json");
    let mut arms: Vec<BanditArm> = fs::read_to_string(&p)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_else(default_arms);
    let total_pulls: f64 = arms.iter().map(|a| a.pulls as f64).sum::<f64>().max(1.0);
    for a in &mut arms {
        let mean = if a.pulls == 0 { 1.0 } else { a.rewards / (a.pulls as f64) };
        let explore = (2.0 * total_pulls.ln() / (a.pulls.max(1) as f64)).sqrt();
        let penalty = (a.rate429_hits as f64) * 0.15;
        a.ucb1_score = ((mean + explore - penalty) * 1000.0).round() / 1000.0;
        a.status = if a.rate429_hits >= 5 { "cooled_down".into() } else { "active".into() };
    }
    arms.sort_by(|a, b| b.ucb1_score.partial_cmp(&a.ucb1_score).unwrap_or(std::cmp::Ordering::Equal));
    let _ = fs::write(&p, serde_json::to_string_pretty(&arms).unwrap_or_default());
    json!({
        "ok": true,
        "recommended_arm": arms.first().map(|a| a.name.clone()).unwrap_or_default(),
        "arms": arms,
        "updated_at": Utc::now().to_rfc3339(),
    })
}
