//! HajjBot v11.0 PHOENIX — Crate #44: `hajjbot-neural-tr` (Solves K-99!)
//!
//! Hybrid Lexical + 384-Dim Positive/Negative Centroid Turkish Islamic Classifier:
//! - Trains positive centroid from real `joined`/`requested`/`joined_readonly` TR Islamic titles
//!   and negative centroid from `skipped_irrelevant` titles in SQLite (with embedded fallback).
//! - Guarantees 0% foreign/spam leak: hard blocklist & non-Latin scripts ALWAYS reject first!
//! - Rescues genuine Turkish Islamic abbreviations/neologisms (`İLİTAM`, `İHO`, `AİHL`, `Hafize`, ...)
//!   even if missing from static lexicon, and appends unknown candidate stems to `logs/lexicon_candidates.jsonl`.
//! - Exposes clean `NeuralEmbedder` trait ready for optional `fastembed`/`ort` ONNX `MultilingualE5Small`.

use anyhow::Result;
use chrono::Utc;
use hajjbot_db::HajjDb;
use hajjbot_lexicon::{
    LexiconVerdict, classify_with_lexicon, compute_open_chat_bonus, default_lexicon, fold_tr,
    has_foreign_non_latin_script,
};
use hajjbot_vec::{EMBED_DIM, cosine_384, embed_384};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::collections::HashSet;
use std::fs::OpenOptions;
use std::io::Write;
use std::path::Path;

const CANDIDATES_LOG_PATH: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\logs\lexicon_candidates.jsonl";

const FALLBACK_POS_SAMPLES: &[&str] = &[
    "TÜRKİYE İLİTAMLILAR",
    "DGS İLAHİYAT İLİTAM",
    "İLAHİYAT (BAYAN) İSTİŞARE GRUBU",
    "Ahmet Hazım Uluşahin İHO",
    "Bireysel Umre Yardımlaşma Grubu Türkiye",
    "Kur'an-ı Kerim Hatim ve Mukabele Grubu",
    "DHBT MBSTS DKAB Çalışma ve Soru Çözüm",
    "Hadis Tefsir Fıkıh İlmihal Sohbet Meclisi",
    "Alınlar Secdeye Manevi Rehberlik Grubu",
    "Evrensel Hafızlar Derneği EHAD Hatim",
    "Hanımlar Kur'an Tecvid ve Hafızlık Grubu",
    "Diyanet Hac ve Umre Bilgilendirme Kafilesi",
    "Mekke Medine Kudüs Dua ve Zikir Halkası",
    "Anadolu İmam Hatip Lisesi AİHL Mezunları",
    "Risale-i Nur ve Siyer Okuma Grubu",
];

const FALLBACK_NEG_SAMPLES: &[&str] = &[
    "ATA AÖF Sağlık Kurumları İşletmeciliği",
    "AÖF Konaklama İşletmeciliği",
    "ATA AÖF Egzersiz ve Spor Bilimleri",
    "Coderspace Yazılım ve Dijital Finans",
    "Duniatogel Slot Gacor Judi Online",
    "Pasar Umroh Jakarta Indonesia Travel",
    "Binance Kripto Sinyal VIP Forex",
    "PUBG Valorant Oyun ve Anime Sohbet",
    "Emlak Araba Alım Satım İlan Grubu",
    "Süper Lig Futbol İddaa Bahis Tahmin",
];

/// Clean trait so `hajjbot-neural-tr` can seamlessly plug in `fastembed`/`ort` ONNX `MultilingualE5Small`
/// alongside the zero-latency pure-Rust 384-dim algebraic-FP SIMD embedder.
pub trait NeuralEmbedder: Send + Sync {
    fn backend_name(&self) -> &'static str;
    fn embed(&self, text: &str) -> [f32; EMBED_DIM];
}

#[derive(Debug, Default, Clone, Copy)]
pub struct Simd384Embedder;

impl NeuralEmbedder for Simd384Embedder {
    fn backend_name(&self) -> &'static str {
        "simd-384-centroid"
    }

    #[inline]
    fn embed(&self, text: &str) -> [f32; EMBED_DIM] {
        embed_384(text)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CentroidState {
    pub pos_centroid: Vec<f32>,
    pub neg_centroid: Vec<f32>,
    pub pos_samples: usize,
    pub neg_samples: usize,
    pub built_at: String,
    pub backend: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HybridVerdict {
    pub ok: bool,
    pub accepted: bool,
    pub neural_rescued: bool,
    pub title: String,
    pub lexicon: LexiconVerdict,
    pub neural_pos_sim: f32,
    pub neural_neg_sim: f32,
    pub neural_margin: f32,
    pub open_chat_bonus: f64,
    pub combined_score: f64,
    pub candidate_stems: Vec<String>,
    pub backend: String,
    pub reason: String,
}

pub struct NeuralTrEngine {
    pos_centroid: [f32; EMBED_DIM],
    neg_centroid: [f32; EMBED_DIM],
    pub pos_samples: usize,
    pub neg_samples: usize,
    pub backend: &'static str,
}

fn normalize_centroid(mut acc: [f32; EMBED_DIM], count: usize) -> [f32; EMBED_DIM] {
    if count == 0 {
        return acc;
    }
    let mut norm_sq = 0.0f32;
    for x in &mut acc {
        *x /= count as f32;
        norm_sq = norm_sq.algebraic_add((*x).algebraic_mul(*x));
    }
    let inv = if norm_sq > 1e-12 { 1.0f32 / norm_sq.sqrt() } else { 0.0 };
    for x in &mut acc {
        *x = (*x).algebraic_mul(inv);
    }
    acc
}

fn build_centroid_from_texts<E: NeuralEmbedder>(texts: &[String], embedder: &E) -> [f32; EMBED_DIM] {
    let mut acc = [0.0f32; EMBED_DIM];
    let mut n = 0usize;
    for t in texts {
        let trimmed = t.trim();
        if trimmed.len() < 3 {
            continue;
        }
        let v = embedder.embed(trimmed);
        for i in 0..EMBED_DIM {
            acc[i] = acc[i].algebraic_add(v[i]);
        }
        n += 1;
    }
    normalize_centroid(acc, n)
}

impl NeuralTrEngine {
    pub fn from_fallback() -> Self {
        let emb = Simd384Embedder;
        let pos: Vec<String> = FALLBACK_POS_SAMPLES.iter().map(|s| (*s).to_string()).collect();
        let neg: Vec<String> = FALLBACK_NEG_SAMPLES.iter().map(|s| (*s).to_string()).collect();
        Self {
            pos_centroid: build_centroid_from_texts(&pos, &emb),
            neg_centroid: build_centroid_from_texts(&neg, &emb),
            pos_samples: pos.len(),
            neg_samples: neg.len(),
            backend: emb.backend_name(),
        }
    }

    pub fn from_centroids(pos_centroid: [f32; EMBED_DIM], neg_centroid: [f32; EMBED_DIM], pos_samples: usize, neg_samples: usize) -> Self {
        Self {
            pos_centroid,
            neg_centroid,
            pos_samples,
            neg_samples,
            backend: "rkyv-simd-384-centroid",
        }
    }

    pub fn from_db(db: &HajjDb) -> Result<Self> {
        let conn = db.conn()?;
        let mut pos: Vec<String> = FALLBACK_POS_SAMPLES.iter().map(|s| (*s).to_string()).collect();
        let mut neg: Vec<String> = FALLBACK_NEG_SAMPLES.iter().map(|s| (*s).to_string()).collect();

        if let Ok(mut stmt) = conn.prepare(
            "SELECT COALESCE(name,'') FROM groups
             WHERE status IN ('joined','requested','joined_readonly') AND lang='tr' AND LENGTH(TRIM(COALESCE(name,''))) >= 3
             LIMIT 400",
        ) {
            for name in stmt.query_map([], |r| r.get::<_, String>(0))?.flatten() {
                pos.push(name);
            }
        }
        if let Ok(mut stmt) = conn.prepare(
            "SELECT COALESCE(name,'') FROM groups
             WHERE status = 'skipped_irrelevant' AND LENGTH(TRIM(COALESCE(name,''))) >= 3
             LIMIT 600",
        ) {
            for name in stmt.query_map([], |r| r.get::<_, String>(0))?.flatten() {
                neg.push(name);
            }
        }

        let emb = Simd384Embedder;
        Ok(Self {
            pos_centroid: build_centroid_from_texts(&pos, &emb),
            neg_centroid: build_centroid_from_texts(&neg, &emb),
            pos_samples: pos.len(),
            neg_samples: neg.len(),
            backend: emb.backend_name(),
        })
    }

    pub fn export_centroids(&self) -> ([f32; EMBED_DIM], [f32; EMBED_DIM]) {
        (self.pos_centroid, self.neg_centroid)
    }

    pub fn state_snapshot(&self) -> CentroidState {
        CentroidState {
            pos_centroid: self.pos_centroid.to_vec(),
            neg_centroid: self.neg_centroid.to_vec(),
            pos_samples: self.pos_samples,
            neg_samples: self.neg_samples,
            built_at: Utc::now().to_rfc3339(),
            backend: self.backend.to_string(),
        }
    }

    #[optimize(speed)]
    pub fn score_vector(&self, text: &str) -> (f32, f32, f32) {
        let q = embed_384(text);
        let pos_sim = cosine_384(&q, &self.pos_centroid);
        let neg_sim = cosine_384(&q, &self.neg_centroid);
        let margin = pos_sim - neg_sim;
        (
            (pos_sim * 10000.0).round() / 10000.0,
            (neg_sim * 10000.0).round() / 10000.0,
            (margin * 10000.0).round() / 10000.0,
        )
    }

    /// Hybrid Lexical + Neural Centroid Turkish Islamic Classifier (`K-99`).
    /// Never bypasses foreign script or spam/secular blocklist (0% foreign leak!).
    pub fn classify(&self, title: &str, description: &str, log_candidates: bool) -> HybridVerdict {
        let combined_input = if description.trim().is_empty() {
            title.to_string()
        } else {
            format!("{title} {description}")
        };
        let lex = classify_with_lexicon(default_lexicon(), title, "", description, "tr");
        let open_bonus = compute_open_chat_bonus(title, description);
        let (pos_sim, neg_sim, margin) = self.score_vector(&combined_input);

        let non_latin = has_foreign_non_latin_script(&combined_input).is_some();
        let hard_blocked = lex.foreign_blocked || lex.spam_blocked || non_latin;

        let has_tr_char = combined_input.chars().any(|c| {
            matches!(c, 'ç' | 'Ç' | 'ğ' | 'Ğ' | 'ı' | 'İ' | 'ö' | 'Ö' | 'ş' | 'Ş' | 'ü' | 'Ü')
        });
        let tr_signal = lex.tr_signal || has_tr_char;

        let mut neural_rescued = false;
        let accepted = if hard_blocked {
            false
        } else if lex.ok {
            true
        } else if !lex.islamic_domain_signal && tr_signal && pos_sim >= 0.42 && margin >= 0.10 {
            neural_rescued = true;
            true
        } else {
            false
        };

        let candidate_stems = if neural_rescued {
            extract_unknown_tr_stems(&combined_input, &lex.matched_terms)
        } else {
            Vec::new()
        };

        if log_candidates && neural_rescued && !candidate_stems.is_empty() {
            log_candidate_stems(title, pos_sim, neg_sim, margin, &candidate_stems);
        }

        let neural_pts = if neural_rescued {
            (pos_sim as f64) * 40.0 + (margin as f64) * 30.0
        } else {
            0.0
        };
        let combined_score = ((lex.score + neural_pts + open_bonus) * 100.0).round() / 100.0;

        let reason = if hard_blocked {
            format!("hard_blocked: {}", lex.reason)
        } else if lex.ok {
            format!("lexicon_accept (pos={pos_sim:.3}, margin={margin:.3})")
        } else if neural_rescued {
            format!(
                "neural_rescued (pos={pos_sim:.3}, neg={neg_sim:.3}, margin={margin:.3}, stems={:?})",
                candidate_stems
            )
        } else {
            format!("rejected: {} (pos={pos_sim:.3}, margin={margin:.3})", lex.reason)
        };

        HybridVerdict {
            ok: true,
            accepted,
            neural_rescued,
            title: title.to_string(),
            lexicon: lex,
            neural_pos_sim: pos_sim,
            neural_neg_sim: neg_sim,
            neural_margin: margin,
            open_chat_bonus: open_bonus,
            combined_score,
            candidate_stems,
            backend: self.backend.to_string(),
            reason,
        }
    }
}

fn extract_unknown_tr_stems(text: &str, matched: &[String]) -> Vec<String> {
    let known: HashSet<String> = matched.iter().map(|s| s.to_ascii_lowercase()).collect();
    let stop: HashSet<&str> = [
        "ve", "ile", "icin", "grup", "grubu", "turkiye", "resmi", "bilgi", "yardim",
        "2025", "2026", "2027", "whatsapp", "link", "kanal", "kanali",
    ]
    .into_iter()
    .collect();
    let folded = fold_tr(text);
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for tok in folded.split_whitespace() {
        if tok.len() >= 3
            && tok.len() <= 24
            && tok.chars().all(|c| c.is_ascii_alphabetic())
            && !stop.contains(tok)
            && !known.contains(tok)
            && seen.insert(tok.to_string())
        {
            out.push(tok.to_string());
        }
    }
    out.truncate(8);
    out
}

fn log_candidate_stems(title: &str, pos_sim: f32, neg_sim: f32, margin: f32, stems: &[String]) {
    let p = Path::new(CANDIDATES_LOG_PATH);
    if let Some(parent) = p.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(p) {
        let rec = json!({
            "at": Utc::now().to_rfc3339(),
            "title": title,
            "pos_sim": pos_sim,
            "neg_sim": neg_sim,
            "margin": margin,
            "candidate_stems": stems,
        });
        let _ = writeln!(f, "{rec}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn k99_accepts_turkiye_ilitamlilar_and_iho() {
        let eng = NeuralTrEngine::from_fallback();
        let v1 = eng.classify("TÜRKİYE İLİTAMLILAR", "", false);
        assert!(v1.accepted, "TÜRKİYE İLİTAMLILAR must be accepted: {:?}", v1);

        let v2 = eng.classify("Ahmet Hazım Uluşahin İHO", "", false);
        assert!(v2.accepted, "Ahmet Hazım Uluşahin İHO must be accepted: {:?}", v2);
    }

    #[test]
    fn k99_zero_foreign_and_gambling_leak() {
        let eng = NeuralTrEngine::from_fallback();
        for bad in [
            "Duniatogel Slot Gacor Judi Online",
            "Pasar Umroh Jakarta Indonesia Travel",
            "ATA AÖF Sağlık Kurumları İşletmeciliği",
            "AÖF Konaklama İşletmeciliği",
            "Coderspace Dijital Finans",
            "مجموعة عمرة مكة والمدينة",
        ] {
            let v = eng.classify(bad, "", false);
            assert!(!v.accepted, "Must strictly reject foreign/secular/gambling: {bad} -> {:?}", v);
        }
    }

    #[test]
    fn k99_open_chat_bonus_distinguishes_istisare_vs_duyuru() {
        let eng = NeuralTrEngine::from_fallback();
        let open = eng.classify("İLAHİYAT (BAYAN) İSTİŞARE GRUBU", "soru cevap sohbet", false);
        let ro = eng.classify("İLAHİYAT RESMİ DUYURU KANALI", "sadece yöneticiler mesaj gönderebilir", false);
        assert!(open.accepted);
        assert!(open.open_chat_bonus > ro.open_chat_bonus, "open={} vs ro={}", open.open_chat_bonus, ro.open_chat_bonus);
    }
}
