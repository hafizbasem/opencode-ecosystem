//! Crate #85 (v18.0.0): Zero-Flash 7-Service Process Supervisor & Boot-Epoch Stale Lock Reaper.
use anyhow::Result;
use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::fs;
use std::net::{SocketAddr, TcpStream};
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

#[cfg(windows)]
fn no_win(mut c: Command) -> Command {
    use std::os::windows::process::CommandExt;
    c.creation_flags(0x08000000 | 0x00000008);
    c
}
#[cfg(not(windows))]
fn no_win(c: Command) -> Command { c }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ServiceProbe {
    pub name: String,
    pub port: u16,
    pub wave: u8,
    pub optional_wsl: bool,
    pub up: bool,
    pub latency_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SupervisorReport {
    pub ok: bool,
    pub core_up: usize,
    pub core_total: usize,
    pub wsl_up: usize,
    pub services: Vec<ServiceProbe>,
    pub checked_at: String,
}

pub fn tcp_probe(port: u16, timeout_ms: u64) -> (bool, f64) {
    let t0 = Instant::now();
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let up = TcpStream::connect_timeout(&addr, Duration::from_millis(timeout_ms)).is_ok();
    (up, (t0.elapsed().as_secs_f64() * 100000.0).round() / 100.0)
}

pub fn inspect_all_7_services() -> SupervisorReport {
    let specs = [
        ("hajjbotd", 8766u16, 1u8, false),
        ("hajjbot-bloodd", 8767, 1, false),
        ("web-panel", 8765, 1, false),
        ("searxng-hydra", 8888, 1, false),
        ("wsl-blood-cdp", 9222, 2, true),
        ("wsl-fcb-v060", 8768, 2, true),
        ("wsl-blood-mcp", 8769, 2, true),
    ];
    let mut services = Vec::new();
    let mut core_up = 0usize;
    let mut core_total = 0usize;
    let mut wsl_up = 0usize;
    for (name, port, wave, opt) in specs {
        let (up, ms) = tcp_probe(port, 250);
        if opt {
            if up { wsl_up += 1; }
        } else {
            core_total += 1;
            if up { core_up += 1; }
        }
        services.push(ServiceProbe { name: name.into(), port, wave, optional_wsl: opt, up, latency_ms: ms });
    }
    SupervisorReport {
        ok: core_up == core_total,
        core_up,
        core_total,
        wsl_up,
        services,
        checked_at: Utc::now().to_rfc3339(),
    }
}

pub fn spawn_silent_detached(program: &str, args: &[&str], cwd: &Path) -> Result<u32> {
    let mut cmd = no_win(Command::new(program));
    cmd.args(args)
        .current_dir(cwd)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    let child = cmd.spawn()?;
    Ok(child.id())
}

pub fn reap_stale_locks(root: &Path, current_boot_uuid: &str) -> serde_json::Value {
    let mut reaped = Vec::new();
    let arb = root.join("data").join("wa_arbiter_state.json");
    if let Ok(raw) = fs::read_to_string(&arb) {
        if let Ok(mut v) = serde_json::from_str::<serde_json::Value>(&raw) {
            let holder = v.get("holder").and_then(|x| x.as_str()).unwrap_or("");
            let lock_boot = v.get("boot_uuid").and_then(|x| x.as_str()).unwrap_or("");
            if !holder.is_empty() && !lock_boot.is_empty() && lock_boot != current_boot_uuid {
                v["holder"] = serde_json::Value::Null;
                v["boot_uuid"] = serde_json::json!(current_boot_uuid);
                let _ = fs::write(&arb, serde_json::to_string_pretty(&v).unwrap_or_default());
                reaped.push("wa_arbiter_state.json");
            }
        }
    }
    let tmp_locks = [
        root.join("data").join("phoenix").join("boot.lock"),
        root.join("logs").join("sync.lock"),
    ];
    for p in tmp_locks {
        if p.exists() {
            let _ = fs::remove_file(&p);
            reaped.push("stale_tmp_lock");
        }
    }
    serde_json::json!({
        "ok": true,
        "boot_uuid": current_boot_uuid,
        "reaped_count": reaped.len(),
        "reaped": reaped,
    })
}

pub fn ensure_service_running(root: &Path, service: &str) -> Result<serde_json::Value> {
    let pyw = r"C:\Users\BasemAska\AppData\Local\Programs\Python\Python313\pythonw.exe";
    let bin = root.join("bin");
    match service {
        "hajjbotd" => {
            if tcp_probe(8766, 200).0 {
                return Ok(serde_json::json!({"ok": true, "service": service, "action": "already_up"}));
            }
            let exe = bin.join("hajjbotd.exe");
            let pid = spawn_silent_detached(exe.to_str().unwrap_or("hajjbotd.exe"), &["--port", "8766"], root)?;
            Ok(serde_json::json!({"ok": true, "service": service, "action": "started", "pid": pid}))
        }
        "hajjbot-bloodd" => {
            if tcp_probe(8767, 200).0 {
                return Ok(serde_json::json!({"ok": true, "service": service, "action": "already_up"}));
            }
            let sc = root.join("scripts").join("hajjbot_bloodd.py");
            let pid = spawn_silent_detached(pyw, &[sc.to_str().unwrap_or("")], root)?;
            Ok(serde_json::json!({"ok": true, "service": service, "action": "started", "pid": pid}))
        }
        "web-panel" => {
            if tcp_probe(8765, 200).0 {
                return Ok(serde_json::json!({"ok": true, "service": service, "action": "already_up"}));
            }
            let sc = root.join("scripts").join("run_webpanel_silent.pyw");
            let pid = spawn_silent_detached(pyw, &[sc.to_str().unwrap_or("")], root)?;
            Ok(serde_json::json!({"ok": true, "service": service, "action": "started", "pid": pid}))
        }
        "searxng-hydra" => {
            if tcp_probe(8888, 200).0 {
                return Ok(serde_json::json!({"ok": true, "service": service, "action": "already_up"}));
            }
            let sx = Path::new(r"C:\COMPUTERUSEAGENT\searxng-local");
            let spy = sx.join(".venv").join("Scripts").join("python.exe");
            let srv = sx.join("searx_hydra_server.py");
            let pid = spawn_silent_detached(spy.to_str().unwrap_or("python.exe"), &[srv.to_str().unwrap_or("")], sx)?;
            Ok(serde_json::json!({"ok": true, "service": service, "action": "started", "pid": pid}))
        }
        _ => Ok(serde_json::json!({"ok": false, "error": format!("unknown_service:{service}")})),
    }
}
