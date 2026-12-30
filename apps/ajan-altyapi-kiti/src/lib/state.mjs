import fsp from 'node:fs/promises';
import path from 'node:path';
import { atomicWriteFile } from './fs-atomic.mjs';

// B2 + v3.1: StateStore - varsayilan SQLite (node:sqlite DatabaseSync + WAL + busy_timeout=5000).
// - Varsayilan 'auto' (veya AJAN_STATE_BACKEND=sqlite): node:sqlite mevcutsa state.db'de WAL
//   kipinde ACID saklar; mevcut state.json varsa ilk acilista otomatik tasir.
// - AJAN_STATE_BACKEND=json (veya { backend: 'json' }) veya node:sqlite olmayan ortamda
//   Windows-uyumlu benzersiz tmp + retry'li rename (atomicWriteFile) ile JSON'a duser.

const IDEMPOTENCY_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const MAX_JOBS = 500;
const MAX_DELIVERIES = 200;
const KV_KEY = 'state';

function defaultData() {
  return { version: 1, jobs: {}, jobOrder: [], idempotency: {}, schedules: {}, counters: {}, deliveries: [] };
}

function normalize(data) {
  const d = { ...defaultData(), ...(data && typeof data === 'object' ? data : {}) };
  if (!Array.isArray(d.deliveries)) d.deliveries = [];
  if (!d.jobs || typeof d.jobs !== 'object' || Array.isArray(d.jobs)) d.jobs = {};
  if (!Array.isArray(d.jobOrder)) d.jobOrder = [];
  if (!d.idempotency || typeof d.idempotency !== 'object' || Array.isArray(d.idempotency)) d.idempotency = {};
  if (!d.counters || typeof d.counters !== 'object' || Array.isArray(d.counters)) d.counters = {};
  if (!d.schedules || typeof d.schedules !== 'object' || Array.isArray(d.schedules)) d.schedules = {};
  return d;
}

function deriveDbFile(file, opts = {}) {
  if (opts.dbFile) return opts.dbFile;
  if (/\.db$/i.test(file)) return file;
  if (/\.json$/i.test(file)) return file.slice(0, -5) + '.db';
  return path.join(path.dirname(file), 'state.db');
}

export class StateStore {
  constructor(file, { logger, backend, dbFile } = {}) {
    this.file = file;
    this.logger = logger;
    this.data = defaultData();
    this._chain = Promise.resolve();
    const wanted = String(backend || process.env.AJAN_STATE_BACKEND || 'auto').toLowerCase();
    this._wantsSqlite = wanted === 'sqlite' || wanted === 'auto';
    this.backend = this._wantsSqlite ? 'sqlite' : 'json'; // _ensureSqlite basarisiz olursa 'json'a duser
    this.dbFile = deriveDbFile(file, { dbFile });
    this._db = null;
    this._sqliteImportPromise = null;
    this._sqliteFailed = false;
  }

  // node:sqlite'i tembel (lazy) yukle: modulu desteklemeyen Node surumunde
  // tum dosyanin import'u cokmesin, JSON'a dusulsun.
  async _ensureSqlite() {
    if (this._db) return this._db;
    if (this._sqliteFailed) return null;
    if (!this._sqliteImportPromise) {
      this._sqliteImportPromise = import('node:sqlite').catch((err) => { throw err; });
    }
    try {
      const mod = await this._sqliteImportPromise;
      const DatabaseSync = mod && mod.DatabaseSync;
      if (typeof DatabaseSync !== 'function') throw new Error('node:sqlite DatabaseSync bulunamadi');
      await fsp.mkdir(path.dirname(this.dbFile), { recursive: true });
      const db = new DatabaseSync(this.dbFile);
      db.exec('PRAGMA journal_mode=WAL;');
      db.exec('PRAGMA synchronous=NORMAL;');
      db.exec('PRAGMA busy_timeout=5000;');
      db.exec('PRAGMA temp_store=MEMORY;');
      db.exec('CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL);');
      this._db = db;
      this.backend = 'sqlite';
      return db;
    } catch (err) {
      this._sqliteFailed = true;
      this.backend = 'json';
      this.logger?.warn?.('node:sqlite kullanilamiyor, JSON backendine dusuluyor', { error: err && err.message ? err.message : String(err), dbFile: this.dbFile });
      return null;
    }
  }

  async _loadFromJsonFile() {
    const raw = (await fsp.readFile(this.file, 'utf8')).replace(/^\uFEFF/, '');
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error('state JSON nesne degil');
    }
    return parsed;
  }

  // Bozuk JSON dosyasini uzerine yazip yok etmek yerine adli inceleme icin karantinaya al.
  async _quarantineCorruptJson() {
    try {
      await fsp.access(this.file);
      const stamp = new Date().toISOString().replace(/[:.]/g, '-');
      const quarantine = `${this.file}.corrupt-${stamp}`;
      await fsp.rename(this.file, quarantine);
      this.logger?.warn?.('bozuk state dosyasi karantinaya alindi', { quarantine });
      return quarantine;
    } catch {
      return null;
    }
  }

  async load() {
    if (this._wantsSqlite) {
      const db = await this._ensureSqlite();
      if (db) {
        try {
          const row = db.prepare('SELECT v FROM kv WHERE k = ?').get(KV_KEY);
          if (row && typeof row.v === 'string' && row.v) {
            this.data = normalize(JSON.parse(row.v));
            return this.data;
          }
          // DB bos: once JSON dosyasi varsa onu tasi (kesintisiz gecis), yoksa sifirdan basla.
          try {
            this.data = normalize(await this._loadFromJsonFile());
            await this.save();
            return this.data;
          } catch (err) {
            if (err.code !== 'ENOENT') {
              this.logger?.warn?.('state okunamadi, sifirlandi', { error: err.message });
              await this._quarantineCorruptJson();
            }
            this.data = defaultData();
            await this.save();
            return this.data;
          }
        } catch (err) {
          this.logger?.warn?.('sqlite state okunamadi, JSON backendine dusuluyor', { error: err && err.message ? err.message : String(err) });
          this._sqliteFailed = true;
          this.backend = 'json';
          try { this._db?.close?.(); } catch { /* yok */ }
          this._db = null;
          // JSON yoluna dus
        }
      }
    }
    try {
      this.data = normalize(await this._loadFromJsonFile());
    } catch (err) {
      if (err.code !== 'ENOENT') {
        this.logger?.warn?.('state okunamadi, sifirlandi', { error: err.message });
        await this._quarantineCorruptJson();
      }
      this.data = defaultData();
      await this.save();
    }
    return this.data;
  }

  async save() {
    if (this._wantsSqlite && !this._sqliteFailed) {
      const db = await this._ensureSqlite();
      if (db) {
        db.prepare('INSERT INTO kv (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v')
          .run(KV_KEY, JSON.stringify(this.data));
        return;
      }
      // _ensureSqlite basarisizsa backend artik 'json'; asagidaki yola dus
    }
    await atomicWriteFile(this.file, JSON.stringify(this.data, null, 2), { encoding: 'utf8' });
  }

  // Retention: deliveries cap 200; jobs cap 500 (aktif queued/running isler korunur;
  // jobOrder disinda kalan yetim isler de budanir); idempotency: silinmis + 7 gunden eski.
  _prune() {
    const d = this.data;
    if (Array.isArray(d.deliveries) && d.deliveries.length > MAX_DELIVERIES) {
      d.deliveries = d.deliveries.slice(-MAX_DELIVERIES);
    }
    if (Array.isArray(d.jobOrder)) {
      if (d.jobOrder.length > MAX_JOBS) {
        const overflow = d.jobOrder.length - MAX_JOBS;
        const keep = [];
        let droppedCount = 0;
        for (const id of d.jobOrder) {
          const j = d.jobs[id];
          const isActive = j && (j.status === 'queued' || j.status === 'running');
          if (droppedCount < overflow && !isActive) {
            delete d.jobs[id];
            droppedCount++;
          } else {
            keep.push(id);
          }
        }
        d.jobOrder = keep;
      }
      // Onceki surumde jobOrder kesilip d.jobs'ta yetim kalan tamamlanmis kayitlari da temizle.
      if (d.jobOrder.length > 0 && Object.keys(d.jobs).length > MAX_JOBS) {
        const inOrder = new Set(d.jobOrder);
        for (const [id, j] of Object.entries(d.jobs)) {
          if (!inOrder.has(id) && !(j && (j.status === 'queued' || j.status === 'running'))) {
            delete d.jobs[id];
          }
        }
      }
    }
    if (d.idempotency && typeof d.idempotency === 'object') {
      const cutoff = Date.now() - IDEMPOTENCY_TTL_MS;
      for (const [key, jobId] of Object.entries(d.idempotency)) {
        const job = d.jobs && d.jobs[jobId];
        if (!job) { delete d.idempotency[key]; continue; }
        const created = job.createdAt ? Date.parse(job.createdAt) : NaN;
        if (Number.isFinite(created) && created < cutoff) delete d.idempotency[key];
      }
    }
  }

  // Tum yazmalar sirayla: onceki bitmeden yenisi baslamaz (atomic + tutarli).
  mutate(fn) {
    const run = async () => {
      const result = await fn(this.data);
      this._prune();
      await this.save();
      return result;
    };
    const next = this._chain.then(run, run);
    this._chain = next.catch(() => {});
    return next;
  }

  async flush() {
    await this._chain;
  }

  snapshot() { return structuredClone(this.data); }

  close() {
    try { this._db?.close?.(); } catch { /* yok */ }
    this._db = null;
  }
}
