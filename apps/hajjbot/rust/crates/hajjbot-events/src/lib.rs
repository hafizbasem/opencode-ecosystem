//! HajjBot APEX-FLEET v4.6 — Event Sourcing, Broadcast Bus, Dead-Letter Queue (DLQ),
//! & Tamper-Evident SHA-256 Hash-Chained Audit Ledger.

use anyhow::Result;
use chrono::Utc;
use fs4::fs_std::FileExt;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::fs::{OpenOptions, create_dir_all};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use tokio::sync::broadcast;
use uuid::Uuid;

/// K-90: Process-local mutex paired with cross-process `fs4` exclusive file lock so
/// concurrent `PULSE_PUSH_V2` tokio tasks AND separate `hj.exe` / `hajjbotd.exe` processes
/// NEVER race on `last_hash()` or interleave `}{` writes in `fleet-events-chain.jsonl`.
static LEDGER_WRITE_MUTEX: OnceLock<Mutex<()>> = OnceLock::new();

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum FleetEventKind {
    CandidateDiscovered,
    CandidateValidated,
    JoinAttempted,
    JoinSucceeded,
    AlreadyMemberBlocked,
    OutboxQueued,
    OutboxDelivered,
    AutomationFailed,
    WaTabStateChanged,
    PluginIntervention,
    MachineHealthChanged,
    ListSyncRequired,
    QrInviteDecoded,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EventEnvelope {
    pub id: String,
    pub ts: String,
    pub kind: FleetEventKind,
    pub source: String,
    pub payload: serde_json::Value,
    pub prev_sha256: String,
    pub sha256: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ChainVerifyReport {
    pub ok: bool,
    pub total_entries: usize,
    pub broken_at_line: Option<usize>,
    pub head_sha256: String,
}

fn compute_entry_hash(id: &str, ts: &str, kind: &FleetEventKind, source: &str, payload: &serde_json::Value, prev: &str) -> String {
    let mut h = Sha256::new();
    h.update(prev.as_bytes());
    h.update(b"|");
    h.update(id.as_bytes());
    h.update(b"|");
    h.update(ts.as_bytes());
    h.update(b"|");
    h.update(serde_json::to_string(kind).unwrap_or_default().as_bytes());
    h.update(b"|");
    h.update(source.as_bytes());
    h.update(b"|");
    h.update(serde_json::to_string(payload).unwrap_or_default().as_bytes());
    format!("{:x}", h.finalize())
}

pub struct EventLedger {
    path: PathBuf,
    lock_path: PathBuf,
    dlq_path: PathBuf,
    tx: broadcast::Sender<EventEnvelope>,
}

impl EventLedger {
    pub fn open(root: &Path) -> Result<Self> {
        let logs = root.join("logs");
        create_dir_all(&logs)?;
        let (tx, _) = broadcast::channel(512);
        Ok(Self {
            path: logs.join("fleet-events-chain.jsonl"),
            lock_path: logs.join("fleet-events-chain.lock"),
            dlq_path: logs.join("dlq.jsonl"),
            tx,
        })
    }

    pub fn subscribe(&self) -> broadcast::Receiver<EventEnvelope> {
        self.tx.subscribe()
    }

    pub fn last_hash(&self) -> String {
        if let Ok(raw) = std::fs::read_to_string(&self.path)
            && let Some(last) = raw.lines().rev().find(|l| !l.trim().is_empty())
            && let Ok(env) = serde_json::from_str::<EventEnvelope>(last)
        {
            return env.sha256;
        }
        "GENESIS_00000000000000000000000000000000000000000000000000000000".to_string()
    }

    pub fn emit(&self, kind: FleetEventKind, source: &str, payload: serde_json::Value) -> Result<EventEnvelope> {
        // K-90: Serialize both intra-process (tokio tasks) and inter-process (`hj` vs `hajjbotd`) writes.
        let _in_proc = LEDGER_WRITE_MUTEX
            .get_or_init(|| Mutex::new(()))
            .lock()
            .unwrap_or_else(|e| e.into_inner());
        let lock_file = OpenOptions::new()
            .create(true)
            .read(true)
            .write(true)
            .open(&self.lock_path)?;
        lock_file.lock_exclusive()?;

        let res = (|| -> Result<EventEnvelope> {
            let id = format!("ev_{}", Uuid::new_v4().simple());
            let ts = Utc::now().to_rfc3339();
            let prev = self.last_hash();
            let sha256 = compute_entry_hash(&id, &ts, &kind, source, &payload, &prev);
            let env = EventEnvelope {
                id,
                ts,
                kind,
                source: source.to_string(),
                payload,
                prev_sha256: prev,
                sha256,
            };
            let mut f = OpenOptions::new().create(true).append(true).open(&self.path)?;
            let line = format!("{}\n", serde_json::to_string(&env)?);
            f.write_all(line.as_bytes())?;
            f.flush()?;
            Ok(env)
        })();

        let _ = lock_file.unlock();
        let env = res?;
        let _ = self.tx.send(env.clone());
        Ok(env)
    }

    pub fn push_dlq(&self, source: &str, reason: &str, raw_item: serde_json::Value) -> Result<()> {
        let mut f = OpenOptions::new().create(true).append(true).open(&self.dlq_path)?;
        let rec = serde_json::json!({
            "ts": Utc::now().to_rfc3339(),
            "source": source,
            "reason": reason,
            "item": raw_item,
        });
        writeln!(f, "{}", serde_json::to_string(&rec)?)?;
        Ok(())
    }

    pub fn verify_chain(&self) -> ChainVerifyReport {
        let Ok(raw) = std::fs::read_to_string(&self.path) else {
            return ChainVerifyReport {
                ok: true,
                total_entries: 0,
                broken_at_line: None,
                head_sha256: "GENESIS".to_string(),
            };
        };
        let mut expected_prev = "GENESIS_00000000000000000000000000000000000000000000000000000000".to_string();
        let mut count = 0usize;
        for (idx, line) in raw.lines().enumerate() {
            if line.trim().is_empty() {
                continue;
            }
            count += 1;
            let Ok(env) = serde_json::from_str::<EventEnvelope>(line) else {
                return ChainVerifyReport { ok: false, total_entries: count, broken_at_line: Some(idx + 1), head_sha256: expected_prev };
            };
            let recomputed = compute_entry_hash(&env.id, &env.ts, &env.kind, &env.source, &env.payload, &expected_prev);
            if env.prev_sha256 != expected_prev || env.sha256 != recomputed {
                return ChainVerifyReport { ok: false, total_entries: count, broken_at_line: Some(idx + 1), head_sha256: expected_prev };
            }
            expected_prev = env.sha256;
        }
        ChainVerifyReport {
            ok: true,
            total_entries: count,
            broken_at_line: None,
            head_sha256: expected_prev,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hash_chain_verifies_and_detects_tampering() {
        let tmp = std::env::temp_dir().join(format!("hajjbot_ev_{}", Uuid::new_v4().simple()));
        let ledger = EventLedger::open(&tmp).unwrap();
        ledger.emit(FleetEventKind::CandidateDiscovered, "dizin-rs", serde_json::json!({"n": 3})).unwrap();
        ledger.emit(FleetEventKind::JoinSucceeded, "katilim", serde_json::json!({"ok": true})).unwrap();
        let rep = ledger.verify_chain();
        assert!(rep.ok);
        assert_eq!(rep.total_entries, 2);

        // Tamper with line 1 -> chain MUST break!
        let p = tmp.join("logs").join("fleet-events-chain.jsonl");
        let tampered = std::fs::read_to_string(&p).unwrap().replace("\"n\":3", "\"n\":999");
        std::fs::write(&p, tampered).unwrap();
        let bad = ledger.verify_chain();
        assert!(!bad.ok);
        assert_eq!(bad.broken_at_line, Some(1));
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn k90_concurrent_emits_preserve_sha256_chain() {
        use std::sync::Arc;
        let tmp = std::env::temp_dir().join(format!("hajjbot_ev_conc_{}", Uuid::new_v4().simple()));
        let ledger = Arc::new(EventLedger::open(&tmp).unwrap());
        let mut handles = Vec::new();
        for t in 0..8 {
            let l = Arc::clone(&ledger);
            handles.push(std::thread::spawn(move || {
                for i in 0..10 {
                    l.emit(
                        FleetEventKind::PluginIntervention,
                        "PULSE_PUSH_V2",
                        serde_json::json!({"thread": t, "i": i}),
                    )
                    .unwrap();
                }
            }));
        }
        for h in handles {
            h.join().unwrap();
        }
        let rep = ledger.verify_chain();
        assert!(rep.ok, "concurrent chain broke at {:?}", rep.broken_at_line);
        assert_eq!(rep.total_entries, 80);
        let _ = std::fs::remove_dir_all(&tmp);
    }
}
