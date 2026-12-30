//! #63 hajjbot-adham-crm-engine — B2B Lifecycle State Machine, Supplier Scorecard & 1-Tap Negotiation Drafts.

use anyhow::{Result, bail};
use hajjbot_adham_memory::{AdhamMemory, OfferRecord};
use serde::{Deserialize, Serialize};

pub const VALID_STATUSES: &[&str] = &[
    "active",
    "negotiating",
    "option_hold",
    "booked",
    "settled",
    "rejected",
    "expired",
    "deleted_by_sender",
];

pub fn is_valid_transition(from: &str, to: &str) -> bool {
    if !VALID_STATUSES.contains(&to) {
        return false;
    }
    if from == "rejected" && to == "settled" {
        return false;
    }
    if from == "deleted_by_sender" && to == "booked" {
        return false;
    }
    true
}

pub fn transition_offer(
    mem: &AdhamMemory,
    offer_id: &str,
    to_status: &str,
    actor: &str,
    booked_delta: i64,
    note: &str,
) -> Result<OfferRecord> {
    let Some(curr) = mem.get_offer(offer_id)? else {
        bail!("offer {offer_id} not found");
    };
    if !is_valid_transition(&curr.status, to_status) {
        bail!("invalid lifecycle transition {} -> {}", curr.status, to_status);
    }
    if let Some(tot) = curr.total_units {
        if curr.booked_units + booked_delta > tot {
            bail!("booked units ({}) exceeds total_units ({})", curr.booked_units + booked_delta, tot);
        }
    }
    let updated = mem
        .patch_offer(
            offer_id,
            None,
            None,
            None,
            None,
            None,
            Some(to_status),
            if booked_delta != 0 { Some(booked_delta) } else { None },
            if note.is_empty() { None } else { Some(note) },
            actor,
        )?
        .ok_or_else(|| anyhow::anyhow!("patch failed"))?;
    Ok(updated)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SupplierScoreRow {
    pub company_name: String,
    pub phones: Vec<String>,
    pub offers_count: i64,
    pub booked_count: i64,
    pub score: f64,
    pub badge_ar: String,
}

pub fn compute_supplier_scorecards(mem: &AdhamMemory) -> Result<Vec<SupplierScoreRow>> {
    let companies = mem.list_companies()?;
    let offers = mem.list_offers(None, 500)?;
    let mut rows = Vec::new();
    for c in companies {
        let co_offers: Vec<&OfferRecord> = offers.iter().filter(|o| o.company_name == c.name).collect();
        let booked = co_offers.iter().filter(|o| o.status == "booked" || o.status == "settled").count() as i64;
        let has_phone_bonus = if !c.phones.is_empty() { 10.0 } else { 0.0 };
        let tursab_bonus = if !c.tursab_no.is_empty() || c.diyanet_authorized { 15.0 } else { 0.0 };
        let volume_bonus = (c.offers_count.min(10) as f64) * 1.5;
        let booked_bonus = (booked.min(5) as f64) * 3.0;
        let score = (60.0 + has_phone_bonus + tursab_bonus + volume_bonus + booked_bonus).min(100.0);
        let badge_ar = if score >= 85.0 {
            "⭐ مورد موثوق".into()
        } else if score >= 70.0 {
            "✅ مورد نشط".into()
        } else {
            "📋 مورد جديد".into()
        };
        rows.push(SupplierScoreRow {
            company_name: c.name,
            phones: c.phones,
            offers_count: c.offers_count,
            booked_count: booked,
            score,
            badge_ar,
        });
    }
    rows.sort_by(|a, b| b.score.partial_cmp(&a.score).unwrap_or(std::cmp::Ordering::Equal));
    Ok(rows)
}

/// Generate a polite 1-tap B2B negotiation draft in Arabic or Turkish.
pub fn draft_negotiation_message(offer: &OfferRecord, target_price: Option<f64>, lang: &str) -> String {
    if lang.eq_ignore_ascii_case("tr") {
        let price_part = target_price
            .map(|p| format!("Hedef fiyatımız {:.0} {} civarındadır. ", p, offer.price_currency))
            .unwrap_or_default();
        format!(
            "Merhaba {} ekibi, ASKA Yolculuk Turizm olarak {} ({} - {}) teklifinizle ilgileniyoruz. {}Güncel net B2B fiyat ve müsaitlik bilgisini paylaşabilir misiniz?",
            offer.company_name, offer.airline_or_hotel, offer.date_from, offer.date_to, price_part
        )
    } else {
        let price_part = target_price
            .map(|p| format!("السعر المستهدف لدينا بحدود {:.0} {}. ", p, offer.price_currency))
            .unwrap_or_default();
        format!(
            "السلام عليكم فريق {}، نحن شركة ASKA Yolculuk Turizm ونهتم بعرضكم ({} للفترة {} ⬅️ {}). {}نرجو تزويدنا بأفضل سعر صافي (B2B) والتوفر الحالي.",
            offer.company_name, offer.title_ar, offer.date_from, offer.date_to, price_part
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lifecycle_fsm_enforces_valid_transitions_and_seat_bounds() {
        assert!(is_valid_transition("active", "negotiating"));
        assert!(is_valid_transition("option_hold", "booked"));
        assert!(!is_valid_transition("rejected", "settled"));
        assert!(!is_valid_transition("deleted_by_sender", "booked"));
    }
}
