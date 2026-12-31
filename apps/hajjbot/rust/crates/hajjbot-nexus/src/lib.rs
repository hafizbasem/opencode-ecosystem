//! HajjBot APEX-FLEET v4.6 — Distributed Tailscale Mesh (`BASEMASKA <-> XBASEMX <-> IPHONE173`)
//! Live RTT probing, atomic `logs/runtime/machines_fleet_runtime.json` persistence (git-clean!),
//! & HMAC-SHA256 signed work-stealing offload envelope (`#19 AĞ-KÖPRÜ`).

use anyhow::Result;
use chrono::Utc;
use hmac::{Hmac, Mac};
use serde::{Deserialize, Serialize};
use sha2::Sha256;
use std::net::SocketAddr;
use std::path::Path;
use std::process::Command;
use std::time::{Duration, Instant};
use tokio::net::TcpStream;

type HmacSha256 = Hmac<Sha256>;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MeshNodeState {
    pub id: String,
    pub hostname: String,
    pub tailscale_ip: String,
    pub role: String,
    pub online: bool,
    pub rtt_ms: Option<f64>,
    pub offload_ready: bool,
    pub probe_method: String,
    pub last_probe_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MeshProbeReport {
    pub ok: bool,
    pub engine: String,
    pub probed_at: String,
    pub online_count: usize,
    pub total_nodes: usize,
    pub offload_targets: Vec<String>,
    pub nodes: Vec<MeshNodeState>,
    pub elapsed_ms: f64,
}

pub fn sign_offload_payload(secret: &[u8], payload: &[u8]) -> String {
    let mut mac = HmacSha256::new_from_slice(secret).expect("HMAC key");
    mac.update(payload);
    let bytes = mac.finalize().into_bytes();
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

pub fn verify_offload_signature(secret: &[u8], payload: &[u8], sig_hex: &str) -> bool {
    sign_offload_payload(secret, payload).eq_ignore_ascii_case(sig_hex.trim())
}

fn read_tailscale_peers() -> std::collections::HashMap<String, bool> {
    let mut map = std::collections::HashMap::new();
    let out = _no_win(Command::new("tailscale")).args(["status", "--json"]).output();
    let Ok(o) = out else {
        return map;
    };
    if !o.status.success() {
        return map;
    }
    let Ok(v) = serde_json::from_slice::<serde_json::Value>(&o.stdout) else {
        return map;
    };
    if let Some(self_node) = v.get("Self")
        && let Some(ips) = self_node.get("TailscaleIPs").and_then(|x| x.as_array())
    {
        for ip in ips {
            if let Some(s) = ip.as_str() {
                map.insert(s.to_string(), true);
            }
        }
    }
    if let Some(peers) = v.get("Peer").and_then(|x| x.as_object()) {
        for peer in peers.values() {
            let online = peer.get("Online").and_then(|x| x.as_bool()).unwrap_or(false);
            if let Some(ips) = peer.get("TailscaleIPs").and_then(|x| x.as_array()) {
                for ip in ips {
                    if let Some(s) = ip.as_str() {
                        map.insert(s.to_string(), online);
                    }
                }
            }
        }
    }
    map
}

async fn tcp_rtt_ms(ip: &str, ports: &[u16]) -> Option<f64> {
    for &port in ports {
        let Ok(addr) = format!("{ip}:{port}").parse::<SocketAddr>() else {
            continue;
        };
        let t0 = Instant::now();
        if let Ok(Ok(_stream)) = tokio::time::timeout(Duration::from_millis(650), TcpStream::connect(addr)).await {
            return Some((t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0);
        }
    }
    None
}

pub async fn probe_fleet_mesh(root: &Path, persist: bool) -> Result<MeshProbeReport> {
    let t0 = Instant::now();
    let now = Utc::now().to_rfc3339();
    let ts_peers = read_tailscale_peers();

    let defs = [
        ("basemaska", "BASEMASKA", "100.x.x.x", "primary_wa_opencode", vec![8766u16, 8765, 28894, 28900]),
        ("xbasemx", "XBASEMX", "100.x.x.x", "worker_discovery_onnx_offload", vec![28894u16, 28900, 8765, 22]),
        ("iphone173", "IPHONE173", "100.x.x.x", "mobile_operator_cockpit", vec![62078u16, 80, 443]),
    ];

    let mut nodes = Vec::new();
    let mut offload_targets = Vec::new();
    let mut online_count = 0usize;

    for (id, host, ip, role, ports) in defs {
        let ts_online = ts_peers.get(ip).copied().unwrap_or(false);
        let rtt = if id == "basemaska" {
            tcp_rtt_ms("127.0.0.1", &ports).await.or(Some(0.2))
        } else {
            tcp_rtt_ms(ip, &ports).await
        };
        let online = ts_online || rtt.is_some();
        if online {
            online_count += 1;
        }
        let offload_ready = id == "xbasemx" && online && rtt.is_some();
        if offload_ready {
            offload_targets.push(host.to_string());
        }
        nodes.push(MeshNodeState {
            id: id.to_string(),
            hostname: host.to_string(),
            tailscale_ip: ip.to_string(),
            role: role.to_string(),
            online,
            rtt_ms: rtt,
            offload_ready,
            probe_method: if ts_peers.contains_key(ip) {
                "tailscale_status+tcp".to_string()
            } else {
                "tcp_only".to_string()
            },
            last_probe_at: now.clone(),
        });
    }

    let report = MeshProbeReport {
        ok: true,
        engine: "rust-v4.6-tailscale-nexus".to_string(),
        probed_at: now,
        online_count,
        total_nodes: nodes.len(),
        offload_targets,
        nodes,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    };

    if persist {
        let rt_path = root.join("logs").join("runtime").join("machines_fleet_runtime.json");
        if let Some(p) = rt_path.parent() {
            let _ = std::fs::create_dir_all(p);
        }
        let tmp = rt_path.with_extension("json.tmp");
        let _ = std::fs::write(&tmp, serde_json::to_string_pretty(&report)?);
        let _ = std::fs::rename(&tmp, &rt_path);
    }

    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hmac_offload_signature_roundtrip() {
        let sig = sign_offload_payload(b"fleet-secret", b"{\"job\":\"cdx\"}");
        assert!(verify_offload_signature(b"fleet-secret", b"{\"job\":\"cdx\"}", &sig));
        assert!(!verify_offload_signature(b"wrong-secret", b"{\"job\":\"cdx\"}", &sig));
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
