import fsp from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { atomicWriteFile } from './fs-atomic.mjs';

export function slugify(s) {
  return String(s || 'artifact').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'artifact';
}

export function shortId() {
  return crypto.randomBytes(4).toString('hex');
}

export function sha256(text) {
  return crypto.createHash('sha256').update(text, 'utf8').digest('hex');
}

function isInsideDir(baseDir, targetPath) {
  const rel = path.relative(path.resolve(baseDir), path.resolve(targetPath));
  return rel !== '' && rel !== '..' && !rel.startsWith('..' + path.sep) && !path.isAbsolute(rel);
}

export class ArtifactStore {
  constructor(dir, { logger } = {}) {
    this.dir = path.resolve(dir);
    this.indexFile = path.join(this.dir, 'index.json');
    this.logger = logger;
    this.items = [];
    this._byId = new Map();
    this._chain = Promise.resolve();
  }

  _rebuildMap() {
    this._byId = new Map();
    for (const item of this.items) {
      if (item && item.id) this._byId.set(item.id, item);
    }
  }

  _enqueue(fn) {
    const next = this._chain.then(fn, fn);
    this._chain = next.catch(() => {});
    return next;
  }

  async init() {
    await fsp.mkdir(this.dir, { recursive: true });
    try {
      const raw = (await fsp.readFile(this.indexFile, 'utf8')).replace(/^\uFEFF/, '');
      const parsed = JSON.parse(raw);
      this.items = Array.isArray(parsed) ? parsed : [];
      this._rebuildMap();
    } catch (err) {
      if (err.code === 'ENOENT') {
        this.items = [];
        this._rebuildMap();
        await this._saveIndex();
      } else {
        // Bozuk index.json sunucuyu cokertmesin; karantinaya alip bos indeksle devam et.
        const stamp = new Date().toISOString().replace(/[:.]/g, '-');
        const quarantine = `${this.indexFile}.corrupt-${stamp}`;
        await fsp.rename(this.indexFile, quarantine).catch(() => {});
        this.logger?.warn?.('bozuk artifact index.json karantinaya alindi', { quarantine, error: err.message });
        this.items = [];
        this._rebuildMap();
        await this._saveIndex();
      }
    }
    return this;
  }

  async _saveIndex() {
    await atomicWriteFile(this.indexFile, JSON.stringify(this.items, null, 2), { encoding: 'utf8' });
  }

  save({ title, content, tags = [], kind = 'note', actor = 'api', source = null }) {
    if (typeof content !== 'string' || !content.trim()) {
      return Promise.reject(new Error('content bos olamaz'));
    }
    return this._enqueue(async () => {
      const now = new Date();
      const id = `${now.toISOString().slice(0, 10).replace(/-/g, '')}-${shortId()}`;
      const sub = path.join(String(now.getUTCFullYear()), String(now.getUTCMonth() + 1).padStart(2, '0'), String(now.getUTCDate()).padStart(2, '0'));
      const rel = path.join(sub, `${slugify(title)}-${id}.md`);
      const abs = path.join(this.dir, rel);
      await fsp.mkdir(path.dirname(abs), { recursive: true });
      const fm = [
        '---',
        `id: ${id}`,
        `title: ${JSON.stringify(String(title || 'Basliksiz'))}`,
        `kind: ${kind}`,
        `createdAt: ${now.toISOString()}`,
        `tags: [${(tags || []).map((t) => JSON.stringify(String(t))).join(', ')}]`,
        `actor: ${actor}`,
        `source: ${source ? JSON.stringify(source) : 'null'}`,
        '---',
        ''
      ].join('\n');
      const body = fm + '\n' + content.replace(/\r\n/g, '\n');
      await atomicWriteFile(abs, body, { encoding: 'utf8' });
      const meta = {
        id,
        title: String(title || 'Basliksiz'),
        kind,
        tags: [...(tags || [])].map(String),
        actor,
        source,
        file: rel.replace(/\\/g, '/'),
        bytes: Buffer.byteLength(body, 'utf8'),
        sha256: sha256(body),
        createdAt: now.toISOString()
      };
      this.items.push(meta);
      this._byId.set(meta.id, meta);
      await this._saveIndex();
      this.logger?.info?.('artifact kaydedildi', { id, title: meta.title });
      return meta;
    });
  }

  list({ tag, kind, limit } = {}) {
    let out = [...this.items].sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')));
    if (tag) out = out.filter((i) => Array.isArray(i.tags) && i.tags.includes(tag));
    if (kind) out = out.filter((i) => i.kind === kind);
    if (limit) out = out.slice(0, Number(limit));
    return out;
  }

  getMeta(id) {
    return this._byId.get(id) || null;
  }

  async read(id) {
    const meta = this.getMeta(id);
    if (!meta || !meta.file) return null;
    const abs = path.resolve(this.dir, meta.file);
    if (!isInsideDir(this.dir, abs)) {
      this.logger?.warn?.('artifact yolu kok disina cikiyor, okuma reddedildi', { id, file: meta.file });
      return null;
    }
    try {
      const body = await fsp.readFile(abs, 'utf8');
      return { ...meta, content: body };
    } catch (err) {
      if (err && err.code === 'ENOENT') return null;
      throw err;
    }
  }

  remove(id) {
    return this._enqueue(async () => {
      const meta = this.getMeta(id);
      if (!meta) return false;
      if (meta.file) {
        const abs = path.resolve(this.dir, meta.file);
        if (isInsideDir(this.dir, abs)) {
          await fsp.rm(abs, { force: true });
        }
      }
      this.items = this.items.filter((i) => i.id !== id);
      this._byId.delete(id);
      await this._saveIndex();
      return true;
    });
  }
}
