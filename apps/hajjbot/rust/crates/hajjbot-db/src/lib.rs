//! HajjBot APEX-FLEET v3.0 — High-Speed SQLite WAL Engine (`rusqlite` + `r2d2`).
//!
//! 100% schema-compatible with `C:\COMPUTERUSEAGENT\whatsapp-groups\data\hajjbot.sqlite3`.
//! Also provides sub-millisecond embedded BI analytics, `PRAGMA data_version` cache hooks,
//! and 3-layer `already_member` shield hydration from both DB and `lists/kullanici-gruplari.csv`.

use anyhow::{Context, Result};
use chrono::{DateTime, Duration, FixedOffset, TimeZone, Utc};
use hajjbot_brain::{AlreadyMemberShield, classify_tr_islamic};
use hajjbot_vec::SemanticMemberIndex;
use hajjbot_types::{
    BiAnalyticsReport, CandidateItem, CodeCheckResult, DailyAttemptRow, ENGINE_VERSION,
    FunnelSnapshot, GroupRow, GuardSnapshot, LockPublic, MaskedInviteCode, SourceRoiRow,
    StatusCounts,
};
use r2d2::Pool;
use r2d2_sqlite::SqliteConnectionManager;
use rusqlite::{Connection, OptionalExtension, params};
use serde_json::Value;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Instant;

#[derive(Debug, Clone)]
pub struct HajjDb {
    pub root: PathBuf,
    pub db_path: PathBuf,
    pool: Pool<SqliteConnectionManager>,
}

impl HajjDb {
    pub fn open_root(root: impl AsRef<Path>) -> Result<Self> {
        let root = root.as_ref().to_path_buf();
        let db_path = root.join("data").join("hajjbot.sqlite3");
        Self::open_path(root, db_path)
    }

    pub fn open_path(root: PathBuf, db_path: PathBuf) -> Result<Self> {
        let manager = SqliteConnectionManager::file(&db_path).with_init(|c| {
            c.execute_batch(
                "PRAGMA journal_mode=WAL;
                 PRAGMA synchronous=NORMAL;
                 PRAGMA busy_timeout=30000;
                 PRAGMA cache_size=-32768;
                 PRAGMA mmap_size=67108864;
                 PRAGMA temp_store=MEMORY;
                 PRAGMA foreign_keys=ON;",
            )
        });
        let pool = Pool::builder()
            .max_size(8)
            .build(manager)
            .with_context(|| format!("opening SQLite pool at {}", db_path.display()))?;
        Ok(Self {
            root,
            db_path,
            pool,
        })
    }

    pub fn conn(&self) -> Result<r2d2::PooledConnection<SqliteConnectionManager>> {
        self.pool.get().context("acquiring sqlite pooled connection")
    }

    pub fn data_version(&self) -> Result<i64> {
        let conn = self.conn()?;
        let dv: i64 = conn.query_row("PRAGMA data_version", [], |r| r.get(0))?;
        Ok(dv)
    }

    pub fn load_config(&self) -> Value {
        let p = self.root.join("config.json");
        fs::read_to_string(&p)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_else(|| serde_json::json!({}))
    }

    pub fn get_state(&self, conn: &Connection, key: &str) -> Option<Value> {
        let raw: Option<String> = conn
            .query_row("SELECT value FROM state WHERE key = ?1", [key], |r| r.get(0))
            .optional()
            .ok()
            .flatten();
        raw.map(|s| serde_json::from_str(&s).unwrap_or(Value::String(s)))
    }

    pub fn set_state(&self, conn: &Connection, key: &str, val: &Value) -> Result<()> {
        let encoded = serde_json::to_string(val)?;
        conn.execute(
            "INSERT INTO state(key, value) VALUES(?1, ?2) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            params![key, encoded],
        )?;
        Ok(())
    }

    pub fn istanbul_now(&self) -> DateTime<FixedOffset> {
        let tz = FixedOffset::east_opt(3 * 3600).unwrap();
        Utc::now().with_timezone(&tz)
    }

    pub fn parse_iso(&self, raw: Option<&str>) -> Option<DateTime<FixedOffset>> {
        let s = raw?.trim();
        if s.is_empty() {
            return None;
        }
        if let Ok(dt) = DateTime::parse_from_rfc3339(s) {
            return Some(dt);
        }
        if let Ok(naive) = chrono::NaiveDateTime::parse_from_str(s, "%Y-%m-%dT%H:%M:%S") {
            let tz = FixedOffset::east_opt(3 * 3600).unwrap();
            return tz.from_local_datetime(&naive).single();
        }
        None
    }

    pub fn status_counts(&self, conn: &Connection) -> Result<(StatusCounts, i64)> {
        let mut stmt = conn.prepare("SELECT status, COUNT(*) FROM groups GROUP BY status")?;
        let mut map: HashMap<String, i64> = HashMap::new();
        let mut total = 0i64;
        let rows = stmt.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))?;
        for row in rows.flatten() {
            total += row.1;
            map.insert(row.0, row.1);
        }
        let get = |k: &str| *map.get(k).unwrap_or(&0);
        let counts = StatusCounts {
            joined_chat: get("joined"),
            requested: get("requested"),
            joined_community: get("joined_community"),
            skipped_community: get("skipped_community"),
            expired: get("expired"),
            pending_check: get("pending_check"),
            unchecked: get("unchecked"),
            rate_limited: get("rate_limited"),
            joined_readonly: get("joined_readonly"),
            skipped_irrelevant: get("skipped_irrelevant"),
            already_member: get("already_member"),
        };
        Ok((counts, total))
    }

    pub fn load_member_names(&self, conn: &Connection) -> Result<Vec<String>> {
        let mut names = Vec::new();
        let mut stmt = conn.prepare(
            "SELECT name FROM groups WHERE status IN ('joined','joined_readonly','already_member','joined_community','requested') AND COALESCE(name,'') != ''",
        )?;
        for name in stmt.query_map([], |r| r.get::<_, String>(0))?.flatten() {
            names.push(name);
        }
        let csv_path = self.root.join("lists").join("kullanici-gruplari.csv");
        if let Ok(raw) = fs::read_to_string(&csv_path) {
            for line in raw.lines().skip(1) {
                if let Some(first) = line.split(',').next() {
                    let t = first.trim().trim_matches('"');
                    if t.len() >= 4 {
                        names.push(t.to_string());
                    }
                }
            }
        }
        Ok(names)
    }

    pub fn build_already_member_shield(&self, conn: &Connection) -> Result<AlreadyMemberShield> {
        let mut shield = AlreadyMemberShield::new();
        let mut stmt = conn.prepare(
            "SELECT name FROM groups WHERE status IN ('joined','joined_readonly','already_member','joined_community','requested') AND COALESCE(name,'') != ''",
        )?;
        let rows = stmt.query_map([], |r| r.get::<_, String>(0))?;
        for name in rows.flatten() {
            shield.add_name(&name);
        }
        let csv_path = self.root.join("lists").join("kullanici-gruplari.csv");
        if csv_path.exists() {
            shield.load_csv(&csv_path);
        }
        Ok(shield)
    }

    pub fn load_all_groups(&self, conn: &Connection) -> Result<Vec<GroupRow>> {
        let mut stmt = conn.prepare(
            "SELECT id, code, url, name, lang, region, source, hint, note, status,
                    COALESCE(topic, 'hac-umre'), found_at, validated_at, checked_at,
                    validation_note, created_at, updated_at
             FROM groups ORDER BY id ASC",
        )?;
        let rows = stmt.query_map([], |r| {
            Ok(GroupRow {
                id: r.get(0)?,
                code: r.get(1)?,
                url: r.get(2)?,
                name: r.get(3)?,
                lang: r.get(4)?,
                region: r.get(5)?,
                source: r.get(6)?,
                hint: r.get(7)?,
                note: r.get(8)?,
                status: r.get(9)?,
                topic: r.get(10)?,
                found_at: r.get(11)?,
                validated_at: r.get(12)?,
                checked_at: r.get(13)?,
                validation_note: r.get(14)?,
                created_at: r.get(15)?,
                updated_at: r.get(16)?,
            })
        })?;
        let mut out = Vec::new();
        for row in rows {
            out.push(row?);
        }
        Ok(out)
    }

    pub fn active_cooldowns(&self, conn: &Connection, now: DateTime<FixedOffset>) -> HashSet<String> {
        let mut out = HashSet::new();
        if let Some(Value::Object(map)) = self.get_state(conn, "code_cooldowns") {
            for (code, info) in map {
                if let Some(until_s) = info.get("until").and_then(|v| v.as_str())
                    && let Some(until) = self.parse_iso(Some(until_s))
                    && until > now
                {
                    out.insert(code);
                }
            }
        }
        out
    }

    pub fn select_candidates(
        &self,
        conn: &Connection,
        limit: usize,
        tr_only: bool,
    ) -> Result<Vec<CandidateItem>> {
        let now = self.istanbul_now();
        let cooldowns = self.active_cooldowns(conn, now);
        let shield = self.build_already_member_shield(conn)?;
        let member_names = self.load_member_names(conn)?;
        let sem_index = SemanticMemberIndex::build(&member_names);

        let mut stmt = conn.prepare(
            "SELECT code, url, name, lang, region, source, hint, note, COALESCE(topic, 'hac-umre')
             FROM groups WHERE status = 'pending_check'",
        )?;
        let mut items: Vec<CandidateItem> = Vec::new();
        let rows = stmt.query_map([], |r| {
            Ok((
                r.get::<_, String>(0)?,
                r.get::<_, String>(1)?,
                r.get::<_, String>(2)?,
                r.get::<_, String>(3)?,
                r.get::<_, String>(4)?,
                r.get::<_, String>(5)?,
                r.get::<_, String>(6)?,
                r.get::<_, String>(7)?,
                r.get::<_, String>(8)?,
            ))
        })?;

        for row in rows.flatten() {
            let (code, url, name, lang, region, source, hint, note, topic) = row;
            if cooldowns.contains(&code) {
                continue;
            }
            let cls = classify_tr_islamic(&name, &hint, &note, &lang);
            if cls.spam_blocked {
                continue;
            }
            if tr_only && !cls.ok {
                continue;
            }
            let am = shield.check(&name, &source);
            let sem_hit = sem_index
                .check_member(&name, 0.84)
                .filter(|m| m.is_semantic_member);
            let is_member_risk = am.is_already_member || sem_hit.is_some();
            if tr_only && is_member_risk {
                continue;
            }
            let mut score = cls.score;
            if lang.eq_ignore_ascii_case("tr") {
                score += 40.0;
            }
            if is_member_risk {
                score -= 200.0;
            }
            let masked = MaskedInviteCode::new(&code).masked();
            let rationale = if am.is_already_member {
                format!("SHIELD_FLAG({}) {}", am.layer, cls.reason)
            } else if let Some(sm) = sem_hit {
                format!("SHIELD_FLAG(L4_vec_384:{:.2}) {}", sm.cosine, cls.reason)
            } else {
                cls.reason
            };
            items.push(CandidateItem {
                code,
                code_masked: masked,
                url,
                name,
                lang,
                region,
                source,
                topic,
                priority_score: (score * 10.0).round() / 10.0,
                tr_signal_ok: cls.ok,
                already_member_risk: is_member_risk,
                rationale,
            });
        }
        items.sort_by(|a, b| {
            b.priority_score
                .partial_cmp(&a.priority_score)
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        items.truncate(limit);
        Ok(items)
    }

    pub fn guard_snapshot(&self, include_next: bool) -> Result<GuardSnapshot> {
        let t0 = Instant::now();
        let conn = self.conn()?;
        let cfg = self.load_config();
        let now = self.istanbul_now();
        let now_s = now.format("%Y-%m-%dT%H:%M:%S%:z").to_string();

        let cap = cfg["pace"]["daily_cap"].as_i64().unwrap_or(100);
        let interval = cfg["pace"]["min_interval_seconds"].as_i64().unwrap_or(300);
        let max_codes = cfg["pace"]["max_codes_per_run"].as_u64().unwrap_or(6) as usize;
        let tr_only = cfg["queue_priority"]["tr_only_join"]
            .as_bool()
            .unwrap_or(true);

        let used = self
            .get_state(&conn, "auto_joins_today")
            .and_then(|v| v.as_i64())
            .unwrap_or(0);
        let paused = self
            .get_state(&conn, "paused")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        let paused_at = self
            .get_state(&conn, "paused_at")
            .and_then(|v| v.as_str().map(String::from));
        let stop_until = self
            .get_state(&conn, "stop_until")
            .and_then(|v| v.as_str().map(String::from));
        let last_at = self
            .get_state(&conn, "last_attempt_at")
            .and_then(|v| v.as_str().map(String::from));
        let last_code = self
            .get_state(&conn, "last_attempt_code")
            .and_then(|v| v.as_str().map(String::from));

        let stop_file = self.root.join("STOP-COORDINATOR.txt").exists();
        let stop_active = self
            .parse_iso(stop_until.as_deref())
            .is_some_and(|sd| sd > now);

        let mut next_elig = None;
        let mut wait = 0i64;
        if let Some(ld) = self.parse_iso(last_at.as_deref()) {
            let ne = ld + Duration::seconds(interval);
            next_elig = Some(ne.format("%Y-%m-%dT%H:%M:%S%:z").to_string());
            wait = (ne - now).num_seconds().max(0);
        }

        let (can, reason) = if paused {
            (false, "paused")
        } else if stop_active {
            (false, "stop_until")
        } else if used >= cap {
            (false, "cap_reached")
        } else if wait > 0 {
            (false, "wait")
        } else {
            (true, "ok")
        };

        let lock = self.read_lock_public(&conn, now);
        let cooldowns = self.active_cooldowns(&conn, now);
        let (counts, total_groups) = self.status_counts(&conn)?;
        let next_codes = if include_next {
            Some(if can {
                self.select_candidates(&conn, max_codes, tr_only)?
            } else {
                Vec::new()
            })
        } else {
            None
        };

        Ok(GuardSnapshot {
            engine: "rust-v3".to_string(),
            version: ENGINE_VERSION.to_string(),
            now: now_s,
            paused,
            paused_at,
            stop_until,
            stop_active,
            stop_coordinator_file: stop_file,
            cap,
            used,
            cap_remaining: (cap - used).max(0),
            last_attempt_at: last_at,
            last_attempt_code: last_code,
            interval_seconds: interval,
            next_eligible_at: next_elig,
            wait_seconds: wait,
            can_attempt: can,
            reason: reason.to_string(),
            cooldown_count: cooldowns.len(),
            lock,
            counts,
            total_groups,
            next_codes,
            elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        })
    }

    fn read_lock_public(&self, conn: &Connection, now: DateTime<FixedOffset>) -> LockPublic {
        let Some(Value::Object(m)) = self.get_state(conn, "run_lock") else {
            return LockPublic {
                active: false,
                token: None,
                acquired_at: None,
                expires_at: None,
                remaining_seconds: None,
                note: None,
            };
        };
        let exp_s = m.get("expires_at").and_then(|v| v.as_str());
        let Some(exp) = self.parse_iso(exp_s) else {
            return LockPublic {
                active: false,
                token: None,
                acquired_at: None,
                expires_at: None,
                remaining_seconds: None,
                note: None,
            };
        };
        if exp <= now {
            return LockPublic {
                active: false,
                token: None,
                acquired_at: None,
                expires_at: None,
                remaining_seconds: None,
                note: None,
            };
        }
        LockPublic {
            active: true,
            token: m.get("token").and_then(|v| v.as_str()).map(String::from),
            acquired_at: m
                .get("acquired_at")
                .and_then(|v| v.as_str())
                .map(String::from),
            expires_at: exp_s.map(String::from),
            remaining_seconds: Some((exp - now).num_seconds().max(0)),
            note: m.get("note").and_then(|v| v.as_str()).map(String::from),
        }
    }

    pub fn funnel_snapshot(&self) -> Result<FunnelSnapshot> {
        let t0 = Instant::now();
        let conn = self.conn()?;
        let now = self.istanbul_now();
        let (counts, total_groups) = self.status_counts(&conn)?;
        let all_pending = self.select_candidates(&conn, 500, false)?;
        let tr_cands: Vec<CandidateItem> = all_pending
            .iter()
            .filter(|c| c.tr_signal_ok && !c.already_member_risk)
            .cloned()
            .collect();
        let eligible_tr = tr_cands.len();
        let eligible_non_tr = all_pending.len().saturating_sub(eligible_tr);

        let used_today = self
            .get_state(&conn, "auto_joins_today")
            .and_then(|v| v.as_i64())
            .unwrap_or(0);

        let cutoff_24h = (now - Duration::hours(24))
            .format("%Y-%m-%dT%H:%M:%S%:z")
            .to_string();
        let (attempts_24h, joined_24h, already_member_24h): (i64, i64, i64) = conn.query_row(
            "SELECT COUNT(*),
                    SUM(CASE WHEN outcome IN ('joined','requested') THEN 1 ELSE 0 END),
                    SUM(CASE WHEN outcome = 'already_member' THEN 1 ELSE 0 END)
             FROM attempts WHERE ts >= ?1",
            [&cutoff_24h],
            |r| {
                Ok((
                    r.get::<_, i64>(0)?,
                    r.get::<_, Option<i64>>(1)?.unwrap_or(0),
                    r.get::<_, Option<i64>>(2)?.unwrap_or(0),
                ))
            },
        )?;
        let leak_pct = if attempts_24h > 0 {
            ((already_member_24h as f64 / attempts_24h as f64) * 1000.0).round() / 10.0
        } else {
            0.0
        };

        let mut by_lang = BTreeMap::new();
        {
            let mut stmt = conn.prepare(
                "SELECT COALESCE(NULLIF(lang,''),'unknown'), COUNT(*) FROM groups GROUP BY 1",
            )?;
            for row in stmt
                .query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))?
                .flatten()
            {
                by_lang.insert(row.0, row.1);
            }
        }

        let mut top_sources = Vec::new();
        {
            let mut stmt = conn.prepare(
                "SELECT COALESCE(NULLIF(source,''),'unknown'), COUNT(*) c
                 FROM groups WHERE status IN ('joined','requested','joined_community')
                 GROUP BY 1 ORDER BY c DESC LIMIT 10",
            )?;
            for row in stmt
                .query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))?
                .flatten()
            {
                top_sources.push(row);
            }
        }

        Ok(FunnelSnapshot {
            ok: true,
            engine: "rust-v3".to_string(),
            now: now.format("%Y-%m-%dT%H:%M:%S%:z").to_string(),
            total_groups,
            pending_check_total: counts.pending_check,
            eligible_tr,
            eligible_non_tr,
            unchecked_total: counts.unchecked,
            joined_total: counts.joined_chat,
            requested_total: counts.requested,
            already_member_total: counts.already_member,
            expired_total: counts.expired,
            joins_today: used_today,
            attempts_24h,
            joined_24h,
            already_member_24h,
            already_member_leak_pct_24h: leak_pct,
            top_tr_candidates: tr_cands.into_iter().take(10).collect(),
            by_lang,
            top_sources_joined: top_sources,
            elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        })
    }

    pub fn check_codes(&self, raw_inputs: &[String]) -> Result<CodeCheckResult> {
        let t0 = Instant::now();
        let conn = self.conn()?;
        let mut cleaned = Vec::new();
        let mut seen = HashSet::new();
        let mut invalid = Vec::new();

        for raw in raw_inputs {
            for tok in raw.split(|c: char| c.is_whitespace() || c == ',' || c == ';') {
                let mut t = tok.trim();
                if t.is_empty() {
                    continue;
                }
                if let Some(pos) = t.find("chat.whatsapp.com/") {
                    t = &t[pos + "chat.whatsapp.com/".len()..];
                    if let Some(rest) = t.strip_prefix("invite/") {
                        t = rest;
                    }
                    t = t.split(|c: char| !c.is_ascii_alphanumeric()).next().unwrap_or("");
                }
                let mc = MaskedInviteCode::new(t);
                if !mc.is_valid() {
                    invalid.push(t.chars().take(40).collect());
                    continue;
                }
                if seen.insert(t.to_string()) {
                    cleaned.push(t.to_string());
                }
            }
        }

        let mut known_set = HashSet::new();
        for chunk in cleaned.chunks(400) {
            let placeholders = vec!["?"; chunk.len()].join(",");
            let sql = format!("SELECT code FROM groups WHERE code IN ({placeholders})");
            let mut stmt = conn.prepare(&sql)?;
            let params: Vec<&dyn rusqlite::ToSql> =
                chunk.iter().map(|s| s as &dyn rusqlite::ToSql).collect();
            for code in stmt
                .query_map(params.as_slice(), |r| r.get::<_, String>(0))?
                .flatten()
            {
                known_set.insert(code);
            }
        }

        let mut new_codes = Vec::new();
        let mut known_codes = Vec::new();
        for c in &cleaned {
            if known_set.contains(c) {
                known_codes.push(c.clone());
            } else {
                new_codes.push(c.clone());
            }
        }
        let total = cleaned.len();
        let dupe_rate = if total > 0 {
            ((known_codes.len() as f64 / total as f64) * 1000.0).round() / 10.0
        } else {
            0.0
        };

        Ok(CodeCheckResult {
            ok: true,
            engine: "rust-v3".to_string(),
            total,
            known_count: known_codes.len(),
            new_count: new_codes.len(),
            dupe_rate,
            new_codes,
            known_codes,
            invalid,
            elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        })
    }

    /// Embedded BI Analytics Report (source ROI, 7-day trend, aging, topic/lang breakdown).
    pub fn analytics_bi(&self) -> Result<BiAnalyticsReport> {
        let t0 = Instant::now();
        let conn = self.conn()?;
        let now = self.istanbul_now();

        let mut status_breakdown = BTreeMap::new();
        let mut total_groups = 0i64;
        {
            let mut stmt = conn.prepare("SELECT status, COUNT(*) FROM groups GROUP BY status")?;
            for row in stmt
                .query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))?
                .flatten()
            {
                total_groups += row.1;
                status_breakdown.insert(row.0, row.1);
            }
        }

        let mut lang_breakdown = BTreeMap::new();
        {
            let mut stmt = conn.prepare(
                "SELECT COALESCE(NULLIF(lang,''),'unknown'), COUNT(*) FROM groups GROUP BY 1",
            )?;
            for row in stmt
                .query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))?
                .flatten()
            {
                lang_breakdown.insert(row.0, row.1);
            }
        }

        let mut topic_breakdown = BTreeMap::new();
        {
            let mut stmt = conn.prepare(
                "SELECT COALESCE(NULLIF(topic,''),'hac-umre'), COUNT(*) FROM groups GROUP BY 1",
            )?;
            for row in stmt
                .query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))?
                .flatten()
            {
                topic_breakdown.insert(row.0, row.1);
            }
        }

        let mut source_roi = Vec::new();
        {
            let mut stmt = conn.prepare(
                "SELECT COALESCE(NULLIF(source,''),'unknown'),
                        COUNT(*) tot,
                        SUM(CASE WHEN status IN ('joined','joined_community') THEN 1 ELSE 0 END),
                        SUM(CASE WHEN status='requested' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN status='already_member' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN status='expired' THEN 1 ELSE 0 END)
                 FROM groups GROUP BY 1 ORDER BY tot DESC LIMIT 20",
            )?;
            for row in stmt
                .query_map([], |r| {
                    let tot: i64 = r.get(1)?;
                    let joined: i64 = r.get(2)?;
                    let req: i64 = r.get(3)?;
                    let yield_pct = if tot > 0 {
                        (((joined + req) as f64 / tot as f64) * 1000.0).round() / 10.0
                    } else {
                        0.0
                    };
                    Ok(SourceRoiRow {
                        source: r.get(0)?,
                        total: tot,
                        joined,
                        requested: req,
                        already_member: r.get(4)?,
                        expired: r.get(5)?,
                        yield_pct,
                    })
                })?
                .flatten()
            {
                source_roi.push(row);
            }
        }

        let mut daily_attempts_7d = Vec::new();
        {
            let mut stmt = conn.prepare(
                "SELECT substr(ts, 1, 10) d,
                        COUNT(*),
                        SUM(CASE WHEN outcome='joined' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN outcome='requested' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN outcome='already_member' THEN 1 ELSE 0 END)
                 FROM attempts GROUP BY d ORDER BY d DESC LIMIT 7",
            )?;
            for row in stmt
                .query_map([], |r| {
                    Ok(DailyAttemptRow {
                        day: r.get(0)?,
                        attempts: r.get(1)?,
                        joined: r.get(2)?,
                        requested: r.get(3)?,
                        already_member: r.get(4)?,
                    })
                })?
                .flatten()
            {
                daily_attempts_7d.push(row);
            }
        }

        let aging_cutoff = (now - Duration::days(7))
            .format("%Y-%m-%dT%H:%M:%S%:z")
            .to_string();
        let aging_pending_over_7d: i64 = conn.query_row(
            "SELECT COUNT(*) FROM groups WHERE status='pending_check' AND COALESCE(found_at, created_at) < ?1",
            [&aging_cutoff],
            |r| r.get(0),
        )?;

        let alarms_path = self.root.join("logs").join("alarms-active.json");
        let active_alarms = fs::read_to_string(&alarms_path)
            .ok()
            .and_then(|s| serde_json::from_str::<Vec<Value>>(&s).ok())
            .map(|v| v.len())
            .unwrap_or(0);

        Ok(BiAnalyticsReport {
            ok: true,
            engine: "rust-v3".to_string(),
            now: now.format("%Y-%m-%dT%H:%M:%S%:z").to_string(),
            total_groups,
            status_breakdown,
            lang_breakdown,
            topic_breakdown,
            source_roi,
            daily_attempts_7d,
            aging_pending_over_7d,
            active_alarms,
            elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        })
    }
}
