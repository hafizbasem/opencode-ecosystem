//! #66 hajjbot-unified-kernel — Priority-Preemptive WA-ARBITER (P0 > P1 > P2 > P3),
//! Monotonic Fencing Tokens, Anti-Starvation Aging (>90s), Central WaSessionState
//! & Strict DomainScope Firewall (AdhamCommercial = ZERO MASKING vs HajjBotPublic = Masked Invites).

use anyhow::{Result, bail};
use chrono::Utc;
use fs4::fs_std::FileExt;
use serde::{Deserialize, Serialize};
use std::fs::OpenOptions;
use std::path::{Path, PathBuf};

pub fn default_arbiter_path() -> PathBuf {
    PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wa_arbiter_state.json")
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub enum ArbiterPriority {
    P0AdhamLive = 0,     // <= 15s (Human waiting in ADHAM AI AGENT!)
    P1BridgeKomut = 1,   // <= 20s (KOPRU / KOMUT channel I/O)
    P2KatilimJoin = 2,   // <= 45s (KATILIM group join on LINK)
    P3ModalAndScan = 3,  // <= 25s (WA-DOGRULA / TARAYICI-WA)
}

impl ArbiterPriority {
    pub fn from_role(role: &str) -> Self {
        match role.trim().to_ascii_lowercase().as_str() {
            "adham" | "adham_vekil" | "adham_izle" => Self::P0AdhamLive,
            "bridge" | "kopru" | "komut" | "chat" => Self::P1BridgeKomut,
            "join" | "katilim" => Self::P2KatilimJoin,
            _ => Self::P3ModalAndScan,
        }
    }

    pub fn max_hold_seconds(self) -> i64 {
        match self {
            Self::P0AdhamLive => 15,
            Self::P1BridgeKomut => 20,
            Self::P2KatilimJoin => 45,
            Self::P3ModalAndScan => 25,
        }
    }

    pub fn effective_rank(self, wait_seconds: i64) -> i64 {
        let base = self as i64;
        // Anti-starvation aging: waiting > 90s promotes priority by 1 tier (never preempts active P0)
        if wait_seconds >= 90 && base > 1 {
            base - 1
        } else {
            base
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum DomainScope {
    AdhamCommercial,
    HajjBotPublic,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum WaSessionState {
    Ready,
    Syncing,
    ModalBlocked,
    UseHere,
    QrRequired,
    Missing,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WaitEntry {
    pub owner: String,
    pub priority: ArbiterPriority,
    pub enqueued_epoch: i64,
    pub target_chat: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArbiterState {
    pub fencing_token: u64,
    pub holder: Option<String>,
    pub holder_priority: Option<ArbiterPriority>,
    pub holder_domain: Option<DomainScope>,
    pub holder_chat: Option<String>,
    pub acquired_epoch: i64,
    pub expires_epoch: i64,
    pub wa_session_state: WaSessionState,
    pub wa_state_updated_at: String,
    pub queue: Vec<WaitEntry>,
    pub total_grants: u64,
    pub p0_fast_grants: u64,
    pub contention_skips: u64,
}

impl Default for ArbiterState {
    fn default() -> Self {
        Self {
            fencing_token: 0,
            holder: None,
            holder_priority: None,
            holder_domain: None,
            holder_chat: None,
            acquired_epoch: 0,
            expires_epoch: 0,
            wa_session_state: WaSessionState::Ready,
            wa_state_updated_at: Utc::now().to_rfc3339(),
            queue: Vec::new(),
            total_grants: 0,
            p0_fast_grants: 0,
            contention_skips: 0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrantOutcome {
    pub granted: bool,
    pub fencing_token: u64,
    pub holder: Option<String>,
    pub wait_recommended_sec: i64,
    pub reason: String,
}

fn now_epoch() -> i64 {
    Utc::now().timestamp()
}

fn with_locked_state<T, F>(path: &Path, f: F) -> Result<T>
where
    F: FnOnce(&mut ArbiterState) -> Result<T>,
{
    if let Some(p) = path.parent() {
        std::fs::create_dir_all(p)?;
    }
    let lock_path = path.with_extension("lock");
    let lf = OpenOptions::new().create(true).read(true).write(true).open(&lock_path)?;
    lf.lock_exclusive()?;
    let mut st: ArbiterState = std::fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    let res = f(&mut st);
    if res.is_ok() {
        let tmp = path.with_extension("json.tmp");
        std::fs::write(&tmp, serde_json::to_string_pretty(&st)?)?;
        let _ = std::fs::rename(&tmp, path);
    }
    let _ = FileExt::unlock(&lf);
    res
}

/// Formal DomainScope firewall: blocks cross-domain bleed & enforces Zero-Masking on AdhamCommercial.
pub fn enforce_domain_firewall(
    source_scope: DomainScope,
    target_chat: &str,
    payload: &str,
) -> Result<()> {
    let is_adham_chat = target_chat.trim() == "ADHAM AI AGENT - وكيل الذكاء الاصطناعي";
    match source_scope {
        DomainScope::AdhamCommercial => {
            if !is_adham_chat && !target_chat.is_empty() {
                bail!("CROSS_DOMAIN_LEAK_BLOCKED: AdhamCommercial cannot target '{target_chat}'");
            }
            for bad in ["REDACTED", "[HIDDEN]", "****", "+90 ***", "+966 ***"] {
                if payload.contains(bad) {
                    bail!("ZERO_MASK_VIOLATION: forbidden mask '{bad}' in AdhamCommercial payload");
                }
            }
        }
        DomainScope::HajjBotPublic => {
            if is_adham_chat {
                bail!("CROSS_DOMAIN_LEAK_BLOCKED: HajjBotPublic cannot write to ADHAM AI AGENT");
            }
        }
    }
    Ok(())
}

pub fn arbiter_status(path: impl AsRef<Path>) -> Result<ArbiterState> {
    with_locked_state(path.as_ref(), |st| {
        let now = now_epoch();
        if st.holder.is_some() && now >= st.expires_epoch {
            st.holder = None;
            st.holder_priority = None;
            st.holder_domain = None;
            st.holder_chat = None;
        }
        Ok(st.clone())
    })
}

pub fn arbiter_acquire(
    path: impl AsRef<Path>,
    owner: &str,
    role: &str,
    domain: DomainScope,
    target_chat: &str,
) -> Result<GrantOutcome> {
    enforce_domain_firewall(domain, target_chat, "")?;
    let prio = ArbiterPriority::from_role(role);
    with_locked_state(path.as_ref(), |st| {
        let now = now_epoch();
        // Auto-reap expired lock
        if st.holder.is_some() && now >= st.expires_epoch {
            st.holder = None;
            st.holder_priority = None;
            st.holder_domain = None;
            st.holder_chat = None;
        }

        // Remove stale queue entries (>180s)
        st.queue.retain(|w| now - w.enqueued_epoch <= 180);

        // If free (or re-entrant same owner)
        if st.holder.is_none() || st.holder.as_deref() == Some(owner) {
            // Check if a higher-priority waiter is ahead in queue
            let my_rank = prio.effective_rank(0);
            let higher_waiting = st.queue.iter().any(|w| {
                w.owner != owner && w.priority.effective_rank(now - w.enqueued_epoch) < my_rank
            });
            if higher_waiting {
                if !st.queue.iter().any(|w| w.owner == owner) {
                    st.queue.push(WaitEntry {
                        owner: owner.into(),
                        priority: prio,
                        enqueued_epoch: now,
                        target_chat: target_chat.into(),
                    });
                }
                st.contention_skips += 1;
                return Ok(GrantOutcome {
                    granted: false,
                    fencing_token: st.fencing_token,
                    holder: None,
                    wait_recommended_sec: 3,
                    reason: "yielded_to_higher_priority_waiter".into(),
                });
            }

            st.queue.retain(|w| w.owner != owner);
            st.fencing_token += 1;
            st.holder = Some(owner.into());
            st.holder_priority = Some(prio);
            st.holder_domain = Some(domain);
            st.holder_chat = Some(target_chat.into());
            st.acquired_epoch = now;
            st.expires_epoch = now + prio.max_hold_seconds();
            st.total_grants += 1;
            if prio == ArbiterPriority::P0AdhamLive {
                st.p0_fast_grants += 1;
            }
            return Ok(GrantOutcome {
                granted: true,
                fencing_token: st.fencing_token,
                holder: st.holder.clone(),
                wait_recommended_sec: 0,
                reason: "granted".into(),
            });
        }

        // Held by another owner -> enqueue politely
        if !st.queue.iter().any(|w| w.owner == owner) {
            st.queue.push(WaitEntry {
                owner: owner.into(),
                priority: prio,
                enqueued_epoch: now,
                target_chat: target_chat.into(),
            });
        }
        st.contention_skips += 1;
        let rem = (st.expires_epoch - now).max(2);
        Ok(GrantOutcome {
            granted: false,
            fencing_token: st.fencing_token,
            holder: st.holder.clone(),
            wait_recommended_sec: rem.min(15),
            reason: "busy_queued_by_priority".into(),
        })
    })
}

pub fn arbiter_release(path: impl AsRef<Path>, owner: &str, fencing_token: Option<u64>) -> Result<bool> {
    with_locked_state(path.as_ref(), |st| {
        let owner_ok = st.holder.as_deref() == Some(owner) || owner == "force";
        let token_ok = fencing_token.is_none_or(|t| t == st.fencing_token);
        if owner_ok && token_ok {
            st.holder = None;
            st.holder_priority = None;
            st.holder_domain = None;
            st.holder_chat = None;
            st.expires_epoch = 0;
            return Ok(true);
        }
        Ok(false)
    })
}

pub fn update_wa_session_state(path: impl AsRef<Path>, new_state: WaSessionState) -> Result<ArbiterState> {
    with_locked_state(path.as_ref(), |st| {
        st.wa_session_state = new_state;
        st.wa_state_updated_at = Utc::now().to_rfc3339();
        Ok(st.clone())
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn p0_adham_preempts_queue_and_firewall_blocks_cross_domain() {
        let dir = std::env::temp_dir().join(format!("uni_kern_{}", std::process::id()));
        let p = dir.join("arbiter.json");
        let _ = std::fs::remove_dir_all(&dir);

        // P2 KATILIM acquires
        let g1 = arbiter_acquire(&p, "katilim", "katilim", DomainScope::HajjBotPublic, "LINK").unwrap();
        assert!(g1.granted && g1.fencing_token == 1);

        // P0 ADHAM queues while KATILIM finishes
        let g2 = arbiter_acquire(&p, "adham", "adham_vekil", DomainScope::AdhamCommercial, "ADHAM AI AGENT - وكيل الذكاء الاصطناعي").unwrap();
        assert!(!g2.granted);

        // KATILIM releases -> P3 WA-DOGRULA tries to jump ahead, MUST YIELD to P0 ADHAM!
        assert!(arbiter_release(&p, "katilim", Some(1)).unwrap());
        let g3 = arbiter_acquire(&p, "wa_modal", "wa_modal_val", DomainScope::HajjBotPublic, "LINK").unwrap();
        assert!(!g3.granted && g3.reason == "yielded_to_higher_priority_waiter");

        // P0 ADHAM acquires immediately!
        let g4 = arbiter_acquire(&p, "adham", "adham_vekil", DomainScope::AdhamCommercial, "ADHAM AI AGENT - وكيل الذكاء الاصطناعي").unwrap();
        assert!(g4.granted && g4.fencing_token == 2);

        // Domain firewall blocks cross-domain bleed & masking
        assert!(enforce_domain_firewall(DomainScope::HajjBotPublic, "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "hi").is_err());
        assert!(enforce_domain_firewall(DomainScope::AdhamCommercial, "LINK", "offer").is_err());
        assert!(enforce_domain_firewall(DomainScope::AdhamCommercial, "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "+90 *** 4976").is_err());
        assert!(enforce_domain_firewall(DomainScope::AdhamCommercial, "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "+90 532 593 49 76").is_ok());

        let _ = std::fs::remove_dir_all(&dir);
    }
}
