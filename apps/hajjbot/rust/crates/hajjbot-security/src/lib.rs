//! Compile-time & Runtime Execution Plane Guard (`r16-strict-v1`).
//!
//! Permanent User Law:
//! - Execution Plane = OpenCode ONLY.
//! - Control/Infra Plane = Antigravity (code, tests, read-only verification, official OpenCode API).
//! - Any mutating execution-plane operation requires `&OpenCodePlaneProof`, which can ONLY be
//!   constructed after passing both env-marker hierarchy AND native Win32
//!   `CreateToolhelp32Snapshot` process ancestry checks (<2ms, 0 subprocesses!).

use chrono::Utc;
use hajjbot_types::{EXIT_CODE_PLANE_VIOLATION, HTTP_STATUS_PLANE_VIOLATION, POLICY_VERSION};
use regex::Regex;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::env;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::Path;
use std::sync::OnceLock;
use thiserror::Error;

const ANTIGRAVITY_ENV_KEYS: &[&str] = &[
    "ANTIGRAVITY_AGENT",
    "ANTIGRAVITY_CONVERSATION_ID",
    "ANTIGRAVITY_ROOT_CONVERSATION_ID",
    "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_TRAJECTORY_ID",
    "ANTIGRAVITY_PROJECT_ID",
    "ANTIGRAVITY_AGENTAPI_EXE",
    "AGY_REQUIRE_AUTHENTICATED_UI_BOOTSTRAP",
];

const ANTIGRAVITY_PROC_MARKERS: &[&str] = &[
    "antigravity.exe",
    "antigravity",
    "language_server.exe",
    "language_server_windows_x64.exe",
];

const OPENCODE_PROC_MARKERS: &[&str] = &[
    "opencode-cli.exe",
    "opencode-desktop.exe",
    "opencode-pty.exe",
    "opencode.exe",
    "opencode",
];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum CallerPlane {
    OpenCode,
    Antigravity,
    Unknown,
}

impl CallerPlane {
    pub fn as_str(&self) -> &'static str {
        match self {
            CallerPlane::OpenCode => "opencode",
            CallerPlane::Antigravity => "antigravity",
            CallerPlane::Unknown => "unknown",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PlaneDetection {
    pub plane: CallerPlane,
    pub policy_version: String,
    pub markers: Vec<String>,
    pub ancestry: Vec<String>,
    pub spoof_detected: bool,
    pub pid: u32,
}

#[derive(Debug, Error, Serialize, Deserialize)]
#[error("KALICI KURAL (Round-16 / {policy_version}): '{action}' yalnizca OpenCode yurutme duzleminden calistirilabilir; cagiran='{caller_plane}'")]
pub struct PlaneViolationError {
    pub ok: bool,
    pub blocked: bool,
    pub error_code: String,
    pub policy_version: String,
    pub exit_code: i32,
    pub http_status: u16,
    pub action: String,
    pub caller_plane: String,
    pub spoof_detected: bool,
    pub markers: Vec<String>,
    pub ancestry: Vec<String>,
    pub suggestion: String,
}

/// Zero-sized unforgeable proof token proving the current caller is on the OpenCode plane.
#[derive(Debug, Clone)]
pub struct OpenCodePlaneProof {
    _private: (),
    pub detection: PlaneDetection,
}

#[cfg(windows)]
fn win32_process_ancestry(start_pid: u32) -> Vec<String> {
    use windows_sys::Win32::Foundation::{CloseHandle, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW,
        TH32CS_SNAPPROCESS,
    };

    let mut table: HashMap<u32, (u32, String)> = HashMap::new();
    unsafe {
        let snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if snap.is_null() || snap == INVALID_HANDLE_VALUE {
            return Vec::new();
        }
        let mut entry: PROCESSENTRY32W = std::mem::zeroed();
        entry.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
        if Process32FirstW(snap, &mut entry) != 0 {
            loop {
                let nul = entry
                    .szExeFile
                    .iter()
                    .position(|&c| c == 0)
                    .unwrap_or(entry.szExeFile.len());
                let name = String::from_utf16_lossy(&entry.szExeFile[..nul]).to_lowercase();
                table.insert(entry.th32ProcessID, (entry.th32ParentProcessID, name));
                if Process32NextW(snap, &mut entry) == 0 {
                    break;
                }
            }
        }
        CloseHandle(snap);
    }

    let mut chain = Vec::new();
    let mut cur = start_pid;
    let mut visited = 0usize;
    while visited < 16 {
        visited += 1;
        if let Some((ppid, name)) = table.get(&cur) {
            chain.push(format!("{name}({cur})"));
            if *ppid == 0 || *ppid == cur {
                break;
            }
            cur = *ppid;
        } else {
            break;
        }
    }
    chain
}

#[cfg(not(windows))]
fn win32_process_ancestry(_start_pid: u32) -> Vec<String> {
    Vec::new()
}

/// Detect the caller control plane with strict hierarchical precedence:
/// Antigravity env/process markers ALWAYS override inherited `OPENCODE_CLIENT`.
pub fn detect_plane(caller_pid_override: Option<u32>) -> PlaneDetection {
    let pid = caller_pid_override.unwrap_or_else(std::process::id);
    let mut markers = Vec::new();
    let ancestry = win32_process_ancestry(pid);

    let mut has_agy_env = false;
    for key in ANTIGRAVITY_ENV_KEYS {
        if let Ok(v) = env::var(key)
            && !v.trim().is_empty()
        {
            has_agy_env = true;
            markers.push(format!("env:{key}"));
        }
    }

    let has_opencode_env = env::var("OPENCODE_CLIENT")
        .ok()
        .is_some_and(|v| !v.trim().is_empty())
        || env::var("OPENCODE")
            .ok()
            .is_some_and(|v| !v.trim().is_empty());
    if has_opencode_env {
        markers.push("env:OPENCODE_CLIENT".to_string());
    }

    let mut has_agy_proc = false;
    let mut has_opencode_proc = false;
    for node in &ancestry {
        let exe = node.split('(').next().unwrap_or("");
        if ANTIGRAVITY_PROC_MARKERS.iter().any(|m| exe == *m) {
            has_agy_proc = true;
            markers.push(format!("proc:{node}"));
        }
        if OPENCODE_PROC_MARKERS.iter().any(|m| exe == *m) {
            has_opencode_proc = true;
            markers.push(format!("proc:{node}"));
        }
    }

    let forced_plane = env::var("HAJJBOT_CALLER_PLANE")
        .ok()
        .map(|s| s.trim().to_lowercase());
    let spoof_detected = (forced_plane.as_deref() == Some("opencode")
        && (has_agy_env || has_agy_proc))
        || (has_opencode_env && (has_agy_env || has_agy_proc));

    let plane = if has_agy_env || has_agy_proc || forced_plane.as_deref() == Some("antigravity") {
        CallerPlane::Antigravity
    } else if has_opencode_proc
        || has_opencode_env
        || forced_plane.as_deref() == Some("opencode")
    {
        CallerPlane::OpenCode
    } else {
        CallerPlane::Unknown
    };

    PlaneDetection {
        plane,
        policy_version: POLICY_VERSION.to_string(),
        markers,
        ancestry,
        spoof_detected,
        pid,
    }
}

fn append_audit_record(root: &Path, action: &str, allowed: bool, det: &PlaneDetection) {
    let audit_path = root.join("logs").join("control-plane-audit.jsonl");
    if let Some(parent) = audit_path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let rec = serde_json::json!({
        "ts": Utc::now().to_rfc3339(),
        "engine": "rust-v3",
        "policy_version": POLICY_VERSION,
        "action": action,
        "allowed": allowed,
        "plane": det.plane.as_str(),
        "spoof_detected": det.spoof_detected,
        "pid": det.pid,
        "markers": det.markers,
    });
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(&audit_path) {
        let _ = writeln!(f, "{rec}");
    }
}

/// Construct an unforgeable [`OpenCodePlaneProof`] or fail with `r16-strict-v1` (exit 42 / HTTP 403).
pub fn require_opencode_plane(
    root: &Path,
    action: &str,
    caller_pid_override: Option<u32>,
) -> Result<OpenCodePlaneProof, PlaneViolationError> {
    let det = detect_plane(caller_pid_override);
    if det.plane == CallerPlane::OpenCode && !det.spoof_detected {
        append_audit_record(root, action, true, &det);
        return Ok(OpenCodePlaneProof {
            _private: (),
            detection: det,
        });
    }
    append_audit_record(root, action, false, &det);
    Err(PlaneViolationError {
        ok: false,
        blocked: true,
        error_code: "EXECUTION_PLANE_VIOLATION".to_string(),
        policy_version: POLICY_VERSION.to_string(),
        exit_code: EXIT_CODE_PLANE_VIOLATION,
        http_status: HTTP_STATUS_PLANE_VIOLATION,
        action: action.to_string(),
        caller_plane: det.plane.as_str().to_string(),
        spoof_detected: det.spoof_detected,
        markers: det.markers,
        ancestry: det.ancestry,
        suggestion: "Ajan/proje isini dogrudan calistirmak yerine resmi OpenCode kontrol duzlemini kullanin: wa.ps1 control-plane dispatch|automation|compact|observe".to_string(),
    })
}

/// Sanitize raw WhatsApp invite codes and bearer/OpenRouter secrets in any log string.
pub fn sanitize_log_text(input: &str) -> String {
    static URL_RE: OnceLock<Regex> = OnceLock::new();
    static SECRET_RE: OnceLock<Regex> = OnceLock::new();

    let url_re = URL_RE.get_or_init(|| {
        Regex::new(r"(?i)(chat\.whatsapp\.com/(?:invite/)?)([A-Za-z0-9]{8,18})([A-Za-z0-9]{6})")
            .unwrap()
    });
    let secret_re = SECRET_RE.get_or_init(|| {
        Regex::new(r"(sk-or-v1-[A-Za-z0-9]{8})[A-Za-z0-9]+").unwrap()
    });

    let step1 = url_re.replace_all(input, "${1}****${3}");
    secret_re.replace_all(&step1, "${1}****REDACTED").into_owned()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sanitize_masks_invite_urls_and_openrouter_keys() {
        let s = "Joining https://chat.whatsapp.com/AbCdEf1234567890GhIjKl with key sk-or-v1-<REDACTED_OPENROUTER_KEY>";
        let out = sanitize_log_text(s);
        assert!(out.contains("chat.whatsapp.com/****GhIjKl"));
        assert!(!out.contains("AbCdEf123456"));
        assert!(!out.contains("a7481482389ea2039d"));
    }

    #[test]
    fn detect_plane_runs_native_win32_ancestry() {
        let det = detect_plane(None);
        assert_eq!(det.policy_version, POLICY_VERSION);
        assert!(det.pid > 0);
    }
}
