// P3: append-only JSONL hash-chain audit trail (uygulama logundan ayri, kurcalama tespitli).
// Her kayit: {ts, seq, prevHash, hash, event, actor, detail}
// hash = sha256(prevHash + JSON.stringify({ts, seq, prevHash, event, actor, detail}))
// Genesis kaydin prevHash'i 64 sifirdir. Yazma sirali kuyrukla yapilir; appendSafe best-effort'tir.
// E6: detail alani hashlenmeden once sir maskelemeden (redactValue) gecer.
import crypto from 'node:crypto';
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { redactValue } from './redact.mjs';

export const AUDIT_GENESIS_HASH = '0'.repeat(64);

// govde: {ts, seq, prevHash, event, actor, detail} (anahtar sirasi hash'in parcasidir)
export function computeAuditHash(body) {
  const prevHash = body && body.prevHash ? String(body.prevHash) : AUDIT_GENESIS_HASH;
  return crypto.createHash('sha256').update(prevHash + JSON.stringify(body), 'utf8').digest('hex');
}

function auditBody(rec) {
  return {
    ts: rec.ts ?? null,
    seq: rec.seq ?? null,
    prevHash: rec.prevHash ?? null,
    event: rec.event ?? null,
    actor: rec.actor ?? null,
    detail: rec.detail ?? null
  };
}

function broken(count, index, seq, reason, extra = {}) {
  return {
    ok: false,
    valid: false,
    count,
    brokenAt: { index, seq: seq ?? null, reason, ...extra },
    reason
  };
}

function parseJsonlStrict(text) {
  const records = [];
  const lines = String(text || '').split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) continue;
    try {
      records.push(JSON.parse(line));
    } catch {
      return { ok: false, records, error: broken(records.length, records.length, null, 'invalid_json', { line: i + 1 }) };
    }
  }
  return { ok: true, records };
}

function verifyRecords(records) {
  let prev = null;
  for (let i = 0; i < records.length; i++) {
    const rec = records[i];
    if (!rec || typeof rec !== 'object' || Array.isArray(rec)) return broken(records.length, i, null, 'invalid_record');
    if (!Number.isInteger(rec.seq) || rec.seq < 1) return broken(records.length, i, rec.seq ?? null, 'invalid_seq');
    if (typeof rec.prevHash !== 'string' || typeof rec.hash !== 'string') return broken(records.length, i, rec.seq, 'invalid_hash');
    if (i === 0) {
      if (rec.seq === 1 && rec.prevHash !== AUDIT_GENESIS_HASH) {
        return broken(records.length, i, rec.seq, 'genesis_prevhash_mismatch');
      }
    } else {
      if (rec.seq !== prev.seq + 1) return broken(records.length, i, rec.seq, 'seq_gap', { expectedSeq: prev.seq + 1 });
      if (rec.prevHash !== prev.hash) return broken(records.length, i, rec.seq, 'prevhash_mismatch');
    }
    const recomputed = computeAuditHash(auditBody(rec));
    if (recomputed !== rec.hash) {
      return broken(records.length, i, rec.seq, 'hash_mismatch', { expectedHash: recomputed, actualHash: rec.hash });
    }
    prev = rec;
  }
  return {
    ok: true,
    valid: true,
    count: records.length,
    brokenAt: null,
    seq: prev ? prev.seq : 0,
    lastHash: prev ? prev.hash : AUDIT_GENESIS_HASH
  };
}

// Kayit dizisini (veya dosya yolunu / AuditStore'u) dogrular (senkron API, geriye tam uyumlu).
// Dizi bos ise zincir gecerlidir. Dilim (seq>1 ile baslayan) dizi verilirse ilk kaydin
// prevHash'i capa sayilir; kendi hash'i ve sonrasindaki seq/prevHash baglari dogrulanir.
export function verifyChain(input) {
  let records = input;
  if (typeof input === 'string' || (input && typeof input === 'object' && typeof input.file === 'string' && typeof input.append === 'function')) {
    const file = typeof input === 'string' ? input : input.file;
    let text = '';
    try {
      text = fs.readFileSync(file, 'utf8');
    } catch (err) {
      if (err && err.code === 'ENOENT') return { ok: true, valid: true, count: 0, brokenAt: null, seq: 0, lastHash: AUDIT_GENESIS_HASH };
      return broken(0, 0, null, 'read_error', { error: err && err.message ? err.message : String(err) });
    }
    const parsed = parseJsonlStrict(text);
    if (!parsed.ok) return parsed.error;
    records = parsed.records;
  } else if (input && typeof input === 'object' && !Array.isArray(input) && Array.isArray(input.records)) {
    records = input.records;
  }
  if (records == null) records = [];
  if (!Array.isArray(records)) return broken(0, 0, null, 'invalid_input');
  return verifyRecords(records);
}

export const verifyAuditChain = verifyChain;

export class AuditStore {
  constructor({ file, logger = null, now = () => new Date() } = {}) {
    if (!file || typeof file !== 'string') throw new Error('audit file zorunlu');
    this.file = file;
    this.logger = logger;
    this.now = now;
    this._queue = Promise.resolve();
    this._initialized = false;
    this._initPromise = null;
    this.seq = 0;
    this.prevHash = AUDIT_GENESIS_HASH;
    this.lastHash = AUDIT_GENESIS_HASH;
  }

  _ts() {
    const t = this.now();
    if (t instanceof Date) return t.toISOString();
    if (typeof t === 'number') return new Date(t).toISOString();
    return String(t);
  }

  // Mevcut dosyadan son kaydi bulup seq/prevHash'i devam ettirir.
  async init() {
    await this._ensureInit();
    return this;
  }

  async _ensureInit() {
    if (this._initialized) return;
    if (!this._initPromise) {
      this._initPromise = (async () => {
        await fsp.mkdir(path.dirname(this.file), { recursive: true });
        let text = '';
        try {
          text = await fsp.readFile(this.file, 'utf8');
        } catch (err) {
          if (!(err && err.code === 'ENOENT')) throw err;
        }
        let last = null;
        for (const line of text.split(/\r?\n/)) {
          const s = line.trim();
          if (!s) continue;
          try {
            const rec = JSON.parse(s);
            if (rec && Number.isInteger(rec.seq) && typeof rec.hash === 'string') last = rec;
          } catch { /* bozuk satir: verifyChain isaretler; devam icin son saglam kayda bakilir */ }
        }
        if (last) {
          this.seq = last.seq;
          this.prevHash = last.hash;
          this.lastHash = last.hash;
        }
        this._initialized = true;
      })().catch((err) => { this._initPromise = null; throw err; });
    }
    return this._initPromise;
  }

  // append(event, actor, detail) veya append(event, {actor, detail})
  append(event, actorOrOpts, detailArg) {
    let actor = 'system';
    let detail = null;
    if (actorOrOpts && typeof actorOrOpts === 'object' && !Array.isArray(actorOrOpts)) {
      actor = actorOrOpts.actor || actorOrOpts.by || 'system';
      detail = actorOrOpts.detail !== undefined ? actorOrOpts.detail : null;
    } else {
      if (typeof actorOrOpts === 'string' && actorOrOpts) actor = actorOrOpts;
      detail = detailArg !== undefined ? detailArg : null;
    }
    const run = this._queue.then(() => this._appendNow(String(event), String(actor || 'system'), detail));
    this._queue = run.catch(() => {});
    return run;
  }

  // Uyumluluk takma adlari
  record(event, actorOrOpts, detail) { return this.append(event, actorOrOpts, detail); }
  write(event, actorOrOpts, detail) { return this.append(event, actorOrOpts, detail); }

  async _appendNow(event, actor, detail) {
    await this._ensureInit();
    const seq = this.seq + 1;
    const ts = this._ts();
    const prevHash = this.prevHash;
    const safeDetail = detail === undefined ? null : redactValue(detail);
    const body = { ts, seq, prevHash, event, actor, detail: safeDetail };
    const hash = computeAuditHash(body);
    const rec = { ts, seq, prevHash, hash, event, actor, detail: body.detail };
    await fsp.appendFile(this.file, JSON.stringify(rec) + '\n', 'utf8');
    this.seq = seq;
    this.prevHash = hash;
    this.lastHash = hash;
    return rec;
  }

  // Best-effort: hata akisini bozmaz, basarisizda null doner.
  async appendSafe(event, actorOrOpts, detail) {
    try {
      return await this.append(event, actorOrOpts, detail);
    } catch (err) {
      try { this.logger?.warn?.('audit yazilamadi', { event: String(event), error: err && err.message ? err.message : String(err) }); } catch { /* yok */ }
      return null;
    }
  }

  async flush() { await this._queue; }

  // Tek gecisli asenkron okuma + zincir dogrulama (olay dongusunu bloke etmez, dosyayi iki kez okumaz).
  async readAndVerify() {
    let text = '';
    try {
      text = await fsp.readFile(this.file, 'utf8');
    } catch (err) {
      if (err && err.code === 'ENOENT') {
        return {
          records: [],
          chain: { ok: true, valid: true, count: 0, brokenAt: null, seq: 0, lastHash: AUDIT_GENESIS_HASH }
        };
      }
      return {
        records: [],
        chain: broken(0, 0, null, 'read_error', { error: err && err.message ? err.message : String(err) })
      };
    }
    const parsed = parseJsonlStrict(text);
    if (!parsed.ok) {
      // Tail gorunumu icin gecerli satirlari da dondur, zinciri bozuk isaretle.
      const validRows = [];
      for (const line of text.split(/\r?\n/)) {
        const s = line.trim();
        if (!s) continue;
        try { validRows.push(JSON.parse(s)); } catch { /* bozuk satir */ }
      }
      return { records: validRows, chain: parsed.error };
    }
    return { records: parsed.records, chain: verifyRecords(parsed.records) };
  }

  async readAll() {
    let text = '';
    try {
      text = await fsp.readFile(this.file, 'utf8');
    } catch (err) {
      if (err && err.code === 'ENOENT') return [];
      throw err;
    }
    const out = [];
    for (const line of text.split(/\r?\n/)) {
      const s = line.trim();
      if (!s) continue;
      try { out.push(JSON.parse(s)); } catch { /* bozuk satir tail'de atlanir; verify() isaretler */ }
    }
    return out;
  }

  async tail(n = 50) {
    const count = Number.isFinite(Number(n)) ? Math.max(0, Math.trunc(Number(n))) : 50;
    if (count === 0) return [];
    const all = await this.readAll();
    return all.slice(-count);
  }

  async verify() {
    const { chain } = await this.readAndVerify();
    return chain;
  }
}

export function createAuditStore(opts) {
  return new AuditStore(opts);
}
