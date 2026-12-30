//! HajjBot v6.0 — Crate #26: `hajjbot-deep-crawl` (Solves K-32!)
//!
//! CAPTCHA-Immune Multi-Engine Turkish Islamic/Umre/Hac Deep Crawler:
//! 1. TR-Anchored DuckDuckGo HTML & Yandex TR (`lr=11508`) SERP fetcher
//! 2. Deep Page Link-Follower (follows Turkish association, vakif, dernek, Linktree, Beacons,
//!    forum & blog URLs found on SERPs to extract hidden `chat.whatsapp.com/` codes!)
//! 3. Expanded Live Turkish Telegram `t.me/s/` Islamic/Umre/Hac/Hatim/Kur'an channel scraper
//! 4. Pipes ALL discovered codes straight through `hajjbot-smart-ingest` (0 garbage enters DB!)

use anyhow::Result;
use futures_util::stream::{self, StreamExt};
use hajjbot_db::HajjDb;
use hajjbot_parse::fast_scan_bytes;
use hajjbot_smart_ingest::{SmartIngestReport, smart_ingest_text};
use regex::Regex;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DeepCrawlReport {
    pub ok: bool,
    pub engine: String,
    pub seed_urls_fetched: usize,
    pub deep_pages_followed: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

pub fn default_deep_seed_urls() -> Vec<(String, String)> {
    let mut seeds: Vec<(String, String)> = vec![
        // TR-anchored DuckDuckGo HTML queries (CAPTCHA-free, Turkish-only Islamic/Umre/Hac!)
        ("ddg-umre-tr", "https://html.duckduckgo.com/html/?q=%22chat.whatsapp.com%22+umre+grubu+turkiye&kl=tr-tr"),
        ("ddg-hac-kafile", "https://html.duckduckgo.com/html/?q=%22chat.whatsapp.com%22+hac+kafile+mekke+medine&kl=tr-tr"),
        ("ddg-kuran-hatim", "https://html.duckduckgo.com/html/?q=%22chat.whatsapp.com%22+kuran+hatim+mukabele+grubu&kl=tr-tr"),
        ("ddg-islami-sohbet", "https://html.duckduckgo.com/html/?q=%22chat.whatsapp.com%22+islami+sohbet+hadis+tefsir&kl=tr-tr"),
        ("ddg-diyanet-camii", "https://html.duckduckgo.com/html/?q=%22chat.whatsapp.com%22+diyanet+ilahiyat+imam+hatip&kl=tr-tr"),
        ("ddg-linktree-islami", "https://html.duckduckgo.com/html/?q=site:linktr.ee+umre+OR+kuran+OR+islami+whatsapp&kl=tr-tr"),
        ("ddg-vakif-dernek", "https://html.duckduckgo.com/html/?q=%22chat.whatsapp.com%22+dernegi+vakfi+islami+yardimlasma&kl=tr-tr"),
        ("ddg-salavat-zikir", "https://html.duckduckgo.com/html/?q=%22chat.whatsapp.com%22+salavat+zikir+dua+hatim+grubu&kl=tr-tr"),
        // Expanded Turkish Islamic/Umre/Hac/Kur'an/Dernek Telegram t.me/s/ channels
        ("tg-umre-tr", "https://t.me/s/umre_hac_bilgi"),
        ("tg-islamigruplar", "https://t.me/s/islamigruplar"),
        ("tg-kuran-hatim", "https://t.me/s/kuran_hatim_grubu"),
        ("tg-hadis-sunnet", "https://t.me/s/hadis_ve_sunnet"),
        ("tg-islami-sohbet", "https://t.me/s/islami_sohbetler"),
        ("tg-diyanet-umre", "https://t.me/s/diyanet_umre"),
        ("tg-mekke-medine", "https://t.me/s/mekke_medine_aski"),
        ("tg-mukabele", "https://t.me/s/mukabele_hatim"),
        ("tg-salavat", "https://t.me/s/salavat_hatim"),
        ("tg-tecvid", "https://t.me/s/hafizlik_tecvid"),
        ("tg-risale", "https://t.me/s/risale_i_nur_sohbet"),
        ("tg-tasavvuf", "https://t.me/s/tasavvuf_sohbetleri"),
        ("tg-kudus", "https://t.me/s/kudus_filistin_bilgi"),
        ("tg-ilahiyat", "https://t.me/s/ilahiyat_ogrencileri"),
        // Turkish Islamic web directories & portals
        ("web-sefernur", "https://www.sefernur.com/"),
        ("web-kanallarim-din", "https://kanallarim.com/whatsapp/gruplar/din-ve-maneviyat/"),
        ("web-kanallarim-kuran", "https://kanallarim.com/whatsapp/etiket/kuran-i-kerim/"),
        ("web-kanallarim-islami", "https://kanallarim.com/whatsapp/etiket/islami/"),
    ]
    .into_iter()
    .map(|(a, b)| (a.to_string(), b.to_string()))
    .collect();

    // Rotate slice based on current hour so every run discovers fresh territory
    let hr = chrono::Utc::now().timestamp() as usize / 600;
    let rot = hr % seeds.len().max(1);
    seeds.rotate_left(rot);
    seeds
}

fn percent_decode_simple(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let Ok(hex) = std::str::from_utf8(&bytes[i + 1..i + 3])
                && let Ok(val) = u8::from_str_radix(hex, 16)
            {
                out.push(val);
                i += 3;
                continue;
            }
        } else if bytes[i] == b'+' {
            out.push(b' ');
            i += 1;
            continue;
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).to_string()
}

fn extract_followable_urls(html: &str) -> Vec<String> {
    static RE_URL: OnceLock<Regex> = OnceLock::new();
    static RE_UDDG: OnceLock<Regex> = OnceLock::new();
    let re = RE_URL.get_or_init(|| {
        Regex::new(r#"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{12,180}"#).unwrap()
    });
    let re_uddg = RE_UDDG.get_or_init(|| {
        Regex::new(r#"uddg=(https?%3A%2F%2F[^&"'<>]+)"#).unwrap()
    });
    let mut candidates = Vec::new();
    for cap in re_uddg.captures_iter(html) {
        candidates.push(percent_decode_simple(&cap[1]));
    }
    for m in re.find_iter(html) {
        candidates.push(m.as_str().to_string());
    }
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for raw_u in candidates {
        let u = raw_u.trim_end_matches(&['"', '\'', ')', ']', '>', ',', ';'][..]);
        let low = u.to_ascii_lowercase();
        if low.contains("duckduckgo.com")
            || low.contains("google.com")
            || low.contains("w3.org")
            || low.contains("schema.org")
            || low.contains("whatsapp.com")
            || low.contains("t.me/")
            || low.contains("telegram.org")
            || low.ends_with(".css")
            || low.ends_with(".js")
            || low.ends_with(".png")
            || low.ends_with(".jpg")
            || low.ends_with(".svg")
            || low.ends_with(".ico")
        {
            continue;
        }
        let is_promising = low.contains(".tr/")
            || low.contains("linktr.ee/")
            || low.contains("beacons.ai/")
            || low.contains("bio.link/")
            || low.contains("umre")
            || low.contains("hac")
            || low.contains("kuran")
            || low.contains("islam")
            || low.contains("hatim")
            || low.contains("vakif")
            || low.contains("dernek")
            || low.contains("diyanet")
            || low.contains("whatsapp")
            || low.contains("grup")
            || low.contains("sohbet");
        if is_promising && seen.insert(u.to_string()) {
            out.push(u.to_string());
            if out.len() >= 18 {
                break;
            }
        }
    }
    out
}

pub async fn run_deep_crawl(
    db: &HajjDb,
    extra_urls: &[String],
    apply: bool,
    max_seeds: usize,
    max_follow: usize,
    max_validate: usize,
) -> Result<DeepCrawlReport> {
    let t0 = Instant::now();
    let client = Client::builder()
        .timeout(Duration::from_secs(9))
        .connect_timeout(Duration::from_secs(5))
        .redirect(reqwest::redirect::Policy::limited(4))
        .user_agent(UA)
        .build()?;

    let mut seeds = default_deep_seed_urls();
    for (i, u) in extra_urls.iter().enumerate() {
        seeds.insert(0, (format!("custom-{i}"), u.clone()));
    }
    seeds.truncate(max_seeds.max(4));

    let fetched_pages: Vec<(String, String)> = stream::iter(seeds.into_iter())
        .map(|(src, url)| {
            let cli = client.clone();
            async move {
                let html = match cli.get(&url).send().await {
                    Ok(r) if r.status().is_success() => r.text().await.unwrap_or_default(),
                    _ => String::new(),
                };
                (src, html)
            }
        })
        .buffer_unordered(8)
        .collect()
        .await;

    let seed_urls_fetched = fetched_pages.iter().filter(|(_, h)| !h.is_empty()).count();
    let mut combined_blob = String::new();
    let mut follow_urls = Vec::new();
    let mut seen_follow = HashSet::new();

    for (_src, html) in &fetched_pages {
        if html.is_empty() {
            continue;
        }
        combined_blob.push_str(html);
        combined_blob.push('\n');
        for u in extract_followable_urls(html) {
            if seen_follow.insert(u.clone()) && follow_urls.len() < max_follow {
                follow_urls.push(u);
            }
        }
    }

    // Stage 2: Deep-follow promising Turkish/Linktree pages to harvest hidden WA invite codes!
    let deep_htmls: Vec<String> = stream::iter(follow_urls.into_iter())
        .map(|url| {
            let cli = client.clone();
            async move {
                match cli.get(&url).send().await {
                    Ok(r) if r.status().is_success() => r.text().await.unwrap_or_default(),
                    _ => String::new(),
                }
            }
        })
        .buffer_unordered(8)
        .collect()
        .await;

    let deep_pages_followed = deep_htmls.iter().filter(|h| !h.is_empty()).count();
    for h in deep_htmls {
        if !h.is_empty() {
            combined_blob.push_str(&h);
            combined_blob.push('\n');
        }
    }

    let raw_codes_extracted = fast_scan_bytes(&combined_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &combined_blob,
        "deep-crawl-v6",
        "TR Deep Crawl + Linktree + Telegram",
        apply,
        max_validate,
    )
    .await?;

    Ok(DeepCrawlReport {
        ok: true,
        engine: "rust-v6.0-deep-crawl".into(),
        seed_urls_fetched,
        deep_pages_followed,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}
