//! HajjBot v8.0 APEX-OMNI-15X — Crate #41: `hajjbot-sitemap-rss`
//!
//! Turkish Islamic / Umre / Hac / Hatim / Kur'an Portal Sitemap.xml & RSS/Atom Crawler:
//! - Targets verified Turkish Islamic & Umre portals (`sefernur.com/sitemap.xml`,
//!   `sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026`, `islamveihsan.com`,
//!   `islam-tr.org`, `sorularlaislamiyet.com`, `hatimpaylasim.com`, `duabahcesi.org`,
//!   `kuransohbeti.com`, `muslumanlar.com.tr`, `whatshafiz.org.tr`, `onlineilahiyat.com`)
//! - Extracts `<loc>` and `<link>` URLs matching `whatsapp|grup|umre|hac|hatim|kuran|hadis|sohbet`
//! - Fetches matching pages concurrently via BoringSSL `:8888/fetch_batch` and ingests via `smart_ingest_text` v8!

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

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SitemapRssReport {
    pub ok: bool,
    pub engine: String,
    pub feeds_fetched: usize,
    pub articles_followed: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

pub fn default_tr_islamic_feeds_and_blogs() -> Vec<String> {
    let mut urls = vec![
        // Proven 3-code Umre goldmine + sitemap!
        "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026".into(),
        "https://www.sefernur.com/sitemap.xml".into(),
        "https://www.sefernur.com/blog".into(),
        "https://www.islamveihsan.com/sitemap_index.xml".into(),
        "https://www.islamveihsan.com/feed/".into(),
        "https://www.islam-tr.org/".into(),
        "https://sorularlaislamiyet.com/".into(),
        "https://www.hatimpaylasim.com/".into(),
        "https://duabahcesi.org/".into(),
        "https://kuransohbeti.com/".into(),
        "https://muslumanlar.com.tr/".into(),
        "https://whatshafiz.org.tr/".into(),
        "https://onlineilahiyat.com/".into(),
        "https://www.islamvemedya.com/".into(),
        "https://www.ihh.org.tr/".into(),
        "https://tugva.org/".into(),
        "https://www.ensar.org/".into(),
    ];
    let slot = (Utc::now().timestamp() as usize / 900) % urls.len().max(1);
    urls.rotate_left(slot);
    urls
}

pub fn extract_matching_feed_urls(xml_or_html: &str) -> Vec<String> {
    static RE_LOC: OnceLock<Regex> = OnceLock::new();
    static RE_HREF: OnceLock<Regex> = OnceLock::new();
    let re_loc = RE_LOC.get_or_init(|| Regex::new(r#"(?i)<(?:loc|link)>\s*(https?://[^<\s]{12,200})\s*</(?:loc|link)>"#).unwrap());
    let re_href = RE_HREF.get_or_init(|| Regex::new(r#"href=["'](https?://[^"'#]{14,200})["']"#).unwrap());

    let mut out = Vec::new();
    let mut seen = HashSet::new();
    let mut push_if = |u: &str| -> usize {
        let low = u.to_ascii_lowercase();
        if low.ends_with(".css") || low.ends_with(".js") || low.ends_with(".png") || low.ends_with(".jpg") || low.ends_with(".svg") || low.contains("whatsapp.com") {
            return out.len();
        }
        let relevant = low.contains("whatsapp")
            || low.contains("grup")
            || low.contains("umre")
            || low.contains("hac")
            || low.contains("hatim")
            || low.contains("mukabele")
            || low.contains("kuran")
            || low.contains("hadis")
            || low.contains("sohbet")
            || low.contains("dhbt")
            || low.contains("ilahiyat")
            || low.contains("linktr.ee")
            || low.contains("beacons.ai");
        if relevant && seen.insert(u.to_string()) {
            out.push(u.to_string());
        }
        out.len()
    };
    let mut n = 0usize;
    for c in re_loc.captures_iter(xml_or_html) {
        n = push_if(&c[1]);
        if n >= 24 {
            break;
        }
    }
    if n < 24 {
        for c in re_href.captures_iter(xml_or_html) {
            n = push_if(&c[1]);
            if n >= 24 {
                break;
            }
        }
    }
    out
}

pub async fn run_sitemap_rss_crawl(
    db: &HajjDb,
    apply: bool,
    max_feeds: usize,
    max_articles: usize,
    max_validate: usize,
) -> Result<SitemapRssReport> {
    let t0 = Instant::now();
    let client = Client::builder().timeout(Duration::from_secs(24)).build()?;
    let mut seeds = default_tr_islamic_feeds_and_blogs();
    seeds.truncate(max_feeds.clamp(4, 16));

    let mut raw_blob = String::new();
    let mut article_urls = Vec::new();
    let mut seen_art = HashSet::new();
    let mut feeds_fetched = 0usize;

    let req1 = json!({ "urls": seeds, "timeout": 10, "include_html": true });
    if let Ok(resp) = client.post(format!("{PROXY_BASE}/fetch_batch")).json(&req1).send().await
        && resp.status().is_success()
        && let Ok(v) = resp.json::<Value>().await
        && let Some(items) = v.get("items").and_then(|x| x.as_array())
    {
        for it in items {
            if it.get("ok").and_then(|x| x.as_bool()).unwrap_or(false) {
                feeds_fetched += 1;
            }
            if let Some(codes) = it.get("wa_codes").and_then(|x| x.as_array()) {
                for c in codes.iter().filter_map(|x| x.as_str()) {
                    raw_blob.push_str("https://chat.whatsapp.com/");
                    raw_blob.push_str(c);
                    raw_blob.push('\n');
                }
            }
            if let Some(html) = it.get("html").and_then(|x| x.as_str()) {
                raw_blob.push_str(html);
                raw_blob.push('\n');
                for u in extract_matching_feed_urls(html) {
                    if seen_art.insert(u.clone()) {
                        article_urls.push(u);
                    }
                }
            }
        }
    }

    article_urls.truncate(max_articles.clamp(4, 20));
    let mut articles_followed = 0usize;
    if !article_urls.is_empty() {
        let req2 = json!({ "urls": article_urls, "timeout": 10, "include_html": true });
        if let Ok(resp) = client.post(format!("{PROXY_BASE}/fetch_batch")).json(&req2).send().await
            && resp.status().is_success()
            && let Ok(v) = resp.json::<Value>().await
            && let Some(items) = v.get("items").and_then(|x| x.as_array())
        {
            for it in items {
                if it.get("ok").and_then(|x| x.as_bool()).unwrap_or(false) {
                    articles_followed += 1;
                }
                if let Some(codes) = it.get("wa_codes").and_then(|x| x.as_array()) {
                    for c in codes.iter().filter_map(|x| x.as_str()) {
                        raw_blob.push_str("https://chat.whatsapp.com/");
                        raw_blob.push_str(c);
                        raw_blob.push('\n');
                    }
                }
                if let Some(html) = it.get("html").and_then(|x| x.as_str()) {
                    raw_blob.push_str(html);
                    raw_blob.push('\n');
                }
            }
        }
    }

    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "sitemap-rss-v8",
        &format!("v8 TR Sitemap/RSS ({feeds_fetched} feeds, {articles_followed} articles)"),
        apply,
        max_validate,
    )
    .await?;

    Ok(SitemapRssReport {
        ok: true,
        engine: "rust-v8.0-sitemap-rss".into(),
        feeds_fetched,
        articles_followed,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_sitemap_loc_for_umre_and_whatsapp() {
        let xml = r#"<urlset><url><loc>https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026</loc></url><url><loc>https://www.sefernur.com/hakkimizda</loc></url></urlset>"#;
        let out = extract_matching_feed_urls(xml);
        assert_eq!(out.len(), 1);
        assert!(out[0].contains("bireysel-umre-whatsapp-gruplari-2026"));
    }
}
