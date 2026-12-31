//! Crate #72: Zero-Chromium Blood Browser v0.1.14 + Firecrawl-Blood (`fcb`) parallel worker wrapper.
use anyhow::Result;
use regex::Regex;
use serde::{Deserialize, Serialize};
use std::path::Path;
use std::process::Command;
use std::time::Instant;

pub const BLOOD_BROWSER_EXE: &str = r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe";
pub const CHROME_UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BloodBrowseResult {
    pub ok: bool,
    pub engine: String,
    pub zero_chromium: bool,
    pub url: String,
    pub mode: String,
    pub elapsed_ms: f64,
    pub wa_codes: Vec<String>,
    pub phones: Vec<String>,
    pub emails: Vec<String>,
    pub content_preview: String,
    pub error: String,
}

pub fn url_allowed(url: &str) -> bool {
    let low = url.to_ascii_lowercase();
    if !(low.starts_with("http://") || low.starts_with("https://")) {
        return false;
    }
    for blocked in ["mail.google.com", "accounts.google.com", "isbank.com.tr", "garantibbva"] {
        if low.contains(blocked) {
            return false;
        }
    }
    true
}

pub fn extract_signals(text: &str) -> (Vec<String>, Vec<String>, Vec<String>) {
    let wa_re = Regex::new(r"(?:https?://)?chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{20,24})").unwrap();
    let ph_re = Regex::new(r"(?:\+\d{1,3}[\s\-]?\d[\d\s\-]{7,13}\d|\b0\d[\d\s\-]{8,11}\d)").unwrap();
    let em_re = Regex::new(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}").unwrap();
    let mut wa: Vec<String> = wa_re.captures_iter(text).filter_map(|c| c.get(1).map(|m| m.as_str().to_string())).collect();
    wa.sort(); wa.dedup();
    let mut ph: Vec<String> = ph_re.find_iter(text).map(|m| m.as_str().trim().to_string()).collect();
    ph.sort(); ph.dedup(); ph.truncate(12);
    let mut em: Vec<String> = em_re.find_iter(text).map(|m| m.as_str().to_string()).collect();
    em.sort(); em.dedup(); em.truncate(8);
    (wa, ph, em)
}

pub fn blood_browse_url(url: &str, mode: &str, use_chrome_ua: bool) -> Result<BloodBrowseResult> {
    let t0 = Instant::now();
    if !url_allowed(url) {
        return Ok(BloodBrowseResult {
            ok: false, engine: "blood-browser-0.1.14".into(), zero_chromium: true,
            url: url.into(), mode: mode.into(), elapsed_ms: 0.0,
            wa_codes: vec![], phones: vec![], emails: vec![], content_preview: String::new(),
            error: "blocked_by_blood_browser_guard".into(),
        });
    }
    if !Path::new(BLOOD_BROWSER_EXE).exists() {
        return Ok(BloodBrowseResult {
            ok: false, engine: "blood-browser-0.1.14".into(), zero_chromium: true,
            url: url.into(), mode: mode.into(), elapsed_ms: 0.0,
            wa_codes: vec![], phones: vec![], emails: vec![], content_preview: String::new(),
            error: "blood_browser_exe_missing".into(),
        });
    }
    let m = match mode { "links" | "text" | "html" | "markdown" => mode, _ => "markdown" };
    let mut cmd = _no_win(Command::new(BLOOD_BROWSER_EXE));
    cmd.arg(m);
    if use_chrome_ua {
        cmd.arg("--user-agent").arg(CHROME_UA);
    }
    cmd.arg(url);
    let out = cmd.output()?;
    let stdout = String::from_utf8_lossy(&out.stdout).to_string();
    let stderr = String::from_utf8_lossy(&out.stderr).to_string();
    let (wa_codes, phones, emails) = extract_signals(&stdout);
    Ok(BloodBrowseResult {
        ok: out.status.success(),
        engine: "blood-browser-0.1.14".into(),
        zero_chromium: true,
        url: url.into(),
        mode: m.into(),
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        wa_codes, phones, emails,
        content_preview: stdout.chars().take(2400).collect(),
        error: if out.status.success() { String::new() } else { stderr.chars().take(300).collect() },
    })
}

#[cfg(windows)]
fn _no_win(mut c: std::process::Command) -> std::process::Command {
    use std::os::windows::process::CommandExt;
    c.creation_flags(0x08000000);
    c
}
#[cfg(not(windows))]
fn _no_win(c: std::process::Command) -> std::process::Command { c }
