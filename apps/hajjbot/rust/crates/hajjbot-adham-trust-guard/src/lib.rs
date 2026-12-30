//! #62 hajjbot-adham-trust-guard — TÜRSAB / Diyanet / Nusuk Masar Visa Compatibility,
//! Clone-Phone Multi-Company Detector & Personal IBAN Risk Shield (ZERO MASKING!).

use anyhow::Result;
use hajjbot_adham_ingest_omni::parse_text_offer;
use hajjbot_adham_memory::{AdhamMemory, normalize_ar_tr};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TrustAuditReport {
    pub phone: String,
    pub company_name: String,
    pub clone_phone_companies: Vec<String>,
    pub has_personal_iban: bool,
    pub visa_rule: String, // umrah_only | tourist_ok | nusuk_masar_required | unspecified
    pub risk_level: String, // low | medium | high
    pub warnings_ar: Vec<String>,
}

pub fn audit_offer_trust(
    mem: &AdhamMemory,
    company_name: &str,
    phone: &str,
    raw_text: &str,
) -> Result<TrustAuditReport> {
    let mut warnings = Vec::new();
    let mut clone_companies = Vec::new();
    let norm_co = normalize_ar_tr(company_name);
    let clean_ph = phone.trim();

    if !clean_ph.is_empty() {
        for c in mem.list_companies()? {
            if c.phones.iter().any(|p| p.trim() == clean_ph) && !norm_co.is_empty() && normalize_ar_tr(&c.name) != norm_co {
                clone_companies.push(c.name);
            }
        }
    }
    if !clone_companies.is_empty() {
        warnings.push(format!(
            "⚠️ هذا الرقم ({}) ظهر سابقاً باسم شركة مختلفة: {}",
            clean_ph,
            clone_companies.join("، ")
        ));
    }

    let parsed = parse_text_offer(raw_text, false);
    if parsed.has_personal_iban {
        warnings.push("⚠️ تنبيه: يوجد رقم IBAN شخصي — يُنصح بالتحقق من الحساب الرسمي للشركة وترخيص TÜRSAB".into());
    }

    let low = normalize_ar_tr(raw_text);
    let visa_rule = if low.contains("sadece umre vizeli") || low.contains("تاشيره العمره فقط") || low.contains("تأشيرة العمرة فقط") {
        "umrah_only"
    } else if low.contains("nusuk") || low.contains("masar") || low.contains("نسك") {
        "nusuk_masar_required"
    } else if low.contains("turistik") || low.contains("سياحيه") {
        "tourist_ok"
    } else {
        "unspecified"
    };

    let risk_level = if parsed.has_personal_iban || clone_companies.len() >= 2 {
        "high"
    } else if !clone_companies.is_empty() {
        "medium"
    } else {
        "low"
    };

    Ok(TrustAuditReport {
        phone: clean_ph.to_string(),
        company_name: company_name.to_string(),
        clone_phone_companies: clone_companies,
        has_personal_iban: parsed.has_personal_iban,
        visa_rule: visa_rule.into(),
        risk_level: risk_level.into(),
        warnings_ar: warnings,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use hajjbot_adham_memory::OfferRecord;

    #[test]
    fn detects_clone_phone_and_umrah_only_visa() {
        let dir = std::env::temp_dir().join(format!("adham_trust_test_{}", std::process::id()));
        let mem = AdhamMemory::open(dir.join("t.sqlite3")).unwrap();
        mem.ingest_offer(OfferRecord {
            company_name: "Alpha Turizm".into(),
            phone: "+905309998877".into(),
            ..Default::default()
        }).unwrap();
        let rep = audit_offer_trust(&mem, "Beta Agency", "+905309998877", "SADECE UMRE VİZELİ").unwrap();
        assert_eq!(rep.clone_phone_companies, vec!["Alpha Turizm"]);
        assert_eq!(rep.visa_rule, "umrah_only");
        assert_eq!(rep.risk_level, "medium");
        let _ = std::fs::remove_dir_all(&dir);
    }
}
