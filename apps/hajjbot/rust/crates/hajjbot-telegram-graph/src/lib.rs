//! HajjBot v7.0 HYDRA-10X — Crate #36: `hajjbot-telegram-graph`
//!
//! 100+ Turkish Islamic / Dini / Kur'an / Hadis / DHBT / İlahiyat / Umre / Hac Telegram `t.me/s/`
//! Snowball BFS Graph Scraper:
//! - Maintains persistent channel catalog & incremental `last_msg_id` cursor (`data/tr_telegram_channels.json`)
//! - Discovers new Turkish Islamic `t.me/{channel}` references recursively from scanned messages!
//! - Extracts `chat.whatsapp.com/` invite codes AND feeds `linktr.ee`/`beacons.ai` bio links to `hop_url_queue.jsonl`
//! - Pipes all invite codes directly through `hajjbot-smart-ingest` v7 (zero garbage!)

use anyhow::Result;
use futures_util::stream::{self, StreamExt};
use hajjbot_db::HajjDb;
use hajjbot_parse::fast_scan_bytes;
use hajjbot_smart_ingest::{SmartIngestReport, smart_ingest_text};
use regex::Regex;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::path::Path;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const GRAPH_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\tr_telegram_channels.json";
const HOP_QUEUE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hop_url_queue.jsonl";
const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";

fn extract_tg_bio_hops(html: &str) -> Vec<String> {
    static RE_URL: OnceLock<Regex> = OnceLock::new();
    let re = RE_URL.get_or_init(|| Regex::new(r#"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{12,180}"#).unwrap());
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for m in re.find_iter(html) {
        let u = m.as_str().trim_end_matches(&['"', '\'', ')', ']', '>', ',', ';'][..]);
        let low = u.to_ascii_lowercase();
        if (low.contains("linktr.ee/")
            || low.contains("beacons.ai/")
            || low.contains("bio.link/")
            || low.contains("lnk.bio/")
            || low.contains("taplink.cc/")
            || low.contains("whatsappgruplari.")
            || low.contains("sefernur.com/"))
            && seen.insert(u.to_string())
        {
            out.push(u.to_string());
            if out.len() >= 10 {
                break;
            }
        }
    }
    out
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TgChannelNode {
    pub handle: String,
    pub scans: u32,
    pub hits: u32,
    pub last_msg_id: u64,
    pub alive: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct TgGraphState {
    pub offset: usize,
    pub channels: HashMap<String, TgChannelNode>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TelegramMineReport {
    pub ok: bool,
    pub engine: String,
    pub total_known_channels: usize,
    pub channels_scanned: usize,
    pub channels_alive: usize,
    pub new_channels_discovered: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

pub fn default_seed_channels() -> Vec<&'static str> {
    vec![
        // Official / Institutional / Diyanet / Umre / Hac
        "diyanettv", "diyanet", "diyanethaber", "turkiyediyanetvakfi", "hacveumrehizmetleri",
        "umre_hac_bilgi", "diyanet_umre", "bireyselumre", "umrerehberi", "umre2026", "umre2027",
        "mekke_medine", "mekke_medine_aski", "kutsaltopraklar", "kabeaski", "hicazyolculugu",
        // Kur'an / Hatim / Mukabele / Hafızlık / Tecvid
        "kuran_hatim_grubu", "mukabele_hatim", "salavat_hatim", "hafizlik_tecvid", "kurankerim",
        "kuranmeali", "kuranikerim", "gunlukayet", "ayetvehadis", "hatimgrubu", "hatimhalkasi",
        "whatshafiz", "hafizlik", "tecviddersleri", "kurankursu",
        // Hadis / Tefsir / Fıkıh / Siyer / İlmihal
        "hadis_ve_sunnet", "gunlukhadis", "hadisiserif", "riyazussalihin", "tefsirdersleri",
        "fikihdersleri", "ilmihal", "sorularlaislamiyet", "islamveihsan", "islamvemedya",
        "siyerinebi", "peygambersevdalilari", "ehlisunnet", "ehlisunnetvelcemaat",
        // İslami Sohbet / Dua / Zikir / Esma / Tasavvuf / Risale
        "islamigruplar", "islami_sohbetler", "dinisohbet", "duagrubu", "duakardesligi",
        "zikirhalkasi", "esmaulhusna", "risale_i_nur_sohbet", "risaleinur", "tasavvuf_sohbetleri",
        "semerkand", "ismailaganet", "ismailaga", "mahmudefendihz", "osmannuritopbas",
        "nureddinyildiz", "ihsansenocak", "keremonder", "halilkonakci", "hayatiinanc",
        // DHBT / MBSTS / DKAB / İlahiyat / İmam Hatip
        "dhbt", "dhbt2026", "dhbtgrubu", "mbsts", "dkab", "ilahiyat_ogrencileri", "aofilahiyat",
        "onlineilahiyat", "diyanetsinav", "imamhatip", "arapcadestek", "arapcadersleri",
        // Vakıf / Dernek / Gençlik / Kudüs / Filistin / Hayır
        "ihhinsaniyardim", "tugvatr", "ensarvakfi", "agdgenclik", "kudus_filistin_bilgi",
        "kudusbilinci", "filistindayanisma", "mescidiaksa", "gazzegundemi", "islamipaylasimlar",
        "dinibilgiler", "islamiyet", "muslumanlar", "islamkitaplari", "dini_paylasimlar",
        "namazvakti", "sabahnamazi", "ramazanayi", "cumasohbeti", "hikmetlisozler",
        "whatsappgruplari", "islamiwhatsapp", "trwhatsappgruplari", "dinigruplar",
        // K-84B v9.5 Fresh TR Islamic / Umre / DHBT / Hatim / Tasavvuf Telegram Seeds
        "diyanetisleri", "diyanetgenclik", "kuranhalkasi", "onlinehatim", "hanimlarhatim",
        "dhbthazirlik", "mbstshazirlik", "dkabdersleri", "imamhatipgenclik", "umrehizmeti",
        "mekkemedinecanli", "islamisohbetgrubu", "tecvidvekurandersleri", "risaleinurdersi",
        "ehadgenelmerkez",
    ]
}

fn load_graph() -> TgGraphState {
    let mut state: TgGraphState = std::fs::read_to_string(GRAPH_PATH)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    for ch in default_seed_channels() {
        let key = ch.to_ascii_lowercase();
        state.channels.entry(key.clone()).or_insert(TgChannelNode {
            handle: key,
            scans: 0,
            hits: 0,
            last_msg_id: 0,
            alive: true,
        });
    }
    state
}

fn save_graph(state: &TgGraphState) {
    if let Ok(txt) = serde_json::to_string_pretty(state) {
        let _ = std::fs::write(GRAPH_PATH, txt);
    }
}

fn is_promising_tr_tg_handle(h: &str) -> bool {
    let low = h.to_ascii_lowercase();
    if low.len() < 4 || low.len() > 36 || matches!(low.as_str(), "share" | "addstickers" | "proxy" | "joinchat" | "iv" | "s" | "c") {
        return false;
    }
    for kw in [
        "islam", "din", "kuran", "hatim", "mukabele", "hadis", "tefsir", "fikih", "siyer",
        "dua", "zikir", "salavat", "esma", "umre", "hac", "mekke", "medine", "kabe", "diyanet",
        "ilahiyat", "imam", "dhbt", "mbsts", "dkab", "hafiz", "tecvid", "namaz", "ramazan",
        "tasavvuf", "risale", "semerkand", "ismailaga", "ehlisunnet", "kudus", "filistin",
        "gazze", "aksa", "ayet", "sure", "sohbet", "vakif", "dernek", "ihh", "tugva", "agd",
        "whatsapp", "grup", "hoca", "cami", "ilmihal", "fetva", "peygamber", "sahabe",
    ] {
        if low.contains(kw) {
            return true;
        }
    }
    false
}

fn extract_new_tg_handles(html: &str) -> Vec<String> {
    static RE_TG: OnceLock<Regex> = OnceLock::new();
    let re = RE_TG.get_or_init(|| Regex::new(r#"(?i)t\.me/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,32})"#).unwrap());
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for cap in re.captures_iter(html) {
        let h = cap[1].to_ascii_lowercase();
        if is_promising_tr_tg_handle(&h) && seen.insert(h.clone()) {
            out.push(h);
        }
    }
    out
}

fn extract_max_msg_id(html: &str) -> u64 {
    static RE_POST: OnceLock<Regex> = OnceLock::new();
    let re = RE_POST.get_or_init(|| Regex::new(r#"data-post="[^"/]+/(\d+)""#).unwrap());
    re.captures_iter(html)
        .filter_map(|c| c[1].parse::<u64>().ok())
        .max()
        .unwrap_or(0)
}

fn extract_min_msg_id(html: &str) -> u64 {
    static RE_POST_MIN: OnceLock<Regex> = OnceLock::new();
    let re = RE_POST_MIN.get_or_init(|| Regex::new(r#"data-post="[^"/]+/(\d+)""#).unwrap());
    re.captures_iter(html)
        .filter_map(|c| c[1].parse::<u64>().ok())
        .min()
        .unwrap_or(0)
}

fn extract_channel_bio(html: &str) -> String {
    static RE_BIO: OnceLock<Regex> = OnceLock::new();
    let re = RE_BIO.get_or_init(|| {
        Regex::new(r#"(?is)class="tgme_channel_info_description"[^>]*>(.*?)</div>"#).unwrap()
    });
    re.captures(html)
        .map(|c| c[1].to_string())
        .unwrap_or_default()
}

pub async fn run_telegram_mine(
    db: &HajjDb,
    apply: bool,
    batch_size: usize,
    max_validate: usize,
) -> Result<TelegramMineReport> {
    let t0 = Instant::now();
    let mut state = load_graph();

    // K-102 v11.0 PHOENIX: Immediately prune dead Telegram channels (`alive == false && scans >= 1`)
    // so 100% of bandwidth focuses on live TR channels!
    state.channels.retain(|_, n| n.alive || n.scans < 1);

    // K-93B v10.0: Prioritize unscanned (`scans == 0`) fresh channels FIRST, then high-hit, then least-scanned!
    let mut nodes_sorted: Vec<(bool, u32, u32, String)> = state
        .channels
        .values()
        .map(|n| (n.scans == 0, n.hits, n.scans, n.handle.clone()))
        .collect();
    nodes_sorted.sort_by(|a, b| {
        b.0.cmp(&a.0)
            .then_with(|| b.1.cmp(&a.1))
            .then_with(|| a.2.cmp(&b.2))
            .then_with(|| a.3.cmp(&b.3))
    });
    let handles: Vec<String> = nodes_sorted.into_iter().map(|(_, _, _, h)| h).collect();
    let total_known = state.channels.len();
    let take = batch_size.clamp(8, 36).min(handles.len());
    let selected: Vec<String> = handles.into_iter().take(take).collect();
    state.offset = (state.offset + take) % total_known.max(1);

    let client = Client::builder()
        .timeout(Duration::from_secs(9))
        .connect_timeout(Duration::from_secs(4))
        .user_agent(UA)
        .build()?;

    let fetched: Vec<(String, String)> = stream::iter(selected.into_iter())
        .map(|h| {
            let cli = client.clone();
            async move {
                let url = format!("https://t.me/s/{h}");
                let html = match cli.get(&url).send().await {
                    Ok(r) if r.status().is_success() => r.text().await.unwrap_or_default(),
                    _ => String::new(),
                };
                (h, html)
            }
        })
        .buffer_unordered(12)
        .collect()
        .await;

    let channels_scanned = fetched.len();
    let mut channels_alive = 0usize;
    let mut new_channels_discovered = 0usize;
    let mut raw_blob = String::new();

    let mut deep_archive_targets: Vec<(String, u64)> = Vec::new();
    for (h, html) in &fetched {
        let is_alive = html.contains("tgme_widget_message");
        if is_alive {
            channels_alive += 1;
        }
        let max_id = extract_max_msg_id(html);
        let min_id = extract_min_msg_id(html);
        let bio_html = extract_channel_bio(html);
        let scan = fast_scan_bytes(html);
        let bio_scan = fast_scan_bytes(&bio_html);
        let hit_cnt = (scan.group_codes.len() + bio_scan.group_codes.len()) as u32;
        for c in scan.group_codes.into_iter().chain(bio_scan.group_codes.into_iter()) {
            raw_blob.push_str("https://chat.whatsapp.com/");
            raw_blob.push_str(&c);
            raw_blob.push('\n');
        }
        if is_alive && hit_cnt == 0 && min_id > 5 && deep_archive_targets.len() < 6 {
            deep_archive_targets.push((h.clone(), min_id));
        }
        if let Some(node) = state.channels.get_mut(h) {
            node.scans += 1;
            node.hits += hit_cnt;
            node.alive = is_alive;
            if max_id > node.last_msg_id {
                node.last_msg_id = max_id;
            }
        }
        if is_alive {
            // K-102 v11.0: Extract bio-hub/directory URLs from BOTH posts and `tgme_channel_info_description`!
            let mut bio_hops = extract_tg_bio_hops(html);
            for bh in extract_tg_bio_hops(&bio_html) {
                if !bio_hops.contains(&bh) {
                    bio_hops.push(bh);
                }
            }
            if apply && !bio_hops.is_empty() {
                if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(HOP_QUEUE_PATH) {
                    use std::io::Write;
                    let now_s = chrono::Utc::now().to_rfc3339();
                    for bu in bio_hops {
                        let line = serde_json::json!({"url": bu, "source": format!("telegram-2hop:{h}"), "queued_at": now_s});
                        let _ = writeln!(f, "{line}");
                    }
                }
            }
            for nh in extract_new_tg_handles(html) {
                if !state.channels.contains_key(&nh) && state.channels.len() < 600 {
                    state.channels.insert(
                        nh.clone(),
                        TgChannelNode {
                            handle: nh,
                            scans: 0,
                            hits: 0,
                            last_msg_id: 0,
                            alive: true,
                        },
                    );
                    new_channels_discovered += 1;
                }
            }
        }
    }

    // K-102 v11.0 PHOENIX: Deep archive 1-page pagination (`?before=<min_msg_id>`) for alive channels with 0 hits on page 1!
    if !deep_archive_targets.is_empty() {
        let deep_pages: Vec<(String, String)> = stream::iter(deep_archive_targets.into_iter())
            .map(|(h, before_id)| {
                let cli = client.clone();
                async move {
                    let url = format!("https://t.me/s/{h}?before={before_id}");
                    let html = match cli.get(&url).send().await {
                        Ok(r) if r.status().is_success() => r.text().await.unwrap_or_default(),
                        _ => String::new(),
                    };
                    (h, html)
                }
            })
            .buffer_unordered(6)
            .collect()
            .await;
        for (h, dhtml) in deep_pages {
            if dhtml.is_empty() {
                continue;
            }
            let dscan = fast_scan_bytes(&dhtml);
            let dhits = dscan.group_codes.len() as u32;
            for c in dscan.group_codes {
                raw_blob.push_str("https://chat.whatsapp.com/");
                raw_blob.push_str(&c);
                raw_blob.push('\n');
            }
            if dhits > 0
                && let Some(node) = state.channels.get_mut(&h)
            {
                node.hits += dhits;
            }
        }
    }

    if apply {
        save_graph(&state);
    }

    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "telegram-graph-v11",
        &format!("v11 TR Telegram Deep Bio+Archive ({channels_alive}/{channels_scanned} alive)"),
        apply,
        max_validate,
    )
    .await?;

    let _ = Path::new(GRAPH_PATH);
    Ok(TelegramMineReport {
        ok: true,
        engine: "rust-v11.0-telegram-deep-archive".into(),
        total_known_channels: total_known.max(state.channels.len()),
        channels_scanned,
        channels_alive,
        new_channels_discovered,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn seeds_and_discovers_tr_telegram_channels() {
        assert!(default_seed_channels().len() >= 90);
        let found = extract_new_tg_handles("Yeni kanal: https://t.me/kuran_tefsir_dersleri ve https://t.me/share");
        assert_eq!(found, vec!["kuran_tefsir_dersleri".to_string()]);
    }
}
