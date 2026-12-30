//! HajjBot v8.0 APEX-OMNI-15X — Crate #39: `hajjbot-youtube-deep`
//!
//! 3-Layer Pure Rust Zero-Quota YouTube Innertube Miner:
//!   Layer 1: `/youtubei/v1/search` across 60+ Turkish Islamic/Kur'an/Hadis/Tefsir/Hoca/Umre/Hac/DHBT queries
//!   Layer 2: `/youtubei/v1/player` full descriptions + `channelId` discovery -> persistent `data/tr_youtube_channels.json`
//!   Layer 3: `/youtubei/v1/next` PINNED + TOP-40 COMMENTS extraction (via `continuationItemRenderer` token!)
//!            + Channel Snowball (`/youtubei/v1/browse` latest 15 videos from channels that yielded WA codes!)
//! All extracted `chat.whatsapp.com/` codes go straight into `hajjbot-smart-ingest` v8 (K-56 zero foreign!).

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
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const YT_SEARCH_URL: &str = "https://www.youtube.com/youtubei/v1/search?prettyPrint=false";
const YT_PLAYER_URL: &str = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false";
const YT_NEXT_URL: &str = "https://www.youtube.com/youtubei/v1/next?prettyPrint=false";
const YT_BROWSE_URL: &str = "https://www.youtube.com/youtubei/v1/browse?prettyPrint=false";
const CH_CACHE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\tr_youtube_channels.json";
const HOP_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hop_url_queue.jsonl";
const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct YtChannelEntry {
    pub channel_id: String,
    pub author: String,
    pub hits: u32,
    pub scans: u32,
    pub last_scanned: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct YoutubeDeepReport {
    pub ok: bool,
    pub engine: String,
    pub queries_run: Vec<String>,
    pub videos_discovered: usize,
    pub descriptions_fetched: usize,
    pub comment_threads_mined: usize,
    pub channel_snowball_videos: usize,
    pub known_tr_channels: usize,
    pub hop_urls_queued: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

pub fn youtube_60_tr_queries() -> Vec<(&'static str, &'static str, &'static str)> {
    let mut qs = vec![
        ("yt-umre-m", "\"chat.whatsapp.com\" umre türkiye", "EgIIBA%3D%3D"),
        ("yt-bireysel-umre", "bireysel umre whatsapp grubu 2026 OR 2027", "EgIIBA%3D%3D"),
        ("yt-hac-kafile", "\"chat.whatsapp.com\" hac mekke medine türkiye", "EgIIBA%3D%3D"),
        ("yt-kuran-calisma", "\"chat.whatsapp.com\" kuran çalışması OR kuran dersi", "EgIIBA%3D%3D"),
        ("yt-hatim-mukabele", "\"chat.whatsapp.com\" hatim OR mukabele OR cüz grubu", "EgIIBA%3D%3D"),
        ("yt-hadis-dersi", "\"chat.whatsapp.com\" hadis dersi OR sünnet türkiye", "EgIIBA%3D%3D"),
        ("yt-tefsir-dersi", "\"chat.whatsapp.com\" tefsir dersi OR meal türkiye", "EgIIBA%3D%3D"),
        ("yt-fikih-ilmihal", "\"chat.whatsapp.com\" fıkıh OR ilmihal OR fetva", "EgIIBA%3D%3D"),
        ("yt-islami-sohbet", "\"chat.whatsapp.com\" islami sohbet OR dini sohbet", "EgIIBA%3D%3D"),
        ("yt-dinimizi-ogren", "\"chat.whatsapp.com\" dinimizi öğreniyoruz OR siyer", "EgIIAw%3D%3D"),
        ("yt-dhbt-mbsts", "\"chat.whatsapp.com\" dhbt OR mbsts OR dkab OR ilahiyat", "EgIIBA%3D%3D"),
        ("yt-diyanet-sinav", "\"chat.whatsapp.com\" diyanet sınav OR mülakat", "EgIIBA%3D%3D"),
        ("yt-hafizlik-tecvid", "\"chat.whatsapp.com\" hafızlık OR tecvid OR whatshafız", "EgIIBA%3D%3D"),
        ("yt-dua-zikir", "\"chat.whatsapp.com\" dua grubu OR zikir OR salavat", "EgIIBA%3D%3D"),
        ("yt-esma-manevi", "\"chat.whatsapp.com\" esmaül hüsna OR manevi gelişim", "EgIIBA%3D%3D"),
        ("yt-tasavvuf-sohbet", "\"chat.whatsapp.com\" tasavvuf OR mevlana OR semerkand", "EgIIBA%3D%3D"),
        ("yt-risale-nur", "\"chat.whatsapp.com\" risale-i nur OR nur dersi", "EgIIBA%3D%3D"),
        ("yt-ismailaga-ehli", "\"chat.whatsapp.com\" ismailağa OR ehli sünnet", "EgIIBA%3D%3D"),
        ("yt-kudus-filistin", "\"chat.whatsapp.com\" kudüs OR filistin OR gazze", "EgIIBA%3D%3D"),
        ("yt-hanimlar-hatim", "\"chat.whatsapp.com\" hanımlar hatim OR bayanlar kuran", "EgIIBA%3D%3D"),
        ("yt-vakif-dernek", "\"chat.whatsapp.com\" islami vakıf OR dernek OR ihh", "EgIIBA%3D%3D"),
        ("yt-ramazan-namaz", "\"chat.whatsapp.com\" sabah namazı OR ramazan mukabele", "EgIIBA%3D%3D"),
        ("yt-arapca-kuran", "\"chat.whatsapp.com\" kur'an arapçası OR arapça dersi", "EgIIBA%3D%3D"),
        ("yt-imam-hatip", "\"chat.whatsapp.com\" imam hatip OR ilahiyat öğrencileri", "EgIIBA%3D%3D"),
        ("yt-islama-hizmet", "\"chat.whatsapp.com\" islama hizmet OR islam davası", "EgIIBA%3D%3D"),
        ("yt-kuran-all", "\"chat.whatsapp.com\" kur'an kursu türkiye", "EgIIBA%3D%3D"),
        ("yt-hadis-all", "\"chat.whatsapp.com\" hadis sohbeti türkiye", "EgIIBA%3D%3D"),
        ("yt-umre-rehber-all", "\"chat.whatsapp.com\" umre rehberi türkiye", "EgIIBA%3D%3D"),
        ("yt-hatim-all", "\"chat.whatsapp.com\" online hatim grubu", "EgIIAw%3D%3D"),
        ("yt-tefsir-all", "\"chat.whatsapp.com\" kur'an tefsiri whatsapp", "EgIIBA%3D%3D"),
        ("yt-sohbet-hoca", "whatsapp grubumuz açıklama islami sohbet OR kur'an dersi", "EgIIBA%3D%3D"),
        ("yt-linktr-islami", "linktr.ee islami sohbet OR kur'an OR umre OR hatim", "EgIIBA%3D%3D"),
        ("yt-beacons-islami", "beacons.ai islami OR kur'an OR umre OR hadis", "EgIIBA%3D%3D"),
        ("yt-wp-umre-2026", "umre whatsapp grubu linki açıklama 2026", "EgIIBA%3D%3D"),
        ("yt-wp-hatim-2026", "hatim whatsapp grubu linki açıklama", "EgIIAw%3D%3D"),
        ("yt-wp-hadis-2026", "hadis whatsapp grubu linki açıklama", "EgIIBA%3D%3D"),
        ("yt-wp-dhbt-2026", "dhbt whatsapp grubu linki açıklama", "EgIIBA%3D%3D"),
        ("yt-wp-tecvid-2026", "tecvid kur'an whatsapp grubu linki", "EgIIBA%3D%3D"),
        ("yt-wp-dua-2026", "dua kardeşliği whatsapp grubu linki", "EgIIBA%3D%3D"),
        ("yt-wp-siyer-2026", "siyer peygamber whatsapp grubu linki", "EgIIBA%3D%3D"),
        // K-93 & K-103 v11.0: 100% Freshness-Filtered Open-Chat & High-Yield TR Islamic YouTube Queries!
        ("yt-v10-cuz-paylasim", "\"chat.whatsapp.com\" cüz paylaşım OR hatim paylaşım", "EgIIAw%3D%3D"),
        ("yt-v10-online-hatim", "online hatim whatsapp grubu katıl açıklama", "EgIIAw%3D%3D"),
        ("yt-v10-umre-arkadas", "umre yol arkadaşı OR bireysel umre whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-aof-ilahiyat", "\"chat.whatsapp.com\" aöf ilahiyat OR ilitam OR öabt dkab", "EgIIBA%3D%3D"),
        ("yt-v10-dhbt-calisma", "dhbt çalışma grubu whatsapp linki 2026 OR 2027", "EgIIBA%3D%3D"),
        ("yt-v10-diyanet-mulakat", "diyanet mülakat whatsapp grubu linki", "EgIIBA%3D%3D"),
        ("yt-v10-kuran-okuma", "kur'an okuma grubu whatsapp linki açıklama", "EgIIAw%3D%3D"),
        ("yt-v10-tefsir-okuma", "tefsir okuma OR meal okuma whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-hadis-halkasi", "hadis halkası OR riyazüs salihin whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-sabah-namazi", "sabah namazı whatsapp grubu OR teheccüd grubu", "EgIIAw%3D%3D"),
        ("yt-v10-zikir-halkasi", "zikir halkası OR salavat zinciri whatsapp grubu", "EgIIAw%3D%3D"),
        ("yt-v10-hanimlar-sohbet", "hanımlar dini sohbet OR bayanlar hatim whatsapp grubu", "EgIIAw%3D%3D"),
        ("yt-v10-arapca-kuran2", "kur'an arapçası dersi whatsapp grubu linki", "EgIIBA%3D%3D"),
        ("yt-v10-osmanlica-ders", "osmanlıca dersi OR ilim meclisi whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-risale-okuma", "risale-i nur okuma grubu whatsapp linki", "EgIIBA%3D%3D"),
        ("yt-v10-tasavvuf-halka", "tasavvuf sohbeti OR manevi sohbet whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-ehli-sunnet", "ehli sünnet sohbet OR fetva whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-kudus-genclik", "kudüs bilinci OR mescid-i aksa whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-hafizlik-online", "online hafızlık OR whatshafız whatsapp grubu", "EgIIAw%3D%3D"),
        ("yt-v10-tecvid-online", "online tecvid dersi whatsapp grubu linki", "EgIIBA%3D%3D"),
        ("yt-v10-siyer-okuma", "siyer okuma grubu OR asr-ı saadet whatsapp", "EgIIBA%3D%3D"),
        ("yt-v10-dini-soru-cevap", "dini soru cevap OR ilmihal soru whatsapp grubu", "EgIIAw%3D%3D"),
        ("yt-v10-cami-genclik", "cami gençlik OR müftülük gençlik whatsapp grubu", "EgIIBA%3D%3D"),
        ("yt-v10-vakif-gonullu", "islami vakıf gönüllü OR hayır whatsapp grubu", "EgIIBA%3D%3D"),
    ];
    let slot = (Utc::now().timestamp() as usize / 480) % qs.len().max(1);
    qs.rotate_left(slot);
    qs
}

fn yt_ctx() -> Value {
    json!({
        "client": {
            "clientName": "WEB",
            "clientVersion": "2.20261201.00.00",
            "hl": "tr",
            "gl": "TR"
        }
    })
}

fn extract_video_ids(raw: &str) -> Vec<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r#""videoId":"([A-Za-z0-9_-]{11})""#).unwrap());
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for c in re.captures_iter(raw) {
        let v = c[1].to_string();
        if seen.insert(v.clone()) {
            out.push(v);
        }
    }
    out
}

fn extract_continuation_token(next_json: &Value) -> Option<String> {
    let contents = next_json
        .pointer("/contents/twoColumnWatchNextResults/results/results/contents")?
        .as_array()?;
    for item in contents {
        if let Some(arr) = item.pointer("/itemSectionRenderer/contents").and_then(|x| x.as_array()) {
            for el in arr {
                if let Some(tok) = el
                    .pointer("/continuationItemRenderer/continuationEndpoint/continuationCommand/token")
                    .and_then(|x| x.as_str())
                {
                    return Some(tok.to_string());
                }
            }
        }
    }
    None
}

fn extract_tr_bio_hops(text: &str) -> Vec<String> {
    static RE_U: OnceLock<Regex> = OnceLock::new();
    let re = RE_U.get_or_init(|| Regex::new(r#"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{12,180}"#).unwrap());
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for m in re.find_iter(text) {
        let u = m.as_str().trim_end_matches(&['"', '\'', ')', ']', '>', ',', '.'][..]);
        let low = u.to_ascii_lowercase();
        if low.contains("linktr.ee/")
            || low.contains("beacons.ai/")
            || low.contains("bio.link/")
            || low.contains("lnk.bio/")
            || low.contains("taplink.cc/")
            || low.contains("carrd.co/")
            || low.contains("bento.me/")
            || low.contains("whatsappgruplari.com/")
            || low.contains("sefernur.com/")
        {
            if seen.insert(u.to_string()) {
                out.push(u.to_string());
            }
        }
    }
    out
}

fn is_tr_islamic_yt_channel(author: &str, text: &str) -> bool {
    let combo = format!("{author} {text}").to_lowercase();
    let foreign_or_offtopic = [
        "boutique", "saree", "textile", "elampillai", "etemaad", "urdu", "hindi", "pakistan",
        "indonesia", "malaysia", "oyun geliştirici", "oyun gelistirici", "indie oyun",
        "kundalini", "yoga", "aile dizimi", "gaming", "minecraft", "pubg", "trading", "forex",
        "crypto", "investment", "kamileen", "umrah with",
    ];
    if foreign_or_offtopic.iter().any(|b| combo.contains(b)) {
        return false;
    }
    let tr_islamic = [
        "umre", "hac", "kur'an", "kuran", "hatim", "mukabele", "hadis", "tefsir", "fıkıh", "fikih",
        "diyanet", "ilahiyat", "dhbt", "mbsts", "dkab", "hafızlık", "hafizlik", "tecvid", "islami",
        "dini", "tasavvuf", "risale", "salavat", "zikir", "esma", "mekke", "medine", "ehlibeyt",
        "ehad", "siyer", "ilmihal", "imam hatip", "semerkand", "ismailağa", "ismailaga", "hoca",
        "sohbet", "namaz", "dua grubu", "kudüs", "kudus", "islama hizmet",
    ];
    let tr_hint = [
        "türkiye", "turkiye", "grubu", "dersi", "sohbet", "hoca", "derneği", "dernegi", "vakfı",
        "vakfi", "müftülüğü", "muftulugu", "kursu", "ü", "ö", "ş", "ğ", "ı", "ç",
    ];
    tr_islamic.iter().any(|k| combo.contains(k)) && tr_hint.iter().any(|t| combo.contains(t))
}

fn load_channels() -> HashMap<String, YtChannelEntry> {
    std::fs::read_to_string(CH_CACHE_PATH)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

fn save_channels(map: &HashMap<String, YtChannelEntry>) {
    if let Ok(txt) = serde_json::to_string_pretty(map) {
        let _ = std::fs::write(CH_CACHE_PATH, txt);
    }
}

fn append_hop_urls(urls: &[String], source: &str) -> usize {
    if urls.is_empty() {
        return 0;
    }
    let now = Utc::now().to_rfc3339();
    let mut n = 0usize;
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(HOP_PATH) {
        use std::io::Write;
        for u in urls {
            let line = json!({ "url": u, "source": source, "tr_score": 25, "queued_at": now });
            if writeln!(f, "{line}").is_ok() {
                n += 1;
            }
        }
    }
    n
}

async fn mine_video_comments(client: &Client, vid: &str) -> String {
    let body = json!({ "context": yt_ctx(), "videoId": vid });
    let Ok(r1) = client.post(YT_NEXT_URL).json(&body).send().await else {
        return String::new();
    };
    if !r1.status().is_success() {
        return String::new();
    }
    let Ok(j1) = r1.json::<Value>().await else {
        return String::new();
    };
    let Some(tok) = extract_continuation_token(&j1) else {
        return String::new();
    };
    let body2 = json!({ "context": yt_ctx(), "continuation": tok });
    match client.post(YT_NEXT_URL).json(&body2).send().await {
        Ok(r2) if r2.status().is_success() => r2.text().await.unwrap_or_default(),
        _ => String::new(),
    }
}

async fn snowball_channel_videos(client: &Client, channel_id: &str) -> Vec<String> {
    let body = json!({
        "context": yt_ctx(),
        "browseId": channel_id,
        "params": "EgZ2aWRlb3PyBgQKAjoA"
    });
    match client.post(YT_BROWSE_URL).json(&body).send().await {
        Ok(r) if r.status().is_success() => {
            let txt = r.text().await.unwrap_or_default();
            extract_video_ids(&txt).into_iter().take(12).collect()
        }
        _ => vec![],
    }
}

/// 3-Layer YouTube Deep Miner: Search + Descriptions + Pinned/Top Comments + Channel Snowball!
pub async fn run_youtube_deep(
    db: &HajjDb,
    apply: bool,
    max_queries: usize,
    max_videos: usize,
    max_comment_videos: usize,
    max_validate: usize,
) -> Result<YoutubeDeepReport> {
    let t0 = Instant::now();
    let client = Client::builder()
        .timeout(Duration::from_secs(11))
        .connect_timeout(Duration::from_secs(5))
        .user_agent(UA)
        .build()?;

    let mut qs = youtube_60_tr_queries();
    qs.truncate(max_queries.clamp(2, 10));
    let queries_run: Vec<String> = qs.iter().map(|(t, _, _)| t.to_string()).collect();

    // Layer 1: Search
    let search_raws: Vec<String> = stream::iter(qs.into_iter())
        .map(|(_tag, q, params)| {
            let cli = client.clone();
            async move {
                let mut body = json!({ "context": yt_ctx(), "query": q });
                if !params.is_empty() {
                    body["params"] = json!(params);
                }
                match cli.post(YT_SEARCH_URL).json(&body).send().await {
                    Ok(r) if r.status().is_success() => r.text().await.unwrap_or_default(),
                    _ => String::new(),
                }
            }
        })
        .buffer_unordered(5)
        .collect()
        .await;

    let mut raw_blob = String::new();
    let mut video_ids = Vec::new();
    let mut seen_vids = HashSet::new();
    for raw in &search_raws {
        for c in fast_scan_bytes(raw).group_codes {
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

    // Channel Snowball: K-76B + K-93 v10.0 — auto-prune secular/foreign channels, enforce 6-hour per-channel cooldown
    // (stops hammering the same 2 channels 58 times!), and snowball up to 4 cooled-down TR Islamic channels per turn!
    let mut ch_map = load_channels();
    ch_map.retain(|_, c| is_tr_islamic_yt_channel(&c.author, ""));
    let now_ts = Utc::now().timestamp();
    let mut eligible_chs: Vec<(u32, i64, String)> = ch_map
        .values()
        .filter_map(|c| {
            let last_ts = chrono::DateTime::parse_from_rfc3339(&c.last_scanned)
                .map(|d| d.timestamp())
                .unwrap_or(0);
            let age_sec = now_ts - last_ts;
            if c.scans == 0 || age_sec >= 21600 {
                Some((c.scans, last_ts, c.channel_id.clone()))
            } else {
                None
            }
        })
        .collect();
    // Unscanned (`scans == 0`) & oldest-scanned channels ALWAYS first!
    eligible_chs.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| a.1.cmp(&b.1)));
    let top_chs: Vec<String> = eligible_chs.into_iter().take(4).map(|(_, _, id)| id).collect();
    let mut channel_snowball_videos = 0usize;
    for ch_id in &top_chs {
        let extra = snowball_channel_videos(&client, ch_id).await;
        for vid in extra {
            if seen_vids.insert(vid.clone()) {
                video_ids.push(vid);
                channel_snowball_videos += 1;
            }
        }
        if let Some(e) = ch_map.get_mut(ch_id) {
            e.scans += 1;
            e.last_scanned = Utc::now().to_rfc3339();
        }
    }

    let videos_discovered = video_ids.len();
    video_ids.truncate(max_videos.clamp(6, 56));

    // Layer 2: Descriptions + channelId discovery
    let player_res: Vec<(String, String, String, String)> = stream::iter(video_ids.iter().cloned())
        .map(|vid| {
            let cli = client.clone();
            async move {
                let body = json!({ "context": yt_ctx(), "videoId": vid });
                match cli.post(YT_PLAYER_URL).json(&body).send().await {
                    Ok(r) if r.status().is_success() => {
                        if let Ok(v) = r.json::<Value>().await {
                            let title = v.pointer("/videoDetails/title").and_then(|x| x.as_str()).unwrap_or("").to_string();
                            let desc = v.pointer("/videoDetails/shortDescription").and_then(|x| x.as_str()).unwrap_or("").to_string();
                            let cid = v.pointer("/videoDetails/channelId").and_then(|x| x.as_str()).unwrap_or("").to_string();
                            let author = v.pointer("/videoDetails/author").and_then(|x| x.as_str()).unwrap_or("").to_string();
                            return (vid, format!("{title}\n{desc}"), cid, author);
                        }
                        (vid, String::new(), String::new(), String::new())
                    }
                    _ => (vid, String::new(), String::new(), String::new()),
                }
            }
        })
        .buffer_unordered(12)
        .collect()
        .await;

    let descriptions_fetched = player_res.iter().filter(|(_, d, _, _)| !d.is_empty()).count();
    let mut hop_urls = Vec::new();
    let mut seen_hops = HashSet::new();
    let mut comment_targets = Vec::new();

    for (vid, text, cid, author) in &player_res {
        // K-76B FIX: Only mine & snowball Turkish Islamic channels/videos (blocks Indian textile/boutique/game/yoga noise!)
        if !is_tr_islamic_yt_channel(author, text) {
            continue;
        }
        let codes = fast_scan_bytes(text).group_codes;
        // K-93 v10.0: Auto-harvest ANY verified pure Turkish Islamic channel (up to 150 channels!)
        // so `tr_youtube_channels.json` grows organically instead of starving at 2 channels!
        if !cid.is_empty() && is_tr_islamic_yt_channel(author, "") {
            let should_insert = ch_map.contains_key(cid) || ch_map.len() < 150;
            if should_insert {
                let entry = ch_map.entry(cid.clone()).or_insert(YtChannelEntry {
                    channel_id: cid.clone(),
                    author: author.clone(),
                    hits: 0,
                    scans: 0,
                    last_scanned: "2020-01-01T00:00:00Z".into(),
                });
                entry.hits += codes.len() as u32;
            }
        }
        raw_blob.push_str(text);
        raw_blob.push('\n');
        for u in extract_tr_bio_hops(text) {
            if seen_hops.insert(u.clone()) {
                hop_urls.push(u);
            }
        }
        // Prioritize videos mentioning Turkish Islamic terms for Layer 3 pinned-comment mining!
        let low = text.to_ascii_lowercase();
        if (low.contains("whatsapp") || low.contains("grup") || low.contains("umre") || low.contains("hatim") || low.contains("kuran") || low.contains("hadis"))
            && comment_targets.len() < max_comment_videos.clamp(2, 14)
        {
            comment_targets.push(vid.clone());
        }
    }

    // Layer 3: Pinned & Top-40 Comments via `/youtubei/v1/next` continuation!
    let comment_blobs: Vec<String> = stream::iter(comment_targets.into_iter())
        .map(|vid| {
            let cli = client.clone();
            async move { mine_video_comments(&cli, &vid).await }
        })
        .buffer_unordered(6)
        .collect()
        .await;

    let comment_threads_mined = comment_blobs.iter().filter(|b| !b.is_empty()).count();
    for cb in &comment_blobs {
        for c in fast_scan_bytes(cb).group_codes {
            raw_blob.push_str("https://chat.whatsapp.com/");
            raw_blob.push_str(&c);
            raw_blob.push('\n');
        }
        for u in extract_tr_bio_hops(cb) {
            if seen_hops.insert(u.clone()) {
                hop_urls.push(u);
            }
        }
    }

    if apply {
        save_channels(&ch_map);
    }
    let hop_urls_queued = if apply {
        append_hop_urls(&hop_urls, "youtube-deep-v8")
    } else {
        hop_urls.len()
    };

    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "youtube-deep-v8",
        &format!("v8 3-Layer YouTube ({comment_threads_mined} comments, {channel_snowball_videos} ch-vids)"),
        apply,
        max_validate,
    )
    .await?;

    Ok(YoutubeDeepReport {
        ok: true,
        engine: "rust-v10.0-youtube-3layer-deep".into(),
        queries_run,
        videos_discovered,
        descriptions_fetched,
        comment_threads_mined,
        channel_snowball_videos,
        known_tr_channels: ch_map.len(),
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
    fn has_40_plus_tr_queries_and_parses_continuation_token() {
        assert!(youtube_60_tr_queries().len() >= 40);
        let sample = json!({
            "contents": {
                "twoColumnWatchNextResults": {
                    "results": {
                        "results": {
                            "contents": [{
                                "itemSectionRenderer": {
                                    "contents": [{
                                        "continuationItemRenderer": {
                                            "continuationEndpoint": {
                                                "continuationCommand": { "token": "TOK_ABC_123" }
                                            }
                                        }
                                    }]
                                }
                            }]
                        }
                    }
                }
            }
        });
        assert_eq!(extract_continuation_token(&sample).as_deref(), Some("TOK_ABC_123"));
    }
}
