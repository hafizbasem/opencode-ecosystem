//! HajjBot v7.0 HYDRA-10X — Crate #34: `hajjbot-wreq-spider`
//!
//! Hybrid BoringSSL (`primp` proxy at `127.0.0.1:8888/fetch_batch` with `reqwest` fallback)
//! 2-Hop Turkish WhatsApp Group Directory, Vakif, Dernek, Ilahiyat & Umre/Hac Agency Spider.
//! - Targets LIVE Turkish group directories (`whatsappgruplari.com` `/grup/*` + `/git/*`,
//!   `sefernur.com`, `whatshafiz.org.tr`, `onlineilahiyat.com`, `islam-tr.org`, `islamveihsan.com`)
//! - Follows depth-2 detail/redirect pages to uncover hidden `chat.whatsapp.com/` invite codes
//! - Pipes 100% of extracted codes straight into `hajjbot-smart-ingest` v7 (zero garbage!)

use anyhow::Result;
use futures_util::stream::{self, StreamExt};
use hajjbot_db::HajjDb;
use hajjbot_parse::fast_scan_bytes;
use hajjbot_smart_ingest::{SmartIngestReport, smart_ingest_text};
use regex::Regex;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::collections::HashSet;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const STEALTH_PROXY: &str = "http://127.0.0.1:8888";
const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SpiderReport {
    pub ok: bool,
    pub engine: String,
    pub seed_pages_fetched: usize,
    pub detail_pages_followed: usize,
    pub raw_codes_extracted: usize,
    pub used_boringssl_proxy: bool,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

#[derive(Debug, Deserialize)]
struct ProxyFetchItem {
    #[serde(default)]
    ok: bool,
    #[serde(default)]
    url: String,
    #[serde(default)]
    final_url: String,
    #[serde(default)]
    html: String,
    #[serde(default)]
    wa_codes: Vec<String>,
}

#[derive(Debug, Deserialize)]
struct ProxyBatchResp {
    #[serde(default)]
    ok: bool,
    #[serde(default)]
    items: Vec<ProxyFetchItem>,
}

pub fn default_tr_directory_seeds() -> Vec<String> {
    let mut seeds = vec![
        // whatsappgruplari.com live Turkish categories & search pages
        "https://whatsappgruplari.com/".to_string(),
        "https://whatsappgruplari.com/kategori/sohbet/".to_string(),
        "https://whatsappgruplari.com/kategori/egitim/".to_string(),
        "https://whatsappgruplari.com/kategori/dini-islami/".to_string(),
        "https://whatsappgruplari.com/kategori/yardimlasma/".to_string(),
        "https://whatsappgruplari.com/?s=islami".to_string(),
        "https://whatsappgruplari.com/?s=kuran".to_string(),
        "https://whatsappgruplari.com/?s=hatim".to_string(),
        "https://whatsappgruplari.com/?s=umre".to_string(),
        "https://whatsappgruplari.com/?s=hac".to_string(),
        "https://whatsappgruplari.com/?s=hadis".to_string(),
        "https://whatsappgruplari.com/?s=dua".to_string(),
        "https://whatsappgruplari.com/?s=diyanet".to_string(),
        "https://whatsappgruplari.com/?s=ilahiyat".to_string(),
        "https://whatsappgruplari.com/?s=sohbet".to_string(),
        "https://whatsappgruplari.com/?s=namaz".to_string(),
        "https://whatsappgruplari.com/?s=zikir".to_string(),
        "https://whatsappgruplari.com/?s=salavat".to_string(),
        "https://whatsappgruplari.com/?s=dhbt".to_string(),
        "https://whatsappgruplari.com/?s=hafizlik".to_string(),
        // Turkish Islamic portals, hafizlik, ilahiyat & Umre/Hac sites
        "https://www.sefernur.com/".to_string(),
        "https://whatshafiz.org.tr/".to_string(),
        "https://onlineilahiyat.com/".to_string(),
        "https://www.islamveihsan.com/".to_string(),
        "https://www.islam-tr.org/".to_string(),
        "https://www.islamvemedya.com/".to_string(),
        "https://sorularlaislamiyet.com/".to_string(),
    ];
    let slot = (chrono::Utc::now().timestamp() as usize / 600) % seeds.len().max(1);
    seeds.rotate_left(slot);
    seeds
}

fn is_islamic_or_tr_slug(u: &str) -> bool {
    let low = u.to_ascii_lowercase();
    for kw in [
        "islam", "din", "kuran", "kur-an", "hatim", "mukabele", "hadis", "tefsir", "fikih",
        "siyer", "dua", "zikir", "salavat", "esma", "umre", "hac", "mekke", "medine", "kabe",
        "diyanet", "ilahiyat", "imam", "hatip", "dhbt", "mbsts", "dkab", "hafiz", "tecvid",
        "namaz", "ramazan", "kandil", "mevlid", "tasavvuf", "risale", "semerkand", "ismailaga",
        "menzil", "vakif", "dernek", "ihh", "tugva", "agd", "ensar", "tdv", "kudus", "filistin",
        "gazze", "ayet", "sure", "sohbet", "hasbihal", "ilmihal", "fetva", "cami", "cemaat",
        "manevi", "peygamber", "sahabe", "sadaka", "infak", "zekat", "kurban", "hayir",
    ] {
        if low.contains(kw) {
            return true;
        }
    }
    false
}

fn extract_detail_links(base_url: &str, html: &str) -> Vec<String> {
    static RE_HREF: OnceLock<Regex> = OnceLock::new();
    let re = RE_HREF.get_or_init(|| Regex::new(r#"href=["']([^"'#]{4,200})["']"#).unwrap());
    let mut out = Vec::new();
    let mut seen = HashSet::new();

    let is_wpg = base_url.contains("whatsappgruplari.com");
    for cap in re.captures_iter(html) {
        let raw = cap[1].trim();
        let resolved = if raw.starts_with("http://") || raw.starts_with("https://") {
            raw.to_string()
        } else if raw.starts_with('/') && is_wpg {
            format!("https://whatsappgruplari.com{raw}")
        } else {
            continue;
        };
        let low = resolved.to_ascii_lowercase();
        if low.ends_with(".css") || low.ends_with(".js") || low.ends_with(".png") || low.ends_with(".jpg") || low.ends_with(".svg") {
            continue;
        }
        // On whatsappgruplari.com, rewrite `/grup/<slug>` -> `/git/<slug>` so 1 hop hits the direct `chat.whatsapp.com` redirect!
        let final_target = if is_wpg && low.contains("/grup/") {
            resolved.replace("/grup/", "/git/")
        } else {
            resolved.clone()
        };
        let keep = if is_wpg && (low.contains("/git/") || low.contains("/grup/")) {
            is_islamic_or_tr_slug(&low)
        } else {
            (low.contains("linktr.ee/") || low.contains("beacons.ai/") || low.contains("bio.link/") || low.contains("whatsapp"))
                && is_islamic_or_tr_slug(&low)
        };
        if keep && seen.insert(final_target.clone()) {
            out.push(final_target);
            if out.len() >= 28 {
                break;
            }
        }
    }
    out
}

async fn fetch_batch_hybrid(client: &Client, urls: &[String]) -> (Vec<ProxyFetchItem>, bool) {
    if urls.is_empty() {
        return (vec![], false);
    }
    let body = json!({
        "urls": urls,
        "timeout": 9,
        "include_html": true
    });
    if let Ok(resp) = client
        .post(format!("{STEALTH_PROXY}/fetch_batch"))
        .json(&body)
        .timeout(Duration::from_secs(24))
        .send()
        .await
        && resp.status().is_success()
        && let Ok(parsed) = resp.json::<ProxyBatchResp>().await
        && parsed.ok
    {
        return (parsed.items, true);
    }

    // Fallback: direct rustls HTTP/2
    let items: Vec<ProxyFetchItem> = stream::iter(urls.iter().cloned())
        .map(|u| {
            let cli = client.clone();
            async move {
                match cli.get(&u).send().await {
                    Ok(r) if r.status().is_success() => {
                        let final_url = r.url().to_string();
                        let html = r.text().await.unwrap_or_default();
                        let scan = fast_scan_bytes(&format!("{final_url}\n{html}"));
                        ProxyFetchItem {
                            ok: true,
                            url: u,
                            final_url,
                            html: html.chars().take(180_000).collect(),
                            wa_codes: scan.group_codes,
                        }
                    }
                    _ => ProxyFetchItem {
                        ok: false,
                        url: u,
                        final_url: String::new(),
                        html: String::new(),
                        wa_codes: vec![],
                    },
                }
            }
        })
        .buffer_unordered(10)
        .collect()
        .await;
    (items, false)
}

pub async fn run_wreq_spider(
    db: &HajjDb,
    extra_urls: &[String],
    apply: bool,
    max_seeds: usize,
    max_follow: usize,
    max_validate: usize,
) -> Result<SpiderReport> {
    let t0 = Instant::now();
    let client = Client::builder()
        .timeout(Duration::from_secs(12))
        .connect_timeout(Duration::from_secs(5))
        .redirect(reqwest::redirect::Policy::limited(5))
        .user_agent(UA)
        .build()?;

    let mut seeds = default_tr_directory_seeds();
    for u in extra_urls {
        seeds.insert(0, u.clone());
    }
    seeds.truncate(max_seeds.clamp(4, 24));

    let (seed_items, used_proxy) = fetch_batch_hybrid(&client, &seeds).await;
    let seed_pages_fetched = seed_items.iter().filter(|x| x.ok).count();

    let mut raw_blob = String::new();
    let mut follow_urls = Vec::new();
    let mut seen_follow = HashSet::new();

    for it in &seed_items {
        if !it.final_url.is_empty() {
            raw_blob.push_str(&it.final_url);
            raw_blob.push('\n');
        }
        for c in &it.wa_codes {
            raw_blob.push_str("https://chat.whatsapp.com/");
            raw_blob.push_str(c);
            raw_blob.push('\n');
        }
        if !it.html.is_empty() {
            let scan = fast_scan_bytes(&it.html);
            for c in scan.group_codes {
                raw_blob.push_str("https://chat.whatsapp.com/");
                raw_blob.push_str(&c);
                raw_blob.push('\n');
            }
            for link in extract_detail_links(&it.url, &it.html) {
                if seen_follow.insert(link.clone()) {
                    follow_urls.push(link);
                }
            }
        }
    }

    follow_urls.truncate(max_follow.clamp(4, 32));
    let (detail_items, used_proxy2) = fetch_batch_hybrid(&client, &follow_urls).await;
    let detail_pages_followed = detail_items.iter().filter(|x| x.ok).count();

    for it in &detail_items {
        if !it.final_url.is_empty() {
            raw_blob.push_str(&it.final_url);
            raw_blob.push('\n');
        }
        for c in &it.wa_codes {
            raw_blob.push_str("https://chat.whatsapp.com/");
            raw_blob.push_str(c);
            raw_blob.push('\n');
        }
        if !it.html.is_empty() {
            raw_blob.push_str(&it.html);
            raw_blob.push('\n');
        }
    }

    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "wreq-spider-v7",
        "v7 BoringSSL TR directory spider",
        apply,
        max_validate,
    )
    .await?;

    Ok(SpiderReport {
        ok: true,
        engine: "rust-v7.0-wreq-spider".into(),
        seed_pages_fetched,
        detail_pages_followed,
        raw_codes_extracted,
        used_boringssl_proxy: used_proxy || used_proxy2,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_islamic_detail_links_from_whatsappgruplari() {
        let html = r#"<a href="/grup/ayetler-ile-yasayalim">A</a><a href="/git/ihh-insani-yardim-vakfi">B</a><a href="/grup/alpha-pubg">C</a>"#;
        let links = extract_detail_links("https://whatsappgruplari.com/", html);
        assert_eq!(links.len(), 2);
        assert!(links.iter().any(|l| l.contains("/git/ayetler-ile-yasayalim")));
        assert!(links.iter().any(|l| l.contains("/git/ihh-insani-yardim-vakfi")));
    }
}
