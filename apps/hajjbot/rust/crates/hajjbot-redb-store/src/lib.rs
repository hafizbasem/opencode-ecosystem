//! HajjBot v11.5 HYPER-RUST — Crate #48: `hajjbot-redb-store`
//!
//! Pure-Rust Embedded ACID Zero-Copy B-Tree KV Engine (`redb 2.4`) replacing fragile JSON rewrite storms:
//! - `DOMAIN_HEALTH`: per-domain circuit-breaker & hijack quarantine state
//! - `URL_TTL_SEEN`: 7-day TTL map for `wpg_git_done` & bio-hopper deduplication
//! - `INVITE_SEEN_KV`: `<20µs` 22-char invite code lookup before touching SQLite
//! - `YT_CHANNEL_PULSE`: YouTube Community Tab last-scanned cursors
//! - `MODAL_VERIFY_CACHE`: recent WhatsApp Web modal verdict cache

use anyhow::Result;
use chrono::{DateTime, Duration, Utc};
use redb::{Database, ReadableTable, ReadableTableMetadata, TableDefinition};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::Path;
use std::time::Instant;

pub const DEFAULT_REDB_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hajjbot_fast.redb";

const DOMAIN_HEALTH: TableDefinition<&str, &[u8]> = TableDefinition::new("domain_health");
const URL_TTL_SEEN: TableDefinition<&str, i64> = TableDefinition::new("url_ttl_seen");
const INVITE_SEEN_KV: TableDefinition<&str, u8> = TableDefinition::new("invite_seen_kv");
const YT_CHANNEL_PULSE: TableDefinition<&str, &[u8]> = TableDefinition::new("yt_channel_pulse");
const MODAL_VERIFY_CACHE: TableDefinition<&str, &[u8]> = TableDefinition::new("modal_verify_cache");

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RedbStatsReport {
    pub ok: bool,
    pub engine: String,
    pub path: String,
    pub domain_health_rows: u64,
    pub url_ttl_seen_rows: u64,
    pub invite_seen_rows: u64,
    pub yt_channel_pulse_rows: u64,
    pub modal_cache_rows: u64,
    pub read_latency_us: f64,
    pub file_bytes: u64,
}

pub struct FastRedbStore {
    path: String,
    db: Database,
}

impl FastRedbStore {
    pub fn open_default() -> Result<Self> {
        Self::open(Path::new(DEFAULT_REDB_PATH))
    }

    pub fn open(path: &Path) -> Result<Self> {
        if let Some(parent) = path.parent() {
            std::fs::create_dir_all(parent)?;
        }
        let db = Database::create(path)?;
        let wtxn = db.begin_write()?;
        {
            let _ = wtxn.open_table(DOMAIN_HEALTH)?;
            let _ = wtxn.open_table(URL_TTL_SEEN)?;
            let _ = wtxn.open_table(INVITE_SEEN_KV)?;
            let _ = wtxn.open_table(YT_CHANNEL_PULSE)?;
            let _ = wtxn.open_table(MODAL_VERIFY_CACHE)?;
        }
        wtxn.commit()?;
        Ok(Self {
            path: path.display().to_string(),
            db,
        })
    }

    pub fn put_domain_health(&self, domain: &str, payload: &[u8]) -> Result<()> {
        let wtxn = self.db.begin_write()?;
        {
            let mut tbl = wtxn.open_table(DOMAIN_HEALTH)?;
            tbl.insert(domain, payload)?;
        }
        wtxn.commit()?;
        Ok(())
    }

    pub fn get_domain_health(&self, domain: &str) -> Result<Option<Vec<u8>>> {
        let rtxn = self.db.begin_read()?;
        let tbl = rtxn.open_table(DOMAIN_HEALTH)?;
        Ok(tbl.get(domain)?.map(|g| g.value().to_vec()))
    }

    pub fn mark_url_seen(&self, url: &str, ttl_days: i64) -> Result<()> {
        let expires = (Utc::now() + Duration::days(ttl_days.max(1))).timestamp();
        let wtxn = self.db.begin_write()?;
        {
            let mut tbl = wtxn.open_table(URL_TTL_SEEN)?;
            tbl.insert(url, expires)?;
        }
        wtxn.commit()?;
        Ok(())
    }

    pub fn is_url_seen_fresh(&self, url: &str) -> Result<bool> {
        let now = Utc::now().timestamp();
        let rtxn = self.db.begin_read()?;
        let tbl = rtxn.open_table(URL_TTL_SEEN)?;
        Ok(tbl.get(url)?.is_some_and(|g| g.value() > now))
    }

    pub fn sweep_expired_urls(&self) -> Result<usize> {
        let now = Utc::now().timestamp();
        let mut expired_keys = Vec::new();
        {
            let rtxn = self.db.begin_read()?;
            let tbl = rtxn.open_table(URL_TTL_SEEN)?;
            for item in tbl.iter()? {
                let (k, v) = item?;
                if v.value() <= now {
                    expired_keys.push(k.value().to_string());
                }
            }
        }
        if expired_keys.is_empty() {
            return Ok(0);
        }
        let wtxn = self.db.begin_write()?;
        {
            let mut tbl = wtxn.open_table(URL_TTL_SEEN)?;
            for k in &expired_keys {
                let _ = tbl.remove(k.as_str());
            }
        }
        wtxn.commit()?;
        Ok(expired_keys.len())
    }

    pub fn put_seen_codes_batch(&self, codes: &[String]) -> Result<usize> {
        if codes.is_empty() {
            return Ok(0);
        }
        let wtxn = self.db.begin_write()?;
        let mut added = 0usize;
        {
            let mut tbl = wtxn.open_table(INVITE_SEEN_KV)?;
            for c in codes {
                if tbl.get(c.as_str())?.is_none() {
                    tbl.insert(c.as_str(), 1u8)?;
                    added += 1;
                }
            }
        }
        wtxn.commit()?;
        Ok(added)
    }

    #[optimize(speed)]
    pub fn contains_invite_code(&self, code: &str) -> Result<bool> {
        let rtxn = self.db.begin_read()?;
        let tbl = rtxn.open_table(INVITE_SEEN_KV)?;
        Ok(tbl.get(code)?.is_some())
    }

    /// Migrate legacy JSON files (`wpg_git_done.json`, `domain_health_registry.json`) into zero-copy `redb 2` ACID tables.
    pub fn migrate_legacy_json(&self, data_dir: &Path) -> Result<(usize, usize)> {
        let mut urls_migrated = 0usize;
        let mut doms_migrated = 0usize;
        let now = Utc::now();
        let default_exp = (now + Duration::days(7)).timestamp();

        let done_path = data_dir.join("wpg_git_done.json");
        if let Ok(raw) = std::fs::read_to_string(&done_path) {
            let wtxn = self.db.begin_write()?;
            {
                let mut tbl = wtxn.open_table(URL_TTL_SEEN)?;
                if let Ok(map) = serde_json::from_str::<HashMap<String, String>>(&raw) {
                    for (u, ts) in map {
                        let exp = DateTime::parse_from_rfc3339(&ts)
                            .map(|d| (d.with_timezone(&Utc) + Duration::days(7)).timestamp())
                            .unwrap_or(default_exp);
                        tbl.insert(u.as_str(), exp)?;
                        urls_migrated += 1;
                    }
                } else if let Ok(arr) = serde_json::from_str::<Vec<String>>(&raw) {
                    for u in arr {
                        tbl.insert(u.as_str(), default_exp)?;
                        urls_migrated += 1;
                    }
                }
            }
            wtxn.commit()?;
        }

        let reg_path = data_dir.join("domain_health_registry.json");
        if let Ok(raw) = std::fs::read_to_string(&reg_path)
            && let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw)
            && let Some(doms) = val.get("domains").and_then(|d| d.as_object())
        {
            let wtxn = self.db.begin_write()?;
            {
                let mut tbl = wtxn.open_table(DOMAIN_HEALTH)?;
                for (dom, rec) in doms {
                    let bytes = serde_json::to_vec(rec)?;
                    tbl.insert(dom.as_str(), bytes.as_slice())?;
                    doms_migrated += 1;
                }
            }
            wtxn.commit()?;
        }

        Ok((urls_migrated, doms_migrated))
    }

    pub fn stats(&self) -> Result<RedbStatsReport> {
        let t0 = Instant::now();
        let rtxn = self.db.begin_read()?;
        let domain_health_rows = rtxn.open_table(DOMAIN_HEALTH)?.len()?;
        let url_ttl_seen_rows = rtxn.open_table(URL_TTL_SEEN)?.len()?;
        let invite_seen_rows = rtxn.open_table(INVITE_SEEN_KV)?.len()?;
        let yt_channel_pulse_rows = rtxn.open_table(YT_CHANNEL_PULSE)?.len()?;
        let modal_cache_rows = rtxn.open_table(MODAL_VERIFY_CACHE)?.len()?;
        let read_latency_us = (t0.elapsed().as_secs_f64() * 1_000_000.0 * 100.0).round() / 100.0;
        let file_bytes = std::fs::metadata(&self.path).map(|m| m.len()).unwrap_or(0);
        Ok(RedbStatsReport {
            ok: true,
            engine: "rust-1.101-redb-2.4-acid".into(),
            path: self.path.clone(),
            domain_health_rows,
            url_ttl_seen_rows,
            invite_seen_rows,
            yt_channel_pulse_rows,
            modal_cache_rows,
            read_latency_us,
            file_bytes,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn redb_acid_ttl_and_fast_seen_lookup() {
        let tmp = std::env::temp_dir().join(format!("hb_redb_unit_{}.redb", std::process::id()));
        let _ = std::fs::remove_file(&tmp);
        let store = FastRedbStore::open(&tmp).unwrap();
        store.put_domain_health("gruplinkleri.com", br#"{"state":"quarantined_hijacked"}"#).unwrap();
        assert!(store.get_domain_health("gruplinkleri.com").unwrap().is_some());

        store.mark_url_seen("https://whatsappgruplari.com/git/umre-sohbet", 7).unwrap();
        assert!(store.is_url_seen_fresh("https://whatsappgruplari.com/git/umre-sohbet").unwrap());

        let added = store.put_seen_codes_batch(&["AbCdEfGhIjKlMnOpQrStUv".to_string()]).unwrap();
        assert_eq!(added, 1);
        assert!(store.contains_invite_code("AbCdEfGhIjKlMnOpQrStUv").unwrap());
        assert!(!store.contains_invite_code("ZzZzZzZzZzZzZzZzZzZzZz").unwrap());

        let st = store.stats().unwrap();
        assert_eq!(st.domain_health_rows, 1);
        assert_eq!(st.invite_seen_rows, 1);
        drop(store);
        let _ = std::fs::remove_file(&tmp);
    }
}
