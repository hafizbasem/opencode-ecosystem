//! #69 hajjbot-unified-bridge — Typed Inter-Agent Protocol v4 (`BusEnvelope`),
//! Circular Loop Breaker (`hop_depth <= 3`), 10-Min QR Alarm Dedupe & DomainScope Firewall.

use anyhow::{Result, bail};
use chrono::Utc;
use hajjbot_unified_kernel::{DomainScope, enforce_domain_firewall};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::fs::OpenOptions;
use std::io::Write;
use std::path::{Path, PathBuf};

pub fn default_unified_bus_path() -> PathBuf {
    PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\logs\unified-bus-v4.jsonl")
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BusEnvelope {
    pub msg_id: String,
    pub from_agent: String,
    pub to_agent: String,
    pub domain_scope: DomainScope,
    pub target_chat: String,
    pub kind: String, // SAGLIK | QR-DURUM | ARASTIRMA-ISTEK | FIRSAT-ADAYI | COMPACT-EMRI | BACKUP-ONAY
    pub hop_depth: u8,
    pub correlation_id: String,
    pub payload: String,
    pub sha256: String,
    pub ts: String,
}

fn hash_hex(s: &str) -> String {
    let mut h = Sha256::new();
    h.update(s.as_bytes());
    format!("{:x}", h.finalize())[..16].to_string()
}

/// Dispatch a typed inter-agent message with loop breaking, QR dedupe, and DomainScope firewall.
pub fn dispatch_unified_message(
    log_path: impl AsRef<Path>,
    from_agent: &str,
    to_agent: &str,
    domain_scope: DomainScope,
    target_chat: &str,
    kind: &str,
    hop_depth: u8,
    correlation_id: &str,
    payload: &str,
) -> Result<BusEnvelope> {
    if hop_depth > 3 {
        bail!("CIRCULAR_DELEGATION_BLOCKED: hop_depth={hop_depth} > 3 (corr={correlation_id})");
    }
    if from_agent.eq_ignore_ascii_case(to_agent) {
        bail!("SELF_LOOP_BLOCKED: agent '{from_agent}' cannot delegate to itself");
    }
    enforce_domain_firewall(domain_scope, target_chat, payload)?;

    // QR alarm 10-minute dedupe check
    let lp = log_path.as_ref();
    let now = Utc::now();
    if kind == "QR-DURUM" && lp.exists() {
        let raw = std::fs::read_to_string(lp).unwrap_or_default();
        for line in raw.lines().rev().take(20) {
            if let Ok(prev) = serde_json::from_str::<BusEnvelope>(line) {
                if prev.kind == "QR-DURUM" {
                    if let Ok(pts) = chrono::DateTime::parse_from_rfc3339(&prev.ts) {
                        if (now.timestamp() - pts.timestamp()).abs() < 600 {
                            return Ok(prev); // Deduplicated!
                        }
                    }
                }
            }
        }
    }

    let ts = now.to_rfc3339();
    let sig = hash_hex(&format!("{from_agent}|{to_agent}|{kind}|{correlation_id}|{payload}|{ts}"));
    let env = BusEnvelope {
        msg_id: format!("ub4_{}_{}", now.format("%Y%m%d_%H%M%S"), &sig[..8]),
        from_agent: from_agent.into(),
        to_agent: to_agent.into(),
        domain_scope,
        target_chat: target_chat.into(),
        kind: kind.into(),
        hop_depth,
        correlation_id: correlation_id.into(),
        payload: payload.into(),
        sha256: sig,
        ts,
    };

    if let Some(p) = lp.parent() {
        std::fs::create_dir_all(p)?;
    }
    let mut f = OpenOptions::new().create(true).append(true).open(lp)?;
    writeln!(f, "{}", serde_json::to_string(&env)?)?;
    Ok(env)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn enforces_hop_limit_qr_dedupe_and_domain_isolation() {
        let dir = std::env::temp_dir().join(format!("uni_br_{}", std::process::id()));
        let lp = dir.join("bus.jsonl");
        let _ = std::fs::remove_dir_all(&dir);

        // Hop > 3 blocked
        assert!(dispatch_unified_message(&lp, "ADHAM", "KASIF", DomainScope::HajjBotPublic, "", "ARASTIRMA-ISTEK", 4, "c1", "q").is_err());

        // Cross-domain blocked
        assert!(dispatch_unified_message(&lp, "KATILIM", "ADHAM", DomainScope::HajjBotPublic, "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "SAGLIK", 1, "c2", "hi").is_err());

        // QR dedupe returns same msg_id within 10m
        let q1 = dispatch_unified_message(&lp, "GOZ-OCR", "KOMUTAN", DomainScope::HajjBotPublic, "", "QR-DURUM", 1, "qr1", "wa_qr").unwrap();
        let q2 = dispatch_unified_message(&lp, "ADHAM-IZLE", "KOMUTAN", DomainScope::HajjBotPublic, "", "QR-DURUM", 1, "qr2", "wa_qr").unwrap();
        assert_eq!(q1.msg_id, q2.msg_id);

        let _ = std::fs::remove_dir_all(&dir);
    }
}
