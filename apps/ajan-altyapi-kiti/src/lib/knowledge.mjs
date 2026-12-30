// Embeddings yerine hafif, cevrimdisi, sifir maliyetli gercek BM25 + ters indeks (inverted index).
// Ince istemci ilkesi: yerel model/vektor DB yok; artimli addDoc/removeDoc ile her artefakt
// kaydinda tum diski bastan okuma maliyeti ortadan kaldirilir.

const BM25_K1 = 1.2;
const BM25_B = 0.75;

export function normalizeTr(s) {
  return String(s || '')
    .replace(/İ/g, 'i').replace(/I/g, 'i').replace(/ı/g, 'i')
    .replace(/Ş/g, 's').replace(/ş/g, 's')
    .replace(/Ğ/g, 'g').replace(/ğ/g, 'g')
    .replace(/Ü/g, 'u').replace(/ü/g, 'u')
    .replace(/Ö/g, 'o').replace(/ö/g, 'o')
    .replace(/Ç/g, 'c').replace(/ç/g, 'c')
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '');
}

export function tokenize(s) {
  return normalizeTr(s).split(/[^a-z0-9]+/).filter((t) => t.length >= 2);
}

function stripFrontmatter(content) {
  const s = String(content || '');
  const m = s.match(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/);
  return m ? s.slice(m[0].length) : s;
}

function buildSnippet(bodyText, queryTerms, maxLen = 180) {
  const clean = String(bodyText || '').replace(/\s+/g, ' ').trim();
  if (!clean) return '';
  if (clean.length <= maxLen) return clean;
  const norm = normalizeTr(clean);
  let bestIdx = -1;
  for (const term of queryTerms) {
    const idx = norm.indexOf(term);
    if (idx >= 0 && (bestIdx < 0 || idx < bestIdx)) bestIdx = idx;
  }
  if (bestIdx < 0) return clean.slice(0, maxLen).trimEnd() + '...';
  const start = Math.max(0, bestIdx - 40);
  const end = Math.min(clean.length, start + maxLen);
  const prefix = start > 0 ? '...' : '';
  const suffix = end < clean.length ? '...' : '';
  return prefix + clean.slice(start, end).trim() + suffix;
}

function makeDocEntry(meta, content) {
  const bodyRaw = stripFrontmatter(content);
  const titleToks = tokenize(meta.title || '');
  const tagToks = tokenize(Array.isArray(meta.tags) ? meta.tags.join(' ') : '');
  const bodyToks = tokenize(bodyRaw);
  const tf = new Map();
  // Alan agirliklandirma: baslik 3x, etiketler 2x, govde 1x (BM25F yaklasimi).
  for (const t of titleToks) tf.set(t, (tf.get(t) || 0) + 3);
  for (const t of tagToks) tf.set(t, (tf.get(t) || 0) + 2);
  for (const t of bodyToks) tf.set(t, (tf.get(t) || 0) + 1);
  const len = titleToks.length * 3 + tagToks.length * 2 + bodyToks.length;
  // Bellek tavanini ince istemcide dusuk tutmak icin snippet onizlemesini 1600 karakterle sinirla.
  const preview = bodyRaw.replace(/\s+/g, ' ').trim().slice(0, 1600);
  return {
    id: meta.id,
    title: meta.title,
    createdAt: meta.createdAt,
    file: meta.file || null,
    tf,
    len: Math.max(1, len),
    preview
  };
}

export class KnowledgeIndex {
  constructor(artifactStore) {
    this.store = artifactStore;
    this.docs = [];
    this.docsById = new Map();
    this.postings = new Map(); // term -> Map<docId, weightedTf>
    this.df = new Map();       // term -> document frequency (geriye uyum)
    this.total = 0;
    this._totalLen = 0;
    this.builtAt = null;
  }

  _syncDocsArray() {
    this.docs = [...this.docsById.values()];
    this.total = this.docsById.size;
  }

  // O(tek belge) artimli ekleme/guncelleme (tum diski yeniden okumaz).
  addDoc(meta, content) {
    if (!meta || !meta.id) return false;
    if (this.docsById.has(meta.id)) this.removeDoc(meta.id);
    const entry = makeDocEntry(meta, content);
    this.docsById.set(entry.id, entry);
    this._totalLen += entry.len;
    for (const [term, freq] of entry.tf.entries()) {
      let bucket = this.postings.get(term);
      if (!bucket) { bucket = new Map(); this.postings.set(term, bucket); }
      bucket.set(entry.id, freq);
      this.df.set(term, bucket.size);
    }
    this._syncDocsArray();
    this.builtAt = new Date().toISOString();
    return true;
  }

  // O(tek belge) artimli silme.
  removeDoc(id) {
    const existing = this.docsById.get(id);
    if (!existing) return false;
    this.docsById.delete(id);
    this._totalLen = Math.max(0, this._totalLen - existing.len);
    for (const term of existing.tf.keys()) {
      const bucket = this.postings.get(term);
      if (!bucket) continue;
      bucket.delete(id);
      if (bucket.size === 0) {
        this.postings.delete(term);
        this.df.delete(term);
      } else {
        this.df.set(term, bucket.size);
      }
    }
    this._syncDocsArray();
    this.builtAt = new Date().toISOString();
    return true;
  }

  // Atomik yeniden insa: taze yapida olusturup sonunda degistirir (eszamanli search yarim indeks gormez).
  async rebuild() {
    const nextDocsById = new Map();
    const nextPostings = new Map();
    const nextDf = new Map();
    let totalLen = 0;
    const metas = this.store.list();
    for (const meta of metas) {
      const full = await this.store.read(meta.id);
      if (!full) continue;
      const entry = makeDocEntry(meta, full.content);
      nextDocsById.set(entry.id, entry);
      totalLen += entry.len;
      for (const [term, freq] of entry.tf.entries()) {
        let bucket = nextPostings.get(term);
        if (!bucket) { bucket = new Map(); nextPostings.set(term, bucket); }
        bucket.set(entry.id, freq);
        nextDf.set(term, bucket.size);
      }
    }
    this.docsById = nextDocsById;
    this.postings = nextPostings;
    this.df = nextDf;
    this._totalLen = totalLen;
    this._syncDocsArray();
    this.builtAt = new Date().toISOString();
    return { docs: this.total, terms: this.df.size, builtAt: this.builtAt };
  }

  search(query, { limit = 5 } = {}) {
    const q = [...new Set(tokenize(query))];
    if (!q.length || !this.total) return [];
    const N = this.total;
    const avgdl = this._totalLen / N || 1;
    const scores = new Map();
    for (const term of q) {
      const bucket = this.postings.get(term);
      if (!bucket || bucket.size === 0) continue;
      const df = bucket.size;
      const idf = Math.log(1 + (N - df + 0.5) / (df + 0.5));
      for (const [docId, f] of bucket.entries()) {
        const d = this.docsById.get(docId);
        if (!d) continue;
        const denom = f + BM25_K1 * (1 - BM25_B + BM25_B * (d.len / avgdl));
        const score = ((f * (BM25_K1 + 1)) / denom) * idf;
        scores.set(docId, (scores.get(docId) || 0) + score);
      }
    }
    return [...scores.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, limit)
      .map(([id, score]) => {
        const d = this.docsById.get(id);
        const meta = this.store.getMeta(id);
        return {
          id,
          title: d.title,
          score: Number(score.toFixed(4)),
          createdAt: d.createdAt,
          file: meta ? meta.file : d.file,
          snippet: buildSnippet(d.preview, q)
        };
      });
  }
}
