//! #70 hajjbot-adham-phone-intel — Multi-Country E.164 Phone Intelligence (+20/+966/+90/+971/+962/+965/+974/+973/+968),
//! Digit-Length & Dropped-Digit Detector, iOS Bi-Di LRI/NBSP/PDI Armor, Clickable `wa.me/` & Email/@Handle Extractor.
//! ZERO MASKING CONTRACT: Every phone is ALWAYS stored and returned 100% full and unmasked!

use regex::Regex;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ResolvedPhone {
    pub raw: String,
    pub e164: String,           // e.g. "+201117254399"
    pub display_bidi: String,   // e.g. "\u{2066}+20\u{00A0}111\u{00A0}725\u{00A0}4399\u{2069}"
    pub wa_me_url: String,      // e.g. "https://wa.me/201117254399"
    pub country_iso: String,    // "EG" | "SA" | "TR" | "AE" | "JO" | "KW" | "QA" | "BH" | "OM" | "UNKNOWN"
    pub country_ar: String,     // "مصر" | "السعودية" | "تركيا" | ...
    pub flag: String,           // "🇪🇬" | "🇸🇦" | "🇹🇷" | ...
    pub confidence: String,     // "high" | "medium" | "needs_review"
    pub warning_ar: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ContactIntelReport {
    pub ok: bool,
    pub phones: Vec<ResolvedPhone>,
    pub emails: Vec<String>,
    pub handles: Vec<String>,
    pub needs_footer_recheck: bool,
    pub warnings: Vec<String>,
}

pub fn fold_eastern_digits(s: &str) -> String {
    s.chars()
        .map(|c| match c {
            '٠' => '0', '١' => '1', '٢' => '2', '٣' => '3', '٤' => '4',
            '٥' => '5', '٦' => '6', '٧' => '7', '٨' => '8', '٩' => '9',
            other => other,
        })
        .collect()
}

/// Format an E.164 phone with Unicode LRI (\u2066) + Non-Breaking Spaces (\u00A0) + PDI (\u2069)
/// so iOS WhatsApp RTL NEVER reverses or line-wraps a phone number!
pub fn format_bidi_e164(e164: &str) -> String {
    let digits: String = e164.chars().filter(|c| c.is_ascii_digit()).collect();
    let grouped = if let Some(rest) = digits.strip_prefix("966") {
        if rest.len() == 9 {
            format!("+966\u{00A0}{}\u{00A0}{}\u{00A0}{}", &rest[..2], &rest[2..5], &rest[5..])
        } else {
            format!("+966\u{00A0}{rest}")
        }
    } else if let Some(rest) = digits.strip_prefix("20") {
        if rest.len() == 10 {
            format!("+20\u{00A0}{}\u{00A0}{}\u{00A0}{}", &rest[..3], &rest[3..6], &rest[6..])
        } else {
            format!("+20\u{00A0}{rest}")
        }
    } else if let Some(rest) = digits.strip_prefix("90") {
        if rest.len() == 10 {
            format!("+90\u{00A0}{}\u{00A0}{}\u{00A0}{}\u{00A0}{}", &rest[..3], &rest[3..6], &rest[6..8], &rest[8..])
        } else {
            format!("+90\u{00A0}{rest}")
        }
    } else if let Some(rest) = digits.strip_prefix("971") {
        if rest.len() == 9 {
            format!("+971\u{00A0}{}\u{00A0}{}\u{00A0}{}", &rest[..2], &rest[2..5], &rest[5..])
        } else {
            format!("+971\u{00A0}{rest}")
        }
    } else if let Some(rest) = digits.strip_prefix("962") {
        if rest.len() == 9 {
            format!("+962\u{00A0}{}\u{00A0}{}\u{00A0}{}", &rest[..2], &rest[2..5], &rest[5..])
        } else {
            format!("+962\u{00A0}{rest}")
        }
    } else if let Some(rest) = digits.strip_prefix("965") {
        format!("+965\u{00A0}{rest}")
    } else if let Some(rest) = digits.strip_prefix("974") {
        format!("+974\u{00A0}{rest}")
    } else if let Some(rest) = digits.strip_prefix("973") {
        format!("+973\u{00A0}{rest}")
    } else if let Some(rest) = digits.strip_prefix("968") {
        format!("+968\u{00A0}{rest}")
    } else {
        e164.trim().to_string()
    };
    format!("\u{2066}{grouped}\u{2069}")
}

fn country_meta(iso: &str) -> (&'static str, &'static str) {
    match iso {
        "EG" => ("مصر", "🇪🇬"),
        "SA" => ("السعودية", "🇸🇦"),
        "TR" => ("تركيا", "🇹🇷"),
        "AE" => ("الإمارات", "🇦🇪"),
        "JO" => ("الأردن", "🇯🇴"),
        "KW" => ("الكويت", "🇰🇼"),
        "QA" => ("قطر", "🇶🇦"),
        "BH" => ("البحرين", "🇧🇭"),
        "OM" => ("عُمان", "🇴🇲"),
        _ => ("دولي", "🌐"),
    }
}

fn infer_context_country(context: &str) -> Option<&'static str> {
    let low = context.to_lowercase();
    if low.contains("tursab") || low.contains("türsab") || low.contains("ankara") || low.contains("istanbul")
        || low.contains("kayseri") || low.contains("sabiha") || low.contains("turizm") || low.contains("uçuş")
        || low.contains("direkt") || low.contains("esb") || low.contains("saw")
    {
        return Some("TR");
    }
    if low.contains("مصر") || low.contains("القاهرة") || low.contains("جنيه") || low.contains("مدرار")
        || low.contains("medrar") || low.contains("egp") || low.contains("cairo")
    {
        return Some("EG");
    }
    if low.contains("دبي") || low.contains("الشارقة") || low.contains("درهم") || low.contains("dubai") || low.contains("aed") {
        return Some("AE");
    }
    if low.contains("عمان") && low.contains("الأردن") || low.contains("jod") {
        return Some("JO");
    }
    if low.contains("السعودية") || low.contains("مكة") || low.contains("المدينة") || low.contains("ريال")
        || low.contains("نسك") || low.contains("الحرم") || low.contains("sar")
    {
        return Some("SA");
    }
    None
}

fn classify_single_phone(raw: &str, context: &str, has_eg_sibling: bool) -> Option<ResolvedPhone> {
    let folded = fold_eastern_digits(raw);
    let mut cleaned: String = folded.chars().filter(|c| c.is_ascii_digit() || *c == '+').collect();
    if cleaned.starts_with("00") {
        cleaned = format!("+{}", &cleaned[2..]);
    }
    let digits_only: String = cleaned.chars().filter(|c| c.is_ascii_digit()).collect();
    if digits_only.len() < 8 || digits_only.len() > 15 {
        return None;
    }

    let ctx_country = infer_context_country(context);

    // 1. Explicit international country codes (+20, +966, +90, +971, +962, +965, +974, +973, +968)
    let explicit: Option<(&str, String)> = if cleaned.starts_with("+20") || (digits_only.starts_with("201") && digits_only.len() == 12) {
        Some(("EG", format!("+{digits_only}")))
    } else if cleaned.starts_with("+966") || (digits_only.starts_with("9665") && digits_only.len() == 12) {
        Some(("SA", format!("+{digits_only}")))
    } else if cleaned.starts_with("+90") || (digits_only.starts_with("905") && digits_only.len() == 12) {
        Some(("TR", format!("+{digits_only}")))
    } else if cleaned.starts_with("+971") || (digits_only.starts_with("9715") && digits_only.len() == 12) {
        Some(("AE", format!("+{digits_only}")))
    } else if cleaned.starts_with("+962") || (digits_only.starts_with("9627") && digits_only.len() == 12) {
        Some(("JO", format!("+{digits_only}")))
    } else if cleaned.starts_with("+965") {
        Some(("KW", format!("+{digits_only}")))
    } else if cleaned.starts_with("+974") {
        Some(("QA", format!("+{digits_only}")))
    } else if cleaned.starts_with("+973") {
        Some(("BH", format!("+{digits_only}")))
    } else if cleaned.starts_with("+968") {
        Some(("OM", format!("+{digits_only}")))
    } else {
        None
    };

    if let Some((iso, e164)) = explicit {
        let (ar, flag) = country_meta(iso);
        let wa_digits: String = e164.chars().filter(|c| c.is_ascii_digit()).collect();
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format_bidi_e164(&e164),
            wa_me_url: format!("https://wa.me/{wa_digits}"),
            e164,
            country_iso: iso.into(),
            country_ar: ar.into(),
            flag: flag.into(),
            confidence: "high".into(),
            warning_ar: None,
        });
    }

    // 2. Local patterns — NEVER blindly assume a single country!
    // Egypt mobile: 010 / 011 / 012 / 015 + 8 digits = 11 digits EXACTLY!
    if digits_only.len() == 11
        && (digits_only.starts_with("010")
            || digits_only.starts_with("011")
            || digits_only.starts_with("012")
            || digits_only.starts_with("015"))
    {
        let e164 = format!("+20{}", &digits_only[1..]);
        let (ar, flag) = country_meta("EG");
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format_bidi_e164(&e164),
            wa_me_url: format!("https://wa.me/20{}", &digits_only[1..]),
            e164,
            country_iso: "EG".into(),
            country_ar: ar.into(),
            flag: flag.into(),
            confidence: "high".into(),
            warning_ar: None,
        });
    }

    // CRITICAL CATCH (Q-03): 10-digit `010`/`011`/`012`/`015` when Egypt context or Egypt sibling exists!
    // Catches dropped digit like `01117254399` misread as `0117254399` (10 digits)!
    if digits_only.len() == 10
        && (digits_only.starts_with("010")
            || digits_only.starts_with("011")
            || digits_only.starts_with("012")
            || digits_only.starts_with("015"))
    {
        if has_eg_sibling || ctx_country == Some("EG") || !digits_only.starts_with("011") {
            let e164 = format!("+20{}", &digits_only[1..]);
            let (ar, flag) = country_meta("EG");
            return Some(ResolvedPhone {
                raw: raw.trim().into(),
                display_bidi: format_bidi_e164(&e164),
                wa_me_url: format!("https://wa.me/20{}", &digits_only[1..]),
                e164,
                country_iso: "EG".into(),
                country_ar: ar.into(),
                flag: flag.into(),
                confidence: "needs_review".into(),
                warning_ar: Some("رقم مصري محتمل ينقصه رقم واحد (10 أرقام بدل 11) — يلزم إعادة قراءة الشريط السفلي بدقة".into()),
            });
        }
        // Otherwise 10-digit 011 in Saudi context = Riyadh landline (+966 11 ...)
        let e164 = format!("+966{}", &digits_only[1..]);
        let (ar, flag) = country_meta("SA");
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format_bidi_e164(&e164),
            wa_me_url: format!("https://wa.me/966{}", &digits_only[1..]),
            e164,
            country_iso: "SA".into(),
            country_ar: ar.into(),
            flag: flag.into(),
            confidence: "medium".into(),
            warning_ar: None,
        });
    }

    // Turkey mobile: 05xx = 11 digits EXACTLY -> +90
    if digits_only.len() == 11 && digits_only.starts_with("05") {
        let e164 = format!("+90{}", &digits_only[1..]);
        let (ar, flag) = country_meta("TR");
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format_bidi_e164(&e164),
            wa_me_url: format!("https://wa.me/90{}", &digits_only[1..]),
            e164,
            country_iso: "TR".into(),
            country_ar: ar.into(),
            flag: flag.into(),
            confidence: "high".into(),
            warning_ar: None,
        });
    }

    // Saudi Arabia vs UAE mobile: 05x = 10 digits EXACTLY!
    if digits_only.len() == 10 && digits_only.starts_with("05") {
        let iso = if ctx_country == Some("AE") { "AE" } else { "SA" };
        let cc = if iso == "AE" { "971" } else { "966" };
        let e164 = format!("+{cc}{}", &digits_only[1..]);
        let (ar, flag) = country_meta(iso);
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format_bidi_e164(&e164),
            wa_me_url: format!("https://wa.me/{cc}{}", &digits_only[1..]),
            e164,
            country_iso: iso.into(),
            country_ar: ar.into(),
            flag: flag.into(),
            confidence: "high".into(),
            warning_ar: None,
        });
    }

    // Saudi unified 9200xxxxx (9 digits)
    if digits_only.len() == 9 && digits_only.starts_with("9200") {
        let e164 = format!("+966{digits_only}");
        let (ar, flag) = country_meta("SA");
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format_bidi_e164(&e164),
            wa_me_url: format!("https://wa.me/966{digits_only}"),
            e164,
            country_iso: "SA".into(),
            country_ar: ar.into(),
            flag: flag.into(),
            confidence: "high".into(),
            warning_ar: None,
        });
    }

    // Jordan mobile: 077/078/079 (10 digits)
    if digits_only.len() == 10 && (digits_only.starts_with("077") || digits_only.starts_with("078") || digits_only.starts_with("079")) {
        let e164 = format!("+962{}", &digits_only[1..]);
        let (ar, flag) = country_meta("JO");
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format_bidi_e164(&e164),
            wa_me_url: format!("https://wa.me/962{}", &digits_only[1..]),
            e164,
            country_iso: "JO".into(),
            country_ar: ar.into(),
            flag: flag.into(),
            confidence: "high".into(),
            warning_ar: None,
        });
    }

    // Unrecognized length/prefix (e.g. garbled 01401676680 — 11 digits starting with 014 instead of 010/011/012/015!)
    if digits_only.len() == 11 && digits_only.starts_with("01") {
        return Some(ResolvedPhone {
            raw: raw.trim().into(),
            display_bidi: format!("\u{2066}{digits_only}\u{2069}"),
            wa_me_url: String::new(),
            e164: digits_only,
            country_iso: "UNKNOWN".into(),
            country_ar: "غير مؤكد".into(),
            flag: "⚠️".into(),
            confidence: "needs_review".into(),
            warning_ar: Some("بادئة غير قياسية (014... من 11 رقماً) — احتمال تبديل أرقام أثناء القراءة (مثل 0104 → 0140)؛ يلزم فحص الشريط السفلي".into()),
        });
    }

    None
}

/// Extract & resolve all international phones, emails, and `@handles` from raw text + context.
pub fn analyze_contacts(text: &str, context_hint: &str) -> ContactIntelReport {
    let folded = fold_eastern_digits(text);
    let combined_ctx = format!("{context_hint} {folded}");

    // Extract emails & @handles
    let email_re = Regex::new(r"(?i)[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}").unwrap();
    let mut emails: Vec<String> = Vec::new();
    for m in email_re.find_iter(&folded) {
        let e = m.as_str().to_ascii_lowercase();
        if !emails.contains(&e) {
            emails.push(e);
        }
    }

    let handle_re = Regex::new(r"(?:^|[\s(|])(@[A-Za-z][A-Za-z0-9._]{2,30})").unwrap();
    let mut handles: Vec<String> = Vec::new();
    for cap in handle_re.captures_iter(&folded) {
        let h = cap[1].to_string();
        if !emails.iter().any(|e| e.contains(&h[1..].to_ascii_lowercase())) && !handles.contains(&h) {
            handles.push(h);
        }
    }

    // Collect raw phone candidates (international + wa.me + local 9-12 digit sequences with any spacing)
    let phone_re = Regex::new(
        r"(?:https?://wa\.me/(\d{10,15}))|((?:\+|00)(?:966|971|962|965|974|973|968|90|20)[\s\-()]*\d(?:[\s\-()]*\d){7,11})|\b(0\d(?:[\s\-]?\d){8,10})\b|\b(9200\d{5})\b"
    ).unwrap();
    let mut raw_candidates: Vec<String> = Vec::new();
    for cap in phone_re.captures_iter(&folded) {
        if let Some(m) = cap.get(1) {
            raw_candidates.push(format!("+{}", m.as_str()));
        } else if let Some(m) = cap.get(2) {
            raw_candidates.push(m.as_str().to_string());
        } else if let Some(m) = cap.get(3) {
            raw_candidates.push(m.as_str().to_string());
        } else if let Some(m) = cap.get(4) {
            raw_candidates.push(m.as_str().to_string());
        }
    }

    // Detect if any sibling candidate is a valid 11-digit Egyptian mobile
    let has_eg_sibling = raw_candidates.iter().any(|c| {
        let d: String = c.chars().filter(|ch| ch.is_ascii_digit()).collect();
        (d.len() == 11 && (d.starts_with("010") || d.starts_with("011") || d.starts_with("012") || d.starts_with("015")))
            || (d.len() == 12 && d.starts_with("201"))
    });

    let mut phones: Vec<ResolvedPhone> = Vec::new();
    let mut warnings: Vec<String> = Vec::new();
    let mut needs_footer_recheck = false;

    for cand in &raw_candidates {
        if let Some(rp) = classify_single_phone(cand, &combined_ctx, has_eg_sibling) {
            if !phones.iter().any(|p| p.e164 == rp.e164) {
                if rp.confidence == "needs_review" {
                    needs_footer_recheck = true;
                }
                if let Some(ref w) = rp.warning_ar {
                    warnings.push(format!("{}: {w}", rp.raw));
                }
                phones.push(rp);
            }
        }
    }

    ContactIntelReport {
        ok: true,
        phones,
        emails,
        handles,
        needs_footer_recheck,
        warnings,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resolves_egypt_saudi_turkey_and_catches_dropped_or_swapped_digits() {
        // Real Medrar poster phones (Egypt +20) + email
        let medrar = analyze_contacts("01117254399 | 01041676680 | medrartours@gmail.com | @Medrar.Travel", "مدرار");
        assert!(!medrar.needs_footer_recheck);
        assert_eq!(medrar.phones.len(), 2);
        assert_eq!(medrar.phones[0].e164, "+201117254399");
        assert_eq!(medrar.phones[0].country_iso, "EG");
        assert!(medrar.phones[0].display_bidi.starts_with('\u{2066}'));
        assert!(medrar.phones[0].display_bidi.ends_with('\u{2069}'));
        assert_eq!(medrar.phones[1].e164, "+201041676680");
        assert_eq!(medrar.emails, vec!["medrartours@gmail.com"]);
        assert_eq!(medrar.handles, vec!["@Medrar.Travel"]);

        // Catches the exact Q-03 OCR bugs: dropped digit 0117254399 & swapped 01401676680!
        let bad_medrar = analyze_contacts("0117254399 / 01401676680", "مدرار");
        assert!(bad_medrar.needs_footer_recheck);
        assert!(bad_medrar.warnings.len() >= 2);

        // Real Saudi 10-digit mobile 0549449501 -> +966 54 944 9501
        let sa = analyze_contacts("ندى اجياد 0549449501", "مكة المكرمة");
        assert_eq!(sa.phones[0].e164, "+966549449501");
        assert_eq!(sa.phones[0].country_iso, "SA");
        assert_eq!(sa.phones[0].wa_me_url, "https://wa.me/966549449501");

        // Real Turkey 11-digit mobile 0532 593 49 76 -> +90 532 593 49 76
        let tr = analyze_contacts("Demirbey 0532 593 49 76 ESB->MED", "Ankara Direkt");
        assert_eq!(tr.phones[0].e164, "+905325934976");
        assert_eq!(tr.phones[0].country_iso, "TR");
    }
}
