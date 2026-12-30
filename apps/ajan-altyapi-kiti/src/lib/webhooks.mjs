import crypto from 'node:crypto';
import { KIT_VERSION } from './version.mjs';
import { redactString, redactUrl } from './redact.mjs';

const MAX_HISTORY = 200;

export class WebhookDispatcher {
  constructor({ targets = [], logger, fetchImpl = globalThis.fetch, retries = 2, retryDelayMs = 300, timeoutMs = 8000, sleep = (ms) => new Promise((r) => setTimeout(r, ms)), state = null, secret = null } = {}) {
    this.targets = targets.filter((t) => t && t.url);
    this.logger = logger;
    this.fetchImpl = fetchImpl;
    this.retries = retries;
    this.retryDelayMs = retryDelayMs;
    this.timeoutMs = timeoutMs;
    this.sleep = sleep;
    this.state = state;
    this.secret = secret || null;
    // Kalici gecmis: varsa state.deliveries'ten basla (restart'ta korunur).
    const persisted = state && Array.isArray(state.data && state.data.deliveries) ? state.data.deliveries : [];
    this.history = persisted.slice(-MAX_HISTORY);
  }

  targetsFor(event) {
    return this.targets.filter((t) => !t.events || t.events.includes(event) || t.events.includes('*'));
  }

  _secretFor(target) {
    return (target && target.secret) || this.secret || process.env.AJAN_WEBHOOK_SECRET || null;
  }

  async _persist() {
    if (!this.state || typeof this.state.mutate !== 'function') return;
    const snapshot = this.history.slice(-MAX_HISTORY);
    try {
      await this.state.mutate((d) => { d.deliveries = snapshot.slice(-MAX_HISTORY); });
    } catch (err) {
      this.logger?.warn?.('webhook gecmisi kalici yazilamadi', { error: err && err.message ? err.message : String(err) });
    }
  }

  async deliver(event, payload = {}) {
    const list = this.targetsFor(event);
    const results = [];
    for (const t of list) {
      const safeUrl = redactUrl(t.url);
      const bodyStr = JSON.stringify({ event, sentAt: new Date().toISOString(), ...payload });
      const secret = this._secretFor(t);
      const signature = secret ? 'sha256=' + crypto.createHmac('sha256', String(secret)).update(bodyStr, 'utf8').digest('hex') : null;
      let ok = false;
      let lastErr = null;
      let status = null;
      for (let attempt = 0; attempt <= this.retries; attempt++) {
        try {
          const ctrl = new AbortController();
          const timer = setTimeout(() => ctrl.abort(), this.timeoutMs);
          if (typeof timer.unref === 'function') timer.unref();
          try {
            const headers = { 'content-type': 'application/json', 'user-agent': `ajan-agentd/${KIT_VERSION}`, ...(t.headers || {}) };
            if (signature) headers['x-ajan-signature'] = signature;
            const res = await this.fetchImpl(t.url, {
              method: 'POST',
              headers,
              body: bodyStr,
              signal: ctrl.signal
            });
            status = res.status;
            if (res.ok) { ok = true; }
            else { lastErr = 'HTTP ' + res.status; }
          } finally {
            clearTimeout(timer);
          }
        } catch (err) {
          lastErr = redactString(err && err.message ? err.message : String(err));
        }
        if (ok) break;
        if (attempt < this.retries) {
          const backoff = this.retryDelayMs * (2 ** attempt) + Math.floor(Math.random() * this.retryDelayMs);
          await this.sleep(backoff);
        }
      }
      const entry = { at: new Date().toISOString(), event, url: safeUrl, ok, status, error: ok ? null : lastErr };
      results.push({ url: safeUrl, ok, status, error: ok ? null : lastErr });
      if (ok) {
        this.logger?.info?.('webhook teslimi', { url: safeUrl, event, ok, status });
      } else {
        this.logger?.warn?.('webhook teslimi basarisiz', { url: safeUrl, event, ok, status, error: lastErr });
      }
      this.history.push(entry);
      if (this.history.length > MAX_HISTORY) this.history = this.history.slice(-MAX_HISTORY);
      await this._persist();
    }
    return results;
  }
}
