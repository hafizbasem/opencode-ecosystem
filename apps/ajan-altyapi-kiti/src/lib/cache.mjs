// TTL + LRU + singleflight (eszamanli miss birlestirme) bellek onbellegi.
// Ince istemcide eszamanli /v1/status firtinalarinin ayni anda coklu alt surec (tasklist/sc.exe)
// acmasini onler ve search:* onekiyle hedefli gecersiz kilma (deleteByPrefix) sunar.
export class TtlCache {
  constructor({ ttlMs = 5000, maxEntries = 200, now = () => Date.now() } = {}) {
    this.ttlMs = ttlMs;
    this.maxEntries = Math.max(1, Number(maxEntries) || 200);
    this.now = now;
    this.map = new Map();
    this._inflight = new Map();
    this.hits = 0;
    this.misses = 0;
    this.coalesced = 0;
  }

  _evictExpired() {
    const t = this.now();
    for (const [k, e] of this.map.entries()) {
      if (e.expires <= t) this.map.delete(k);
    }
  }

  get(key) {
    const e = this.map.get(key);
    if (!e) { this.misses++; return undefined; }
    if (e.expires <= this.now()) { this.map.delete(key); this.misses++; return undefined; }
    // LRU dokunusu: taze kullanilani sona tasi.
    this.map.delete(key);
    this.map.set(key, e);
    this.hits++;
    return e.value;
  }

  set(key, value, ttlMs = this.ttlMs) {
    if (this.map.has(key)) {
      this.map.delete(key);
    } else if (this.map.size >= this.maxEntries) {
      this._evictExpired();
      while (this.map.size >= this.maxEntries) {
        const oldest = this.map.keys().next().value;
        if (oldest === undefined) break;
        this.map.delete(oldest);
      }
    }
    this.map.set(key, { value, expires: this.now() + ttlMs });
    return value;
  }

  async wrap(key, loader, ttlMs = this.ttlMs) {
    const hit = this.get(key);
    if (hit !== undefined) return hit;
    const pending = this._inflight.get(key);
    if (pending) {
      this.coalesced++;
      return pending;
    }
    const p = (async () => {
      const value = await loader();
      this.set(key, value, ttlMs);
      return value;
    })();
    this._inflight.set(key, p);
    try {
      return await p;
    } finally {
      if (this._inflight.get(key) === p) this._inflight.delete(key);
    }
  }

  delete(key) { this.map.delete(key); }

  deleteByPrefix(prefix) {
    const p = String(prefix || '');
    let removed = 0;
    for (const k of [...this.map.keys()]) {
      if (String(k).startsWith(p)) {
        this.map.delete(k);
        removed++;
      }
    }
    return removed;
  }

  clear() { this.map.clear(); }

  stats() {
    return { size: this.map.size, hits: this.hits, misses: this.misses, coalesced: this.coalesced, ttlMs: this.ttlMs };
  }
}
