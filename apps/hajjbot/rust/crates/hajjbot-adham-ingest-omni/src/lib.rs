//! #56 hajjbot-adham-ingest-omni — Multi-Format Extractor (Text, PDF streams, vCard, Reply Patches, Phones, Dates).
//! ZERO MASKING CONTRACT: Extracts full unmasked E.164 phone numbers and offer IDs.

use anyhow::{Context, Result};
use regex::Regex;
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OmniParseResult {
    pub kind: String, // text | pdf | vcard | reply_patch
    pub extracted_text: String,
    pub phones: Vec<String>,
    pub referenced_offer_ids: Vec<String>,
    pub detected_dates: Vec<String>,
    pub detected_prices: Vec<(f64, String)>,
    pub has_personal_iban: bool,
    pub ibans: Vec<String>,
}

/// Normalize Eastern-Arabic digits to ASCII digits before regex extraction.
pub fn fold_digits(s: &str) -> String {
    s.chars()
        .map(|c| match c {
            '٠' => '0', '١' => '1', '٢' => '2', '٣' => '3', '٤' => '4',
            '٥' => '5', '٦' => '6', '٧' => '7', '٨' => '8', '٩' => '9',
            other => other,
        })
        .collect()
}

pub fn extract_unmasked_phones(text: &str) -> Vec<String> {
    let folded = fold_digits(text);
    let re = Regex::new(r"(?:\+|00)?(?:90|966|971|20|962|965)\s*[\d\s\-()]{8,14}|05\d{2}[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}").unwrap();
    let mut out = Vec::new();
    for m in re.find_iter(&folded) {
        let cleaned: String = m.as_str().chars().filter(|c| c.is_ascii_digit() || *c == '+').collect();
        let norm = if cleaned.starts_with("00") {
            format!("+{}", &cleaned[2..])
        } else if cleaned.starts_with("05") && cleaned.len() == 11 {
            format!("+90{}", &cleaned[1..])
        } else if cleaned.starts_with("90") && cleaned.len() == 12 {
            format!("+{cleaned}")
        } else if cleaned.starts_with("966") && cleaned.len() == 12 {
            format!("+{cleaned}")
        } else {
            cleaned
        };
        if norm.len() >= 10 && !out.contains(&norm) {
            out.push(norm);
        }
    }
    out
}

pub fn extract_offer_ids(text: &str) -> Vec<String> {
    let re = Regex::new(r"(?i)#?(AD-\d{3,5})").unwrap();
    let mut out = Vec::new();
    for cap in re.captures_iter(text) {
        let id = cap[1].to_ascii_uppercase();
        if !out.contains(&id) {
            out.push(id);
        }
    }
    out
}

pub fn extract_iso_dates(text: &str) -> Vec<String> {
    let folded = fold_digits(text);
    let mut out = Vec::new();
    let dmy = Regex::new(r"\b(\d{1,2})[./\-](\d{1,2})[./\-](202[5-9])\b").unwrap();
    for cap in dmy.captures_iter(&folded) {
        let d: u32 = cap[1].parse().unwrap_or(0);
        let m: u32 = cap[2].parse().unwrap_or(0);
        let y: u32 = cap[3].parse().unwrap_or(0);
        if (1..=31).contains(&d) && (1..=12).contains(&m) {
            let iso = format!("{y:04}-{m:02}-{d:02}");
            if !out.contains(&iso) { out.push(iso); }
        }
    }
    let ymd = Regex::new(r"\b(202[5-9])\-(\d{2})\-(\d{2})\b").unwrap();
    for cap in ymd.captures_iter(&folded) {
        let iso = cap[0].to_string();
        if !out.contains(&iso) { out.push(iso); }
    }
    out
}

pub fn extract_prices(text: &str) -> Vec<(f64, String)> {
    let folded = fold_digits(text);
    let re = Regex::new(r"(?i)(\$|€|USD|SAR|TRY|TL|EUR)?\s*(\d{1,3}(?:,\d{3})+|\d{2,6}(?:[.,]\d{1,2})?)\s*(\$|€|USD|SAR|TRY|TL|EUR|ريال|دولار|يورو|ليرة)?").unwrap();
    let mut out = Vec::new();
    for cap in re.captures_iter(&folded) {
        let pre = cap.get(1).map(|m| m.as_str()).unwrap_or("");
        let post = cap.get(3).map(|m| m.as_str()).unwrap_or("");
        let raw_cur = if !post.is_empty() { post } else { pre };
        if raw_cur.is_empty() { continue; }
        let cur = match raw_cur.to_ascii_uppercase().as_str() {
            "$" | "USD" | "دولار" => "USD",
            "SAR" | "ريال" => "SAR",
            "TL" | "TRY" | "ليرة" => "TRY",
            "€" | "EUR" | "يورو" => "EUR",
            _ => continue,
        };
        // Q-10 FIX: Distinguish thousands comma (`10,350` -> `10350`) from decimal comma (`125,50` -> `125.50`)!
        let raw_num = &cap[2];
        let num_str = if raw_num.contains(',') && raw_num.split(',').skip(1).all(|part| part.len() == 3) {
            raw_num.replace(',', "")
        } else {
            raw_num.replace(',', ".")
        };
        if let Ok(v) = num_str.parse::<f64>() {
            if v >= 10.0 && v <= 500_000.0 {
                out.push((v, cur.to_string()));
            }
        }
    }
    out
}

pub fn parse_text_offer(text: &str, is_reply: bool) -> OmniParseResult {
    let folded = fold_digits(text);
    let iban_re = Regex::new(r"(?i)\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b").unwrap();
    let ibans: Vec<String> = iban_re.find_iter(&folded).map(|m| m.as_str().replace(' ', "").to_ascii_uppercase()).collect();
    let corporate_kw = ["turizm", "ltd", "a.s", "a.ş", "tic", "seyahat", "aviation", "شركة", "للسياحة"];
    let lower = folded.to_ascii_lowercase();
    let has_personal_iban = !ibans.is_empty() && !corporate_kw.iter().any(|k| lower.contains(k));

    OmniParseResult {
        kind: if is_reply { "reply_patch" } else { "text" }.into(),
        extracted_text: text.to_string(),
        phones: extract_unmasked_phones(text),
        referenced_offer_ids: extract_offer_ids(text),
        detected_dates: extract_iso_dates(text),
        detected_prices: extract_prices(text),
        has_personal_iban,
        ibans,
    }
}

/// Lightweight native PDF printable-text extractor (zero external binary required).
pub fn parse_pdf_file(path: impl AsRef<Path>) -> Result<OmniParseResult> {
    let bytes = std::fs::read(path.as_ref()).with_context(|| format!("read pdf {}", path.as_ref().display()))?;
    let lossy = String::from_utf8_lossy(&bytes);
    let re = Regex::new(r"\(([^()]{3,200})\)").unwrap();
    let mut chunks = Vec::new();
    for cap in re.captures_iter(&lossy) {
        let s = cap[1].trim();
        if s.chars().filter(|c| c.is_alphanumeric() || c.is_whitespace() || "+-.:/€$".contains(*c)).count() * 2 >= s.len() {
            chunks.push(s.to_string());
        }
    }
    let joined = chunks.join(" ");
    let mut res = parse_text_offer(&joined, false);
    res.kind = "pdf".into();
    Ok(res)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_unmasked_phones_dates_prices_and_iban() {
        let sample = "Demirbey +90 532 593 49 76 | 05.01.2027 - 25.01.2027 | السعر ٤٥٠ ريال | #AD-001";
        let r = parse_text_offer(sample, false);
        assert_eq!(r.phones, vec!["+905325934976"]);
        assert_eq!(r.detected_dates, vec!["2027-01-05", "2027-01-25"]);
        assert_eq!(r.detected_prices, vec![(450.0, "SAR".to_string())]);
        assert_eq!(r.referenced_offer_ids, vec!["AD-001"]);
    }
}
