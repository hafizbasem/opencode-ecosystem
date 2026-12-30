//! HajjBot APEX-FLEET v3.0 — Wave 2 Async Stealth Discovery & Concurrent Validator (v3.1).
//!
//! - Zero LLM tokens! Replaces HTTP-429-blocked `websearch` with direct async HTTP/2 + rustls
//!   fetching across live Turkish Islamic/Umre/Hac directories:
//!     * `whatsappgruplari.com` (resolves `/git/<slug>` -> `/git/<slug>/out` HTTP 302 Location!)
//!     * `kanallarim.com/whatsapp/gruplar/din-ve-maneviyat/` (+ tag/subpages -> direct `chat.whatsapp.com/`)
//!     * `grupbul.com` & `sefernur.com` & public Telegram `t.me/s/` Turkish Islamic/Umre channels
//! - Pipes untrusted external HTML through sandboxed Wasmtime `tr_directory_parser.wasm` (with pure-Rust union).
//! - Concurrently validates fresh codes against `chat.whatsapp.com/<code_22>` (`og:title` extraction,
//!   429 backoff without permanent freeze!).
//! - Passes every validated candidate through the 3-layer `AlreadyMemberShield` (`kullanici-gruplari.csv` + DB)
//!   and `classify_tr_islamic()` triple-signal filter before persisting to SQLite.

pub mod archive;
pub mod bandit;

use anyhow::Result;
use bandit::BanditState;
use futures_util::stream::{self, StreamExt};
use hajjbot_brain::classify_tr_islamic;
use hajjbot_db::HajjDb;
use hajjbot_types::MaskedInviteCode;
use hajjbot_wasm::WasmSkillHost;
use regex::Regex;
use reqwest::Client;
use rusqlite::params;
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::collections::{HashMap, HashSet};
use std::io::Write;
use std::path::Path;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DirectoryTarget {
    pub source: String,
    pub url: String,
    pub hint: String,
}

pub fn default_tr_targets() -> Vec<DirectoryTarget> {
    let mut targets = vec![
        DirectoryTarget { source: "dir-whatsappgruplari-din".into(), url: "https://whatsappgruplari.com/kategori/din/".into(), hint: "Turkiye Din ve Islami WhatsApp Gruplari".into() },
        DirectoryTarget { source: "dir-whatsappgruplari-din-p2".into(), url: "https://whatsappgruplari.com/kategori/din/?sayfa=2".into(), hint: "Turkiye Din ve Islami Gruplari S2".into() },
        DirectoryTarget { source: "dir-whatsappgruplari-egitim".into(), url: "https://whatsappgruplari.com/kategori/egitim/".into(), hint: "Turkiye Egitim Kuran Arapca".into() },
        DirectoryTarget { source: "dir-whatsappgruplari-sohbet".into(), url: "https://whatsappgruplari.com/kategori/sohbet/".into(), hint: "Turkiye Sohbet Gruplari".into() },
        DirectoryTarget { source: "dir-kanallarim-din".into(), url: "https://kanallarim.com/whatsapp/gruplar/din-ve-maneviyat/".into(), hint: "Turkiye Din ve Maneviyat".into() },
        DirectoryTarget { source: "dir-kanallarim-din-p2".into(), url: "https://kanallarim.com/whatsapp/gruplar/din-ve-maneviyat/sayfa/2/".into(), hint: "Turkiye Din ve Maneviyat S2".into() },
        DirectoryTarget { source: "dir-kanallarim-kuran".into(), url: "https://kanallarim.com/whatsapp/etiket/kuran-i-kerim/".into(), hint: "Turkiye Kuran-i Kerim".into() },
        DirectoryTarget { source: "dir-kanallarim-tecvid".into(), url: "https://kanallarim.com/whatsapp/etiket/tecvid/".into(), hint: "Turkiye Tecvid ve Hafizlik".into() },
        DirectoryTarget { source: "dir-kanallarim-arapca".into(), url: "https://kanallarim.com/whatsapp/etiket/arapca-ogren/".into(), hint: "Turkiye Arapca ve Kuran".into() },
        DirectoryTarget { source: "dir-kanallarim-islami".into(), url: "https://kanallarim.com/whatsapp/etiket/islami/".into(), hint: "Turkiye Islami Gruplar".into() },
        DirectoryTarget { source: "dir-kanallarim-hadis".into(), url: "https://kanallarim.com/whatsapp/etiket/hadis/".into(), hint: "Turkiye Hadis Gruplari".into() },
        DirectoryTarget { source: "dir-kanallarim-dua".into(), url: "https://kanallarim.com/whatsapp/etiket/dua/".into(), hint: "Turkiye Dua Hatim Gruplari".into() },
        DirectoryTarget { source: "dir-kanallarim-sohbet".into(), url: "https://kanallarim.com/whatsapp/gruplar/sohbet/".into(), hint: "Turkiye Sohbet Gruplari".into() },
        DirectoryTarget { source: "dir-grupbul-din".into(), url: "https://grupbul.com/whatsapp-gruplari/din/".into(), hint: "Grupbul Din".into() },
        DirectoryTarget { source: "dir-sefernur".into(), url: "https://www.sefernur.com/".into(), hint: "Sefernur Umre Hac".into() },
    ];
    // 22 Public Turkish Islamic / Umre / Hac / Kur'an / Hadis / Sohbet Telegram t.me/s/ channels
    let tg_channels = [
        "umre_hac_bilgi", "islamigruplar", "umre_rehberi", "hac_umre_turkiye",
        "kuran_hatim_grubu", "hadis_ve_sunnet", "islami_sohbetler", "gunluk_ayet_hadis",
        "diyanet_umre", "mekke_medine_aski", "hafizlik_tecvid", "mukabele_hatim",
        "islami_paylasimlar_tr", "tasavvuf_sohbetleri", "ehli_sunnet_bilgi",
        "salavat_hatim", "arapca_dersleri_tr", "kuran_okuma_grubu",
        "whatsappgruplaritr", "whatsappgruplinkleri", "whatsapp_gruplari_tr", "dinisohbetler",
    ];
    for ch in tg_channels {
        targets.push(DirectoryTarget {
            source: format!("tg-tme-{ch}"),
            url: format!("https://t.me/s/{ch}"),
            hint: format!("Telegram TR {ch}"),
        });
    }
    targets
}

pub fn persist_channel_inventory(root: &Path, channels: &[(String, String)]) -> Result<()> {
    let p = root.join("data").join("wa_channels_inventory.jsonl");
    if let Some(par) = p.parent() {
        std::fs::create_dir_all(par)?;
    }
    let mut existing = HashSet::new();
    if let Ok(raw) = std::fs::read_to_string(&p) {
        for line in raw.lines() {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(line)
                && let Some(u) = v.get("url").and_then(|x| x.as_str())
            {
                existing.insert(u.to_string());
            }
        }
    }
    let mut f = std::fs::OpenOptions::new().create(true).append(true).open(&p)?;
    let ts = chrono::Utc::now().to_rfc3339();
    for (src, url) in channels {
        if existing.insert(url.clone()) {
            let line = serde_json::to_string(&json!({ "ts": ts, "source": src, "url": url }))?;
            writeln!(f, "{line}")?;
        }
    }
    Ok(())
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ValidatedCandidate {
    pub code: String,
    pub code_masked: String,
    pub source: String,
    pub http_status: u16,
    pub og_title: String,
    pub live_valid: bool,
    pub transient_error: bool,
    pub tr_ok: bool,
    pub tr_score: f64,
    pub already_member: bool,
    pub already_layer: String,
    pub disposition: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DiscoveryReport {
    pub ok: bool,
    pub engine: String,
    pub apply_db: bool,
    pub targets_fetched: usize,
    pub targets_ok: usize,
    pub subpages_resolved: usize,
    pub raw_codes_found: usize,
    pub channels_filtered: usize,
    pub fresh_codes_checked: usize,
    pub accepted_pending_check: usize,
    pub routed_already_member: usize,
    pub rejected_non_tr_or_spam: usize,
    pub expired_or_dead: usize,
    pub transient_429_or_timeout: usize,
    pub wasm_parser_used: bool,
    pub elapsed_ms: f64,
    pub accepted_items: Vec<ValidatedCandidate>,
    pub source_stats: Vec<serde_json::Value>,
}

const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";

pub fn build_client() -> Result<Client> {
    Ok(Client::builder()
        .timeout(Duration::from_secs(10))
        .connect_timeout(Duration::from_secs(5))
        .redirect(reqwest::redirect::Policy::limited(5))
        .user_agent(UA)
        .build()?)
}

fn build_no_redirect_client() -> Result<Client> {
    Ok(Client::builder()
        .timeout(Duration::from_secs(8))
        .connect_timeout(Duration::from_secs(4))
        .redirect(reqwest::redirect::Policy::none())
        .user_agent(UA)
        .build()?)
}

pub fn extract_codes_regex(text: &str) -> Vec<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        Regex::new(r"(?i)chat\.whatsapp\.com\\?/(?:invite\\?/)?([A-Za-z0-9]{14,24})").unwrap()
    });
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for cap in re.captures_iter(text) {
        let code = cap[1].to_string();
        if MaskedInviteCode::new(&code).is_valid() && seen.insert(code.clone()) {
            out.push(code);
        }
    }
    out
}

/// Extract relative & absolute redirect/detail URLs from directory HTML:
/// - `whatsappgruplari.com`: `/git/<slug>` -> `https://whatsappgruplari.com/git/<slug>/out` (direct 302!)
/// - `kanallarim.com`: `/whatsapp/grup/<slug>/` -> `https://kanallarim.com/whatsapp/grup/<slug>/`
fn extract_directory_subtargets(base_url: &str, html: &str) -> (Vec<String>, Vec<String>) {
    static HREF_RE: OnceLock<Regex> = OnceLock::new();
    let re = HREF_RE.get_or_init(|| Regex::new(r#"(?i)href=["']([^"'#]+)["']"#).unwrap());
    let origin = if let Some(idx) = base_url.find("://") {
        let rest = &base_url[idx + 3..];
        let host_end = rest.find('/').unwrap_or(rest.len());
        &base_url[..idx + 3 + host_end]
    } else {
        ""
    };

    let mut redirect_outs: Vec<String> = Vec::new();
    let mut detail_pages: Vec<String> = Vec::new();
    let mut seen_r = HashSet::new();
    let mut seen_d = HashSet::new();

    for cap in re.captures_iter(html) {
        let raw = cap[1].trim();
        let abs = if raw.starts_with("http://") || raw.starts_with("https://") {
            raw.to_string()
        } else if raw.starts_with('/') && !origin.is_empty() {
            format!("{origin}{raw}")
        } else {
            continue;
        };

        if abs.contains("whatsappgruplari.com/git/") {
            let trimmed = abs.trim_end_matches('/');
            let out_url = if trimmed.ends_with("/out") {
                trimmed.to_string()
            } else {
                format!("{trimmed}/out")
            };
            if seen_r.insert(out_url.clone()) {
                redirect_outs.push(out_url);
            }
        } else if abs.contains("kanallarim.com/whatsapp/grup/")
            && seen_d.insert(abs.clone())
        {
            detail_pages.push(abs);
        }
    }
    (redirect_outs, detail_pages)
}

pub fn decode_html_entities(input: &str) -> String {
    static HEX_RE: OnceLock<Regex> = OnceLock::new();
    static DEC_RE: OnceLock<Regex> = OnceLock::new();
    let hex_re = HEX_RE.get_or_init(|| Regex::new(r"(?i)&#x([0-9a-f]{1,6});").unwrap());
    let dec_re = DEC_RE.get_or_init(|| Regex::new(r"&#([0-9]{1,7});").unwrap());
    let s1 = hex_re.replace_all(input, |caps: &regex::Captures| {
        u32::from_str_radix(&caps[1], 16)
            .ok()
            .and_then(char::from_u32)
            .map(|c| c.to_string())
            .unwrap_or_else(|| caps[0].to_string())
    });
    let s2 = dec_re.replace_all(&s1, |caps: &regex::Captures| {
        caps[1]
            .parse::<u32>()
            .ok()
            .and_then(char::from_u32)
            .map(|c| c.to_string())
            .unwrap_or_else(|| caps[0].to_string())
    });
    s2.replace("&amp;", "&")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .replace("&apos;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
}

pub fn extract_og_title(html: &str) -> String {
    static OG1: OnceLock<Regex> = OnceLock::new();
    static OG2: OnceLock<Regex> = OnceLock::new();
    let r1 = OG1.get_or_init(|| {
        Regex::new(r#"(?i)<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']+)["']"#)
            .unwrap()
    });
    let r2 = OG2.get_or_init(|| {
        Regex::new(r#"(?i)<meta[^>]+content=["']([^"']+)["'][^>]+property=["']og:title["']"#)
            .unwrap()
    });
    let raw = r1
        .captures(html)
        .or_else(|| r2.captures(html))
        .map(|c| c[1].trim().to_string())
        .unwrap_or_default();
    decode_html_entities(&raw)
}

/// Validate a batch of WhatsApp invite codes concurrently via HTTP/2 + `og:title`.
pub async fn validate_codes_concurrent(
    codes: Vec<(String, String, String)>,
    concurrency: usize,
) -> Result<Vec<(String, String, String, u16, String, bool, bool)>> {
    let client = build_client()?;
    let results = stream::iter(codes)
        .map(|(code, source, hint)| {
            let cli = client.clone();
            async move {
                let url = format!("https://chat.whatsapp.com/{code}");
                match cli.get(&url).send().await {
                    Ok(resp) => {
                        let status = resp.status().as_u16();
                        if status == 429 || status >= 500 {
                            return (code, source, hint, status, String::new(), false, true);
                        }
                        let body = resp.text().await.unwrap_or_default();
                        let title = extract_og_title(&body);
                        let lower = title.to_lowercase();
                        let live_valid = (200..400).contains(&status)
                            && !title.is_empty()
                            && !lower.starts_with("whatsapp")
                            && !lower.contains("invite to whatsapp");
                        (code, source, hint, status, title, live_valid, false)
                    }
                    Err(_) => (code, source, hint, 0, String::new(), false, true),
                }
            }
        })
        .buffer_unordered(concurrency.clamp(2, 16))
        .collect::<Vec<_>>()
        .await;
    Ok(results)
}

/// Run the full 0-LLM Rust async Turkish directory discovery + 302 resolver + WASM parse + concurrent validate + 3-layer shield!
pub async fn run_tr_discovery(
    db: &HajjDb,
    apply_db: bool,
    max_validate: usize,
) -> Result<DiscoveryReport> {
    let t0 = Instant::now();
    let client = build_client()?;
    let no_redir = build_no_redirect_client()?;
    let wasm_host = WasmSkillHost::new(db.root.join("skills").join("wasm")).ok();
    let has_wasm_parser = wasm_host
        .as_ref()
        .is_some_and(|w| w.list().iter().any(|s| s.name == "tr_directory_parser"));

    let targets = default_tr_targets();
    let mut fetched_pages: Vec<(String, String, String, u16, String)> = Vec::new();
    let mut code_map: HashMap<String, (String, String)> = HashMap::new();

    // Stage 1: Fetch root directory pages concurrently
    let stage1 = stream::iter(targets.clone())
        .map(|t| {
            let cli = client.clone();
            async move {
                match cli.get(&t.url).send().await {
                    Ok(r) => {
                        let st = r.status().as_u16();
                        let body = r.text().await.unwrap_or_default();
                        (t.source, t.url, t.hint, st, body)
                    }
                    Err(_) => (t.source, t.url, t.hint, 0u16, String::new()),
                }
            }
        })
        .buffer_unordered(6)
        .collect::<Vec<_>>()
        .await;

    let mut redir_queue: Vec<(String, String, String)> = Vec::new();
    let mut detail_queue: Vec<(String, String, String)> = Vec::new();
    let mut seen_sub = HashSet::new();
    let mut source_stats = Vec::new();
    let mut targets_ok = 0usize;

    for (src, url, hint, st, body) in stage1 {
        let mut r_cnt = 0usize;
        let mut d_cnt = 0usize;
        if (200..400).contains(&st) && !body.is_empty() {
            targets_ok += 1;
            let (routs, dpages) = extract_directory_subtargets(&url, &body);
            for ru in routs {
                if seen_sub.insert(ru.clone()) {
                    r_cnt += 1;
                    redir_queue.push((src.clone(), ru, hint.clone()));
                }
            }
            for du in dpages {
                if seen_sub.insert(du.clone()) {
                    d_cnt += 1;
                    detail_queue.push((src.clone(), du, hint.clone()));
                }
            }
        }
        source_stats.push(json!({
            "source": src,
            "url": url,
            "http": st,
            "bytes": body.len(),
            "redir_links": r_cnt,
            "detail_links": d_cnt,
        }));
        fetched_pages.push((src, url, hint, st, body));
    }

    // Stage 2A: Resolve up to 45 `/git/<slug>/out` 302 redirects concurrently!
    redir_queue.truncate(45);
    let redir_total = redir_queue.len();
    let redir_results = stream::iter(redir_queue)
        .map(|(src, url, hint)| {
            let cli = no_redir.clone();
            async move {
                match cli.get(&url).send().await {
                    Ok(r) => {
                        let loc = r
                            .headers()
                            .get("location")
                            .and_then(|v| v.to_str().ok())
                            .unwrap_or("")
                            .to_string();
                        let body = if loc.is_empty() {
                            r.text().await.unwrap_or_default()
                        } else {
                            String::new()
                        };
                        (src, url, hint, loc, body)
                    }
                    Err(_) => (src, url, hint, String::new(), String::new()),
                }
            }
        })
        .buffer_unordered(10)
        .collect::<Vec<_>>()
        .await;

    let mut channels_seen: Vec<(String, String)> = Vec::new();
    let mut bandit = BanditState::load(&db.root.join("data").join("bandit_state.json"));
    let mut source_raw_counts: HashMap<String, u64> = HashMap::new();
    let mut source_ch_counts: HashMap<String, u64> = HashMap::new();
    for (src, url, hint, loc, body) in redir_results {
        if loc.to_ascii_lowercase().contains("whatsapp.com/channel/") {
            channels_seen.push((src.clone(), loc.clone()));
            *source_ch_counts.entry(src.clone()).or_insert(0) += 1;
            continue;
        }
        let slug = url
            .trim_end_matches("/out")
            .rsplit('/')
            .next()
            .unwrap_or("")
            .replace('-', " ");
        let rich_hint = if slug.is_empty() {
            hint.clone()
        } else {
            format!("{slug} ({hint})")
        };
        for c in extract_codes_regex(&loc) {
            *source_raw_counts.entry(src.clone()).or_insert(0) += 1;
            code_map
                .entry(c)
                .or_insert_with(|| (src.clone(), rich_hint.clone()));
        }
        if !body.is_empty() {
            for c in extract_codes_regex(&body) {
                *source_raw_counts.entry(src.clone()).or_insert(0) += 1;
                code_map
                    .entry(c)
                    .or_insert_with(|| (src.clone(), rich_hint.clone()));
            }
        }
    }
    if apply_db && !channels_seen.is_empty() {
        let _ = persist_channel_inventory(&db.root, &channels_seen);
    }

    // Stage 2B: Fetch up to 24 detail pages (`kanallarim.com/whatsapp/grup/...`) concurrently
    detail_queue.truncate(24);
    let detail_total = detail_queue.len();
    let stage2 = stream::iter(detail_queue)
        .map(|(src, url, hint)| {
            let cli = client.clone();
            async move {
                match cli.get(&url).send().await {
                    Ok(r) => {
                        let st = r.status().as_u16();
                        let body = r.text().await.unwrap_or_default();
                        (src, url, hint, st, body)
                    }
                    Err(_) => (src, url, hint, 0u16, String::new()),
                }
            }
        })
        .buffer_unordered(8)
        .collect::<Vec<_>>()
        .await;
    fetched_pages.extend(stage2);

    // Stage 3: Extract direct invite codes using Wasmtime `tr_directory_parser.wasm` + regex union
    for (src, _url, hint, st, body) in &fetched_pages {
        if !((200..400).contains(st)) || body.is_empty() {
            continue;
        }
        if has_wasm_parser
            && let Some(ref wh) = wasm_host
            && let Ok(res) = wh.run_json("tr_directory_parser", &json!(body))
            && let Some(items) = res.output.get("items").and_then(|v| v.as_array())
        {
            for it in items {
                if let Some(c) = it.get("code").and_then(|v| v.as_str()) {
                    let h = it.get("hint").and_then(|v| v.as_str()).unwrap_or(hint);
                    code_map
                        .entry(c.to_string())
                        .or_insert_with(|| (src.clone(), h.to_string()));
                }
            }
        }
        for c in extract_codes_regex(body) {
            code_map
                .entry(c)
                .or_insert_with(|| (src.clone(), hint.clone()));
        }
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

    // Stage 4: Concurrent live WhatsApp `og:title` validation
    let validated = validate_codes_concurrent(fresh_list, 8).await?;

    // Stage 5: 3-Layer `AlreadyMemberShield` + TR Triple-Signal filter + optional SQLite persist
    let conn = db.conn()?;
    let shield = db.build_already_member_shield(&conn)?;
    let now_s = db.istanbul_now().format("%Y-%m-%dT%H:%M:%S%:z").to_string();

    let mut accepted_items = Vec::new();
    let mut accepted_pending_check = 0usize;
    let mut routed_already_member = 0usize;
    let mut rejected_non_tr_or_spam = 0usize;
    let mut expired_or_dead = 0usize;
    let mut transient_429_or_timeout = 0usize;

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
                     VALUES(?1,?2,'','tr','Turkiye',?3,?4,'rust-discovery','expired','hac-umre',?5,?5,'no_og_title',?5,?5)",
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
                     VALUES(?1,?2,?3,'tr','Turkiye',?4,?5,?6,'already_member','hac-umre',?7,?7,'shield_3layer',?7,?7)",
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
            if apply_db {
                let _ = conn.execute(
                    "INSERT OR IGNORE INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,validated_at,validation_note,created_at,updated_at)
                     VALUES(?1,?2,?3,'tr','Turkiye',?4,?5,?6,'pending_check','hac-umre',?7,?7,'rust_v3_tr_verified',?7,?7)",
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

        let vc = ValidatedCandidate {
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
        };
        if disposition == "pending_check" {
            accepted_items.push(vc);
        }
    }

    let channels_filtered = channels_seen.len();
    for (src, raw_c) in &source_raw_counts {
        let ch_c = *source_ch_counts.get(src).unwrap_or(&0);
        let ver_c = accepted_items.iter().filter(|x| x.source == *src).count() as u64;
        bandit.record_outcome(src, *raw_c, ver_c, ch_c);
    }
    let _ = bandit.save(&db.root.join("data").join("bandit_state.json"));

    Ok(DiscoveryReport {
        ok: true,
        engine: "rust-v4.0-stealth-bandit-discovery".to_string(),
        apply_db,
        targets_fetched: targets.len(),
        targets_ok,
        subpages_resolved: redir_total + detail_total,
        raw_codes_found,
        channels_filtered,
        fresh_codes_checked,
        accepted_pending_check,
        routed_already_member,
        rejected_non_tr_or_spam,
        expired_or_dead,
        transient_429_or_timeout,
        wasm_parser_used: has_wasm_parser,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        accepted_items,
        source_stats,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_og_title_and_invite_codes_cleanly() {
        let html = r#"<meta property="og:title" content="&#x130;stanbul Umre &amp; Hac Karde&#x15f;li&#x11f;i" />
                      <a href="https://chat.whatsapp.com/AbCdEf1234567890GhIjKl">Join</a>"#;
        assert_eq!(extract_og_title(html), "İstanbul Umre & Hac Kardeşliği");
        assert_eq!(extract_codes_regex(html), vec!["AbCdEf1234567890GhIjKl"]);
    }

    #[test]
    fn extracts_relative_git_out_and_kanallarim_detail_urls() {
        let html = r#"<a href="/git/hadis-deryasi">Git</a><a href="/whatsapp/grup/kuran-grubu/">Kuran</a>"#;
        let (r, _) = extract_directory_subtargets("https://whatsappgruplari.com/kategori/din/", html);
        assert_eq!(r, vec!["https://whatsappgruplari.com/git/hadis-deryasi/out"]);
        let (_, d) = extract_directory_subtargets("https://kanallarim.com/whatsapp/gruplar/din-ve-maneviyat/", html);
        assert_eq!(d, vec!["https://kanallarim.com/whatsapp/grup/kuran-grubu/"]);
    }
}
