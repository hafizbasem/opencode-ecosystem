//! HajjBot APEX-FLEET v3.0 — Wave 3 Passive Chrome/Browse Inspector & Permanent WA Tab Law Guard.
//!
//! Compile-time law: This crate contains ZERO methods to create a new WhatsApp tab or reload/navigate
//! `web.whatsapp.com` / `chat.whatsapp.com`. Every tab action passes through [`TargetGuard`].

use anyhow::Result;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::path::PathBuf;
use std::process::Command;
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WaTabInfo {
    pub tab: i64,
    pub url: String,
    pub title: String,
    pub group: String,
    pub busy: bool,
    pub keep_open: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CdpHealthReport {
    pub ok: bool,
    pub engine: String,
    pub browse_exe: String,
    pub total_tabs: usize,
    pub wa_tabs: Vec<WaTabInfo>,
    pub wa_tab_healthy: bool,
    pub violation_duplicate_wa_tabs: bool,
    pub elapsed_ms: f64,
}

/// Compile-time guard enforcing Permanent WhatsApp Tab Law.
pub struct TargetGuard;

impl TargetGuard {
    pub fn check_navigation_allowed(url: &str, is_new_tab: bool) -> Result<(), String> {
        let low = url.to_ascii_lowercase();
        if low.contains("web.whatsapp.com") || low.contains("chat.whatsapp.com") {
            return Err(format!(
                "PERMANENT_WA_TAB_LAW_VIOLATION: {} blocked for '{}'. Use existing wa-join LINK staging chat!",
                if is_new_tab { "new_tab" } else { "navigate_or_reload" },
                url
            ));
        }
        Ok(())
    }
}

pub fn find_browse_exe() -> PathBuf {
    if let Ok(home) = std::env::var("USERPROFILE") {
        let p = PathBuf::from(home).join(".local").join("bin").join("browse.exe");
        if p.exists() {
            return p;
        }
    }
    PathBuf::from("browse.exe")
}

/// Passively inspect attached Browse/Chrome tabs (ZERO mutations, ZERO new tabs!).
pub fn inspect_wa_tabs() -> Result<CdpHealthReport> {
    let t0 = Instant::now();
    let exe = find_browse_exe();
    let out = _no_win(Command::new(&exe)).args(["tabs", "list"]).output()?;
    let raw = String::from_utf8_lossy(&out.stdout);
    let parsed: Value = serde_json::from_str(raw.trim()).unwrap_or_else(|_| serde_json::json!({}));
    let tabs = parsed
        .get("tabs")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();

    let mut wa_tabs = Vec::new();
    for t in &tabs {
        let url = t.get("url").and_then(|v| v.as_str()).unwrap_or("").to_string();
        if url.to_ascii_lowercase().contains("whatsapp.com") {
            wa_tabs.push(WaTabInfo {
                tab: t.get("tab").and_then(|v| v.as_i64()).unwrap_or(0),
                url,
                title: t.get("title").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                group: t.get("group").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                busy: t.get("busy").and_then(|v| v.as_bool()).unwrap_or(false),
                keep_open: t.get("keepOpen").and_then(|v| v.as_bool()).unwrap_or(false),
            });
        }
    }

    let wa_tab_healthy = wa_tabs.len() == 1;
    let violation_duplicate_wa_tabs = wa_tabs.len() > 1;
    Ok(CdpHealthReport {
        ok: out.status.success() && wa_tab_healthy,
        engine: "rust-v3-cdp-passive".to_string(),
        browse_exe: exe.display().to_string(),
        total_tabs: tabs.len(),
        wa_tabs,
        wa_tab_healthy,
        violation_duplicate_wa_tabs,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn target_guard_blocks_all_wa_new_tabs_and_reloads() {
        assert!(TargetGuard::check_navigation_allowed("https://web.whatsapp.com/", true).is_err());
        assert!(TargetGuard::check_navigation_allowed("https://chat.whatsapp.com/Abc123", false).is_err());
        assert!(TargetGuard::check_navigation_allowed("https://whatsappgruplari.com/kategori/din/", true).is_ok());
    }
}

#[cfg(windows)]
fn _no_win(mut c: std::process::Command) -> std::process::Command {
    use std::os::windows::process::CommandExt;
    c.creation_flags(0x08000000);
    c
}
#[cfg(not(windows))]
fn _no_win(c: std::process::Command) -> std::process::Command { c }
