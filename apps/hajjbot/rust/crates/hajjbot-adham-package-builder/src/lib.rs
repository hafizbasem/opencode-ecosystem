//! #61 hajjbot-adham-package-builder — Automatic Flight <-> Hotel Date-Overlap Cross-Matcher,
//! Spacious Bi-Di-Safe Arabic Card Formatter (ZERO MASKING, ZERO CHIT-CHAT) & CSV Export.

use anyhow::Result;
use chrono::NaiveDate;
use hajjbot_adham_domain_intel::find_overlapping_islamic_events;
use hajjbot_adham_memory::{OfferRecord, normalize_ar_tr, wrap_ltr_isolate};
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CrossMatch {
    pub matched_offer_id: String,
    pub matched_type: String,
    pub matched_title_ar: String,
    pub city: String,
    pub overlap_note_ar: String,
}

fn date_span(o: &OfferRecord) -> Option<(NaiveDate, NaiveDate)> {
    let mut mins: Vec<NaiveDate> = Vec::new();
    let mut maxs: Vec<NaiveDate> = Vec::new();
    if let Ok(d) = NaiveDate::parse_from_str(o.date_from.trim(), "%Y-%m-%d") { mins.push(d); }
    if let Ok(d) = NaiveDate::parse_from_str(o.date_to.trim(), "%Y-%m-%d") { maxs.push(d); }
    for it in &o.items {
        if let Ok(d) = NaiveDate::parse_from_str(it.date_from.trim(), "%Y-%m-%d") { mins.push(d); }
        if let Ok(d) = NaiveDate::parse_from_str(it.date_to.trim(), "%Y-%m-%d") { maxs.push(d); }
    }
    let lo = mins.into_iter().min()?;
    let hi = maxs.into_iter().max()?;
    Some((lo, hi))
}

fn mentions_madinah(o: &OfferRecord) -> bool {
    let s = normalize_ar_tr(&format!("{} {} {} {}", o.city_dest, o.city_origin, o.title_ar, o.airline_or_hotel));
    s.contains("med") || s.contains("medine") || s.contains("المدينه") || s.contains("madinah")
}

fn mentions_makkah(o: &OfferRecord) -> bool {
    let s = normalize_ar_tr(&format!("{} {} {} {}", o.city_dest, o.city_origin, o.title_ar, o.airline_or_hotel));
    s.contains("مكه") || s.contains("mekke") || s.contains("makkah") || s.contains("jed") || s.contains("جده")
}

/// Automatically cross-matches flights with compatible Makkah/Madinah hotels by overlapping dates!
pub fn find_cross_matches(target: &OfferRecord, catalog: &[OfferRecord]) -> Vec<CrossMatch> {
    let Some((t_start, t_end)) = date_span(target) else { return vec![]; };
    let mut out = Vec::new();
    for other in catalog {
        if other.id == target.id || other.offer_type == target.offer_type { continue; }
        if other.status == "expired" || other.status == "deleted_by_sender" || other.status == "rejected" { continue; }
        let Some((o_start, o_end)) = date_span(other) else { continue; };

        let overlap = o_start <= t_end && o_end >= t_start;
        if !overlap { continue; }

        let city_match = if mentions_madinah(target) && mentions_madinah(other) {
            Some("المدينة المنورة")
        } else if mentions_makkah(target) && mentions_makkah(other) {
            Some("مكة المكرمة")
        } else {
            None
        };

        if let Some(city) = city_match {
            out.push(CrossMatch {
                matched_offer_id: other.id.clone(),
                matched_type: other.offer_type.clone(),
                matched_title_ar: other.title_ar.clone(),
                city: city.into(),
                overlap_note_ar: format!(
                    "يتوافق مع #{} ({} — {} ⬅️ {})",
                    other.id,
                    if other.title_ar.is_empty() { &other.company_name } else { &other.title_ar },
                    wrap_ltr_isolate(&o_start.format("%d.%m").to_string()),
                    wrap_ltr_isolate(&o_end.format("%d.%m").to_string()),
                ),
            });
        }
    }
    out
}

/// Format an elderly-friendly, spacious (blank line between every field), 100% Arabic,
/// Bi-Di-isolated, ZERO-MASKING, ZERO-CHITCHAT WhatsApp card!
pub fn format_arabic_whatsapp_card(offer: &OfferRecord, matches: &[CrossMatch]) -> String {
    let mut lines: Vec<String> = Vec::new();
    let title = if offer.title_ar.is_empty() {
        format!("عرض {} — {}", offer.offer_type, offer.company_name)
    } else {
        offer.title_ar.clone()
    };
    lines.push(format!("📌 *{}* ({})", title, wrap_ltr_isolate(&format!("#{}", offer.id))));

    if !offer.company_name.is_empty() {
        lines.push(format!("🏢 *الشركة / المصدر:* {}", offer.company_name));
    }
    if !offer.airline_or_hotel.is_empty() {
        let icon = if offer.offer_type == "hotel" { "🏨" } else { "✈️" };
        lines.push(format!("{icon} *العرض:* {}", offer.airline_or_hotel));
    }
    if !offer.hotel_zone.is_empty() {
        let dist = offer.haram_distance_m.map(|m| format!(" — {}م من الحرم", m)).unwrap_or_default();
        lines.push(format!("📍 *الموقع:* {}{}", offer.hotel_zone, dist));
    }

    if !offer.date_from.is_empty() && !offer.date_to.is_empty() {
        let mut line = format!(
            "📅 *الفترة:* {} ⬅️ {}",
            wrap_ltr_isolate(&offer.date_from),
            wrap_ltr_isolate(&offer.date_to)
        );
        if offer.nights > 0 {
            line.push_str(&format!(" ({} ليلة)", offer.nights));
        }
        let kandils = find_overlapping_islamic_events(&offer.date_from, &offer.date_to);
        if !kandils.is_empty() {
            let names: Vec<String> = kandils.iter().map(|k| format!("{} ({})", k.name_ar, wrap_ltr_isolate(&k.date))).collect();
            line.push_str(&format!(" · 🌟 {}", names.join(" + ")));
        }
        lines.push(line);
    }

    if !offer.items.is_empty() {
        let mut item_lines = vec![format!("📋 *التفاصيل المتاحة ({}):*", offer.items.len())];
        for (idx, it) in offer.items.iter().take(6).enumerate() {
            let dur = if it.nights > 0 { format!(" ({} ليلة)", it.nights) } else { String::new() };
            let qty = if it.quantity > 0 { format!(" — {} وحدة", it.quantity) } else { String::new() };
            let note = if !it.notes.is_empty() { format!(" · {}", it.notes) } else { String::new() };
            let route = if !it.origin.is_empty() || !it.destination.is_empty() {
                format!(" | {} ⬅️ {}", it.origin, it.destination)
            } else {
                String::new()
            };
            item_lines.push(format!(
                "{}. {} ⬅️ {}{}{}{}{}",
                idx + 1,
                wrap_ltr_isolate(&it.date_from),
                wrap_ltr_isolate(&it.date_to),
                dur,
                route,
                qty,
                note
            ));
        }
        lines.push(item_lines.join("\n"));
    }

    if !offer.seats_or_rooms.is_empty() {
        lines.push(format!("🪑 *المتاح:* {}", offer.seats_or_rooms));
    }

    // Price (UNMASKED!)
    if let Some(p) = offer.price_amount {
        let extra = if offer.meal_plan.is_empty() { String::new() } else { format!(" · {}", offer.meal_plan) };
        lines.push(format!("💰 *السعر:* {} {}{}", wrap_ltr_isolate(&format!("{p:.0}")), offer.price_currency, extra));
    } else if offer.price_quad.is_some() || offer.price_triple.is_some() || offer.price_double.is_some() {
        let mut parts = Vec::new();
        if let Some(q) = offer.price_quad { parts.push(format!("رباعي: {q:.0}")); }
        if let Some(t) = offer.price_triple { parts.push(format!("ثلاثي: {t:.0}")); }
        if let Some(d) = offer.price_double { parts.push(format!("ثنائي: {d:.0}")); }
        lines.push(format!("💰 *الأسعار ({}):* {}", offer.price_currency, parts.join(" | ")));
    } else {
        let pn = if offer.price_note.is_empty() { "غير مذكور في الصورة" } else { &offer.price_note };
        lines.push(format!("💰 *السعر:* {pn}"));
    }

    // Phone (100% UNMASKED + Bi-Di LRI/PDI isolated!)
    if !offer.phone.is_empty() {
        lines.push(format!("📞 *التواصل:* {}", wrap_ltr_isolate(&offer.phone)));
    }

    if !offer.visa_compatibility.is_empty() {
        lines.push(format!("🛂 *التأشيرة:* {}", offer.visa_compatibility));
    }
    if !offer.enrichment_note.is_empty() {
        lines.push(format!("💡 *معلومة إضافية:* {}", offer.enrichment_note));
    }
    if !offer.trust_flags.is_empty() {
        lines.push(format!("🛡️ *ملاحظة تحقق:* {}", offer.trust_flags));
    }
    if let Some(m) = matches.first() {
        lines.push(format!("🔗 *تطابق ذكي:* {}", m.overlap_note_ar));
    }

    let url = if offer.portal_url.is_empty() {
        format!("https://hafizbasem.github.io/adham-ai-offers/#{}", offer.id)
    } else {
        offer.portal_url.clone()
    };
    lines.push(format!("🌐 *البطاقة على الجوال:* {}", wrap_ltr_isolate(&url)));

    // Spacious line-blank-line format!
    lines.join("\n\n")
}

pub fn export_offers_csv(offers: &[OfferRecord], path: impl AsRef<Path>) -> Result<usize> {
    let mut csv = String::from("\u{FEFF}ID,Type,Status,Company,Offer,Origin,Dest,From,To,Nights,Price,Currency,Phone,PortalURL\n");
    for o in offers {
        let esc = |s: &str| format!("\"{}\"", s.replace('"', "\"\""));
        csv.push_str(&format!(
            "{},{},{},{},{},{},{},{},{},{},{},{},{},{}\n",
            esc(&o.id), esc(&o.offer_type), esc(&o.status), esc(&o.company_name),
            esc(&o.airline_or_hotel), esc(&o.city_origin), esc(&o.city_dest),
            esc(&o.date_from), esc(&o.date_to), o.nights,
            o.price_amount.map(|p| format!("{p:.2}")).unwrap_or_default(),
            esc(&o.price_currency), esc(&o.phone), esc(&o.portal_url)
        ));
    }
    if let Some(p) = path.as_ref().parent() {
        std::fs::create_dir_all(p)?;
    }
    std::fs::write(path, csv.as_bytes())?;
    Ok(offers.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cross_matches_demirbey_flight_with_halil_medine_hotel() {
        let flight = OfferRecord {
            id: "AD-001".into(),
            offer_type: "flight".into(),
            status: "active".into(),
            title_ar: "عرض طيران أنقرة مباشر".into(),
            company_name: "Demirbey Aviation".into(),
            city_origin: "Ankara (ESB)".into(),
            city_dest: "Medine (MED)".into(),
            date_from: "2027-01-05".into(),
            date_to: "2027-01-25".into(),
            nights: 20,
            phone: "+90 532 593 49 76".into(),
            ..Default::default()
        };
        let hotel = OfferRecord {
            id: "AD-003".into(),
            offer_type: "hotel".into(),
            status: "active".into(),
            title_ar: "إتاحة غرف المدينة المنورة".into(),
            city_dest: "المدينة المنورة".into(),
            date_from: "2027-01-06".into(),
            date_to: "2027-01-14".into(),
            ..Default::default()
        };
        let m = find_cross_matches(&flight, &[flight.clone(), hotel]);
        assert_eq!(m.len(), 1);
        assert_eq!(m[0].matched_offer_id, "AD-003");

        let card = format_arabic_whatsapp_card(&flight, &m);
        assert!(card.contains("+90 532 593 49 76")); // ZERO MASKING!
        assert!(card.contains('\u{2066}')); // Bi-Di isolated!
        assert!(card.contains("#AD-003")); // Auto cross-match!
        assert!(card.contains("ليلة النصف من شعبان")); // Verified 2027 Berat Kandili!
    }
}
