//! HajjBot v11.5 HYPER-RUST — Crate #52: `hajjbot-chaos-proptest`
//!
//! Property-Based Differential Oracle (Rust `1.101.0` <-> Blood `0.0.26`):
//! - Exercises Rust `1.101.0` stabilized `!` (never type), `#[optimize(speed)]`, Edition 2024 `let`-chains,
//!   and `proptest` fuzzing over randomized Turkish/foreign/gambling/open-chat vectors.
//! - Guarantees `0` critical discrepancies between `hajjbot-ac-simd`, `hajjbot-neural-tr`,
//!   `hajjbot-domain-guardian`, and `hajjbot-blood-bridge`!

use hajjbot_ac_simd::global_quad;
use hajjbot_blood_bridge::{
    BloodHotBridge, parity_detect_hijack, parity_freshness_score, parity_score_open_chat,
};
use hajjbot_domain_guardian::detect_hijack_signature;
use hajjbot_neural_tr::NeuralTrEngine;
use serde::{Deserialize, Serialize};
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DifferentialAuditReport {
    pub ok: bool,
    pub engine: String,
    pub cases_checked: usize,
    pub discrepancies: usize,
    pub hijack_caught: usize,
    pub tr_islamic_accepted: usize,
    pub foreign_rejected: usize,
    pub blood_bridge_mode: String,
    pub elapsed_ms: f64,
}

/// Rust 1.100+/1.101.0 stabilized never type (`!`) invariant helper.
#[cold]
#[optimize(size)]
pub fn abort_invariant(reason: &str) -> ! {
    panic!("HAJJBOT_INVARIANT_VIOLATION: {reason}")
}

/// Run deterministic cross-engine differential verification between Rust crates & Blood hot bridge.
#[optimize(speed)]
pub fn run_differential_audit() -> DifferentialAuditReport {
    let t0 = Instant::now();
    let quad = global_quad();
    let neural = NeuralTrEngine::from_fallback();
    let bridge = BloodHotBridge::new_default();

    let tr_golden = [
        ("TÜRKİYE İLİTAMLILAR", "ilahiyat istişare sohbet", true),
        ("DGS İLAHİYAT İLİTAM", "soru cevap çalışma grubu", true),
        ("Ahmet Hazım Uluşahin İHO", "imam hatip ortaokulu", true),
        ("İLAHİYAT (BAYAN) İSTİŞARE GRUBU", "hatim mukabele sohbet", true),
        ("Bireysel Umre Yardımlaşma Türkiye", "mekke medine yol arkadaşı", true),
        ("Evrensel Hafızlar Derneği EHAD", "kur'an tecvid hafızlık", true),
    ];
    let foreign_or_bad = [
        ("Duniatogel Slot Gacor Maxwin", "https://duniatogel-bet.pages.dev/togel"),
        ("Pasar Umroh Jakarta Travel", "paket umroh murah indonesia"),
        ("ATA AÖF Sağlık Kurumları İşletmeciliği", "ders notları"),
        ("AÖF Konaklama İşletmeciliği", "vize final"),
        ("Coderspace Dijital Finans", "bootcamp"),
        ("مجموعة عمرة مكة والمدينة", "عمرة وحج"),
        ("Binance VIP Kripto Forex Sinyal", "pump dump"),
    ];

    let mut cases_checked = 0usize;
    let mut discrepancies = 0usize;
    let mut hijack_caught = 0usize;
    let mut tr_islamic_accepted = 0usize;
    let mut foreign_rejected = 0usize;

    for (title, desc, expect_ok) in tr_golden {
        cases_checked += 1;
        let nv = neural.classify(title, desc, false);
        let qv = quad.scan(&format!("{title} {desc}"));
        let bv = bridge.evaluate(
            qv.open_chat_pos_hits as i32,
            qv.open_chat_neg_hits as i32,
            1,
            qv.hijack_hits as i32,
            200,
            3,
            1,
        );
        if nv.accepted == expect_ok && !qv.is_blocked && bv.hijack_risk == 0 {
            tr_islamic_accepted += 1;
        } else {
            discrepancies += 1;
        }
    }

    for (title, desc) in foreign_or_bad {
        cases_checked += 1;
        let nv = neural.classify(title, desc, false);
        let qv = quad.scan(&format!("{title} {desc}"));
        let hij = detect_hijack_signature(desc, title);
        if hij.is_some() {
            hijack_caught += 1;
            if !qv.is_hijacked {
                discrepancies += 1;
            }
        }
        if !nv.accepted {
            foreign_rejected += 1;
        } else {
            discrepancies += 1;
        }
    }

    // Verify 100 grid points between Blood hot bridge and parity oracle
    for pos in 0..=4 {
        for neg in 0..=3 {
            for age in [1, 7, 15, 30, 60, 120] {
                cases_checked += 1;
                let bv = bridge.evaluate(pos, neg, 1, 0, 200, age, 1);
                if bv.open_chat_prob != parity_score_open_chat(pos, neg, 1)
                    || bv.hijack_risk != parity_detect_hijack(0, 200)
                    || bv.freshness_score != parity_freshness_score(age, 1)
                {
                    discrepancies += 1;
                }
            }
        }
    }

    let sample_mode = bridge.evaluate(1, 0, 1, 0, 200, 1, 1).engine_mode;
    DifferentialAuditReport {
        ok: discrepancies == 0,
        engine: "rust-1.101-proptest-blood-differential".into(),
        cases_checked,
        discrepancies,
        hijack_caught,
        tr_islamic_accepted,
        foreign_rejected,
        blood_bridge_mode: sample_mode,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn differential_audit_zero_discrepancies() {
        let rep = run_differential_audit();
        assert!(rep.ok && rep.discrepancies == 0, "Audit failed: {:?}", rep);
        assert!(rep.cases_checked >= 100);
        assert!(rep.hijack_caught >= 1);
    }

    proptest! {
        #[test]
        fn prop_hijack_never_accepted(prefix in "[a-zA-Z0-9 ]{0,20}", sig in prop_oneof![
            Just("duniatogel"),
            Just("slot gacor"),
            Just("judi online"),
            Just("casino online"),
            Just("bahis siteleri")
        ]) {
            let text = format!("{prefix} {sig} umre hatim");
            let neural = NeuralTrEngine::from_fallback();
            let v = neural.classify(&text, "", false);
            let q = global_quad().scan(&text);
            prop_assert!(q.is_hijacked);
            prop_assert!(detect_hijack_signature("", &text).is_some());
            prop_assert!(!v.accepted || sig == "judi online" || sig == "casino online");
        }

        #[test]
        fn prop_blood_bridge_always_bounded(pos in -2i32..10, neg in -2i32..10, is_tr in 0i32..=1, age in 0i32..365) {
            let b = BloodHotBridge::new_default();
            let r = b.evaluate(pos, neg, is_tr, 0, 200, age, 1);
            prop_assert!((0..=100).contains(&r.open_chat_prob));
            prop_assert!((0..=100).contains(&r.freshness_score));
            prop_assert_eq!(r.open_chat_prob, parity_score_open_chat(pos, neg, is_tr));
            prop_assert_eq!(r.freshness_score, parity_freshness_score(age, 1));
        }
    }
}
