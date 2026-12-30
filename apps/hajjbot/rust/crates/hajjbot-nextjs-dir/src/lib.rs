//! HajjBot v8.0 APEX-OMNI-15X — Crate #40: `hajjbot-nextjs-dir` (Solves K-58!)
//!
//! Targets real verified Turkish WhatsApp group directories (`whatsappgruplari.com/kategori/din`,
//! `/kategori/sohbet`, `/kategori/egitim`, `/kategori/sehir` + pagination) and resolves Next.js
//! `/git/<slug>` links across 3 access tiers:
//!   Tier 1: `primp` BoringSSL proxy (`:8888/fetch_batch`) — inspects HTML, redirects, RSC payload
//!   Tier 2: Free Jina Reader (`:8888/fetch_jina` -> `r.jina.ai`) — JS-rendered Markdown extraction!
//!   Tier 3: Queues any JS-countdown `/git/<slug>` URLs into `data/wpg_git_queue.json` for 0-LLM Chrome resolver!

use anyhow::Result;
use chrono::{DateTime, Duration as ChronoDuration, Utc};
use hajjbot_db::HajjDb;
use hajjbot_domain_guardian::DomainGuardian;
use hajjbot_parse::fast_scan_bytes;
use hajjbot_smart_ingest::{SmartIngestReport, smart_ingest_text};
use regex::Regex;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const PROXY_BASE: &str = "http://127.0.0.1:8888";
const GIT_QUEUE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wpg_git_queue.json";
const GIT_DONE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wpg_git_done.json";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NextJsDirReport {
    pub ok: bool,
    pub engine: String,
    pub category_pages_fetched: usize,
    pub islamic_slugs_found: usize,
    pub jina_l2_attempted: usize,
    pub git_urls_queued_for_chrome: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

pub fn verified_wpg_category_urls() -> Vec<String> {
    vec![
        "https://whatsappgruplari.com/kategori/din".into(),
        "https://whatsappgruplari.com/kategori/din?sayfa=2".into(),
        "https://whatsappgruplari.com/kategori/din?sayfa=3".into(),
        "https://whatsappgruplari.com/kategori/din?sayfa=4".into(),
        "https://whatsappgruplari.com/kategori/din?sayfa=5".into(),
        "https://whatsappgruplari.com/kategori/din?sayfa=6".into(),
        "https://whatsappgruplari.com/kategori/din?sayfa=7".into(),
        "https://whatsappgruplari.com/kategori/din?sayfa=8".into(),
        "https://whatsappgruplari.com/kategori/sohbet".into(),
        "https://whatsappgruplari.com/kategori/sohbet?sayfa=2".into(),
        "https://whatsappgruplari.com/kategori/egitim".into(),
        "https://whatsappgruplari.com/kategori/kitap-okuma".into(),
        // K-101 v11.0 PHOENIX: Removed hijacked gambling site (`gruplinkleri.com`) and 5 dead directories!
        // Expanded verified live `whatsappgruplari.com` categories where İlahiyat/İLİTAM/DHBT/Arapça live:
        "https://whatsappgruplari.com/kategori/universite".into(),
        "https://whatsappgruplari.com/kategori/kpss".into(),
        "https://whatsappgruplari.com/kategori/dil-ogrenme".into(),
        "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026".into(),
    ]
}

/// K-101 v11.0: Load `wpg_git_done.json` with 7-day TTL (supports both legacy Vec<String> and new {url: iso_ts} map).
pub fn load_done_urls_with_ttl(path: &str, ttl_days: i64) -> HashSet<String> {
    let cutoff = Utc::now() - ChronoDuration::days(ttl_days.max(1));
    let Ok(raw) = std::fs::read_to_string(path) else {
        return HashSet::new();
    };
    if let Ok(map) = serde_json::from_str::<HashMap<String, String>>(&raw) {
        return map
            .into_iter()
            .filter(|(_, ts)| {
                DateTime::parse_from_rfc3339(ts)
                    .map(|dt| dt.with_timezone(&Utc) >= cutoff)
                    .unwrap_or(false)
            })
            .map(|(u, _)| u)
            .collect();
    }
    // Legacy Vec<String>: keep only if file mtime is within TTL days
    let file_fresh = std::fs::metadata(path)
        .and_then(|m| m.modified())
        .ok()
        .and_then(|st| st.elapsed().ok())
        .map(|el| el.as_secs() < (ttl_days.max(1) as u64) * 86_400)
        .unwrap_or(false);
    if !file_fresh {
        return HashSet::new();
    }
    serde_json::from_str::<Vec<String>>(&raw)
        .unwrap_or_default()
        .into_iter()
        .collect()
}

/// K-92 v10.0: Deterministic Tier-0 Islamic/Open-Chat slug scoring with hard gaming/spam blocklist!
/// Prevents `/kategori/din` sidebar noise (`league-of-legends`, `fitness`, `yks-pdf`, `anksiyete`)
/// from EVER entering `wpg_git_queue.json` ahead of golden TR Islamic groups!
pub fn slug_islamic_score(slug: &str) -> i32 {
    let s = slug.to_ascii_lowercase();
    for bad in [
        "league-of-legends", "wild-rift", "valorant", "pubg", "minecraft", "roblox", "fortnite",
        "fitness", "spor", "bahis", "iddaa", "kripto", "forex", "borsa", "ticaret", "swente",
        "yks", "tyt", "ayt", "lgs", "kpss", "oyun", "anime", "dizi", "film", "muzik", "mizah",
        "anksiyete", "panik-atak", "depresyon", "okb", "emlak", "araba", "telefon", "moda",
        "makyaj", "flort", "tanisma", "inferno", "i-n-f-e-r-n-o", "ask-i-dildade", "edebiyat",
        "yorumlar", "ders-arasi", "bonanza", "babayorgun", "esma-ve-chat",
    ] {
        if s.contains(bad) {
            return -100;
        }
    }
    // Reject anonymous `grup-16`, `grup-47`, `grup-57` low-signal slugs
    if s.starts_with("grup-") && s[5..].chars().all(|c| c.is_ascii_digit()) {
        return -50;
    }
    let mut score = 0i32;
    for kw in [
        "umre", "hac", "mekke", "medine", "kabe", "kuran", "kur-an", "hatim", "mukabele",
        "hadis", "tefsir", "fikih", "fetva", "siyer", "ilmihal", "ilahiyat", "dhbt", "mbsts",
        "dkab", "diyanet", "din-gorevli", "imam", "hafiz", "tecvid", "muhammed", "peygamber",
        "ehli-sunnet", "ehlibeyt", "dua", "zikir", "salavat", "esma", "namaz", "ramazan",
        "tasavvuf", "risale", "semerkand", "ismailaga", "ali-erbas", "kudus", "filistin",
        "gazze", "cami", "vakif", "cennet", "cenette", "kelam", "akaid", "munadi", "islam",
        "dini", "din-", "ayet", "sahabe", "mevlid", "kandil", "ihh", "tugva", "agd", "ensar",
    ] {
        if s.contains(kw) {
            score += 100;
        }
    }
    // Open-chat bonus on Islamic slugs
    if score > 0 {
        for open_kw in ["sohbet", "yardimlasma", "istisare", "paylasim", "soru", "hatim", "mukabele", "okuma", "calisma"] {
            if s.contains(open_kw) {
                score += 25;
            }
        }
    }
    score
}

pub fn extract_wpg_git_slugs(_cat_url: &str, html: &str) -> Vec<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r#"href=["']/(?:git|grup)/([a-z0-9-]{3,90})["']"#).unwrap());
    let mut scored: Vec<(i32, String)> = Vec::new();
    let mut seen = HashSet::new();
    for cap in re.captures_iter(html) {
        let slug = cap[1].to_string();
        let sc = slug_islamic_score(&slug);
        if sc > 0 && seen.insert(slug.clone()) {
            scored.push((sc, format!("https://whatsappgruplari.com/git/{slug}")));
        }
    }
    scored.sort_by(|a, b| b.0.cmp(&a.0));
    scored.into_iter().map(|(_, u)| u).collect()
}

pub async fn run_nextjs_dir_crawl(
    db: &HajjDb,
    apply: bool,
    max_jina: usize,
    max_validate: usize,
) -> Result<NextJsDirReport> {
    let t0 = Instant::now();
    let client = Client::builder().timeout(Duration::from_secs(24)).build()?;
    let mut guardian = DomainGuardian::load_default();
    let cats: Vec<String> = verified_wpg_category_urls()
        .into_iter()
        .filter(|u| guardian.is_allowed(u))
        .collect();

    let mut raw_blob = String::new();
    let mut git_urls = Vec::new();
    let mut seen_git = HashSet::new();
    let mut category_pages_fetched = 0usize;

    // Tier 1: BoringSSL primp batch fetch of real verified categories (guarded by DomainGuardian!)
    let req_body = json!({ "urls": cats, "timeout": 10, "include_html": true });
    if let Ok(resp) = client.post(format!("{PROXY_BASE}/fetch_batch")).json(&req_body).send().await
        && resp.status().is_success()
        && let Ok(v) = resp.json::<Value>().await
        && let Some(items) = v.get("items").and_then(|x| x.as_array())
    {
        for it in items {
            let u = it.get("url").and_then(|x| x.as_str()).unwrap_or("");
            let final_u = it.get("final_url").and_then(|x| x.as_str()).unwrap_or(u);
            let status_u16 = it.get("status").and_then(|x| x.as_u64()).unwrap_or(0) as u16;
            let html = it.get("html").and_then(|x| x.as_str()).unwrap_or("");
            let dom_state = guardian.record_fetch(u, status_u16, final_u, html);
            if dom_state == hajjbot_domain_guardian::DomainState::QuarantinedHijacked {
                continue;
            }
            if it.get("ok").and_then(|x| x.as_bool()).unwrap_or(false) {
                category_pages_fetched += 1;
            }
            if !html.is_empty() {
                raw_blob.push_str(html);
                raw_blob.push('\n');
                for g in extract_wpg_git_slugs(u, html) {
                    if seen_git.insert(g.clone()) {
                        git_urls.push(g);
                    }
                }
            }
        }
    }
    let _ = guardian.save();

    // K-101 v11.0: Filter out recently resolved URLs (`wpg_git_done.json` 7-day TTL!), merge pending high-score URLs,
    // and sort strictly by `slug_islamic_score` DESC so golden TR Islamic groups are ALWAYS resolved FIRST!
    let done_set = load_done_urls_with_ttl(GIT_DONE_PATH, 7);
    if let Ok(prev_raw) = std::fs::read_to_string(GIT_QUEUE_PATH)
        && let Ok(prev_v) = serde_json::from_str::<Value>(&prev_raw)
        && let Some(prev_arr) = prev_v.get("urls").and_then(|x| x.as_array())
    {
        for pu in prev_arr.iter().filter_map(|x| x.as_str()) {
            let slug = pu.rsplit('/').next().unwrap_or("");
            if slug_islamic_score(slug) > 0 && !done_set.contains(pu) && seen_git.insert(pu.to_string()) {
                git_urls.push(pu.to_string());
            }
        }
    }
    git_urls.retain(|u| {
        let slug = u.rsplit('/').next().unwrap_or("");
        slug_islamic_score(slug) > 0 && !done_set.contains(u)
    });
    git_urls.sort_by(|a, b| {
        let sa = slug_islamic_score(a.rsplit('/').next().unwrap_or(""));
        let sb = slug_islamic_score(b.rsplit('/').next().unwrap_or(""));
        sb.cmp(&sa)
    });

    let islamic_slugs_found = git_urls.len();

    // Tier 2: Escalate top `/git/<slug>` targets to Jina Reader L2 (`:8888/fetch_jina`)!
    let mut jina_l2_attempted = 0usize;
    let mut unresolved_for_chrome = Vec::new();
    for g in git_urls.iter().take(max_jina.clamp(2, 8)) {
        jina_l2_attempted += 1;
        let jb = json!({ "url": g, "timeout": 15 });
        let mut got_code = false;
        if let Ok(resp) = client.post(format!("{PROXY_BASE}/fetch_jina")).json(&jb).send().await
            && resp.status().is_success()
            && let Ok(v) = resp.json::<Value>().await
        {
            if let Some(codes) = v.get("wa_codes").and_then(|x| x.as_array())
                && !codes.is_empty()
            {
                got_code = true;
                for c in codes.iter().filter_map(|x| x.as_str()) {
                    raw_blob.push_str("https://chat.whatsapp.com/");
                    raw_blob.push_str(c);
                    raw_blob.push('\n');
                }
            }
            if let Some(md) = v.get("markdown").and_then(|x| x.as_str()) {
                let sc = fast_scan_bytes(md);
                if !sc.group_codes.is_empty() {
                    got_code = true;
                    for c in sc.group_codes {
                        raw_blob.push_str("https://chat.whatsapp.com/");
                        raw_blob.push_str(&c);
                        raw_blob.push('\n');
                    }
                }
            }
        }
        if !got_code {
            unresolved_for_chrome.push(g.clone());
        }
    }
    for g in git_urls.iter().skip(jina_l2_attempted).take(48) {
        unresolved_for_chrome.push(g.clone());
    }

    // Tier 3: Persist unresolved Next.js `/git/` pages for 0-LLM Chrome resolver (0 WA tabs!)
    let git_urls_queued_for_chrome = unresolved_for_chrome.len();
    if apply {
        let payload = json!({
            "updated_at": Utc::now().to_rfc3339(),
            "urls": unresolved_for_chrome,
        });
        let _ = std::fs::write(GIT_QUEUE_PATH, serde_json::to_string_pretty(&payload).unwrap_or_default());
    }

    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "nextjs-dir-v11",
        "v11 Domain-Guardian + 7d TTL + TR Islamic /git/",
        apply,
        max_validate,
    )
    .await?;

    Ok(NextJsDirReport {
        ok: true,
        engine: "rust-v11.0-nextjs-dir".into(),
        category_pages_fetched,
        islamic_slugs_found,
        jina_l2_attempted,
        git_urls_queued_for_chrome,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_all_din_category_slugs() {
        let html = r#"<a href="/git/league-of-legends-wild-rift-turkiye">X</a><a href="/git/ayetler-ile-yasayalim">A</a><a href="/git/umre-hac-yardimlasma-grubu">U</a><a href="/git/hadis-deryasi">B</a><a href="/grup/vaktimiz-namaz">C</a>"#;
        let out = extract_wpg_git_slugs("https://whatsappgruplari.com/kategori/din", html);
        assert_eq!(out.len(), 4);
        assert!(out[0].ends_with("/git/umre-hac-yardimlasma-grubu"));
        assert!(!out.iter().any(|u| u.contains("league-of-legends")));
    }
}
