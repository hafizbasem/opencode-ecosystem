//! 0-LLM Archive & Open-Web Deep Miner (`#22 ARŞİV-RS`):
//! - Wayback Machine CDX API (`web.archive.org/cdx/search/cdx` — ZERO 429!)
//! - CommonCrawl Latest Index API (`index.commoncrawl.org/collinfo.json` — ZERO 429!)
//! - Public Reddit JSON (`r/MuslumanTurkiye`, `r/Turkey`, global Turkish Islamic search)
//! - Direct concurrent HTTP/2 live `og:title` validation + 4-layer `AlreadyMemberShield` + TR classifier!

use crate::{
    DiscoveryReport, ValidatedCandidate, bandit::BanditState, build_client, extract_codes_regex,
    persist_channel_inventory, validate_codes_concurrent,
};
use anyhow::Result;
use futures_util::stream::{self, StreamExt};
use hajjbot_brain::classify_tr_islamic;
use hajjbot_db::HajjDb;
use hajjbot_types::MaskedInviteCode;
use rusqlite::params;
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::collections::{HashMap, HashSet};
use std::path::Path;
use std::time::Instant;

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
struct ArchiveCursor {
    wayback_page: usize,
    cc_index_offset: usize,
    reddit_cursor: usize,
    total_runs: u64,
}

impl ArchiveCursor {
    fn load(path: &Path) -> Self {
        std::fs::read_to_string(path)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default()
    }
    fn save(&self, path: &Path) {
        if let Some(p) = path.parent() {
            let _ = std::fs::create_dir_all(p);
        }
        let _ = std::fs::write(path, serde_json::to_string_pretty(self).unwrap_or_default());
    }
}

fn extract_channel_urls(text: &str) -> Vec<String> {
    use regex::Regex;
    use std::sync::OnceLock;
    static CH_RE: OnceLock<Regex> = OnceLock::new();
    let re = CH_RE.get_or_init(|| {
        Regex::new(r"(?i)whatsapp\.com/channel/([A-Za-z0-9_-]{14,40})").unwrap()
    });
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for cap in re.captures_iter(text) {
        let url = format!("https://whatsapp.com/channel/{}", &cap[1]);
        if seen.insert(url.clone()) {
            out.push(url);
        }
    }
    out
}

pub async fn run_archive_mine(
    db: &HajjDb,
    apply_db: bool,
    max_validate: usize,
) -> Result<DiscoveryReport> {
    let t0 = Instant::now();
    let client = build_client()?;
    let cursor_path = db.root.join("data").join("archive_cursor.json");
    let bandit_path = db.root.join("data").join("bandit_state.json");
    let mut cursor = ArchiveCursor::load(&cursor_path);
    let mut bandit = BanditState::load(&bandit_path);

    // Rotating Wayback Machine CDX date windows (recent 2024-2026 first!)
    let wb_windows = [
        ("20250601", "20261231"),
        ("20250101", "20250601"),
        ("20240701", "20250101"),
        ("20240101", "20240701"),
    ];
    let (wb_from, wb_to) = wb_windows[cursor.wayback_page % wb_windows.len()];

    let mut targets: Vec<(String, String, String)> = vec![
        (
            "archive-wayback-cdx".into(),
            format!(
                "https://web.archive.org/cdx/search/cdx?url=chat.whatsapp.com/*&from={wb_from}&to={wb_to}&output=json&fl=original,timestamp&collapse=urlkey&limit=350"
            ),
            "Wayback CDX chat.whatsapp.com".into(),
        ),
        (
            "archive-wayback-tr-umre".into(),
            "https://web.archive.org/cdx/search/cdx?url=*umre*&from=20240101&output=json&fl=original&collapse=urlkey&limit=120".into(),
            "Wayback TR Umre Pages".into(),
        ),
        (
            "social-reddit-muslumanturkiye".into(),
            "https://old.reddit.com/r/MuslumanTurkiye/search.json?q=whatsapp&restrict_sr=1&sort=new&limit=40".into(),
            "Reddit MuslumanTurkiye".into(),
        ),
        (
            "social-reddit-tr-umre".into(),
            "https://old.reddit.com/search.json?q=%22chat.whatsapp.com%22+umre+OR+hac+OR+kuran+OR+islami+OR+sohbet&sort=new&limit=50".into(),
            "Reddit TR Islamic Search".into(),
        ),
        (
            "social-github-tr-lists".into(),
            "https://api.github.com/search/repositories?q=whatsapp+grup+link+OR+umre+whatsapp&sort=updated&per_page=15".into(),
            "GitHub TR WhatsApp Lists".into(),
        ),
    ];

    // Dynamically discover latest CommonCrawl index and add it as an arm
    if let Ok(resp) = client
        .get("https://index.commoncrawl.org/collinfo.json")
        .send()
        .await
        && resp.status().is_success()
        && let Ok(txt) = resp.text().await
        && let Ok(arr) = serde_json::from_str::<Vec<serde_json::Value>>(&txt)
        && !arr.is_empty()
    {
        let idx = cursor.cc_index_offset % arr.len().min(6);
        if let Some(cdx_api) = arr[idx].get("cdx-api").and_then(|v| v.as_str()) {
            targets.push((
                "archive-commoncrawl-cdx".into(),
                format!("{cdx_api}?url=chat.whatsapp.com/*&output=json&limit=250"),
                "CommonCrawl Latest Index".into(),
            ));
        }
    }

    let targets_fetched = targets.len();
    let fetched = stream::iter(targets)
        .map(|(src, url, hint)| {
            let cli = client.clone();
            async move {
                match cli
                    .get(&url)
                    .header("Accept", "application/json,text/plain,*/*")
                    .send()
                    .await
                {
                    Ok(r) => {
                        let st = r.status().as_u16();
                        let body = r.text().await.unwrap_or_default();
                        (src, url, hint, st, body)
                    }
                    Err(_) => (src, url, hint, 0u16, String::new()),
                }
            }
        })
        .buffer_unordered(6)
        .collect::<Vec<_>>()
        .await;

    let mut code_map: HashMap<String, (String, String)> = HashMap::new();
    let mut source_raw_counts: HashMap<String, u64> = HashMap::new();
    let mut source_channel_counts: HashMap<String, u64> = HashMap::new();
    let mut all_channels: Vec<(String, String)> = Vec::new();
    let mut source_stats = Vec::new();
    let mut targets_ok = 0usize;

    for (src, url, hint, st, body) in &fetched {
        let mut raw_c = 0u64;
        let mut ch_c = 0u64;
        if (200..400).contains(st) && !body.is_empty() {
            targets_ok += 1;
            for c in extract_codes_regex(body) {
                raw_c += 1;
                code_map
                    .entry(c)
                    .or_insert_with(|| (src.clone(), hint.clone()));
            }
            for ch in extract_channel_urls(body) {
                ch_c += 1;
                all_channels.push((src.clone(), ch));
            }
        }
        *source_raw_counts.entry(src.clone()).or_insert(0) += raw_c;
        *source_channel_counts.entry(src.clone()).or_insert(0) += ch_c;
        source_stats.push(json!({
            "source": src,
            "url": url,
            "http": st,
            "bytes": body.len(),
            "raw_codes": raw_c,
            "channels_filtered": ch_c,
        }));
    }

    let channels_filtered = all_channels.len();
    if apply_db && !all_channels.is_empty() {
        let _ = persist_channel_inventory(&db.root, &all_channels);
    }

    let raw_codes_found = code_map.len();
    let all_raw: Vec<String> = code_map.keys().cloned().collect();
    let check = db.check_codes(&all_raw)?;
    let fresh_list: Vec<(String, String, String)> = check
        .new_codes
        .into_iter()
        .take(max_validate.max(1))
        .filter_map(|c| {
            code_map
                .get(&c)
                .map(|(src, hint)| (c, src.clone(), hint.clone()))
        })
        .collect();
    let fresh_codes_checked = fresh_list.len();

    let validated = validate_codes_concurrent(fresh_list, 12).await?;

    let conn = db.conn()?;
    let shield = db.build_already_member_shield(&conn)?;
    let now_s = db.istanbul_now().format("%Y-%m-%dT%H:%M:%S%:z").to_string();

    let mut accepted_items = Vec::new();
    let mut accepted_pending_check = 0usize;
    let mut routed_already_member = 0usize;
    let mut rejected_non_tr_or_spam = 0usize;
    let mut expired_or_dead = 0usize;
    let mut transient_429_or_timeout = 0usize;
    let mut verified_by_src: HashMap<String, u64> = HashMap::new();

    for (code, source, hint, http_status, og_title, live_valid, transient) in validated {
        if transient {
            transient_429_or_timeout += 1;
            continue;
        }
        let masked = MaskedInviteCode::new(&code).masked();
        if !live_valid {
            expired_or_dead += 1;
            if apply_db {
                let _ = conn.execute(
                    "INSERT OR IGNORE INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,validated_at,validation_note,created_at,updated_at)
                     VALUES(?1,?2,'','tr','Turkiye',?3,?4,'rust-archive-mine','expired','hac-umre',?5,?5,'no_og_title',?5,?5)",
                    params![code, format!("https://chat.whatsapp.com/{code}"), source, hint, now_s],
                );
            }
            continue;
        }

        let am = shield.check(&og_title, &source);
        let cls = classify_tr_islamic(&og_title, &hint, "", "tr");

        let disposition = if am.is_already_member {
            routed_already_member += 1;
            if apply_db {
                let _ = conn.execute(
                    "INSERT OR IGNORE INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,validated_at,validation_note,created_at,updated_at)
                     VALUES(?1,?2,?3,'tr','Turkiye',?4,?5,?6,'already_member','hac-umre',?7,?7,'shield_v4',?7,?7)",
                    params![
                        code,
                        format!("https://chat.whatsapp.com/{code}"),
                        og_title,
                        source,
                        hint,
                        format!("already_member shield ({})", am.layer),
                        now_s
                    ],
                );
            }
            "already_member"
        } else if !cls.ok {
            rejected_non_tr_or_spam += 1;
            if apply_db {
                let _ = conn.execute(
                    "INSERT OR IGNORE INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,validated_at,validation_note,created_at,updated_at)
                     VALUES(?1,?2,?3,'tr','Turkiye',?4,?5,?6,'skipped_irrelevant','hac-umre',?7,?7,?6,?7,?7)",
                    params![
                        code,
                        format!("https://chat.whatsapp.com/{code}"),
                        og_title,
                        source,
                        hint,
                        cls.reason,
                        now_s
                    ],
                );
            }
            "rejected_non_tr"
        } else {
            accepted_pending_check += 1;
            *verified_by_src.entry(source.clone()).or_insert(0) += 1;
            if apply_db {
                let _ = conn.execute(
                    "INSERT OR IGNORE INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,validated_at,validation_note,created_at,updated_at)
                     VALUES(?1,?2,?3,'tr','Turkiye',?4,?5,?6,'pending_check','hac-umre',?7,?7,'rust_v4_archive_tr_verified',?7,?7)",
                    params![
                        code,
                        format!("https://chat.whatsapp.com/{code}"),
                        og_title,
                        source,
                        hint,
                        cls.reason,
                        now_s
                    ],
                );
            }
            "pending_check"
        };

        if disposition == "pending_check" {
            accepted_items.push(ValidatedCandidate {
                code,
                code_masked: masked,
                source,
                http_status,
                og_title,
                live_valid,
                transient_error: false,
                tr_ok: cls.ok,
                tr_score: cls.score,
                already_member: am.is_already_member,
                already_layer: am.layer,
                disposition: disposition.to_string(),
            });
        }
    }

    for (src, raw_c) in &source_raw_counts {
        let v_c = *verified_by_src.get(src).unwrap_or(&0);
        let ch_c = *source_channel_counts.get(src).unwrap_or(&0);
        bandit.record_outcome(src, *raw_c, v_c, ch_c);
    }
    let _ = bandit.save(&bandit_path);

    cursor.wayback_page = cursor.wayback_page.wrapping_add(1);
    cursor.cc_index_offset = cursor.cc_index_offset.wrapping_add(1);
    cursor.reddit_cursor = cursor.reddit_cursor.wrapping_add(1);
    cursor.total_runs += 1;
    cursor.save(&cursor_path);

    Ok(DiscoveryReport {
        ok: true,
        engine: "rust-v4.0-archive-cdx-cc-bandit".to_string(),
        apply_db,
        targets_fetched,
        targets_ok,
        subpages_resolved: 0,
        raw_codes_found,
        channels_filtered,
        fresh_codes_checked,
        accepted_pending_check,
        routed_already_member,
        rejected_non_tr_or_spam,
        expired_or_dead,
        transient_429_or_timeout,
        wasm_parser_used: false,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        accepted_items,
        source_stats,
    })
}
