//! HajjBot v8.0 APEX-OMNI-15X — Crate #43: `hajjbot-query-mutator` (Solves K-61!)
//!
//! Autonomous Winning-Group Query Evolution Engine:
//! - Reads real LIVE winning Turkish Islamic groups (`joined`, `requested`) from SQLite
//! - Extracts high-converting Turkish Islamic keywords & bigrams
//! - Generates **Weighted High-Yield Queries** solving K-61 small-province dilution:
//!     * 60% National + High-Yield Platforms (`facebook.com/groups`, `youtube.com`, `instagram.com`,
//!           `linktr.ee`, `beacons.ai`, `carrd.co`, `bio.link`, `lnk.bio`, `taplink.cc`, `kizlarsoruyor`, `r10`, `blogspot`)
//!     * 30% Top-20 Major Turkish Population/Religious Hubs (`İstanbul`, `Ankara`, `Konya`, `Bursa`, `Kayseri`, `İzmir`, ...)
//!     * 10% Rotating remaining provinces + Autonomous mutated bigrams from live winners!

use anyhow::Result;
use chrono::{Duration, Utc};
use hajjbot_adham_domain_intel::find_overlapping_islamic_events;
use hajjbot_db::HajjDb;
use hajjbot_lexicon::fold_tr;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::Path;
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MutatedQuery {
    pub tag: String,
    pub engine: String,
    pub tier: String,
    pub url: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MutatorReport {
    pub ok: bool,
    pub engine: String,
    pub winners_analyzed: usize,
    pub top_winning_terms: Vec<(String, usize)>,
    pub queries_generated: usize,
    pub seasonal_boost_events: Vec<String>,
    pub written_to: Option<String>,
    pub elapsed_ms: f64,
}

const TOP_20_HUBS: &[&str] = &[
    "Istanbul", "Ankara", "Konya", "Bursa", "Kayseri", "Izmir", "Gaziantep", "Sanliurfa",
    "Erzurum", "Trabzon", "Sakarya", "Kocaeli", "Adana", "Antalya", "Samsun", "Sivas",
    "Malatya", "Eskisehir", "Mersin", "Diyarbakir",
];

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

pub fn mutate_weighted_queries(
    db: &HajjDb,
    limit: usize,
    write_to: Option<&Path>,
) -> Result<MutatorReport> {
    let t0 = Instant::now();
    let conn = db.conn()?;

    // 1. Analyze real winning TR groups (`joined` weighted 3x, `requested` 2x, `joined_readonly` 1x)
    let mut stmt = conn.prepare(
        "SELECT COALESCE(name,''), status FROM groups
         WHERE status IN ('joined','requested','joined_readonly') AND lang='tr'
         ORDER BY updated_at DESC LIMIT 200",
    )?;
    let rows: Vec<(String, String)> = stmt
        .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?
        .flatten()
        .collect();
    let winners_analyzed = rows.len();

    let stop = [
        "ve", "ile", "icin", "grup", "grubu", "turkiye", "2025", "2026", "2027",
        "duyuru", "bilgi", "bilgilendirme", "kanali", "official", "group",
    ];
    let mut freq: HashMap<String, usize> = HashMap::new();
    for (name, status) in &rows {
        let w = match status.as_str() {
            "joined" => 3,
            "requested" => 2,
            _ => 1,
        };
        let norm = fold_tr(name);
        for tok in norm.split_whitespace() {
            if tok.len() >= 4 && !stop.contains(&tok) && tok.chars().all(|c| c.is_ascii_alphabetic()) {
                *freq.entry(tok.to_string()).or_insert(0) += w;
            }
        }
    }
    let mut ranked_terms: Vec<(String, usize)> = freq.into_iter().collect();
    ranked_terms.sort_by(|a, b| b.1.cmp(&a.1));
    ranked_terms.truncate(16);

    let mut out = Vec::new();

    // TIER A (60%): High-Yield National & 7-Platform Bio/Social/Forum Dorks!
    let platform_templates: &[(&str, &str, &str)] = &[
        ("fb-umre-tr", "google", "site:facebook.com \"chat.whatsapp.com\" umre OR \"bireysel umre\" OR hac türkiye"),
        ("fb-hatim-tr", "google", "site:facebook.com \"chat.whatsapp.com\" hatim OR mukabele OR kur'an OR cüz"),
        ("fb-hadis-tr", "google", "site:facebook.com \"chat.whatsapp.com\" hadis OR tefsir OR fıkıh OR ilmihal"),
        ("fb-dhbt-tr", "google", "site:facebook.com \"chat.whatsapp.com\" dhbt OR mbsts OR ilahiyat OR diyanet"),
        ("fb-dua-tr", "google", "site:facebook.com \"chat.whatsapp.com\" dua OR zikir OR salavat OR esma"),
        ("fb-sohbet-tr", "google", "site:facebook.com \"chat.whatsapp.com\" \"islami sohbet\" OR \"dini sohbet\""),
        ("fb-tasavvuf-tr", "google", "site:facebook.com \"chat.whatsapp.com\" risale OR tasavvuf OR semerkand OR ismailağa"),
        ("fb-hanimlar-tr", "google", "site:facebook.com \"chat.whatsapp.com\" hanımlar hatim OR bayanlar kur'an"),
        ("ig-islami-tr", "google", "site:instagram.com \"chat.whatsapp.com\" umre OR kuran OR hatim OR islami OR hadis"),
        ("x-islami-tr", "google", "site:x.com \"chat.whatsapp.com\" umre OR hatim OR kuran OR hadis OR diyanet"),
        ("yt-desc-tr", "google", "site:youtube.com \"chat.whatsapp.com\" kuran OR hadis OR umre OR hatim OR sohbet"),
        ("bio-linktr-1", "google", "site:linktr.ee \"chat.whatsapp.com\" umre OR kuran OR hadis OR islami OR hatim"),
        ("bio-beacons-1", "google", "site:beacons.ai \"chat.whatsapp.com\" umre OR kuran OR hadis OR islami"),
        ("bio-multi-1", "google", "(site:bio.link OR site:lnk.bio OR site:taplink.cc OR site:carrd.co) \"chat.whatsapp.com\" umre OR kuran OR islami"),
        ("forum-tr-1", "google", "(site:kizlarsoruyor.com OR site:r10.net OR site:donanimhaber.com OR site:blogspot.com) \"chat.whatsapp.com\" hatim OR kuran OR umre OR islami"),
        ("tme-wa-tr", "google", "site:t.me \"chat.whatsapp.com\" umre OR kuran OR hatim OR hadis OR dhbt OR islami"),
        ("wa-direct-1", "google", "site:chat.whatsapp.com umre OR hac OR mekke OR medine OR diyanet türkiye"),
        ("wa-direct-2", "google", "site:chat.whatsapp.com kuran OR hatim OR mukabele OR hadis OR tefsir OR ilahiyat"),
        ("wa-direct-3", "google", "site:chat.whatsapp.com \"islami sohbet\" OR \"dua grubu\" OR salavat OR zikir OR tasavvuf"),
        ("bing-fb-umre", "bing", "site:facebook.com \"chat.whatsapp.com\" umre hatim kuran hadis turkiye"),
        ("bing-yt-kuran", "bing", "site:youtube.com \"chat.whatsapp.com\" kuran hadis umre islami sohbet"),
        ("bing-bio-tr", "bing", "site:linktr.ee \"chat.whatsapp.com\" kuran umre islami hatim"),
        ("bing-dhbt-tr", "bing", "\"chat.whatsapp.com\" dhbt mbsts ilahiyat diyanet grubu"),
        ("bing-sohbet-tr", "bing", "\"chat.whatsapp.com\" islami sohbet dini sohbet hatim mukabele"),
        ("yandex-fb-tr", "yandex", "\"chat.whatsapp.com\" umre OR hatim OR kuran OR hadis türkiye grubu"),
        ("yandex-dhbt-tr", "yandex", "\"chat.whatsapp.com\" diyanet OR ilahiyat OR dhbt OR hafızlık grubu"),
        ("yandex-dua-tr", "yandex", "\"chat.whatsapp.com\" dua OR zikir OR salavat OR tasavvuf grubu"),
        // K-62: Yandex.com.tr lr=11508 produced 5/10 of last 5h real TR Islamic joins — promote to primary 0-LLM fleet!
        ("yandex-kuran-tr", "yandex", "\"chat.whatsapp.com\" kur'an çalışması OR mukabele OR tecvid grubu"),
        ("yandex-umre-26", "yandex", "\"chat.whatsapp.com\" bireysel umre 2026 OR 2027 türkiye"),
        ("yandex-hadis-tr", "yandex", "\"chat.whatsapp.com\" hadis dersi OR tefsir OR fıkıh OR ilmihal"),
        ("yandex-hanim-tr", "yandex", "\"chat.whatsapp.com\" hanımlar hatim OR bayanlar kur'an OR diyanet"),
        ("yandex-esma-tr", "yandex", "\"chat.whatsapp.com\" esmaül hüsna OR manevi gelişim OR zikir grubu"),
        ("yandex-risale-tr", "yandex", "\"chat.whatsapp.com\" risale-i nur OR semerkand OR ismailağa OR sohbet"),
        ("yandex-kudus-tr", "yandex", "\"chat.whatsapp.com\" kudüs OR filistin OR gazze OR ihh OR vakıf"),
        ("yandex-siyer-tr", "yandex", "\"chat.whatsapp.com\" siyer OR sahabe OR peygamber OR islami sohbet"),
        ("yandex-fb-lr", "yandex", "site:facebook.com \"chat.whatsapp.com\" hatim OR kuran OR umre OR hadis"),
        ("yandex-bio-lr", "yandex", "site:linktr.ee \"chat.whatsapp.com\" kuran OR umre OR islami OR hatim"),
        ("yandex-yt-lr", "yandex", "site:youtube.com \"chat.whatsapp.com\" kuran OR hadis OR umre OR sohbet"),
        ("yandex-tme-lr", "yandex", "site:t.me \"chat.whatsapp.com\" kuran OR hatim OR umre OR islami"),
        ("yandex-kuran-p2", "yandex_p1", "\"chat.whatsapp.com\" kur'an OR hatim OR hadis OR umre türkiye"),
        ("yandex-diyanet-p2", "yandex_p1", "\"chat.whatsapp.com\" diyanet OR ilahiyat OR dhbt OR islami sohbet"),
        ("ddg-kuran-tr", "ddg", "\"chat.whatsapp.com\" kuran hatim mukabele hadis türkiye"),
        ("ddg-umre-tr", "ddg", "\"chat.whatsapp.com\" bireysel umre hac mekke medine türkiye"),
        ("ddg-dhbt-tr", "ddg", "\"chat.whatsapp.com\" dhbt mbsts ilahiyat diyanet grubu"),
        // K-96 v10.0: Dedicated Open-Chat TR Islamic Community Pool (High Open-Chat Yield!)
        ("open-yx-hatim", "yandex", "\"chat.whatsapp.com\" \"hatim grubu\" OR \"cüz paylaşım\" türkiye"),
        ("open-yx-sohbet", "yandex", "\"chat.whatsapp.com\" \"dini sohbet\" OR \"islami sohbet\" grubu katıl"),
        ("open-yx-umre-ark", "yandex", "\"chat.whatsapp.com\" \"umre arkadaş\" OR \"umre yardımlaşma\" OR \"bireysel umre\""),
        ("open-yx-soru", "yandex", "\"chat.whatsapp.com\" \"dini soru\" OR \"ilahiyat soru\" OR \"soru cevap\""),
        ("open-yx-dhbt-cal", "yandex", "\"chat.whatsapp.com\" \"dhbt çalışma\" OR \"dkab çalışma\" OR \"aöf ilahiyat\""),
        ("open-yx-kuran-ok", "yandex", "\"chat.whatsapp.com\" \"kuran okuma\" OR \"mukabele grubu\" OR \"tefsir okuma\""),
        ("open-yx-zikir", "yandex", "\"chat.whatsapp.com\" \"zikir halkası\" OR \"salavat zinciri\" OR \"dua kardeşliği\""),
        ("open-yx-sabah", "yandex", "\"chat.whatsapp.com\" \"sabah namazı\" OR \"teheccüd\" OR \"namaz grubu\""),
        ("open-yx-hanim", "yandex", "\"chat.whatsapp.com\" \"hanımlar hatim\" OR \"bayanlar sohbet\" OR \"hanımlar kuran\""),
        ("open-yx-siyer", "yandex", "\"chat.whatsapp.com\" \"siyer okuma\" OR \"hadis halkası\" OR \"ilmihal\""),
        ("open-g-hatim", "google", "\"chat.whatsapp.com\" \"hatim grubu\" OR \"cüz paylaşım\" OR \"mukabele grubu\""),
        ("open-g-sohbet", "google", "\"chat.whatsapp.com\" \"dini sohbet grubu\" OR \"islami sohbet grubu\" OR \"dua kardeşliği\""),
        ("open-g-umre", "google", "\"chat.whatsapp.com\" \"umre yardımlaşma\" OR \"bireysel umre\" OR \"umre yol arkadaşı\""),
        ("open-g-dhbt", "google", "\"chat.whatsapp.com\" \"dhbt çalışma\" OR \"aöf ilahiyat\" OR \"diyanet mülakat\""),
        ("open-g-reddit", "google", "site:reddit.com/r/MuslumanTurkiye \"chat.whatsapp.com\" OR whatsapp grubu"),
        ("open-g-eksi", "google", "site:eksisozluk.com \"chat.whatsapp.com\" kuran OR hatim OR umre OR dini"),
        ("open-b-hatim", "bing", "\"chat.whatsapp.com\" hatim grubu cuz paylasim mukabele turkiye"),
        ("open-b-sohbet", "bing", "\"chat.whatsapp.com\" dini sohbet islami sohbet soru cevap grubu"),
        ("open-b-umre", "bing", "\"chat.whatsapp.com\" bireysel umre yardimlasma hac kafile turkiye"),
        ("open-b-dhbt", "bing", "\"chat.whatsapp.com\" dhbt calisma grubu aof ilahiyat diyanet"),
        ("open-yx-forum-ks", "yandex", "site:kizlarsoruyor.com \"chat.whatsapp.com\" hatim OR kuran OR dini OR umre"),
        ("open-yx-forum-dh", "yandex", "site:donanimhaber.com \"chat.whatsapp.com\" kuran OR islami OR umre OR dini"),
        ("open-yx-fb-grp", "yandex", "site:facebook.com/groups \"chat.whatsapp.com\" kuran OR hatim OR umre OR ilahiyat"),
        ("open-ddg-open", "ddg", "\"chat.whatsapp.com\" hatim grubu dini sohbet umre yardımlaşma türkiye 2026"),
        // K-103 v11.0 PHOENIX: 2026 Zero-Spam Curation & Freshness Goldmines (telegra.ph / notion.site / forms.gle / medium.com)!
        ("v11-telegraph-1", "google", "site:telegra.ph \"chat.whatsapp.com\" umre OR hatim OR kuran OR ilahiyat OR dhbt"),
        ("v11-notion-1", "google", "site:notion.site \"chat.whatsapp.com\" kuran OR hatim OR umre OR ilahiyat OR islami"),
        ("v11-forms-1", "google", "site:forms.gle umre OR hatim OR kuran OR ilahiyat OR dhbt whatsapp grubu 2026"),
        ("v11-medium-1", "google", "site:medium.com \"chat.whatsapp.com\" kuran OR hatim OR umre OR islami OR diyanet"),
        ("v11-yx-telegraph", "yandex", "site:telegra.ph \"chat.whatsapp.com\" hatim OR kuran OR umre OR ilahiyat OR dini"),
        ("v11-yx-ilitam", "yandex", "\"chat.whatsapp.com\" ilitam OR \"aöf ilahiyat\" OR \"öabt dkab\" OR \"imam hatip\" 2026"),
        ("v11-yx-istisare", "yandex", "\"chat.whatsapp.com\" \"ilahiyat istişare\" OR \"bayan ilahiyat\" OR \"hanımlar hatim\" 2026"),
        ("v11-bing-curate", "bing", "site:telegra.ph OR site:notion.site \"chat.whatsapp.com\" kuran hatim umre ilahiyat"),
    ];

    let mut pool_nat_social = Vec::new();
    let mut pool_yandex_lr = Vec::new();
    let mut pool_mutated = Vec::new();
    let mut pool_hubs = Vec::new();

    for (i, (tag, eng, q)) in platform_templates.iter().enumerate() {
        let is_open_or_v11 = tag.starts_with("open-") || tag.starts_with("v11-");
        let url = match *eng {
            "google" => {
                let tbs = if is_open_or_v11 && i % 2 == 0 { "qdr:w" } else { "qdr:m" };
                format!("https://www.google.com/search?q={}&hl=tr&lr=lang_tr&cr=countryTR&tbs={tbs}", urlencode(q))
            }
            "bing" => {
                let ez = if is_open_or_v11 && i % 2 == 0 { "ez2" } else { "ez3" };
                format!("https://www.bing.com/search?q={}&setlang=tr&filters=ex1%3a%22{ez}%22", urlencode(q))
            }
            "yandex" => {
                let within = if is_open_or_v11 && i % 2 == 0 { "1" } else { "77" };
                format!("https://yandex.com.tr/search/?text={}&lr=11508&within={within}", urlencode(q))
            }
            "yandex_p1" => format!("https://yandex.com.tr/search/?text={}&lr=11508&within=77&p=1", urlencode(q)),
            _ => format!("https://duckduckgo.com/?q={}&kl=tr-tr&df=m", urlencode(q)),
        };
        let item = MutatedQuery { tag: format!("v11-nat-{tag}"), engine: (*eng).into(), tier: "national_platform_60".into(), url };
        if *eng == "yandex" || *eng == "yandex_p1" {
            pool_yandex_lr.push(item);
        } else {
            pool_nat_social.push(item);
        }
    }

    // Autonomous Winner-Mutated Queries (100% Freshness-Filtered: within=77 / qdr:m / ez3 + 2026 anchor!)
    for (i, (term, _cnt)) in ranked_terms.iter().take(16).enumerate() {
        let q = format!("\"chat.whatsapp.com\" \"{term}\" (türkiye OR grubu OR sohbet) (2026 OR 2027)");
        let (eng, url) = match i % 4 {
            0 | 2 => ("yandex", format!("https://yandex.com.tr/search/?text={}&lr=11508&within=77", urlencode(&q))),
            1 => ("google", format!("https://www.google.com/search?q={}&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m", urlencode(&q))),
            _ => ("bing", format!("https://www.bing.com/search?q={}&setlang=tr&filters=ex1%3a%22ez3%22", urlencode(&q))),
        };
        pool_mutated.push(MutatedQuery { tag: format!("v11-mut-{term}-{i}"), engine: eng.into(), tier: "winner_mutated".into(), url });
    }

    // TIER B: Top-20 Major Turkish Hubs — 100% Freshness-Filtered!
    let niches = ["umre OR hac", "kuran OR hatim", "hadis OR tefsir", "diyanet OR ilahiyat", "islami sohbet OR dua"];
    let mut idx = 0usize;
    for niche in &niches {
        for city in TOP_20_HUBS {
            let q = format!("\"chat.whatsapp.com\" \"{city}\" ({niche})");
            let (eng, url) = match idx % 4 {
                0 | 2 => ("yandex", format!("https://yandex.com.tr/search/?text={}&lr=11508&within=77", urlencode(&q))),
                1 => ("bing", format!("https://www.bing.com/search?q={}&setlang=tr&filters=ex1%3a%22ez3%22", urlencode(&q))),
                _ => ("google", format!("https://www.google.com/search?q={}&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m", urlencode(&q))),
            };
            pool_hubs.push(MutatedQuery {
                tag: format!("v11-hub-{}-{idx}", city.to_ascii_lowercase()),
                engine: eng.into(),
                tier: "top20_hubs_30".into(),
                url,
            });
            idx += 1;
        }
    }

    // A3 (v13.5 Cross-Pollination ADHAM -> HajjBot): 2027 Diyanet Kandil / Ramazan / Hac 2x Seasonal Boost!
    let today_s = Utc::now().format("%Y-%m-%d").to_string();
    let ahead_s = (Utc::now() + Duration::days(45)).format("%Y-%m-%d").to_string();
    let upcoming_holy = find_overlapping_islamic_events(&today_s, &ahead_s);
    let mut seasonal_boost_events: Vec<String> = Vec::new();
    for (si, ev) in upcoming_holy.iter().enumerate() {
        seasonal_boost_events.push(format!("{} ({})", ev.name_tr, ev.date));
        let q = format!(
            "\"chat.whatsapp.com\" \"{}\" (umre OR hatim OR kuran OR dua OR sohbet) (2026 OR 2027)",
            ev.name_tr
        );
        pool_yandex_lr.insert(
            0,
            MutatedQuery {
                tag: format!("v135-kandil-yx-{si}"),
                engine: "yandex".into(),
                tier: "seasonal_kandil_2x".into(),
                url: format!("https://yandex.com.tr/search/?text={}&lr=11508&within=77", urlencode(&q)),
            },
        );
        pool_nat_social.insert(
            0,
            MutatedQuery {
                tag: format!("v135-kandil-g-{si}"),
                engine: "google".into(),
                tier: "seasonal_kandil_2x".into(),
                url: format!("https://www.google.com/search?q={}&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m", urlencode(&q)),
            },
        );
    }

    // K-69: True Round-Robin Interleaving! Every 6-query batch gets:
    // [Yandex-LR, National-Social, Winner-Mutated, Yandex-LR, Top20-City-A, National-Social] -> ZERO same-city clustering!
    let mut i_nat = 0usize;
    let mut i_yx = 0usize;
    let mut i_mut = 0usize;
    let mut i_hub = 0usize;
    let total_avail = pool_nat_social.len() + pool_yandex_lr.len() + pool_mutated.len() + pool_hubs.len();
    while out.len() < total_avail {
        let before = out.len();
        if i_yx < pool_yandex_lr.len() { out.push(pool_yandex_lr[i_yx].clone()); i_yx += 1; }
        if i_nat < pool_nat_social.len() { out.push(pool_nat_social[i_nat].clone()); i_nat += 1; }
        if i_mut < pool_mutated.len() { out.push(pool_mutated[i_mut].clone()); i_mut += 1; }
        if i_yx < pool_yandex_lr.len() { out.push(pool_yandex_lr[i_yx].clone()); i_yx += 1; }
        if i_hub < pool_hubs.len() { out.push(pool_hubs[i_hub].clone()); i_hub += 1; }
        if i_nat < pool_nat_social.len() { out.push(pool_nat_social[i_nat].clone()); i_nat += 1; }
        if out.len() == before {
            while i_hub < pool_hubs.len() { out.push(pool_hubs[i_hub].clone()); i_hub += 1; }
            break;
        }
    }

    let slot = (Utc::now().timestamp() as usize / 600) % out.len().max(1);
    out.rotate_left(slot);
    if limit > 0 && out.len() > limit {
        out.truncate(limit);
    }

    let queries_generated = out.len();
    let mut written_str = None;
    if let Some(p) = write_to {
        std::fs::write(p, serde_json::to_string_pretty(&out)?)?;
        written_str = Some(p.display().to_string());
    }

    Ok(MutatorReport {
        ok: true,
        engine: "rust-v13.5-query-mutator-kandil-2x".into(),
        winners_analyzed,
        top_winning_terms: ranked_terms,
        queries_generated,
        seasonal_boost_events,
        written_to: written_str,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn top20_hubs_count_is_20() {
        assert_eq!(TOP_20_HUBS.len(), 20);
    }
}
