import fsp from 'node:fs/promises';
import { atomicWriteFile } from './fs-atomic.mjs';

export const DEFAULT_LOCK_TTL_SEC = 120;

// Dosya tabanli masaustu kilidi (B5): tek sahip, TTL + heartbeat (acquire ayni sahiple yeniler).
// Surec ici sirali mutex kuyrugu (_chain) ile eszamanli acquire/release TOCTOU yarisi engellenir.
export class DesktopLock {
  constructor(file, { logger, now = () => Date.now(), defaultTtlSec = DEFAULT_LOCK_TTL_SEC } = {}) {
    if (!file) throw new Error('DesktopLock icin dosya yolu zorunlu');
    this.file = file;
    this.logger = logger;
    this.now = now;
    this.defaultTtlSec = Math.max(1, Number(defaultTtlSec) || DEFAULT_LOCK_TTL_SEC);
    this._chain = Promise.resolve();
  }

  _enqueue(fn) {
    const next = this._chain.then(fn, fn);
    this._chain = next.catch(() => {});
    return next;
  }

  async _read() {
    try {
      const raw = await fsp.readFile(this.file, 'utf8');
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object' || !parsed.owner) return null;
      return parsed;
    } catch {
      return null;
    }
  }

  _isLive(rec) {
    return !!rec && Number.isFinite(rec.expiresAt) && rec.expiresAt > this.now();
  }

  _view(rec) {
    if (!rec || !this._isLive(rec)) {
      return { locked: false, owner: null, acquiredAt: null, heartbeatAt: null, expiresAt: null, ttlSec: null, remainingSec: 0 };
    }
    return {
      locked: true,
      owner: rec.owner,
      acquiredAt: rec.acquiredAt || null,
      heartbeatAt: rec.heartbeatAt || null,
      expiresAt: new Date(rec.expiresAt).toISOString(),
      ttlSec: rec.ttlSec ?? this.defaultTtlSec,
      remainingSec: Math.max(0, Math.ceil((rec.expiresAt - this.now()) / 1000))
    };
  }

  async status() {
    return this._view(await this._read());
  }

  // Kilit bos/suresi dolmus ise veya ayni sahip ise al/yenile (heartbeat).
  acquire(owner, ttlSec) {
    if (!owner || typeof owner !== 'string' || !owner.trim()) {
      return Promise.reject(new Error('owner zorunlu'));
    }
    return this._enqueue(async () => {
      const ttl = Math.max(1, Number(ttlSec) || this.defaultTtlSec);
      const current = await this._read();
      if (this._isLive(current) && current.owner !== owner) {
        return { acquired: false, ...this._view(current) };
      }
      const nowTs = this.now();
      const rec = {
        owner,
        acquiredAt: this._isLive(current) && current.owner === owner && current.acquiredAt ? current.acquiredAt : new Date(nowTs).toISOString(),
        heartbeatAt: new Date(nowTs).toISOString(),
        expiresAt: nowTs + ttl * 1000,
        ttlSec: ttl
      };
      await atomicWriteFile(this.file, JSON.stringify(rec, null, 2), { encoding: 'utf8' });
      return {
        acquired: true, locked: true, owner,
        acquiredAt: rec.acquiredAt, heartbeatAt: rec.heartbeatAt,
        expiresAt: new Date(rec.expiresAt).toISOString(), ttlSec: ttl, remainingSec: ttl
      };
    });
  }

  // Heartbeat: ayni sahibin suresini uzat.
  heartbeat(owner, ttlSec) {
    return this.acquire(owner, ttlSec);
  }

  release(owner) {
    if (!owner || typeof owner !== 'string' || !owner.trim()) {
      return Promise.reject(new Error('owner zorunlu'));
    }
    return this._enqueue(async () => {
      const current = await this._read();
      if (!current || !this._isLive(current)) {
        return { released: false, locked: false, owner: null };
      }
      if (current.owner !== owner) {
        return { released: false, ...this._view(current) };
      }
      await fsp.rm(this.file, { force: true });
      return { released: true, locked: false, owner: null };
    });
  }
}
