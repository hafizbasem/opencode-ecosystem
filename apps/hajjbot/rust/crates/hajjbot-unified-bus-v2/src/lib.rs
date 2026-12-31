//! Crate #76: Merkle-Sealed Unified Bus v2 merging agent_bus + unified_omni_bus for all 21 agents.
use anyhow::Result;
use chrono::Utc;
use fs4::fs_std::FileExt;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::fs::OpenOptions;
use std::io::Write;
use std::path::{Path, PathBuf};

pub fn default_bus_v2_path() -> PathBuf {
    PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\unified_bus_v2.jsonl")
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UnifiedBusEventV2 {
    pub id: String,
    pub ts: String,
    pub from: String,
    pub to: String,
    pub domain: String,
    pub kind: String,
    pub priority: String,
    pub correlation_id: String,
    pub payload: String,
    pub merkle_leaf_sha256: String,
}

fn sha256_hex(input: &str) -> String {
    let mut h = Sha256::new();
    h.update(input.as_bytes());
    let d = h.finalize();
    let mut s = String::with_capacity(64);
    for b in d { use std::fmt::Write; let _ = write!(&mut s, "{b:02x}"); }
    s
}

pub fn post_v2(path: &Path, from: &str, to: &str, domain: &str, kind: &str, priority: &str, corr: &str, payload: &str) -> Result<UnifiedBusEventV2> {
    if let Some(p) = path.parent() { std::fs::create_dir_all(p)?; }
    let ts = Utc::now().to_rfc3339();
    let raw = format!("{ts}|{from}|{to}|{domain}|{kind}|{priority}|{corr}|{payload}");
    let leaf = sha256_hex(&raw);
    let ev = UnifiedBusEventV2 {
        id: format!("ubus_{}", &leaf[..12]),
        ts, from: from.into(), to: to.into(), domain: domain.into(),
        kind: kind.into(), priority: priority.into(), correlation_id: corr.into(),
        payload: payload.into(), merkle_leaf_sha256: leaf,
    };
    let lf = OpenOptions::new().create(true).read(true).write(true).open(path.with_extension("lock"))?;
    lf.lock_exclusive()?;
    {
        let mut f = OpenOptions::new().create(true).append(true).open(path)?;
        writeln!(f, "{}", serde_json::to_string(&ev)?)?;
    }
    let _ = FileExt::unlock(&lf);
    Ok(ev)
}

pub fn compute_merkle_root(path: &Path) -> Result<(usize, String)> {
    let raw = std::fs::read_to_string(path).unwrap_or_default();
    let mut leaves: Vec<String> = raw
        .lines()
        .filter_map(|l| serde_json::from_str::<UnifiedBusEventV2>(l).ok())
        .map(|e| e.merkle_leaf_sha256)
        .collect();
    let count = leaves.len();
    if leaves.is_empty() {
        return Ok((0, sha256_hex("empty")));
    }
    while leaves.len() > 1 {
        let mut next = Vec::with_capacity(leaves.len().div_ceil(2));
        for chunk in leaves.chunks(2) {
            let pair = if chunk.len() == 2 {
                format!("{}{}", chunk[0], chunk[1])
            } else {
                format!("{}{}", chunk[0], chunk[0])
            };
            next.push(sha256_hex(&pair));
        }
        leaves = next;
    }
    Ok((count, leaves[0].clone()))
}

pub fn tail_v2(path: &Path, limit: usize) -> Vec<UnifiedBusEventV2> {
    std::fs::read_to_string(path)
        .unwrap_or_default()
        .lines()
        .rev()
        .take(limit)
        .filter_map(|l| serde_json::from_str::<UnifiedBusEventV2>(l).ok())
        .collect()
}
