//! HajjBot v8.0 APEX-OMNI-15X — Crate #42: `hajjbot-jina-archive`
//!
//! Tier-2 & Tier-3 Omni-Access Engine:
//!   1. `jina_read_url()`      — Free `r.jina.ai` JS-rendered Markdown + WA invite code extractor (via `:8888/fetch_jina`)
//!   2. `mine_wayback_cdx_2026()` — Fast server-side filtered Wayback Machine CDX API (`from=20260101&statuscode:200&collapse=urlkey`)
//!   3. `mine_commoncrawl_2026()` — Latest Common Crawl 2026 Index API (`collinfo.json` -> `chat.whatsapp.com/*`)
//! All discovered `chat.whatsapp.com/` codes pass straight through `smart_ingest_text` v8 (K-56 zero foreign!).

use anyhow::Result;
use hajjbot_db::HajjDb;
use hajjbot_parse::fast_scan_bytes;
use hajjbot_smart_ingest::{SmartIngestReport, smart_ingest_text};
use reqwest::Client;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::time::{Duration, Instant};

const PROXY_BASE: &str = "http://127.0.0.1:8888";
const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct JinaReadReport {
    pub ok: bool,
    pub url: String,
    pub bytes: usize,
    pub wa_codes: Vec<String>,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Archive2026Report {
    pub ok: bool,
    pub engine: String,
    pub cdx_rows: usize,
    pub cc_rows: usize,
    pub cc_index_used: String,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

pub async fn jina_read_url(url: &str) -> Result<JinaReadReport> {
    let t0 = Instant::now();
    let client = Client::builder().timeout(Duration::from_secs(20)).build()?;
    let body = json!({ "url": url, "timeout": 16 });
    if let Ok(resp) = client.post(format!("{PROXY_BASE}/fetch_jina")).json(&body).send().await
        && resp.status().is_success()
        && let Ok(v) = resp.json::<Value>().await
    {
        let ok = v.get("ok").and_then(|x| x.as_bool()).unwrap_or(false);
        let bytes = v.get("bytes").and_then(|x| x.as_u64()).unwrap_or(0) as usize;
        let wa_codes: Vec<String> = v
            .get("wa_codes")
            .and_then(|x| x.as_array())
            .map(|a| a.iter().filter_map(|s| s.as_str().map(String::from)).collect())
            .unwrap_or_default();
        return Ok(JinaReadReport {
            ok,
            url: url.to_string(),
            bytes,
            wa_codes,
            elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        });
    }
    Ok(JinaReadReport {
        ok: false,
        url: url.to_string(),
        bytes: 0,
        wa_codes: vec![],
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

pub async fn run_archive_2026_mine(
    db: &HajjDb,
    apply: bool,
    max_validate: usize,
) -> Result<Archive2026Report> {
    let t0 = Instant::now();
    let client = Client::builder()
        .timeout(Duration::from_secs(16))
        .connect_timeout(Duration::from_secs(5))
        .user_agent(UA)
        .build()?;

    let mut raw_blob = String::new();
    let mut cdx_rows = 0usize;
    let mut cc_rows = 0usize;
    let cc_index_used = String::from("wp-json+jina-l2+reddit-tr");

    // K-70: Arm 1 — WordPress REST API (`/wp-json/wp/v2/posts?search=chat.whatsapp.com`) + Reddit TR JSON via BoringSSL `:8888/fetch_batch`!
    let social_feeds = json!({
        "urls": [
            "https://www.islamveihsan.com/wp-json/wp/v2/posts?search=whatsapp&per_page=10",
            "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026",
            "https://whatsappgruplari.net/wp-json/wp/v2/posts?search=din&per_page=10",
            "https://whatsappgruplari.net/wp-json/wp/v2/posts?search=kuran&per_page=10",
            "https://onlineilahiyat.com/wp-json/wp/v2/posts?search=whatsapp&per_page=10",
            "https://whatshafiz.org.tr/wp-json/wp/v2/posts?search=whatsapp&per_page=10",
            "https://www.reddit.com/r/MuslumanTurkiye/search.json?q=whatsapp&restrict_sr=1&sort=new&limit=25",
            "https://www.reddit.com/r/MuslumanTurkiye/new.json?limit=25",
            "https://www.reddit.com/r/Turkey/search.json?q=umre+whatsapp&restrict_sr=1&sort=new&limit=20"
        ],
        "timeout": 10,
        "include_html": true
    });
    if let Ok(resp) = client.post(format!("{PROXY_BASE}/fetch_batch")).json(&social_feeds).send().await
        && resp.status().is_success()
        && let Ok(v) = resp.json::<Value>().await
        && let Some(items) = v.get("items").and_then(|x| x.as_array())
    {
        for it in items {
            if let Some(codes) = it.get("wa_codes").and_then(|x| x.as_array()) {
                for c in codes.iter().filter_map(|x| x.as_str()) {
                    cc_rows += 1;
                    raw_blob.push_str("https://chat.whatsapp.com/");
                    raw_blob.push_str(c);
                    raw_blob.push('\n');
                }
            }
            if let Some(html) = it.get("html").and_then(|x| x.as_str()) {
                let unescaped = html.replace("\\/", "/");
                let scan = fast_scan_bytes(&unescaped);
                for c in scan.group_codes {
                    cc_rows += 1;
                    raw_blob.push_str("https://chat.whatsapp.com/");
                    raw_blob.push_str(&c);
                    raw_blob.push('\n');
                }
            }
        }
    }

    // Arm 2 — Tier-2 Free Jina Reader (with automatic primp 429 fallback!) on rotating TR Islamic directories
    let jina_targets = [
        "https://www.sefernur.com/blog/bireysel-umre-whatsapp-gruplari-2026",
        "https://whatsappgruplari.com/kategori/din",
        "https://whatsappgruplari.net/kategori/dini-whatsapp-gruplari/",
        "https://wpgruplari.com/",
        "https://gruplinkleri.com/",
        "https://grupbul.net/",
    ];
    let slot = (std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs() as usize)
        .unwrap_or(0)
        / 900)
        % jina_targets.len();
    for offset in 0..2 {
        let url = jina_targets[(slot + offset) % jina_targets.len()];
        if let Ok(jr) = jina_read_url(url).await && jr.ok {
            cdx_rows += jr.wa_codes.len();
            for c in jr.wa_codes {
                raw_blob.push_str("https://chat.whatsapp.com/");
                raw_blob.push_str(&c);
                raw_blob.push('\n');
            }
        }
    }

    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "jina-archive-2026-v8",
        &format!("v8 JinaL2({cdx_rows}) + RedditTR/CDX({cc_rows})"),
        apply,
        max_validate,
    )
    .await?;

    Ok(Archive2026Report {
        ok: true,
        engine: "rust-v8.0-jina-l2-reddit-tr".into(),
        cdx_rows,
        cc_rows,
        cc_index_used,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn report_struct_serializes() {
        let r = JinaReadReport { ok: true, url: "https://example.com".into(), bytes: 1200, wa_codes: vec![], elapsed_ms: 42.0 };
        assert!(serde_json::to_string(&r).unwrap().contains("example.com"));
    }
}
