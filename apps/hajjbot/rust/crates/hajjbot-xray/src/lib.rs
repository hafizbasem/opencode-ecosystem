//! HajjBot SOVEREIGN COMMANDER v5.0 — YAZILIM #2: `hajjbot-xray`
//!
//! Sub-10ms 31+ Agent Live X-Ray, Telemetry, Mid-Turn Steer, Full Control, & Parallel Fan-Out Barrier.
//! - 100% READ-ONLY access to OpenCode v2.6.6 `opencode.db` (`session_v2`, `session_message`, `session_part`, `automation`, `session_inbox`, `job`)
//! - 100% OFFICIAL OpenCode HTTP API mutations via `opencode-cli.exe api` (zero direct DB writes!)
//! - Schema-resilient column handling (solves K-04!)

use anyhow::{Context, Result, anyhow};
use chrono::Utc;
use hajjbot_events::{EventLedger, FleetEventKind};
use rusqlite::{Connection, OpenFlags};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Instant, SystemTime, UNIX_EPOCH};
use uuid::Uuid;

pub const KOMUTAN_SESSION_ID: &str = "ses_d66faab96ffeE81PWuCHl0tN2U";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentLiveEntry {
    pub role: String,
    pub short_id: String,
    pub session_id: String,
    pub title: String,
    pub state: String,
    pub stall_score: u32,
    pub busy_sec: i64,
    pub idle_sec: i64,
    pub tokens_total: i64,
    pub tokens_cache_read: i64,
    pub model: String,
    pub inbox_pending: i64,
    pub last_tool: Option<String>,
    pub last_updated_ms: i64,
    pub time_idle_ms: i64,
    pub time_busy_ms: i64,
    pub idle_outcome: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AutomationLiveEntry {
    pub id: String,
    pub name: String,
    pub status: String,
    pub session_id: String,
    pub run_count: i64,
    pub failures: i64,
    pub last_outcome: String,
    pub last_run_at: i64,
    pub next_due_at: i64,
    pub last_output_preview: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FleetLiveSnapshot {
    pub ok: bool,
    pub engine: String,
    pub ts: String,
    pub elapsed_ms: f64,
    pub opencode_db_found: bool,
    pub agents_total: usize,
    pub agents_busy: usize,
    pub agents_stalled: usize,
    pub automations_active: usize,
    pub automations_paused: usize,
    pub automations_failing: usize,
    pub agents: Vec<AgentLiveEntry>,
    pub automations: Vec<AutomationLiveEntry>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PeekPart {
    pub part_type: String,
    pub ts_ms: i64,
    pub preview: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentPeekReport {
    pub ok: bool,
    pub target: String,
    pub agent: AgentLiveEntry,
    pub automation: Option<AutomationLiveEntry>,
    pub recent_parts: Vec<PeekPart>,
    pub active_jobs: Vec<Value>,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BarrierRecord {
    pub barrier_id: String,
    pub mission: String,
    pub created_at: String,
    pub created_ms: i64,
    pub timeout_sec: u64,
    pub targets: Vec<BarrierTarget>,
    pub completed: bool,
    pub notified: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BarrierTarget {
    pub role: String,
    pub session_id: String,
    pub baseline_idle_ms: i64,
    pub dispatched_ok: bool,
    pub finished: bool,
    pub error: Option<String>,
}

pub fn default_opencode_db_path() -> PathBuf {
    if let Ok(p) = std::env::var("OPENCODE_DB_PATH")
        && !p.trim().is_empty()
    {
        return PathBuf::from(p);
    }
    let home = std::env::var("USERPROFILE").unwrap_or_else(|_| r"C:\Users\BasemAska".to_string());
    PathBuf::from(home)
        .join(".local")
        .join("share")
        .join("opencode")
        .join("opencode.db")
}

pub fn opencode_cli_path() -> PathBuf {
    if let Ok(p) = std::env::var("OPENCODE_CLI_PATH")
        && !p.trim().is_empty()
    {
        return PathBuf::from(p);
    }
    let local = std::env::var("LOCALAPPDATA")
        .unwrap_or_else(|_| r"C:\Users\BasemAska\AppData\Local".to_string());
    PathBuf::from(local)
        .join("Programs")
        .join("ai.opencode.desktop")
        .join("opencode-cli.exe")
}

pub fn open_opencode_ro(db_path: &Path) -> Result<Connection> {
    if !db_path.exists() {
        return Err(anyhow!("opencode.db not found: {}", db_path.display()));
    }
    let conn = Connection::open_with_flags(
        db_path,
        OpenFlags::SQLITE_OPEN_READ_ONLY | OpenFlags::SQLITE_OPEN_NO_MUTEX,
    )
    .with_context(|| format!("Failed opening read-only {}", db_path.display()))?;
    let _ = conn.busy_timeout(std::time::Duration::from_millis(1500));
    Ok(conn)
}

fn now_ms() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as i64)
        .unwrap_or(0)
}

fn truncate_chars(s: &str, max_chars: usize) -> String {
    let clean = s.replace(['\r', '\n'], " ");
    let mut out: String = clean.chars().take(max_chars).collect();
    if clean.chars().count() > max_chars {
        out.push_str("...");
    }
    out
}

fn load_registry_map(root: &Path) -> HashMap<String, (String, String)> {
    let mut map = HashMap::new();
    let p = root.join("data").join("agent_registry.json");
    if let Ok(raw) = fs::read_to_string(&p)
        && let Ok(val) = serde_json::from_str::<Value>(&raw)
        && let Some(agents) = val.get("agents").and_then(|v| v.as_object())
    {
        for (sid, meta) in agents {
            let role = meta
                .get("role")
                .and_then(|v| v.as_str())
                .unwrap_or("AGENT")
                .to_uppercase();
            let title = meta
                .get("canonical_title")
                .or_else(|| meta.get("title"))
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            map.insert(sid.clone(), (role, title));
        }
    }
    map
}

pub fn compute_stall_score(busy_sec: i64, same_tool_streak: u32, recent_errors: u32) -> u32 {
    if busy_sec <= 0 {
        return 0;
    }
    let time_part = ((busy_sec.max(0) as u32) / 30).saturating_mul(15).min(60);
    let streak_part = same_tool_streak.saturating_sub(2).saturating_mul(10).min(30);
    let err_part = recent_errors.saturating_mul(25).min(50);
    (time_part + streak_part + err_part).min(100)
}

pub fn fleet_live(root: &Path) -> Result<FleetLiveSnapshot> {
    fleet_live_with_db(root, &default_opencode_db_path())
}

pub fn fleet_live_with_db(root: &Path, db_path: &Path) -> Result<FleetLiveSnapshot> {
    let started = Instant::now();
    let reg = load_registry_map(root);
    let now = now_ms();

    let Ok(conn) = open_opencode_ro(db_path) else {
        return Ok(FleetLiveSnapshot {
            ok: false,
            engine: "rust-v5-xray".to_string(),
            ts: Utc::now().to_rfc3339(),
            elapsed_ms: started.elapsed().as_secs_f64() * 1000.0,
            opencode_db_found: false,
            agents_total: 0,
            agents_busy: 0,
            agents_stalled: 0,
            automations_active: 0,
            automations_paused: 0,
            automations_failing: 0,
            agents: Vec::new(),
            automations: Vec::new(),
        });
    };

    // 1) Read automations (schema-resilient against OpenCode v2.6.6 columns)
    let mut automations = Vec::new();
    if let Ok(mut stmt) = conn.prepare(
        "SELECT id, COALESCE(name,''), COALESCE(status,''), COALESCE(session_id,''),
                COALESCE(run_count,0), COALESCE(failures,0), COALESCE(last_outcome,''),
                COALESCE(last_run_at,0), COALESCE(next_due_at,0), COALESCE(last_output,'')
         FROM automation
         WHERE COALESCE(status,'') IN ('active','paused')
         ORDER BY status ASC, name ASC",
    ) {
        if let Ok(rows) = stmt.query_map([], |r| {
            let out: String = r.get(9)?;
            Ok(AutomationLiveEntry {
                id: r.get(0)?,
                name: r.get(1)?,
                status: r.get(2)?,
                session_id: r.get(3)?,
                run_count: r.get(4)?,
                failures: r.get(5)?,
                last_outcome: r.get(6)?,
                last_run_at: r.get(7)?,
                next_due_at: r.get(8)?,
                last_output_preview: truncate_chars(&out, 140),
            })
        }) {
            for item in rows.flatten() {
                automations.push(item);
            }
        }
    }

    // Map automation session_ids to titles/roles too
    let mut auto_role_map: HashMap<String, String> = HashMap::new();
    for a in &automations {
        if !a.session_id.is_empty() {
            auto_role_map.insert(a.session_id.clone(), a.name.clone());
        }
    }

    // 2) Inbox counts per session
    let mut inbox_counts: HashMap<String, i64> = HashMap::new();
    if let Ok(mut stmt) = conn.prepare("SELECT session_id, COUNT(*) FROM session_inbox GROUP BY session_id")
        && let Ok(rows) = stmt.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))
    {
        for (sid, cnt) in rows.flatten() {
            inbox_counts.insert(sid, cnt);
        }
    }

    // 3) Read top/registered/automation sessions from session_v2
    let mut agents = Vec::new();
    if let Ok(mut stmt) = conn.prepare(
        "SELECT id, COALESCE(title,''), COALESCE(tokens_input,0)+COALESCE(tokens_output,0),
                COALESCE(tokens_cache_read,0), COALESCE(model,''),
                COALESCE(time_updated,0), COALESCE(time_busy,0), COALESCE(time_idle,0),
                COALESCE(time_compacting,0), idle_outcome
         FROM session_v2
         WHERE time_archived IS NULL
         ORDER BY time_updated DESC
         LIMIT 80",
    ) {
        if let Ok(rows) = stmt.query_map([], |r| {
            Ok((
                r.get::<_, String>(0)?,
                r.get::<_, String>(1)?,
                r.get::<_, i64>(2)?,
                r.get::<_, i64>(3)?,
                r.get::<_, String>(4)?,
                r.get::<_, i64>(5)?,
                r.get::<_, i64>(6)?,
                r.get::<_, i64>(7)?,
                r.get::<_, i64>(8)?,
                r.get::<_, Option<String>>(9)?,
            ))
        }) {
            for (sid, title, tok_io, tok_cr, model, t_upd, t_busy, t_idle, t_comp, idle_out) in
                rows.flatten()
            {
                let in_reg = reg.contains_key(&sid);
                let in_auto = auto_role_map.contains_key(&sid);
                let is_komutan = sid == KOMUTAN_SESSION_ID;
                if !(in_reg || in_auto || is_komutan) {
                    continue;
                }
                let (role, canon_title) = if let Some((r, t)) = reg.get(&sid) {
                    (r.clone(), if title.is_empty() { t.clone() } else { title })
                } else if let Some(aname) = auto_role_map.get(&sid) {
                    (
                        aname
                            .split('·')
                            .next()
                            .unwrap_or(aname)
                            .trim()
                            .to_string(),
                        if title.is_empty() { aname.clone() } else { title },
                    )
                } else {
                    ("KOORDINATOR".to_string(), title)
                };

                let is_busy = t_busy > 0 && t_busy >= t_idle;
                let busy_sec = if is_busy && now > t_busy {
                    (now - t_busy) / 1000
                } else {
                    0
                };
                let idle_sec = if !is_busy && t_idle > 0 && now > t_idle {
                    (now - t_idle) / 1000
                } else if !is_busy && t_upd > 0 && now > t_upd {
                    (now - t_upd) / 1000
                } else {
                    0
                };

                // Last tool part for busy or recent session
                let last_tool: Option<String> = conn
                    .query_row(
                        "SELECT COALESCE(type,'') || ':' || SUBSTR(COALESCE(data,''), 1, 90)
                         FROM session_part WHERE session_id = ?1
                         ORDER BY time_created DESC LIMIT 1",
                        [&sid],
                        |r| r.get(0),
                    )
                    .ok();

                let stall_score = if is_busy {
                    compute_stall_score(busy_sec, 1, 0)
                } else {
                    0
                };
                let state = if t_comp > 0 && t_comp >= t_idle {
                    "COMPACTING".to_string()
                } else if stall_score >= 70 {
                    "STALLED".to_string()
                } else if is_busy {
                    "BUSY".to_string()
                } else if idle_out.as_deref() == Some("error") {
                    "ERROR".to_string()
                } else {
                    "IDLE".to_string()
                };

                let short_id = if sid.len() >= 6 {
                    sid[sid.len() - 6..].to_string()
                } else {
                    sid.clone()
                };

                agents.push(AgentLiveEntry {
                    role,
                    short_id,
                    session_id: sid.clone(),
                    title: canon_title,
                    state,
                    stall_score,
                    busy_sec,
                    idle_sec,
                    tokens_total: tok_io + tok_cr,
                    tokens_cache_read: tok_cr,
                    model,
                    inbox_pending: *inbox_counts.get(&sid).unwrap_or(&0),
                    last_tool,
                    last_updated_ms: t_upd,
                    time_idle_ms: t_idle,
                    time_busy_ms: t_busy,
                    idle_outcome: idle_out,
                });
            }
        }
    }

    let agents_busy = agents.iter().filter(|a| a.state == "BUSY" || a.state == "COMPACTING").count();
    let agents_stalled = agents.iter().filter(|a| a.state == "STALLED" || a.state == "ERROR").count();
    let automations_active = automations.iter().filter(|a| a.status == "active").count();
    let automations_paused = automations.iter().filter(|a| a.status == "paused").count();
    let automations_failing = automations.iter().filter(|a| a.failures > 0).count();

    Ok(FleetLiveSnapshot {
        ok: true,
        engine: "rust-v5-xray".to_string(),
        ts: Utc::now().to_rfc3339(),
        elapsed_ms: (started.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        opencode_db_found: true,
        agents_total: agents.len(),
        agents_busy,
        agents_stalled,
        automations_active,
        automations_paused,
        automations_failing,
        agents,
        automations,
    })
}

pub fn resolve_target<'a>(
    snap: &'a FleetLiveSnapshot,
    query: &str,
) -> (Option<&'a AgentLiveEntry>, Option<&'a AutomationLiveEntry>) {
    let q = query.trim().to_lowercase();
    if q.is_empty() {
        return (None, None);
    }
    // Exact session_id or short_id or role
    let agent = snap
        .agents
        .iter()
        .find(|a| {
            a.session_id.to_lowercase() == q
                || a.short_id.to_lowercase() == q
                || a.role.to_lowercase() == q
        })
        .or_else(|| {
            snap.agents.iter().find(|a| {
                a.role.to_lowercase().contains(&q) || a.title.to_lowercase().contains(&q)
            })
        });

    let auto = snap
        .automations
        .iter()
        .find(|au| au.id.to_lowercase() == q || au.name.to_lowercase().contains(&q))
        .or_else(|| {
            agent.and_then(|ag| {
                snap.automations
                    .iter()
                    .find(|au| au.session_id == ag.session_id)
            })
        });

    let agent = agent.or_else(|| {
        auto.and_then(|au| snap.agents.iter().find(|ag| ag.session_id == au.session_id))
    });
    (agent, auto)
}

pub fn agent_peek(root: &Path, target: &str, depth: usize) -> Result<AgentPeekReport> {
    let started = Instant::now();
    let db_path = default_opencode_db_path();
    let snap = fleet_live_with_db(root, &db_path)?;
    let (ag_opt, au_opt) = resolve_target(&snap, target);
    let ag = ag_opt
        .cloned()
        .ok_or_else(|| anyhow!("Ajan veya oturum bulunamadi: {}", target))?;
    let au = au_opt.cloned();

    let mut recent_parts = Vec::new();
    let mut active_jobs = Vec::new();
    if let Ok(conn) = open_opencode_ro(&db_path) {
        if let Ok(mut stmt) = conn.prepare(
            "SELECT COALESCE(type,''), COALESCE(time_created,0), COALESCE(data,'')
             FROM session_part
             WHERE session_id = ?1
             ORDER BY time_created DESC
             LIMIT ?2",
        ) && let Ok(rows) = stmt.query_map(rusqlite::params![&ag.session_id, depth.clamp(1, 30) as i64], |r| {
            Ok(PeekPart {
                part_type: r.get(0)?,
                ts_ms: r.get(1)?,
                preview: truncate_chars(&r.get::<_, String>(2)?, 220),
            })
        }) {
            for p in rows.flatten() {
                recent_parts.push(p);
            }
        }
        if let Ok(mut stmt) = conn.prepare(
            "SELECT id, COALESCE(kind,''), COALESCE(title,''), COALESCE(status,''), COALESCE(error,'')
             FROM job WHERE session_id = ?1
             ORDER BY time_updated DESC LIMIT 5",
        ) && let Ok(rows) = stmt.query_map([&ag.session_id], |r| {
            Ok(json!({
                "id": r.get::<_, String>(0)?,
                "kind": r.get::<_, String>(1)?,
                "title": r.get::<_, String>(2)?,
                "status": r.get::<_, String>(3)?,
                "error": truncate_chars(&r.get::<_, String>(4)?, 160),
            }))
        }) {
            for j in rows.flatten() {
                active_jobs.push(j);
            }
        }
    }

    Ok(AgentPeekReport {
        ok: true,
        target: target.to_string(),
        agent: ag,
        automation: au,
        recent_parts,
        active_jobs,
        elapsed_ms: (started.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

/// Official OpenCode HTTP API invocation via `opencode-cli.exe api` (0 direct opencode.db writes!)
pub fn opencode_api_call(method: &str, api_path: &str, body: Option<&Value>) -> Result<Value> {
    let cli = opencode_cli_path();
    if !cli.exists() {
        return Err(anyhow!("opencode-cli.exe bulunamadi: {}", cli.display()));
    }
    let mut cmd = _no_win(Command::new(&cli));
    cmd.arg("api").arg(method.to_uppercase()).arg(api_path);
    if let Some(b) = body {
        cmd.arg("-H").arg("Content-Type: application/json");
        cmd.arg("-d").arg(serde_json::to_string(b)?);
    }
    let out = cmd.output().with_context(|| format!("opencode-cli api {} {}", method, api_path))?;
    let stdout = String::from_utf8_lossy(&out.stdout).trim().to_string();
    let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
    let parsed: Value = serde_json::from_str(&stdout).unwrap_or_else(|_| json!({ "raw": stdout }));
    if !out.status.success() {
        return Err(anyhow!(
            "opencode-cli api failed (code={:?}): stderr={} stdout={}",
            out.status.code(),
            truncate_chars(&stderr, 200),
            truncate_chars(&stdout, 200)
        ));
    }
    Ok(parsed)
}

pub fn build_idempotent_msg_id(session_id: &str, text: &str) -> String {
    let bucket = now_ms() / 15_000;
    let mut h = Sha256::new();
    h.update(session_id.as_bytes());
    h.update(b"|");
    h.update(text.as_bytes());
    h.update(b"|");
    h.update(bucket.to_string().as_bytes());
    let hex = format!("{:x}", h.finalize());
    format!("msg_v5_{}", &hex[..18])
}

pub fn agent_steer(
    root: &Path,
    target: &str,
    instruction: &str,
    delivery: &str,
    caller: &str,
) -> Result<Value> {
    let snap = fleet_live(root)?;
    let (ag_opt, _) = resolve_target(&snap, target);
    let sid = if let Some(ag) = ag_opt {
        ag.session_id.clone()
    } else if target.starts_with("ses_") {
        target.to_string()
    } else {
        return Err(anyhow!("Hedef ajan bulunamadi: {}", target));
    };
    let role = ag_opt.map(|a| a.role.clone()).unwrap_or_else(|| "SESSION".to_string());
    let deliv = match delivery.to_lowercase().as_str() {
        "steer" => "steer",
        _ => "queue",
    };
    let mid = build_idempotent_msg_id(&sid, instruction);
    let body = json!({
        "id": mid,
        "text": instruction,
        "delivery": deliv,
        "resume": true,
        "metadata": {
            "source": "hajjbot_v5_sovereign_xray",
            "caller": caller,
            "target_role": role,
        }
    });
    let res = opencode_api_call("POST", &format!("/api/session/{}/prompt", sid), Some(&body))?;
    if let Ok(ledger) = EventLedger::open(root) {
        let _ = ledger.emit(
            FleetEventKind::PluginIntervention,
            caller,
            json!({
                "op": "commander_agent_steer",
                "target": role,
                "session_id": sid,
                "delivery": deliv,
                "msg_id": mid,
            }),
        );
    }
    Ok(json!({
        "ok": true,
        "action": "steer",
        "role": role,
        "session_id": sid,
        "delivery": deliv,
        "msg_id": mid,
        "api": res,
    }))
}

pub fn agent_control(root: &Path, target: &str, action: &str) -> Result<Value> {
    let snap = fleet_live(root)?;
    let (ag_opt, au_opt) = resolve_target(&snap, target);
    let act = action.trim().to_lowercase();

    match act.as_str() {
        "run_now" | "pause" | "resume" => {
            let au = au_opt
                .ok_or_else(|| anyhow!("Hedef icin OpenCode otomasyonu bulunamadi: {}", target))?;
            let ep_act = if act == "run_now" { "run" } else { act.as_str() };
            let res = opencode_api_call(
                "POST",
                &format!("/api/experimental/automation/{}/{}", au.id, ep_act),
                Some(&json!({})),
            )?;
            Ok(json!({
                "ok": true,
                "action": act,
                "automation_id": au.id,
                "name": au.name,
                "api": res,
            }))
        }
        "compact" => {
            let ag = ag_opt.ok_or_else(|| anyhow!("Hedef oturum bulunamadi: {}", target))?;
            let res = opencode_api_call(
                "POST",
                &format!("/api/session/{}/compact", ag.session_id),
                Some(&json!({ "delivery": "queue" })),
            )?;
            Ok(json!({
                "ok": true,
                "action": "compact",
                "role": ag.role,
                "session_id": ag.session_id,
                "api": res,
            }))
        }
        "abort" => {
            let ag = ag_opt.ok_or_else(|| anyhow!("Hedef oturum bulunamadi: {}", target))?;
            let res = opencode_api_call(
                "POST",
                &format!("/api/session/{}/abort", ag.session_id),
                Some(&json!({})),
            )?;
            Ok(json!({
                "ok": true,
                "action": "abort",
                "role": ag.role,
                "session_id": ag.session_id,
                "api": res,
            }))
        }
        "unstick" => {
            let mut steps = Vec::new();
            if let Some(ag) = ag_opt {
                if ag.tokens_total > 180_000 {
                    let c = opencode_api_call(
                        "POST",
                        &format!("/api/session/{}/compact", ag.session_id),
                        Some(&json!({ "delivery": "queue" })),
                    );
                    steps.push(json!({ "step": "compact", "ok": c.is_ok() }));
                }
                if ag.state == "STALLED" || ag.busy_sec > 180 {
                    let ab = opencode_api_call(
                        "POST",
                        &format!("/api/session/{}/abort", ag.session_id),
                        Some(&json!({})),
                    );
                    steps.push(json!({ "step": "abort_stalled", "ok": ab.is_ok() }));
                }
            }
            if let Some(au) = au_opt {
                if au.status != "active" {
                    let r = opencode_api_call(
                        "POST",
                        &format!("/api/experimental/automation/{}/resume", au.id),
                        Some(&json!({})),
                    );
                    steps.push(json!({ "step": "resume_automation", "ok": r.is_ok() }));
                }
                let run = opencode_api_call(
                    "POST",
                    &format!("/api/experimental/automation/{}/run", au.id),
                    Some(&json!({})),
                );
                steps.push(json!({ "step": "run_now", "ok": run.is_ok() }));
            }
            Ok(json!({
                "ok": true,
                "action": "unstick",
                "target": target,
                "steps": steps,
            }))
        }
        _ => Err(anyhow!(
            "Bilinmeyen eylem '{}'. Gecerli: run_now|pause|resume|compact|abort|unstick",
            action
        )),
    }
}

pub fn barriers_path(root: &Path) -> PathBuf {
    root.join("logs").join("runtime").join("commander_barriers.json")
}

pub fn load_barriers(root: &Path) -> Vec<BarrierRecord> {
    fs::read_to_string(barriers_path(root))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

pub fn save_barriers(root: &Path, barriers: &[BarrierRecord]) -> Result<()> {
    let p = barriers_path(root);
    if let Some(parent) = p.parent() {
        fs::create_dir_all(parent)?;
    }
    fs::write(&p, serde_json::to_string_pretty(barriers)?)?;
    Ok(())
}

pub fn fanout_barrier(
    root: &Path,
    targets: &[String],
    mission: &str,
    timeout_sec: u64,
    delivery: &str,
) -> Result<BarrierRecord> {
    let snap = fleet_live(root)?;
    let barrier_id = format!("bar_{}", &Uuid::new_v4().simple().to_string()[..10]);
    let mut b_targets = Vec::new();
    for t in targets {
        let (ag_opt, au_opt) = resolve_target(&snap, t);
        if let Some(ag) = ag_opt {
            let prompt = format!(
                "[KOMUTAN PARALEL BARIYER {}] Gorev: {} — Bitince ozetle ve tamamla.",
                barrier_id, mission
            );
            let disp = agent_steer(root, &ag.session_id, &prompt, delivery, "KOMUTAN_BARRIER");
            b_targets.push(BarrierTarget {
                role: ag.role.clone(),
                session_id: ag.session_id.clone(),
                baseline_idle_ms: ag.time_idle_ms,
                dispatched_ok: disp.is_ok(),
                finished: false,
                error: disp.err().map(|e| e.to_string()),
            });
        } else if let Some(au) = au_opt {
            let disp = agent_control(root, &au.id, "run_now");
            b_targets.push(BarrierTarget {
                role: au.name.clone(),
                session_id: au.session_id.clone(),
                baseline_idle_ms: 0,
                dispatched_ok: disp.is_ok(),
                finished: false,
                error: disp.err().map(|e| e.to_string()),
            });
        } else {
            b_targets.push(BarrierTarget {
                role: t.clone(),
                session_id: String::new(),
                baseline_idle_ms: 0,
                dispatched_ok: false,
                finished: false,
                error: Some(format!("Hedef bulunamadi: {}", t)),
            });
        }
    }

    let rec = BarrierRecord {
        barrier_id,
        mission: mission.to_string(),
        created_at: Utc::now().to_rfc3339(),
        created_ms: now_ms(),
        timeout_sec: timeout_sec.clamp(30, 3600),
        targets: b_targets,
        completed: false,
        notified: false,
    };

    let mut all = load_barriers(root);
    all.push(rec.clone());
    if all.len() > 30 {
        all.drain(0..all.len() - 30);
    }
    save_barriers(root, &all)?;
    Ok(rec)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stall_score_scales_monotonically() {
        assert_eq!(compute_stall_score(0, 1, 0), 0);
        assert!(compute_stall_score(45, 1, 0) < 40);
        assert!(compute_stall_score(180, 4, 1) >= 70);
        assert_eq!(compute_stall_score(900, 20, 5), 100);
    }

    #[test]
    fn idempotent_msg_id_is_stable_within_bucket() {
        let a = build_idempotent_msg_id("ses_1", "hello");
        let b = build_idempotent_msg_id("ses_1", "hello");
        let c = build_idempotent_msg_id("ses_1", "other");
        assert_eq!(a, b);
        assert_ne!(a, c);
        assert!(a.starts_with("msg_v5_"));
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
