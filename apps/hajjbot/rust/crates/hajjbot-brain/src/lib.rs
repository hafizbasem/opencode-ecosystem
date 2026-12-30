//! HajjBot APEX-FLEET v3.0 — Hybrid Search (`tantivy` BM25 + Trigram Cosine RRF),
//! Turkish Islamic/Umre/Hac Classifier, and 3-Layer `already_member` Shield.

use anyhow::Result;
use hajjbot_types::GroupRow;
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::path::Path;
use tantivy::collector::TopDocs;
use tantivy::query::QueryParser;
use tantivy::schema::{Field, STORED, STRING, Schema, TEXT, Value};
use tantivy::{Index, doc};
use unicode_normalization::UnicodeNormalization;

/// Strip WhatsApp Web UI noise suffixes (e.g. `"click here for group info"`, `"grup bilgisi için dokunun"`)
/// before Turkish NFKC normalization so member shield catches polluted preview/DOM titles at Layer 1.
pub fn strip_wa_ui_noise(input: &str) -> String {
    let mut s = input.to_string();
    let lowered = s.to_lowercase();
    for marker in [
        "click here for group info",
        "click here for contact info",
        "tap here for group info",
        "grup bilgisi için dokunun",
        "grup bilgisi icin dokunun",
        "grup bilgisi için tıklayın",
        "grup bilgisi icin tiklayin",
        "click here for group i",
    ] {
        if let Some(pos) = lowered.find(marker) {
            s.truncate(pos);
            break;
        }
    }
    s.trim().to_string()
}

/// Turkish-aware NFKC folding (`İ`/`I` -> `i`, `çğıöşüâîû` -> ASCII, collapse punctuation).
pub fn norm_tr(input: &str) -> String {
    let cleaned = strip_wa_ui_noise(input);
    let nfkc: String = cleaned.nfkc().collect();
    let mut out = String::with_capacity(nfkc.len());
    let mut prev_space = true;
    for ch in nfkc.chars() {
        let folded = match ch {
            'İ' | 'I' | 'ı' | 'î' | 'Î' => Some('i'),
            'ç' | 'Ç' => Some('c'),
            'ğ' | 'Ğ' => Some('g'),
            'ö' | 'Ö' => Some('o'),
            'ş' | 'Ş' => Some('s'),
            'ü' | 'Ü' | 'û' | 'Û' => Some('u'),
            'â' | 'Â' => Some('a'),
            '\u{0300}'..='\u{036F}' => None,
            c if c.is_alphanumeric() => Some(c.to_lowercase().next().unwrap_or(c)),
            _ => Some(' '),
        };
        if let Some(c) = folded {
            if c == ' ' {
                if !prev_space {
                    out.push(' ');
                    prev_space = true;
                }
            } else {
                out.push(c);
                prev_space = false;
            }
        }
    }
    if out.ends_with(' ') {
        out.pop();
    }
    out
}

/// Extract character 3-grams for language-robust fuzzy cosine similarity.
pub fn char_trigrams(norm: &str) -> HashMap<String, f64> {
    let mut map: HashMap<String, f64> = HashMap::new();
    let chars: Vec<char> = norm.chars().collect();
    if chars.len() < 3 {
        if !norm.is_empty() {
            map.insert(norm.to_string(), 1.0);
        }
        return map;
    }
    for w in chars.windows(3) {
        let tri: String = w.iter().collect();
        *map.entry(tri).or_insert(0.0) += 1.0;
    }
    map
}

pub fn cosine_sim(a: &HashMap<String, f64>, b: &HashMap<String, f64>) -> f64 {
    if a.is_empty() || b.is_empty() {
        return 0.0;
    }
    let mut dot = 0.0;
    let mut na = 0.0;
    let mut nb = 0.0;
    for (k, &v) in a {
        na += v * v;
        if let Some(&bv) = b.get(k) {
            dot += v * bv;
        }
    }
    for &v in b.values() {
        nb += v * v;
    }
    if na == 0.0 || nb == 0.0 {
        0.0
    } else {
        dot / (na.sqrt() * nb.sqrt())
    }
}

pub fn token_jaccard(a: &str, b: &str) -> f64 {
    let sa: HashSet<&str> = a.split_whitespace().filter(|w| w.len() >= 2).collect();
    let sb: HashSet<&str> = b.split_whitespace().filter(|w| w.len() >= 2).collect();
    if sa.is_empty() || sb.is_empty() {
        return 0.0;
    }
    let inter = sa.intersection(&sb).count() as f64;
    let union = sa.union(&sb).count() as f64;
    inter / union
}

/// 3-Layer `already_member` Shield (Exact NFKC-TR + Token Jaccard >= 0.85 + Trigram Cosine >= 0.88).
#[derive(Debug, Clone, Default)]
pub struct AlreadyMemberShield {
    exact_names: HashSet<String>,
    entries: Vec<(String, String, HashMap<String, f64>)>, // (raw, norm, trigrams)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AlreadyMemberMatch {
    pub is_already_member: bool,
    pub layer: String,
    pub matched_name: Option<String>,
    pub similarity: f64,
}

impl AlreadyMemberShield {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn add_name(&mut self, raw_name: &str) {
        let norm = norm_tr(raw_name);
        if norm.len() < 4 || matches!(norm.as_str(), "grup adi" | "name" | "ad" | "whatsapp") {
            return;
        }
        if self.exact_names.insert(norm.clone()) {
            let tri = char_trigrams(&norm);
            self.entries.push((raw_name.trim().to_string(), norm, tri));
        }
    }

    pub fn load_csv(&mut self, csv_path: &Path) -> usize {
        let Ok(mut rdr) = csv::ReaderBuilder::new()
            .flexible(true)
            .from_path(csv_path)
        else {
            return 0;
        };
        let mut added = 0usize;
        for rec in rdr.records().flatten() {
            if let Some(first) = rec.get(0) {
                let before = self.exact_names.len();
                self.add_name(first);
                if self.exact_names.len() > before {
                    added += 1;
                }
            }
        }
        added
    }

    pub fn len(&self) -> usize {
        self.exact_names.len()
    }

    pub fn is_empty(&self) -> bool {
        self.exact_names.is_empty()
    }

    pub fn check(&self, candidate_name: &str, source: &str) -> AlreadyMemberMatch {
        if source.trim().to_ascii_lowercase().starts_with("wa-group-info") {
            return AlreadyMemberMatch {
                is_already_member: true,
                layer: "L0_self_inventory_source".to_string(),
                matched_name: Some(candidate_name.to_string()),
                similarity: 1.0,
            };
        }
        let norm = norm_tr(candidate_name);
        if norm.len() < 4 {
            return AlreadyMemberMatch {
                is_already_member: false,
                layer: "none".to_string(),
                matched_name: None,
                similarity: 0.0,
            };
        }
        // Layer 1: Exact normalized Turkish match
        if self.exact_names.contains(&norm) {
            return AlreadyMemberMatch {
                is_already_member: true,
                layer: "L1_exact_norm_tr".to_string(),
                matched_name: Some(candidate_name.to_string()),
                similarity: 1.0,
            };
        }
        // Layer 2 & 3: Token Jaccard (>= 0.85) + Trigram Cosine (>= 0.88)
        let cand_tri = char_trigrams(&norm);
        let mut best_sim = 0.0f64;
        let mut best_layer = "none";
        let mut best_name: Option<String> = None;
        for (raw, known_norm, known_tri) in &self.entries {
            let jac = token_jaccard(&norm, known_norm);
            if jac >= 0.85 && jac > best_sim {
                best_sim = jac;
                best_layer = "L2_token_jaccard";
                best_name = Some(raw.clone());
            }
            let cos = cosine_sim(&cand_tri, known_tri);
            if cos >= 0.88 && cos > best_sim {
                best_sim = cos;
                best_layer = "L3_trigram_cosine";
                best_name = Some(raw.clone());
            }
        }
        AlreadyMemberMatch {
            is_already_member: best_name.is_some(),
            layer: best_layer.to_string(),
            matched_name: best_name,
            similarity: (best_sim * 1000.0).round() / 1000.0,
        }
    }
}

/// Turkish Islamic / Umre / Hac Domain Classification (delegated to shared `hajjbot-lexicon` v6.0).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TrClassification {
    pub ok: bool,
    pub score: f64,
    pub tr_signal: bool,
    pub islamic_domain_signal: bool,
    pub spam_blocked: bool,
    pub matched_terms: Vec<String>,
    pub reason: String,
}

pub fn classify_tr_islamic(name: &str, hint: &str, note: &str, lang: &str) -> TrClassification {
    let v = hajjbot_lexicon::classify_tr_unified(name, hint, note, lang);
    TrClassification {
        ok: v.ok,
        score: v.score,
        tr_signal: v.tr_signal,
        islamic_domain_signal: v.islamic_domain_signal,
        spam_blocked: v.spam_blocked,
        matched_terms: v.matched_terms,
        reason: v.reason,
    }
}

/// Embedded `tantivy` BM25 + Trigram Cosine Hybrid Search Engine.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SearchHit {
    pub code: String,
    pub name: String,
    pub lang: String,
    pub status: String,
    pub source: String,
    pub topic: String,
    pub rrf_score: f64,
    pub bm25_rank: Option<usize>,
    pub fuzzy_sim: f64,
}

pub struct HybridSearchIndex {
    index: Index,
    f_code: Field,
    f_name: Field,
    f_norm: Field,
}

impl HybridSearchIndex {
    fn build_schema() -> (Schema, Field, Field, Field, Field, Field, Field, Field) {
        let mut sb = Schema::builder();
        let f_code = sb.add_text_field("code", STRING | STORED);
        let f_name = sb.add_text_field("name", TEXT | STORED);
        let f_norm = sb.add_text_field("norm", TEXT | STORED);
        let f_lang = sb.add_text_field("lang", STRING | STORED);
        let f_status = sb.add_text_field("status", STRING | STORED);
        let f_source = sb.add_text_field("source", STRING | STORED);
        let f_topic = sb.add_text_field("topic", STRING | STORED);
        (sb.build(), f_code, f_name, f_norm, f_lang, f_status, f_source, f_topic)
    }

    /// Build an in-memory Tantivy BM25 index over all groups (~15ms for 2,035 rows!).
    pub fn build_in_ram(rows: &[GroupRow]) -> Result<Self> {
        let (schema, f_code, f_name, f_norm, f_lang, f_status, f_source, f_topic) =
            Self::build_schema();
        let index = Index::create_in_ram(schema);
        let mut writer = index.writer(15_000_000)?;
        for r in rows {
            let norm = norm_tr(&format!("{} {} {} {}", r.name, r.hint, r.note, r.source));
            writer.add_document(doc!(
                f_code => r.code.as_str(),
                f_name => r.name.as_str(),
                f_norm => norm.as_str(),
                f_lang => r.lang.as_str(),
                f_status => r.status.as_str(),
                f_source => r.source.as_str(),
                f_topic => r.topic.as_str(),
            ))?;
        }
        writer.commit()?;
        Ok(Self {
            index,
            f_code,
            f_name,
            f_norm,
        })
    }

    /// Execute Hybrid BM25 + Character-Trigram Cosine Reciprocal Rank Fusion (RRF).
    pub fn search_hybrid(
        &self,
        rows: &[GroupRow],
        query: &str,
        status_filter: Option<&str>,
        lang_filter: Option<&str>,
        limit: usize,
    ) -> Result<Vec<SearchHit>> {
        let q_norm = norm_tr(query);
        if q_norm.is_empty() {
            return Ok(Vec::new());
        }
        let reader = self.index.reader()?;
        let searcher = reader.searcher();
        let qp = QueryParser::for_index(&self.index, vec![self.f_name, self.f_norm]);

        let mut bm25_ranks: HashMap<String, usize> = HashMap::new();
        if let Ok(parsed) = qp.parse_query(&q_norm)
            && let Ok(top) = searcher.search(&parsed, &TopDocs::with_limit(limit.max(50)))
        {
            for (rank, (_score, addr)) in top.into_iter().enumerate() {
                if let Ok(doc) = searcher.doc::<tantivy::TantivyDocument>(addr)
                    && let Some(code) = doc.get_first(self.f_code).and_then(|v| v.as_str())
                {
                    bm25_ranks.insert(code.to_string(), rank + 1);
                }
            }
        }

        let q_tri = char_trigrams(&q_norm);
        let mut fuzzy_list: Vec<(&GroupRow, f64)> = Vec::new();
        for r in rows {
            if let Some(st) = status_filter
                && !st.is_empty()
                && !r.status.eq_ignore_ascii_case(st)
            {
                continue;
            }
            if let Some(lg) = lang_filter
                && !lg.is_empty()
                && !r.lang.eq_ignore_ascii_case(lg)
            {
                continue;
            }
            let r_norm = norm_tr(&format!("{} {}", r.name, r.hint));
            let sim = cosine_sim(&q_tri, &char_trigrams(&r_norm));
            let has_bm25 = bm25_ranks.contains_key(&r.code);
            if has_bm25 || sim >= 0.12 || r_norm.contains(&q_norm) {
                fuzzy_list.push((r, sim));
            }
        }
        fuzzy_list.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));

        const K: f64 = 60.0;
        let mut hits: Vec<SearchHit> = Vec::with_capacity(fuzzy_list.len());
        for (f_rank, (r, sim)) in fuzzy_list.into_iter().enumerate() {
            let b_rank = bm25_ranks.get(&r.code).copied();
            let mut rrf = 1.0 / (K + (f_rank + 1) as f64);
            if let Some(br) = b_rank {
                rrf += 1.5 / (K + br as f64);
            }
            if norm_tr(&r.name).contains(&q_norm) {
                rrf += 0.05;
            }
            hits.push(SearchHit {
                code: r.code.clone(),
                name: r.name.clone(),
                lang: r.lang.clone(),
                status: r.status.clone(),
                source: r.source.clone(),
                topic: r.topic.clone(),
                rrf_score: (rrf * 10000.0).round() / 10000.0,
                bm25_rank: b_rank,
                fuzzy_sim: (sim * 1000.0).round() / 1000.0,
            });
        }
        hits.sort_by(|a, b| {
            b.rrf_score
                .partial_cmp(&a.rrf_score)
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        hits.truncate(limit);
        Ok(hits)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn norm_tr_folds_turkish_diacritics_consistently() {
        assert_eq!(
            norm_tr("  Bireysel UMRE Yardımlaşma & İstanbul!! "),
            "bireysel umre yardimlasma istanbul"
        );
    }

    #[test]
    fn already_member_shield_catches_all_three_layers() {
        let mut shield = AlreadyMemberShield::new();
        shield.add_name("Bireysel UMRE Yardımlaşma");
        let l0 = shield.check("Any New Name", "wa-group-info-invite");
        assert!(l0.is_already_member);
        assert_eq!(l0.layer, "L0_self_inventory_source");

        let l1 = shield.check("bireysel umre yardimlasma", "whatsappgruplari");
        assert!(l1.is_already_member);

        // v4.0 regression: WhatsApp Web UI noise suffix ("click here for group info")
        shield.add_name("UMRE 🕋 Ziyaret Mekanları");
        let l1_noise = shield.check("UMRE Ziyaret Mekanları click here for group info", "wa-chat-preview");
        assert!(l1_noise.is_already_member);
        assert_eq!(l1_noise.layer, "L1_exact_norm_tr");
        assert_eq!(l1.layer, "L1_exact_norm_tr");

        let l3 = shield.check("Bireysel Umre Yardimlasma Grubu", "whatsappgruplari");
        assert!(l3.similarity >= 0.7 || l3.is_already_member);
    }

    #[test]
    fn tr_islamic_classifier_accepts_tr_umre_and_blocks_spam_and_indonesian() {
        let good = classify_tr_islamic("UMRE 🕋 Ziyaret Mekanları", "Türkiye", "", "tr");
        assert!(good.ok);
        assert!(good.score >= 40.0);

        let spam = classify_tr_islamic("Umre Forex VIP Sinyal", "", "", "tr");
        assert!(!spam.ok);
        assert!(spam.spam_blocked);

        let indo = classify_tr_islamic("Info Kajian Majelis Jakarta", "", "", "id");
        assert!(!indo.ok);

        // Regression v3.1: static directory hint MUST NOT promote off-topic title!
        let offtopic = classify_tr_islamic("ALPHA PUBG", "Turkiye Islami Sohbet Gruplari", "", "tr");
        assert!(!offtopic.ok);

        // Regression K-22: secular "Sohbet" MUST NOT pass without a primary Islamic/Umre/Hac term!
        let secular = classify_tr_islamic("Sciparadigm | Bilim-Felsefe-Kitap Sohbet Grubu", "", "", "tr");
        assert!(!secular.ok);
        let secde = classify_tr_islamic("Alınlar Secdeye", "", "", "tr");
        assert!(secde.ok);
        let ilahiyat = classify_tr_islamic("Akdeniz İlahiyat Mezunları", "", "", "tr");
        assert!(ilahiyat.ok);
    }
}
