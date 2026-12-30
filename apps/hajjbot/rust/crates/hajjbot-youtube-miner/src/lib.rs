//! HajjBot v7.0 HYDRA-10X — Crate #35: `hajjbot-youtube-miner`
//!
//! Zero-API-Key, Zero-Quota, Zero-Browser Pure Rust YouTube Innertube Miner (`/youtubei/v1/search` + `/player`):
//! - Searches 15 Turkish Islamic / Dini / Kur'an / Hadis / Tefsir / Hatim / Mukabele / Dua / Zikir /
//!   Diyanet / İlahiyat / DHBT / Tasavvuf / Kudüs / Hac / Umre waves with week/month freshness filters!
//! - Extracts full `videoDetails.shortDescription` concurrently (12 workers)
//! - Sends `chat.whatsapp.com/` codes straight to `hajjbot-smart-ingest` v7
//! - Pushes discovered `linktr.ee` / `beacons.ai` / `bio.link` / `.tr` bio links to `data/hop_url_queue.jsonl`!

use anyhow::Result;
use chrono::Utc;
use futures_util::stream::{self, StreamExt};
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

const YT_SEARCH_URL: &str = "https://www.youtube.com/youtubei/v1/search?prettyPrint=false";
const YT_PLAYER_URL: &str = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false";
const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct YoutubeMineReport {
    pub ok: bool,
    pub engine: String,
    pub queries_run: Vec<String>,
    pub videos_discovered: usize,
    pub descriptions_fetched: usize,
    pub hop_urls_queued: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

/// 15-Category Turkish Islamic / Dini / Kur'an / Hadis / Hac / Umre YouTube Innertube queries
pub fn youtube_tr_queries() -> Vec<(&'static str, &'static str, &'static str)> {
    // (tag, query, freshness_params: EgIIAw%3D%3D = this week, EgIIBA%3D%3D = this month, "" = relevance)
    let mut qs = vec![
        ("yt-umre-bireysel", "\"chat.whatsapp.com\" umre OR \"bireysel umre\" türkiye", "EgIIBA%3D%3D"),
        ("yt-hac-kafile", "\"chat.whatsapp.com\" hac OR mekke OR medine türkiye", "EgIIBA%3D%3D"),
        ("yt-kuran-hatim", "\"chat.whatsapp.com\" kuran OR hatim OR mukabele grubu", "EgIIBA%3D%3D"),
        ("yt-hadis-tefsir", "\"chat.whatsapp.com\" hadis OR tefsir OR fıkıh dersi", "EgIIBA%3D%3D"),
        ("yt-islami-sohbet", "\"chat.whatsapp.com\" \"islami sohbet\" OR \"dini sohbet\"", "EgIIBA%3D%3D"),
        ("yt-dinimizi-ogren", "\"chat.whatsapp.com\" dinimizi OR ilmihal OR siyer", "EgIIAw%3D%3D"),
        ("yt-dhbt-ilahiyat", "\"chat.whatsapp.com\" dhbt OR mbsts OR ilahiyat OR diyanet", "EgIIBA%3D%3D"),
        ("yt-hafizlik-tecvid", "\"chat.whatsapp.com\" hafızlık OR tecvid OR \"kur'an kursu\"", "EgIIBA%3D%3D"),
        ("yt-dua-zikir-salavat", "\"chat.whatsapp.com\" dua OR zikir OR salavat OR esma grubu", "EgIIBA%3D%3D"),
        ("yt-tasavvuf-risale", "\"chat.whatsapp.com\" risale OR tasavvuf OR semerkand OR ismailağa", "EgIIBA%3D%3D"),
        ("yt-kudus-filistin", "\"chat.whatsapp.com\" kudüs OR filistin OR gazze", "EgIIBA%3D%3D"),
        ("yt-umre-wp-text", "bireysel umre whatsapp grubu 2026 OR 2027", "EgIIBA%3D%3D"),
        ("yt-hatim-wp-text", "hatim mukabele whatsapp grubu kur'an", "EgIIAw%3D%3D"),
        ("yt-sohbet-wp-text", "islami sohbet hadis tefsir whatsapp grubu", "EgIIAw%3D%3D"),
        ("yt-dhbt-wp-text", "dhbt mbsts diyanet ilahiyat whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-linktree-islami", "linktr.ee umre OR kuran OR hadis OR islami sohbet", "EgIIBA%3D%3D"),
        ("yt-umre-all", "\"chat.whatsapp.com\" umre türkiye", ""),
        ("yt-hadis-all", "\"chat.whatsapp.com\" hadis dersi türkiye", ""),
        ("yt-kuran-all", "\"chat.whatsapp.com\" kur'an dersi türkiye", ""),
        ("yt-diyanet-all", "\"chat.whatsapp.com\" diyanet OR ilahiyat türkiye", ""),
        ("yt-hatim-all", "\"chat.whatsapp.com\" hatim OR mukabele türkiye", ""),
        ("yt-sohbet-all", "\"chat.whatsapp.com\" islami sohbet türkiye", ""),
        ("yt-dua-all", "\"chat.whatsapp.com\" dua grubu OR zikir türkiye", ""),
        ("yt-tefsir-all", "\"chat.whatsapp.com\" tefsir OR fıkıh türkiye", ""),
        ("yt-hafiz-all", "\"chat.whatsapp.com\" hafızlık OR tecvid türkiye", ""),
        ("yt-risale-all", "\"chat.whatsapp.com\" risale OR tasavvuf türkiye", ""),
        ("yt-salavat-all", "\"chat.whatsapp.com\" salavat OR esma türkiye", ""),
        ("yt-dhbt-all", "\"chat.whatsapp.com\" dhbt OR mbsts türkiye", ""),
    ];
    let slot = (Utc::now().timestamp() as usize / 600) % qs.len().max(1);
    qs.rotate_left(slot);
    qs
}

fn extract_video_ids(raw_json: &str) -> Vec<String> {
    static RE_VID: OnceLock<Regex> = OnceLock::new();
    let re = RE_VID.get_or_init(|| Regex::new(r#""videoId":"([A-Za-z0-9_-]{11})""#).unwrap());
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for cap in re.captures_iter(raw_json) {
        let v = cap[1].to_string();
        if seen.insert(v.clone()) {
            out.push(v);
        }
    }
    out
}

fn extract_hop_urls(text: &str) -> Vec<String> {
    static RE_URL: OnceLock<Regex> = OnceLock::new();
    let re = RE_URL.get_or_init(|| Regex::new(r#"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{12,180}"#).unwrap());
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for m in re.find_iter(text) {
        let u = m.as_str().trim_end_matches(&['"', '\'', ')', ']', '>', ',', '.'][..]);
        let low = u.to_ascii_lowercase();
        if low.contains("linktr.ee/")
            || low.contains("beacons.ai/")
            || low.contains("bio.link/")
            || low.contains("bento.me/")
            || low.contains("taplink.cc/")
            || low.contains("whatsappgruplari.com/")
            || low.contains("grupbul.com/")
            || (low.contains(".tr/") && !low.contains("google.com"))
        {
            if seen.insert(u.to_string()) {
                out.push(u.to_string());
            }
        }
    }
    out
}

fn append_hop_urls(urls: &[String], source: &str) -> usize {
    if urls.is_empty() {
        return 0;
    }
    let path = std::path::Path::new(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hop_url_queue.jsonl");
    let now = Utc::now().to_rfc3339();
    let mut written = 0usize;
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
        use std::io::Write;
        for u in urls {
            let line = json!({ "url": u, "source": source, "queued_at": now });
            if writeln!(f, "{line}").is_ok() {
                written += 1;
            }
        }
    }
    written
}

fn yt_context() -> Value {
    json!({
        "client": {
            "clientName": "WEB",
            "clientVersion": "2.20261201.00.00",
            "hl": "tr",
            "gl": "TR"
        }
    })
}

pub async fn run_youtube_mine(
    db: &HajjDb,
    apply: bool,
    max_queries: usize,
    max_videos: usize,
    max_validate: usize,
) -> Result<YoutubeMineReport> {
    let t0 = Instant::now();
    let client = Client::builder()
        .timeout(Duration::from_secs(11))
        .connect_timeout(Duration::from_secs(5))
        .user_agent(UA)
        .build()?;

    let mut qs = youtube_tr_queries();
    qs.truncate(max_queries.clamp(2, 10));
    let queries_run: Vec<String> = qs.iter().map(|(t, _, _)| t.to_string()).collect();

    let search_results: Vec<String> = stream::iter(qs.into_iter())
        .map(|(_tag, q, params)| {
            let cli = client.clone();
            async move {
                let mut body = json!({ "context": yt_context(), "query": q });
                if !params.is_empty() {
                    body["params"] = json!(params);
                }
                match cli.post(YT_SEARCH_URL).json(&body).send().await {
                    Ok(r) if r.status().is_success() => r.text().await.unwrap_or_default(),
                    _ => String::new(),
                }
            }
        })
        .buffer_unordered(4)
        .collect()
        .await;

    let mut raw_blob = String::new();
    let mut video_ids = Vec::new();
    let mut seen_vids = HashSet::new();
    for raw in &search_results {
        if raw.is_empty() {
            continue;
        }
        let scan = fast_scan_bytes(raw);
        for c in scan.group_codes {
            raw_blob.push_str("https://chat.whatsapp.com/");
            raw_blob.push_str(&c);
            raw_blob.push('\n');
        }
        for vid in extract_video_ids(raw) {
            if seen_vids.insert(vid.clone()) {
                video_ids.push(vid);
            }
        }
    }

    let videos_discovered = video_ids.len();
    video_ids.truncate(max_videos.clamp(6, 48));

    let descs: Vec<String> = stream::iter(video_ids.into_iter())
        .map(|vid| {
            let cli = client.clone();
            async move {
                let body = json!({ "context": yt_context(), "videoId": vid });
                match cli.post(YT_PLAYER_URL).json(&body).send().await {
                    Ok(r) if r.status().is_success() => {
                        if let Ok(v) = r.json::<Value>().await {
                            let title = v.pointer("/videoDetails/title").and_then(|x| x.as_str()).unwrap_or("");
                            let desc = v.pointer("/videoDetails/shortDescription").and_then(|x| x.as_str()).unwrap_or("");
                            if !desc.is_empty() {
                                return format!("{title}\n{desc}\n");
                            }
                        }
                        String::new()
                    }
                    _ => String::new(),
                }
            }
        })
        .buffer_unordered(12)
        .collect()
        .await;

    let descriptions_fetched = descs.iter().filter(|d| !d.is_empty()).count();
    let mut hop_urls = Vec::new();
    let mut seen_hops = HashSet::new();
    for d in &descs {
        raw_blob.push_str(d);
        for u in extract_hop_urls(d) {
            if seen_hops.insert(u.clone()) {
                hop_urls.push(u);
            }
        }
    }
    let hop_urls_queued = if apply {
        append_hop_urls(&hop_urls, "youtube-miner-v7")
    } else {
        hop_urls.len()
    };

    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "youtube-innertube-v7",
        &format!("v7 YouTube TR ({})", queries_run.join(",")),
        apply,
        max_validate,
    )
    .await?;

    Ok(YoutubeMineReport {
        ok: true,
        engine: "rust-v7.0-youtube-innertube".into(),
        queries_run,
        videos_discovered,
        descriptions_fetched,
        hop_urls_queued,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_video_ids_and_bio_hops() {
        let j = r#"{"videoId":"2bAU0tNYWP4"},{"videoId":"1J0xoXd74yE"}"#;
        assert_eq!(extract_video_ids(j).len(), 2);
        let hops = extract_hop_urls("Grubumuz: https://linktr.ee/umrehocam ve https://beacons.ai/hatim");
        assert_eq!(hops.len(), 2);
    }
}
