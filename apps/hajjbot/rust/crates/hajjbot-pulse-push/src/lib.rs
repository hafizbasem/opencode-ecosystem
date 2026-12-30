//! HajjBot SOVEREIGN COMMANDER v5.0 — YAZILIM #1: `hajjbot-pulse-push`
//!
//! Sub-Second Live Event & Commander Interrupt Bus:
//! - Watches OpenCode `opencode.db` (RO), `hajjbot.sqlite3`, and `commander_barriers.json`
//! - Detects: Agent Finished, Agent Stalled (`stall_score >= 70`), Automation Failure Delta,
//!   Barrier Completed, New Group Join (`joinedChat`/`requested`), Discovery Wave (`total_groups` +N)
//! - Coalesces bursts (anti-spam) and pushes P0 (`steer`) / P1 (`queue`) straight into KOMUTAN (`#l0tN2U`)!

use anyhow::Result;
use chrono::Utc;
use fs4::fs_std::FileExt;
use hajjbot_db::HajjDb;
use hajjbot_xray::{KOMUTAN_SESSION_ID, agent_steer, fleet_live, load_barriers, save_barriers};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::collections::hash_map::DefaultHasher;
use std::fs::{self, OpenOptions};
use std::hash::{Hash, Hasher};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum PushPriority {
    P0Critical,
    P1Progress,
    P2Telemetry,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommanderNotification {
    pub id: String,
    pub ts: String,
    pub priority: PushPriority,
    pub category: String,
    pub source_agent: String,
    pub summary: String,
    pub detail: Value,
    pub pushed_to_komutan: bool,
    pub acked: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PushPolicy {
    pub enabled: bool,
    pub push_p0_steer: bool,
    pub push_p1_queue: bool,
    pub stall_threshold: u32,
    pub discovery_wave_min_delta: i64,
    pub cooldown_sec: i64,
}

impl Default for PushPolicy {
    fn default() -> Self {
        Self {
            enabled: true,
            push_p0_steer: true,
            push_p1_queue: true,
            stall_threshold: 70,
            discovery_wave_min_delta: 3,
            cooldown_sec: 45,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct PulseWatermark {
    pub initialized: bool,
    pub last_total_groups: i64,
    #[serde(default)]
    pub last_eligible_tr: i64,
    pub last_joined_chat: i64,
    pub last_joined_readonly: i64,
    pub last_requested: i64,
    pub automation_failures: HashMap<String, i64>,
    pub automation_runs: HashMap<String, i64>,
    pub session_idle_ms: HashMap<String, i64>,
    pub session_was_busy: HashMap<String, bool>,
    pub session_busy_started_sec: HashMap<String, i64>,
    pub last_push_epoch_by_key: HashMap<String, i64>,
    #[serde(default)]
    pub last_p1_push_epoch: i64,
    #[serde(default)]
    pub last_digest_hash: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PollOutcome {
    pub ok: bool,
    pub ts: String,
    pub initialized_baseline: bool,
    pub new_notifications: Vec<CommanderNotification>,
    pub pushed_count: usize,
    pub active_stalls: usize,
    pub failing_automations: usize,
}

fn now_sec() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0)
}

pub fn policy_path(root: &Path) -> PathBuf {
    root.join("data").join("commander_push_policy.json")
}

pub fn watermark_path(root: &Path) -> PathBuf {
    root.join("logs").join("runtime").join("pulse_push_state.json")
}

pub fn notifications_path(root: &Path) -> PathBuf {
    root.join("data").join("commander_notifications.jsonl")
}

pub fn load_policy(root: &Path) -> PushPolicy {
    fs::read_to_string(policy_path(root))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

pub fn save_policy(root: &Path, p: &PushPolicy) -> Result<()> {
    let path = policy_path(root);
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    fs::write(&path, serde_json::to_string_pretty(p)?)?;
    Ok(())
}

fn load_watermark(root: &Path) -> PulseWatermark {
    fs::read_to_string(watermark_path(root))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

fn save_watermark(root: &Path, wm: &PulseWatermark) -> Result<()> {
    let path = watermark_path(root);
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    fs::write(&path, serde_json::to_string_pretty(wm)?)?;
    Ok(())
}

fn append_notification(root: &Path, n: &CommanderNotification) -> Result<()> {
    let path = notifications_path(root);
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let mut f = OpenOptions::new().create(true).append(true).open(&path)?;
    writeln!(f, "{}", serde_json::to_string(n)?)?;
    Ok(())
}

pub fn read_notifications(root: &Path, limit: usize, unread_only: bool) -> Vec<CommanderNotification> {
    let Ok(raw) = fs::read_to_string(notifications_path(root)) else {
        return Vec::new();
    };
    let mut list: Vec<CommanderNotification> = raw
        .lines()
        .filter(|l| !l.trim().is_empty())
        .filter_map(|l| serde_json::from_str(l).ok())
        .filter(|n: &CommanderNotification| !unread_only || !n.acked)
        .collect();
    if list.len() > limit {
        list = list.split_off(list.len() - limit);
    }
    list
}

pub fn ack_all_notifications(root: &Path) -> Result<usize> {
    let path = notifications_path(root);
    let Ok(raw) = fs::read_to_string(&path) else {
        return Ok(0);
    };
    let mut out = Vec::new();
    let mut acked_cnt = 0usize;
    for line in raw.lines() {
        if line.trim().is_empty() {
            continue;
        }
        if let Ok(mut n) = serde_json::from_str::<CommanderNotification>(line) {
            if !n.acked {
                n.acked = true;
                acked_cnt += 1;
            }
            out.push(serde_json::to_string(&n)?);
        }
    }
    // Keep last 400 lines bounded
    if out.len() > 400 {
        out = out.split_off(out.len() - 400);
    }
    fs::write(&path, out.join("\n") + if out.is_empty() { "" } else { "\n" })?;
    Ok(acked_cnt)
}

fn can_emit_key(wm: &mut PulseWatermark, key: &str, cooldown_sec: i64, now: i64) -> bool {
    if let Some(&prev) = wm.last_push_epoch_by_key.get(key)
        && now - prev < cooldown_sec
    {
        return false;
    }
    wm.last_push_epoch_by_key.insert(key.to_string(), now);
    true
}

pub fn poll_once(root: &Path, push_live: bool) -> Result<PollOutcome> {
    // K-34 formal invariant (blood/hajjbot-push-coalesce): exclusive fs4 OS lock eliminates duplicate push races!
    let lock_path = root.join("logs").join("runtime").join("pulse_push_state.lock");
    if let Some(par) = lock_path.parent() {
        let _ = fs::create_dir_all(par);
    }
    let lock_file = OpenOptions::new().create(true).read(true).write(true).open(&lock_path)?;
    if lock_file.try_lock_exclusive().is_err() {
        return Ok(PollOutcome {
            ok: true,
            ts: Utc::now().to_rfc3339(),
            initialized_baseline: false,
            new_notifications: Vec::new(),
            pushed_count: 0,
            active_stalls: 0,
            failing_automations: 0,
        });
    }
    let _guard_res = poll_once_locked(root, push_live);
    let _ = lock_file.unlock();
    _guard_res
}

fn poll_once_locked(root: &Path, push_live: bool) -> Result<PollOutcome> {
    let policy = load_policy(root);
    let mut wm = load_watermark(root);
    let snap = fleet_live(root)?;
    let db = HajjDb::open_root(root)?;
    let guard = db.guard_snapshot(false)?;
    let funnel = db.funnel_snapshot()?;
    let now = now_sec();

    let total_groups = guard.total_groups;
    let eligible_tr = funnel.eligible_tr as i64;
    let joined_chat = guard.counts.joined_chat;
    let joined_readonly = guard.counts.joined_readonly;
    let requested = guard.counts.requested;

    if !wm.initialized {
        wm.initialized = true;
        wm.last_total_groups = total_groups;
        wm.last_eligible_tr = eligible_tr;
        wm.last_joined_chat = joined_chat;
        wm.last_joined_readonly = joined_readonly;
        wm.last_requested = requested;
        for au in &snap.automations {
            wm.automation_failures.insert(au.id.clone(), au.failures);
            wm.automation_runs.insert(au.id.clone(), au.run_count);
        }
        for ag in &snap.agents {
            wm.session_idle_ms.insert(ag.session_id.clone(), ag.time_idle_ms);
            wm.session_was_busy
                .insert(ag.session_id.clone(), ag.state == "BUSY" || ag.state == "STALLED");
        }
        save_watermark(root, &wm)?;
        return Ok(PollOutcome {
            ok: true,
            ts: Utc::now().to_rfc3339(),
            initialized_baseline: true,
            new_notifications: Vec::new(),
            pushed_count: 0,
            active_stalls: snap.agents_stalled,
            failing_automations: snap.automations_failing,
        });
    }

    let mut events: Vec<CommanderNotification> = Vec::new();
    let make_notif = |priority: PushPriority, category: &str, src: &str, summary: String, detail: Value| {
        CommanderNotification {
            id: format!("ntf_{}", &Uuid::new_v4().simple().to_string()[..10]),
            ts: Utc::now().to_rfc3339(),
            priority,
            category: category.to_string(),
            source_agent: src.to_string(),
            summary,
            detail,
            pushed_to_komutan: false,
            acked: false,
        }
    };

    // 1) Automation failure deltas (P0!)
    for au in &snap.automations {
        let prev_f = *wm.automation_failures.get(&au.id).unwrap_or(&0);
        if au.failures > prev_f && can_emit_key(&mut wm, &format!("fail:{}", au.id), policy.cooldown_sec, now) {
            events.push(make_notif(
                PushPriority::P0Critical,
                "automation_failed",
                &au.name,
                format!("🚨 [HATA] {} fail {} -> {} ({})", au.name, prev_f, au.failures, au.last_outcome),
                json!({ "automation_id": au.id, "prev": prev_f, "now": au.failures, "preview": au.last_output_preview }),
            ));
        }
        wm.automation_failures.insert(au.id.clone(), au.failures);
        wm.automation_runs.insert(au.id.clone(), au.run_count);
    }

    // 2) Agent stalls & agent turn finishes!
    for ag in &snap.agents {
        if ag.session_id == KOMUTAN_SESSION_ID {
            continue;
        }
        if ag.stall_score >= policy.stall_threshold
            && can_emit_key(&mut wm, &format!("stall:{}", ag.session_id), policy.cooldown_sec * 2, now)
        {
            events.push(make_notif(
                PushPriority::P0Critical,
                "agent_stalled",
                &ag.role,
                format!(
                    "⚠️ [TAKILDI] {} (#{}) {}sn'dir mesgul (stall_score={}, son arac: {})",
                    ag.role,
                    ag.short_id,
                    ag.busy_sec,
                    ag.stall_score,
                    ag.last_tool.as_deref().unwrap_or("?")
                ),
                json!({ "session_id": ag.session_id, "busy_sec": ag.busy_sec, "stall_score": ag.stall_score }),
            ));
        }

        let was_busy = *wm.session_was_busy.get(&ag.session_id).unwrap_or(&false);
        let prev_idle = *wm.session_idle_ms.get(&ag.session_id).unwrap_or(&0);
        let is_now_busy = ag.state == "BUSY" || ag.state == "STALLED";
        if is_now_busy && !was_busy {
            wm.session_busy_started_sec.insert(ag.session_id.clone(), now);
        }
        let busy_dur = wm
            .session_busy_started_sec
            .get(&ag.session_id)
            .map(|&s| (now - s).max(0))
            .unwrap_or(0);
        let is_err_finish = ag.idle_outcome.as_deref() == Some("error");
        // K-25: Skip short (<12s) non-error no-op guard exits so KOMUTAN isn't woken by idle skips!
        if was_busy
            && !is_now_busy
            && ag.time_idle_ms > prev_idle
            && (busy_dur >= 12 || is_err_finish)
            && can_emit_key(&mut wm, &format!("done:{}", ag.session_id), policy.cooldown_sec, now)
        {
            events.push(make_notif(
                if is_err_finish { PushPriority::P0Critical } else { PushPriority::P1Progress },
                "agent_finished",
                &ag.role,
                format!(
                    "{} [BİTTİ] {} (#{}) turunu tamamladı ({}sn, sonuç: {})",
                    if is_err_finish { "🚨" } else { "✅" },
                    ag.role,
                    ag.short_id,
                    busy_dur,
                    ag.idle_outcome.as_deref().unwrap_or("ok")
                ),
                json!({ "session_id": ag.session_id, "busy_dur_sec": busy_dur, "idle_outcome": ag.idle_outcome, "tokens_total": ag.tokens_total }),
            ));
        }
        wm.session_was_busy.insert(ag.session_id.clone(), is_now_busy);
        wm.session_idle_ms.insert(ag.session_id.clone(), ag.time_idle_ms);
    }

    // 3) Live DB joins (chat + readonly + requested) & discovery waves (P1!)
    if joined_chat > wm.last_joined_chat {
        let delta = joined_chat - wm.last_joined_chat;
        events.push(make_notif(
            PushPriority::P1Progress,
            "join_succeeded",
            "KATILIM",
            format!("🎉 [KATILIM] +{} yeni SOHBETE AÇIK grup! (joinedChat: {} -> {})", delta, wm.last_joined_chat, joined_chat),
            json!({ "delta": delta, "joinedChat": joined_chat, "requested": requested }),
        ));
    }
    if joined_readonly > wm.last_joined_readonly {
        let delta = joined_readonly - wm.last_joined_readonly;
        events.push(make_notif(
            PushPriority::P1Progress,
            "join_readonly_succeeded",
            "KATILIM",
            format!("📢 [KATILIM-DUYURU] +{} yeni gruba katılındı (joinedReadonly: {} -> {})", delta, wm.last_joined_readonly, joined_readonly),
            json!({ "delta": delta, "joinedReadonly": joined_readonly, "joinedChat": joined_chat }),
        ));
    }
    if requested > wm.last_requested {
        let delta = requested - wm.last_requested;
        events.push(make_notif(
            PushPriority::P1Progress,
            "join_requested",
            "KATILIM",
            format!("📨 [İSTEK] +{} yeni grup katılım isteği gönderildi (requested: {} -> {})", delta, wm.last_requested, requested),
            json!({ "delta": delta, "requested": requested, "joinedChat": joined_chat }),
        ));
    }
    // K-34: Fire discovery_wave ONLY on real `eligible_tr` increase (NEVER raw non-TR/dead total_groups!)
    if eligible_tr > wm.last_eligible_tr && (eligible_tr - wm.last_eligible_tr) >= policy.discovery_wave_min_delta.min(2) {
        let delta = eligible_tr - wm.last_eligible_tr;
        events.push(make_notif(
            PushPriority::P1Progress,
            "discovery_wave",
            "ARASTIRMA",
            format!("🔎 [SAF TR KEŞİF DALGASI] +{} yeni doğrulanmış TR İslami aday hazır (eligible_tr: {} -> {})", delta, wm.last_eligible_tr, eligible_tr),
            json!({ "delta": delta, "eligible_tr": eligible_tr, "total_groups": total_groups }),
        ));
    }
    wm.last_total_groups = total_groups;
    wm.last_eligible_tr = eligible_tr;
    wm.last_joined_chat = joined_chat;
    wm.last_joined_readonly = joined_readonly;
    wm.last_requested = requested;

    // 4) Check parallel fan-out barriers!
    let mut barriers = load_barriers(root);
    let mut barriers_dirty = false;
    for b in &mut barriers {
        if b.notified {
            continue;
        }
        for t in &mut b.targets {
            if t.finished || t.session_id.is_empty() {
                continue;
            }
            if let Some(ag) = snap.agents.iter().find(|a| a.session_id == t.session_id)
                && ag.time_idle_ms > t.baseline_idle_ms
                && ag.state == "IDLE"
            {
                t.finished = true;
                barriers_dirty = true;
            }
        }
        let all_done = !b.targets.is_empty() && b.targets.iter().all(|t| t.finished || !t.dispatched_ok);
        if all_done {
            b.completed = true;
            b.notified = true;
            barriers_dirty = true;
            events.push(make_notif(
                PushPriority::P0Critical,
                "barrier_completed",
                "KOMUTAN_BARRIER",
                format!("🏁 [BARİYER BİTTİ] {} ({} ajan tamamlandı) — Görev: {}", b.barrier_id, b.targets.len(), b.mission),
                json!({ "barrier_id": b.barrier_id, "mission": b.mission, "targets": b.targets.len() }),
            ));
        }
    }
    if barriers_dirty {
        let _ = save_barriers(root, &barriers);
    }

    // 5) Persist & optionally push live to KOMUTAN (#l0tN2U) with P0 immediate / P1 180s digest & fingerprint dedupe
    let mut pushed_count = 0usize;
    let has_p0 = events.iter().any(|e| e.priority == PushPriority::P0Critical);
    let has_p1 = events.iter().any(|e| e.priority == PushPriority::P1Progress);
    let p1_window_ok = (now - wm.last_p1_push_epoch) >= 180 || events.iter().any(|e| e.category == "join_succeeded" || e.category == "join_requested");

    if push_live && policy.enabled && ((has_p0 && policy.push_p0_steer) || (has_p1 && policy.push_p1_queue && p1_window_ok)) {
        let delivery = if has_p0 && policy.push_p0_steer { "steer" } else { "queue" };
        let lines: Vec<String> = events.iter().map(|e| format!("- {}", e.summary)).collect();
        let digest = format!(
            "[PULSE-PUSH v2 · {}]\n{}\n(Detay: `commander_notifications` / `ui://hajjbot/warroom`)",
            if has_p0 { "P0-ACİL" } else { "P1-ÖZET" },
            lines.join("\n")
        );
        let mut h = DefaultHasher::new();
        digest.hash(&mut h);
        let cur_hash = h.finish();
        if cur_hash != wm.last_digest_hash && agent_steer(root, KOMUTAN_SESSION_ID, &digest, delivery, "PULSE_PUSH_V2").is_ok() {
            wm.last_digest_hash = cur_hash;
            if !has_p0 {
                wm.last_p1_push_epoch = now;
            }
            for e in &mut events {
                e.pushed_to_komutan = true;
            }
            pushed_count = events.len();
        }
    }

    for e in &events {
        let _ = append_notification(root, e);
    }
    save_watermark(root, &wm)?;

    Ok(PollOutcome {
        ok: true,
        ts: Utc::now().to_rfc3339(),
        initialized_baseline: false,
        new_notifications: events,
        pushed_count,
        active_stalls: snap.agents_stalled,
        failing_automations: snap.automations_failing,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn policy_defaults_and_cooldown_dedupe_work() {
        let p = PushPolicy::default();
        assert!(p.enabled && p.push_p0_steer && p.push_p1_queue);
        assert_eq!(p.stall_threshold, 70);
        let mut wm = PulseWatermark::default();
        assert!(can_emit_key(&mut wm, "fail:a1", 45, 1000));
        assert!(!can_emit_key(&mut wm, "fail:a1", 45, 1020));
        assert!(can_emit_key(&mut wm, "fail:a1", 45, 1050));
    }
}
