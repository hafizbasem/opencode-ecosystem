import http from 'node:http';
import crypto from 'node:crypto';
import path from 'node:path';
import os from 'node:os';
import fsp from 'node:fs/promises';
import { buildOpenAPI } from './openapi.mjs';
import { AuditStore, verifyChain } from './audit.mjs';
import { isValidAgentName } from './jobs.mjs';
import {
  createMcpHandler, MCP_PROTOCOL_VERSION, SUPPORTED_MCP_PROTOCOLS, negotiateProtocolVersion
} from './mcp-server.mjs';
import { renderPrometheusMetrics } from './metrics.mjs';
import { probeFleet } from './fleet.mjs';
import { readGuardianEvents } from './guardian-log.mjs';
import {
  MAX_ARTIFACT_FILE_BYTES, httpError, sendJson, readJsonBody,
  safeEqual, safeDecodeSegment, fillTemplate, isUnderRoot,
  isSensitiveArtifactPath, sanitizeSessionId, sessionIdFromReq, withJobDuration
} from './http-utils.mjs';

export { httpError, isSensitiveArtifactPath };

const MAX_SSE_CLIENTS = 20;

// OpenAPI parite dogrulamasi icin route tablosunun sozlesme gorunumu.
export const SERVER_ENDPOINT_SPEC = [
  { method: 'GET', path: '/health' },
  { method: 'GET', path: '/openapi.json' },
  { method: 'GET', path: '/metrics' },
  { method: 'GET', path: '/panel' },
  { method: 'POST', path: '/mcp' },
  { method: 'DELETE', path: '/mcp' },
  { method: 'GET', path: '/v1/status' },
  { method: 'GET', path: '/v1/fleet' },
  { method: 'GET', path: '/v1/jobs' },
  { method: 'POST', path: '/v1/jobs' },
  { method: 'GET', path: '/v1/jobs/{id}' },
  { method: 'DELETE', path: '/v1/jobs/{id}' },
  { method: 'GET', path: '/v1/jobs/{id}/events' },
  { method: 'GET', path: '/v1/desktop-lock' },
  { method: 'POST', path: '/v1/desktop-lock' },
  { method: 'DELETE', path: '/v1/desktop-lock' },
  { method: 'GET', path: '/v1/artifacts' },
  { method: 'POST', path: '/v1/artifacts' },
  { method: 'GET', path: '/v1/artifacts/{id}' },
  { method: 'DELETE', path: '/v1/artifacts/{id}' },
  { method: 'GET', path: '/v1/skills' },
  { method: 'GET', path: '/v1/search' },
  { method: 'POST', path: '/v1/notify' },
  { method: 'POST', path: '/v1/hooks/{name}' },
  { method: 'POST', path: '/v1/ask' },
  { method: 'POST', path: '/v1/admin/kill' },
  { method: 'GET', path: '/v1/schedules' },
  { method: 'GET', path: '/v1/cache' },
  { method: 'GET', path: '/v1/audit' },
  { method: 'GET', path: '/v1/guardian' }
];

// Router + middleware (request id, auth, rate limit, body limit, log) + endpoint'ler.
// Token kapsamlar (B8): tokens={admin, read}; tek token (token) verilirse admin sayilir.
// Okuma (GET) read-token ile calisir; yazma (POST/DELETE...) admin token ister (403).
export function createServer({
  config = {}, store, jobs, artifacts, knowledge, cache, limiter, logger, token, tokens,
  probes, webhooks, skills, fallback = null, version = '0.0.0', desktopLock = null,
  artifactRoots = null, artifactPaths = null, askConcurrency = null,
  readTokenExpiresAt = null, readTokenTtlHours = null,
  audit = null, auditStore = null, auditLog = null, auditFile = null, auditPath = null,
  panelFile = null, panelHtml = null, fleetFetchFn = null, guardianLogFile = null
} = {}) {
  const adminToken = String((tokens && tokens.admin) || token || '');
  const readToken = String((tokens && tokens.read) || '');
  if (!adminToken) throw new Error('API token zorunlu');
  const authScopes = readToken && readToken !== adminToken ? ['admin', 'read'] : ['admin'];

  // L2: read (agent) token suresi. null = suresiz (geriye uyum); dolunca read token 401, admin etkilenmez.
  const readTokenExpiresAtMs = (() => {
    if (readTokenExpiresAt == null) return null;
    const ms = readTokenExpiresAt instanceof Date
      ? readTokenExpiresAt.getTime()
      : (typeof readTokenExpiresAt === 'number' ? readTokenExpiresAt : Date.parse(String(readTokenExpiresAt)));
    return Number.isFinite(ms) ? ms : null;
  })();
  const readTokenExpired = () => readTokenExpiresAtMs != null && Date.now() >= readTokenExpiresAtMs;
  const readTokenTtlHoursValue = readTokenTtlHours == null ? null : Number(readTokenTtlHours);

  // M4: jobId -> X-Session-Id eslemesi (yalniz bu sunucu kopyasinda; state'e yazilmaz).
  const jobSessionIds = new Map();
  function rememberJobSession(jobId, req) {
    const sid = sessionIdFromReq(req);
    if (!jobId || !sid) return;
    if (jobSessionIds.size >= 500) {
      const oldest = jobSessionIds.keys().next().value;
      if (oldest) jobSessionIds.delete(oldest);
    }
    jobSessionIds.set(String(jobId), sid);
  }
  function detailWithSessionId(detail, sessionId) {
    const sid = sanitizeSessionId(sessionId);
    if (!sid) return detail;
    return { ...detail, sessionId: sid };
  }

  // P3: audit (hash-chain). audit=AuditStore | {file} | dosya yolu | auditFile/auditPath ile de verilebilir.
  const auditInstance = (() => {
    const candidate = audit || auditStore || auditLog || null;
    if (candidate && typeof candidate.append === 'function') return candidate;
    if (typeof candidate === 'string' && candidate) return new AuditStore({ file: candidate, logger });
    if (candidate && typeof candidate === 'object' && typeof candidate.file === 'string') return new AuditStore({ file: candidate.file, logger });
    const fileOpt = auditFile || auditPath || (config && config.audit && config.audit.file) || (config && config.auditFile) || null;
    if (typeof fileOpt === 'string' && fileOpt) return new AuditStore({ file: fileOpt, logger });
    if (fileOpt && typeof fileOpt === 'object' && typeof fileOpt.file === 'string') return new AuditStore({ file: fileOpt.file, logger });
    return null;
  })();
  if (auditInstance && typeof auditInstance.init === 'function') {
    try {
      const p = auditInstance.init();
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch { /* best-effort: ilk append'te init tekrar denenir */ }
  }

  // Best-effort audit yazimi: hata asla ana akisi (istek/job) bozmaz.
  async function auditEvent(event, actor, detail) {
    if (!auditInstance) return null;
    try {
      if (typeof auditInstance.append === 'function') return await auditInstance.append(event, actor, detail);
      if (typeof auditInstance.appendSafe === 'function') return await auditInstance.appendSafe(event, actor, detail);
      return null;
    } catch (err) {
      try { logger?.warn?.('audit yazilamadi', { event, error: err && err.message ? err.message : String(err) }); } catch { /* yok */ }
      return null;
    }
  }

  // P3: job terminal olaylari audit'e. JobQueue.onEvent zincirlenir (webhook davranisi korunur).
  if (auditInstance && jobs && typeof jobs === 'object') {
    const AUDITED_JOB_EVENTS = new Set(['job.completed', 'job.failed', 'job.blocked', 'job.cancelled']);
    try {
      if (jobs._ajanAudit !== auditInstance) {
        const originalOnEvent = typeof jobs.onEvent === 'function' ? jobs.onEvent : null;
        jobs._ajanAudit = auditInstance;
        jobs.onEvent = async (event, payload) => {
          if (AUDITED_JOB_EVENTS.has(event)) {
            const j = (payload && payload.job) || payload || {};
            const detail = {
              jobId: j.id || j.jobId || null,
              status: j.status || null,
              kind: j.kind || null,
              agent: j.agent || null,
              source: j.source || null,
              errorCode: j.errorCode || null
            };
            if (payload && payload.fallback) detail.fallback = true;
            const sid = sanitizeSessionId(j.sessionId)
              || (detail.jobId ? jobSessionIds.get(String(detail.jobId)) || '' : '');
            if (detail.jobId) jobSessionIds.delete(String(detail.jobId));
            if (sid) detail.sessionId = sid;
            await auditEvent(event, 'agentd', detail);
          }
          if (originalOnEvent) return originalOnEvent.call(jobs, event, payload);
          return undefined;
        };
      }
    } catch { /* dondurulmus job nesnesi vb.: job audit'i atlanir, akis bozulmaz */ }
  }

  const requireLock = () => {
    if (!desktopLock) throw httpError(503, 'masaustu kilidi tanimli degil', 'desktop_lock_unavailable');
    return desktopLock;
  };

  // Arama onbellegini hedefli temizle (probes onbellegini silmeden).
  const invalidateSearchCache = () => {
    try {
      if (cache && typeof cache.deleteByPrefix === 'function') cache.deleteByPrefix('search:');
      else if (cache && typeof cache.clear === 'function') cache.clear();
    } catch { /* yok */ }
  };

  // P2: /metrics uptime ve B6: /v1/ask semaforu + SSE baglanti sayaci.
  const startedAt = Date.now();
  const askLimit = (() => {
    const raw = askConcurrency != null ? askConcurrency
      : ((config.controlPlane && config.controlPlane.askConcurrency) != null ? config.controlPlane.askConcurrency : 2);
    const n = Number(raw);
    return Number.isFinite(n) && n >= 1 ? Math.floor(n) : 2;
  })();
  let askActive = 0;
  let sseActive = 0;
  let mcpRequestsTotal = 0;

  // B6: POST /v1/artifacts {path} allowlist kokleri:
  // explicit artifactRoots/artifactPaths + settings.paths.reportDir + ~/.config/opencode/skills
  function resolveArtifactRoots() {
    const list = [];
    const seen = new Set();
    const add = (p) => {
      if (!p || typeof p !== 'string') return;
      const r = path.resolve(p);
      if (!seen.has(r)) { seen.add(r); list.push(r); }
    };
    if (Array.isArray(artifactRoots)) artifactRoots.forEach(add);
    if (Array.isArray(artifactPaths)) artifactPaths.forEach(add);
    if (config && config.paths && config.paths.reportDir) add(config.paths.reportDir);
    add(path.join(os.homedir(), '.config', 'opencode', 'skills'));
    return list;
  }

  async function isArtifactPathAllowed(resolved) {
    if (isSensitiveArtifactPath(resolved)) return false;
    const roots = resolveArtifactRoots();
    if (!roots.some((r) => isUnderRoot(resolved, r))) return false;
    // Sembolik bag kacisi: gercek yol da koklerden birinin altinda olmali ve hassas olmamali.
    let real = null;
    try { real = await fsp.realpath(resolved); } catch { return true; /* yokluk 404 asamasinda ele alinir */ }
    if (isSensitiveArtifactPath(real)) return false;
    let anyRealRoot = false;
    let realUnder = false;
    for (const r of roots) {
      try {
        const rr = await fsp.realpath(r);
        anyRealRoot = true;
        if (isUnderRoot(real, rr)) realUnder = true;
      } catch {
        if (isUnderRoot(real, r)) realUnder = true;
      }
    }
    if (anyRealRoot && !realUnder) return false;
    return true;
  }

  async function renderMetrics() {
    let desktopLocked = 0;
    if (desktopLock && typeof desktopLock.status === 'function') {
      try { if ((await desktopLock.status()).locked) desktopLocked = 1; } catch { /* yok */ }
    }
    let guardianEventsTotal = 0;
    if (guardianLogFile) {
      try {
        const g = await readGuardianEvents(guardianLogFile, { tail: 0 });
        guardianEventsTotal = g.total || 0;
      } catch { /* yok */ }
    }
    return renderPrometheusMetrics({
      store, cache, fallback, jobs, artifacts, startedAt,
      askActive, mcpRequestsTotal, desktopLocked, guardianEventsTotal
    });
  }

  const routes = [
    {
      id: 'health', method: 'GET', regex: /^\/health$/,
      handler: async () => ({
        status: 200,
        body: {
          ok: true, service: 'ajan-agentd', version,
          profile: config.profile, label: config.machine && config.machine.label,
          uptimeSec: Math.round(process.uptime()), time: new Date().toISOString()
        }
      })
    },
    {
      // B4: token korumali (auth middleware yalniz /health ve statik /panel kabugunu muaf tutar).
      id: 'openapi', method: 'GET', regex: /^\/openapi\.json$/,
      handler: async () => ({ status: 200, body: buildOpenAPI(config, version) })
    },
    {
      id: 'status', method: 'GET', regex: /^\/v1\/status$/,
      handler: async ({ auth }) => {
        const [probeData, guardianSummary] = await Promise.all([
          cache.wrap('probes', () => probes.collect(), 4000),
          guardianLogFile
            ? cache.wrap('guardian-summary', () => readGuardianEvents(guardianLogFile, { tail: 0 }), 3000)
            : Promise.resolve({ ok: true, exists: false, total: 0, counts: {} })
        ]);
        const jobArr = Object.values(store.data.jobs || {});
        const fallbackCount = jobArr.filter((j) => j && (j.fallback || j.fallbackActive)).length;
        const circuit = jobs && typeof jobs.circuitStatus === 'function' ? jobs.circuitStatus() : null;
        const m = (config && config.machine) || {};
        return {
          status: 200,
          body: {
            ok: true, version, profile: config.profile, label: m.label,
            machine: {
              label: m.label || null,
              displayName: m.displayName || null,
              role: m.role || null,
              hostname: m.hostname || null,
              formFactor: m.formFactor || null,
              isBase: Boolean(m.isBase),
              model: m.model || null,
              ramGb: m.ramGb || null,
              tailscaleHost: m.tailscaleHost || null
            },
            stateBackend: store && store.backend ? store.backend : null,
            probes: probeData,
            guardian: {
              exists: Boolean(guardianSummary && guardianSummary.exists),
              total: (guardianSummary && guardianSummary.total) || 0,
              counts: (guardianSummary && guardianSummary.counts) || {}
            },
            cache: cache.stats(),
            jobs: {
              total: jobArr.length,
              queued: jobArr.filter((j) => j.status === 'queued').length,
              running: jobArr.filter((j) => j.status === 'running').length,
              completed: jobArr.filter((j) => j.status === 'completed').length,
              failed: jobArr.filter((j) => j.status === 'failed').length,
              blocked: jobArr.filter((j) => j.status === 'blocked').length,
              cancelled: jobArr.filter((j) => j.status === 'cancelled').length,
              // V4: fallback'li islerin orani (0..1); hic is yoksa 0.
              fallback: fallbackCount,
              fallbackRate: jobArr.length ? fallbackCount / jobArr.length : 0,
              circuit
            },
            artifacts: artifacts.items.length,
            schedules: store.data.schedules || {},
            webhooks: webhooks && Array.isArray(webhooks.history) ? webhooks.history.slice(-10) : [],
            fallback: fallback && typeof fallback.status === 'function' ? fallback.status() : null,
            // Token degerleri asla yazdirilmaz; yalnizca kapsamlar + L2 read-token expiry bilgisi (tarih, token yok).
            auth: {
              scopes: authScopes,
              scope: (auth && auth.scope) || null,
              readTokenExpiresAt: readTokenExpiresAtMs != null ? new Date(readTokenExpiresAtMs).toISOString() : null,
              readTokenExpired: readTokenExpired(),
              readTokenTtlHours: Number.isFinite(readTokenTtlHoursValue) ? readTokenTtlHoursValue : null
            }
          }
        };
      }
    },
    {
      id: 'fleet', method: 'GET', regex: /^\/v1\/fleet$/,
      handler: async () => {
        const peers = (config && config.fleet && Array.isArray(config.fleet.peers)) ? config.fleet.peers : [];
        const data = await cache.wrap('fleet', () => probeFleet(peers, { fetchFn: fleetFetchFn }), 4000);
        return {
          status: 200,
          body: {
            ok: true,
            self: {
              profile: config.profile || null,
              label: (config.machine && config.machine.label) || null,
              role: (config.machine && config.machine.role) || null
            },
            ...data
          }
        };
      }
    },
    {
      id: 'jobs_list', method: 'GET', regex: /^\/v1\/jobs$/,
      handler: async ({ query }) => ({ status: 200, body: { jobs: jobs.list({ limit: query.get('limit') || 30 }).map(withJobDuration) } })
    },
    {
      id: 'jobs_create', method: 'POST', regex: /^\/v1\/jobs$/,
      handler: async ({ req }) => {
        const body = await readJsonBody(req);
        if (!body.prompt || typeof body.prompt !== 'string' || !body.prompt.trim()) {
          throw httpError(400, 'prompt (string) zorunlu', 'validation_error');
        }
        if (body.agent != null && !isValidAgentName(body.agent)) {
          throw httpError(400, 'agent gecersiz (yalniz [a-zA-Z0-9_-], tire ile baslayamaz)', 'validation_error');
        }
        if (body.kind != null && body.kind !== 'text' && body.kind !== 'action') {
          throw httpError(400, "kind 'text' veya 'action' olmali", 'validation_error');
        }
        if (body.timeoutMs != null && (!Number.isInteger(body.timeoutMs) || body.timeoutMs < 1000 || body.timeoutMs > 3600000)) {
          throw httpError(400, 'timeoutMs 1000..3600000 arasi tamsayi olmali', 'validation_error');
        }
        const r = await jobs.enqueue({
          prompt: body.prompt,
          agent: body.agent || (config.opencode && config.opencode.agent) || 'operator',
          title: body.title || null,
          timeoutMs: body.timeoutMs || null,
          source: body.source || 'api',
          kind: body.kind || 'text',
          idempotencyKey: req.headers['idempotency-key'] || null
        });
        if (r.job) rememberJobSession(r.job.id, req);
        return { status: r.duplicate ? 200 : 202, body: { job: withJobDuration(r.job), duplicate: r.duplicate } };
      }
    },
    {
      id: 'jobs_get', method: 'GET', regex: /^\/v1\/jobs\/([^/]+)$/,
      handler: async ({ params }) => {
        const j = jobs.get(params[0]);
        if (!j) throw httpError(404, 'job bulunamadi', 'not_found');
        return { status: 200, body: { job: withJobDuration(j) } };
      }
    },
    {
      id: 'jobs_delete', method: 'DELETE', regex: /^\/v1\/jobs\/([^/]+)$/,
      handler: async ({ params }) => {
        let job = null;
        if (jobs && typeof jobs.cancel === 'function') job = await jobs.cancel(params[0]);
        else if (store && typeof store.mutate === 'function') {
          await store.mutate((d) => {
            const j = d.jobs[params[0]];
            if (!j) return;
            if (j.status === 'queued') { j.status = 'cancelled'; j.cancelRequested = true; j.finishedAt = new Date().toISOString(); j.updatedAt = j.finishedAt; }
            else if (j.status === 'running') { j.cancelRequested = true; j.updatedAt = new Date().toISOString(); }
            job = { ...j };
          });
        }
        if (!job) throw httpError(404, 'job bulunamadi', 'not_found');
        return { status: 200, body: { job: withJobDuration(job) } };
      }
    },
    {
      id: 'desktop_lock_create', method: 'POST', regex: /^\/v1\/desktop-lock$/,
      handler: async ({ req }) => {
        const lock = requireLock();
        const body = await readJsonBody(req);
        if (!body.owner || typeof body.owner !== 'string' || !body.owner.trim()) {
          throw httpError(400, 'owner (string) zorunlu', 'validation_error');
        }
        const r = await lock.acquire(body.owner, body.ttlSec);
        if (!r.acquired) {
          return { status: 409, body: { error: { code: 'desktop_locked', message: 'Masaustu kilidi baska sahipte: ' + r.owner }, lock: await lock.status() } };
        }
        return { status: 200, body: { lock: await lock.status() } };
      }
    },
    {
      id: 'desktop_lock_get', method: 'GET', regex: /^\/v1\/desktop-lock$/,
      handler: async () => {
        const lock = requireLock();
        return { status: 200, body: { lock: await lock.status() } };
      }
    },
    {
      id: 'desktop_lock_delete', method: 'DELETE', regex: /^\/v1\/desktop-lock$/,
      handler: async ({ req }) => {
        const lock = requireLock();
        const body = await readJsonBody(req);
        if (!body.owner || typeof body.owner !== 'string' || !body.owner.trim()) {
          throw httpError(400, 'owner (string) zorunlu', 'validation_error');
        }
        const r = await lock.release(body.owner);
        if (!r.released && r.locked) {
          return { status: 409, body: { error: { code: 'desktop_locked', message: 'Kilit baska sahipte: ' + r.owner }, lock: await lock.status() } };
        }
        return { status: 200, body: { released: r.released, lock: await lock.status() } };
      }
    },
    {
      id: 'artifacts_list', method: 'GET', regex: /^\/v1\/artifacts$/,
      handler: async ({ query }) => ({
        status: 200,
        body: { artifacts: artifacts.list({ tag: query.get('tag') || undefined, kind: query.get('kind') || undefined, limit: query.get('limit') || undefined }) }
      })
    },
    {
      id: 'artifacts_create', method: 'POST', regex: /^\/v1\/artifacts$/,
      handler: async ({ req }) => {
        const body = await readJsonBody(req);
        let title = body.title;
        let content = body.content;
        let source = body.source || null;
        if (body.path != null) {
          // B6: dosya referansi - mutlak yol + allowlist koku + hassas yol reddi + 1 MB boyut siniri.
          if (typeof body.path !== 'string' || !body.path.trim()) throw httpError(400, 'path (string) zorunlu', 'validation_error');
          if (!path.isAbsolute(body.path)) throw httpError(400, 'path mutlak yol olmali', 'validation_error');
          const resolved = path.resolve(body.path);
          if (!(await isArtifactPathAllowed(resolved))) throw httpError(403, 'path allowlist kokleri disinda', 'forbidden_path');
          try {
            const st = await fsp.stat(resolved);
            if (st.isDirectory()) throw httpError(400, 'path bir dosya degil (klasor)', 'validation_error');
            if (st.size > MAX_ARTIFACT_FILE_BYTES) {
              throw httpError(413, `dosya cok buyuk (en fazla ${MAX_ARTIFACT_FILE_BYTES} bayt)`, 'payload_too_large');
            }
            content = await fsp.readFile(resolved, 'utf8');
          } catch (err) {
            if (err && err.status) throw err;
            if (err && err.code === 'ENOENT') throw httpError(404, 'dosya bulunamadi', 'not_found');
            if (err && err.code === 'EISDIR') throw httpError(400, 'path bir dosya degil (klasor)', 'validation_error');
            throw httpError(400, 'dosya okunamadi: ' + (err && err.message ? err.message : String(err)), 'validation_error');
          }
          if (!title || typeof title !== 'string') title = path.basename(resolved);
          if (!source) source = { path: resolved };
        } else {
          if (!title || typeof title !== 'string') throw httpError(400, 'title (string) zorunlu (veya path verin)', 'validation_error');
          if (!content || typeof content !== 'string') throw httpError(400, 'content (string) zorunlu (veya path verin)', 'validation_error');
        }
        if (!content || typeof content !== 'string' || !content.trim()) throw httpError(400, 'content bos olamaz', 'validation_error');
        const meta = await artifacts.save({
          title, content,
          tags: Array.isArray(body.tags) ? body.tags : [],
          kind: body.kind || 'note', actor: body.actor || 'api', source
        });
        // Artimli indeksleme + yalnizca search:* onbellegini temizle (probes cache korunur).
        try {
          if (knowledge && typeof knowledge.addDoc === 'function') knowledge.addDoc(meta, content);
          else if (knowledge && typeof knowledge.rebuild === 'function') await knowledge.rebuild();
        } catch { /* indeks hatasi kaydi bozmaz */ }
        invalidateSearchCache();
        return { status: 201, body: { artifact: meta } };
      }
    },
    {
      id: 'artifacts_get', method: 'GET', regex: /^\/v1\/artifacts\/([^/]+)$/,
      handler: async ({ params }) => {
        const a = await artifacts.read(params[0]);
        if (!a) throw httpError(404, 'artifact bulunamadi', 'not_found');
        return { status: 200, body: { artifact: a } };
      }
    },
    {
      // B11a: artifact silme (admin token gerekir; middleware DELETE'i read token'a kapatir).
      id: 'artifacts_delete', method: 'DELETE', regex: /^\/v1\/artifacts\/([^/]+)$/,
      handler: async ({ req, params, auth }) => {
        const id = params[0];
        if (!artifacts || typeof artifacts.remove !== 'function') {
          throw httpError(503, 'artifact silme desteklenmiyor', 'not_supported');
        }
        const meta = typeof artifacts.getMeta === 'function' ? artifacts.getMeta(id) : null;
        const removed = await artifacts.remove(id);
        if (!removed) throw httpError(404, 'artifact bulunamadi', 'not_found');
        try {
          if (knowledge && typeof knowledge.removeDoc === 'function') knowledge.removeDoc(id);
          else if (knowledge && typeof knowledge.rebuild === 'function') await knowledge.rebuild();
        } catch { /* indeks hatasi silmeyi basarisiz saymaz */ }
        invalidateSearchCache();
        logger?.info?.('artifact silindi', { id });
        await auditEvent('artifact.deleted', (auth && auth.scope) || 'admin', detailWithSessionId({
          id, title: meta ? (meta.title || null) : null, path: '/v1/artifacts/' + id
        }, sessionIdFromReq(req)));
        return {
          status: 200,
          body: { ok: true, deleted: id, artifact: meta ? { id: meta.id, title: meta.title } : { id } }
        };
      }
    },
    {
      id: 'skills_list', method: 'GET', regex: /^\/v1\/skills$/,
      handler: async () => ({ status: 200, body: { skills: await skills.list() } })
    },
    {
      id: 'search', method: 'GET', regex: /^\/v1\/search$/,
      handler: async ({ query }) => {
        const q = query.get('q') || '';
        if (!q.trim()) throw httpError(400, 'q parametresi zorunlu', 'validation_error');
        const limit = Math.min(20, Math.max(1, Number(query.get('limit') || 5) || 5));
        const results = await cache.wrap('search:' + q + ':' + limit, async () => {
          if (!knowledge.builtAt) await knowledge.rebuild();
          return knowledge.search(q, { limit });
        }, 15000);
        return { status: 200, body: { query: q, results, index: { docs: knowledge.total, terms: knowledge.df.size, builtAt: knowledge.builtAt } } };
      }
    },
    {
      id: 'notify', method: 'POST', regex: /^\/v1\/notify$/,
      handler: async ({ req }) => {
        const body = await readJsonBody(req);
        if (!body.message) throw httpError(400, 'message zorunlu', 'validation_error');
        const results = await webhooks.deliver(body.event || 'notify', {
          title: body.title || 'Ajan bildirimi', message: String(body.message), profile: config.profile
        });
        return { status: 200, body: { delivered: results.filter((r) => r.ok).length, results } };
      }
    },
    {
      id: 'hooks', method: 'POST', regex: /^\/v1\/hooks\/([a-zA-Z0-9_-]+)$/,
      handler: async ({ req, params }) => {
        const hooksCfg = config.controlPlane && config.controlPlane.hooks;
        const hookCfg = (hooksCfg && Object.hasOwn(hooksCfg, params[0])) ? hooksCfg[params[0]] : null;
        if (!hookCfg) throw httpError(404, 'hook tanimli degil: ' + params[0], 'not_found');
        const body = await readJsonBody(req);
        const template = typeof hookCfg.prompt === 'string' ? hookCfg.prompt : (body.prompt || '');
        const prompt = fillTemplate(template, body);
        if (!prompt || !prompt.trim()) throw httpError(400, 'hook prompt bos', 'validation_error');
        const r = await jobs.enqueue({
          prompt, agent: hookCfg.agent || (config.opencode && config.opencode.agent) || 'operator',
          title: hookCfg.title || ('hook:' + params[0]), source: 'hook:' + params[0],
          kind: hookCfg.kind === 'action' ? 'action' : 'text',
          idempotencyKey: req.headers['idempotency-key'] || null
        });
        if (r.job) rememberJobSession(r.job.id, req);
        return { status: r.duplicate ? 200 : 202, body: { job: withJobDuration(r.job), duplicate: r.duplicate } };
      }
    },
    {
      id: 'ask', method: 'POST', regex: /^\/v1\/ask$/,
      handler: async ({ req, res }) => {
        const body = await readJsonBody(req);
        if (!body.prompt || typeof body.prompt !== 'string' || !body.prompt.trim()) {
          throw httpError(400, 'prompt (string) zorunlu', 'validation_error');
        }
        if (body.maxTokens != null && (!Number.isInteger(body.maxTokens) || body.maxTokens < 16 || body.maxTokens > 32000)) {
          throw httpError(400, 'maxTokens 16..32000 arasi tamsayi olmali', 'validation_error');
        }
        if (!fallback || typeof fallback.chat !== 'function' || !fallback.enabled || !fallback.hasKey) {
          throw httpError(503, 'OpenRouter yedegi hazir degil (OPENROUTER_API_KEY veya fallback.enabled eksik)', 'fallback_unavailable');
        }
        // B6 semafor: ayni anda en fazla askLimit ask; fazlasi 503 ask_busy + Retry-After.
        if (askActive >= askLimit) {
          return {
            status: 503,
            body: { error: { code: 'ask_busy', message: 'Ayni anda en fazla ' + askLimit + ' ask calisabilir; lutfen bekleyin' } },
            headers: { 'retry-after': '5' }
          };
        }
        askActive++;
        const abortCtrl = new AbortController();
        const onDisconnect = () => { if (!res.writableEnded) abortCtrl.abort(); };
        res.on('close', onDisconnect);
        try {
          const ans = await fallback.chat({
            system: body.system || undefined,
            user: body.prompt,
            maxTokens: body.maxTokens || undefined,
            signal: abortCtrl.signal
          });
          return { status: 200, body: { ok: true, text: ans.text, model: ans.model, usage: ans.usage || null, finishReason: ans.finishReason || null } };
        } catch (err) {
          if (abortCtrl.signal.aborted) {
            throw httpError(499, 'istemci baglantiyi kapatti', 'client_closed');
          }
          throw httpError(502, 'OpenRouter hatasi: ' + (err && err.message ? err.message : String(err)), 'fallback_error');
        } finally {
          res.off('close', onDisconnect);
          askActive--;
        }
      }
    },
    {
      // L7/V4 kill switch: scope='queue' yalniz kuyruktakileri, 'all' calisan+yedekteki isleri de iptal eder.
      id: 'admin_kill', method: 'POST', regex: /^\/v1\/admin\/kill$/,
      handler: async ({ req, auth }) => {
        let body = {};
        try { body = await readJsonBody(req); } catch { body = {}; }
        const scope = body.scope === 'queue' ? 'queue' : 'all';
        let cancelled = 0;
        let stopRequested = 0;
        if (jobs && typeof jobs.cancelActive === 'function') {
          const summary = await jobs.cancelActive({ scope });
          cancelled = summary.cancelled;
          stopRequested = summary.stopRequested;
        } else {
          const active = jobs.list({ limit: 500 }).filter((j) => (
            scope === 'queue'
              ? j.status === 'queued'
              : (j.status === 'queued' || j.status === 'running' || j.fallbackActive)
          ));
          for (const j of active) {
            const before = j.status;
            const updated = await jobs.cancel(j.id);
            if (!updated) continue;
            if (before === 'queued') cancelled++;
            else stopRequested++;
          }
        }
        logger?.warn?.('kill switch tetiklendi', { scope, cancelled, stopRequested });
        await auditEvent('admin.kill', (auth && auth.scope) || 'admin',
          detailWithSessionId({ scope, cancelled, stopRequested }, sessionIdFromReq(req)));
        await webhooks.deliver('admin.kill', { scope, cancelled, stopRequested, profile: config.profile }).catch(() => {});
        return { status: 200, body: { ok: true, scope, cancelled, stopRequested } };
      }
    },
    {
      id: 'schedules', method: 'GET', regex: /^\/v1\/schedules$/,
      handler: async () => ({
        status: 200,
        body: {
          schedules: ((config.controlPlane && config.controlPlane.schedules) || []).map((s) => ({
            id: s.id, at: s.at, days: s.days || null, agent: s.agent || null,
            tz: s.tz || null, enabled: s.enabled !== false,
            lastRunDate: (store.data.schedules && store.data.schedules[s.id]) || null
          }))
        }
      })
    },
    {
      id: 'cache_stats', method: 'GET', regex: /^\/v1\/cache$/,
      handler: async () => ({
        status: 200,
        body: { cache: cache.stats(), knowledge: { docs: knowledge.total, terms: knowledge.df.size, builtAt: knowledge.builtAt } }
      })
    },
    {
      // P3: son audit kayitlari + tek gecisli asenkron zincir dogrulamasi. Yalniz admin token (read token 403).
      id: 'audit_list', method: 'GET', regex: /^\/v1\/audit$/,
      handler: async ({ query, auth }) => {
        if (!auditInstance) throw httpError(503, 'audit tanimli degil', 'audit_unavailable');
        if (!auth || auth.scope !== 'admin') throw httpError(403, 'Audit listesi admin token gerektirir', 'forbidden');
        const rawTail = query.get('tail') ?? query.get('limit');
        let tailN = 50;
        if (rawTail != null) {
          const n = Number(rawTail);
          if (Number.isFinite(n)) tailN = Math.min(500, Math.max(0, Math.floor(n)));
        }
        let all = [];
        let chain = null;
        try {
          if (typeof auditInstance.readAndVerify === 'function') {
            const rv = await auditInstance.readAndVerify();
            all = Array.isArray(rv.records) ? rv.records : [];
            chain = rv.chain;
          } else {
            if (typeof auditInstance.readAll === 'function') all = await auditInstance.readAll();
            else if (typeof auditInstance.tail === 'function') all = await auditInstance.tail(100000);
            else throw httpError(503, 'audit okunamadi', 'audit_unavailable');
            if (typeof auditInstance.verify === 'function') {
              try { chain = await auditInstance.verify(); } catch { chain = null; }
            }
          }
        } catch (err) {
          if (err && err.status) throw err;
          throw httpError(503, 'audit okunamadi', 'audit_unavailable');
        }
        if (!Array.isArray(all)) all = [];
        if (chain == null || typeof chain !== 'object') chain = verifyChain(all);
        if (typeof chain === 'boolean') chain = { ok: chain, valid: chain, count: all.length, brokenAt: null };
        const chainOk = chain.ok !== undefined ? chain.ok : (chain.valid !== undefined ? chain.valid : true);
        const normalizedChain = {
          ...chain,
          ok: chainOk,
          valid: chain.valid !== undefined ? chain.valid : chainOk,
          count: chain.count !== undefined ? chain.count : all.length,
          brokenAt: chain.brokenAt !== undefined ? chain.brokenAt : null
        };
        const records = tailN === 0 ? [] : all.slice(-tailN);
        return {
          status: 200,
          body: { ok: true, records, entries: records, total: all.length, tail: tailN, chain: normalizedChain, verified: normalizedChain.ok, valid: normalizedChain.ok }
        };
      }
    },
    {
      // v3.2: ajan-guardian.mjs guvenlik olaylari (read token yeter; sir icermez).
      id: 'guardian_events', method: 'GET', regex: /^\/v1\/guardian$/,
      handler: async ({ query }) => {
        const rawTail = query.get('tail') ?? query.get('limit');
        let tailN = 50;
        if (rawTail != null) {
          const n = Number(rawTail);
          if (Number.isFinite(n)) tailN = Math.min(500, Math.max(0, Math.floor(n)));
        }
        const data = await readGuardianEvents(guardianLogFile, { tail: tailN });
        return {
          status: 200,
          body: {
            ok: Boolean(data.ok),
            exists: Boolean(data.exists),
            total: data.total || 0,
            tail: tailN,
            counts: data.counts || {},
            events: data.events || []
          }
        };
      }
    }
  ];

  const TERMINAL = new Set(['completed', 'failed', 'blocked', 'cancelled']);

  function handleJobEvents(req, res, jobId) {
    const initial = jobs.get(jobId);
    if (!initial) {
      sendJson(res, 404, { error: { code: 'not_found', message: 'job bulunamadi' } });
      return 404;
    }
    if (sseActive >= MAX_SSE_CLIENTS) {
      sendJson(res, 503, { error: { code: 'sse_busy', message: 'Cok fazla eszamanli SSE baglantisi' } }, { 'retry-after': '5' });
      return 503;
    }
    sseActive++;
    res.writeHead(200, {
      'content-type': 'text/event-stream; charset=utf-8',
      'cache-control': 'no-cache',
      'connection': 'keep-alive',
      'x-content-type-options': 'nosniff',
      'x-frame-options': 'DENY'
    });
    res.write(': connected\n\n');
    let lastStatus = initial.status;
    let lastUpdated = initial.updatedAt || '';
    res.write(`data: ${JSON.stringify({ job: withJobDuration(initial) })}\n\n`);
    if (TERMINAL.has(lastStatus)) { sseActive--; res.end(); return 200; }

    let closed = false;
    let unsubscribe = null;
    let pollTimer = null;
    let keepAlive = null;
    const finish = () => {
      if (closed) return;
      closed = true;
      sseActive = Math.max(0, sseActive - 1);
      if (unsubscribe) { try { unsubscribe(); } catch { /* yok */ } unsubscribe = null; }
      if (pollTimer) clearInterval(pollTimer);
      if (keepAlive) clearInterval(keepAlive);
      clearTimeout(overall);
      try { res.end(); } catch { /* yok */ }
    };

    const emitIfChanged = (j) => {
      if (closed) return;
      if (!j) { finish(); return; }
      if (j.status !== lastStatus || (j.updatedAt || '') !== lastUpdated) {
        lastStatus = j.status;
        lastUpdated = j.updatedAt || '';
        try { res.write(`data: ${JSON.stringify({ job: withJobDuration(j) })}\n\n`); } catch { finish(); return; }
        if (TERMINAL.has(j.status)) finish();
      }
    };

    if (typeof jobs.subscribe === 'function') {
      unsubscribe = jobs.subscribe((j) => {
        if (j && j.id === jobId) emitIfChanged(j);
      });
      keepAlive = setInterval(() => {
        if (closed) return;
        try { res.write(': keepalive\n\n'); } catch { finish(); }
      }, 10000);
      if (typeof keepAlive.unref === 'function') keepAlive.unref();
    } else {
      pollTimer = setInterval(() => { emitIfChanged(jobs.get(jobId)); }, 750);
      if (typeof pollTimer.unref === 'function') pollTimer.unref();
    }

    const overall = setTimeout(finish, 25000);
    if (typeof overall.unref === 'function') overall.unref();
    req.on('close', finish);
    res.on('close', finish);
    return 200;
  }

  async function handlePanel(res) {
    let html = typeof panelHtml === 'string' && panelHtml ? panelHtml : null;
    if (!html && typeof panelFile === 'string' && panelFile) {
      try { html = await fsp.readFile(panelFile, 'utf8'); } catch { html = null; }
    }
    if (!html) {
      sendJson(res, 404, { error: { code: 'not_found', message: 'panel dosyasi yapilandirilmamis' } });
      return 404;
    }
    res.writeHead(200, {
      'content-type': 'text/html; charset=utf-8',
      'content-length': Buffer.byteLength(html, 'utf8'),
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
      'x-frame-options': 'DENY',
      'referrer-policy': 'no-referrer',
      'content-security-policy': "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self' http: https:; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    });
    res.end(html);
    return 200;
  }

  const server = http.createServer(async (req, res) => {
    const requestId = 'req_' + crypto.randomBytes(4).toString('hex');
    const started = Date.now();
    const method = (req.method || 'GET').toUpperCase();
    const url = new URL(req.url || '/', 'http://127.0.0.1');
    const pathname = url.pathname.replace(/\/+$/, '') || '/';
    res.setHeader('x-request-id', requestId);
    res.setHeader('cache-control', 'no-store');
    let status = 500;
    let authScope = null;

    const respond = (s, body, headers = {}) => { status = s; sendJson(res, s, body, headers); };

    try {
      // HEAD /health hizli canlilik kontrolu (public)
      if (method === 'HEAD' && pathname === '/health') {
        status = 200;
        res.writeHead(200, { 'content-type': 'application/json; charset=utf-8', 'x-content-type-options': 'nosniff' });
        res.end();
        return;
      }

      // T1: statik telefon paneli kabugu (sir/durum icermez; tum API cagrilari yine Bearer token ister).
      const isPublicPanel = method === 'GET' && pathname === '/panel' && Boolean(panelHtml || panelFile);

      // Auth middleware (/health ve /panel haric): admin + read kapsamli token.
      let givenToken = '';
      if (pathname !== '/health' && !isPublicPanel) {
        const auth = req.headers.authorization || '';
        const given = auth.startsWith('Bearer ') ? auth.slice(7).trim() : '';
        givenToken = given;
        const isAdmin = safeEqual(given, adminToken);
        const isRead = !isAdmin && !!readToken && !readTokenExpired() && safeEqual(given, readToken);
        if (!isAdmin && !isRead) {
          const expiredRead = !!given && !!readToken && readTokenExpired() && safeEqual(given, readToken);
          await auditEvent('auth.rejected', 'anonymous', detailWithSessionId({
            method, path: pathname, reason: expiredRead ? 'read_token_expired' : 'invalid_token'
          }, sessionIdFromReq(req)));
          respond(401, { error: { code: 'unauthorized', message: 'Gecersiz veya eksik Bearer token' } });
          return;
        }
        authScope = isAdmin ? 'admin' : 'read';
        // POST/DELETE /mcp (Streamable HTTP) icindeki read-only JSON-RPC cagrilari read token ile calisabilir;
        // yazma iceren MCP araclari iceride /v1/* ucunda 403 ile reddedilir.
        const isMcpEndpoint = pathname === '/mcp' && (method === 'POST' || method === 'DELETE');
        if (method !== 'GET' && !isMcpEndpoint && authScope !== 'admin') {
          respond(403, { error: { code: 'forbidden', message: 'Yazma islemi admin token gerektirir' } });
          return;
        }
      }

      // Rate limit middleware (/health haric)
      if (pathname !== '/health') {
        const rl = limiter.consume(req.socket.remoteAddress || 'local');
        res.setHeader('x-ratelimit-remaining', String(rl.remaining));
        if (!rl.allowed) {
          res.setHeader('retry-after', String(rl.retryAfterSec));
          respond(429, { error: { code: 'rate_limited', message: 'Cok fazla istek' } });
          return;
        }
      }

      if (isPublicPanel) {
        status = await handlePanel(res);
        return;
      }

      // SSE: GET /v1/jobs/:id/events (push + keepalive, en fazla 25sn)
      const sseMatch = method === 'GET' ? /^\/v1\/jobs\/([^/]+)\/events$/.exec(pathname) : null;
      if (sseMatch) {
        status = handleJobEvents(req, res, safeDecodeSegment(sseMatch[1]));
        return;
      }

      // v3.1: Streamable HTTP MCP 2025-11-25 ucu (POST/DELETE /mcp) - Origin DNS-rebinding korumasi + MCP-Protocol-Version muzakeresi.
      if (pathname === '/mcp') {
        const origin = String(req.headers.origin || '').trim();
        if (origin) {
          let allowedOrigin = false;
          try {
            const u = new URL(origin);
            const h = u.hostname.toLowerCase();
            if (h === '127.0.0.1' || h === 'localhost' || h === '::1' || h === '[::1]' || (u.protocol === 'https:' && h.endsWith('.ts.net'))) {
              allowedOrigin = true;
            }
          } catch { allowedOrigin = false; }
          if (!allowedOrigin) {
            respond(403, { error: { code: 'invalid_origin', message: 'MCP Streamable HTTP yalniz yerel veya Tailscale (*.ts.net) Origin kabul eder' } });
            return;
          }
        }
        const headerProto = String(req.headers['mcp-protocol-version'] || '').trim();
        if (headerProto && !SUPPORTED_MCP_PROTOCOLS.includes(headerProto)) {
          respond(400, {
            error: {
              code: 'unsupported_protocol_version',
              message: `Desteklenmeyen MCP-Protocol-Version: ${headerProto} (desteklenen: ${SUPPORTED_MCP_PROTOCOLS.join(', ')})`
            }
          });
          return;
        }
        const negotiatedProto = headerProto ? negotiateProtocolVersion(headerProto) : MCP_PROTOCOL_VERSION;
        if (method === 'DELETE') {
          status = 204;
          res.writeHead(204, {
            'mcp-protocol-version': negotiatedProto,
            'x-content-type-options': 'nosniff',
            'x-frame-options': 'DENY'
          });
          res.end();
          return;
        }
        if (method !== 'POST') {
          respond(405, { error: { code: 'method_not_allowed', message: `Desteklenmeyen yontem: ${method} /mcp (izinli: POST, DELETE)` } }, { allow: 'POST, DELETE' });
          return;
        }
        const payload = await readJsonBody(req, { allowArray: true });
        const addr = server.address();
        const selfPort = (addr && typeof addr === 'object' && addr.port) || (config.controlPlane && config.controlPlane.port) || 28900;
        const mcpHandle = createMcpHandler({ baseUrl: `http://127.0.0.1:${selfPort}`, token: givenToken });
        const reqSid = sessionIdFromReq(req);
        const injectSid = (m) => {
          if (!reqSid || !m || typeof m !== 'object' || m.method !== 'tools/call') return m;
          const params = (m.params && typeof m.params === 'object') ? m.params : {};
          const meta = (params._meta && typeof params._meta === 'object') ? params._meta : {};
          if (meta['ai.opencode/sessionID']) return m;
          return { ...m, params: { ...params, _meta: { ...meta, 'ai.opencode/sessionID': reqSid } } };
        };
        if (Array.isArray(payload)) {
          if (payload.length === 0) {
            respond(400, { jsonrpc: '2.0', id: null, error: { code: -32600, message: 'bos JSON-RPC batch' } });
            return;
          }
          if (payload.length > 25) {
            respond(400, { jsonrpc: '2.0', id: null, error: { code: -32600, message: 'batch en fazla 25 istek icerebilir' } });
            return;
          }
          mcpRequestsTotal += payload.length;
          const results = [];
          let respProto = negotiatedProto;
          for (const item of payload) {
            const out = await mcpHandle(injectSid(item));
            if (out) {
              if (out.result && typeof out.result.protocolVersion === 'string') respProto = out.result.protocolVersion;
              results.push(out);
            }
          }
          if (results.length === 0) {
            status = 202;
            res.writeHead(202, { 'mcp-protocol-version': respProto, 'x-content-type-options': 'nosniff', 'x-frame-options': 'DENY' });
            res.end();
            return;
          }
          respond(200, results, { 'mcp-protocol-version': respProto });
          return;
        }
        mcpRequestsTotal += 1;
        const out = await mcpHandle(injectSid(payload));
        const respProto = (out && out.result && typeof out.result.protocolVersion === 'string') ? out.result.protocolVersion : negotiatedProto;
        if (!out) {
          status = 202;
          res.writeHead(202, { 'mcp-protocol-version': respProto, 'x-content-type-options': 'nosniff', 'x-frame-options': 'DENY' });
          res.end();
          return;
        }
        respond(200, out, { 'mcp-protocol-version': respProto });
        return;
      }

      // P2: Prometheus metrikleri (token korumali; read token yeter, GET).
      if (method === 'GET' && pathname === '/metrics') {
        const metricsText = await renderMetrics();
        status = 200;
        res.writeHead(200, {
          'content-type': 'text/plain; version=0.0.4; charset=utf-8',
          'cache-control': 'no-store',
          'x-content-type-options': 'nosniff',
          'x-frame-options': 'DENY'
        });
        res.end(metricsText);
        return;
      }

      // Router
      let match = null;
      const allowedMethods = new Set();
      for (const r of routes) {
        const m = r.regex.exec(pathname);
        if (!m) continue;
        allowedMethods.add(r.method);
        if (r.method === method && !match) {
          match = { route: r, params: m.slice(1).map(safeDecodeSegment) };
        }
      }
      if (!match) {
        if (allowedMethods.size > 0) {
          const allow = [...allowedMethods].sort().join(', ');
          respond(405, { error: { code: 'method_not_allowed', message: `Desteklenmeyen yontem: ${method} ${pathname} (izinli: ${allow})` } }, { allow });
          return;
        }
        respond(404, { error: { code: 'not_found', message: `Endpoint bulunamadi: ${method} ${pathname}` } });
        return;
      }
      const result = await match.route.handler({ req, res, params: match.params, query: url.searchParams, auth: { scope: authScope, scopes: authScopes } });
      respond(result.status || 200, result.body, result.headers || {});
    } catch (err) {
      const code = err && err.status ? err.status : 500;
      if (code >= 500) logger?.error?.('istek hatasi', { requestId, error: err && err.message ? err.message : String(err), route: method + ' ' + pathname });
      if (!res.headersSent) {
        respond(code, {
          error: {
            code: (err && err.code) || (code === 400 ? 'bad_request' : 'internal_error'),
            message: code >= 500 ? 'Sunucu hatasi' : (err && err.message ? err.message : 'Hata')
          }
        });
      } else {
        status = code;
        try { res.end(); } catch { /* yok */ }
      }
    } finally {
      logger?.info?.('http', { requestId, method, path: pathname, status, ms: Date.now() - started });
    }
  });

  // Ince istemci soket hijyeni: yavas/asili baglantilara karsi makul zaman asimlari.
  server.headersTimeout = 15000;
  server.keepAliveTimeout = 5000;
  server.requestTimeout = 120000;

  return server;
}
