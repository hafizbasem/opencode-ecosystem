//! #57 hajjbot-adham-web-sync — Open Zero-Masking Static JSON Publisher for hafizbasem/adham-ai-offers.
//! PERMANENT USER RULE: ZERO MASKING, ZERO HIDING, ZERO PIN, ZERO ENCRYPTION!

use anyhow::{Result, bail};
use chrono::Utc;
use hajjbot_adham_memory::AdhamMemory;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

pub fn default_portal_data_dir() -> PathBuf {
    PathBuf::from(r"C:\COMPUTERUSEAGENT\adham-ai-offers\docs\data")
}

/// Formal zero-masking audit — rejects any accidental masking/redaction tokens.
pub fn verify_zero_masking(payload: &str) -> Result<()> {
    let forbidden = ["REDACTED", "[HIDDEN]", "****", "+90 ***", "+966 ***", "<MASKED>"];
    for pat in forbidden {
        if payload.contains(pat) {
            bail!("ZERO_MASK_VIOLATION: forbidden masking token '{pat}' found in ADHAM payload");
        }
    }
    Ok(())
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PortalSyncReport {
    pub ok: bool,
    pub output_dir: String,
    pub offers_exported: usize,
    pub companies_exported: usize,
    pub bytes_written: usize,
    pub zero_masking_verified: bool,
    pub portal_base_url: String,
    pub synced_at: String,
}

pub fn export_portal_json(mem: &AdhamMemory, out_dir: impl AsRef<Path>) -> Result<PortalSyncReport> {
    let dir = out_dir.as_ref();
    std::fs::create_dir_all(dir)?;
    let offers = mem.list_offers(None, 500)?;
    let companies = mem.list_companies()?;
    let stats = mem.stats_json()?;
    let now = Utc::now().to_rfc3339();

    let bundle = serde_json::json!({
        "version": "4.0.0",
        "portal": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي",
        "portal_url": "https://hafizbasem.github.io/adham-ai-offers/",
        "zero_masking": true,
        "updated_at": now,
        "stats": stats,
        "offers": offers,
        "companies": companies,
    });
    let offers_json = serde_json::to_string_pretty(&bundle)?;
    verify_zero_masking(&offers_json)?;

    let out_file = dir.join("offers.json");
    let tmp_file = dir.join("offers.json.tmp");
    std::fs::write(&tmp_file, offers_json.as_bytes())?;
    std::fs::rename(&tmp_file, &out_file)?;

    Ok(PortalSyncReport {
        ok: true,
        output_dir: dir.display().to_string(),
        offers_exported: offers.len(),
        companies_exported: companies.len(),
        bytes_written: offers_json.len(),
        zero_masking_verified: true,
        portal_base_url: "https://hafizbasem.github.io/adham-ai-offers/".into(),
        synced_at: now,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn zero_masking_rejects_masked_and_allows_full_phone() {
        assert!(verify_zero_masking("+90 532 593 49 76 Demirbey").is_ok());
        assert!(verify_zero_masking("phone: ****4976").is_err());
        assert!(verify_zero_masking("REDACTED").is_err());
    }
}
