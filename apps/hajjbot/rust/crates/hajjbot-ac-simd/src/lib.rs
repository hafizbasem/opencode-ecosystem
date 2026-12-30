//! HajjBot v11.5 HYPER-RUST — Crate #49: `hajjbot-ac-simd`
//!
//! 4-Channel Single-Pass Double-Array Aho-Corasick (`daachorse 1.0`, 12B/state, O(n)):
//! Simultaneously scans folded Turkish/HTML text across 4 labeled channels in ONE pass:
//!   1. `TrIslamicStem` (primary stems & phrases from `tr_classifier_lexicon.json`)
//!   2. `HijackGambling` (`duniatogel`, `slot gacor`, `togel`, `judi online`, `casino`, ...)
//!   3. `OpenChatSignal` (open-chat positive vs readonly/admin-only negative markers)
//!   4. `ForeignSpamBlock` (hard foreign/secular/spam blocklist)

use daachorse::{DoubleArrayAhoCorasick, DoubleArrayAhoCorasickBuilder, MatchKind};
use hajjbot_lexicon::{default_lexicon, fold_tr};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::sync::OnceLock;
use std::time::Instant;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum PatternChannel {
    TrIslamic,
    HijackGambling,
    OpenChatPos,
    OpenChatNeg,
    ForeignSpam,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MultiScanResult {
    pub tr_islamic_hits: usize,
    pub hijack_hits: usize,
    pub open_chat_pos_hits: usize,
    pub open_chat_neg_hits: usize,
    pub foreign_spam_hits: usize,
    pub matched_sample: Vec<String>,
    pub open_chat_score_delta: i32,
    pub is_hijacked: bool,
    pub is_blocked: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AcBenchReport {
    pub ok: bool,
    pub engine: String,
    pub patterns_compiled: usize,
    pub daachorse_us_per_1k: f64,
    pub naive_contains_us_per_1k: f64,
    pub speedup_ratio: f64,
}

pub struct QuadAutomaton {
    ac: DoubleArrayAhoCorasick<u32>,
    meta: Vec<(PatternChannel, String)>,
}

const HIJACK_TERMS: &[&str] = &[
    "duniatogel", "togel", "slot gacor", "judi online", "bandar togel",
    "maxwin", "pragmatic play", "zeus slot", "casino online", "sbobet",
    "bahis siteleri", "deneme bonusu", "sweet bonanza", "judol", "rtp slot",
];

impl QuadAutomaton {
    pub fn build_default() -> Self {
        let lex = default_lexicon();
        let mut pat_map: HashMap<String, PatternChannel> = HashMap::new();

        // Insert in ascending priority so hijack/block wins on any overlap
        for (p, _) in &lex.primary_phrases {
            if p.len() >= 3 {
                pat_map.insert(p.clone(), PatternChannel::TrIslamic);
            }
        }
        for (s, _, _) in &lex.primary_stems {
            if s.len() >= 3 {
                pat_map.insert(s.clone(), PatternChannel::TrIslamic);
            }
        }
        for t in &lex.open_chat_positive {
            if t.len() >= 3 {
                pat_map.entry(t.clone()).or_insert(PatternChannel::OpenChatPos);
            }
        }
        for t in &lex.open_chat_negative {
            if t.len() >= 3 {
                pat_map.insert(t.clone(), PatternChannel::OpenChatNeg);
            }
        }
        for t in &lex.spam_and_secular_blocklist {
            if t.len() >= 3 {
                pat_map.insert(t.clone(), PatternChannel::ForeignSpam);
            }
        }
        for t in &lex.foreign_blocklist {
            if t.len() >= 3 {
                pat_map.insert(t.clone(), PatternChannel::ForeignSpam);
            }
        }
        for &h in HIJACK_TERMS {
            pat_map.insert(h.to_string(), PatternChannel::HijackGambling);
        }

        let mut pairs: Vec<(String, PatternChannel)> = pat_map.into_iter().collect();
        pairs.sort_by(|a, b| a.0.cmp(&b.0));

        let mut pat_values: Vec<(&str, u32)> = Vec::with_capacity(pairs.len());
        let mut meta: Vec<(PatternChannel, String)> = Vec::with_capacity(pairs.len());
        for (idx, (pat, ch)) in pairs.iter().enumerate() {
            pat_values.push((pat.as_str(), idx as u32));
            meta.push((*ch, pat.clone()));
        }

        let ac = DoubleArrayAhoCorasickBuilder::new()
            .match_kind(MatchKind::Standard)
            .build_with_values(pat_values)
            .expect("daachorse quad automaton must compile");

        Self { ac, meta }
    }

    pub fn pattern_count(&self) -> usize {
        self.meta.len()
    }

    #[optimize(speed)]
    pub fn scan(&self, raw_text: &str) -> MultiScanResult {
        let folded = fold_tr(raw_text);
        let mut tr_islamic_hits = 0usize;
        let mut hijack_hits = 0usize;
        let mut open_chat_pos_hits = 0usize;
        let mut open_chat_neg_hits = 0usize;
        let mut foreign_spam_hits = 0usize;
        let mut matched_sample = Vec::new();

        for m in self.ac.find_overlapping_iter(&folded) {
            let (ch, ref pat) = self.meta[m.value() as usize];
            match ch {
                PatternChannel::TrIslamic => tr_islamic_hits += 1,
                PatternChannel::HijackGambling => hijack_hits += 1,
                PatternChannel::OpenChatPos => open_chat_pos_hits += 1,
                PatternChannel::OpenChatNeg => open_chat_neg_hits += 1,
                PatternChannel::ForeignSpam => foreign_spam_hits += 1,
            }
            if matched_sample.len() < 12 && !matched_sample.contains(pat) {
                matched_sample.push(pat.clone());
            }
        }

        let open_chat_score_delta =
            ((open_chat_pos_hits as i32) * 12).min(35) - ((open_chat_neg_hits as i32) * 12).min(24);
        MultiScanResult {
            tr_islamic_hits,
            hijack_hits,
            open_chat_pos_hits,
            open_chat_neg_hits,
            foreign_spam_hits,
            matched_sample,
            open_chat_score_delta,
            is_hijacked: hijack_hits > 0,
            is_blocked: hijack_hits > 0 || foreign_spam_hits > 0,
        }
    }
}

static GLOBAL_QUAD: OnceLock<QuadAutomaton> = OnceLock::new();

pub fn global_quad() -> &'static QuadAutomaton {
    GLOBAL_QUAD.get_or_init(QuadAutomaton::build_default)
}

pub fn run_ac_benchmark() -> AcBenchReport {
    let quad = global_quad();
    let sample = "türkiye ilahiyat ilitam bayanlar istişare hatim mukabele umre yardımlaşma sohbet grubu 2026";
    let folded = fold_tr(sample);

    let t_ac = Instant::now();
    let mut sink = 0usize;
    for _ in 0..1000 {
        for m in quad.ac.find_overlapping_iter(&folded) {
            sink = sink.wrapping_add(m.value() as usize);
        }
    }
    let ac_us = t_ac.elapsed().as_secs_f64() * 1_000_000.0;

    let t_naive = Instant::now();
    for _ in 0..1000 {
        for (_, pat) in &quad.meta {
            if folded.contains(pat.as_str()) {
                sink = sink.wrapping_add(1);
            }
        }
    }
    let naive_us = t_naive.elapsed().as_secs_f64() * 1_000_000.0;
    std::hint::black_box(sink);

    AcBenchReport {
        ok: true,
        engine: "rust-1.101-daachorse-4chan".into(),
        patterns_compiled: quad.pattern_count(),
        daachorse_us_per_1k: (ac_us * 100.0).round() / 100.0,
        naive_contains_us_per_1k: (naive_us * 100.0).round() / 100.0,
        speedup_ratio: ((naive_us / ac_us.max(0.01)) * 100.0).round() / 100.0,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quad_automaton_detects_tr_islamic_hijack_and_open_chat() {
        let q = global_quad();
        let r1 = q.scan("TÜRKİYE İLİTAMLILAR İlahiyat İstişare Sohbet");
        assert!(r1.tr_islamic_hits >= 2 && !r1.is_blocked);

        let r2 = q.scan("https://duniatogel-bet.pages.dev/togel Slot Gacor Maxwin");
        assert!(r2.is_hijacked && r2.is_blocked);

        let bench = run_ac_benchmark();
        assert!(bench.speedup_ratio > 2.0, "daachorse must outperform naive scan: {:?}", bench);
    }
}
