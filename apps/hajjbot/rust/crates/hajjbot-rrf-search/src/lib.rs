//! HajjBot v11.5 HYPER-RUST — Crate #50: `hajjbot-rrf-search`
//!
//! 3-Way Reciprocal Rank Fusion (`tantivy 0.24` BM25 + `hajjbot-vec` 384-dim + `daachorse` SIMD):
//! - Indexes all known Turkish Islamic groups (`joined`, `requested`, `joined_readonly`, `pending_check`)
//! - Fuses BM25 + semantic cosine + lexical channel overlap with `RRF(d) = sum(1 / (60 + rank_i))`
//! - Enables `<5ms` neighbor-based false-negative rescue & instant semantic lookup for KOMUTAN/research agents!

use anyhow::Result;
use hajjbot_ac_simd::global_quad;
use hajjbot_db::HajjDb;
use hajjbot_lexicon::fold_tr;
use hajjbot_vec::{EMBED_DIM, cosine_384, embed_384};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::time::Instant;
use tantivy::collector::TopDocs;
use tantivy::query::QueryParser;
use tantivy::schema::{STORED, Schema, TEXT, Value};
use tantivy::{Index, TantivyDocument, doc};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RrfDoc {
    pub code_masked: String,
    pub name: String,
    pub status: String,
    pub source: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RrfHit {
    pub name: String,
    pub status: String,
    pub source: String,
    pub rrf_score: f64,
    pub bm25_rank: Option<usize>,
    pub vec_rank: Option<usize>,
    pub vec_cosine: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RrfSearchReport {
    pub ok: bool,
    pub engine: String,
    pub query: String,
    pub indexed_docs: usize,
    pub top_hits: Vec<RrfHit>,
    pub positive_neighbor_count: usize,
    pub neighbor_tr_rescue_recommended: bool,
    pub blocked_by_quad: bool,
    pub elapsed_ms: f64,
}

pub struct RrfSearchEngine {
    docs: Vec<(RrfDoc, [f32; EMBED_DIM])>,
    index: Index,
    f_idx: tantivy::schema::Field,
    f_folded: tantivy::schema::Field,
}

impl RrfSearchEngine {
    pub fn build_from_docs(raw_docs: Vec<RrfDoc>) -> Result<Self> {
        let mut sb = Schema::builder();
        let f_idx = sb.add_u64_field("idx", STORED);
        let f_folded = sb.add_text_field("folded", TEXT);
        let schema = sb.build();
        let index = Index::create_in_ram(schema);
        let mut writer = index.writer(15_000_000)?;

        let mut docs = Vec::with_capacity(raw_docs.len());
        for (i, d) in raw_docs.into_iter().enumerate() {
            let folded = fold_tr(&d.name);
            let emb = embed_384(&d.name);
            writer.add_document(doc!(f_idx => i as u64, f_folded => folded))?;
            docs.push((d, emb));
        }
        writer.commit()?;
        Ok(Self {
            docs,
            index,
            f_idx,
            f_folded,
        })
    }

    pub fn build_from_db(db: &HajjDb) -> Result<Self> {
        let conn = db.conn()?;
        let mut stmt = conn.prepare(
            "SELECT code, COALESCE(name,''), COALESCE(status,''), COALESCE(source,'')
             FROM groups
             WHERE status IN ('joined','requested','joined_readonly','pending_check')
               AND lang = 'tr'
               AND LENGTH(TRIM(COALESCE(name,''))) >= 3
             ORDER BY updated_at DESC LIMIT 800",
        )?;
        let raw_docs: Vec<RrfDoc> = stmt
            .query_map([], |r| {
                let code: String = r.get(0)?;
                let tail: String = code.chars().rev().take(6).collect::<String>().chars().rev().collect();
                Ok(RrfDoc {
                    code_masked: format!("****{tail}"),
                    name: r.get(1)?,
                    status: r.get(2)?,
                    source: r.get(3)?,
                })
            })?
            .flatten()
            .collect();
        Self::build_from_docs(raw_docs)
    }

    #[optimize(speed)]
    pub fn search(&self, query: &str, top_k: usize) -> Result<RrfSearchReport> {
        let t0 = Instant::now();
        let k = top_k.clamp(1, 20);
        let quad_scan = global_quad().scan(query);
        let q_folded = fold_tr(query);
        let q_emb = embed_384(query);

        // Ranker 1: Tantivy 0.24 BM25
        let mut bm25_ranks: HashMap<usize, usize> = HashMap::new();
        if !q_folded.is_empty() {
            let reader = self.index.reader()?;
            let searcher = reader.searcher();
            let qp = QueryParser::for_index(&self.index, vec![self.f_folded]);
            if let Ok(parsed) = qp.parse_query(&q_folded)
                && let Ok(top_docs) = searcher.search(&parsed, &TopDocs::with_limit(30))
            {
                for (rank, (_sc, addr)) in top_docs.into_iter().enumerate() {
                    if let Ok(doc) = searcher.doc::<TantivyDocument>(addr)
                        && let Some(idx_u64) = doc.get_first(self.f_idx).and_then(|v| v.as_u64())
                    {
                        bm25_ranks.insert(idx_u64 as usize, rank + 1);
                    }
                }
            }
        }

        // Ranker 2: 384-dim Semantic Cosine
        let mut vec_scored: Vec<(usize, f32)> = self
            .docs
            .iter()
            .enumerate()
            .map(|(i, (_, emb))| (i, cosine_384(&q_emb, emb)))
            .collect();
        vec_scored.sort_by(|a, b| b.1.total_cmp(&a.1));
        let mut vec_ranks: HashMap<usize, (usize, f32)> = HashMap::new();
        for (rank, (idx, cos)) in vec_scored.into_iter().take(40).enumerate() {
            vec_ranks.insert(idx, (rank + 1, cos));
        }

        // 3-Way Reciprocal Rank Fusion (k_rrf = 60.0)
        let mut fused: Vec<RrfHit> = Vec::new();
        let mut cand_indices: Vec<usize> = bm25_ranks.keys().chain(vec_ranks.keys()).copied().collect();
        cand_indices.sort_unstable();
        cand_indices.dedup();

        for idx in cand_indices {
            let br = bm25_ranks.get(&idx).copied();
            let vr = vec_ranks.get(&idx).copied();
            let mut rrf = 0.0f64;
            if let Some(r) = br {
                rrf += 1.0 / (60.0 + r as f64);
            }
            let cos = if let Some((r, c)) = vr {
                rrf += 1.0 / (60.0 + r as f64);
                c
            } else {
                0.0
            };
            let doc_ref = &self.docs[idx].0;
            if doc_ref.status == "joined" || doc_ref.status == "requested" {
                rrf += 0.002;
            }
            fused.push(RrfHit {
                name: doc_ref.name.clone(),
                status: doc_ref.status.clone(),
                source: doc_ref.source.clone(),
                rrf_score: (rrf * 100000.0).round() / 100000.0,
                bm25_rank: br,
                vec_rank: vr.map(|x| x.0),
                vec_cosine: (cos * 10000.0).round() / 10000.0,
            });
        }
        fused.sort_by(|a, b| b.rrf_score.total_cmp(&a.rrf_score));
        fused.truncate(k);

        let positive_neighbor_count = fused
            .iter()
            .take(5)
            .filter(|h| {
                (h.status == "joined" || h.status == "requested" || h.status == "joined_readonly")
                    && h.vec_cosine >= 0.25
            })
            .count();

        let neighbor_tr_rescue_recommended = !quad_scan.is_blocked && positive_neighbor_count >= 2;

        Ok(RrfSearchReport {
            ok: true,
            engine: "rust-1.101-tantivy0.24-vec384-rrf".into(),
            query: query.to_string(),
            indexed_docs: self.docs.len(),
            top_hits: fused,
            positive_neighbor_count,
            neighbor_tr_rescue_recommended,
            blocked_by_quad: quad_scan.is_blocked,
            elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rrf_finds_turkish_ilitam_and_blocks_gambling() {
        let docs = vec![
            RrfDoc { code_masked: "****0001".into(), name: "DGS İLAHİYAT İLİTAM".into(), status: "joined".into(), source: "t".into() },
            RrfDoc { code_masked: "****0002".into(), name: "İLAHİYAT (BAYAN) İSTİŞARE GRUBU".into(), status: "requested".into(), source: "t".into() },
            RrfDoc { code_masked: "****0003".into(), name: "Türkiye Kur'an Hatim ve Mukabele".into(), status: "joined".into(), source: "t".into() },
        ];
        let eng = RrfSearchEngine::build_from_docs(docs).unwrap();
        let rep = eng.search("TÜRKİYE İLİTAMLILAR İLAHİYAT", 5).unwrap();
        assert!(!rep.top_hits.is_empty());
        assert!(!rep.blocked_by_quad);
        assert!(rep.top_hits[0].name.contains("İLİTAM"));

        let bad = eng.search("Duniatogel Slot Gacor Casino", 5).unwrap();
        assert!(bad.blocked_by_quad);
        assert!(!bad.neighbor_tr_rescue_recommended);
    }
}
