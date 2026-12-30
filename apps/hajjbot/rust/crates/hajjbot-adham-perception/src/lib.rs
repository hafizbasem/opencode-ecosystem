//! #59 hajjbot-adham-perception — 6-Layer Zero-Noise Intent Gate, Burst Coalescer & Silence Engine.
//! Enforces: pure productivity (IGNORE_CHITCHAT -> 0 tokens, 0 replies), zero self-loop, zero masking.

use hajjbot_adham_memory::normalize_ar_tr;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum AdhamIntent {
    IgnoreSelf,
    IgnoreChitchat,
    DuplicateMedia,
    IngestOffer,
    PatchOffer,
    QueryMemory,
    StatusCmd,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IncomingEvent {
    pub data_id: String,
    pub from_me: bool,
    pub sender: String,
    pub text: String,
    pub has_image: bool,
    pub has_pdf: bool,
    pub has_audio: bool,
    pub is_forwarded: bool,
    pub quoted_text: String,
    pub is_duplicate_media: bool,
    pub ts_ms: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IntentDecision {
    pub intent: AdhamIntent,
    pub should_reply: bool,
    pub requires_llm: bool,
    pub reason: String,
}

const CHITCHAT_EXACT: &[&str] = &[
    "شكرا", "شكراً", "تمام", "اوكي", "اوك", "حسنا", "نعم", "لا", "ماشي", "طيب",
    "يعطيك العافيه", "جزاك الله خيرا", "جزاكم الله خيرا", "بارك الله فيك",
    "السلام عليكم", "وعليكم السلام", "صباح الخير", "مساء الخير", "حياك", "حياك الله",
    "ابشر", "تسلم", "ممتاز", "رائع", "tesekkurler", "tamam", "ok", "okay", "eyvallah", "saol", "sagol",
];

const QUERY_MARKERS: &[&str] = &[
    "؟", "?", "اعطني", "هات", "كم", "وين", "اين", "رقم", "قارن", "مقارنه", "ملخص",
    "عروض", "رحلات", "فنادق", "موجود", "متاح", "ارخص", "اخر", "ما هو", "ما هي", "هل يوجد", "هل عندنا",
    "ابحث", "بحث", "اذكر", "تذكر", "دليل", "شركات",
];

const STATUS_CMD_MARKERS: &[&str] = &[
    "احذف", "حذف", "انتهي", "منتهي", "تم الحجز", "حجزنا", "قيد التفاوض", "تفاوض", "مرفوض", "اوبشن",
];

const OFFER_SIGNALS: &[&str] = &[
    "فندق", "otel", "hotel", "طيران", "ucus", "flight", "pax", "oda", "غرفه", "غرف",
    "مكه", "المدينه", "medine", "mekke", "جده", "jed", "med", "esb", "saw", "asr",
    "ريال", "دولار", "usd", "sar", "try", "tl", "kandil", "قنديل", "عمره", "umre",
    "pegasus", "demirbey", "basarir", "موسم", "متوفر", "musait", "müsait", "direkt",
];

#[optimize(speed)]
pub fn classify_intent(ev: &IncomingEvent) -> IntentDecision {
    if ev.from_me || ev.data_id.starts_with("true_") {
        return IntentDecision {
            intent: AdhamIntent::IgnoreSelf,
            should_reply: false,
            requires_llm: false,
            reason: "own_bot_message".into(),
        };
    }

    if ev.is_duplicate_media && ev.text.trim().is_empty() {
        return IntentDecision {
            intent: AdhamIntent::DuplicateMedia,
            should_reply: true,
            requires_llm: false,
            reason: "exact_or_near_duplicate_media".into(),
        };
    }

    let norm = normalize_ar_tr(&ev.text);
    let trimmed = norm.trim();
    let has_media = ev.has_image || ev.has_pdf || ev.has_audio;
    let has_ad_ref = trimmed.contains("ad-") || normalize_ar_tr(&ev.quoted_text).contains("ad-");

    // Explicit status/lifecycle command (e.g. "حجزنا 15 مقعدا من #AD-001", "احذف #AD-003")
    if !has_media && has_ad_ref && STATUS_CMD_MARKERS.iter().any(|k| trimmed.contains(k)) {
        return IntentDecision {
            intent: AdhamIntent::StatusCmd,
            should_reply: true,
            requires_llm: false,
            reason: "explicit_lifecycle_or_status_command".into(),
        };
    }

    // Conversational patch (replying to an existing #AD-XXX card with hotel name / price / phone)
    if !has_media && has_ad_ref && !QUERY_MARKERS.iter().any(|k| trimmed.contains(k)) {
        return IntentDecision {
            intent: AdhamIntent::PatchOffer,
            should_reply: true,
            requires_llm: false,
            reason: "reply_patch_to_existing_offer".into(),
        };
    }

    // Any media (image/PDF/audio) -> INGEST_OFFER
    if has_media {
        return IntentDecision {
            intent: AdhamIntent::IngestOffer,
            should_reply: true,
            requires_llm: true,
            reason: "media_offer_intake".into(),
        };
    }

    // Pure chitchat / emoji / short acknowledgment -> STRICT SILENCE!
    let alpha_chars = trimmed.chars().filter(|c| c.is_alphanumeric()).count();
    if alpha_chars == 0 || CHITCHAT_EXACT.iter().any(|c| trimmed == *c) {
        return IntentDecision {
            intent: AdhamIntent::IgnoreChitchat,
            should_reply: false,
            requires_llm: false,
            reason: "pure_productivity_silence".into(),
        };
    }

    // Query / Search / Comparison
    if QUERY_MARKERS.iter().any(|k| trimmed.contains(k)) {
        return IntentDecision {
            intent: AdhamIntent::QueryMemory,
            should_reply: true,
            requires_llm: false,
            reason: "memory_search_or_question".into(),
        };
    }

    // Text offer (forwarded or structured travel text with >= 2 signals or phone/date)
    let sig_hits = OFFER_SIGNALS.iter().filter(|k| trimmed.contains(**k)).count();
    let has_date_like = trimmed.contains(".202") || trimmed.contains("-202") || trimmed.contains("/202");
    if ev.is_forwarded || sig_hits >= 2 || (sig_hits >= 1 && has_date_like) {
        return IntentDecision {
            intent: AdhamIntent::IngestOffer,
            should_reply: true,
            requires_llm: true,
            reason: format!("text_offer_signals={sig_hits}"),
        };
    }

    // Default for short non-actionable messages: stay silent!
    if trimmed.len() < 35 {
        return IntentDecision {
            intent: AdhamIntent::IgnoreChitchat,
            should_reply: false,
            requires_llm: false,
            reason: "short_non_actionable_silence".into(),
        };
    }

    IntentDecision {
        intent: AdhamIntent::QueryMemory,
        should_reply: true,
        requires_llm: true,
        reason: "general_inquiry_fallback".into(),
    }
}

/// Burst coalescer: merges photo + follow-up text from the same sender within window_ms (6-12s).
pub fn coalesce_burst(events: &[IncomingEvent], window_ms: i64) -> Vec<IncomingEvent> {
    let mut out: Vec<IncomingEvent> = Vec::new();
    for ev in events {
        if let Some(last) = out.last_mut() {
            let same_sender = !ev.sender.is_empty() && last.sender == ev.sender;
            let within = (ev.ts_ms - last.ts_ms).abs() <= window_ms;
            if same_sender && within && last.has_image && !ev.has_image && !ev.text.trim().is_empty() {
                if last.text.trim().is_empty() {
                    last.text = ev.text.clone();
                } else {
                    last.text = format!("{}\n{}", last.text, ev.text);
                }
                continue;
            }
        }
        out.push(ev.clone());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mk(text: &str, img: bool) -> IncomingEvent {
        IncomingEvent {
            data_id: "false_grp_1".into(),
            from_me: false,
            sender: "Adham".into(),
            text: text.into(),
            has_image: img,
            has_pdf: false,
            has_audio: false,
            is_forwarded: false,
            quoted_text: String::new(),
            is_duplicate_media: false,
            ts_ms: 10_000,
        }
    }

    #[test]
    fn silence_on_chitchat_and_detects_query_patch_and_burst() {
        assert_eq!(classify_intent(&mk("شكراً", false)).intent, AdhamIntent::IgnoreChitchat);
        assert!(!classify_intent(&mk("السلام عليكم", false)).should_reply);
        assert_eq!(classify_intent(&mk("أعطني عروض قيصري في يناير؟", false)).intent, AdhamIntent::QueryMemory);
        assert_eq!(classify_intent(&mk("", true)).intent, AdhamIntent::IngestOffer);

        let mut patch = mk("اسم الفندق دار التقوى والسعر 400 ريال", false);
        patch.quoted_text = "تم الحفظ #AD-003".into();
        assert_eq!(classify_intent(&patch).intent, AdhamIntent::PatchOffer);

        let mut cmd = mk("حجزنا 15 مقعداً من #AD-001", false);
        cmd.quoted_text = "#AD-001".into();
        assert_eq!(classify_intent(&cmd).intent, AdhamIntent::StatusCmd);

        // Coalesce photo + follow-up text within 6s
        let e1 = mk("", true);
        let mut e2 = mk("السعر 1150 دولار", false);
        e2.ts_ms = 14_000;
        let merged = coalesce_burst(&[e1, e2], 12_000);
        assert_eq!(merged.len(), 1);
        assert!(merged[0].has_image && merged[0].text.contains("1150"));
    }
}
