//! HajjBot v8.0 APEX-OMNI-15X — Crate #40: `hajjbot-nextjs-dir` (Solves K-58!)
//!
//! Targets real verified Turkish WhatsApp group directories (`whatsappgruplari.com/kategori/din`,
//! `/kategori/sohbet`, `/kategori/egitim`, `/kategori/sehir` + pagination) and resolves Next.js
//! `/git/<slug>` links across 3 access tiers:
//!   Tier 1: `primp` BoringSSL proxy (`:8888/fetch_batch`) — inspects HTML, redirects, RSC payload
//!   Tier 2: Free Jina Reader (`:8888/fetch_jina` -> `r.jina.ai`) — JS-rendered Markdown extraction!
//!   Tier 3: Queues any JS-countdown `/git/<slug>` URLs into `data/wpg_git_queue.json` for 0-LLM Chrome resolver!

use anyhow::Result;
use chrono::Utc;
use hajjbot_db::HajjDb;
use hajjbot_parse::fast_scan_bytes;
use hajjbot_smart_ingest::{SmartIngestReport, smart_ingest_text};
use regex::Regex;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::HashSet;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const PROXY_BASE: &str = "http://127.0.0.1:8888";
const GIT_QUEUE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wpg_git_queue.json";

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
        "https://whatsappgruplari.com/kategori/sohbet".into(),
        "https://whatsappgruplari.com/kategori/egitim".into(),
        "https://whatsappgruplari.com/kategori/kitap-okuma".into(),
        // K-67: 5 additional Turkish WhatsApp group directories beyond whatsappgruplari.com!
        "https://whatsappgruplari.net/".into(),
        "https://whatsappgruplari.net/kategori/dini-whatsapp-gruplari/".into(),
        "https://wpgruplari.com/".into(),
        "https://gruplinkleri.com/".into(),
        "https://grupbul.net/".into(),
        "https://whatsappgrup.net/".into(),
        "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026".into(),
    ]
}

fn is_tr_islamic_slug(slug: &str) -> bool {
    let s = slug.to_ascii_lowercase();
    for kw in [
        "din", "islam", "kuran", "kur-an", "ayet", "hadis", "hatim", "mukabele", "namaz",
        "dua", "zikir", "salavat", "esma", "umre", "hac", "mekke", "medine", "kabe",
        "diyanet", "ilahiyat", "dhbt", "mbsts", "hafiz", "tecvid", "tefsir", "fikih",
        "siyer", "tasavvuf", "risale", "semerkand", "ismailaga", "ihh", "tugva", "agd",
        "ensar", "vakif", "kudus", "filistin", "gazze", "sohbet", "hasbihal", "cami",
        "ramazan", "kandil", "mevlid", "peygamber", "sahabe", "ilmihal", "fetva",
    ] {
        if s.contains(kw) {
            return true;
        }
    }
    false
}

pub fn extract_wpg_git_slugs(cat_url: &str, html: &str) -> Vec<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r#"href=["']/(?:git|grup)/([a-z0-9-]{3,90})["']"#).unwrap());
    let is_din_cat = cat_url.contains("/kategori/din");
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for cap in re.captures_iter(html) {
        let slug = cap[1].to_string();
        if (is_din_cat || is_tr_islamic_slug(&slug)) && seen.insert(slug.clone()) {
            out.push(format!("https://whatsappgruplari.com/git/{slug}"));
        }
    }
    out
}

pub async fn run_nextjs_dir_crawl(
    db: &HajjDb,
    apply: bool,
    max_jina: usize,
    max_validate: usize,
) -> Result<NextJsDirReport> {
    let t0 = Instant::now();
    let client = Client::builder().timeout(Duration::from_secs(24)).build()?;
    let cats = verified_wpg_category_urls();

    let mut raw_blob = String::new();
    let mut git_urls = Vec::new();
    let mut seen_git = HashSet::new();
    let mut category_pages_fetched = 0usize;

    // Tier 1: BoringSSL primp batch fetch of real verified categories
    let req_body = json!({ "urls": cats, "timeout": 10, "include_html": true });
    if let Ok(resp) = client.post(format!("{PROXY_BASE}/fetch_batch")).json(&req_body).send().await
        && resp.status().is_success()
        && let Ok(v) = resp.json::<Value>().await
        && let Some(items) = v.get("items").and_then(|x| x.as_array())
    {
        for it in items {
            if it.get("ok").and_then(|x| x.as_bool()).unwrap_or(false) {
                category_pages_fetched += 1;
            }
            let u = it.get("url").and_then(|x| x.as_str()).unwrap_or("");
            if let Some(html) = it.get("html").and_then(|x| x.as_str()) {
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
    for g in git_urls.iter().skip(jina_l2_attempted).take(24) {
        unresolved_for_chrome.push(g.clone());
    }

    // Tier 3: Persist unresolved Next.js `/git/` pages for 0-LLM Chrome resolver (0 WA tabs!)
    let git_urls_queued_for_chrome = unresolved_for_chrome.len();
    if apply && !unresolved_for_chrome.is_empty() {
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
        "nextjs-dir-v8",
        "v8 whatsappgruplari /kategori/din + Jina L2",
        apply,
        max_validate,
    )
    .await?;

    Ok(NextJsDirReport {
        ok: true,
        engine: "rust-v8.0-nextjs-dir".into(),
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
        let html = r#"<a href="/git/ayetler-ile-yasayalim">A</a><a href="/git/hadis-deryasi">B</a><a href="/grup/vaktimiz-namaz">C</a>"#;
        let out = extract_wpg_git_slugs("https://whatsappgruplari.com/kategori/din", html);
        assert_eq!(out.len(), 3);
        assert!(out[0].ends_with("/git/ayetler-ile-yasayalim"));
    }
}
