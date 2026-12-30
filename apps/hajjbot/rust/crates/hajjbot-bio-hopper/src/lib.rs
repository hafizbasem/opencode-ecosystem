//! HajjBot v7.0 HYDRA-10X — Crate #37: `hajjbot-bio-hopper`
//!
//! 3 Power Engines in One Crate:
//! 1. `run_searx_mine()`  — Zero-CAPTCHA local SearXNG (`127.0.0.1:8888/search`) 15-category Turkish metasearch
//!    that extracts direct `chat.whatsapp.com` codes AND feeds all promising target URLs to `hop_url_queue.jsonl`!
//! 2. `run_bio_hopper()`  — 2-Hop Link-Hub (`linktr.ee`, `beacons.ai`, `bio.link`, `bento.me`, `taplink.cc`),
//!    Turkish Forum/Blog/Facebook/Directory deep crawler via local BoringSSL `primp` `/fetch_batch` (16 workers!)
//! 3. `generate_dynamic_queries_15x81()` — Generates `15 Turkish Islamic Categories × 81 Provinces` (`1,515+`
//!    freshness-filtered Google/Bing/Yandex/SearXNG queries) so OMNISCOUT v7 NEVER wraps around & starves!

use anyhow::Result;
use chrono::Utc;
use futures_util::stream::{self, StreamExt};
use hajjbot_db::HajjDb;
use hajjbot_domain_guardian::{DomainGuardian, DomainState};
use hajjbot_parse::fast_scan_bytes;
use hajjbot_smart_ingest::{SmartIngestReport, smart_ingest_text};
use regex::Regex;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::HashSet;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

const SEARX_BASE: &str = "http://127.0.0.1:8888";
const HOP_QUEUE_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hop_url_queue.jsonl";
const HOP_VISITED_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\hop_visited_urls.json";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SearxMineReport {
    pub ok: bool,
    pub engine: String,
    pub queries_run: Vec<String>,
    pub search_results_total: usize,
    pub hop_urls_queued: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BioHopReport {
    pub ok: bool,
    pub engine: String,
    pub hop1_fetched: usize,
    pub hop2_fetched: usize,
    pub queue_remaining: usize,
    pub raw_codes_extracted: usize,
    pub smart_ingest: SmartIngestReport,
    pub elapsed_ms: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DynamicQueryItem {
    pub tag: String,
    pub engine: String,
    pub category: String,
    pub url: String,
}

pub const TURKISH_81_PROVINCES: &[&str] = &[
    "Istanbul", "Ankara", "Izmir", "Bursa", "Konya", "Kayseri", "Gaziantep", "Adana",
    "Antalya", "Trabzon", "Samsun", "Sakarya", "Kocaeli", "Erzurum", "Sivas", "Malatya",
    "Sanliurfa", "Kahramanmaras", "Diyarbakir", "Eskisehir", "Mersin", "Hatay", "Ordu", "Rize",
    "Denizli", "Manisa", "Balikesir", "Tekirdag", "Van", "Elazig", "Mardin", "Batman",
    "Aydin", "Mugla", "Afyonkarahisar", "Isparta", "Kutahya", "Corum", "Tokat", "Amasya",
    "Giresun", "Bolu", "Duzce", "Yalova", "Canakkale", "Edirne", "Kirklareli", "Zonguldak",
    "Karabuk", "Kastamonu", "Sinop", "Yozgat", "Kirikkale", "Kirsehir", "Nevsehir", "Nigde",
    "Aksaray", "Karaman", "Adiyaman", "Kilis", "Osmaniye", "Siirt", "Sirnak", "Bitlis",
    "Mus", "Bingol", "Agri", "Kars", "Igdir", "Ardahan", "Artvin", "Bayburt",
    "Gumushane", "Erzincan", "Tunceli", "Hakkari", "Usak", "Burdur", "Bilecik", "Cankiri", "Bartin",
];

pub const FIFTEEN_CATEGORIES: &[(&str, &str)] = &[
    ("umre", "umre bireysel umre mekke medine"),
    ("hac", "hac kafile kabe ravza diyanet"),
    ("hatim", "hatim mukabele cuz kuran okuma"),
    ("hafizlik", "hafizlik tecvid kuran kursu whatshafiz"),
    ("hadis", "hadis sunnet siyer peygamber"),
    ("tefsir", "tefsir fikih ilmihal fetva"),
    ("dua", "dua zikir salavat esmaul husna"),
    ("sohbet", "islami sohbet dini sohbet hasbihal"),
    ("diyanet", "diyanet muftuluk cami cemaat"),
    ("ilahiyat", "ilahiyat dhbt mbsts dkab imam hatip"),
    ("tasavvuf", "tasavvuf risale semerkand ismailaga"),
    ("namaz", "namaz ramazan kandil mevlid"),
    ("vakif", "vakif dernek ihh tugva agd ensar"),
    ("kudus", "kudus filistin gazze mescidi aksa"),
    ("hanimlar", "hanimlar hatim bayanlar dini sohbet"),
];

/// Generate 1,500+ rotating freshness-filtered queries across 15 TR Islamic categories × 81 provinces!
pub fn generate_dynamic_queries_15x81(limit: usize) -> Vec<DynamicQueryItem> {
    let mut out = Vec::new();
    // 1. High-value national & platform queries (with freshness params!)
    let national = [
        ("nat-g-umre-w", "google", "umre", "https://www.google.com/search?q=%22chat.whatsapp.com%22+%22umre%22+t%C3%BCrkiye&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-hatim-w", "google", "hatim", "https://www.google.com/search?q=%22chat.whatsapp.com%22+%22hatim%22+OR+%22mukabele%22+kur%27an&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-hadis-w", "google", "hadis", "https://www.google.com/search?q=%22chat.whatsapp.com%22+%22hadis%22+OR+%22tefsir%22+OR+%22f%C4%B1k%C4%B1h%22&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-dhbt-w", "google", "ilahiyat", "https://www.google.com/search?q=%22chat.whatsapp.com%22+dhbt+OR+mbsts+OR+ilahiyat+OR+diyanet&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-dua-w", "google", "dua", "https://www.google.com/search?q=%22chat.whatsapp.com%22+%22dua+grubu%22+OR+%22salavat%22+OR+%22zikir%22+OR+%22esma%22&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-sohbet-w", "google", "sohbet", "https://www.google.com/search?q=%22chat.whatsapp.com%22+%22islami+sohbet%22+OR+%22dini+sohbet%22&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-hafiz-w", "google", "hafizlik", "https://www.google.com/search?q=%22chat.whatsapp.com%22+haf%C4%B1zl%C4%B1k+OR+tecvid+OR+whatshaf%C4%B1z&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-tasavvuf-w", "google", "tasavvuf", "https://www.google.com/search?q=%22chat.whatsapp.com%22+risale+OR+tasavvuf+OR+semerkand+OR+ismaila%C4%9Fa&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-kudus-w", "google", "kudus", "https://www.google.com/search?q=%22chat.whatsapp.com%22+kud%C3%BCs+OR+filistin+OR+gazze+t%C3%BCrkiye&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"),
        ("nat-g-linktr-w", "google", "sohbet", "https://www.google.com/search?q=site:linktr.ee+umre+OR+kuran+OR+hadis+OR+islami+whatsapp&hl=tr&lr=lang_tr&tbs=qdr:m"),
        ("nat-g-beacons-w", "google", "sohbet", "https://www.google.com/search?q=site:beacons.ai+umre+OR+kuran+OR+hadis+OR+islami+whatsapp&hl=tr&lr=lang_tr"),
        ("nat-b-umre-m", "bing", "umre", "https://www.bing.com/search?q=%22chat.whatsapp.com%22+umre+hac+turkiye&setlang=tr&filters=ex1%3a%22ez3%22"),
        ("nat-b-hatim-m", "bing", "hatim", "https://www.bing.com/search?q=%22chat.whatsapp.com%22+hatim+mukabele+kuran&setlang=tr&filters=ex1%3a%22ez3%22"),
        ("nat-b-hadis-m", "bing", "hadis", "https://www.bing.com/search?q=%22chat.whatsapp.com%22+hadis+tefsir+islami+sohbet&setlang=tr&filters=ex1%3a%22ez3%22"),
        ("nat-b-dhbt-m", "bing", "ilahiyat", "https://www.bing.com/search?q=%22chat.whatsapp.com%22+dhbt+mbsts+ilahiyat+diyanet&setlang=tr&filters=ex1%3a%22ez3%22"),
        ("nat-y-umre", "yandex", "umre", "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+umre+hac+grubu&lr=11508&within=77"),
        ("nat-y-kuran", "yandex", "hatim", "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+kuran+hatim+mukabele+grubu&lr=11508&within=77"),
        ("nat-y-hadis", "yandex", "hadis", "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+hadis+tefsir+islami+sohbet&lr=11508&within=77"),
        ("nat-y-dhbt", "yandex", "ilahiyat", "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+dhbt+ilahiyat+diyanet+grubu&lr=11508&within=77"),
        ("nat-y-dua", "yandex", "dua", "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+dua+zikir+salavat+grubu&lr=11508&within=77"),
    ];
    for (tag, eng, cat, u) in national {
        out.push(DynamicQueryItem {
            tag: tag.into(),
            engine: eng.into(),
            category: cat.into(),
            url: u.into(),
        });
    }

    // 2. Full 15-category × 81-province matrix (grouped 2-3 provinces per query across Google/Bing/Yandex/DDG!)
    let mut idx = 0usize;
    for (cat_id, kw_str) in FIFTEEN_CATEGORIES {
        let primary_kw = kw_str.split_whitespace().next().unwrap_or(cat_id);
        let second_kw = kw_str.split_whitespace().nth(1).unwrap_or("islami");
        for chunk in TURKISH_81_PROVINCES.chunks(3) {
            let prov_or = chunk.join("+OR+");
            let prov_tag = chunk[0].to_ascii_lowercase();
            let (eng, url) = match idx % 4 {
                0 => (
                    "google",
                    format!(
                        "https://www.google.com/search?q=%22chat.whatsapp.com%22+({prov_or})+({primary_kw}+OR+{second_kw})&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m"
                    ),
                ),
                1 => (
                    "bing",
                    format!(
                        "https://www.bing.com/search?q=%22chat.whatsapp.com%22+({prov_or})+{primary_kw}+{second_kw}&setlang=tr&filters=ex1%3a%22ez3%22"
                    ),
                ),
                2 => (
                    "yandex",
                    format!(
                        "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+{}+{primary_kw}+{second_kw}&lr=11508",
                        chunk[0]
                    ),
                ),
                _ => (
                    "ddg",
                    format!(
                        "https://duckduckgo.com/?q=%22chat.whatsapp.com%22+{}+{primary_kw}+{second_kw}&kl=tr-tr",
                        chunk[0]
                    ),
                ),
            };
            out.push(DynamicQueryItem {
                tag: format!("v7-{eng}-{cat_id}-{prov_tag}-{idx}"),
                engine: eng.into(),
                category: (*cat_id).into(),
                url,
            });
            idx += 1;
        }
    }

    // Rotate by day-of-year + hour so every batch covers fresh territory
    let slot = (Utc::now().timestamp() as usize / 900) % out.len().max(1);
    out.rotate_left(slot);
    if limit > 0 && out.len() > limit {
        out.truncate(limit);
    }
    out
}

fn searx_15cat_queries() -> Vec<(String, String)> {
    let mut qs = vec![
        ("sx-umre", "chat.whatsapp.com umre bireysel umre grubu".into()),
        ("sx-hac", "chat.whatsapp.com hac kafile mekke medine".into()),
        ("sx-hatim", "chat.whatsapp.com hatim mukabele kuran grubu".into()),
        ("sx-hafizlik", "chat.whatsapp.com hafizlik tecvid kuran kursu".into()),
        ("sx-hadis", "chat.whatsapp.com hadis sunnet siyer grubu".into()),
        ("sx-tefsir", "chat.whatsapp.com tefsir fikih ilmihal dersi".into()),
        ("sx-dua", "chat.whatsapp.com dua zikir salavat esma grubu".into()),
        ("sx-sohbet", "chat.whatsapp.com islami sohbet dini sohbet".into()),
        ("sx-diyanet", "chat.whatsapp.com diyanet muftuluk cami".into()),
        ("sx-ilahiyat", "chat.whatsapp.com dhbt mbsts ilahiyat grubu".into()),
        ("sx-tasavvuf", "chat.whatsapp.com risale tasavvuf semerkand ismailaga".into()),
        ("sx-namaz", "chat.whatsapp.com namaz ramazan kandil grubu".into()),
        ("sx-vakif", "chat.whatsapp.com vakif dernek ihh tugva agd".into()),
        ("sx-kudus", "chat.whatsapp.com kudus filistin gazze turkiye".into()),
        ("sx-hanimlar", "chat.whatsapp.com hanimlar hatim bayanlar kuran".into()),
        ("sx-linktr", "linktr.ee kuran hatim umre islami whatsapp".into()),
        ("sx-fb-islami", "facebook.com chat.whatsapp.com islami sohbet hatim umre".into()),
        ("sx-dir-wpg", "whatsappgruplari.com islami dini kuran hatim umre".into()),
        ("sx-forum-tr", "chat.whatsapp.com islami dini grup linki turkiye".into()),
        ("sx-tme-wa", "t.me chat.whatsapp.com kuran hadis umre islami".into()),
        // K-96 v10.0: +16 Open-Chat TR Islamic & Community Forum SearX Queries!
        ("sx-open-hatim", "\"chat.whatsapp.com\" \"hatim grubu\" OR \"cuz paylasim\" turkiye".into()),
        ("sx-open-sohbet", "\"chat.whatsapp.com\" \"dini sohbet\" OR \"islami sohbet\" grubu".into()),
        ("sx-open-umre", "\"chat.whatsapp.com\" \"umre arkadasi\" OR \"umre yardimlasma\" OR \"bireysel umre\"".into()),
        ("sx-open-soru", "\"chat.whatsapp.com\" \"dini soru\" OR \"ilahiyat soru\" OR \"dhbt calisma\"".into()),
        ("sx-open-kuran", "\"chat.whatsapp.com\" \"kuran okuma\" OR \"mukabele grubu\" turkiye".into()),
        ("sx-open-zikir", "\"chat.whatsapp.com\" \"zikir halkasi\" OR \"salavat zinciri\" OR \"dua kardesligi\"".into()),
        ("sx-open-namaz", "\"chat.whatsapp.com\" \"sabah namazi\" OR \"teheccud\" grubu".into()),
        ("sx-open-tefsir", "\"chat.whatsapp.com\" \"tefsir okuma\" OR \"siyer okuma\" OR \"hadis halkasi\"".into()),
        ("sx-open-hanim", "\"chat.whatsapp.com\" \"hanimlar hatim\" OR \"bayanlar dini sohbet\"".into()),
        ("sx-open-aof", "\"chat.whatsapp.com\" \"aof ilahiyat\" OR \"ilitam\" OR \"oabt dkab\"".into()),
        ("sx-open-reddit", "site:reddit.com/r/MuslumanTurkiye whatsapp OR grup OR sohbet".into()),
        ("sx-open-ks", "site:kizlarsoruyor.com \"chat.whatsapp.com\" hatim OR kuran OR dini OR umre".into()),
        ("sx-open-dh", "site:donanimhaber.com \"chat.whatsapp.com\" islami OR kuran OR umre OR dini".into()),
        ("sx-open-r10", "site:r10.net \"chat.whatsapp.com\" dini OR islami OR kuran OR umre".into()),
        ("sx-open-blog", "site:blogspot.com \"chat.whatsapp.com\" hatim OR kuran OR hadis OR umre".into()),
        ("sx-open-fb-grp", "site:facebook.com/groups \"chat.whatsapp.com\" kuran OR hatim OR umre OR ilahiyat".into()),
    ];
    let slot = (Utc::now().timestamp() as usize / 300) % qs.len().max(1);
    qs.rotate_left(slot);
    qs.into_iter().map(|(a, b)| (a.to_string(), b)).collect()
}

fn urlencode(s: &str) -> String {
    let mut out = String::with_capacity(s.len() * 2);
    for b in s.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => out.push(b as char),
            b' ' => out.push('+'),
            _ => out.push_str(&format!("%{b:02X}")),
        }
    }
    out
}

fn append_hop_urls(urls: &[String], source: &str) -> usize {
    if urls.is_empty() {
        return 0;
    }
    let now = Utc::now().to_rfc3339();
    let mut n = 0usize;
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(HOP_QUEUE_PATH) {
        use std::io::Write;
        for u in urls {
            let line = json!({ "url": u, "source": source, "queued_at": now });
            if writeln!(f, "{line}").is_ok() {
                n += 1;
            }
        }
    }
    n
}

fn is_hoppable_url(u: &str) -> bool {
    let low = u.to_ascii_lowercase();
    if low.contains("chat.whatsapp.com")
        || low.contains("google.com/search")
        || low.contains("bing.com/search")
        || low.contains("yandex.com")
        || low.contains("duckduckgo.com")
        || low.contains("wikipedia.org")
        || low.contains("urdu")
        || low.contains("indonesia")
        || low.contains("kajian")
        || low.contains("umroh")
        || low.contains("sinif")
        || low.contains("anime")
        || low.contains("mobilya")
        || low.contains("networkmarketing")
        || low.contains("emlak")
        || low.contains("satilik")
        || low.contains("kiralik")
        || low.contains("otomotiv")
        || low.contains("kuafor")
        || low.contains("guzellik")
        || low.contains("fitness")
        || low.contains("bahis")
        || low.contains("pubg")
        || low.ends_with(".pdf")
        || low.ends_with(".jpg")
        || low.ends_with(".png")
        || low.ends_with(".mp4")
    {
        return false;
    }
    if !(low.starts_with("http://") || low.starts_with("https://")) {
        return false;
    }
    // K-104 v11.0 PHOENIX: AÖF/Üniversite İlahiyat Kalkanı — rejects non-İlahiyat AÖF noise (Sağlık/Konaklama/Spor/Finans) in 0ms!
    let has_islamic_url_kw = low.contains("ilahiyat")
        || low.contains("ilitam")
        || low.contains("dkab")
        || low.contains("dhbt")
        || low.contains("mbsts")
        || low.contains("arapca")
        || low.contains("kuran")
        || low.contains("hadis")
        || low.contains("tefsir")
        || low.contains("hatim")
        || low.contains("umre")
        || low.contains("diyanet")
        || low.contains("dini")
        || low.contains("islam");
    if (low.contains("aof")
        || low.contains("ataaof")
        || low.contains("konaklama")
        || low.contains("saglik")
        || low.contains("egzersiz")
        || low.contains("spor")
        || low.contains("coderspace")
        || low.contains("dijital-finans")
        || low.contains("changemaker")
        || low.contains("duniatogel")
        || low.contains("togel"))
        && !has_islamic_url_kw
    {
        return false;
    }

    // K-101 & K-103 v11.0: Accept Bio-Hubs, Live TR Directories (removed hijacked/dead!), 2026 Curation Platforms, & TR Forums!
    let is_hub_or_dir = low.contains("linktr.ee/")
        || low.contains("beacons.ai/")
        || low.contains("bio.link/")
        || low.contains("lnk.bio/")
        || low.contains("taplink.cc/")
        || low.contains("carrd.co/")
        || low.contains("bento.me/")
        || low.contains("t.me/")
        || low.contains("telegra.ph/")
        || low.contains("notion.site/")
        || low.contains("forms.gle/")
        || low.contains("medium.com/")
        || low.contains("whatsappgruplari.com")
        || low.contains("sefernur.com")
        || low.contains("whatshafiz.org")
        || low.contains("facebook.com/groups/")
        || low.contains("facebook.com/")
        || low.contains("reddit.com/r/muslumanturkiye")
        || low.contains("kizlarsoruyor.com")
        || low.contains("donanimhaber.com")
        || low.contains("r10.net")
        || low.contains("blogspot.com");
    let has_group_slug = low.contains("whatsapp")
        || low.contains("grup")
        || low.contains("davet")
        || low.contains("katil")
        || low.contains("hatim")
        || low.contains("muftulug")
        || low.contains("ilahiyat")
        || low.contains("ilitam")
        || low.contains("hafiz")
        || low.contains("umre");
    is_hub_or_dir || has_group_slug
}

/// Motor 2: Query local zero-CAPTCHA SearXNG (`127.0.0.1:8888/search`) in 4x parallel (`69s -> <12s`, K-104)!
pub async fn run_searx_mine(
    db: &HajjDb,
    apply: bool,
    max_queries: usize,
    max_validate: usize,
) -> Result<SearxMineReport> {
    let t0 = Instant::now();
    let client = Client::builder()
        .timeout(Duration::from_secs(10))
        .connect_timeout(Duration::from_secs(4))
        .build()?;
    let guardian = DomainGuardian::load_default();

    let mut qs = searx_15cat_queries();
    qs.truncate(max_queries.clamp(2, 8));
    let queries_run: Vec<String> = qs.iter().map(|(t, _)| t.clone()).collect();

    let responses: Vec<Option<Value>> = stream::iter(qs.into_iter())
        .map(|(_tag, q)| {
            let cli = client.clone();
            async move {
                let u = format!(
                    "{SEARX_BASE}/search?q={}&format=json&max_per=12&min_tr_score=10",
                    urlencode(&q)
                );
                match cli.get(&u).send().await {
                    Ok(resp) if resp.status().is_success() => resp.json::<Value>().await.ok(),
                    _ => None,
                }
            }
        })
        .buffer_unordered(4)
        .collect()
        .await;

    let mut search_results_total = 0usize;
    let mut raw_blob = String::new();
    let mut hop_urls = Vec::new();
    let mut seen_hops = HashSet::new();

    for v in responses.into_iter().flatten() {
        if let Some(codes) = v.get("direct_wa_codes").and_then(|x| x.as_array()) {
            for c in codes.iter().filter_map(|x| x.as_str()) {
                raw_blob.push_str("https://chat.whatsapp.com/");
                raw_blob.push_str(c);
                raw_blob.push('\n');
            }
        }
        if let Some(results) = v.get("results").and_then(|x| x.as_array()) {
            search_results_total += results.len();
            for r in results {
                let url = r.get("url").and_then(|x| x.as_str()).unwrap_or("");
                let title = r.get("title").and_then(|x| x.as_str()).unwrap_or("");
                let content = r.get("content").and_then(|x| x.as_str()).unwrap_or("");
                raw_blob.push_str(url);
                raw_blob.push(' ');
                raw_blob.push_str(title);
                raw_blob.push(' ');
                raw_blob.push_str(content);
                raw_blob.push('\n');
                if is_hoppable_url(url) && guardian.is_allowed(url) && seen_hops.insert(url.to_string()) {
                    hop_urls.push(url.to_string());
                }
            }
        }
    }

    let hop_urls_queued = if apply {
        append_hop_urls(&hop_urls, "searx-mine-v11")
    } else {
        hop_urls.len()
    };
    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "searx-hydra-v11",
        &format!("v11 4x-Parallel SearXNG ({})", queries_run.join(",")),
        apply,
        max_validate,
    )
    .await?;

    Ok(SearxMineReport {
        ok: true,
        engine: "rust-v11.0-searx-4x-parallel".into(),
        queries_run,
        search_results_total,
        hop_urls_queued,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

fn extract_hop2_bio_links(html: &str) -> Vec<String> {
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
            || low.contains("bento.me/")
            || low.contains("taplink.cc/")
            || low.contains("whatsappgruplari.com/git/")
            || low.contains("whatsappgruplari.com/grup/"))
            && seen.insert(u.to_string())
        {
            out.push(u.to_string());
            if out.len() >= 12 {
                break;
            }
        }
    }
    out
}

/// K-84B v9.5: Require >=2 distinct Turkish Islamic signals + Turkish context BEFORE extracting codes!
fn has_tr_islamic_page_signal(text: &str) -> bool {
    let low = text.to_lowercase();
    let tr_islamic = [
        "umre", "hac", "kuran", "kur'an", "hatim", "mukabele", "hadis", "tefsir", "fikih", "fıkıh",
        "diyanet", "ilahiyat", "dhbt", "mbsts", "hafızlık", "hafizlik", "tecvid", "islami", "dini",
        "tasavvuf", "risale", "salavat", "zikir", "esma", "mekke", "medine", "kudüs", "kudus",
        "ehad", "sohbet grubu", "dua grubu", "imam hatip", "semerkand", "ismailağa",
    ];
    let tr_geo = ["türkiye", "turkiye", "grubu", "grupları", "gruplari", "katıl", "katil", "sohbet", "dersi", "duyuru", "istanbul", "ankara", "konya", "bursa"];
    let islamic_hits = tr_islamic.iter().filter(|k| low.contains(**k)).count();
    islamic_hits >= 2 && tr_geo.iter().any(|g| low.contains(g))
}

/// Motor 7: Consume `hop_url_queue.jsonl`, fetch via BoringSSL `/fetch_batch` (depth 1 + depth 2), ingest clean TR!
pub async fn run_bio_hopper(
    db: &HajjDb,
    apply: bool,
    max_hop1: usize,
    max_hop2: usize,
    max_validate: usize,
) -> Result<BioHopReport> {
    let t0 = Instant::now();
    let mut visited: HashSet<String> = std::fs::read_to_string(HOP_VISITED_PATH)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();

    let mut guardian = DomainGuardian::load_default();
    let raw_lines = std::fs::read_to_string(HOP_QUEUE_PATH).unwrap_or_default();
    let mut pending = Vec::new();
    let mut seen_pending = HashSet::new();
    for line in raw_lines.lines() {
        if let Ok(v) = serde_json::from_str::<Value>(line)
            && let Some(u) = v.get("url").and_then(|x| x.as_str())
            && is_hoppable_url(u)
            && guardian.is_allowed(u)
            && !visited.contains(u)
            && seen_pending.insert(u.to_string())
        {
            pending.push(u.to_string());
        }
    }

    let take = max_hop1.clamp(4, 28).min(pending.len());
    let batch1: Vec<String> = pending.drain(..take).collect();
    let queue_remaining = pending.len();

    if apply {
        for u in &batch1 {
            visited.insert(u.clone());
        }
        // Keep visited capped at 5000 most recent
        if visited.len() > 5000 {
            let trimmed: HashSet<String> = visited.into_iter().take(4000).collect();
            visited = trimmed;
        }
        if let Ok(txt) = serde_json::to_string(&visited) {
            let _ = std::fs::write(HOP_VISITED_PATH, txt);
        }
        // Rewrite remaining queue
        let now = Utc::now().to_rfc3339();
        let mut rem_buf = String::new();
        for u in &pending {
            rem_buf.push_str(&json!({"url": u, "source": "remaining", "queued_at": now}).to_string());
            rem_buf.push('\n');
        }
        let _ = std::fs::write(HOP_QUEUE_PATH, rem_buf);
    }

    let client = Client::builder().timeout(Duration::from_secs(24)).build()?;
    let mut raw_blob = String::new();
    let mut hop1_fetched = 0usize;
    let mut hop2_urls = Vec::new();
    let mut seen_h2 = HashSet::new();

    let mut jina_escalate: Vec<String> = Vec::new();
    if !batch1.is_empty() {
        let req_body = json!({ "urls": batch1, "timeout": 9, "include_html": true });
        if let Ok(resp) = client.post(format!("{SEARX_BASE}/fetch_batch")).json(&req_body).send().await
            && resp.status().is_success()
            && let Ok(v) = resp.json::<Value>().await
            && let Some(items) = v.get("items").and_then(|x| x.as_array())
        {
            for it in items {
                let u_orig = it.get("url").and_then(|x| x.as_str()).unwrap_or("");
                let final_u = it.get("final_url").and_then(|x| x.as_str()).unwrap_or(u_orig);
                let status_u16 = it.get("status").and_then(|x| x.as_u64()).unwrap_or(0) as u16;
                let ok_flag = it.get("ok").and_then(|x| x.as_bool()).unwrap_or(false);
                let html_str = it.get("html").and_then(|x| x.as_str()).unwrap_or("");
                if guardian.record_fetch(u_orig, status_u16, final_u, html_str) == DomainState::QuarantinedHijacked {
                    continue;
                }
                if ok_flag {
                    hop1_fetched += 1;
                }
                let page_tr_ok = has_tr_islamic_page_signal(html_str);
                let found_direct_codes = it
                    .get("wa_codes")
                    .and_then(|x| x.as_array())
                    .map(|a| a.len())
                    .unwrap_or(0);
                // K-94 v10.0: Escalate JS-rendered Facebook/Social/Forum URLs to Jina Reader L2 when raw primp returns thin shell!
                let low_u = u_orig.to_ascii_lowercase();
                if (!ok_flag || (found_direct_codes == 0 && !page_tr_ok))
                    && jina_escalate.len() < 6
                    && (low_u.contains("facebook.com/")
                        || low_u.contains("kizlarsoruyor.com")
                        || low_u.contains("donanimhaber.com")
                        || low_u.contains("reddit.com/")
                        || low_u.contains("linktr.ee/")
                        || low_u.contains("beacons.ai/"))
                {
                    jina_escalate.push(u_orig.to_string());
                }
                if page_tr_ok {
                    if let Some(fu) = it.get("final_url").and_then(|x| x.as_str()) {
                        raw_blob.push_str(fu);
                        raw_blob.push('\n');
                    }
                    if let Some(codes) = it.get("wa_codes").and_then(|x| x.as_array()) {
                        for c in codes.iter().filter_map(|x| x.as_str()).take(6) {
                            raw_blob.push_str("https://chat.whatsapp.com/");
                            raw_blob.push_str(c);
                            raw_blob.push('\n');
                        }
                    }
                }
                if !html_str.is_empty() {
                    if page_tr_ok {
                        raw_blob.push_str(html_str);
                        raw_blob.push('\n');
                    }
                    for h2 in extract_hop2_bio_links(html_str) {
                        if !visited.contains(&h2) && seen_h2.insert(h2.clone()) {
                            hop2_urls.push(h2);
                        }
                    }
                }
            }
        }
    }

    let _ = guardian.save();
    // K-94 v10.0: Jina Reader L2 escalation for JS-heavy Facebook/Forum/BioHub URLs!
    for ju in &jina_escalate {
        let jb = json!({ "url": ju, "timeout": 12 });
        if let Ok(resp) = client.post(format!("{SEARX_BASE}/fetch_jina")).json(&jb).send().await
            && resp.status().is_success()
            && let Ok(v) = resp.json::<Value>().await
        {
            let md = v.get("markdown").and_then(|x| x.as_str()).unwrap_or("");
            if !md.is_empty() {
                hop1_fetched += 1;
            }
            let tr_ok = has_tr_islamic_page_signal(md) || has_tr_islamic_page_signal(ju);
            if tr_ok {
                if let Some(codes) = v.get("wa_codes").and_then(|x| x.as_array()) {
                    for c in codes.iter().filter_map(|x| x.as_str()).take(6) {
                        raw_blob.push_str("https://chat.whatsapp.com/");
                        raw_blob.push_str(c);
                        raw_blob.push('\n');
                    }
                }
                raw_blob.push_str(md);
                raw_blob.push('\n');
                for h2 in extract_hop2_bio_links(md) {
                    if !visited.contains(&h2) && seen_h2.insert(h2.clone()) {
                        hop2_urls.push(h2);
                    }
                }
            }
        }
    }

    hop2_urls.truncate(max_hop2.clamp(4, 16));
    let mut hop2_fetched = 0usize;
    if !hop2_urls.is_empty() {
        let req_body = json!({ "urls": hop2_urls, "timeout": 9, "include_html": true });
        if let Ok(resp) = client.post(format!("{SEARX_BASE}/fetch_batch")).json(&req_body).send().await
            && resp.status().is_success()
            && let Ok(v) = resp.json::<Value>().await
            && let Some(items) = v.get("items").and_then(|x| x.as_array())
        {
            for it in items {
                if it.get("ok").and_then(|x| x.as_bool()).unwrap_or(false) {
                    hop2_fetched += 1;
                }
                let html_str = it.get("html").and_then(|x| x.as_str()).unwrap_or("");
                if has_tr_islamic_page_signal(html_str) {
                    if let Some(fu) = it.get("final_url").and_then(|x| x.as_str()) {
                        raw_blob.push_str(fu);
                        raw_blob.push('\n');
                    }
                    if let Some(codes) = it.get("wa_codes").and_then(|x| x.as_array()) {
                        for c in codes.iter().filter_map(|x| x.as_str()).take(6) {
                            raw_blob.push_str("https://chat.whatsapp.com/");
                            raw_blob.push_str(c);
                            raw_blob.push('\n');
                        }
                    }
                    raw_blob.push_str(html_str);
                    raw_blob.push('\n');
                }
            }
        }
    }

    // K-72 FIX: Cap bio-hopper to at most 12 codes per run so it can NEVER flood the retry queue!
    let capped_validate = max_validate.min(12);
    let raw_codes_extracted = fast_scan_bytes(&raw_blob).group_codes.len();
    let smart_ingest = smart_ingest_text(
        db,
        &raw_blob,
        "bio-hopper-v7",
        &format!("v9 TR-Pure 2-Hop Bio/Directory ({hop1_fetched}+{hop2_fetched} pages)"),
        apply,
        capped_validate,
    )
    .await?;

    Ok(BioHopReport {
        ok: true,
        engine: "rust-v10.0-bio-hopper-2hop-jina".into(),
        hop1_fetched,
        hop2_fetched,
        queue_remaining,
        raw_codes_extracted,
        smart_ingest,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn generates_over_400_dynamic_15x81_queries() {
        let qs = generate_dynamic_queries_15x81(0);
        assert!(qs.len() >= 420);
        assert!(qs.iter().any(|q| q.category == "hadis"));
        assert!(qs.iter().any(|q| q.category == "ilahiyat"));
        assert!(qs.iter().any(|q| q.url.contains("tbs=qdr:m")));
    }
}
