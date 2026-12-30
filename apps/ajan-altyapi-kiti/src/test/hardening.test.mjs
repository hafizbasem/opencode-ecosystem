import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';

import { createServer, SERVER_ENDPOINT_SPEC, isSensitiveArtifactPath } from '../lib/server.mjs';
import { buildOpenAPI } from '../lib/openapi.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { DesktopLock } from '../lib/desktop-lock.mjs';
import { DailyScheduler } from '../lib/scheduler.mjs';
import { Logger, nullLogger } from '../lib/logger.mjs';
import { AuditStore } from '../lib/audit.mjs';
import { redactString, redactUrl, redactValue } from '../lib/redact.mjs';
import { isDpapiBlob, readSecretFile, writeSecretFile } from '../lib/secrets.mjs';
import { validate, deepMerge } from '../lib/schema.mjs';
import { setPath, KIT_ROOT } from '../lib/config.mjs';
import { resolveNpmCmdShim } from '../agentd.mjs';

const AJANCTL = fileURLToPath(new URL('../bin/ajanctl.mjs', import.meta.url));
const PANEL_HTML = path.join(KIT_ROOT, 'src', 'ui', 'panel.html');

async function tmpDir(prefix = 'ajan-hard-') {
  return fs.mkdtemp(path.join(os.tmpdir(), prefix));
}

function runAjanctl(args, envExtra = {}) {
  return new Promise((resolve, reject) => {
    execFile(process.execPath, [AJANCTL, ...args], {
      encoding: 'utf8',
      env: { ...process.env, ...envExtra }
    }, (err, stdout, stderr) => {
      if (err && typeof err.code !== 'number') return reject(err);
      resolve({ code: err ? err.code : 0, stdout: String(stdout || ''), stderr: String(stderr || '') });
    });
  });
}

async function startHardServer(opts = {}) {
  const dir = await tmpDir('ajan-hard-srv-');
  const logger = nullLogger();
  const store = new StateStore(path.join(dir, 'state.json'), { logger });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 100 });
  const limiter = new TokenBucketLimiter({ capacity: 1000, refillPerSec: 100 });
  const webhooks = new WebhookDispatcher({ targets: [], logger, state: store });
  const desktopLock = new DesktopLock(path.join(dir, 'state', 'desktop-lock.json'), { logger });
  const runner = opts.runner || (async (job) => ({ result: 'ok:' + job.prompt }));
  const jobs = new JobQueue({ state: store, runner, logger, retries: 0, onEvent: (e, p) => webhooks.deliver(e, p) });
  const adminToken = 'hard-admin-token-0123456789abcdef';
  const server = createServer({
    config: {
      profile: 'test', machine: { label: 'TEST' }, opencode: { agent: 'operator' },
      paths: { reportDir: path.join(dir, 'reports') },
      controlPlane: {
        schedules: [],
        hooks: { rapor: { prompt: 'Rapor: {{konu}}', agent: 'operator', title: 'Rapor Hook' } }
      }
    },
    store, jobs, artifacts, knowledge, cache, limiter, logger,
    tokens: { admin: adminToken },
    desktopLock,
    artifactRoots: opts.artifactRoots || [path.join(dir, 'reports')],
    auditFile: path.join(dir, 'audit.jsonl'),
    panelFile: opts.panelFile ?? PANEL_HTML,
    probes: { collect: opts.probeFn || (async () => ({ opencode: { ok: true } })) },
    webhooks, skills: { list: async () => [] },
    fallback: opts.fallback ?? null,
    version: '2.0.0'
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  return {
    base: `http://127.0.0.1:${port}`,
    auth: { authorization: `Bearer ${adminToken}`, 'content-type': 'application/json' },
    dir, store, jobs, artifacts, knowledge, cache,
    stop: async () => { await jobs.waitIdle(3000); server.close(); server.closeAllConnections && server.closeAllConnections(); }
  };
}

// 1) OpenAPI <-> server.mjs tam rota paritesi sozlesme testi
test('contract: server.mjs uclari ile buildOpenAPI() birebir eslesir', () => {
  const doc = buildOpenAPI({ profile: 'work', controlPlane: { port: 28900 } }, '2.0.0');
  for (const ep of SERVER_ENDPOINT_SPEC) {
    const pathObj = doc.paths[ep.path];
    assert.ok(pathObj, `OpenAPI eksik path: ${ep.path}`);
    assert.ok(pathObj[ep.method.toLowerCase()], `OpenAPI eksik method: ${ep.method} ${ep.path}`);
  }
  assert.ok(doc.paths['/v1/artifacts/{id}'].delete, 'DELETE /v1/artifacts/{id} OpenAPIde olmali');
  assert.ok(doc.paths['/v1/audit'].get, 'GET /v1/audit OpenAPIde olmali');
  assert.ok(doc.components.schemas.Job.properties.durationMs, 'Job.durationMs semada olmali');
  assert.ok(doc.components.schemas.JobCounts.properties.circuit, 'JobCounts.circuit semada olmali');
});

// 2) Artifact {path} hassas yol reddi + 1 MB boyut siniri + arama onbellegi temizligi
test('security: POST /v1/artifacts hassas dosyalari (secrets/.env/audit) ve >1MB dosyalari reddeder; arama cache temizlenir', async () => {
  const dir = await tmpDir('ajan-art-sec-');
  const secretsDir = path.join(dir, 'secrets');
  const auditDir = path.join(dir, 'audit');
  await fs.mkdir(secretsDir, { recursive: true });
  await fs.mkdir(auditDir, { recursive: true });
  const tokFile = path.join(secretsDir, 'control-token.txt');
  const envFile = path.join(dir, '.env');
  const auditFile = path.join(auditDir, 'audit.jsonl');
  const hugeFile = path.join(dir, 'dev-dosya.txt');
  const okFile = path.join(dir, 'normal-rapor.md');
  await fs.writeFile(tokFile, 'super-secret-token-1234567890', 'utf8');
  await fs.writeFile(envFile, 'OPENROUTER_API_KEY=sk-or-v1-secret', 'utf8');
  await fs.writeFile(auditFile, '{"seq":1}\n', 'utf8');
  await fs.writeFile(hugeFile, 'x'.repeat(1024 * 1024 + 64), 'utf8');
  await fs.writeFile(okFile, 'Anadolu ekspres bilet raporu', 'utf8');

  assert.equal(isSensitiveArtifactPath(tokFile), true);
  assert.equal(isSensitiveArtifactPath(envFile), true);
  assert.equal(isSensitiveArtifactPath(auditFile), true);
  assert.equal(isSensitiveArtifactPath(okFile), false);

  let probeCalls = 0;
  // Bilerek ust klasoru (dir) allowlist'e veriyoruz: savunma derinligi yine de secrets/.env/audit'i reddetmeli!
  const t = await startHardServer({
    artifactRoots: [dir],
    probeFn: async () => { probeCalls++; return { opencode: { ok: true } }; }
  });
  try {
    for (const badPath of [tokFile, envFile, auditFile]) {
      const r = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: badPath }) });
      assert.equal(r.status, 403, `hassas yol 403 donmeli: ${badPath}`);
      assert.equal((await r.json()).error.code, 'forbidden_path');
    }
    const big = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: hugeFile }) });
    assert.equal(big.status, 413);
    assert.equal((await big.json()).error.code, 'payload_too_large');

    // Once probes cache'ini ve bos arama cache'ini doldur.
    await fetch(t.base + '/v1/status', { headers: t.auth });
    const sBefore = await (await fetch(t.base + '/v1/search?q=anadolu', { headers: t.auth })).json();
    assert.equal(sBefore.results.length, 0);

    // Yeni artifact eklenince search cache hemen temizlenmeli, probes cache bozulmamali!
    const created = await fetch(t.base + '/v1/artifacts', { method: 'POST', headers: t.auth, body: JSON.stringify({ path: okFile }) });
    assert.equal(created.status, 201);
    const sAfter = await (await fetch(t.base + '/v1/search?q=anadolu', { headers: t.auth })).json();
    assert.equal(sAfter.results.length, 1);
    assert.ok(sAfter.results[0].snippet.includes('Anadolu'));

    await fetch(t.base + '/v1/status', { headers: t.auth });
    assert.equal(probeCalls, 1, 'artifact ekleme probes cacheini silmemeli');
  } finally { await t.stop(); }
});

// 3) E6 sir maskeleme (redact, Logger seviye + maskeleme, AuditStore maskeleme, Webhook URL maskeleme)
test('security E6: sir maskeleme log, audit ve webhook gecmisinde token/anahtar/URL sizdirmaz', async () => {
  assert.equal(redactString('Authorization: Bearer superSecretToken123456'), 'Authorization: Bearer [REDACTED]');
  assert.equal(redactString('key=sk-or-v1-<REDACTED_OPENROUTER_KEY>'), 'key=[REDACTED]');
  assert.equal(redactString('connect ECONNREFUSED 127.0.0.1'), 'connect ECONNREFUSED 127.0.0.1');
  assert.equal(redactUrl('https://api.telegram.org/bot123456:ABCdefGHIjklMNOpqrSTUvwx/sendMessage'), 'https://api.telegram.org/bot[REDACTED]/sendMessage');
  assert.equal(redactUrl('https://ntfy.sh/topic?token=mySecret999&title=hi'), 'https://ntfy.sh/topic?token=%5BREDACTED%5D&title=hi');

  // Circular obje guvenligi
  const circ = { ok: true, apiKey: 'sk-test-1234567890abcdef' };
  circ.self = circ;
  const red = redactValue(circ);
  assert.equal(red.apiKey, '[REDACTED]');
  assert.equal(red.self, '[Circular]');

  const dir = await tmpDir('ajan-redact-');
  const logFile = path.join(dir, 'agentd.jsonl');
  const logger = new Logger({ file: logFile, console: false, level: 'warn' });
  logger.info('bu yazilmamali');
  logger.warn('hatali cagri Bearer secretTok9876543210', { apiKey: 'sk-<REDACTED_API_KEY>', url: 'https://u:p@ex.com/?token=abc' });
  await logger.flush();
  const logRaw = await fs.readFile(logFile, 'utf8');
  assert.ok(!logRaw.includes('bu yazilmamali'), 'level=warn iken info yazilmamali');
  assert.ok(!logRaw.includes('secretTok9876543210'));
  assert.ok(!logRaw.includes('sk-<REDACTED_API_KEY>'));
  assert.ok(!logRaw.includes(':p@'));
  assert.ok(logRaw.includes('[REDACTED]'));

  const auditFile = path.join(dir, 'audit.jsonl');
  const audit = new AuditStore({ file: auditFile, logger: nullLogger() });
  await audit.append('test.ev', 'admin', { note: 'Bearer tokLeak1234567890' });
  const rawAudit = await fs.readFile(auditFile, 'utf8');
  assert.ok(!rawAudit.includes('tokLeak1234567890'));
  const rv = await audit.readAndVerify();
  assert.equal(rv.chain.ok, true);

  // Webhook URL maskeleme (gercek teslim tam URL'ye gider, history/state maskeli saklar)
  let deliveredUrl = null;
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  const wh = new WebhookDispatcher({
    targets: [{ url: 'https://api.telegram.org/bot999999:SecretBotTokenValue123456/sendMessage', events: ['*'] }],
    fetchImpl: async (u) => { deliveredUrl = u; return { ok: true, status: 200 }; },
    state
  });
  await wh.deliver('notify', { message: 'selam' });
  assert.ok(deliveredUrl.includes('SecretBotTokenValue123456'), 'teslim gercek URLye gitmeli');
  assert.ok(!JSON.stringify(wh.history).includes('SecretBotTokenValue123456'), 'history token sizdirmamali');
  assert.ok(!JSON.stringify(state.data.deliveries).includes('SecretBotTokenValue123456'), 'state deliveries token sizdirmamali');
});

// 4) E1 DPAPI sir koprusu + ajanctl token rotate (Windows'ta gercek DPAPI + sahte platform testi)
test('security E1: writeSecretFile/readSecretFile ve ajanctl token rotate duz metin sizdirmaz', async () => {
  const dir = await tmpDir('ajan-dpapi-');
  const mockBlob = '01000000' + 'ab'.repeat(120);
  assert.equal(isDpapiBlob(mockBlob), true);
  assert.equal(isDpapiBlob('kisa-duz-metin'), false);

  const mockFile = path.join(dir, 'mock.txt');
  const wMock = await writeSecretFile(mockFile, 'gizli-deger-1234567890', {
    encryptFn: async () => mockBlob
  });
  assert.equal(wMock.encrypted, true);
  const decMock = await readSecretFile(mockFile, {
    decryptFn: async (b) => { assert.equal(b, mockBlob); return 'gizli-deger-1234567890'; }
  });
  assert.equal(decMock, 'gizli-deger-1234567890');

  if (process.platform === 'win32') {
    const realFile = path.join(dir, 'real-dpapi.txt');
    const secret = 'RealWinDpapiSecret-0123456789abcdef';
    const w = await writeSecretFile(realFile, secret);
    assert.equal(w.encrypted, true);
    const onDisk = (await fs.readFile(realFile, 'utf8')).trim();
    assert.equal(isDpapiBlob(onDisk), true, 'Windows disk icerigi DPAPI blob olmali');
    assert.ok(!onDisk.includes(secret), 'duz metin diske yazilmamali');
    const readBack = await readSecretFile(realFile);
    assert.equal(readBack, secret);

    // ajanctl token rotate e2e
    const secDir = path.join(dir, 'secrets');
    const r = await runAjanctl(['token', 'rotate', '--agent-token', '--secrets-dir', secDir]);
    assert.equal(r.code, 0, r.stderr);
    const out = JSON.parse(r.stdout);
    assert.equal(out.ok, true);
    assert.equal(out.encrypted, true);
    const rotatedRaw = (await fs.readFile(out.file, 'utf8')).trim();
    assert.equal(isDpapiBlob(rotatedRaw), true, 'ajanctl token rotate DPAPI ile yazmali');
    const rotatedPlain = await readSecretFile(out.file);
    assert.equal(rotatedPlain.length, 48);
    assert.ok(!r.stdout.includes(rotatedPlain), 'stdout token sizdirmamali');
  }
});

// 5) Eszamanlilik: DesktopLock mutex + ArtifactStore yazma kuyrugu + TtlCache singleflight + StateStore karantina/budama
test('concurrency: DesktopLock tek sahip, ArtifactStore yarissiz yazim, TtlCache singleflight, StateStore karantina ve budama', async () => {
  const dir = await tmpDir('ajan-conc-');

  // DesktopLock: 10 eszamanli acquire -> YALNIZ 1 kazanmali
  const lock = new DesktopLock(path.join(dir, 'desktop-lock.json'));
  const lockResults = await Promise.all(Array.from({ length: 10 }, (_, i) => lock.acquire('owner-' + i, 30)));
  const winners = lockResults.filter((r) => r.acquired);
  assert.equal(winners.length, 1, 'eszamanli acquire yalniz 1 sahip kazanmali: ' + winners.length);

  // ArtifactStore: 12 eszamanli save -> 12'si de index.json'da olmali
  const art = await new ArtifactStore(path.join(dir, 'artifacts')).init();
  await Promise.all(Array.from({ length: 12 }, (_, i) => art.save({ title: 'Not ' + i, content: 'icerik ' + i })));
  const art2 = await new ArtifactStore(path.join(dir, 'artifacts')).init();
  assert.equal(art2.list().length, 12);

  // TtlCache singleflight: 10 eszamanli wrap -> loader 1 kez calismali
  const cache = new TtlCache({ ttlMs: 5000 });
  let loaderCalls = 0;
  const vals = await Promise.all(Array.from({ length: 10 }, () => cache.wrap('probes', async () => {
    loaderCalls++;
    await new Promise((r) => setTimeout(r, 25));
    return 'tek-sonuc';
  })));
  assert.equal(loaderCalls, 1);
  assert.ok(vals.every((v) => v === 'tek-sonuc'));
  assert.equal(cache.stats().coalesced, 9);

  // StateStore: bozuk JSON karantinaya alinir (yok edilmez) + >500 job d.jobs'tan da budanir
  const stateFile = path.join(dir, 'state.json');
  await fs.writeFile(stateFile, '{bozuk-json', 'utf8');
  const st = new StateStore(stateFile, { logger: nullLogger() });
  await st.load();
  const dirFiles = await fs.readdir(dir);
  assert.ok(dirFiles.some((f) => f.startsWith('state.json.corrupt-')), 'bozuk state karantinaya alinmali');

  await st.mutate((d) => {
    for (let i = 0; i < 520; i++) {
      const id = 'j_' + i;
      d.jobs[id] = { id, status: i === 0 ? 'running' : 'completed', createdAt: new Date().toISOString() };
      d.jobOrder.push(id);
    }
  });
  assert.equal(st.data.jobOrder.length, 500);
  assert.equal(Object.keys(st.data.jobs).length, 500);
  assert.ok(st.data.jobs.j_0, 'aktif running is budanmamali');
  assert.equal(st.data.jobs.j_1, undefined, 'eski tamamlanmis is d.jobstan silinmeli');
});

// 6) BM25 + artimli KnowledgeIndex + Turkce kucultme
test('knowledge: BM25 alan agirligi, belge uzunluk normalizasyonu ve artimli addDoc/removeDoc', async () => {
  const dir = await tmpDir('ajan-bm25-');
  const store = await new ArtifactStore(path.join(dir, 'artifacts')).init();
  const idx = new KnowledgeIndex(store);

  const focused = await store.save({ title: 'İstanbul Vize Rehberi', content: 'Pasaport ve vize basvurusu adimlari.', tags: ['seyahat'] });
  const noisy = await store.save({ title: 'Genel Gunluk', content: 'vize ' + 'alakasiz '.repeat(300), tags: ['log'] });
  idx.addDoc(focused, 'Pasaport ve vize basvurusu adimlari.');
  idx.addDoc(noisy, 'vize ' + 'alakasiz '.repeat(300));

  const hits = idx.search('istanbul vize');
  assert.equal(hits.length, 2);
  assert.equal(hits[0].id, focused.id, 'baslik + kisa odakli belge ilk sirada olmali');
  assert.ok(hits[0].snippet.length > 0);

  idx.removeDoc(focused.id);
  assert.equal(idx.total, 1);
  assert.equal(idx.search('istanbul').length, 0);
});

// 7) HTTP sertlestirme: admin/kill scope=queue, non-object JSON 400, malformed URL 400, 405, HEAD /health, GET /panel, ask abort
test('server hardening: kill scope=queue, 400/405/HEAD, hook duplicate 200, /panel CSP ve /v1/ask client abort', async () => {
  let releaseJob;
  const jobGate = new Promise((r) => { releaseJob = r; });
  let askAborted = false;
  let releaseAsk;
  const askGate = new Promise((r) => { releaseAsk = r; });

  const t = await startHardServer({
    runner: async (job) => {
      if (job.prompt === 'kosan') await jobGate;
      return { result: 'ok' };
    },
    fallback: {
      enabled: true, hasKey: true,
      status: () => ({ enabled: true, keyPresent: true, model: 'meta/muse-ember-1.1' }),
      chat: async ({ signal }) => {
        if (signal) signal.addEventListener('abort', () => { askAborted = true; releaseAsk(); }, { once: true });
        await askGate;
        if (signal && signal.aborted) throw new Error('aborted');
        return { text: 'ok', model: 'm' };
      }
    }
  });
  try {
    // HEAD /health -> 200
    const head = await fetch(t.base + '/health', { method: 'HEAD' });
    assert.equal(head.status, 200);

    // GET /panel -> 200 HTML + CSP + X-Frame-Options (public shell)
    const panel = await fetch(t.base + '/panel');
    assert.equal(panel.status, 200);
    assert.match(panel.headers.get('content-type') || '', /text\/html/);
    assert.match(panel.headers.get('content-security-policy') || '', /default-src 'none'/);
    assert.equal(panel.headers.get('x-frame-options'), 'DENY');

    // Non-object JSON -> 400 (500 degil)
    for (const badBody of ['null', '[1,2,3]', '"metin"']) {
      const r = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: badBody });
      assert.equal(r.status, 400, `non-object JSON 400 donmeli: ${badBody}`);
    }

    // Bozuk percent-encoding -> 400 (500 degil)
    const badUri = await fetch(t.base + '/v1/jobs/%E0%A4%A', { headers: t.auth });
    assert.equal(badUri.status, 400);

    // Gecersiz agent adi -> 400
    const badAgent = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'hi', agent: '--server=evil' }) });
    assert.equal(badAgent.status, 400);

    // Yanlis yontem -> 405 + Allow
    const mna = await fetch(t.base + '/v1/skills', { method: 'POST', headers: t.auth, body: '{}' });
    assert.equal(mna.status, 405);
    assert.match(mna.headers.get('allow') || '', /GET/);

    // Hook duplicate -> 200
    const h1 = await fetch(t.base + '/v1/hooks/rapor', { method: 'POST', headers: { ...t.auth, 'idempotency-key': 'hk-1' }, body: JSON.stringify({ konu: 'test' }) });
    assert.equal(h1.status, 202);
    const h2 = await fetch(t.base + '/v1/hooks/rapor', { method: 'POST', headers: { ...t.auth, 'idempotency-key': 'hk-1' }, body: JSON.stringify({ konu: 'test' }) });
    assert.equal(h2.status, 200);
    assert.equal((await h2.json()).duplicate, true);
    await t.jobs.waitIdle(3000);

    // admin/kill scope=queue: yalniz kuyruktaki iptal olur, kosan is korunur!
    const jRun = (await (await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'kosan' }) })).json()).job;
    for (let i = 0; i < 100 && t.jobs.get(jRun.id).status !== 'running'; i++) await new Promise((r) => setTimeout(r, 10));
    const jQueued = (await (await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'bekleyen' }) })).json()).job;

    const killQ = await (await fetch(t.base + '/v1/admin/kill', { method: 'POST', headers: t.auth, body: JSON.stringify({ scope: 'queue' }) })).json();
    assert.equal(killQ.scope, 'queue');
    assert.equal(killQ.cancelled, 1);
    assert.equal(killQ.stopRequested, 0);
    assert.equal(t.jobs.get(jQueued.id).status, 'cancelled');
    assert.equal(t.jobs.get(jRun.id).status, 'running');
    assert.equal(t.jobs.get(jRun.id).cancelRequested, false);
    releaseJob();
    await t.jobs.waitIdle(3000);
    assert.equal(t.jobs.get(jRun.id).status, 'completed');

    // /v1/ask istemci iptalinde upstream OpenRouter sinyali abort olur
    const askCtrl = new AbortController();
    const askReq = fetch(t.base + '/v1/ask', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'uzun' }), signal: askCtrl.signal }).catch(() => {});
    await new Promise((r) => setTimeout(r, 30));
    askCtrl.abort();
    await askReq;
    for (let i = 0; i < 50 && !askAborted; i++) await new Promise((r) => setTimeout(r, 10));
    assert.equal(askAborted, true, 'istemci baglantiyi kapatinca fallback.chat signal abort olmali');
  } finally {
    try { releaseJob(); } catch { /* yok */ }
    try { releaseAsk(); } catch { /* yok */ }
    await t.stop();
  }
});

// 8) JobQueue concurrency>1 + truncated retry yok + DailyScheduler eszamanli tick + npm .cmd shim cozumu
test('execution: concurrency cift calistirma yok, truncated retry yapmaz, scheduler tek tetikleme + npm shim cozumu', async () => {
  const dir = await tmpDir('ajan-exec-');
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  const seen = new Map();
  let tNow = 1700000000000;
  const q = new JobQueue({
    state, concurrency: 2, retries: 2, now: () => (tNow += 100), logger: nullLogger(),
    runner: async (job) => {
      seen.set(job.id, (seen.get(job.id) || 0) + 1);
      if (job.prompt === 'trunc') {
        const e = new Error('truncated'); e.code = 'truncated'; throw e;
      }
      await new Promise((r) => setTimeout(r, 20));
      return { result: 'ok' };
    }
  });
  const a = await q.enqueue({ prompt: 'is-a' });
  const b = await q.enqueue({ prompt: 'is-b' });
  const c = await q.enqueue({ prompt: 'trunc' });
  await q.waitIdle(3000);
  assert.equal(seen.get(a.job.id), 1, 'concurrency=2 ayni isi iki kez baslatmamali');
  assert.equal(seen.get(b.job.id), 1);
  assert.equal(seen.get(c.job.id), 1, 'truncated hata retry edilmemeli (C4)');
  assert.ok(Date.parse(q.get(a.job.id).finishedAt) >= Date.parse(q.get(a.job.id).startedAt));

  // DailyScheduler: 5 eszamanli tick -> yalniz 1 tetikleme + dateKey tz baglami
  const schState = new StateStore(path.join(dir, 'sch.json'));
  await schState.load();
  const fired = [];
  const sch = new DailyScheduler({
    schedules: [{ id: 'gece', at: '00:30', tz: 'Europe/Istanbul', prompt: 'test' }],
    state: schState,
    now: () => new Date('2026-12-21T21:35:00Z'), // 2026-12-22 00:35 Istanbul (UTC halen 21!)
    onDue: async (s, ctx) => { fired.push({ id: s.id, dateKey: ctx.dateKey }); }
  });
  await Promise.all([sch.tick(), sch.tick(), sch.tick(), sch.tick(), sch.tick()]);
  assert.equal(fired.length, 1);
  assert.equal(fired[0].dateKey, '2026-12-22', 'tz gunu UTC degil Istanbul gunu olmali');

  // resolveNpmCmdShim: npm .cmd shim'i dogrudan node + js olarak cozulur (cmd.exe yok)
  const shimJs = path.join(dir, 'node_modules', '@opencode', 'cli', 'bin.mjs');
  await fs.mkdir(path.dirname(shimJs), { recursive: true });
  await fs.writeFile(shimJs, 'console.log("ok");\n', 'utf8');
  const shimCmd = path.join(dir, 'opencode.cmd');
  await fs.writeFile(shimCmd, '@ECHO off\r\n"%_prog%"  "%dp0%\\node_modules\\@opencode\\cli\\bin.mjs" %*\r\n', 'utf8');
  const resolved = await resolveNpmCmdShim(shimCmd);
  assert.ok(resolved);
  assert.equal(resolved.exec, process.execPath);
  assert.equal(resolved.prefixArgs[0], shimJs);
});

// 9) Prototype pollution korumasi + siki profile.schema.json dogrulamasi
test('schema/config: prototype pollution engeli ve zamanlama/CIDR sema dogrulamasi', async () => {
  assert.throws(() => setPath({}, '__proto__.polluted', true), /guvensiz/);
  assert.throws(() => setPath({}, 'a.constructor.prototype.x', 1), /guvensiz/);
  const merged = deepMerge({}, JSON.parse('{"__proto__":{"polluted":true},"safe":1}'));
  assert.equal(({}).polluted, undefined);
  assert.equal(merged.safe, 1);

  const schema = JSON.parse(await fs.readFile(path.join(KIT_ROOT, 'profiles', 'profile.schema.json'), 'utf8'));
  const badSched = validate(schema.properties.controlPlane, { schedules: [{ id: 'x', at: '8:30', prompt: 'hi' }] });
  assert.equal(badSched.ok, false, 'tek haneli saat 8:30 semada reddedilmeli');
  const badCidr = validate(schema.properties.access, { tailnetCidr: 'not-a-cidr' });
  assert.equal(badCidr.ok, false);
});

// 10) CLI: ajanctl audit --verify (saglam + kurcalanmis) + SQLite ajanctl jobs + --flag=value
test('CLI: ajanctl audit --verify ve SQLite ajanctl jobs --status', async () => {
  const dir = await tmpDir('ajan-cli-new-');
  const auditFile = path.join(dir, 'audit', 'audit.jsonl');
  const audit = new AuditStore({ file: auditFile, logger: nullLogger() });
  await audit.append('job.completed', 'agentd', { jobId: 'j1' });
  await audit.append('admin.kill', 'admin', { scope: 'queue' });

  const okAudit = await runAjanctl(['audit', '--verify', `--audit-file=${auditFile}`]);
  assert.equal(okAudit.code, 0, okAudit.stderr);
  assert.equal(JSON.parse(okAudit.stdout).ok, true);

  // Kurcala -> exit 1
  const raw = await fs.readFile(auditFile, 'utf8');
  await fs.writeFile(auditFile, raw.replace('queue', 'tampered'), 'utf8');
  const badAudit = await runAjanctl(['audit', '--verify', `--audit-file=${auditFile}`]);
  assert.equal(badAudit.code, 1);
  assert.equal(JSON.parse(badAudit.stdout).ok, false);

  // SQLite state uzerinden ajanctl jobs --status
  const stateDir = path.join(dir, 'state');
  await fs.mkdir(stateDir, { recursive: true });
  const store = new StateStore(path.join(stateDir, 'state.json'), { backend: 'sqlite' });
  await store.load();
  await store.mutate((d) => {
    d.jobs.j1 = { id: 'j1', status: 'completed', prompt: 'ok' };
    d.jobs.j2 = { id: 'j2', status: 'failed', prompt: 'err' };
    d.jobOrder.push('j1', 'j2');
  });
  const usedBackend = store.backend;
  store.close();

  const jobsRes = await runAjanctl(['jobs', `--root=${dir}`, '--status=completed'], { AJAN_STATE_BACKEND: usedBackend });
  assert.equal(jobsRes.code, 0, jobsRes.stderr);
  const parsed = JSON.parse(jobsRes.stdout);
  assert.equal(parsed.ok, true);
  assert.equal(parsed.backend, usedBackend);
  assert.deepEqual(parsed.jobs.map((j) => j.id), ['j1']);
});
