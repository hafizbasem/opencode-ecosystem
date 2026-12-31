//! Crate #83 (v18.0.0): Dual-Slot A/B Atomic Snapshot + SHA-256 + Dual-SQLite WAL Checkpoint + Boot Journal.
use anyhow::Result;
use chrono::Utc;
use rusqlite::Connection;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PhoenixSnapshot {
    pub version: String,
    pub seq: u64,
    pub boot_uuid: String,
    pub clean_shutdown: bool,
    pub shutdown_kind: String,
    pub created_at: String,
    pub hajjbot_wal_ok: bool,
    pub adham_wal_ok: bool,
    pub active_services: Vec<String>,
    pub pending_outbox: usize,
    pub eligible_tr: usize,
    pub sha256: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SlotRecoveryReport {
    pub ok: bool,
    pub selected_slot: String,
    pub clean_shutdown: bool,
    pub needs_wal_recovery: bool,
    pub seq: u64,
    pub snapshot: Option<PhoenixSnapshot>,
    pub elapsed_ms: f64,
}

pub fn phoenix_dir(root: &Path) -> PathBuf {
    root.join("data").join("phoenix")
}

fn compute_snap_hash(s: &PhoenixSnapshot) -> String {
    let mut c = s.clone();
    c.sha256.clear();
    let raw = serde_json::to_vec(&c).unwrap_or_default();
    let mut h = Sha256::new();
    h.update(&raw);
    format!("{:x}", h.finalize())
}

pub fn checkpoint_sqlite_wal(db_path: &Path) -> bool {
    if !db_path.exists() {
        return false;
    }
    let Ok(conn) = Connection::open(db_path) else {
        return false;
    };
    let _ = conn.busy_timeout(std::time::Duration::from_secs(2));
    let _ = conn.execute_batch("PRAGMA wal_checkpoint(TRUNCATE);");
    conn.query_row("PRAGMA quick_check;", [], |r| r.get::<_, String>(0))
        .map(|s| s.eq_ignore_ascii_case("ok"))
        .unwrap_or(false)
}

pub fn write_ab_snapshot(
    root: &Path,
    boot_uuid: &str,
    clean_shutdown: bool,
    shutdown_kind: &str,
    active_services: Vec<String>,
    pending_outbox: usize,
    eligible_tr: usize,
) -> Result<PhoenixSnapshot> {
    let dir = phoenix_dir(root);
    fs::create_dir_all(&dir)?;

    let prev = recover_best_slot(root);
    let next_seq = prev.seq + 1;
    let slot_name = if next_seq % 2 == 1 { "slot_a.json" } else { "slot_b.json" };

    let h_ok = checkpoint_sqlite_wal(&root.join("data").join("hajjbot.sqlite3"));
    let a_ok = checkpoint_sqlite_wal(&root.join("data").join("adham_offers.sqlite3"));

    let mut snap = PhoenixSnapshot {
        version: "19.0.0".into(),
        seq: next_seq,
        boot_uuid: boot_uuid.into(),
        clean_shutdown,
        shutdown_kind: shutdown_kind.into(),
        created_at: Utc::now().to_rfc3339(),
        hajjbot_wal_ok: h_ok,
        adham_wal_ok: a_ok,
        active_services,
        pending_outbox,
        eligible_tr,
        sha256: String::new(),
    };
    snap.sha256 = compute_snap_hash(&snap);

    let tmp = dir.join(format!("{slot_name}.tmp"));
    let dst = dir.join(slot_name);
    fs::write(&tmp, serde_json::to_vec_pretty(&snap)?)?;
    fs::rename(&tmp, &dst)?;
    let _ = fs::write(dir.join("active.ptr"), slot_name);

    let jline = format!(
        "{}\n",
        serde_json::json!({
            "ts": snap.created_at,
            "seq": snap.seq,
            "slot": slot_name,
            "kind": snap.shutdown_kind,
            "clean": snap.clean_shutdown,
            "wal_ok": snap.hajjbot_wal_ok && snap.adham_wal_ok,
            "sha256": &snap.sha256[..16],
        })
    );
    use std::io::Write;
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(dir.join("boot_journal.jsonl")) {
        let _ = f.write_all(jline.as_bytes());
    }
    Ok(snap)
}

fn read_verified_slot(path: &Path) -> Option<PhoenixSnapshot> {
    let raw = fs::read_to_string(path).ok()?;
    let snap: PhoenixSnapshot = serde_json::from_str(&raw).ok()?;
    if compute_snap_hash(&snap) == snap.sha256 {
        Some(snap)
    } else {
        None
    }
}

pub fn recover_best_slot(root: &Path) -> SlotRecoveryReport {
    let t0 = Instant::now();
    let dir = phoenix_dir(root);
    let sa = read_verified_slot(&dir.join("slot_a.json"));
    let sb = read_verified_slot(&dir.join("slot_b.json"));
    let (selected, chosen) = match (sa, sb) {
        (Some(a), Some(b)) => {
            if a.seq >= b.seq { ("slot_a", Some(a)) } else { ("slot_b", Some(b)) }
        }
        (Some(a), None) => ("slot_a", Some(a)),
        (None, Some(b)) => ("slot_b", Some(b)),
        (None, None) => ("rebuild_from_sqlite", None),
    };
    let clean = chosen.as_ref().map(|s| s.clean_shutdown).unwrap_or(false);
    let seq = chosen.as_ref().map(|s| s.seq).unwrap_or(0);
    SlotRecoveryReport {
        ok: true,
        selected_slot: selected.into(),
        clean_shutdown: clean,
        needs_wal_recovery: !clean || chosen.is_none(),
        seq,
        snapshot: chosen,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 100000.0).round() / 100.0,
    }
}

pub fn read_boot_journal(root: &Path, limit: usize) -> Vec<serde_json::Value> {
    let p = phoenix_dir(root).join("boot_journal.jsonl");
    let Ok(txt) = fs::read_to_string(p) else { return vec![]; };
    txt.lines()
        .rev()
        .take(limit.max(1))
        .filter_map(|l| serde_json::from_str(l).ok())
        .collect()
}
