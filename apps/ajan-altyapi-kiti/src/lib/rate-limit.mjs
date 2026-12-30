export class TokenBucketLimiter {
  constructor({ capacity = 120, refillPerSec = 2, now = () => Date.now(), maxKeys = 1000 } = {}) {
    this.capacity = capacity;
    this.refillPerSec = refillPerSec;
    this.now = now;
    this.maxKeys = maxKeys;
    this.buckets = new Map();
  }

  consume(key = 'local', cost = 1) {
    const t = this.now();
    let b = this.buckets.get(key);
    if (!b) {
      if (this.buckets.size >= this.maxKeys) {
        const first = this.buckets.keys().next().value;
        this.buckets.delete(first);
      }
      b = { tokens: this.capacity, last: t };
    }
    const elapsedSec = Math.max(0, (t - b.last) / 1000);
    b.tokens = Math.min(this.capacity, b.tokens + elapsedSec * this.refillPerSec);
    b.last = t;
    if (b.tokens >= cost) {
      b.tokens -= cost;
      this.buckets.set(key, b);
      return { allowed: true, remaining: Math.floor(b.tokens) };
    }
    this.buckets.set(key, b);
    return { allowed: false, remaining: 0, retryAfterSec: Math.max(1, Math.ceil((cost - b.tokens) / this.refillPerSec)) };
  }

  reset() { this.buckets.clear(); }
}
