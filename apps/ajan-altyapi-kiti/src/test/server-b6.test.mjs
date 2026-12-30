import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import http from 'node:http';
import { fileURLToPath } from 'node:url';

import { createServer } from '../lib/server.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { StateStore } from '../lib/state.mjs';
import { nullLogger } from '../lib/logger.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { createMcpHandler, extractMcpSessionId } from '../lib/mcp-server.mjs';
import { runAcceptance, parseAcceptanceArgs, resolveAcceptanceConfig, ACCEPTANCE_STEP_IDS } from '../bin/acceptance.mjs';

const ACCEPTANCE_BIN = fileURLToPath(new URL('../bin/acceptance.mjs', import.meta.url));
const AJANCTL_BIN = fileURLToPath(new URL('../bin/ajanctl.mjs', import.meta.url));

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, timeoutMs = 5000, label = 'kosul') {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await fn()) return;
    await sleep(10);
  }
  throw new Error('zaman asimi: ' + label);
}

function runCli(file, args, envExtra = {}) {
  return new Promise((resolve, reject) => {
    execFile(process.execPath, [file, ...args], {
      encoding: 'utf8',
      env: { ...process.env, ...envExtra }
    }, (err, stdout, stderr) => {
      if (err && typeof err.code !== 'number') return reject(err);
      resolve({ code: err ? err.code : 0, stdout: String(stdout || ''), stderr: String(stderr || '') });
    });
  });
}

async function startServerB6(opts = {}) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b6-'));
  const logger = nullLogger();
  const store = new StateStore(path.join(dir, 'state.json'), { logger });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 100 });
  const limiter = new TokenBucketLimiter({ capacity: 1000, refillPerSec: 100 });
  const webhooks = new WebhookDispatcher({ targets: [], logger, state: store });
  const runner = opts.runner || (async (job) => {
    await sleep(20);
    return { result: 'ok:' + job.prompt };
  });
  const jobs = new JobQueue({
    state: store, runner, logger,
    fallbackRunner: opts.fallbackRunner || null,
    retries: opts.retries != null ? opts.retries : 0,
    onEvent: (e, p) => webhooks.deliver(e, p)
  });
  const adminToken = (opts.tokens && opts.tokens.admin) || 'admin-token-b6-0123456789abcdef';
  const server = createServer({
    config: {
      profile: 'test', machine: { label: 'TEST' }, opencode: { agent: 'operator' },
      controlPlane: { schedules: [], hooks: {} }
    },
    store, jobs, artifacts, knowledge, cache, limiter, logger,
    tokens: opts.tokens || { admin: adminToken },
    auditFile: path.join(dir, 'audit.jsonl'),
    probes: { collect: async () => ({ opencode: { ok: true } }) },
    webhooks, skills: { list: async () => [] },
    fallback: null, version: '2.0.0'
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;
  const auth = { authorization: `Bearer ${adminToken}`, 'content-type': 'application/json' };
  return {
    base, auth, adminToken, server, jobs, store, dir,
    stop: async () => { await jobs.waitIdle(3000); server.close(); server.closeAllConnections && server.closeAllConnections(); }
  };
}

async function auditRecords(t) {
  const res = await fetch(t.base + '/v1/audit?tail=200', { headers: t.auth });
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.equal(body.chain.ok, true, 'audit zinciri gecerli olmali: ' + JSON.stringify(body.chain));
  return body.records;
}

// ---------- M4: MCP _meta sessionID -> X-Session-Id (fake fetch) ----------

test('M4 MCP: tools/call _meta sessionID agentd cagrilarina X-Session-Id olarak gider', async () => {
  const calls = [];
  const job = { id: 'job_mcp_b6', status: 'completed', result: 'bitti', createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(), startedAt: new Date().toISOString(), finishedAt: new Date().toISOString() };
  const respond = (status, obj) => ({ status, ok: status >= 200 && status < 300, text: async () => JSON.stringify(obj) });
  const fetchFn = async (url, opts = {}) => {
    const u = new URL(url);
    calls.push({ method: opts.method || 'GET', path: u.pathname, headers: { ...(opts.headers || {}) } });
    if (u.pathname === '/v1/status') return respond(200, { ok: true });
    if (u.pathname === '/v1/ask') return respond(200, { ok: true, text: 'cevap', model: 'm' });
    if (u.pathname === '/v1/jobs' && (opts.method || 'GET') === 'POST') return respond(202, { job: { ...job, status: 'queued' }, duplicate: false });
    if (u.pathname === '/v1/jobs/' + job.id) return respond(200, { job });
    if (u.pathname === '/v1/search') return respond(200, { results: [] });
    if (u.pathname === '/v1/jobs') return respond(200, { jobs: [job] });
    return respond(404, { error: 'stub 404' });
  };
  const handle = createMcpHandler({ baseUrl: 'http://agentd.test', token: 'mcp-tok-b6', fetchFn });
  const SID = 'ses_b6abc123';
  const meta = { _meta: { 'ai.opencode/sessionID': SID } };
  const call = (id, name, args, extra = {}) => handle({ jsonrpc: '2.0', id, method: 'tools/call', params: { name, arguments: args, ...extra } });

  await call(1, 'status', {}, meta);
  await call(2, 'ask', { prompt: 'merhaba' }, meta);
  const created = await call(3, 'ask', { prompt: 'arka plan isi', wait: false }, meta);
  const createdPayload = JSON.parse(created.result.content[0].text);
  assert.equal(createdPayload.taskId, job.id);
  await call(4, 'tasks_get', { taskId: job.id }, meta);
  await call(5, 'artifacts_search', { query: 'rapor' }, meta);
  await call(6, 'jobs_list', { limit: 5 }, meta);

  assert.equal(calls.length, 6, JSON.stringify(calls));
  for (const c of calls) {
    assert.equal(c.headers['x-session-id'], SID, c.method + ' ' + c.path + ' session header tasimali');
    assert.equal(c.headers.authorization, 'Bearer mcp-tok-b6');
  }

  // _meta yoksa header eklenmez; onceki cagrinin sessionID'si sizmaz.
  calls.length = 0;
  await call(7, 'status', {});
  assert.equal(calls.length, 1);
  assert.equal('x-session-id' in calls[0].headers, false);

  // Bos/beyaz sessionID de header uretmez.
  calls.length = 0;
  await call(8, 'status', {}, { _meta: { 'ai.opencode/sessionID': '   ' } });
  assert.equal('x-session-id' in calls[0].headers, false);
});

test('M4 MCP: extractMcpSessionId yalniz temiz deger kabul eder', () => {
  assert.equal(extractMcpSessionId({ _meta: { 'ai.opencode/sessionID': ' ses_x1 ' } }), 'ses_x1');
  assert.equal(extractMcpSessionId({ _meta: { 'ai.opencode/sessionID': 42 } }), '42');
  assert.equal(extractMcpSessionId({ _meta: { 'ai.opencode/sessionID': '' } }), '');
  assert.equal(extractMcpSessionId({ _meta: { 'ai.opencode/sessionID': 'ses\r\nx-inject' } }), '');
  assert.equal(extractMcpSessionId({ _meta: { 'ai.opencode/sessionID': { id: 1 } } }), '');
  assert.equal(extractMcpSessionId({}), '');
  assert.equal(extractMcpSessionId(null), '');
});

// ---------- M4 server: audit detail.sessionId + V4 durationMs ----------

test('M4 server: X-Session-Id audit detailine yazilir (yoksa alan yok); durationMs turetilir', async () => {
  const t = await startServerB6({});
  try {
    // Oturumlu job: MCP katmani da bu basligi set eder.
    const r1 = await fetch(t.base + '/v1/jobs', {
      method: 'POST',
      headers: { ...t.auth, 'x-session-id': 'ses_server1' },
      body: JSON.stringify({ prompt: 'oturumlu is' })
    });
    assert.equal(r1.status, 202);
    const job1 = (await r1.json()).job;
    assert.equal('durationMs' in job1, true, 'create yanitinda durationMs alani olmali');
    assert.equal(job1.durationMs, null, 'henuz baslamamis isin suresi null olmali');
    await t.jobs.waitIdle(3000);

    // Oturumsuz job.
    const r2 = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'oturumsuz is' }) });
    assert.equal(r2.status, 202);
    const job2 = (await r2.json()).job;
    await t.jobs.waitIdle(3000);

    const records = await auditRecords(t);
    const rec1 = records.find((r) => r.event === 'job.completed' && r.detail && r.detail.jobId === job1.id);
    assert.ok(rec1, 'job1 completed audit kaydi olmali: ' + JSON.stringify(records));
    assert.equal(rec1.detail.sessionId, 'ses_server1');
    const rec2 = records.find((r) => r.event === 'job.completed' && r.detail && r.detail.jobId === job2.id);
    assert.ok(rec2, 'job2 completed audit kaydi olmali');
    assert.equal('sessionId' in rec2.detail, false, 'baslik yoksa sessionId alani eklenmemeli');

    // Tamamlanan islerin durationMs'i sayisal ve started<=finished farki.
    const got1 = (await (await fetch(t.base + '/v1/jobs/' + job1.id, { headers: t.auth })).json()).job;
    assert.equal(typeof got1.durationMs, 'number');
    assert.ok(got1.durationMs >= 0);
    assert.equal(got1.durationMs, Date.parse(got1.finishedAt) - Date.parse(got1.startedAt));
    const list = (await (await fetch(t.base + '/v1/jobs?limit=10', { headers: t.auth })).json()).jobs;
    const listed1 = list.find((j) => j.id === job1.id);
    assert.equal(listed1.durationMs, got1.durationMs, 'listede de ayni turetilmis durationMs donmeli');

    // Sabit timestamps: turetim birebir farki vermeli (state'e yazilmadan).
    t.store.data.jobs.job_fixed = {
      id: 'job_fixed', prompt: 'sabit', agent: 'operator', kind: 'text', status: 'completed',
      createdAt: '2026-12-21T00:00:00.000Z', startedAt: '2026-12-21T00:00:02.000Z',
      finishedAt: '2026-12-21T00:00:03.500Z', updatedAt: '2026-12-21T00:00:03.500Z',
      result: 'ok', error: null, errorCode: null, artifactId: null, fallback: null
    };
    const fixed = (await (await fetch(t.base + '/v1/jobs/job_fixed', { headers: t.auth })).json()).job;
    assert.equal(fixed.durationMs, 1500);
    assert.equal('durationMs' in t.store.data.jobs.job_fixed, false, 'durationMs state kaydina yazilmamali (turetilmis alan)');

    // Dogrudan audit olayi (admin/kill) da baslikli gelirse sessionId tasir.
    const kill = await fetch(t.base + '/v1/admin/kill', {
      method: 'POST', headers: { ...t.auth, 'x-session-id': 'ses_kill1' }, body: JSON.stringify({})
    });
    assert.equal(kill.status, 200);
    const afterKill = await auditRecords(t);
    const killRec = [...afterKill].reverse().find((r) => r.event === 'admin.kill');
    assert.ok(killRec, 'admin.kill audit kaydi olmali');
    assert.equal(killRec.detail.sessionId, 'ses_kill1');
  } finally { await t.stop(); }
});

test('V4: /v1/status fallbackRate (0 bos, 0.5 karisik) ve kosan iste canli durationMs', async () => {
  let releaseGate;
  const gate = new Promise((r) => { releaseGate = r; });
  const t = await startServerB6({
    retries: 0,
    runner: async (job) => {
      if (job.prompt === 'yedek-is') throw new Error('connect ECONNREFUSED 127.0.0.1:28901');
      if (job.prompt === 'yavas-is') { await gate; return { result: 'yavas bitti' }; }
      return { result: 'ok:' + job.prompt };
    },
    fallbackRunner: async () => ({ result: 'yedekle bitti', fallback: 'openrouter', model: 'm' })
  });
  try {
    const s0 = (await (await fetch(t.base + '/v1/status', { headers: t.auth })).json());
    assert.equal(s0.jobs.total, 0);
    assert.equal(s0.jobs.fallbackRate, 0, 'hic is yokken fallbackRate 0 olmali');

    const fbRes = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'yedek-is' }) });
    assert.equal(fbRes.status, 202);
    const fbJob = (await fbRes.json()).job;
    await t.jobs.waitIdle(3000);
    const fbDone = t.jobs.get(fbJob.id);
    assert.equal(fbDone.status, 'completed');
    assert.ok(fbDone.fallback, 'yedek isi fallback isaretli olmali');
    const fbHttp = (await (await fetch(t.base + '/v1/jobs/' + fbJob.id, { headers: t.auth })).json()).job;
    assert.equal(typeof fbHttp.durationMs, 'number');

    const okRes = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'normal-is' }) });
    assert.equal(okRes.status, 202);
    await t.jobs.waitIdle(3000);

    const s1 = (await (await fetch(t.base + '/v1/status', { headers: t.auth })).json());
    assert.equal(s1.jobs.total, 2);
    assert.equal(s1.jobs.fallback, 1);
    assert.equal(s1.jobs.fallbackRate, 0.5);

    // Kosan is: canli durationMs >= 0 sayisal doner.
    const slowRes = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'yavas-is' }) });
    assert.equal(slowRes.status, 202);
    const slowJob = (await slowRes.json()).job;
    await waitFor(() => t.jobs.get(slowJob.id) && t.jobs.get(slowJob.id).status === 'running', 3000, 'yavas is running');
    const runningHttp = (await (await fetch(t.base + '/v1/jobs/' + slowJob.id, { headers: t.auth })).json()).job;
    assert.equal(typeof runningHttp.durationMs, 'number', 'kosan isin canli durationMs olmali');
    assert.ok(runningHttp.durationMs >= 0);
    releaseGate();
    await t.jobs.waitIdle(3000);
    const doneSlow = (await (await fetch(t.base + '/v1/jobs/' + slowJob.id, { headers: t.auth })).json()).job;
    assert.equal(doneSlow.status, 'completed');
    assert.equal(doneSlow.durationMs, Date.parse(doneSlow.finishedAt) - Date.parse(doneSlow.startedAt));
  } finally {
    try { releaseGate(); } catch { /* yok */ }
    await t.stop();
  }
});

test('M4 e2e: MCP ask(wait=false) _meta oturumu gercek server auditinde gorunur', async () => {
  const t = await startServerB6({});
  try {
    const handle = createMcpHandler({ baseUrl: t.base, token: t.adminToken });
    const res = await handle({
      jsonrpc: '2.0', id: 1, method: 'tools/call',
      params: {
        name: 'ask', arguments: { prompt: 'mcp e2e isi', wait: false },
        _meta: { 'ai.opencode/sessionID': 'ses_e2e42' }
      }
    });
    const payload = JSON.parse(res.result.content[0].text);
    assert.ok(payload.taskId, 'taskId donmeli: ' + JSON.stringify(payload));
    await t.jobs.waitIdle(3000);
    const records = await auditRecords(t);
    const rec = records.find((r) => r.event === 'job.completed' && r.detail && r.detail.jobId === payload.taskId);
    assert.ok(rec, 'MCP isinin completed audit kaydi olmali');
    assert.equal(rec.detail.sessionId, 'ses_e2e42');
  } finally { await t.stop(); }
});

// ---------- B6 acceptance: mock kosumlar + argumanlar ----------

function makeAcceptanceMock({ chainOk = true, jobStatus = 'completed' } = {}) {
  const calls = [];
  const respond = (status, body) => {
    const text = typeof body === 'string' ? body : JSON.stringify(body);
    return { status, ok: status >= 200 && status < 300, text: async () => text };
  };
  const fetchFn = async (url, opts = {}) => {
    const u = new URL(url);
    const method = opts.method || 'GET';
    calls.push({ method, path: u.pathname, auth: (opts.headers && opts.headers.authorization) || '' });
    if (u.pathname === '/health') return respond(200, { ok: true, service: 'ajan-agentd', version: '2.0.0' });
    if (u.pathname === '/v1/status') return respond(200, { ok: true, jobs: { total: 3 } });
    if (u.pathname === '/openapi.json') return respond(200, { openapi: '3.1.0', paths: { '/health': {}, '/v1/jobs': {} } });
    if (u.pathname === '/metrics') return respond(200, '# HELP ajan_jobs_total x\n# TYPE ajan_jobs_total gauge\najan_jobs_total 3\n');
    if (u.pathname === '/v1/audit') {
      return chainOk
        ? respond(200, { ok: true, total: 5, chain: { ok: true, valid: true, count: 5, brokenAt: null } })
        : respond(200, { ok: true, total: 5, chain: { ok: false, valid: false, count: 5, brokenAt: { reason: 'hash_mismatch' } } });
    }
    if (u.pathname === '/v1/jobs' && method === 'POST') return respond(202, { job: { id: 'job_acc1', status: 'queued' }, duplicate: false });
    if (u.pathname === '/v1/jobs/job_acc1') {
      return respond(200, { job: { id: 'job_acc1', status: jobStatus, durationMs: 12, result: 'ok', errorCode: null } });
    }
    if (u.pathname === '/v1/admin/kill' && method === 'POST') return respond(200, { ok: true, cancelled: 0, stopRequested: 0 });
    return respond(404, { error: 'stub 404' });
  };
  return { calls, fetchFn };
}

test('acceptance: tum adimlar PASS, sira ve token kapsamleri dogru', async () => {
  const m = makeAcceptanceMock({});
  const summary = await runAcceptance({
    baseUrl: 'http://agentd.test', readToken: 'read-tok-b6', adminToken: 'admin-tok-b6',
    fetchFn: m.fetchFn, sleepFn: async () => {}
  });
  assert.equal(summary.ok, true, JSON.stringify(summary));
  assert.deepEqual(summary.steps.map((s) => s.id), ACCEPTANCE_STEP_IDS);
  assert.ok(summary.steps.every((s) => s.status === 'PASS'), JSON.stringify(summary.steps));
  assert.deepEqual(summary.counts, { pass: 7, fail: 0, skip: 0 });
  // Token sizintisi yok.
  const out = JSON.stringify(summary);
  assert.ok(!out.includes('read-tok-b6') && !out.includes('admin-tok-b6'));

  const at = (path, method) => m.calls.find((c) => c.path === path && (!method || c.method === method));
  assert.equal(at('/health').auth, '', 'health tokensiz olmali');
  assert.equal(at('/v1/status').auth, 'Bearer read-tok-b6', 'status read token kullanmali');
  assert.equal(at('/openapi.json').auth, 'Bearer read-tok-b6');
  assert.equal(at('/metrics').auth, 'Bearer read-tok-b6');
  assert.equal(at('/v1/audit').auth, 'Bearer admin-tok-b6', 'audit admin token kullanmali');
  assert.equal(at('/v1/jobs', 'POST').auth, 'Bearer admin-tok-b6');
  assert.equal(at('/v1/jobs/job_acc1').auth, 'Bearer admin-tok-b6');
  assert.equal(m.calls.filter((c) => c.path === '/v1/admin/kill').length, 2, 'kill smoke idempotent iki cagri yapmali');

  const jobStep = summary.steps.find((s) => s.id === 'job');
  assert.match(jobStep.detail, /completed/);
});

test('acceptance: --skip-job job adimini SKIP yapar ve is olusturmaz; bozuk audit zinciri FAIL olur', async () => {
  const m1 = makeAcceptanceMock({});
  const skipped = await runAcceptance({
    baseUrl: 'http://agentd.test', readToken: 'r', adminToken: 'a',
    fetchFn: m1.fetchFn, skipJob: true, sleepFn: async () => {}
  });
  assert.equal(skipped.ok, true, JSON.stringify(skipped));
  assert.equal(skipped.steps.find((s) => s.id === 'job').status, 'SKIP');
  assert.equal(m1.calls.filter((c) => c.path === '/v1/jobs' && c.method === 'POST').length, 0);
  assert.deepEqual(skipped.counts, { pass: 6, fail: 0, skip: 1 });

  const m2 = makeAcceptanceMock({ chainOk: false });
  const broken = await runAcceptance({
    baseUrl: 'http://agentd.test', readToken: 'r', adminToken: 'a',
    fetchFn: m2.fetchFn, sleepFn: async () => {}
  });
  assert.equal(broken.ok, false);
  const auditStep = broken.steps.find((s) => s.id === 'audit');
  assert.equal(auditStep.status, 'FAIL');
  assert.match(auditStep.detail, /hash_mismatch/);
  assert.deepEqual(broken.counts, { pass: 6, fail: 1, skip: 0 });
});

test('acceptance: agentd erisilemezse health FAIL, kalanlar SKIP, ok=false', async () => {
  const fetchFn = async () => { throw new Error('connect ECONNREFUSED 127.0.0.1:28900'); };
  const summary = await runAcceptance({ baseUrl: 'http://agentd.test', readToken: 'r', adminToken: 'a', fetchFn });
  assert.equal(summary.ok, false);
  assert.equal(summary.steps[0].id, 'health');
  assert.equal(summary.steps[0].status, 'FAIL');
  assert.match(summary.steps[0].detail, /erisilemez/);
  assert.ok(summary.steps.slice(1).every((s) => s.status === 'SKIP'));
  assert.deepEqual(summary.counts, { pass: 0, fail: 1, skip: 6 });
});

test('acceptance: bitmeyen job zaman asiminda FAIL olur', async () => {
  const m = makeAcceptanceMock({ jobStatus: 'running' });
  const summary = await runAcceptance({
    baseUrl: 'http://agentd.test', readToken: 'r', adminToken: 'a',
    fetchFn: m.fetchFn, jobTimeoutMs: 120, pollMs: 10
  });
  assert.equal(summary.ok, false);
  const jobStep = summary.steps.find((s) => s.id === 'job');
  assert.equal(jobStep.status, 'FAIL');
  assert.match(jobStep.detail, /zaman asimi/);
});

test('acceptance: parseAcceptanceArgs + resolveAcceptanceConfig token/url cozumu (status deseni)', async () => {
  const flags = parseAcceptanceArgs(['--skip-job', '--url', 'http://127.0.0.1:28900', '--job-timeout-ms', '5000', '--timeout-ms=3000']);
  assert.equal(flags['skip-job'], true);
  assert.equal(flags.url, 'http://127.0.0.1:28900');
  assert.equal(flags['job-timeout-ms'], '5000');
  assert.equal(flags['timeout-ms'], '3000');
  assert.throws(() => parseAcceptanceArgs(['--bogus']), /bilinmeyen secenek/);
  assert.throws(() => parseAcceptanceArgs(['--url']), /deger gerekli/);
  assert.throws(() => parseAcceptanceArgs(['konum']), /konum argumani/);

  const localBase = path.join(os.tmpdir(), 'la-b6-test');
  const readFileFn = async (file) => {
    const f = String(file);
    if (f.includes(path.join('rendered', 'work', 'runtime', 'settings.json'))) {
      return JSON.stringify({ controlPlane: { port: 29001 }, agentRootName: 'AjanTestRoot' });
    }
    if (f.endsWith(path.join('secrets', 'control-token.txt'))) return 'admin-file-token\n';
    if (f.endsWith(path.join('secrets', 'agent-token.txt'))) return 'read-file-token\n';
    throw new Error('ENOENT ' + f);
  };
  const cfg = await resolveAcceptanceConfig({ flags: {}, env: { LOCALAPPDATA: localBase }, readFileFn });
  assert.equal(cfg.baseUrl, 'http://127.0.0.1:29001', 'port settings uzerinden gelmeli');
  assert.equal(cfg.adminToken, 'admin-file-token', 'admin control-token.txt dosyasindan gelmeli');
  assert.equal(cfg.readToken, 'read-file-token', 'read agent-token.txt dosyasindan gelmeli');

  const cfgEnv = await resolveAcceptanceConfig({
    flags: {}, env: { LOCALAPPDATA: localBase, AJAN_TOKEN: 'env-admin-token' }, readFileFn
  });
  assert.equal(cfgEnv.adminToken, 'env-admin-token', 'env token dosyadan oncelikli olmali');
});

test('acceptance erisilemez yol: CLI ve ajanctl acceptance exit 1 + JSON ozet basar (canli agentd yok)', async () => {
  // Kapali port bul: gecici sunucuyu dinleyip hemen kapat.
  const port = await new Promise((resolve, reject) => {
    const srv = http.createServer(() => {});
    srv.once('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const p = srv.address().port;
      srv.close(() => resolve(p));
    });
  });
  const url = `http://127.0.0.1:${port}`;
  const envExtra = { AJAN_TOKEN: 'dummy-admin', AJAN_ADMIN_TOKEN: 'dummy-admin', AJAN_READ_TOKEN: 'dummy-read' };

  const direct = await runCli(ACCEPTANCE_BIN, ['--url', url, '--timeout-ms', '2000', '--skip-job'], envExtra);
  assert.equal(direct.code, 1, direct.stdout + direct.stderr);
  const summary = JSON.parse(direct.stdout);
  assert.equal(summary.ok, false);
  assert.equal(summary.steps[0].id, 'health');
  assert.equal(summary.steps[0].status, 'FAIL');
  assert.match(summary.steps[0].detail, /erisilemez/);
  assert.ok(summary.steps.slice(1).every((s) => s.status === 'SKIP'));

  const viaCtl = await runCli(AJANCTL_BIN, ['acceptance', '--url', url, '--timeout-ms', '2000', '--skip-job'], envExtra);
  assert.equal(viaCtl.code, 1, viaCtl.stdout + viaCtl.stderr);
  const ctlSummary = JSON.parse(viaCtl.stdout);
  assert.equal(ctlSummary.ok, false);
  assert.equal(ctlSummary.steps[0].status, 'FAIL');
});
