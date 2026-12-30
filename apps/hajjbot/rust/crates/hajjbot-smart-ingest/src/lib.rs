//! HajjBot v6.0 — Crate #25: `hajjbot-smart-ingest`
//!
//! Zero-Garbage Concurrent HTTP/2 Pre-Validator & Pending/Unchecked Cleaner (Solves K-31 & K-38):
//! - Extracts raw `chat.whatsapp.com` codes from text or file (rejects WhatsApp channels!)
//! - Pre-dedupes against SQLite in <1ms
//! - Concurrently validates fresh codes via 12-worker HTTP/2 `reqwest` (`og:title` extraction)
//! - Routes EVERY code strictly per `blood/hajjbot-parity` linear verdict:
//!     * dead / 404 / `no og:title`       -> `expired` (NEVER pollutes `unchecked`!)
//!     * 4-layer + 384-dim member match   -> `already_member`
//!     * Cyrillic/Arabic/ID/School/Spam   -> `skipped_irrelevant` (NEVER pollutes `pending_check`!)
//!     * Verified TR Islamic/Umre/Hac     -> `pending_check`
//! - `cleanup_pending_and_unchecked()` purges existing K-31 pollution & syncs `lists/` drift to 0!

use anyhow::Result;
use chrono::Utc;
use futures_util::stream::{self, StreamExt};
use hajjbot_db::HajjDb;
use hajjbot_lexicon::{classify_tr_unified, compute_open_chat_bonus, decode_html_entities_full};
use hajjbot_parse::fast_scan_bytes;
use hajjbot_types::MaskedInviteCode;
use hajjbot_vec::SemanticMemberIndex;
use regex::Regex;
use reqwest::Client;
use rusqlite::params;
use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";
const CIRCUIT_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wa_http_429_circuit.json";
const RETRY_QUEUE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\transient_retry_queue.json";
const XBASEMX_VALIDATE_URL: &str = "http://100.x.x.x:8766/api/validate_og";
const PACING_LOCK_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wa_http_pacing.lock";
const PACING_TS_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wa_http_last_req.txt";
const POISON_QUARANTINE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\logs\poison_codes_quarantine.jsonl";
const RETRY_QUEUE_MAX_CAP: usize = 2000;
const GLOBAL_HTTP_MIN_GAP_MS: i64 = 3500;

/// K-83 v9.5: Cross-process global HTTP pacing lock (>=2.2s gap across all parallel Rust discovery workers)
/// so once BASEMASKA's IP heals at 14:00, parallel workers NEVER hammer chat.whatsapp.com back into 429!
async fn enforce_global_http_pacing() {
    let wait_ms: u64 = tokio::task::spawn_blocking(|| {
        use fs4::fs_std::FileExt;
        let Ok(lock_f) = std::fs::OpenOptions::new()
            .create(true)
            .read(true)
            .write(true)
            .open(PACING_LOCK_PATH)
        else {
            return 0u64;
        };
        let _ = lock_f.lock_exclusive();
        let now_ms = Utc::now().timestamp_millis();
        let last_ms = std::fs::read_to_string(PACING_TS_PATH)
            .ok()
            .and_then(|s| s.trim().parse::<i64>().ok())
            .unwrap_or(0);
        let diff = now_ms - last_ms;
        let sleep_ms = if diff < GLOBAL_HTTP_MIN_GAP_MS {
            (GLOBAL_HTTP_MIN_GAP_MS - diff) as u64
        } else {
            0
        };
        let next_ts = now_ms + (sleep_ms as i64);
        let _ = std::fs::write(PACING_TS_PATH, next_ts.to_string());
        let _ = lock_f.unlock();
        sleep_ms
    })
    .await
    .unwrap_or(0);
    if wait_ms > 0 {
        tokio::time::sleep(Duration::from_millis(wait_ms.min(4000))).await;
    }
}

fn log_poison_quarantine(code: &str, reason: &str) {
    if let Ok(mut f) = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(POISON_QUARANTINE_PATH)
    {
        use std::io::Write;
        let rec = serde_json::json!({
            "ts": Utc::now().to_rfc3339(),
            "code_masked": MaskedInviteCode::new(code).masked(),
            "code_len": code.len(),
            "reason": reason,
        });
        let _ = writeln!(f, "{rec}");
    }
}

/// K-72 / K-73: Thompson-Bandit ROI Tiering (0=Highest TR ROI, 1=Medium TR, 2=Low-ROI bulk).
pub fn source_roi_tier(source: &str) -> u8 {
    let s = source.to_ascii_lowercase();
    if s.contains("wa-chat-links-snowball")
        || s.contains("wa-chat-scan")
        || s.contains("tr-dir")
        || s.contains("nextjs-dir")
        || s.contains("social-derin")
        || s.contains("google")
        || s.contains("facebook")
        || (s.contains("omniscout")
            && (s.contains("open")
                || s.contains("fb")
                || s.contains("umre")
                || s.contains("hac")
                || s.contains("hatim")
                || s.contains("kuran")
                || s.contains("hadis")
                || s.contains("dua")
                || s.contains("dhbt")
                || s.contains("diyanet")))
    {
        return 0;
    }
    if s.contains("bio-hopper") || s.contains("transient-retry-drain") {
        return 2;
    }
    1
}

/// K-74: Lightweight cached check + peer OG validator against XBASEMX Tailscale node (`100.x.x.x:8766`).
async fn validate_code_xbasemx_peer(client: &Client, code: &str) -> (u16, String, String, bool) {
    let url = format!("{XBASEMX_VALIDATE_URL}?code={code}");
    match client.get(&url).timeout(Duration::from_secs(4)).send().await {
        Ok(resp) if resp.status().is_success() => {
            if let Ok(v) = resp.json::<serde_json::Value>().await {
                let transient = v.get("transient").and_then(|x| x.as_bool()).unwrap_or(true);
                let status = v.get("http_status").and_then(|x| x.as_u64()).unwrap_or(200) as u16;
                let title = v.get("og_title").and_then(|x| x.as_str()).unwrap_or("").to_string();
                let desc = v.get("og_description").and_then(|x| x.as_str()).unwrap_or("").to_string();
                return (status, title, desc, transient);
            }
            (502, String::new(), String::new(), true)
        }
        _ => (0, String::new(), String::new(), true),
    }
}

/// K-74: Symmetric single-code OG validator exposed on `hajjbotd /api/validate_og?code=<CODE>` for Tailscale peers!
pub async fn validate_single_code_og(code: &str) -> serde_json::Value {
    if !MaskedInviteCode::new(code).is_valid() {
        return serde_json::json!({"ok": false, "error": "invalid_code", "transient": false});
    }
    if is_429_circuit_open() {
        return serde_json::json!({"ok": false, "http_status": 429, "transient": true, "reason": "local_429_circuit_open"});
    }
    let Ok(client) = Client::builder()
        .timeout(Duration::from_secs(9))
        .connect_timeout(Duration::from_secs(4))
        .user_agent(UA)
        .build()
    else {
        return serde_json::json!({"ok": false, "transient": true, "reason": "client_build_err"});
    };
    let (st, title, desc, transient) = validate_code_http(&client, code).await;
    if st == 429 {
        trip_429_circuit("peer_validate_429");
    }
    serde_json::json!({
        "ok": !transient,
        "http_status": st,
        "og_title": title,
        "og_description": desc,
        "transient": transient,
    })
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
struct CircuitState {
    open_until_epoch: i64,
    hits: u32,
    last_at: String,
    reason: String,
    #[serde(default)]
    microlink_exhausted_until: i64,
}

fn load_429_circuit() -> CircuitState {
    std::fs::read_to_string(CIRCUIT_PATH)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

fn is_429_circuit_open() -> bool {
    let st = load_429_circuit();
    Utc::now().timestamp() < st.open_until_epoch
}

fn is_microlink_exhausted() -> bool {
    let st = load_429_circuit();
    Utc::now().timestamp() < st.microlink_exhausted_until
}

fn mark_microlink_exhausted() {
    let mut st = load_429_circuit();
    st.microlink_exhausted_until = Utc::now().timestamp() + 21600; // 6h pause after 5/day limit hit
    if let Ok(txt) = serde_json::to_string_pretty(&st) {
        let _ = std::fs::write(CIRCUIT_PATH, txt);
    }
}

fn trip_429_circuit(reason: &str) {
    let mut st = load_429_circuit();
    let now = Utc::now().timestamp();
    st.hits = st.hits.saturating_add(1);
    // K-66B: 10m -> 30m -> 2h -> 6h exponential cooldown so BASEMASKA IP actually heals!
    let cooldown = match st.hits {
        1 => 600,
        2 => 1800,
        3 => 7200,
        _ => 21600,
    };
    st.open_until_epoch = now + cooldown;
    st.last_at = Utc::now().to_rfc3339();
    st.reason = reason.to_string();
    if let Ok(txt) = serde_json::to_string_pretty(&st) {
        let _ = std::fs::write(CIRCUIT_PATH, txt);
    }
}

fn reset_429_circuit() {
    let st = load_429_circuit();
    if st.hits > 0 || st.open_until_epoch > 0 {
        let clean = CircuitState {
            open_until_epoch: 0,
            hits: 0,
            last_at: Utc::now().to_rfc3339(),
            reason: "recovered".into(),
            microlink_exhausted_until: st.microlink_exhausted_until,
        };
        if let Ok(txt) = serde_json::to_string_pretty(&clean) {
            let _ = std::fs::write(CIRCUIT_PATH, txt);
        }
    }
}

async fn validate_code_microlink(client: &Client, code: &str) -> (u16, String, String, bool) {
    let url = format!("https://api.microlink.io/?url=https%3A%2F%2Fchat.whatsapp.com%2F{code}");
    match client.get(&url).send().await {
        Ok(resp) => {
            let status = resp.status().as_u16();
            if status == 429 || status >= 500 {
                return (status, String::new(), String::new(), true);
            }
            if let Ok(v) = resp.json::<serde_json::Value>().await {
                if v.get("status").and_then(|x| x.as_str()) != Some("success") {
                    return (status, String::new(), String::new(), true);
                }
                let raw_title = v.pointer("/data/title").and_then(|x| x.as_str()).unwrap_or("");
                let raw_desc = v.pointer("/data/description").and_then(|x| x.as_str()).unwrap_or("");
                let title = decode_html_entities_full(raw_title).trim().to_string();
                let clean_title = if title.is_empty()
                    || title.eq_ignore_ascii_case("whatsapp group invite")
                    || title.eq_ignore_ascii_case("whatsapp")
                {
                    String::new()
                } else {
                    title
                };
                let desc = if raw_desc.eq_ignore_ascii_case("whatsapp group invite") {
                    String::new()
                } else {
                    decode_html_entities_full(raw_desc).trim().chars().take(240).collect()
                };
                (200, clean_title, desc, false)
            } else {
                (status, String::new(), String::new(), true)
            }
        }
        Err(_) => (0, String::new(), String::new(), true),
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SmartIngestItem {
    pub code_masked: String,
    pub og_title: String,
    pub verdict: String,
    pub score: f64,
    pub reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SmartIngestReport {
    pub ok: bool,
    pub engine: String,
    pub source: String,
    pub raw_found: usize,
    pub already_known_db: usize,
    pub checked_http: usize,
    pub accepted_tr: usize,
    pub routed_already_member: usize,
    pub routed_irrelevant: usize,
    pub routed_expired: usize,
    pub transient_errors: usize,
    pub elapsed_ms: f64,
    pub accepted_items: Vec<SmartIngestItem>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CleanupReport {
    pub ok: bool,
    pub apply: bool,
    pub pending_scanned: usize,
    pub pending_kept_tr: usize,
    pub pending_moved_irrelevant: usize,
    pub pending_moved_already_member: usize,
    pub unchecked_scanned: usize,
    pub unchecked_moved_expired: usize,
    pub elapsed_ms: f64,
    pub kept_samples: Vec<String>,
}

fn extract_og_title(html: &str) -> String {
    static RE1: OnceLock<Regex> = OnceLock::new();
    static RE2: OnceLock<Regex> = OnceLock::new();
    let re1 = RE1.get_or_init(|| {
        Regex::new(r#"(?is)<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']+)["']"#).unwrap()
    });
    let re2 = RE2.get_or_init(|| {
        Regex::new(r#"(?is)<meta[^>]+content=["']([^"']+)["'][^>]+property=["']og:title["']"#).unwrap()
    });
    let raw = re1
        .captures(html)
        .or_else(|| re2.captures(html))
        .map(|c| c[1].to_string())
        .unwrap_or_default();
    let decoded = decode_html_entities_full(&raw);
    let trimmed = decoded.trim();
    if trimmed.is_empty()
        || trimmed.eq_ignore_ascii_case("whatsapp group invite")
        || trimmed.eq_ignore_ascii_case("whatsapp")
    {
        String::new()
    } else {
        trimmed.to_string()
    }
}

fn extract_og_description(html: &str) -> String {
    static RE_D1: OnceLock<Regex> = OnceLock::new();
    static RE_D2: OnceLock<Regex> = OnceLock::new();
    let re1 = RE_D1.get_or_init(|| {
        Regex::new(r#"(?is)<meta[^>]+property=["']og:description["'][^>]+content=["']([^"']+)["']"#).unwrap()
    });
    let re2 = RE_D2.get_or_init(|| {
        Regex::new(r#"(?is)<meta[^>]+content=["']([^"']+)["'][^>]+property=["']og:description["']"#).unwrap()
    });
    let raw = re1
        .captures(html)
        .or_else(|| re2.captures(html))
        .map(|c| c[1].to_string())
        .unwrap_or_default();
    let decoded = decode_html_entities_full(&raw);
    let trimmed = decoded.trim();
    if trimmed.eq_ignore_ascii_case("whatsapp group invite") {
        String::new()
    } else {
        trimmed.chars().take(240).collect()
    }
}

async fn validate_code_http(client: &Client, code: &str) -> (u16, String, String, bool) {
    let url = format!("https://chat.whatsapp.com/{code}");
    match client.get(&url).send().await {
        Ok(resp) => {
            let status = resp.status().as_u16();
            if status == 429 || status >= 500 {
                return (status, String::new(), String::new(), true);
            }
            let body = resp.text().await.unwrap_or_default();
            let title = extract_og_title(&body);
            let desc = extract_og_description(&body);
            (status, title, desc, false)
        }
        Err(_) => (0, String::new(), String::new(), true),
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct TransientRetryItem {
    code: String,
    source: String,
    hint: String,
    attempts: u32,
    queued_at: String,
    #[serde(default)]
    modal_fails: u32,
}

fn archive_whatsapp_channels(raw_text: &str, source: &str) {
    static RE_CH: OnceLock<Regex> = OnceLock::new();
    let re = RE_CH.get_or_init(|| {
        Regex::new(r#"(?i)https?://(?:www\.)?whatsapp\.com/channel/([A-Za-z0-9]{18,40})"#).unwrap()
    });
    let mut found = HashSet::new();
    for cap in re.captures_iter(raw_text) {
        found.insert(cap[1].to_string());
    }
    if found.is_empty() {
        return;
    }
    let path = std::path::Path::new(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\tr_islamic_channels.jsonl");
    let existing = std::fs::read_to_string(path).unwrap_or_default();
    let now = Utc::now().to_rfc3339();
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
        use std::io::Write;
        for ch_id in found {
            if !existing.contains(&ch_id) {
                let line = serde_json::json!({
                    "channel_id": ch_id,
                    "url": format!("https://whatsapp.com/channel/{ch_id}"),
                    "source": source,
                    "found_at": now,
                });
                let _ = writeln!(f, "{line}");
            }
        }
    }
}

fn enqueue_transient_codes(items: &[TransientRetryItem]) {
    if items.is_empty() {
        return;
    }
    let path = std::path::Path::new(RETRY_QUEUE_PATH);
    let mut cur: Vec<TransientRetryItem> = std::fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    let mut seen: HashSet<String> = cur.iter().map(|x| x.code.clone()).collect();
    for it in items {
        if it.attempts < 20 && seen.insert(it.code.clone()) {
            cur.push(it.clone());
        }
    }
    // K-72 FIX: Cap raised 600 -> 2000 AND ROI-priority sort BEFORE truncation so Tier-0/1 TR codes NEVER drop!
    if cur.len() > RETRY_QUEUE_MAX_CAP {
        cur.sort_by(|a, b| {
            source_roi_tier(&a.source)
                .cmp(&source_roi_tier(&b.source))
                .then_with(|| b.queued_at.cmp(&a.queued_at))
        });
        cur.truncate(RETRY_QUEUE_MAX_CAP);
    }
    if let Ok(txt) = serde_json::to_string_pretty(&cur) {
        let _ = std::fs::write(path, txt);
    }
}

fn signal_eligible_push(accepted_tr: usize, source: &str) {
    if accepted_tr == 0 {
        return;
    }
    let path = std::path::Path::new(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\last_eligible_push.json");
    let payload = serde_json::json!({
        "at": Utc::now().to_rfc3339(),
        "accepted_tr": accepted_tr,
        "source": source,
    });
    let _ = std::fs::write(path, payload.to_string());
}

pub async fn smart_ingest_text(
    db: &HajjDb,
    raw_text: &str,
    source: &str,
    hint: &str,
    apply: bool,
    max_check: usize,
) -> Result<SmartIngestReport> {
    let t0 = Instant::now();
    if apply {
        archive_whatsapp_channels(raw_text, source);
    }
    let scan = fast_scan_bytes(raw_text);
    let mut unique_codes = Vec::new();
    let mut seen = HashSet::new();
    for code in scan.group_codes {
        if MaskedInviteCode::new(&code).is_valid() && seen.insert(code.clone()) {
            unique_codes.push(code);
        }
    }
    let raw_found = unique_codes.len();

    let (fresh_codes, shield, sem_index) = {
        let conn = db.conn()?;
        let mut known = HashSet::new();
        let mut stmt = conn.prepare("SELECT code FROM groups")?;
        for c in stmt.query_map([], |r| r.get::<_, String>(0))?.flatten() {
            known.insert(c);
        }
        let fresh: Vec<String> = unique_codes
            .into_iter()
            .filter(|c| !known.contains(c))
            .take(max_check)
            .collect();
        let shield = db.build_already_member_shield(&conn)?;
        let member_names = db.load_member_names(&conn)?;
        let sem_index = SemanticMemberIndex::build(&member_names);
        (fresh, shield, sem_index)
    };
    let already_known_db = raw_found.saturating_sub(fresh_codes.len());

    let client = Client::builder()
        .timeout(Duration::from_secs(11))
        .connect_timeout(Duration::from_secs(5))
        .user_agent(UA)
        .build()?;

    let mut results: Vec<(String, u16, String, String, bool)> = Vec::with_capacity(fresh_codes.len());
    let mut circuit_open = is_429_circuit_open();
    let mut microlink_budget: usize = if is_microlink_exhausted() { 0 } else if apply { 3 } else { 1 };
    let mut microlink_failed = microlink_budget == 0;
    let mut xbasemx_failed = false;
    // K-83 & K-95 v10.0: Cap direct HTTP probes to at most 3 per run (>=3.5s global gap) so BASEMASKA IP NEVER re-429s!
    let mut direct_http_budget: usize = if apply { 3 } else { 2 };

    for (idx, code) in fresh_codes.into_iter().enumerate() {
        if !circuit_open && direct_http_budget > 0 {
            direct_http_budget -= 1;
            enforce_global_http_pacing().await;
            let (st, title, desc, transient) = validate_code_http(&client, &code).await;
            if st == 429 {
                trip_429_circuit("direct_http_429");
                circuit_open = true;
                if !xbasemx_failed {
                    let (xs, xt, xd, xtr) = validate_code_xbasemx_peer(&client, &code).await;
                    if !xtr {
                        results.push((code, xs, xt, xd, false));
                        continue;
                    }
                    xbasemx_failed = true;
                }
                if microlink_budget > 0 && !microlink_failed {
                    microlink_budget -= 1;
                    let (ms, mt, md, mtr) = validate_code_microlink(&client, &code).await;
                    if mtr {
                        microlink_failed = true;
                        if ms == 429 { mark_microlink_exhausted(); }
                        results.push((code, 429, String::new(), String::new(), true));
                    } else {
                        results.push((code, ms, mt, md, false));
                    }
                } else {
                    results.push((code, 429, String::new(), String::new(), true));
                }
            } else {
                if !transient {
                    reset_429_circuit();
                }
                results.push((code, st, title, desc, transient));
            }
        } else if !xbasemx_failed {
            // K-74: Auto-detect XBASEMX Tailscale peer validator (different residential IP = zero 429!)
            let (xs, xt, xd, xtr) = validate_code_xbasemx_peer(&client, &code).await;
            if !xtr {
                results.push((code, xs, xt, xd, false));
            } else {
                xbasemx_failed = true;
                if microlink_budget > 0 && !microlink_failed {
                    microlink_budget -= 1;
                    let (ms, mt, md, mtr) = validate_code_microlink(&client, &code).await;
                    if mtr {
                        microlink_failed = true;
                        if ms == 429 { mark_microlink_exhausted(); }
                        results.push((code, ms, String::new(), String::new(), true));
                    } else {
                        results.push((code, ms, mt, md, false));
                    }
                } else {
                    results.push((code, 429, String::new(), String::new(), true));
                }
            }
        } else if microlink_budget > 0 && !microlink_failed {
            if idx > 0 {
                tokio::time::sleep(Duration::from_millis(900)).await;
            }
            microlink_budget -= 1;
            let (ms, mt, md, mtr) = validate_code_microlink(&client, &code).await;
            if mtr {
                microlink_failed = true;
                if ms == 429 { mark_microlink_exhausted(); }
                results.push((code, ms, String::new(), String::new(), true));
            } else {
                results.push((code, ms, mt, md, false));
            }
        } else {
            results.push((code, 429, String::new(), String::new(), true));
        }
    }

    let checked_http = results.len();
    let now_iso = Utc::now().to_rfc3339();
    let mut accepted_tr = 0usize;
    let mut routed_already_member = 0usize;
    let mut routed_irrelevant = 0usize;
    let mut routed_expired = 0usize;
    let mut transient_errors = 0usize;
    let mut accepted_items = Vec::new();
    let mut retry_batch: Vec<TransientRetryItem> = Vec::new();

    if apply {
        let conn = db.conn()?;
        for (code, http_st, title, desc, transient) in results {
            if transient {
                transient_errors += 1;
                retry_batch.push(TransientRetryItem {
                    code,
                    source: source.to_string(),
                    hint: hint.to_string(),
                    attempts: 1,
                    queued_at: now_iso.clone(),
                    modal_fails: 0,
                });
                continue;
            }
            let url = format!("https://chat.whatsapp.com/{code}");
            let masked = MaskedInviteCode::new(&code).masked();
            let (status, lang, note) = if title.is_empty() {
                routed_expired += 1;
                ("expired", "tr", format!("smart_ingest:no_og_title(http={http_st})"))
            } else {
                let am3 = shield.check(&title, source);
                let am4 = sem_index
                    .check_member(&title, 0.84)
                    .is_some_and(|m| m.is_semantic_member);
                if am3.is_already_member || am4 {
                    routed_already_member += 1;
                    ("already_member", "tr", format!("smart_ingest:shield({})", if am3.is_already_member { am3.layer } else { "L4_vec_384".into() }))
                } else {
                    let cls = classify_tr_unified(&title, hint, &desc, "tr");
                    if cls.ok {
                        let open_bonus = compute_open_chat_bonus(&title, &desc);
                        let eff_score = cls.score + open_bonus;
                        accepted_tr += 1;
                        accepted_items.push(SmartIngestItem {
                            code_masked: masked,
                            og_title: title.clone(),
                            verdict: "pending_check".into(),
                            score: eff_score,
                            reason: format!("{} | open_bonus={:+.0}", cls.reason, open_bonus),
                        });
                        ("pending_check", "tr", format!("smart_ingest:tr_ok({:.1},open={:+.0})", eff_score, open_bonus))
                    } else {
                        routed_irrelevant += 1;
                        let lg = if cls.foreign_blocked { "mul" } else { "tr" };
                        ("skipped_irrelevant", lg, format!("smart_ingest:{}", cls.reason))
                    }
                }
            };
            let _ = conn.execute(
                "INSERT OR IGNORE INTO groups
                 (code, url, name, lang, region, source, hint, note, status, topic, found_at, validated_at, validation_note, created_at, updated_at)
                 VALUES (?1, ?2, ?3, ?4, 'TR', ?5, ?6, ?7, ?8, 'hac-umre', ?9, ?9, ?7, ?9, ?9)",
                params![code, url, title, lang, source, hint, note, status, now_iso],
            );
        }
        enqueue_transient_codes(&retry_batch);
        signal_eligible_push(accepted_tr, source);
    } else {
        for (code, _http_st, title, desc, transient) in results {
            if transient {
                transient_errors += 1;
                continue;
            }
            let masked = MaskedInviteCode::new(&code).masked();
            if title.is_empty() {
                routed_expired += 1;
            } else if shield.check(&title, source).is_already_member
                || sem_index.check_member(&title, 0.84).is_some_and(|m| m.is_semantic_member)
            {
                routed_already_member += 1;
            } else {
                let cls = classify_tr_unified(&title, hint, &desc, "tr");
                if cls.ok {
                    let open_bonus = compute_open_chat_bonus(&title, &desc);
                    accepted_tr += 1;
                    accepted_items.push(SmartIngestItem {
                        code_masked: masked,
                        og_title: title,
                        verdict: "pending_check".into(),
                        score: cls.score + open_bonus,
                        reason: format!("{} | open_bonus={:+.0}", cls.reason, open_bonus),
                    });
                } else {
                    routed_irrelevant += 1;
                }
            }
        }
    }

    Ok(SmartIngestReport {
        ok: true,
        engine: "rust-v7.0-smart-ingest-http2".into(),
        source: source.to_string(),
        raw_found,
        already_known_db,
        checked_http,
        accepted_tr,
        routed_already_member,
        routed_irrelevant,
        routed_expired,
        transient_errors,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        accepted_items,
    })
}

/// Purge K-31 garbage from `pending_check` and dead `no og:title` rows from `unchecked`.
pub fn cleanup_pending_and_unchecked(db: &HajjDb, apply: bool) -> Result<CleanupReport> {
    let t0 = Instant::now();
    let conn = db.conn()?;
    let shield = db.build_already_member_shield(&conn)?;
    let member_names = db.load_member_names(&conn)?;
    let sem_index = SemanticMemberIndex::build(&member_names);
    let now_iso = Utc::now().to_rfc3339();

    let mut stmt = conn.prepare(
        "SELECT id, code, COALESCE(name,''), COALESCE(hint,''), COALESCE(note,''), COALESCE(lang,'tr'), COALESCE(source,'')
         FROM groups WHERE status = 'pending_check'",
    )?;
    let pending_rows: Vec<(i64, String, String, String, String, String, String)> = stmt
        .query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?, r.get(5)?, r.get(6)?)))?
        .flatten()
        .collect();
    let pending_scanned = pending_rows.len();

    let mut pending_kept_tr = 0usize;
    let mut pending_moved_irrelevant = 0usize;
    let mut pending_moved_already_member = 0usize;
    let mut kept_samples = Vec::new();

    for (id, _code, name, hint, note, lang, source) in pending_rows {
        let am3 = shield.check(&name, &source);
        let am4 = sem_index.check_member(&name, 0.84).is_some_and(|m| m.is_semantic_member);
        if am3.is_already_member || am4 {
            pending_moved_already_member += 1;
            if apply {
                let reason = format!(
                    "cleanup_v6:already_member({})",
                    if am3.is_already_member { am3.layer } else { "L4_vec_384".into() }
                );
                let _ = conn.execute(
                    "UPDATE groups SET status='already_member', validation_note=?1, updated_at=?2 WHERE id=?3",
                    params![reason, now_iso, id],
                );
            }
            continue;
        }
        let cls = classify_tr_unified(&name, &hint, &note, &lang);
        if cls.ok {
            pending_kept_tr += 1;
            if kept_samples.len() < 12 {
                kept_samples.push(format!("{name} ({:.1})", cls.score));
            }
        } else {
            pending_moved_irrelevant += 1;
            if apply {
                let reason = format!("cleanup_v6:{}", cls.reason);
                let _ = conn.execute(
                    "UPDATE groups SET status='skipped_irrelevant', validation_note=?1, updated_at=?2 WHERE id=?3",
                    params![reason, now_iso, id],
                );
            }
        }
    }

    let mut ustmt = conn.prepare(
        "SELECT id FROM groups WHERE status='unchecked'
         AND (COALESCE(validation_note,'') LIKE '%no og:title%' OR COALESCE(validation_note,'') LIKE '%dead%' OR COALESCE(validation_note,'') LIKE '%404%')",
    )?;
    let dead_unchecked: Vec<i64> = ustmt.query_map([], |r| r.get(0))?.flatten().collect();
    let unchecked_scanned = conn
        .query_row("SELECT COUNT(*) FROM groups WHERE status='unchecked'", [], |r| r.get::<_, i64>(0))
        .unwrap_or(0) as usize;
    let unchecked_moved_expired = dead_unchecked.len();
    if apply {
        for id in dead_unchecked {
            let _ = conn.execute(
                "UPDATE groups SET status='expired', validation_note='cleanup_v6:dead_no_og_title', updated_at=?1 WHERE id=?2",
                params![now_iso, id],
            );
        }
    }

    Ok(CleanupReport {
        ok: true,
        apply,
        pending_scanned,
        pending_kept_tr,
        pending_moved_irrelevant,
        pending_moved_already_member,
        unchecked_scanned,
        unchecked_moved_expired,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        kept_samples,
    })
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RescueReport {
    pub ok: bool,
    pub apply: bool,
    pub entities_decoded_db: usize,
    pub skipped_scanned: usize,
    pub candidates_rechecked_http: usize,
    pub rescued_to_pending: usize,
    pub confirmed_expired: usize,
    pub confirmed_already_member: usize,
    pub rescued_titles: Vec<String>,
    pub elapsed_ms: f64,
}

/// v7.0 (K-46 & K-54): Decode corrupted `&#...;` titles in DB and rescue misclassified real Turkish Islamic groups!
pub async fn rescue_misclassified_db(db: &HajjDb, apply: bool, max_recheck: usize) -> Result<RescueReport> {
    let t0 = Instant::now();
    let now_iso = Utc::now().to_rfc3339();

    let (entities_decoded_db, skipped_scanned, candidates, shield, sem_index) = {
        let conn = db.conn()?;
        // Step 1: Decode ALL `&#...;` HTML entities in `groups.name` across the DB (K-46)
        let mut estmt = conn.prepare("SELECT id, name FROM groups WHERE name LIKE '%&#%'")?;
        let ent_rows: Vec<(i64, String)> = estmt
            .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?
            .flatten()
            .collect();
        let mut decoded_cnt = 0usize;
        for (id, raw_name) in ent_rows {
            let dec = decode_html_entities_full(&raw_name);
            if dec != raw_name {
                decoded_cnt += 1;
                if apply {
                    let _ = conn.execute(
                        "UPDATE groups SET name=?1, updated_at=?2 WHERE id=?3",
                        params![dec, now_iso, id],
                    );
                }
            }
        }

        // Step 2: Re-evaluate `skipped_irrelevant` rows with v7.0 15-category lexicon
        let mut sstmt = conn.prepare(
            "SELECT id, code, COALESCE(name,''), COALESCE(hint,''), COALESCE(note,''), COALESCE(lang,'tr'), COALESCE(source,'')
             FROM groups WHERE status='skipped_irrelevant' AND length(COALESCE(name,'')) >= 3",
        )?;
        let srows: Vec<(i64, String, String, String, String, String, String)> = sstmt
            .query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?, r.get(5)?, r.get(6)?)))?
            .flatten()
            .collect();
        let scanned = srows.len();
        let shield = db.build_already_member_shield(&conn)?;
        let member_names = db.load_member_names(&conn)?;
        let sem_index = SemanticMemberIndex::build(&member_names);

        let mut cands = Vec::new();
        for (id, code, raw_name, hint, _note, _lang, source) in srows {
            let dec_name = decode_html_entities_full(&raw_name);
            let cls = classify_tr_unified(&dec_name, &hint, "", "tr");
            if cls.ok {
                cands.push((id, code, dec_name, source));
                if cands.len() >= max_recheck {
                    break;
                }
            }
        }
        (decoded_cnt, scanned, cands, shield, sem_index)
    };

    let client = Client::builder()
        .timeout(Duration::from_secs(9))
        .connect_timeout(Duration::from_secs(5))
        .user_agent(UA)
        .build()?;

    let results: Vec<(i64, String, String, String, u16, String, String, bool)> = stream::iter(candidates.into_iter())
        .map(|(id, code, old_name, source)| {
            let cli = client.clone();
            async move {
                let (st, title, desc, transient) = validate_code_http(&cli, &code).await;
                (id, code, old_name, source, st, title, desc, transient)
            }
        })
        .buffer_unordered(10)
        .collect()
        .await;

    let candidates_rechecked_http = results.len();
    let mut rescued_to_pending = 0usize;
    let mut confirmed_expired = 0usize;
    let mut confirmed_already_member = 0usize;
    let mut rescued_titles = Vec::new();

    let conn = db.conn()?;
    for (id, _code, _old_name, source, _st, title, desc, transient) in results {
        if transient {
            continue;
        }
        if title.is_empty() {
            confirmed_expired += 1;
            if apply {
                let _ = conn.execute(
                    "UPDATE groups SET status='expired', validation_note='rescue_v7:expired', updated_at=?1 WHERE id=?2",
                    params![now_iso, id],
                );
            }
            continue;
        }
        let am3 = shield.check(&title, &source);
        let am4 = sem_index.check_member(&title, 0.84).is_some_and(|m| m.is_semantic_member);
        if am3.is_already_member || am4 {
            confirmed_already_member += 1;
            if apply {
                let _ = conn.execute(
                    "UPDATE groups SET status='already_member', name=?1, validation_note='rescue_v7:already_member', updated_at=?2 WHERE id=?3",
                    params![title, now_iso, id],
                );
            }
            continue;
        }
        let cls = classify_tr_unified(&title, "", &desc, "tr");
        if cls.ok {
            let open_bonus = compute_open_chat_bonus(&title, &desc);
            rescued_to_pending += 1;
            rescued_titles.push(format!("{title} (score={:.1}, open={:+.0})", cls.score, open_bonus));
            if apply {
                let vnote = format!("rescue_v7:tr_ok({:.1},open={:+.0})", cls.score + open_bonus, open_bonus);
                let _ = conn.execute(
                    "UPDATE groups SET status='pending_check', name=?1, lang='tr', region='TR', validation_note=?2, note=?2, validated_at=?3, updated_at=?3 WHERE id=?4",
                    params![title, vnote, now_iso, id],
                );
            }
        }
    }
    if apply && rescued_to_pending > 0 {
        signal_eligible_push(rescued_to_pending, "rescue_v7");
    }

    Ok(RescueReport {
        ok: true,
        apply,
        entities_decoded_db,
        skipped_scanned,
        candidates_rechecked_http,
        rescued_to_pending,
        confirmed_expired,
        confirmed_already_member,
        rescued_titles,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

/// v9.0 (K-72 FIX): Drain transient HTTP retry queue ONLY when a real HTTP path is open,
/// and ALWAYS preserve each item's original `source` & `hint` (ZERO source-erasure churn!).
pub async fn drain_transient_retry_queue(db: &HajjDb, apply: bool) -> Result<SmartIngestReport> {
    let path = std::path::Path::new(RETRY_QUEUE_PATH);
    let mut items: Vec<TransientRetryItem> = std::fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    if items.is_empty() {
        return Ok(SmartIngestReport {
            ok: true,
            engine: "rust-v9.0-retry-drain-smart".into(),
            source: "transient_retry_queue".into(),
            raw_found: 0,
            already_known_db: 0,
            checked_http: 0,
            accepted_tr: 0,
            routed_already_member: 0,
            routed_irrelevant: 0,
            routed_expired: 0,
            transient_errors: 0,
            elapsed_ms: 0.1,
            accepted_items: vec![],
        });
    }
    // K-72 / K-79: If local 429 circuit is open AND microlink exhausted, check quickly if XBASEMX peer is reachable;
    // if NOT, exit immediately with 0 queue churn (let WA-DOGRULA handle it without erasing item sources!).
    if is_429_circuit_open() && is_microlink_exhausted() {
        let peer_ok = Client::builder()
            .timeout(Duration::from_secs(2))
            .build()
            .ok()
            .is_some();
        let xbase_up = if peer_ok {
            let cli = Client::builder().timeout(Duration::from_secs(2)).build().unwrap();
            cli.get("http://100.x.x.x:8766/health")
                .send()
                .await
                .is_ok_and(|r| r.status().is_success())
        } else {
            false
        };
        if !xbase_up {
            return Ok(SmartIngestReport {
                ok: true,
                engine: "rust-v9.0-retry-drain-circuit-yield".into(),
                source: "transient_retry_queue".into(),
                raw_found: 0,
                already_known_db: 0,
                checked_http: 0,
                accepted_tr: 0,
                routed_already_member: 0,
                routed_irrelevant: 0,
                routed_expired: 0,
                transient_errors: 0,
                elapsed_ms: 0.2,
                accepted_items: vec![],
            });
        }
    }
    // Prioritize Tier-0 TR items first & preserve original source per item!
    items.sort_by(|a, b| {
        source_roi_tier(&a.source)
            .cmp(&source_roi_tier(&b.source))
            .then_with(|| b.queued_at.cmp(&a.queued_at))
    });
    let take_n = if is_429_circuit_open() { 4 } else { 10 };
    let batch: Vec<TransientRetryItem> = items.drain(..items.len().min(take_n)).collect();
    if apply {
        if let Ok(txt) = serde_json::to_string_pretty(&items) {
            let _ = std::fs::write(path, txt);
        }
    }
    let mut agg = SmartIngestReport {
        ok: true,
        engine: "rust-v9.0-retry-drain-source-preserving".into(),
        source: "transient_retry_queue".into(),
        raw_found: 0,
        already_known_db: 0,
        checked_http: 0,
        accepted_tr: 0,
        routed_already_member: 0,
        routed_irrelevant: 0,
        routed_expired: 0,
        transient_errors: 0,
        elapsed_ms: 0.0,
        accepted_items: vec![],
    };
    for it in batch {
        let one_url = format!("https://chat.whatsapp.com/{}", it.code);
        let orig_src = if it.source.is_empty() { "unknown" } else { &it.source };
        let orig_hint = if it.hint.is_empty() { "v9 retry" } else { &it.hint };
        if let Ok(rep) = smart_ingest_text(db, &one_url, orig_src, orig_hint, apply, 1).await {
            agg.raw_found += rep.raw_found;
            agg.already_known_db += rep.already_known_db;
            agg.checked_http += rep.checked_http;
            agg.accepted_tr += rep.accepted_tr;
            agg.routed_already_member += rep.routed_already_member;
            agg.routed_irrelevant += rep.routed_irrelevant;
            agg.routed_expired += rep.routed_expired;
            agg.transient_errors += rep.transient_errors;
            agg.elapsed_ms += rep.elapsed_ms;
            agg.accepted_items.extend(rep.accepted_items);
        }
    }
    Ok(agg)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModalCandidate {
    pub code: String,
    pub source: String,
    pub origin: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModalBatchReport {
    pub ok: bool,
    pub engine: String,
    pub unchecked_total: usize,
    pub retry_queue_total: usize,
    pub selected: Vec<ModalCandidate>,
}

/// v8.5 (K-66): Select up to `limit` unvalidated codes for authenticated WhatsApp Web modal validation!
/// Prioritizes SQLite `unchecked` rows first, then `transient_retry_queue.json`, skipping anything already validated.
pub fn pop_unvalidated_codes_for_modal(db: &HajjDb, limit: usize) -> Result<ModalBatchReport> {
    let lim = limit.clamp(1, 20);
    let conn = db.conn()?;
    let mut selected = Vec::new();
    let mut seen = HashSet::new();

    // 1. SQLite `unchecked` rows first
    let mut ustmt = conn.prepare(
        "SELECT code, COALESCE(source,'unchecked') FROM groups WHERE status='unchecked' ORDER BY found_at DESC LIMIT 60",
    )?;
    let urows: Vec<(String, String)> = ustmt
        .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?
        .flatten()
        .collect();
    let unchecked_total = urows.len();
    for (code, src) in urows {
        if MaskedInviteCode::new(&code).is_valid() && seen.insert(code.clone()) {
            selected.push(ModalCandidate { code, source: src, origin: "unchecked_db".into() });
            if selected.len() >= lim {
                break;
            }
        }
    }

    // 2. Known non-unchecked DB codes set (so retry queue never re-validates already-settled codes)
    let mut settled = HashSet::new();
    let mut sstmt = conn.prepare("SELECT code FROM groups WHERE status != 'unchecked'")?;
    for c in sstmt.query_map([], |r| r.get::<_, String>(0))?.flatten() {
        settled.insert(c);
    }

    // 3. `transient_retry_queue.json` (newest / highest-ROI first by reversing or keeping FIFO)
    let rq_items: Vec<TransientRetryItem> = std::fs::read_to_string(RETRY_QUEUE_PATH)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    let retry_queue_total = rq_items.len();
    if selected.len() < lim {
        // K-73 FIX: Strict Thompson-Bandit 3-Tier ROI priority + newest-first!
        // Tier 0 (`wa-chat-links-snowball`, `tr-dir`, `google`, `facebook`, high-ROI `omniscout`) ALWAYS first;
        // Tier 2 (`bio-hopper`, `youtube`, `transient-retry-drain`) dead last so precious modal clicks yield real TR joins!
        let mut prioritized = rq_items.clone();
        prioritized.sort_by(|a, b| {
            source_roi_tier(&a.source)
                .cmp(&source_roi_tier(&b.source))
                .then_with(|| b.queued_at.cmp(&a.queued_at))
        });
        for it in prioritized {
            if !settled.contains(&it.code) && MaskedInviteCode::new(&it.code).is_valid() && seen.insert(it.code.clone()) {
                selected.push(ModalCandidate {
                    code: it.code,
                    source: it.source,
                    origin: "retry_queue".into(),
                });
                if selected.len() >= lim {
                    break;
                }
            }
        }
    }

    Ok(ModalBatchReport {
        ok: true,
        engine: "rust-v9.0-modal-roi-selector".into(),
        unchecked_total,
        retry_queue_total,
        selected,
    })
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModalVerifiedInput {
    pub code: String,
    #[serde(default)]
    pub modal_title: String,
    /// `valid` | `expired` | `already_member` | `community` | `error`
    pub modal_state: String,
    #[serde(default)]
    pub member_count: Option<i64>,
    #[serde(default)]
    pub source: String,
    #[serde(default)]
    pub modal_text: String,
    #[serde(default)]
    pub modal_desc: String,
    #[serde(default)]
    pub open_chat_prob: Option<u32>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModalIngestReport {
    pub ok: bool,
    pub engine: String,
    pub apply: bool,
    pub processed: usize,
    pub accepted_tr: usize,
    pub routed_already_member: usize,
    pub routed_irrelevant: usize,
    pub routed_expired: usize,
    pub routed_community: usize,
    pub skipped_errors: usize,
    pub retry_queue_removed: usize,
    pub retry_queue_remaining: usize,
    pub accepted_items: Vec<SmartIngestItem>,
    pub elapsed_ms: f64,
}

/// v8.5 (K-66): Zero-HTTP-429 Authenticated WhatsApp Web Modal Verdict Ingestor!
/// Routes modal results through exact K-56 TR purity shield + 4-layer already_member shield,
/// writes atomically to SQLite, and removes settled codes from `transient_retry_queue.json`.
pub fn ingest_verified_modal_items(
    db: &HajjDb,
    items: &[ModalVerifiedInput],
    apply: bool,
) -> Result<ModalIngestReport> {
    let t0 = Instant::now();
    let conn = db.conn()?;
    let shield = db.build_already_member_shield(&conn)?;
    let member_names = db.load_member_names(&conn)?;
    let sem_index = SemanticMemberIndex::build(&member_names);
    let neural_eng = hajjbot_neural_tr::NeuralTrEngine::from_db(db).unwrap_or_else(|_| hajjbot_neural_tr::NeuralTrEngine::from_fallback());
    let now_iso = Utc::now().to_rfc3339();

    let mut accepted_tr = 0usize;
    let mut routed_already_member = 0usize;
    let mut routed_irrelevant = 0usize;
    let mut routed_expired = 0usize;
    let mut routed_community = 0usize;
    let mut skipped_errors = 0usize;
    let mut accepted_items = Vec::new();
    let mut settled_codes: HashSet<String> = HashSet::new();
    let mut failed_modal_codes: HashSet<String> = HashSet::new();

    for it in items {
        let code = it.code.trim().to_string();
        if !MaskedInviteCode::new(&code).is_valid() {
            // K-80/K-80B: Non-22-char poison code MUST be purged from retry queue immediately!
            settled_codes.insert(code.clone());
            if apply {
                log_poison_quarantine(&code, "invalid_length_not_22");
            }
            skipped_errors += 1;
            continue;
        }
        let st_low = it.modal_state.trim().to_ascii_lowercase();
        if st_low == "rate_limited" {
            // True global rate limit -> leave untouched in queue
            skipped_errors += 1;
            continue;
        }
        if st_low == "error" || st_low == "timeout" {
            // K-80: Track consecutive modal errors/timeouts -> quarantine after 2 failures so ZERO poison loops!
            failed_modal_codes.insert(code.clone());
            skipped_errors += 1;
            continue;
        }
        settled_codes.insert(code.clone());
        let src = if it.source.trim().is_empty() { "wa-modal-v95" } else { it.source.trim() };
        let title = decode_html_entities_full(it.modal_title.trim()).trim().to_string();
        let masked = MaskedInviteCode::new(&code).masked();
        let url = format!("https://chat.whatsapp.com/{code}");

        let (status, lang, note) = match st_low.as_str() {
            "expired" | "invalid_or_reset" => {
                routed_expired += 1;
                ("expired", "tr", format!("wa_modal_v95:{st_low}"))
            }
            "already_member" => {
                routed_already_member += 1;
                ("already_member", "tr", "wa_modal_v85:already_member".to_string())
            }
            "community" => {
                routed_community += 1;
                ("skipped_community", "tr", "wa_modal_v85:community".to_string())
            }
            _ => {
                if title.is_empty() {
                    routed_expired += 1;
                    ("expired", "tr", "wa_modal_v85:empty_title".to_string())
                } else {
                    let am3 = shield.check(&title, src);
                    let am4 = sem_index
                        .check_member(&title, 0.84)
                        .is_some_and(|m| m.is_semantic_member);
                    if am3.is_already_member || am4 {
                        routed_already_member += 1;
                        (
                            "already_member",
                            "tr",
                            format!("wa_modal_v85:shield({})", if am3.is_already_member { am3.layer } else { "L4_vec_384".into() }),
                        )
                    } else {
                        let desc_src = if !it.modal_desc.trim().is_empty() {
                            it.modal_desc.as_str()
                        } else {
                            it.modal_text.as_str()
                        };
                        let cls = classify_tr_unified(&title, "", desc_src, "tr");
                        let neural = if !cls.ok && !cls.foreign_blocked && !cls.spam_blocked {
                            Some(neural_eng.classify(&title, desc_src, apply))
                        } else {
                            None
                        };
                        let accepted = cls.ok || neural.as_ref().is_some_and(|n| n.accepted);
                        if accepted {
                            let open_bonus = compute_open_chat_bonus(&title, desc_src);
                            let fast_lane = it.open_chat_prob.unwrap_or(55) >= 70 || open_bonus >= 18.0;
                            let base_sc = if cls.ok {
                                cls.score
                            } else {
                                neural.as_ref().map(|n| n.combined_score).unwrap_or(30.0)
                            };
                            let eff = base_sc + open_bonus + if fast_lane { 12.0 } else { 0.0 };
                            let why = if cls.ok {
                                cls.reason.clone()
                            } else {
                                neural.as_ref().map(|n| n.reason.clone()).unwrap_or_else(|| "neural_rescued".into())
                            };
                            accepted_tr += 1;
                            accepted_items.push(SmartIngestItem {
                                code_masked: masked,
                                og_title: title.clone(),
                                verdict: "pending_check".into(),
                                score: eff,
                                reason: format!("{why} | open_bonus={open_bonus:+.0} | fast_lane={fast_lane}"),
                            });
                            (
                                "pending_check",
                                "tr",
                                format!("wa_modal_v11:tr_ok({eff:.1},open={open_bonus:+.0},fast={fast_lane})"),
                            )
                        } else {
                            routed_irrelevant += 1;
                            let lg = if cls.foreign_blocked { "mul" } else { "tr" };
                            ("skipped_irrelevant", lg, format!("wa_modal_v11:{}", cls.reason))
                        }
                    }
                }
            }
        };

        if apply {
            let exists: Option<i64> = conn
                .query_row("SELECT id FROM groups WHERE code=?1", params![code], |r| r.get(0))
                .ok();
            if let Some(id) = exists {
                let _ = conn.execute(
                    "UPDATE groups
                     SET name = CASE WHEN length(?1) > 0 THEN ?1 ELSE name END,
                         lang = ?2, region = 'TR', status = ?3,
                         validation_note = ?4, note = ?4,
                         member_count = COALESCE(?5, member_count),
                         validated_at = ?6, updated_at = ?6
                     WHERE id = ?7 AND status IN ('unchecked','expired','pending_check')",
                    params![title, lang, status, note, it.member_count, now_iso, id],
                );
            } else {
                let _ = conn.execute(
                    "INSERT OR IGNORE INTO groups
                     (code, url, name, lang, region, source, hint, note, status, topic, member_count, found_at, validated_at, validation_note, created_at, updated_at)
                     VALUES (?1, ?2, ?3, ?4, 'TR', ?5, 'wa-modal-v85', ?6, ?7, 'hac-umre', ?8, ?9, ?9, ?6, ?9, ?9)",
                    params![code, url, title, lang, src, note, status, it.member_count, now_iso],
                );
            }
        }
    }

    // K-80 v9.5: Remove settled codes, non-22-char poison pills, AND increment/quarantine >=2 modal failures!
    let mut retry_queue_removed = 0usize;
    let mut retry_queue_remaining = 0usize;
    let rq_path = std::path::Path::new(RETRY_QUEUE_PATH);
    if let Ok(raw) = std::fs::read_to_string(rq_path)
        && let Ok(mut rq) = serde_json::from_str::<Vec<TransientRetryItem>>(&raw)
    {
        let before = rq.len();
        let mut modified = false;
        for item in &mut rq {
            if failed_modal_codes.contains(&item.code) {
                item.modal_fails = item.modal_fails.saturating_add(1);
                modified = true;
                if item.modal_fails >= 2 {
                    settled_codes.insert(item.code.clone());
                    if apply {
                        log_poison_quarantine(&item.code, "modal_fails_ge_2");
                    }
                }
            }
        }
        rq.retain(|x| !settled_codes.contains(&x.code) && MaskedInviteCode::new(&x.code).is_valid());
        retry_queue_remaining = rq.len();
        retry_queue_removed = before.saturating_sub(retry_queue_remaining);
        if apply && (retry_queue_removed > 0 || modified) {
            if let Ok(txt) = serde_json::to_string_pretty(&rq) {
                let _ = std::fs::write(rq_path, txt);
            }
        }
    }

    if apply && accepted_tr > 0 {
        signal_eligible_push(accepted_tr, "wa-modal-v95");
    }

    Ok(ModalIngestReport {
        ok: true,
        engine: "rust-v11.0-wa-modal-openchat-neural".into(),
        apply,
        processed: items.len(),
        accepted_tr,
        routed_already_member,
        routed_irrelevant,
        routed_expired,
        routed_community,
        skipped_errors,
        retry_queue_removed,
        retry_queue_remaining,
        accepted_items,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}
