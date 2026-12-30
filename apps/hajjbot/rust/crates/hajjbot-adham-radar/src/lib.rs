//! #58 hajjbot-adham-radar — Expiry Radar, Side-by-Side Offer Comparison & Concise Arabic Digest.

use chrono::{NaiveDate, Utc};
use hajjbot_adham_memory::{OfferRecord, wrap_ltr_isolate};
use hajjbot_adham_pricing::FxRates;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExpiryBadge {
    pub offer_id: String,
    pub state: String, // active | expiring_soon | expired
    pub days_remaining: Option<i64>,
    pub label_ar: String,
}

pub fn classify_expiry(offer: &OfferRecord, today: NaiveDate) -> ExpiryBadge {
    let ref_date = if !offer.date_from.trim().is_empty() {
        NaiveDate::parse_from_str(offer.date_from.trim(), "%Y-%m-%d").ok()
    } else if let Some(first) = offer.items.first() {
        NaiveDate::parse_from_str(first.date_from.trim(), "%Y-%m-%d").ok()
    } else {
        None
    };
    match ref_date {
        Some(d) => {
            let diff = (d - today).num_days();
            if diff < 0 {
                ExpiryBadge {
                    offer_id: offer.id.clone(),
                    state: "expired".into(),
                    days_remaining: Some(diff),
                    label_ar: "منتهي الصلاحية".into(),
                }
            } else if diff <= 5 {
                ExpiryBadge {
                    offer_id: offer.id.clone(),
                    state: "expiring_soon".into(),
                    days_remaining: Some(diff),
                    label_ar: format!("قريب الانتهاء (باقي {diff} أيام)"),
                }
            } else {
                ExpiryBadge {
                    offer_id: offer.id.clone(),
                    state: "active".into(),
                    days_remaining: Some(diff),
                    label_ar: format!("متاح (بعد {diff} يوماً)"),
                }
            }
        }
        None => ExpiryBadge {
            offer_id: offer.id.clone(),
            state: "active".into(),
            days_remaining: None,
            label_ar: "متاح".into(),
        },
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComparisonSummary {
    pub compared_ids: Vec<String>,
    pub cheapest_id: Option<String>,
    pub summary_ar: String,
}

/// Produce a clean, spacious, blank-line-separated Arabic comparison card (zero chit-chat, zero masking).
pub fn compare_offers(offers: &[OfferRecord]) -> ComparisonSummary {
    let fx = FxRates::default();
    let mut best: Option<(String, f64)> = None;
    let mut lines = Vec::new();
    lines.push("⚖️ *مقارنة العروض المحفوظة*".to_string());

    for (idx, o) in offers.iter().enumerate() {
        let price_txt = if let Some(p) = o.price_amount {
            let usd = fx.to_usd(p, &o.price_currency);
            if best.as_ref().is_none_or(|b| usd < b.1) {
                best = Some((o.id.clone(), usd));
            }
            format!("{:.0} {} (≈ {:.0} USD)", p, o.price_currency, usd)
        } else if !o.price_note.is_empty() {
            o.price_note.clone()
        } else {
            "غير مذكور".to_string()
        };
        let phone_txt = if o.phone.is_empty() { "غير مذكور".into() } else { wrap_ltr_isolate(&o.phone) };
        let dates_txt = if !o.date_from.is_empty() {
            format!("{} ⬅️ {}", wrap_ltr_isolate(&o.date_from), wrap_ltr_isolate(&o.date_to))
        } else {
            format!("{} فترات", o.items.len())
        };
        lines.push(format!(
            "{}️⃣ *#{}* — {}\n📅 {}\n💰 {}\n📞 {}",
            idx + 1,
            o.id,
            if o.company_name.is_empty() { &o.title_ar } else { &o.company_name },
            dates_txt,
            price_txt,
            phone_txt
        ));
    }
    if let Some((ref cid, cusd)) = best {
        lines.push(format!("🏆 *الأفضل سعراً:* #{} (≈ {:.0} USD)", cid, cusd));
    }
    ComparisonSummary {
        compared_ids: offers.iter().map(|o| o.id.clone()).collect(),
        cheapest_id: best.map(|b| b.0),
        summary_ar: lines.join("\n\n"),
    }
}

pub fn build_arabic_digest(offers: &[OfferRecord]) -> String {
    let today = Utc::now().date_naive();
    let mut lines = vec![format!("📋 *ملخص العروض المحفوظة ({} عرض)*", offers.len())];
    for o in offers.iter().take(8) {
        let badge = classify_expiry(o, today);
        let icon = match o.offer_type.as_str() {
            "hotel" => "🏨",
            "package" => "🕋",
            _ => "✈️",
        };
        let ph = if o.phone.is_empty() { String::new() } else { format!(" | 📞 {}", wrap_ltr_isolate(&o.phone)) };
        lines.push(format!(
            "{icon} *#{}* — {} ({}){}",
            o.id,
            if o.title_ar.is_empty() { &o.company_name } else { &o.title_ar },
            badge.label_ar,
            ph
        ));
    }
    lines.push("🌐 https://hafizbasem.github.io/adham-ai-offers/".to_string());
    lines.join("\n\n")
}
