import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

import { createServer } from '../lib/server.mjs';
import { buildOpenAPI } from '../lib/openapi.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { nullLogger } from '../lib/logger.mjs';

async function startTestServer(opts = {}) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b4b6-'));
  const reportsDir = path.join(dir, 'reports');
  await fs.mkdir(reportsDir, { recursive: true });

  const token = (opts.tokens && opts.tokens.admin) || 'test-token-0123456789abcdef';
  const logger = nullLogger();
  const store = new StateStore(path.join(dir, 'state.json'), { logger });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts); await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 100 });
  const limiter = new TokenBucketLimiter({ capacity: 1000, refillPerSec: 100 });
  const webhooks = new WebhookDispatcher({ targets: [], logger, state: store });
  const runner = async (job) => {
    const meta = await artifacts.save({ title: job.title || 'job', content: 'sonuc: ' + job.prompt, tags: ['job'], kind: 'job-result', actor: 'agentd' });
    await knowledge.rebuild();
    return { result: 'sonuc: ' + job.prompt, artifactId: meta.id };
  };
  const jobs = new JobQueue({ state: store, runner, logger, onEvent: (e, p) => webhooks.deliver(e, p) });
  const config = {
    profile: 'test', machine: { label: 'TEST' }, opencode: { agent: 'operator', port: 28894 },
    paths: { reportDir: reportsDir },
    controlPlane: { schedules: [], hooks: {} }
  };
  const fakeFallback = 'fallback' in opts ? opts.fallback : {
    enabled: true, hasKey: true,
    status: () => ({ enabled: true, provider: 'openrouter', model: 'meta/muse-ember-1.1', keyPresent: true }),
    chat: async ({ user }) => ({ text: 'yedek cevap: ' + user, model: 'meta/muse-ember-1.1', usage: { total_tokens: 10 }, finishReason: 'stop' })
  };
  const server = createServer({
    config, store, jobs, artifacts, knowledge, cache, limiter, logger, token,
    tokens: opts.tokens || undefined,
    artifactRoots: opts.artifactRoots || undefined,
    probes: { collect: async () => ({ opencode: { ok: true } }) },
    webhooks, skills: { list: async () => [] },
    fallback: fakeFallback,
    version: '2.0.0'
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;
  const auth = { authorization: `Bearer ${token}`, 'content-type': 'application/json' };
  return {
    base, auth, server, jobs, store, dir, reportsDir, cache,
    stop: async () => { await jobs.waitIdle(3000); server.close(); server.closeAllConnections && server.closeAllConnections(); }
  };
}

const EXPECTED_PATHS = [
  '/health', '/v1/status', '/v1/jobs', '/v1/jobs/{id}', '/v1/jobs/{id}/events',
  '/v1/artifacts', '/v1/artifacts/{id}', '/v1/ask', '/v1/skills', '/v1/search',
  '/v1/notify', '/v1/hooks/{name}', '/v1/schedules', '/v1/cache',
  '/v1/desktop-lock', '/v1/admin/kill', '/metrics', '/openapi.json'
];

test('openapi B4: buildOpenAPI paths + job create semasi', () => {
  const doc = buildOpenAPI({ profile: 'test', controlPlane: { port: 12345 } }, '2.0.0');
  assert.equal(doc.openapi, '3.1.0');
  assert.equal(doc.info.version, '2.0.0');
  assert.ok(doc.servers[0].url.includes('12345'));
  for (const p of EXPECTED_PATHS) assert.ok(doc.paths[p], 'eksik path: ' + p);

  assert.deepEqual(doc.paths['/health'].get.security, []);
  assert.equal(doc.components.securitySchemes.bearerAuth.scheme, 'bearer');

  const schemaRef = doc.paths['/v1/jobs'].post.requestBody.content['application/json'].schema.$ref;
  assert.ok(schemaRef && schemaRef.endsWith('/JobCreateRequest'), 'job create ref: ' + schemaRef);
  const jobCreate = doc.components.schemas.JobCreateRequest;
  assert.ok(jobCreate.required.includes('prompt'));
  assert.equal(jobCreate.properties.prompt.type, 'string');
  assert.deepEqual(jobCreate.properties.kind.enum, ['text', 'action']);
  assert.equal(jobCreate.properties.timeoutMs.minimum, 1000);
  assert.equal(jobCreate.properties.timeoutMs.maximum, 3600000);

  // Artifact path bicimi semada da tanimli olmali
  const art = doc.components.schemas.ArtifactCreateRequest;
  assert.ok(art.properties.path && art.properties.content && art.properties.title);
  // Ask semaforu dokumanda aniliyor
  assert.match(doc.paths['/v1/ask'].post.summary, /ask_busy/);
});

test('openapi B4: GET /openapi.json token korumali, read token ile okunur', async () => {
  const adminTok = 'admin-token-0123456789abcdef';
  const readTok = 'read-token-fedcba9876543210';
  const t = await startTestServer({ tokens: { admin: adminTok, read: readTok } });
  try {
    const noAuth = await fetch(t.base + '/openapi.json');
    assert.equal(noAuth.status, 401);

    const ok = await fetch(t.base + '/openapi.json', { headers: t.auth });
    assert.equal(ok.status, 200);
    const doc = await ok.json();
    assert.equal(doc.openapi, '3.1.0');
    assert.ok(doc.paths['/v1/jobs']);

    const readRes = await fetch(t.base + '/openapi.json', { headers: { authorization: `Bearer ${readTok}` } });
    assert.equal(readRes.status, 200);
    // token sizintisi yok
    assert.ok(!JSON.stringify(doc).includes(adminTok));
    assert.ok(!JSON.stringify(doc).includes(readTok));
  } finally { await t.stop(); }
});

test('ask B6: ayni anda en fazla 2 ask; ucuncu 503 ask_busy + Retry-After', async () => {
  let release; let started = 0;
  const gate = new Promise((r) => { release = r; });
  const fallback = {
    enabled: true, hasKey: true,
    status: () => ({ enabled: true, keyPresent: true, model: 'm' }),
    chat: async ({ user }) => { started++; await gate; return { text: 'ans:' + user, model: 'm', usage: null, finishReason: 'stop' }; }
  };
  const t = await startTestServer({ fallback });
  const pending = [];
  try {
    const ask = (prompt) => fetch(t.base + '/v1/ask', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt }) });
    pending.push(ask('bir'));
    pending.push(ask('iki'));
    for (let i = 0; i < 200 && started < 2; i++) await new Promise((r) => setTimeout(r, 10));
    assert.equal(started, 2);

    const third = await ask('uc');
    assert.equal(third.status, 503);
    const busy = await third.json();
    assert.equal(busy.error.code, 'ask_busy');
    assert.equal(third.headers.get('retry-after'), '5');

    release();
    const [r1, r2] = await Promise.all(pending.splice(0));
    assert.equal(r1.status, 200);
    assert.equal(r2.status, 200);
    assert.equal((await r1.json()).text, 'ans:bir');

    // Semafor bosaldi: yeni ask kabul edilir
    const again = await ask('ucuncu artik');
    assert.equal(again.status, 200);
  } finally {
    try { release(); } catch { /* yok */ }
    await Promise.allSettled(pending);
    await t.stop();
  }
});

test('artifacts B6: {path} allowlist ici kabul, kok disi 403, title dosya adindan', async () => {
  const t = await startTestServer({});
  try {
    const allowedDir = path.join(t.dir, 'allowed');
    await fs.mkdir(allowedDir, { recursive: true });
    const insideFile = path.join(allowedDir, 'rapor.md');
    await fs.writeFile(insideFile, '# Rapor\nicerik burda.\n', 'utf8');
    const reportFile = path.join(t.reportsDir, 'not.txt');
    await fs.writeFile(reportFile, 'rapor klasoru notu', 'utf8');
    const outsideFile = path.join(t.dir, 'gizli.txt');
    await fs.writeFile(outsideFile, 'kok disi gizli', 'utf8');

    // Explicit kok verilmedi ama config.paths.reportDir + ... kok sayilir;
    // ayrica bu testte allowedDir'i kok yapmak icin ikinci bir sunucu gerekmez:
    // allowedDir, t.dir altinda ama reportDir degil -> once 403 bekle, sonra
    // dogrudan reportDir altindaki dosyayi dene.
    const explicit403 = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: insideFile }) });
    assert.equal(explicit403.status, 403);
    assert.equal((await explicit403.json()).error.code, 'forbidden_path');

    const fromReport = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: reportFile }) });
    assert.equal(fromReport.status, 201);
    const repArt = (await fromReport.json()).artifact;
    assert.equal(repArt.title, 'not.txt', 'title dosya adindan alinmali');
    const readBack = await (await fetch(t.base + '/v1/artifacts/' + repArt.id, { headers: t.auth })).json();
    assert.match(readBack.artifact.content, /rapor klasoru notu/);

    const outside = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: outsideFile }) });
    assert.equal(outside.status, 403);

    const relative = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: 'rapor.md' }) });
    assert.equal(relative.status, 400);

    const missing = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: path.join(t.reportsDir, 'yok.md') }) });
    assert.equal(missing.status, 404);

    const titled = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: reportFile, title: 'Ozel Baslik' }) });
    assert.equal(titled.status, 201);
    assert.equal((await titled.json()).artifact.title, 'Ozel Baslik');
  } finally { await t.stop(); }

  // Explicit artifactRoots (agentd root/reportDir/skills gonderir): kok ici kabul, disi 403.
  const explicitRoot = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b6-root-'));
  const explicitFile = path.join(explicitRoot, 'disari.md');
  await fs.writeFile(explicitFile, 'explicit kok icerigi', 'utf8');
  const t3 = await startTestServer({ artifactRoots: [explicitRoot] });
  try {
    const okExplicit = await fetch(t3.base + '/v1/artifacts', { method: 'POST', headers: t3.auth, body: JSON.stringify({ path: explicitFile }) });
    assert.equal(okExplicit.status, 201);
    assert.equal((await okExplicit.json()).artifact.title, 'disari.md');

    const gizli = path.join(t3.dir, 'gizli.txt');
    await fs.writeFile(gizli, 'kok disi', 'utf8');
    const cross = await fetch(t3.base + '/v1/artifacts', { method: 'POST', headers: t3.auth, body: JSON.stringify({ path: gizli }) });
    assert.equal(cross.status, 403);
  } finally { await t3.stop(); }
});

test('metrics P2: Prometheus formati, token korumali (read yeter)', async () => {
  const adminTok = 'admin-token-0123456789abcdef';
  const readTok = 'read-token-fedcba9876543210';
  const t = await startTestServer({ tokens: { admin: adminTok, read: readTok } });
  try {
    const created = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'metrik isi' }) });
    assert.equal(created.status, 202);
    await t.jobs.waitIdle(3000);
    // cache sayaclarini calistir (status problari cache wrap kullanir)
    await fetch(t.base + '/v1/status', { headers: t.auth });
    await fetch(t.base + '/v1/status', { headers: t.auth });

    const noAuth = await fetch(t.base + '/metrics');
    assert.equal(noAuth.status, 401);

    const res = await fetch(t.base + '/metrics', { headers: { authorization: `Bearer ${readTok}` } });
    assert.equal(res.status, 200);
    assert.match(res.headers.get('content-type') || '', /text\/plain/);
    const body = await res.text();

    assert.match(body, /^ajan_jobs_total 1$/m);
    assert.match(body, /ajan_jobs_by_status\{status="completed"\} 1/);
    assert.match(body, /ajan_jobs_by_status\{status="queued"\} 0/);
    assert.match(body, /ajan_artifacts_total [1-9]\d*$/m);
    assert.match(body, /ajan_cache_hits \d+$/m);
    assert.match(body, /ajan_cache_misses \d+$/m);
    const up = body.match(/ajan_uptime_seconds ([\d.]+)/);
    assert.ok(up && Number(up[1]) >= 0, 'uptime: ' + (up && up[1]));
    assert.match(body, /ajan_fallback_active 1/);
    assert.ok(!body.includes(adminTok) && !body.includes(readTok));
  } finally { await t.stop(); }
});

test('metrics P2: fallback kapaliyken ajan_fallback_active 0', async () => {
  const t = await startTestServer({ fallback: null });
  try {
    const res = await fetch(t.base + '/metrics', { headers: t.auth });
    assert.equal(res.status, 200);
    assert.match(await res.text(), /ajan_fallback_active 0/);
  } finally { await t.stop(); }
});
