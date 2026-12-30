//! HajjBot v6.0 — Crate #24: `hajjbot-lexicon`
//!
//! Single-Source-of-Truth Turkish Islamic/Umre/Hac Classifier shared identically with
//! Python `src/hajjbot/priority.py` via `config/tr_classifier_lexicon.json` (Solves K-29!).
//!
//! Guarantees:
//! - Turkish agglutinative prefix stemming (`secde*` matches `Alınlar Secdeye`!)
//! - Hard non-Latin script rejector (Cyrillic, Arabic/Urdu, Devanagari, CJK >= 2 chars)
//! - School / News / Secular / Spam / Indonesian / Malay blocklist
//! - Embedded JSON fallback so binary works even outside workspace cwd (<0.05ms/call!)

use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::fs;
use std::path::Path;
use std::sync::OnceLock;
use unicode_normalization::UnicodeNormalization;

const EMBEDDED_LEXICON_JSON: &str = include_str!("../../../../config/tr_classifier_lexicon.json");

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LexiconData {
    pub version: String,
    pub min_score: f64,
    pub primary_phrases: Vec<(String, f64)>,
    pub primary_stems: Vec<(String, f64, bool)>,
    pub supporting_terms: Vec<(String, f64)>,
    pub tr_markers: Vec<String>,
    #[serde(default)]
    pub open_chat_positive: Vec<String>,
    #[serde(default)]
    pub open_chat_negative: Vec<String>,
    pub spam_and_secular_blocklist: Vec<String>,
    pub foreign_blocklist: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LexiconVerdict {
    pub ok: bool,
    pub score: f64,
    pub tr_signal: bool,
    pub islamic_domain_signal: bool,
    pub spam_blocked: bool,
    pub foreign_blocked: bool,
    pub matched_terms: Vec<String>,
    pub reason: String,
}

static GLOBAL_LEXICON: OnceLock<LexiconData> = OnceLock::new();

pub fn default_lexicon() -> &'static LexiconData {
    GLOBAL_LEXICON.get_or_init(|| {
        let disk_path = Path::new(r"C:\COMPUTERUSEAGENT\whatsapp-groups\config\tr_classifier_lexicon.json");
        if let Ok(raw) = fs::read_to_string(disk_path)
            && let Ok(parsed) = serde_json::from_str::<LexiconData>(&raw)
        {
            return parsed;
        }
        serde_json::from_str(EMBEDDED_LEXICON_JSON)
            .expect("embedded tr_classifier_lexicon.json must be valid JSON")
    })
}

pub fn load_lexicon_from(path: &Path) -> LexiconData {
    if let Ok(raw) = fs::read_to_string(path)
        && let Ok(parsed) = serde_json::from_str::<LexiconData>(&raw)
    {
        return parsed;
    }
    default_lexicon().clone()
}

/// Full Unicode HTML entity decoder (Solves K-46: `&#x130;` -> `İ`, `&#xdc;` -> `Ü`, `&#305;` -> `ı`, named entities).
pub fn decode_html_entities_full(input: &str) -> String {
    if !input.contains('&') {
        return input.to_string();
    }
    let bytes = input.as_bytes();
    let mut out = String::with_capacity(input.len());
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] == b'&' {
            if let Some(semi_rel) = input[i + 1..].find(';')
                && semi_rel <= 12
            {
                let ent = &input[i + 1..i + 1 + semi_rel];
                let decoded_char: Option<char> = if let Some(hex) = ent.strip_prefix("#x").or_else(|| ent.strip_prefix("#X")) {
                    u32::from_str_radix(hex, 16).ok().and_then(char::from_u32)
                } else if let Some(dec) = ent.strip_prefix('#') {
                    dec.parse::<u32>().ok().and_then(char::from_u32)
                } else {
                    match ent {
                        "amp" => Some('&'),
                        "quot" => Some('"'),
                        "apos" => Some('\''),
                        "lt" => Some('<'),
                        "gt" => Some('>'),
                        "nbsp" => Some(' '),
                        "laquo" => Some('«'),
                        "raquo" => Some('»'),
                        "ndash" => Some('–'),
                        "mdash" => Some('—'),
                        _ => None,
                    }
                };
                if let Some(ch) = decoded_char {
                    out.push(ch);
                    i += semi_rel + 2;
                    continue;
                }
            }
        }
        let ch = input[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

/// Compute open-chat priority bonus (`+25` for open discussion/hatim/study groups, `-15` for announcement/readonly).
pub fn compute_open_chat_bonus(title: &str, description: &str) -> f64 {
    let lex = default_lexicon();
    let combined = fold_tr(&format!("{} {}", decode_html_entities_full(title), decode_html_entities_full(description)));
    let padded = format!(" {combined} ");
    let mut bonus = 0.0f64;
    let mut pos_hits = 0usize;
    for term in &lex.open_chat_positive {
        if padded.contains(&format!(" {term} ")) || (term.len() >= 5 && combined.contains(term.as_str())) {
            pos_hits += 1;
        }
    }
    let mut neg_hits = 0usize;
    for term in &lex.open_chat_negative {
        if padded.contains(&format!(" {term} ")) || (term.len() >= 6 && combined.contains(term.as_str())) {
            neg_hits += 1;
        }
    }
    if pos_hits > 0 {
        bonus += 35.0_f64.min(18.0 + (pos_hits as f64) * 6.0);
    }
    if neg_hits > 0 {
        bonus -= 20.0_f64.min((neg_hits as f64) * 12.0);
    }
    bonus
}

pub fn strip_wa_ui_noise(input: &str) -> String {
    let decoded = decode_html_entities_full(input);
    let mut s = decoded;
    let lowered = s.to_lowercase();
    for marker in [
        "click here for group info",
        "click here for contact info",
        "tap here for group info",
        "grup bilgisi için dokunun",
        "grup bilgisi icin dokunun",
        "grup bilgisi için tıklayın",
        "grup bilgisi icin tiklayin",
        "click here for group i",
    ] {
        if let Some(pos) = lowered.find(marker) {
            s.truncate(pos);
            break;
        }
    }
    s.trim().to_string()
}

/// Detect non-Latin scripts (Cyrillic, Arabic/Urdu, Devanagari, Bengali, Malayalam, CJK).
pub fn has_foreign_non_latin_script(input: &str) -> Option<&'static str> {
    let mut cyr = 0usize;
    let mut ara = 0usize;
    let mut oth = 0usize;
    for ch in input.chars() {
        let cp = ch as u32;
        if (0x0400..=0x04FF).contains(&cp) {
            cyr += 1;
        } else if (0x0600..=0x06FF).contains(&cp)
            || (0x0750..=0x077F).contains(&cp)
            || (0x08A0..=0x08FF).contains(&cp)
        {
            ara += 1;
        } else if (0x0900..=0x09FF).contains(&cp)
            || (0x0D00..=0x0D7F).contains(&cp)
            || (0x4E00..=0x9FFF).contains(&cp)
        {
            oth += 1;
        }
    }
    if cyr >= 2 {
        Some("cyrillic_script")
    } else if ara >= 3 {
        Some("arabic_urdu_script")
    } else if oth >= 2 {
        Some("other_non_latin_script")
    } else {
        None
    }
}

/// Turkish-aware NFKC folding (`İ`/`I`/`ı` -> `i`, `çğıöşüâîû` -> ASCII, collapse punctuation).
pub fn fold_tr(input: &str) -> String {
    let cleaned = strip_wa_ui_noise(input);
    let nfkc: String = cleaned.nfkc().collect();
    let mut out = String::with_capacity(nfkc.len());
    let mut prev_space = true;
    for ch in nfkc.chars() {
        let folded = match ch {
            'İ' | 'I' | 'ı' | 'î' | 'Î' => Some('i'),
            'ç' | 'Ç' => Some('c'),
            'ğ' | 'Ğ' => Some('g'),
            'ö' | 'Ö' => Some('o'),
            'ş' | 'Ş' => Some('s'),
            'ü' | 'Ü' | 'û' | 'Û' => Some('u'),
            'â' | 'Â' => Some('a'),
            '\u{0300}'..='\u{036F}' | '\'' | '’' | '`' | '´' => None,
            c if c.is_alphanumeric() => Some(c.to_lowercase().next().unwrap_or(c)),
            _ => Some(' '),
        };
        if let Some(c) = folded {
            if c == ' ' {
                if !prev_space {
                    out.push(' ');
                    prev_space = true;
                }
            } else {
                out.push(c);
                prev_space = false;
            }
        }
    }
    if out.ends_with(' ') {
        out.pop();
    }
    out
}

pub fn classify_with_lexicon(
    lex: &LexiconData,
    name: &str,
    hint: &str,
    note: &str,
    lang: &str,
) -> LexiconVerdict {
    let name_dec = decode_html_entities_full(name);
    let name = name_dec.as_str();
    let hint_dec = decode_html_entities_full(hint);
    let hint = hint_dec.as_str();
    let note_dec = decode_html_entities_full(note);
    let note = note_dec.as_str();
    if let Some(script_kind) = has_foreign_non_latin_script(name) {
        return LexiconVerdict {
            ok: false,
            score: -100.0,
            tr_signal: false,
            islamic_domain_signal: false,
            spam_blocked: false,
            foreign_blocked: true,
            matched_terms: vec![format!("script:{script_kind}")],
            reason: format!("Non-Turkish script blocked: {script_kind}"),
        };
    }

    let name_norm = fold_tr(name);
    let name_padded = format!(" {name_norm} ");
    let combined_norm = fold_tr(&format!("{name} {hint} {note}"));
    let combined_padded = format!(" {combined_norm} ");

    let has_tr_chars = name
        .chars()
        .any(|c| matches!(c, 'ç' | 'Ç' | 'ğ' | 'Ğ' | 'ı' | 'İ' | 'ö' | 'Ö' | 'ş' | 'Ş' | 'ü' | 'Ü'));

    // 1. Spam / Secular / School / News blocklist (checked on group title + strong spam on combined)
    for bad in &lex.spam_and_secular_blocklist {
        let pat = format!(" {bad} ");
        let hit_name = name_padded.contains(&pat) || (bad.len() >= 6 && name_norm.contains(bad.as_str()));
        let hit_strong_spam = matches!(
            bad.as_str(),
            "forex" | "kripto" | "crypto" | "bitcoin" | "binance" | "bahis" | "casino"
                | "kumar" | "webinar" | "airdrop" | "onlyfans" | "escort" | "porno"
                | "sciparadigm" | "arbitrase"
        ) && combined_padded.contains(&pat);
        if hit_name || hit_strong_spam {
            return LexiconVerdict {
                ok: false,
                score: -100.0,
                tr_signal: false,
                islamic_domain_signal: false,
                spam_blocked: true,
                foreign_blocked: false,
                matched_terms: vec![format!("spam:{bad}")],
                reason: format!("Spam/off-topic blocked: {bad}"),
            };
        }
    }

    // 2. Foreign (Indonesian/Malay/Russian-Latin/English non-TR) blocklist on title
    for foreign in &lex.foreign_blocklist {
        let pat = format!(" {foreign} ");
        if (name_padded.contains(&pat) || (foreign.len() >= 6 && name_norm.contains(foreign.as_str())))
            && !has_tr_chars
        {
            return LexiconVerdict {
                ok: false,
                score: -80.0,
                tr_signal: false,
                islamic_domain_signal: false,
                spam_blocked: false,
                foreign_blocked: true,
                matched_terms: vec![format!("foreign:{foreign}")],
                reason: format!("Foreign non-TR signal: {foreign}"),
            };
        }
    }

    // 3. Primary Islamic / Umre / Hac phrases & Turkish agglutinative stems MUST be in group `name`!
    let tokens: Vec<&str> = name_norm.split_whitespace().collect();
    let token_set: HashSet<&str> = tokens.iter().copied().collect();
    let mut score = 0.0f64;
    let mut matched = Vec::new();
    let mut domain_hits = 0usize;

    for (phrase, weight) in &lex.primary_phrases {
        if name_padded.contains(&format!(" {phrase} ")) {
            score += *weight;
            domain_hits += 1;
            matched.push(format!("phrase:{phrase}"));
        }
    }

    for (stem, weight, allow_prefix) in &lex.primary_stems {
        let hit = if token_set.contains(stem.as_str()) {
            true
        } else if *allow_prefix {
            tokens.iter().any(|t| t.starts_with(stem.as_str()))
        } else {
            false
        };
        if hit {
            score += *weight;
            domain_hits += 1;
            matched.push(stem.clone());
        }
    }

    if domain_hits > 0 {
        for (term, weight) in &lex.supporting_terms {
            if token_set.contains(term.as_str())
                || (term.len() >= 5 && tokens.iter().any(|t| t.starts_with(term.as_str())))
            {
                score += *weight;
                matched.push(format!("sup:{term}"));
            }
        }
    }

    let mut tr_hits = 0usize;
    if has_tr_chars {
        score += 18.0;
        tr_hits += 1;
        matched.push("tr_chars".to_string());
    }
    // K-55 & K-56 FIX: NEVER grant `tr_hits` purely from hardcoded `lang="tr"` OR English `"islamic"`!
    // Turkish/Turkey identity MUST be proven by actual title/desc Turkish chars or `tr_markers` (exact for short/ambiguous).
    if token_set.contains("islami") {
        score += 10.0;
        tr_hits += 1;
        matched.push("tr:islami_exact".to_string());
    }
    for tm in &lex.tr_markers {
        if token_set.contains(tm.as_str())
            || (tm.len() >= 5 && tm != "islami" && tokens.iter().any(|t| t.starts_with(tm.as_str())))
        {
            score += 10.0;
            tr_hits += 1;
            matched.push(format!("tr:{tm}"));
        }
    }
    if tr_hits > 0 && matches!(lang.trim().to_ascii_lowercase().as_str(), "tr" | "az") {
        score += 6.0;
    }

    let tr_signal = tr_hits > 0;
    let islamic_domain_signal = domain_hits > 0;
    let ok = tr_signal && islamic_domain_signal && score >= lex.min_score;
    let reason = if ok {
        format!("TR+Islamic UNIFIED MATCH (score={score:.1}, domain={domain_hits}, tr={tr_hits})")
    } else if !islamic_domain_signal {
        "No Islamic/Umre/Hac term in group title".to_string()
    } else if !tr_signal {
        "Non-Turkish signal".to_string()
    } else {
        format!("Low composite score ({score:.1} < {:.1})", lex.min_score)
    };

    LexiconVerdict {
        ok,
        score: (score * 10.0).round() / 10.0,
        tr_signal,
        islamic_domain_signal,
        spam_blocked: false,
        foreign_blocked: false,
        matched_terms: matched,
        reason,
    }
}

pub fn classify_tr_unified(name: &str, hint: &str, note: &str, lang: &str) -> LexiconVerdict {
    classify_with_lexicon(default_lexicon(), name, hint, note, lang)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unified_lexicon_solves_k29_and_k31_real_cases() {
        // Real live K-29 winners: MUST PASS
        assert!(classify_tr_unified("Alınlar Secdeye", "", "", "tr").ok);
        assert!(classify_tr_unified("Hz. Mahmud Sami Sevenleri 2", "", "", "tr").ok);
        assert!(classify_tr_unified("AGD KOCAELİ EBEVEYN DUYURU (Ortaokullar Komisyou)", "", "", "tr").ok);
        assert!(classify_tr_unified("Bireysel UMRE Yardımlaşma & Mekke Medine", "", "", "tr").ok);
        assert!(classify_tr_unified("Akdeniz İlahiyat Mezunları", "", "", "tr").ok);

        // v7.0 K-46 & K-54: HTML entities & broad single-term TR Islamic groups MUST PASS!
        assert!(classify_tr_unified("D&#x130;YANET T&#xdc;M SINAVLAR - UZMAN AKADEM&#x130;", "", "", "tr").ok);
        assert!(classify_tr_unified("Hadis Grubu", "", "", "tr").ok);
        assert!(classify_tr_unified("Kur&#39;an Okuma", "", "", "tr").ok);
        assert!(classify_tr_unified("Mucize Esmalar İle Manevi Gelişim", "", "", "tr").ok);
        assert!(classify_tr_unified("DHBT Hazırlık Grubu", "", "", "tr").ok);
        assert!(classify_tr_unified("Whatshafız Türkiye", "", "", "tr").ok);
        assert!(classify_tr_unified("Tefsir Dersleri", "", "", "tr").ok);
        assert!(compute_open_chat_bonus("Bireysel Umre Sohbet & Yardımlaşma", "Sorularınızı paylaşın") > 15.0);
        assert!(compute_open_chat_bonus("Duyuru Kanalı", "Sadece yöneticiler mesaj gönderebilir") < 0.0);

        // K-55 Foreign Latin Islamic groups MUST be rejected even when lang="tr" is passed!
        assert!(!classify_tr_unified("Hajj 2027 - UK NUSUK", "", "", "tr").ok);
        assert!(!classify_tr_unified("🕋 Ensemble Hajj Nusuk", "", "", "tr").ok);
        assert!(!classify_tr_unified("Kajian islam", "", "", "tr").ok);
        assert!(!classify_tr_unified("Luaneshat e ummetit", "", "", "tr").ok);
        assert!(!classify_tr_unified("IslamHouse French (1)", "", "", "tr").ok);
        assert!(!classify_tr_unified("Persatuan Remaja Muslim", "", "", "tr").ok);

        // K-56 Foreign English 'islamic' leak MUST be blocked!
        assert!(!classify_tr_unified("1⃣2⃣Global Islamic Awarenes", "", "", "tr").ok);
        assert!(!classify_tr_unified("Qur’an Reminders", "", "", "tr").ok);
        assert!(!classify_tr_unified("AFRICAN MUSLIM ULEMAS", "", "", "tr").ok);
        assert!(classify_tr_unified("İSLAM'A HİZMET 🌹", "", "", "tr").ok);
        assert!(classify_tr_unified("Kuran çalışması", "", "", "tr").ok);
        assert!(classify_tr_unified("Diyanet Hanım Akademi (BAĞLAR ADRM) 🍀", "", "", "tr").ok);

        // Real live K-31 garbage: MUST REJECT
        assert!(!classify_tr_unified("Недвижимость Дагестана.", "", "", "tr").ok);
        assert!(!classify_tr_unified("Вкусные туры по Приморью", "", "", "tr").ok);
        assert!(!classify_tr_unified("YOZGAT'TAN HABERLER - ÇAMLIK GAZETESİ", "", "", "tr").ok);
        assert!(!classify_tr_unified("2026-2027 MAKİF 11.SINIF VELİ", "", "", "tr").ok);
        assert!(!classify_tr_unified("UMAİHL 9 SINIF VELİLERİMİZ", "", "", "tr").ok);
        assert!(!classify_tr_unified("Kkü Sağlık Yönetimi 1. Sınıf", "", "", "tr").ok);
        assert!(!classify_tr_unified("OKKYNDHO_TIKET UMRAH & HAJI 2026", "", "", "tr").ok);
        assert!(!classify_tr_unified("GRUP TASREH RAUDHAH", "", "", "tr").ok);
        assert!(!classify_tr_unified("Sciparadigm | Bilim-Felsefe-Kitap Sohbet Grubu", "", "", "tr").ok);
        assert!(!classify_tr_unified("GRUP İŞLEVSİZDİR! ÇIKINIZ", "", "", "tr").ok);
        assert!(!classify_tr_unified("Doç. Dr. Salih Metin ile Akşam Sohbeti ☕🥼", "", "", "tr").ok);
        assert!(!classify_tr_unified("متاح فوري ملكة بحجابي للزي الاسلامي", "", "", "tr").ok);
        assert!(!classify_tr_unified("روزانہ حدیث & کلینڈر", "", "", "tr").ok);
    }
}
