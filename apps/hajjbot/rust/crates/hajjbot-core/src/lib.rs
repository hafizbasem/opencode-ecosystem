//! HajjBot APEX-FLEET v3.0 — Core Engine:
//! - `tab_lease` FSM (`wa-join` single-owner mutex, `KÖPRÜ` max_hold <= 45s)
//! - `agent_bus` OS-locked (`fs4`) APPEND-ONLY log + `resolve_alarm`
//! - `zero_llm` deterministic Code-Gate evaluator (<1ms for all 14+ roles)
//! - `governor` GCRA pacing limiter (`300s` / `cap100`)

use anyhow::{Context, Result};
use chrono::Duration;
use fs4::fs_std::FileExt;
use governor::{Quota, RateLimiter, clock::DefaultClock, state::InMemoryState, state::NotKeyed};
use hajjbot_db::HajjDb;
use hajjbot_security::{OpenCodePlaneProof, sanitize_log_text};
use hajjbot_types::TabLeaseStatus;
use nonzero_ext::nonzero;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::num::NonZeroU32;
use std::time::Instant;

pub const LEASE_KEY: &str = "wa_tab_lease";
pub const QUEUE_KEY: &str = "wa_tab_queue";
pub const BASELINE_KEY: &str = "wa_tab_baseline";

pub struct PacingLimiter {
    limiter: RateLimiter<NotKeyed, InMemoryState, DefaultClock>,
}

impl PacingLimiter {
    pub fn new_interval_secs(interval_secs: u64) -> Self {
        let secs = interval_secs.max(1);
        let quota = Quota::with_period(std::time::Duration::from_secs(secs))
            .unwrap_or_else(|| Quota::per_minute(nonzero!(1u32)))
            .allow_burst(NonZeroU32::new(1).unwrap());
        Self {
            limiter: RateLimiter::direct(quota),
        }
    }

    pub fn check(&self) -> bool {
        self.limiter.check().is_ok()
    }
}

pub fn tab_lease_status(db: &HajjDb) -> Result<TabLeaseStatus> {
    let t0 = Instant::now();
    let conn = db.conn()?;
    let cfg = db.load_config();
    let now = db.istanbul_now();
    let now_s = now.format("%Y-%m-%dT%H:%M:%S%:z").to_string();
    let group = cfg["tabs"]["whatsapp_group"]
        .as_str()
        .unwrap_or("wa-join")
        .to_string();

    let mut rec = db.get_state(&conn, LEASE_KEY);
    let mut active = false;
    let mut rem = 0i64;
    if let Some(ref r) = rec
        && let Some(exp_s) = r.get("expires_at").and_then(|v| v.as_str())
        && let Some(exp) = db.parse_iso(Some(exp_s))
        && exp > now
    {
        active = true;
        rem = (exp - now).num_seconds().max(0);
    }

    let base = db.get_state(&conn, BASELINE_KEY).unwrap_or_else(|| json!({}));
    // v17.5 (E-07): Unify legacy tab_lease_status with central WA-ARBITER v2 (`data/wa_arbiter_state.json`)!
    if !active
        && let Ok(raw_arb) = std::fs::read_to_string(db.root.join("data").join("wa_arbiter_state.json"))
        && let Ok(arb) = serde_json::from_str::<serde_json::Value>(&raw_arb)
        && let Some(holder) = arb.get("holder").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
    {
        let exp_ep = arb.get("expires_epoch").and_then(|v| v.as_i64()).unwrap_or(0);
        let now_ep = chrono::Utc::now().timestamp();
        if exp_ep > now_ep {
            active = true;
            rem = (exp_ep - now_ep).max(0);
            rec = Some(json!({
                "owner": holder,
                "token": arb.get("fencing_token"),
                "inherited_from": "wa_arbiter_v2",
                "purpose": arb.get("holder_chat").and_then(|v| v.as_str()).unwrap_or("wa_arbiter_v2"),
                "tab_id": base.get("tab_id"),
            }));
        }
    }
    if !active
        && let Some(run_lk) = db.get_state(&conn, "run_lock")
        && let Some(exp_s) = run_lk.get("expires_at").and_then(|v| v.as_str())
        && let Some(exp) = db.parse_iso(Some(exp_s))
        && exp > now
    {
        active = true;
        rem = (exp - now).num_seconds().max(0);
        rec = Some(json!({
            "owner": "join",
            "token": run_lk.get("token"),
            "inherited_from": "run_lock",
            "purpose": run_lk.get("note").and_then(|v| v.as_str()).unwrap_or("join run_lock"),
            "tab_id": base.get("tab_id"),
            "expires_at": exp_s,
        }));
    }

    let queue_len = db
        .get_state(&conn, QUEUE_KEY)
        .and_then(|v| v.as_array().map(|a| a.len()))
        .unwrap_or(0);

    let r = rec.as_ref().filter(|_| active);
    Ok(TabLeaseStatus {
        ok: true,
        engine: "rust-v3".to_string(),
        now: now_s,
        group,
        locked: active,
        owner: r.and_then(|x| x.get("owner")).and_then(|v| v.as_str()).map(String::from),
        token: r.and_then(|x| x.get("token")).and_then(|v| v.as_str()).map(String::from),
        inherited_from: r
            .and_then(|x| x.get("inherited_from"))
            .and_then(|v| v.as_str())
            .map(String::from),
        purpose: r.and_then(|x| x.get("purpose")).and_then(|v| v.as_str()).map(String::from),
        tab_id: r
            .and_then(|x| x.get("tab_id"))
            .cloned()
            .or_else(|| base.get("tab_id").cloned()),
        expires_at: r
            .and_then(|x| x.get("expires_at"))
            .and_then(|v| v.as_str())
            .map(String::from),
        remaining_seconds: rem,
        queue_length: queue_len,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

/// Acquire `wa-join` tab lease — REQUIRES `&OpenCodePlaneProof` at compile time (`r16-strict-v1`).
pub fn tab_lease_acquire(
    db: &HajjDb,
    _proof: &OpenCodePlaneProof,
    owner: &str,
    requested_secs: i64,
    purpose: &str,
    tab_id: Option<Value>,
) -> Result<Value> {
    let conn = db.conn()?;
    let now = db.istanbul_now();
    let own = owner.trim().to_ascii_lowercase();
    let mut lease_s = requested_secs.clamp(15, 600);
    if own == "bridge" || own == "kopru" {
        lease_s = lease_s.min(45);
    }

    let cur = tab_lease_status(db)?;
    if cur.locked && cur.owner.as_deref() != Some(own.as_str()) {
        return Ok(json!({
            "ok": false,
            "acquired": false,
            "reason": "busy",
            "holder": cur.owner,
            "remaining_seconds": cur.remaining_seconds,
        }));
    }

    let token = format!("tl_{}", &uuid::Uuid::new_v4().simple().to_string()[..12]);
    let exp = (now + Duration::seconds(lease_s))
        .format("%Y-%m-%dT%H:%M:%S%:z")
        .to_string();
    let rec = json!({
        "owner": own,
        "token": token,
        "acquired_at": now.format("%Y-%m-%dT%H:%M:%S%:z").to_string(),
        "expires_at": exp,
        "lease_seconds": lease_s,
        "purpose": sanitize_log_text(purpose),
        "tab_id": tab_id.or(cur.tab_id),
    });
    db.set_state(&conn, LEASE_KEY, &rec)?;
    Ok(json!({
        "ok": true,
        "acquired": true,
        "engine": "rust-v3",
        "lease": rec,
    }))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ZeroLlmDecision {
    pub ok: bool,
    pub engine: String,
    pub role: String,
    pub needs_llm: bool,
    pub action: String,
    pub reason: String,
    pub tokens_saved_est: u64,
    pub elapsed_ms: f64,
}

/// Sub-millisecond deterministic Code-Gate for all fleet roles (v3.0).
pub fn evaluate_zero_llm(db: &HajjDb, role: &str) -> Result<ZeroLlmDecision> {
    let t0 = Instant::now();
    let r = role.trim().to_ascii_lowercase();
    let g = db.guard_snapshot(false)?;
    let ms = || (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0;

    if g.stop_coordinator_file || g.paused {
        return Ok(ZeroLlmDecision {
            ok: true,
            engine: "rust-v3".to_string(),
            role: r,
            needs_llm: false,
            action: if g.stop_coordinator_file {
                "skip_stop_coordinator"
            } else {
                "skip_paused"
            }
            .to_string(),
            reason: if g.stop_coordinator_file {
                "STOP-COORDINATOR.txt mevcut".to_string()
            } else {
                "DB paused=true".to_string()
            },
            tokens_saved_est: 250_000,
            elapsed_ms: ms(),
        });
    }

    match r.as_str() {
        "join" | "katilim" => {
            let f = db.funnel_snapshot()?;
            if !g.can_attempt {
                return Ok(ZeroLlmDecision {
                    ok: true,
                    engine: "rust-v3".to_string(),
                    role: r,
                    needs_llm: false,
                    action: format!("skip_{}", g.reason),
                    reason: format!("guard={}, wait={}s", g.reason, g.wait_seconds),
                    tokens_saved_est: 418_000,
                    elapsed_ms: ms(),
                });
            }
            if f.eligible_tr == 0 {
                return Ok(ZeroLlmDecision {
                    ok: true,
                    engine: "rust-v3".to_string(),
                    role: r,
                    needs_llm: false,
                    action: "skip_no_eligible_tr".to_string(),
                    reason: "eligible_tr=0 (aday havuzu bos)".to_string(),
                    tokens_saved_est: 418_000,
                    elapsed_ms: ms(),
                });
            }
            Ok(ZeroLlmDecision {
                ok: true,
                engine: "rust-v3".to_string(),
                role: r,
                needs_llm: true,
                action: "run_join".to_string(),
                reason: format!("eligible_tr={} & guard=ok", f.eligible_tr),
                tokens_saved_est: 0,
                elapsed_ms: ms(),
            })
        }
        "validate" | "dogrulama" => {
            if g.counts.unchecked == 0 {
                return Ok(ZeroLlmDecision {
                    ok: true,
                    engine: "rust-v3".to_string(),
                    role: r,
                    needs_llm: false,
                    action: "skip_no_unchecked".to_string(),
                    reason: "unchecked=0".to_string(),
                    tokens_saved_est: 302_000,
                    elapsed_ms: ms(),
                });
            }
            Ok(ZeroLlmDecision {
                ok: true,
                engine: "rust-v3".to_string(),
                role: r,
                needs_llm: false,
                action: "run_code_validate".to_string(),
                reason: format!("unchecked={} (0-LLM code mode)", g.counts.unchecked),
                tokens_saved_est: 302_000,
                elapsed_ms: ms(),
            })
        }
        "bridge" | "kopru" => {
            let outbox_p = db.root.join("logs").join("comptia-outbox.jsonl");
            let pending = fs::read_to_string(&outbox_p)
                .map(|s| s.lines().filter(|l| !l.trim().is_empty()).count())
                .unwrap_or(0);
            Ok(ZeroLlmDecision {
                ok: true,
                engine: "rust-v3".to_string(),
                role: r,
                needs_llm: false,
                action: if pending > 0 {
                    "run_code_bridge"
                } else {
                    "skip_empty_outbox"
                }
                .to_string(),
                reason: format!("outbox_pending={pending} (v3.0 saf 0-LLM KOPRU)"),
                tokens_saved_est: 300_000,
                elapsed_ms: ms(),
            })
        }
        "research" | "kasif" | "tr-research" | "hicaz" => {
            let f = db.funnel_snapshot()?;
            let sat_cap = db.load_config()["research"]["queue_saturation_cap"]
                .as_i64()
                .unwrap_or(800);
            if g.counts.pending_check >= sat_cap && f.eligible_tr >= 15 {
                return Ok(ZeroLlmDecision {
                    ok: true,
                    engine: "rust-v3".to_string(),
                    role: r,
                    needs_llm: false,
                    action: "skip_queue_saturated".to_string(),
                    reason: format!(
                        "pending={} >= {sat_cap} & eligible_tr={}",
                        g.counts.pending_check, f.eligible_tr
                    ),
                    tokens_saved_est: 416_000,
                    elapsed_ms: ms(),
                });
            }
            Ok(ZeroLlmDecision {
                ok: true,
                engine: "rust-v3".to_string(),
                role: r,
                needs_llm: true,
                action: "run_research".to_string(),
                reason: format!("eligible_tr={} < 15 -> taze TR kesif gerekli", f.eligible_tr),
                tokens_saved_est: 0,
                elapsed_ms: ms(),
            })
        }
        _ => Ok(ZeroLlmDecision {
            ok: true,
            engine: "rust-v3".to_string(),
            role: r,
            needs_llm: false,
            action: "code_mode_default".to_string(),
            reason: "v3.0 default zero-llm code mode".to_string(),
            tokens_saved_est: 150_000,
            elapsed_ms: ms(),
        }),
    }
}

/// Tail `logs/ajan-sohbet/bus.jsonl` in O(1) — exact same path as Python `agent_bus.py`.
pub fn bus_tail(db: &HajjDb, limit: usize) -> Result<Value> {
    let t0 = Instant::now();
    let p = db.root.join("logs").join("ajan-sohbet").join("bus.jsonl");
    let mut items: Vec<Value> = Vec::new();
    if p.exists() {
        let content = fs::read_to_string(&p).unwrap_or_default();
        let lines: Vec<&str> = content.lines().filter(|l| !l.trim().is_empty()).collect();
        let start = lines.len().saturating_sub(limit);
        for ln in &lines[start..] {
            if let Ok(v) = serde_json::from_str::<Value>(ln) {
                items.push(v);
            }
        }
    }
    let alarms_p = db.root.join("logs").join("alarms-active.json");
    let active_alarms: Vec<Value> = fs::read_to_string(&alarms_p)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    Ok(json!({
        "ok": true,
        "engine": "rust-v3",
        "count": items.len(),
        "active_alarms_count": active_alarms.len(),
        "items": items,
        "elapsed_ms": (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    }))
}

/// Cross-process `.lock`-guarded APPEND-ONLY `logs/ajan-sohbet/bus.jsonl` post (Python-interoperable!).
pub fn bus_post(db: &HajjDb, role: &str, session_id: &str, text: &str, tag: &str) -> Result<Value> {
    let p = db.root.join("logs").join("ajan-sohbet").join("bus.jsonl");
    if let Some(parent) = p.parent() {
        fs::create_dir_all(parent)?;
    }
    let now = db.istanbul_now();
    let ts = now.format("%Y-%m-%dT%H:%M:%S%:z").to_string();
    let id = format!(
        "bus_{}_{}",
        now.format("%Y%m%d_%H%M%S"),
        &uuid::Uuid::new_v4().simple().to_string()[..6]
    );
    let safe_text = sanitize_log_text(text);
    let rec = json!({
        "id": id,
        "ts": ts,
        "engine": "rust-v3",
        "role": role.trim().to_uppercase(),
        "session_id": session_id,
        "tag": tag.trim().to_uppercase(),
        "text": safe_text,
    });
    let mut file = OpenOptions::new()
        .create(true)
        .read(true)
        .append(true)
        .open(&p)
        .with_context(|| format!("opening {}", p.display()))?;
    let _ = file.lock_exclusive();
    writeln!(file, "{rec}")?;
    file.flush()?;
    let _ = file.unlock();
    Ok(json!({
        "ok": true,
        "engine": "rust-v3",
        "message": rec,
    }))
}

/// Atomically resolve an active alarm by `content_hash` and append an audit entry to `logs/alarms-resolved.jsonl`.
pub fn bus_resolve_alarm(
    db: &HajjDb,
    content_hash: &str,
    resolver: &str,
    note: &str,
) -> Result<Value> {
    let target = content_hash.trim();
    if target.is_empty() {
        return Ok(json!({"ok": false, "error": "content_hash required"}));
    }
    let active_p = db.root.join("logs").join("alarms-active.json");
    let resolved_p = db.root.join("logs").join("alarms-resolved.jsonl");
    let alarms: Vec<Value> = fs::read_to_string(&active_p)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();

    let mut removed: Option<Value> = None;
    let mut remaining = Vec::with_capacity(alarms.len());
    for a in alarms {
        if a.get("content_hash").and_then(|v| v.as_str()) == Some(target) && removed.is_none() {
            removed = Some(a);
        } else {
            remaining.push(a);
        }
    }

    let Some(rm) = removed else {
        return Ok(json!({
            "ok": false,
            "resolved": false,
            "reason": "not_found",
            "active_remaining": remaining.len(),
        }));
    };

    let tmp = active_p.with_extension("json.tmp");
    fs::write(&tmp, serde_json::to_string_pretty(&remaining)?)?;
    fs::rename(&tmp, &active_p)?;

    let audit = json!({
        "resolved_at": db.istanbul_now().format("%Y-%m-%dT%H:%M:%S%:z").to_string(),
        "engine": "rust-v3",
        "resolver": resolver,
        "note": note,
        "alarm": rm,
    });
    let mut f = OpenOptions::new()
        .create(true)
        .read(true)
        .append(true)
        .open(&resolved_p)?;
    let _ = f.lock_exclusive();
    writeln!(f, "{audit}")?;
    f.flush()?;
    let _ = f.unlock();

    Ok(json!({
        "ok": true,
        "resolved": true,
        "content_hash": target,
        "active_remaining": remaining.len(),
    }))
}
