import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

import { createServer } from '../lib/server.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { nullLogger } from '../lib/logger.mjs';
import { DesktopLock } from '../lib/desktop-lock.mjs';

async function startTestServer(opts = {}) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-srv-'));
  await fs.mkdir(path.join(dir, 'skills', 'demo-skill'), { recursive: true });
  await fs.writeFile(path.join(dir, 'skills', 'demo-skill', 'SKILL.md'), '---\nname: Demo\ndescription: Deneme becerisi\n---\nGovde\n');

  const token = (opts.tokens && opts.tokens.admin) || 'test-token-0123456789abcdef';
  const logger = nullLogger();
  const store = new StateStore(path.join(dir, 'state.json'), { logger });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts); await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 100 });
  const limiter = new TokenBucketLimiter({ capacity: 1000, refillPerSec: 100 });
  const webhooks = new WebhookDispatcher({ targets: [], logger, state: store });
  const desktopLock = new DesktopLock(path.join(dir, 'state', 'desktop-lock.json'), { logger });
  const runner = opts.runner || (async (job) => {
    const meta = await artifacts.save({ title: job.title || 'job', content: 'sonuc: ' + job.prompt, tags: ['job'], kind: 'job-result', actor: 'agentd' });
    await knowledge.rebuild();
    return { result: 'sonuc: ' + job.prompt, artifactId: meta.id };
  });
  const jobs = new JobQueue({ state: store, runner, logger, onEvent: (e, p) => webhooks.deliver(e, p) });
  const config = {
    profile: 'test', machine: { label: 'TEST' }, opencode: { agent: 'operator', port: 28894 },
    controlPlane: {
      schedules: [{ id: 's1', at: '08:30', prompt: 'ozet' }],
      hooks: { rapor: { prompt: 'Rapor hazirla: {{konu}}', agent: 'operator', title: 'hook rapor' } }
    }
  };
  const fakeFallback = 'fallback' in opts ? opts.fallback : {
    enabled: true, hasKey: true,
    status: () => ({ enabled: true, provider: 'openrouter', model: 'meta/muse-ember-1.1', keyPresent: true }),
    chat: async ({ system, user }) => ({ text: 'yedek cevap: ' + user, model: 'meta/muse-ember-1.1', usage: { total_tokens: 10 }, finishReason: 'stop' })
  };
  const server = createServer({
    config, store, jobs, artifacts, knowledge, cache, limiter, logger, token,
    tokens: opts.tokens || undefined,
    desktopLock,
    probes: { collect: async () => ({ opencode: { ok: true, detail: 'HTTP 401' }, chrome: { ok: true } }) },
    webhooks, skills: { list: () => import('../lib/skills.mjs').then((m) => m.listSkills(path.join(dir, 'skills'))) },
    fallback: fakeFallback,
    version: '2.0.0'
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const base = `http://127.0.0.1:${port}`;
  const auth = { authorization: `Bearer ${token}`, 'content-type': 'application/json' };
  return { base, auth, server, jobs, store, desktopLock, dir, stop: async () => { await jobs.waitIdle(3000); server.close(); server.closeAllConnections && server.closeAllConnections(); } };
}

test('server: health, auth, 404, rate headers', async () => {
  const t = await startTestServer();
  try {
    const h = await fetch(t.base + '/health');
    assert.equal(h.status, 200);
    const hj = await h.json();
    assert.equal(hj.ok, true); assert.equal(hj.service, 'ajan-agentd'); assert.equal(hj.label, 'TEST');

    const noAuth = await fetch(t.base + '/v1/status');
    assert.equal(noAuth.status, 401);
    const bad = await noAuth.json();
    assert.equal(bad.error.code, 'unauthorized');

    const st = await fetch(t.base + '/v1/status', { headers: t.auth });
    assert.equal(st.status, 200);
    assert.equal(st.headers.get('x-request-id').startsWith('req_'), true);
    const sj = await st.json();
    assert.equal(sj.probes.opencode.ok, true);
    assert.equal(sj.ok, true);

    const nf = await fetch(t.base + '/v1/yok', { headers: t.auth });
    assert.equal(nf.status, 404);
  } finally { await t.stop(); }
});

test('server: jobs, idempotency, artifacts, search, skills, hooks, schedules', async () => {
  const t = await startTestServer();
  try {
    const r1 = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: { ...t.auth, 'idempotency-key': 'idem-1' }, body: JSON.stringify({ prompt: 'Chrome sekmelerini ozetle', title: 'ozet isi' }) });
    assert.equal(r1.status, 202);
    const j1 = (await r1.json()).job;
    const r2 = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: { ...t.auth, 'idempotency-key': 'idem-1' }, body: JSON.stringify({ prompt: 'Chrome sekmelerini ozetle' }) });
    assert.equal(r2.status, 200);
    assert.equal((await r2.json()).duplicate, true);

    await t.jobs.waitIdle(3000);
    const g = await (await fetch(t.base + '/v1/jobs/' + j1.id, { headers: t.auth })).json();
    assert.equal(g.job.status, 'completed');
    assert.match(g.job.result, /sonuc: Chrome/);
    assert.ok(g.job.artifactId);

    const bad = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: '' }) });
    assert.equal(bad.status, 400);

    const la = await (await fetch(t.base + '/v1/artifacts', { headers: t.auth })).json();
    assert.equal(la.artifacts.length, 1);
    const one = await (await fetch(t.base + '/v1/artifacts/' + g.job.artifactId, { headers: t.auth })).json();
    assert.match(one.artifact.content, /sonuc: Chrome/);

    // manuel artifact + arama
    const created = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ title: 'Umre Vize Notu', content: 'Pasaport ve asili sartlari', tags: ['umre'] }) });
    assert.equal(created.status, 201);
    const sr = await (await fetch(t.base + '/v1/search?q=' + encodeURIComponent('umre pasaport'), { headers: t.auth })).json();
    assert.ok(sr.results.length >= 1);
    assert.match(sr.results[0].title, /Umre/);

    const sk = await (await fetch(t.base + '/v1/skills', { headers: t.auth })).json();
    assert.equal(sk.skills[0].id, 'demo-skill');
    assert.equal(sk.skills[0].name, 'Demo');

    const hk = await fetch(t.base + '/v1/hooks/rapor', { method: 'POST', headers: t.auth, body: JSON.stringify({ konu: 'pazar arastirmasi' }) });
    assert.equal(hk.status, 202);
    const hkj = (await hk.json()).job;
    assert.equal(hkj.prompt, 'Rapor hazirla: pazar arastirmasi');
    assert.equal((await fetch(t.base + '/v1/hooks/yok', { method: 'POST', headers: t.auth, body: '{}' })).status, 404);

    const sc = await (await fetch(t.base + '/v1/schedules', { headers: t.auth })).json();
    assert.equal(sc.schedules[0].id, 's1');
    const nt = await fetch(t.base + '/v1/notify', { method: 'POST', headers: t.auth, body: JSON.stringify({ message: 'test' }) });
    assert.equal(nt.status, 200);
    const cs = await (await fetch(t.base + '/v1/cache', { headers: t.auth })).json();
    assert.ok(cs.cache.size >= 1);

    // yedek zeka: /v1/ask + status.fallback
    const stf = await (await fetch(t.base + '/v1/status', { headers: t.auth })).json();
    assert.equal(stf.fallback.model, 'meta/muse-ember-1.1');
    assert.equal(stf.fallback.keyPresent, true);
    const ask = await fetch(t.base + '/v1/ask', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'bunu ozetle', system: 'kisa' }) });
    assert.equal(ask.status, 200);
    const aj = await ask.json();
    assert.equal(aj.ok, true);
    assert.equal(aj.text, 'yedek cevap: bunu ozetle');
    assert.equal(aj.model, 'meta/muse-ember-1.1');
    const askBad = await fetch(t.base + '/v1/ask', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: '' }) });
    assert.equal(askBad.status, 400);
  } finally { await t.stop(); }
});

test('server: fallback yoksa /v1/ask 503 (yedek hazir degil)', async () => {
  const t = await startTestServer({ fallback: null });
  try {
    const r = await fetch(t.base + '/v1/ask', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'x' }) });
    assert.equal(r.status, 503);
    const j = await r.json();
    assert.equal(j.error.code, 'fallback_unavailable');
    const st = await (await fetch(t.base + '/v1/status', { headers: t.auth })).json();
    assert.equal(st.fallback, null);
  } finally { await t.stop(); }
});

test('server B8: read token GET okur, yazma 403; status auth token sizdirmez', async () => {
  const adminTok = 'admin-token-0123456789abcdef';
  const readTok = 'read-token-fedcba9876543210';
  const t = await startTestServer({ tokens: { admin: adminTok, read: readTok } });
  try {
    const readAuth = { authorization: `Bearer ${readTok}`, 'content-type': 'application/json' };
    const st = await fetch(t.base + '/v1/status', { headers: readAuth });
    assert.equal(st.status, 200);
    const sj = await st.json();
    assert.deepEqual(sj.auth.scopes, ['admin', 'read']);
    assert.equal(sj.auth.scope, 'read');
    assert.ok(!JSON.stringify(sj).includes(adminTok));
    assert.ok(!JSON.stringify(sj).includes(readTok));

    const post = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: readAuth, body: JSON.stringify({ prompt: 'yazma dene' }) });
    assert.equal(post.status, 403);
    assert.equal((await post.json()).error.code, 'forbidden');

    const del = await fetch(t.base + '/v1/jobs/herhangi', { method: 'DELETE', headers: readAuth });
    assert.equal(del.status, 403);

    const okPost = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'admin yazar', kind: 'action' }) });
    assert.equal(okPost.status, 202);
    assert.equal((await okPost.json()).job.kind, 'action');
    const badKind = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'x', kind: 'baska' }) });
    assert.equal(badKind.status, 400);
    await t.jobs.waitIdle(3000);
  } finally { await t.stop(); }
});

test('server B5: DELETE /v1/jobs/:id running iste cancelled yapar; SSE durum akisi', async () => {
  let release;
  const gate = new Promise((r) => { release = r; });
  const t = await startTestServer({
    runner: async (job) => { await gate; return { result: 'gecti:' + job.prompt }; }
  });
  try {
    const created = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'yavas is' }) });
    assert.equal(created.status, 202);
    const jobId = (await created.json()).job.id;
    for (let i = 0; i < 100; i++) {
      const g = await (await fetch(t.base + '/v1/jobs/' + jobId, { headers: t.auth })).json();
      if (g.job.status === 'running') break;
      await new Promise((r) => setTimeout(r, 10));
    }
    // SSE: ilk durum (running) aninda gelir
    const sse = await fetch(t.base + '/v1/jobs/' + jobId + '/events', { headers: t.auth });
    assert.equal(sse.status, 200);
    assert.match(sse.headers.get('content-type') || '', /text\/event-stream/);
    const reader = sse.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    const readUntil = async (needle) => {
      const deadline = Date.now() + 4000;
      while (!buf.includes(needle) && Date.now() < deadline) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
      }
      return buf;
    };
    await readUntil('"status":"running"');
    assert.ok(buf.startsWith(': connected'), 'SSE comment satiri ile baslamali: ' + buf.slice(0, 40));
    assert.ok(buf.includes('"status":"running"'));
    // DELETE running isaretler; sonuc gelince cancelled olur (SSE ile de gorulur)
    const del = await fetch(t.base + '/v1/jobs/' + jobId, { method: 'DELETE', headers: t.auth });
    assert.equal(del.status, 200);
    const dj = (await del.json()).job;
    assert.equal(dj.cancelRequested, true);
    release();
    await readUntil('"status":"cancelled"');
    assert.ok(buf.includes('"status":"cancelled"'), buf);
    const fin = await (await fetch(t.base + '/v1/jobs/' + jobId, { headers: t.auth })).json();
    assert.equal(fin.job.status, 'cancelled');
    // SSE yok olan job icin 404
    const nf = await fetch(t.base + '/v1/jobs/yok123/events', { headers: t.auth });
    assert.equal(nf.status, 404);
    const delNf = await fetch(t.base + '/v1/jobs/yok123', { method: 'DELETE', headers: t.auth });
    assert.equal(delNf.status, 404);
  } finally { try { release(); } catch { /* yok */ } await t.stop(); }
});

test('server B5: desktop-lock endpointleri acquire/status/release + 409', async () => {
  const t = await startTestServer();
  try {
    const g0 = await (await fetch(t.base + '/v1/desktop-lock', { headers: t.auth })).json();
    assert.equal(g0.lock.locked, false);
    const p1 = await fetch(t.base + '/v1/desktop-lock', { method: 'POST', headers: t.auth, body: JSON.stringify({ owner: 'oturum-1' }) });
    assert.equal(p1.status, 200);
    assert.equal((await p1.json()).lock.owner, 'oturum-1');
    const p2 = await fetch(t.base + '/v1/desktop-lock', { method: 'POST', headers: t.auth, body: JSON.stringify({ owner: 'oturum-2' }) });
    assert.equal(p2.status, 409);
    const g1 = await (await fetch(t.base + '/v1/desktop-lock', { headers: t.auth })).json();
    assert.equal(g1.lock.owner, 'oturum-1');
    const dWrong = await fetch(t.base + '/v1/desktop-lock', { method: 'DELETE', headers: t.auth, body: JSON.stringify({ owner: 'oturum-2' }) });
    assert.equal(dWrong.status, 409);
    const dOk = await fetch(t.base + '/v1/desktop-lock', { method: 'DELETE', headers: t.auth, body: JSON.stringify({ owner: 'oturum-1' }) });
    assert.equal(dOk.status, 200);
    assert.equal((await dOk.json()).released, true);
    const g2 = await (await fetch(t.base + '/v1/desktop-lock', { headers: t.auth })).json();
    assert.equal(g2.lock.locked, false);
    const bad = await fetch(t.base + '/v1/desktop-lock', { method: 'POST', headers: t.auth, body: JSON.stringify({}) });
    assert.equal(bad.status, 400);
  } finally { await t.stop(); }
});
