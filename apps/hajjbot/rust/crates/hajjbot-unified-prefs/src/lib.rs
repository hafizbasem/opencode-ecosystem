//! Crate #74: Shared Global User Preferences across all 21 OpenCode agents.
use anyhow::Result;
use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

pub fn default_prefs_path() -> PathBuf {
    PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\global_user_preferences.json")
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GlobalPreferences {
    pub version: String,
    pub updated_at: String,
    pub prefs: BTreeMap<String, String>,
}

pub fn default_locked_prefs() -> BTreeMap<String, String> {
    let mut m = BTreeMap::new();
    m.insert("permanent_bot_phone".into(), "+90 553 174 46 17".into());
    m.insert("vip_user".into(), "Adham Ghazal".into());
    m.insert("zero_masking".into(), "true".into());
    m.insert("zero_pin_gate".into(), "true".into());
    m.insert("zero_sample_data".into(), "true".into());
    m.insert("one_offer_per_message".into(), "true".into());
    m.insert("generate_png_tables".into(), "false".into());
    m.insert("primary_vision_model".into(), "opencode-go/deepseek-v4.1-flash#high".into());
    m.insert("secondary_vision_model".into(), "opencode-go/muse-ember-1.1".into());
    m.insert("require_country_code_phones".into(), "true".into());
    m.insert("require_company_research_facts".into(), "true".into());
    m.insert("min_eligible_tr_floor".into(), "25".into());
    m.insert("blood_browser_primary".into(), "true".into());
    m.insert("zero_chrome_scraping".into(), "true".into());
    m
}

pub fn load_or_init_prefs(path: &Path) -> Result<GlobalPreferences> {
    let mut base = default_locked_prefs();
    if let Ok(raw) = std::fs::read_to_string(path) {
        if let Ok(existing) = serde_json::from_str::<GlobalPreferences>(&raw) {
            for (k, v) in existing.prefs {
                base.insert(k, v);
            }
        }
    }
    let gp = GlobalPreferences { version: "16.0.0".into(), updated_at: Utc::now().to_rfc3339(), prefs: base };
    if let Some(p) = path.parent() { std::fs::create_dir_all(p)?; }
    std::fs::write(path, serde_json::to_string_pretty(&gp)?)?;
    Ok(gp)
}

pub fn set_pref(path: &Path, key: &str, value: &str) -> Result<GlobalPreferences> {
    let mut gp = load_or_init_prefs(path)?;
    gp.prefs.insert(key.to_string(), value.to_string());
    gp.updated_at = Utc::now().to_rfc3339();
    std::fs::write(path, serde_json::to_string_pretty(&gp)?)?;
    Ok(gp)
}
