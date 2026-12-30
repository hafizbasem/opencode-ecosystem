import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';

import { JobQueue, classifyJobError } from '../lib/jobs.mjs';
import { StateStore } from '../lib/state.mjs';
import { nullLogger } from '../lib/logger.mjs';
import { collectProbes, RESOURCE_THRESHOLDS } from '../lib/probes.mjs';
import { createOpenRouterClient } from '../lib/openrouter.mjs';
import { createServer } from '../lib/server.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';

const AJANCTL = fileURLToPath(new URL('../bin/ajanctl.mjs', import.meta.url));
const GB = 1024 * 1024 * 1024;

async function tmpDir(prefix) {
  return fs.mkdtemp(path.join(os.tmpdir(), prefix));
}

async function waitFor(fn, timeoutMs = 3000, label = 'kosul') {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (fn()) return;
    await new Promise((r) => setTimeout(r, 10));
  }
  throw new Error('zaman asimi: ' + label);
}

function abortError() {
  const err = new Error('The operation was aborted');
  err.name = 'AbortError';
  err.code = 'ABORT_ERR';
  return err;
}

// Sinyali dinleyen uyku: abort olunca timer temizlenir ve AbortError ile reject olur.
function sleepWithSignal(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal && signal.aborted) return reject(abortError());
    const timer = setTimeout(() => {
      if (signal) signal.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    if (typeof timer.unref === 'function') timer.unref();
    function onAbort() {
      clearTimeout(timer);
      reject(abortError());
    }
    if (signal) signal.addEventListener('abort', onAbort, { once: true });
  });
}

function runAjanctl(args) {
  return new Promise((resolve, reject) => {
    execFile(process.execPath, [AJANCTL, ...args], { encoding: 'utf8' }, (err, stdout, stderr) => {
      if (err && typeof err.code !== 'number') return reject(err);
      resolve({ code: err ? err.code : 0, stdout: String(stdout || ''), stderr: String(stderr || '') });
    });
  });
}

// ---------- V4: kill gercekten durdurur (AbortSignal) ----------

test('V4: uzun runner cancel edilince 5sn icinde cancelled olur (bitirme yok, sure olculur)', async () => {
  const dir = await tmpDir('ajan-b5-v4-');
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  let seenSignal = null;
  let finished = false;
  let started = false;
  const events = [];
  const runner = async (job, { signal } = {}) => {
    seenSignal = signal || null;
    started = true;
    await sleepWithSignal(60000, signal);
    finished = true;
    return { result: 'bitmemeliydi' };
  };
  const q = new JobQueue({
    state, logger: nullLogger(), retries: 0, runner,
    onEvent: async (e, p) => { events.push([e, p.job.id]); }
  });
  const { job } = await q.enqueue({ prompt: 'cok uzun is' });
  await waitFor(() => q.get(job.id) && q.get(job.id).status === 'running' && started, 3000, 'running');
  assert.ok(seenSignal instanceof AbortSignal, 'runner AbortSignal almali');
  assert.equal(seenSignal.aborted, false);

  const t0 = Date.now();
  const cancelledView = await q.cancel(job.id);
  // Mevcut donus davranisi korunur: anlik gorunum running + cancelRequested.
  assert.equal(cancelledView.status, 'running');
  assert.equal(cancelledView.cancelRequested, true);
  const idle = await q.waitIdle(5000);
  const elapsed = Date.now() - t0;
  assert.equal(idle, true, 'cancel sonrasi 5sn icinde idle olmali');
  assert.ok(elapsed < 5000, `iptal ${elapsed}ms surdu (<=5000 olmali)`);
  assert.equal(seenSignal.aborted, true, 'controller abort olmali');
  assert.equal(finished, false, 'runner bitmemeliydi (sleep tamamlanmamali)');
  const done = q.get(job.id);
  assert.equal(done.status, 'cancelled');
  assert.equal(done.result, null);
  assert.ok(events.some(([e, id]) => e === 'job.cancelled' && id === job.id));
});

test('V4: fallback sirasinda da cancel 5sn icinde cancelled yapar (ayni sinyal)', async () => {
  const dir = await tmpDir('ajan-b5-v4fb-');
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  let fbSignal = null;
  let fbStarted = false;
  let fbFinished = false;
  const events = [];
  const q = new JobQueue({
    state, logger: nullLogger(), retries: 0,
    runner: async () => { throw new Error('connect ECONNREFUSED 127.0.0.1'); },
    fallbackRunner: async (job, { signal } = {}) => {
      fbSignal = signal || null;
      fbStarted = true;
      await sleepWithSignal(60000, signal);
      fbFinished = true;
      return { result: 'yedek bitmemeliydi', fallback: 'openrouter', model: 'm' };
    },
    onEvent: async (e, p) => { events.push([e, p.job.id]); }
  });
  const { job } = await q.enqueue({ prompt: 'yedekle yapilacak is', kind: 'text' });
  await waitFor(() => fbStarted, 3000, 'fallback basladi');
  assert.ok(fbSignal instanceof AbortSignal, 'fallbackRunner AbortSignal almali');

  const t0 = Date.now();
  await q.cancel(job.id);
  const idle = await q.waitIdle(5000);
  const elapsed = Date.now() - t0;
  assert.equal(idle, true, 'fallback cancel sonrasi 5sn icinde idle olmali');
  assert.ok(elapsed < 5000, `fallback iptali ${elapsed}ms surdu (<=5000 olmali)`);
  assert.equal(fbSignal.aborted, true);
  assert.equal(fbFinished, false, 'fallback runner bitmemeliydi');
  assert.equal(q.get(job.id).status, 'cancelled');
  assert.equal(q.get(job.id).result, null);
  assert.ok(events.some(([e, id]) => e === 'job.cancelled' && id === job.id));
});

test('V4: classify abort/truncated kodlarini korur', () => {
  assert.equal(classifyJobError(abortError()), 'cancelled');
  const trunc = new Error('truncated: finish_reason=length ve bos icerik');
  trunc.code = 'truncated';
  trunc.errorCode = 'truncated';
  assert.equal(classifyJobError(trunc), 'truncated');
});

// ---------- B10: probes resources + esikler ----------

test('B10: collectProbes disk<5GB ve ramFree<1GB esiklerinde resources.ok=false; yeterliyse true', async () => {
  const lowDisk = await collectProbes({
    platform: 'linux', opencodePort: 1,
    diskFreeBytes: 2 * GB, ramFreeBytes: 8 * GB, ramTotalBytes: 16 * GB, uptimeSec: 123
  });
  assert.equal(lowDisk.resources.ok, false);
  assert.match(lowDisk.resources.detail, /diskFree/);
  assert.equal(lowDisk.resources.diskFreeBytes, 2 * GB);
  assert.equal(lowDisk.resources.diskFree, 2 * GB);
  assert.equal(lowDisk.resources.ramFreeBytes, 8 * GB);
  assert.equal(lowDisk.resources.ramTotalBytes, 16 * GB);
  assert.equal(lowDisk.resources.uptimeSec, 123);
  assert.equal(lowDisk.resources.thresholds.diskFreeMinBytes, RESOURCE_THRESHOLDS.diskFreeMinBytes);
  assert.equal(lowDisk.diskFreeBytes, 2 * GB);
  assert.equal(lowDisk.uptimeSec, 123);

  const lowRam = await collectProbes({
    platform: 'linux', opencodePort: 1,
    diskFreeBytes: 100 * GB, ramFreeBytes: 512 * 1024 * 1024, ramTotalBytes: 16 * GB, uptimeSec: 5
  });
  assert.equal(lowRam.resources.ok, false);
  assert.match(lowRam.resources.detail, /ramFree/);

  const enough = await collectProbes({
    platform: 'linux', opencodePort: 1,
    diskFreeBytes: 100 * GB, ramFreeBytes: 8 * GB, ramTotalBytes: 16 * GB, uptimeSec: 5
  });
  assert.equal(enough.resources.ok, true, JSON.stringify(enough.resources));
  assert.equal(enough.resources.detail, 'ok');

  // Gercek olcumler (override yok): alanlar dolu olmali; ok esiklerle tutarli olmali.
  const real = await collectProbes({ platform: 'linux', opencodePort: 1 });
  assert.ok(typeof real.resources.ramFreeBytes === 'number' && real.resources.ramFreeBytes > 0);
  assert.ok(typeof real.resources.ramTotalBytes === 'number' && real.resources.ramTotalBytes > 0);
  assert.ok(typeof real.resources.uptimeSec === 'number' && real.resources.uptimeSec >= 0);
  assert.ok(real.resources.diskFreeBytes == null || real.resources.diskFreeBytes >= 0);
  if (real.resources.ok === false) {
    assert.ok(
      (real.resources.diskFreeBytes != null && real.resources.diskFreeBytes < RESOURCE_THRESHOLDS.diskFreeMinBytes)
      || (real.resources.ramFreeBytes != null && real.resources.ramFreeBytes < RESOURCE_THRESHOLDS.ramFreeMinBytes),
      'ok=false ancak esik asimi yok: ' + JSON.stringify(real.resources)
    );
  }
});

test('B10: /v1/status yanitinda probes.resources esik sonucu (mevcut cache ile)', async () => {
  const dir = await tmpDir('ajan-b5-status-');
  const logger = nullLogger();
  const store = new StateStore(path.join(dir, 'state.json'), { logger });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 100 });
  const limiter = new TokenBucketLimiter({ capacity: 1000, refillPerSec: 100 });
  const webhooks = new WebhookDispatcher({ targets: [], logger, state: store });
  const jobs = new JobQueue({ state: store, runner: async () => ({ result: 'ok' }), logger });
  let collectCalls = 0;
  const server = createServer({
    config: { profile: 'test', machine: { label: 'TEST' }, opencode: { agent: 'operator' }, controlPlane: { schedules: [] } },
    store, jobs, artifacts, knowledge, cache, limiter, logger,
    token: 'b10-token-0123456789abcdef',
    probes: {
      collect: async () => {
        collectCalls++;
        return collectProbes({
          platform: 'linux', opencodePort: 1,
          diskFreeBytes: 1 * GB, ramFreeBytes: 8 * GB, ramTotalBytes: 16 * GB, uptimeSec: 42
        });
      }
    },
    webhooks, skills: { list: async () => [] }, fallback: null, version: '2.0.0'
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  try {
    const { port } = server.address();
    const auth = { authorization: 'Bearer <REDACTED_BEARER_TOKEN>' };
    const s1 = await (await fetch(`http://127.0.0.1:${port}/v1/status`, { headers: auth })).json();
    assert.equal(s1.probes.resources.ok, false);
    assert.match(s1.probes.resources.detail, /diskFree/);
    assert.equal(s1.probes.resources.uptimeSec, 42);
    const s2 = await (await fetch(`http://127.0.0.1:${port}/v1/status`, { headers: auth })).json();
    assert.equal(s2.probes.resources.ok, false);
    assert.equal(collectCalls, 1, 'ikinci status mevcut cache (wrap) uzerinden gelmeli');
  } finally {
    server.close();
    server.closeAllConnections && server.closeAllConnections();
  }
});

// ---------- C4: truncated ----------

test('C4: chat finish_reason=length + bos icerik ayri truncated hatasi firlatir (retry yok)', async () => {
  let calls = 0;
  const fakeFetch = async () => {
    calls++;
    return new Response(JSON.stringify({
      id: 'g-trunc', model: 'meta/muse-ember-1.1',
      choices: [{ message: { role: 'assistant', content: '' }, finish_reason: 'length' }],
      usage: { prompt_tokens: 10, completion_tokens: 100 }
    }), { status: 200, headers: { 'content-type': 'application/json' } });
  };
  const c = createOpenRouterClient({ apiKey: 'sk-test', fetchImpl: fakeFetch });
  await assert.rejects(
    () => c.chat({ user: 'merhaba' }),
    (err) => {
      assert.equal(err.code, 'truncated');
      assert.equal(err.errorCode, 'truncated');
      assert.equal(err.finishReason, 'length');
      assert.match(err.message, /truncated/);
      assert.match(err.message, /length/);
      return true;
    }
  );
  assert.equal(calls, 1, 'truncated hata retry/token artirma yapmamali');

  // Kontrol: length ama metin varsa hata firlatilmaz, metin doner.
  const withText = createOpenRouterClient({
    apiKey: 'sk-test',
    fetchImpl: async () => new Response(JSON.stringify({
      id: 'g2', model: 'meta/muse-ember-1.1',
      choices: [{ message: { role: 'assistant', content: 'yarim cevap' }, finish_reason: 'length' }]
    }), { status: 200, headers: { 'content-type': 'application/json' } })
  });
  const r = await withText.chat({ user: 'x' });
  assert.equal(r.text, 'yarim cevap');
  assert.equal(r.finishReason, 'length');

  // Kontrol: bos icerik ama finish_reason=stop ise hata yok (ayni davranis).
  const emptyStop = createOpenRouterClient({
    apiKey: 'sk-test',
    fetchImpl: async () => new Response(JSON.stringify({
      id: 'g3', model: 'meta/muse-ember-1.1',
      choices: [{ message: { role: 'assistant', content: '' }, finish_reason: 'stop' }]
    }), { status: 200, headers: { 'content-type': 'application/json' } })
  });
  assert.equal((await emptyStop.chat({ user: 'x' })).text, '');
});

test('C4: chatStream finish_reason=length + bos icerik truncated firlatir; metin varsa doner', async () => {
  let calls = 0;
  const truncFetch = async () => {
    calls++;
    const sse = [
      'data: {"id":"s1","model":"meta/muse-ember-1.1","choices":[{"delta":{"content":""}}]}',
      '',
      'data: {"id":"s1","model":"meta/muse-ember-1.1","choices":[{"delta":{},"finish_reason":"length"}]}',
      '',
      'data: [DONE]',
      ''
    ].join('\n');
    return new Response(sse, { status: 200, headers: { 'content-type': 'text/event-stream' } });
  };
  const c = createOpenRouterClient({ apiKey: 'sk-test', fetchImpl: truncFetch });
  await assert.rejects(
    () => c.chatStream({ user: 'x' }),
    (err) => {
      assert.equal(err.code, 'truncated');
      assert.equal(err.errorCode, 'truncated');
      assert.match(err.message, /truncated/);
      assert.match(err.message, /length/);
      return true;
    }
  );
  assert.equal(calls, 1, 'stream truncated retry yapmamali');

  const okFetch = async () => {
    const sse = [
      'data: {"id":"s2","model":"meta/muse-ember-1.1","choices":[{"delta":{"content":"parca"}}]}',
      '',
      'data: {"id":"s2","model":"meta/muse-ember-1.1","choices":[{"delta":{},"finish_reason":"length"}]}',
      '',
      'data: [DONE]',
      ''
    ].join('\n');
    return new Response(sse, { status: 200, headers: { 'content-type': 'text/event-stream' } });
  };
  const c2 = createOpenRouterClient({ apiKey: 'sk-test', fetchImpl: okFetch });
  const streamed = [];
  const r2 = await c2.chatStream({ user: 'x', onDelta: (d) => streamed.push(d) });
  assert.equal(r2.text, 'parca');
  assert.equal(r2.finishReason, 'length');
  assert.deepEqual(streamed, ['parca']);
});

// ---------- B11: doctor --fix ----------

test('B11: doctor --fix eksik klasorleri olusturur, profili yeniden render eder, tools-lock check raporlar', async () => {
  const dir = await tmpDir('ajan-b5-doctor-');
  const agentRoot = path.join(dir, 'agent');
  const renderedOut = path.join(dir, 'rendered-out');
  const lockFile = path.join(dir, 'tools-lock.json');
  await fs.writeFile(lockFile, JSON.stringify({ schemaVersion: 1, servers: [] }), 'utf8');

  const r = await runAjanctl([
    'doctor', '--fix', '--root', agentRoot, '--profile', 'work',
    '--out', renderedOut, '--tools-lock', lockFile
  ]);
  assert.equal(r.code, 0, r.stderr + r.stdout);
  const out = JSON.parse(r.stdout);
  assert.equal(out.fix, true);
  assert.equal(out.ok, true, JSON.stringify(out));
  assert.equal(out.agentRoot, agentRoot);
  for (const name of ['logs', 'state', 'artifacts']) {
    const st = await fs.stat(path.join(agentRoot, name));
    assert.equal(st.isDirectory(), true, name + ' klasoru olusmali');
    const fix = out.fixes.find((f) => f.action === 'mkdir' && f.path === path.join(agentRoot, name));
    assert.ok(fix && fix.created === true && fix.ok === true, name + ' fix kaydi: ' + JSON.stringify(out.fixes));
  }
  assert.deepEqual(out.reRendered, ['work']);
  assert.ok(out.fixes.some((f) => f.action === 'render' && f.profile === 'work' && f.ok === true));
  const settings = JSON.parse(await fs.readFile(path.join(renderedOut, 'work', 'runtime', 'settings.json'), 'utf8'));
  assert.equal(settings.profile, 'work');
  assert.equal(out.toolsLock.present, true);
  assert.equal(out.toolsLock.checked, true);
  assert.equal(out.toolsLock.ok, true, JSON.stringify(out.toolsLock));
  assert.equal(out.toolsLock.servers, 0);
  assert.equal(out.unfixable.some((u) => u.action === 'mkdir' || u.action === 'render' || u.action === 'tools-lock-check'), false, JSON.stringify(out.unfixable));
});

test('B11: doctor --fix bozuk tools-lock check sonucunu unfixable listeler (exit 1)', async () => {
  const dir = await tmpDir('ajan-b5-doctor-bad-');
  const agentRoot = path.join(dir, 'agent');
  const renderedOut = path.join(dir, 'rendered-out');
  const lockFile = path.join(dir, 'tools-lock.json');
  await fs.writeFile(lockFile, JSON.stringify({ schemaVersion: 1, servers: [{}] }), 'utf8');
  const r = await runAjanctl([
    'doctor', '--fix', '--root', agentRoot, '--profile', 'work',
    '--out', renderedOut, '--tools-lock', lockFile
  ]);
  assert.equal(r.code, 1, r.stdout + r.stderr);
  const out = JSON.parse(r.stdout);
  assert.equal(out.fix, true);
  assert.equal(out.toolsLock.ok, false);
  assert.match(out.toolsLock.detail, /name yok/);
  assert.ok(out.unfixable.some((u) => u.action === 'tools-lock-check' && /name yok/.test(u.problem)), JSON.stringify(out.unfixable));
});

test('B11: doctor --fixsiz mevcut davranis ayni (fix alani yok, klasor olusturmaz)', async () => {
  const dir = await tmpDir('ajan-b5-doctor-plain-');
  const agentRoot = path.join(dir, 'agent');
  const r = await runAjanctl(['doctor', '--root', agentRoot]);
  assert.equal(r.code, 0, r.stderr + r.stdout);
  const out = JSON.parse(r.stdout);
  assert.equal(out.ok, true);
  assert.equal('fix' in out, false, 'fixsiz ciktiya fix alani eklenmemeli');
  assert.equal('fixes' in out, false);
  await assert.rejects(fs.access(path.join(agentRoot, 'logs')), 'fixsiz doctor klasor olusturmamali');
});
