//! Shared domain types for HajjBot APEX-FLEET v3.0.
//!
//! Compile-time security invariants:
//! - [`MaskedInviteCode`] masks invite codes to `****<last6>` on both `Display` and `Debug`,
//!   making accidental raw invite-code leakage into logs/traces structurally impossible.

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::fmt;

pub const ENGINE_VERSION: &str = "19.0.0";
pub const POLICY_VERSION: &str = "r16-strict-v1";
pub const EXIT_CODE_PLANE_VIOLATION: i32 = 42;
pub const HTTP_STATUS_PLANE_VIOLATION: u16 = 403;

/// Invite code wrapper that NEVER prints raw codes via `Display` or `Debug`.
#[derive(Clone, PartialEq, Eq, Hash, Serialize, Deserialize, JsonSchema)]
#[serde(transparent)]
pub struct MaskedInviteCode(String);

impl MaskedInviteCode {
    pub fn new(raw: impl Into<String>) -> Self {
        Self(raw.into().trim().to_string())
    }

    /// K-80B v9.5: Normalizes glued 23-24 char chat-scraped tokens down to their canonical 22-char invite prefix.
    pub fn normalize_22(raw: &str) -> Option<Self> {
        let t = raw.trim();
        let cand = if t.len() >= 22 && t.len() <= 24 && t.is_ascii() {
            &t[..22]
        } else {
            t
        };
        let m = Self(cand.to_string());
        if m.is_valid() { Some(m) } else { None }
    }

    /// Explicit opt-in for database persistence or WhatsApp LINK staging.
    pub fn expose_raw(&self) -> &str {
        &self.0
    }

    /// Always-safe masked suffix (`****<last6>`).
    pub fn masked(&self) -> String {
        let len = self.0.len();
        if len <= 6 {
            "****".to_string()
        } else {
            format!("****{}", &self.0[len - 6..])
        }
    }

    /// K-80B v9.5: Canonical WhatsApp group invite codes are strictly 22 alphanumeric chars.
    pub fn is_valid(&self) -> bool {
        let s = self.0.as_bytes();
        if s.len() != 22 {
            return false;
        }
        let mut has_upper = false;
        let mut has_lower = false;
        let mut has_digit = false;
        for &b in s {
            if b.is_ascii_uppercase() {
                has_upper = true;
            } else if b.is_ascii_lowercase() {
                has_lower = true;
            } else if b.is_ascii_digit() {
                has_digit = true;
            } else {
                return false;
            }
        }
        (has_upper && has_lower) || (has_digit && (has_upper || has_lower))
    }
}

impl fmt::Display for MaskedInviteCode {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.masked())
    }
}

impl fmt::Debug for MaskedInviteCode {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "MaskedInviteCode({})", self.masked())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct GroupRow {
    pub id: i64,
    pub code: String,
    pub url: String,
    pub name: String,
    pub lang: String,
    pub region: String,
    pub source: String,
    pub hint: String,
    pub note: String,
    pub status: String,
    pub topic: String,
    pub found_at: Option<String>,
    pub validated_at: Option<String>,
    pub checked_at: Option<String>,
    pub validation_note: Option<String>,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct CandidateItem {
    pub code: String,
    pub code_masked: String,
    pub url: String,
    pub name: String,
    pub lang: String,
    pub region: String,
    pub source: String,
    pub topic: String,
    pub priority_score: f64,
    pub tr_signal_ok: bool,
    pub already_member_risk: bool,
    pub rationale: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct StatusCounts {
    #[serde(rename = "joinedChat")]
    pub joined_chat: i64,
    pub requested: i64,
    #[serde(rename = "joinedCommunity")]
    pub joined_community: i64,
    #[serde(rename = "skippedCommunity")]
    pub skipped_community: i64,
    pub expired: i64,
    #[serde(rename = "pendingCheck")]
    pub pending_check: i64,
    pub unchecked: i64,
    #[serde(rename = "rateLimited")]
    pub rate_limited: i64,
    #[serde(rename = "joinedReadonly")]
    pub joined_readonly: i64,
    #[serde(rename = "skippedIrrelevant")]
    pub skipped_irrelevant: i64,
    #[serde(rename = "alreadyMember")]
    pub already_member: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct LockPublic {
    pub active: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub token: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub acquired_at: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub expires_at: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub remaining_seconds: Option<i64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct GuardSnapshot {
    pub engine: String,
    pub version: String,
    pub now: String,
    pub paused: bool,
    pub paused_at: Option<String>,
    pub stop_until: Option<String>,
    pub stop_active: bool,
    pub stop_coordinator_file: bool,
    pub cap: i64,
    pub used: i64,
    pub cap_remaining: i64,
    pub last_attempt_at: Option<String>,
    pub last_attempt_code: Option<String>,
    pub interval_seconds: i64,
    pub next_eligible_at: Option<String>,
    pub wait_seconds: i64,
    pub can_attempt: bool,
    pub reason: String,
    pub cooldown_count: usize,
    pub lock: LockPublic,
    pub counts: StatusCounts,
    pub total_groups: i64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub next_codes: Option<Vec<CandidateItem>>,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct FunnelSnapshot {
    pub ok: bool,
    pub engine: String,
    pub now: String,
    pub total_groups: i64,
    pub pending_check_total: i64,
    pub eligible_tr: usize,
    pub eligible_non_tr: usize,
    pub unchecked_total: i64,
    pub joined_total: i64,
    pub requested_total: i64,
    pub already_member_total: i64,
    pub expired_total: i64,
    pub joins_today: i64,
    pub attempts_24h: i64,
    pub joined_24h: i64,
    pub already_member_24h: i64,
    pub already_member_leak_pct_24h: f64,
    pub top_tr_candidates: Vec<CandidateItem>,
    pub by_lang: BTreeMap<String, i64>,
    pub top_sources_joined: Vec<(String, i64)>,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct CodeCheckResult {
    pub ok: bool,
    pub engine: String,
    pub total: usize,
    pub known_count: usize,
    pub new_count: usize,
    pub dupe_rate: f64,
    pub new_codes: Vec<String>,
    pub known_codes: Vec<String>,
    pub invalid: Vec<String>,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct TabLeaseStatus {
    pub ok: bool,
    pub engine: String,
    pub now: String,
    pub group: String,
    pub locked: bool,
    pub owner: Option<String>,
    pub token: Option<String>,
    pub inherited_from: Option<String>,
    pub purpose: Option<String>,
    pub tab_id: Option<serde_json::Value>,
    pub expires_at: Option<String>,
    pub remaining_seconds: i64,
    pub queue_length: usize,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct BiAnalyticsReport {
    pub ok: bool,
    pub engine: String,
    pub now: String,
    pub total_groups: i64,
    pub status_breakdown: BTreeMap<String, i64>,
    pub lang_breakdown: BTreeMap<String, i64>,
    pub topic_breakdown: BTreeMap<String, i64>,
    pub source_roi: Vec<SourceRoiRow>,
    pub daily_attempts_7d: Vec<DailyAttemptRow>,
    pub aging_pending_over_7d: i64,
    pub active_alarms: usize,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct SourceRoiRow {
    pub source: String,
    pub total: i64,
    pub joined: i64,
    pub requested: i64,
    pub already_member: i64,
    pub expired: i64,
    pub yield_pct: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct DailyAttemptRow {
    pub day: String,
    pub attempts: i64,
    pub joined: i64,
    pub requested: i64,
    pub already_member: i64,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn masked_invite_code_never_leaks_in_display_or_debug() {
        let code = MaskedInviteCode::new("AbCdEf1234567890GhIjKl");
        assert!(code.is_valid());
        assert_eq!(format!("{code}"), "****GhIjKl");
        assert!(!format!("{code:?}").contains("AbCdEf123456"));
        assert_eq!(code.expose_raw(), "AbCdEf1234567890GhIjKl");
    }

    #[test]
    fn invalid_invite_codes_rejected() {
        assert!(!MaskedInviteCode::new("short").is_valid());
        assert!(!MaskedInviteCode::new("alllowercasecharacters").is_valid());
        assert!(!MaskedInviteCode::new("has-invalid-dash-12345").is_valid());
    }
}
