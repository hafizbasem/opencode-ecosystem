//! Crate #77: Shared Native Multimodal Vision Router for all 7 Visual OpenCode Agents (Zero External OCR).
use serde::{Deserialize, Serialize};

pub const PRIMARY_VISION_MODEL: &str = "opencode-go/deepseek-v4.1-flash#high";
pub const SECONDARY_VISION_MODEL: &str = "opencode-go/muse-ember-1.1";

pub const VISUAL_AGENTS: [&str; 7] = [
    "adham-vekil",
    "komutan",
    "katilim",
    "radar",
    "hajjbot-browser",
    "hajjbot-commander",
    "operator",
];

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VisionRoutePlan {
    pub agent: String,
    pub primary_model: String,
    pub secondary_model: String,
    pub external_ocr_disabled: bool,
    pub crop_footer_pct: u8,
    pub crop_header_pct: u8,
    pub crop_footer_scale: u8,
    pub dhash_change_threshold: u8,
}

pub fn plan_vision_for_agent(agent: &str) -> VisionRoutePlan {
    VisionRoutePlan {
        agent: agent.to_string(),
        primary_model: PRIMARY_VISION_MODEL.into(),
        secondary_model: SECONDARY_VISION_MODEL.into(),
        external_ocr_disabled: true,
        crop_footer_pct: 24,
        crop_header_pct: 18,
        crop_footer_scale: 3,
        dhash_change_threshold: 6,
    }
}

pub fn hamming_distance_u64(a: u64, b: u64) -> u32 {
    (a ^ b).count_ones()
}
