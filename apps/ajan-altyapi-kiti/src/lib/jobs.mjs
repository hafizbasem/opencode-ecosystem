import crypto from 'node:crypto';
import { redactString } from './redact.mjs';

export const newJobId = () => 'job_' + Date.now().toString(36) + '_' + crypto.randomBytes(3).toString('hex');

export const PROVIDER_ERROR_CODES = new Set(['provider_unreachable', 'timeout', 'auth']);
const NON_RETRYABLE_ERROR_CODES = new Set(['truncated', 'cancelled']);
const VALID_AGENT_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/i;

export function isValidAgentName(agent) {
  return typeof agent === 'string' && VALID_AGENT_RE.test(agent);
}

// Basit mesaj deseni ile hata siniflandirma (ADR-04 / B1).
// timeout: zaman asimi / ETIMEDOUT; auth: 401 / api key / auth;
// provider_unreachable: ECONNREFUSED / ENOTFOUND / network / fetch vb.; diger: task_error.
export function classifyJobError(err) {
  if (err && typeof err === 'object') {
    const coded = err.errorCode || err.code;
    if (coded === 'desktop_locked') return 'desktop_locked';
    if (coded === 'ABORT_ERR' || err.name === 'AbortError') return 'cancelled';
    if (coded === 'truncated') return 'truncated';
    if (PROVIDER_ERROR_CODES.has(coded)) return coded;
    if (coded === 'task_error') return 'task_error';
  }
  const msg = String(err && err.message ? err.message : err ?? '').toLowerCase();
  if (/zaman asimi|zaman aşımı|timed?\s*out|timeout|etimedout|deadline exceeded/.test(msg)) return 'timeout';
  if (/\b401\b|api[_ -]?key|auth|unauthori[sz]ed|invalid.*key|gecersiz.*anahtar/.test(msg)) return 'auth';
  if (/econnrefused|enotfound|econnreset|eai_again|getaddrinfo|network|fetch failed|failed to fetch|unreachable|erisilemedi|erişilemedi|baglanilamadi|bağlanılamadı|connection refused|socket hang up|dns/.test(msg)) return 'provider_unreachable';
  return 'task_error';
}

function normalizeKind(kind) {
  return kind === 'action' ? 'action' : 'text';
}

export class JobQueue {
  constructor({ state, runner, logger, onEvent = async () => {}, concurrency = 1, retries = 1, now = () => Date.now(), fallbackRunner = null, circuitThreshold = 3, circuitCooldownMs = 60000 }) {
    this.state = state;
    this.runner = runner;
    this.logger = logger;
    this.fallbackRunner = fallbackRunner;
    this.onEvent = onEvent;
    this.concurrency = Math.max(1, Number(concurrency) || 1);
    this.retries = Math.max(0, Number(retries) || 0);
    this.now = now;
    this.circuitThreshold = Math.max(1, Number(circuitThreshold) || 3);
    this.circuitCooldownMs = Math.max(0, Number(circuitCooldownMs) || 0);
    this._consecutiveProviderErrors = 0;
    this._circuitUntil = 0;
    this._lastProviderErrorCode = null;
    this.active = 0;
    this._pumping = false;
    this._idleWaiters = [];
    // V4: running is basina AbortController (jobId -> controller). cancel() bunu abort eder;
    // runner(job, {signal}) / fallbackRunner(job, {signal}) sinyali dinleyip gercekten durur.
    this._controllers = new Map();
    // Yedek kosusu sirasinda isin ara durumu 'failed' yazilir (mevcut davranis korunur);
    // bu kume, fallback sirasindaki cancel'in da flag + abort uygulamasini saglar.
    this._fallbackActive = new Set();
    // Eszamanli _pump / concurrency>1 durumunda ayni queued isin iki kez baslatilmasini onler.
    this._claimed = new Set();
    // SSE push aboneleri (poll olmadan anlik durum iletimi).
    this._subscribers = new Set();
  }

  _nowIso() {
    return new Date(this.now()).toISOString();
  }

  subscribe(fn) {
    if (typeof fn !== 'function') return () => {};
    this._subscribers.add(fn);
    return () => { this._subscribers.delete(fn); };
  }

  _notifyChange(job) {
    if (!job || this._subscribers.size === 0) return;
    const snap = { ...job };
    if (this._fallbackActive.has(job.id)) snap.fallbackActive = true;
    for (const fn of [...this._subscribers]) {
      try { fn(snap); } catch { /* abone hatasi kuyrugu bozmaz */ }
    }
  }

  _isCircuitOpen() {
    return this._circuitUntil > 0 && this.now() < this._circuitUntil;
  }

  circuitStatus() {
    return {
      open: this._isCircuitOpen(),
      consecutiveProviderErrors: this._consecutiveProviderErrors,
      until: this._circuitUntil ? new Date(this._circuitUntil).toISOString() : null,
      lastErrorCode: this._lastProviderErrorCode
    };
  }

  _recordProviderError(errorCode) {
    this._consecutiveProviderErrors += 1;
    this._lastProviderErrorCode = errorCode;
    if (this._consecutiveProviderErrors >= this.circuitThreshold) {
      const wasOpen = this._isCircuitOpen();
      this._circuitUntil = this.now() + this.circuitCooldownMs;
      if (!wasOpen) {
        this.logger?.warn?.('devre kesici acildi: ardisik saglayici hatalari esigi asti, metin isleri yedege yonlendirilecek', {
          consecutive: this._consecutiveProviderErrors,
          cooldownMs: this.circuitCooldownMs,
          errorCode
        });
      }
    }
  }

  _recordPrimarySuccess() {
    this._consecutiveProviderErrors = 0;
    this._circuitUntil = 0;
    this._lastProviderErrorCode = null;
  }

  async _emit(event, payload) {
    try { await this.onEvent(event, payload); }
    catch (err) { this.logger?.warn?.('job event iletilemedi', { event, error: err && err.message ? err.message : String(err) }); }
  }

  // Onceki calismadan 'running' kalmis isleri kuyruga geri al (kesinti guvenligi).
  // Kuyrugu kendisi tetiklemez (test uyumu); baslangicta agentd queue.pump() cagirir.
  async recover() {
    await this.state.mutate(async (d) => {
      const ts = this._nowIso();
      for (const job of Object.values(d.jobs || {})) {
        if (job.status === 'running') {
          if (job.cancelRequested) {
            job.status = 'cancelled';
            job.finishedAt = ts;
          } else {
            job.status = 'queued';
          }
          job.recovered = true;
          job.updatedAt = ts;
        }
      }
    });
  }

  pump() {
    this._pump();
  }

  async enqueue({ prompt, agent = 'operator', title = null, timeoutMs = null, source = 'api', idempotencyKey = null, kind = 'text' }) {
    if (!prompt || typeof prompt !== 'string' || !prompt.trim()) throw new Error('prompt bos olamaz');
    if (kind !== 'text' && kind !== 'action') throw new Error("kind 'text' veya 'action' olmali");
    const safeAgent = String(agent || 'operator').trim();
    if (!isValidAgentName(safeAgent)) throw new Error('agent gecersiz (yalnizca [a-zA-Z0-9_-], tire ile baslayamaz)');
    const result = await this.state.mutate(async (d) => {
      if (idempotencyKey && d.idempotency[idempotencyKey]) {
        const ex = d.jobs[d.idempotency[idempotencyKey]];
        if (ex) return { job: { ...ex }, duplicate: true };
      }
      const nowIso = this._nowIso();
      const job = {
        id: newJobId(), prompt: prompt.trim(), agent: safeAgent, title, timeoutMs, source,
        kind,
        status: 'queued', attempts: 0, maxAttempts: this.retries + 1,
        createdAt: nowIso, updatedAt: nowIso, startedAt: null, finishedAt: null,
        result: null, error: null, errorCode: null, artifactId: null,
        fallback: null, model: null, primaryError: null, cancelRequested: false
      };
      d.jobs[job.id] = job;
      d.jobOrder.push(job.id);
      // Not: budama (500 cap + d.jobs temizligi) StateStore._prune() icinde tek yerden yapilir;
      // burada jobOrder'i onceden kesmek d.jobs'ta yetim kayit birakirdi.
      if (idempotencyKey) d.idempotency[idempotencyKey] = job.id;
      return { job: { ...job }, duplicate: false };
    });
    if (!result.duplicate) {
      this._notifyChange(result.job);
      this._pump();
    }
    return result;
  }

  get(id) {
    const j = this.state.data.jobs[id];
    if (!j) return null;
    const out = { ...j };
    if (this._fallbackActive.has(id)) out.fallbackActive = true;
    return out;
  }

  list({ limit = 30 } = {}) {
    const ids = [...(this.state.data.jobOrder || [])].reverse();
    return ids.slice(0, Number(limit) || 30).map((id) => this.state.data.jobs[id]).filter(Boolean).map((j) => {
      const out = { ...j };
      if (this._fallbackActive.has(j.id)) out.fallbackActive = true;
      return out;
    });
  }

  // queued -> cancelled; running -> cancelRequested isaretle + AbortController'i abort et
  // (V4: sinyal runner/fallbackRunner'a gecer, agentd runCli cocugu kill eder).
  // Donus davranisi korunur: running isin anlik gorunumu status='running', cancelRequested=true;
  // terminal 'cancelled' runner'in sinyal ile durup settle olmasiyla (veya donmesiyle) yazilir.
  async cancel(id) {
    let updated = null;
    let emitCancelled = false;
    let abortController = null;
    await this.state.mutate((d) => {
      const j = d.jobs[id];
      if (!j) return;
      const ts = this._nowIso();
      if (j.status === 'queued') {
        j.status = 'cancelled';
        j.cancelRequested = true;
        j.finishedAt = ts;
        j.updatedAt = ts;
        emitCancelled = true;
      } else if (j.status === 'running' || (j.status === 'failed' && this._fallbackActive.has(id))) {
        // Ikinci hal: birincil hata sonrasi yedek kosarken ara durum 'failed'dir; is
        // henuz terminal degil, cancel ayni sekilde flag + abort uygular.
        j.cancelRequested = true;
        j.updatedAt = ts;
        abortController = this._controllers.get(id) || null;
      }
      updated = { ...j };
    });
    if (abortController) {
      try { abortController.abort(); } catch { /* zaten abort olmus */ }
    }
    if (updated) this._notifyChange(updated);
    if (emitCancelled && updated) await this._emit('job.cancelled', { job: updated });
    return updated;
  }

  // L7/V4: scope='queue' yalniz kuyruktakileri iptal eder; scope='all' calisan + yedekteki isleri de durdurur.
  async cancelActive({ scope = 'all' } = {}) {
    const onlyQueue = scope === 'queue';
    const active = this.list({ limit: 500 }).filter((j) => (
      onlyQueue
        ? j.status === 'queued'
        : (j.status === 'queued' || j.status === 'running' || j.fallbackActive)
    ));
    let cancelled = 0;
    let stopRequested = 0;
    for (const j of active) {
      const before = j.status;
      const updated = await this.cancel(j.id);
      if (!updated) continue;
      if (before === 'queued') cancelled++;
      else stopRequested++;
    }
    return { scope: onlyQueue ? 'queue' : 'all', cancelled, stopRequested };
  }

  _pump() {
    if (this._pumping) return;
    this._pumping = true;
    setImmediate(async () => {
      try {
        while (this.active < this.concurrency) {
          const next = this._nextQueued();
          if (!next) break;
          this._claimed.add(next.id);
          this.active++;
          this._run(next).catch(() => {}).finally(() => {
            this._claimed.delete(next.id);
            this.active--;
            this._pump();
            this._notifyIdle();
          });
        }
      } finally {
        this._pumping = false;
      }
      this._notifyIdle();
    });
  }

  _nextQueued() {
    for (const id of (this.state.data.jobOrder || [])) {
      if (this._claimed.has(id)) continue;
      const j = this.state.data.jobs[id];
      if (j && j.status === 'queued') return j;
    }
    return null;
  }

  // Yedek modeli dene; basariliysa completed, iptal istenmisse cancelled yazar.
  // Donus: { ok, job, cancelled }
  async _runFallback(job, current, errorCode, primaryError, controller = null) {
    this._fallbackActive.add(job.id);
    try {
      return await this._runFallbackInner(job, current, errorCode, primaryError, controller);
    } finally {
      this._fallbackActive.delete(job.id);
    }
  }

  async _runFallbackInner(job, current, errorCode, primaryError, controller = null) {
    const kind = normalizeKind(current.kind);
    try {
      const fb = await this.fallbackRunner({ ...current, lastError: primaryError }, { signal: controller ? controller.signal : undefined });
      const fbFinished = this._nowIso();
      let fbUpdated = null;
      let wasCancelled = false;
      await this.state.mutate((d) => {
        const j = d.jobs[job.id];
        if (!j) return;
        if (j.cancelRequested) {
          j.status = 'cancelled';
          j.finishedAt = fbFinished;
          j.updatedAt = fbFinished;
          j.errorCode = errorCode || j.errorCode || null;
          wasCancelled = true;
          fbUpdated = { ...j };
          return;
        }
        j.status = 'completed';
        j.finishedAt = fbFinished;
        j.updatedAt = fbFinished;
        j.result = fb && fb.result != null ? String(fb.result) : String(fb ?? '');
        j.artifactId = fb && fb.artifactId ? fb.artifactId : null;
        j.fallback = (fb && fb.fallback) || 'fallback';
        j.model = (fb && fb.model) || null;
        j.primaryError = primaryError;
        j.error = null;
        j.errorCode = errorCode || null;
        fbUpdated = { ...j };
      });
      if (fbUpdated) this._notifyChange(fbUpdated);
      if (wasCancelled) {
        this.logger?.info?.('job iptal edildi (yedek sirasinda)', { id: job.id });
        await this._emit('job.cancelled', { job: fbUpdated || current });
        return { ok: false, cancelled: true, job: fbUpdated };
      }
      this.logger?.info?.('job yedek modelle tamamlandi', { id: job.id, kind, fallback: (fb && fb.fallback) || 'fallback', model: fb && fb.model });
      await this._emit('job.completed', { job: fbUpdated || current, fallback: true });
      return { ok: true, cancelled: false, job: fbUpdated };
    } catch (fbErr) {
      const fbMessage = redactString(String(fbErr && fbErr.message ? fbErr.message : fbErr)).slice(0, 800);
      let after = null;
      await this.state.mutate((d) => {
        const j = d.jobs[job.id];
        if (!j) return;
        const ts = this._nowIso();
        if (j.cancelRequested) {
          j.status = 'cancelled';
          j.finishedAt = ts;
          j.updatedAt = ts;
          after = { ...j };
          return;
        }
        j.error = redactString(String((j.error || primaryError || '') + ' | yedek: ' + fbMessage)).slice(0, 2000);
        j.errorCode = errorCode || j.errorCode || null;
        if (j.status === 'running') { j.status = 'failed'; j.finishedAt = ts; j.updatedAt = ts; }
        after = { ...j };
      });
      if (after) this._notifyChange(after);
      this.logger?.warn?.('yedek model de basarisiz', { id: job.id, error: fbMessage });
      if (after && after.status === 'cancelled') {
        await this._emit('job.cancelled', { job: after });
      }
      return { ok: false, cancelled: !!(after && after.status === 'cancelled'), job: after };
    }
  }

  async _run(job) {
    // V4: her deneme icin taze AbortController; is bitince kayit temizlenir.
    const controller = new AbortController();
    this._controllers.set(job.id, controller);
    try {
      return await this._runInner(job, controller);
    } finally {
      if (this._controllers.get(job.id) === controller) this._controllers.delete(job.id);
    }
  }

  async _runInner(job, controller) {
    const startedAt = this._nowIso();
    let startedJob = null;
    await this.state.mutate((d) => {
      const j = d.jobs[job.id];
      if (!j || j.status !== 'queued') return;
      j.status = 'running';
      j.kind = normalizeKind(j.kind);
      j.attempts += 1;
      j.startedAt = startedAt;
      j.updatedAt = startedAt;
      startedJob = { ...j };
    });
    const current = startedJob || this.get(job.id);
    if (!current || current.status !== 'running') return;
    this._notifyChange(current);
    const kind = normalizeKind(current.kind);

    // Devre kesici acikken metin islerinde birincili atla, dogrudan yedege git.
    if (this._isCircuitOpen() && kind === 'text' && typeof this.fallbackRunner === 'function') {
      const code = this._lastProviderErrorCode || 'provider_unreachable';
      this.logger?.warn?.('devre kesici acik: birincil atlanip yedek modele gidiliyor', { id: job.id, errorCode: code });
      const primaryError = 'circuit_open: ' + code;
      await this.state.mutate((d) => {
        const j = d.jobs[job.id];
        if (j) { j.error = primaryError.slice(0, 2000); j.errorCode = code; }
      });
      const r = await this._runFallback(job, current, code, primaryError, controller);
      if (!r.ok && !r.cancelled && r.job && r.job.status !== 'cancelled') {
        await this._emit('job.failed', { job: r.job });
      }
      return;
    }

    try {
      const res = await this.runner(current, { signal: controller.signal });
      this._recordPrimarySuccess();
      const finishedAt = this._nowIso();
      let updated = null;
      let wasCancelled = false;
      await this.state.mutate((d) => {
        const j = d.jobs[job.id];
        if (!j) return;
        j.finishedAt = finishedAt;
        j.updatedAt = finishedAt;
        j.fallback = res && res.fallback ? res.fallback : null;
        j.model = res && res.model ? res.model : null;
        if (res && res.sessionId) j.sessionId = res.sessionId;
        if (res && res.usage) j.usage = res.usage;
        if (res && typeof res.toolCount === 'number') j.toolCount = res.toolCount;
        j.result = res && res.result != null ? String(res.result) : String(res ?? '');
        j.artifactId = res && res.artifactId ? res.artifactId : null;
        if (j.cancelRequested) {
          j.status = 'cancelled';
          j.result = null;
          j.artifactId = null;
          wasCancelled = true;
        } else {
          j.status = 'completed';
          j.primaryError = null;
          j.error = null;
          j.errorCode = null;
        }
        updated = { ...j };
      });
      if (updated) this._notifyChange(updated);
      if (wasCancelled) {
        this.logger?.info?.('job iptal istegi sonuca yansitildi', { id: job.id });
        await this._emit('job.cancelled', { job: updated || current });
        return;
      }
      this.logger?.info?.('job tamamlandi', { id: job.id, agent: job.agent, ms: Date.parse(finishedAt) - Date.parse(startedAt) });
      await this._emit('job.completed', { job: updated || current });
    } catch (err) {
      const errorCode = classifyJobError(err);
      const isProvider = PROVIDER_ERROR_CODES.has(errorCode);
      if (isProvider) this._recordProviderError(errorCode);
      const finishedAt = this._nowIso();
      let finalStatus = 'failed';
      let updated = null;
      await this.state.mutate((d) => {
        const j = d.jobs[job.id];
        if (!j) return;
        j.kind = normalizeKind(j.kind);
        j.error = redactString(String(err && err.message ? err.message : err)).slice(0, 2000);
        j.errorCode = errorCode;
        j.finishedAt = finishedAt;
        j.updatedAt = finishedAt;
        if (j.cancelRequested) { j.status = 'cancelled'; finalStatus = 'cancelled'; }
        else if (!NON_RETRYABLE_ERROR_CODES.has(errorCode) && j.attempts < j.maxAttempts) { j.status = 'queued'; finalStatus = 'retry'; }
        else if (normalizeKind(j.kind) === 'action') { j.status = 'blocked'; finalStatus = 'blocked'; }
        else { j.status = 'failed'; finalStatus = 'failed'; }
        updated = { ...j };
      });
      if (updated) this._notifyChange(updated);
      this.logger?.warn?.('job hata', { id: job.id, attempt: current.attempts, status: finalStatus, errorCode, error: updated ? updated.error : null });

      if (finalStatus === 'cancelled') {
        await this._emit('job.cancelled', { job: updated || current });
        return;
      }
      if (finalStatus === 'retry') return;
      if (finalStatus === 'blocked') {
        // Eylem isleri metin yedegiyle tamamlanamaz (ADR-04): blocked kalir, errorCode korunur.
        await this._emit('job.blocked', { job: updated || current });
        return;
      }

      // Yedek yalnizca metin islerinde ve saglayici kaynakli hatalarda calisir.
      const eligible = kind === 'text' && isProvider && typeof this.fallbackRunner === 'function';
      if (eligible) {
        const primaryError = updated ? updated.error : null;
        this.logger?.warn?.('job yedek modele devrediliyor', { id: job.id, errorCode, error: primaryError });
        const r = await this._runFallback(job, current, errorCode, primaryError, controller);
        if (r.ok) return;
        if (r.cancelled) return;
        updated = r.job || updated;
      }
      await this._emit('job.failed', { job: updated || current });
    }
  }

  _notifyIdle() {
    if (this.active === 0 && !this._pumping) {
      const waiters = this._idleWaiters.splice(0);
      waiters.forEach((fn) => fn());
    }
  }

  waitIdle(timeoutMs = 5000) {
    return new Promise((resolve) => {
      if (this.active === 0 && !this._pumping) return resolve(true);
      const onIdle = () => {
        clearTimeout(t);
        resolve(true);
      };
      const t = setTimeout(() => {
        const idx = this._idleWaiters.indexOf(onIdle);
        if (idx >= 0) this._idleWaiters.splice(idx, 1);
        resolve(false);
      }, timeoutMs);
      if (typeof t.unref === 'function') t.unref();
      this._idleWaiters.push(onIdle);
    });
  }
}
