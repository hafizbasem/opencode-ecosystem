import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

import { validate, deepMerge } from '../lib/schema.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { JobQueue, classifyJobError } from '../lib/jobs.mjs';
import { DesktopLock } from '../lib/desktop-lock.mjs';
import crypto from 'node:crypto';
import { DailyScheduler } from '../lib/scheduler.mjs';
import { listSkills } from '../lib/skills.mjs';
import { loadProfile } from '../lib/config.mjs';
import { renderProfile, doctorKit } from '../lib/render.mjs';
import { createOpenRouterClient } from '../lib/openrouter.mjs';
import { nullLogger } from '../lib/logger.mjs';

async function tmpDir(prefix = 'ajan-test-') {
  return fs.mkdtemp(path.join(os.tmpdir(), prefix));
}

test('schema: validate ve deepMerge', () => {
  const schema = { type: 'object', required: ['a'], properties: { a: { type: 'integer', minimum: 1 }, b: { type: 'string', enum: ['x', 'y'] } } };
  assert.equal(validate(schema, { a: 2, b: 'x' }).ok, true);
  assert.equal(validate(schema, { a: 0 }).ok, false);
  assert.equal(validate(schema, { a: 1, b: 'z' }).ok, false);
  assert.equal(validate(schema, {}).ok, false);
  const merged = deepMerge({ a: { b: 1, c: 2 } }, { a: { b: 9 } });
  assert.deepEqual(merged, { a: { b: 9, c: 2 } });
});

test('cache: TTL ve wrap', async () => {
  let t = 1000; let calls = 0;
  const c = new TtlCache({ ttlMs: 100, now: () => t });
  const v1 = await c.wrap('k', async () => { calls++; return 'v' + calls; });
  const v2 = await c.wrap('k', async () => { calls++; return 'v' + calls; });
  assert.equal(v1, 'v1'); assert.equal(v2, 'v1'); assert.equal(calls, 1);
  t = 1200;
  const v3 = await c.wrap('k', async () => { calls++; return 'v' + calls; });
  assert.equal(v3, 'v2');
  assert.equal(c.stats().misses, 2);
});

test('rate limit: token bucket', () => {
  let t = 0;
  const l = new TokenBucketLimiter({ capacity: 2, refillPerSec: 1, now: () => t });
  assert.equal(l.consume('a').allowed, true);
  assert.equal(l.consume('a').allowed, true);
  const denied = l.consume('a');
  assert.equal(denied.allowed, false);
  assert.ok(denied.retryAfterSec >= 1);
  t = 1000;
  assert.equal(l.consume('a').allowed, true);
});

test('state: atomik yazma ve sirali mutate', async () => {
  const dir = await tmpDir();
  const file = path.join(dir, 'state', 'state.json');
  const s = new StateStore(file);
  await s.load();
  await Promise.all([1, 2, 3, 4, 5].map((n) => s.mutate((d) => { d.counters.n = (d.counters.n || 0) + n; })));
  assert.equal(s.data.counters.n, 15);
  const s2 = new StateStore(file);
  await s2.load();
  assert.equal(s2.data.counters.n, 15);
});

test('artifacts + knowledge: kaydet, oku, ara', async () => {
  const dir = await tmpDir();
  const store = await new ArtifactStore(path.join(dir, 'artifacts')).init();
  const a = await store.save({ title: 'Hac ve Umre Notlari', content: 'Umre vizesi icin pasaport sartlari ve otel mesafesi onemli.', tags: ['umre', 'vize'] });
  const b = await store.save({ title: 'Chrome Sekme Raporu', content: 'Chrome tarayicisinda acilan sekmeler ve fiyat karsilastirmasi.', tags: ['tarayici'] });
  assert.equal(store.list().length, 2);
  const read = await store.read(a.id);
  assert.match(read.content, /otel mesafesi/);
  const idx = new KnowledgeIndex(store);
  await idx.rebuild();
  const r1 = idx.search('umre vizesi pasaport');
  assert.equal(r1[0].id, a.id);
  const r2 = idx.search('tarayici fiyat');
  assert.equal(r2[0].id, b.id);
  assert.equal((await store.remove(b.id)), true);
  assert.equal(store.list().length, 1);
});

test('webhooks: teslim + yeniden deneme', async () => {
  let attempts = 0; const bodies = [];
  const fakeFetch = async (url, opts) => {
    attempts++; bodies.push(JSON.parse(opts.body));
    return { ok: attempts >= 2, status: attempts >= 2 ? 200 : 500 };
  };
  const w = new WebhookDispatcher({ targets: [{ url: 'http://x/hook', events: ['job.completed'] }], fetchImpl: fakeFetch, retries: 2, retryDelayMs: 1, sleep: async () => {} });
  const res = await w.deliver('job.completed', { job: { id: 'j1' } });
  assert.equal(res[0].ok, true);
  assert.equal(attempts, 2);
  assert.equal(bodies[0].event, 'job.completed');
  const none = await w.deliver('other.event', {});
  assert.equal(none.length, 0);
});

test('jobs: kuyruk, idempotency, retry, recover', async () => {
  const dir = await tmpDir();
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  let runs = 0; const events = [];
  const runner = async (job) => {
    runs++;
    if (job.prompt.includes('FAIL') && job.attempts === 1) throw new Error('gecici hata');
    return { result: 'ok:' + job.prompt, artifactId: 'art1' };
  };
  const q = new JobQueue({ state, runner, retries: 1, onEvent: async (e, p) => { events.push([e, p.job.id]); } });
  const a = await q.enqueue({ prompt: 'ilk', idempotencyKey: 'k1' });
  const dup = await q.enqueue({ prompt: 'ilk', idempotencyKey: 'k1' });
  assert.equal(dup.duplicate, true); assert.equal(dup.job.id, a.job.id);
  const f = await q.enqueue({ prompt: 'FAIL eden is' });
  await q.waitIdle(3000);
  assert.equal(q.get(a.job.id).status, 'completed');
  assert.equal(q.get(a.job.id).result, 'ok:ilk');
  assert.equal(q.get(f.job.id).status, 'completed');
  assert.equal(q.get(f.job.id).attempts, 2);
  assert.ok(events.some(([e]) => e === 'job.completed'));

  // recover: running kalmis is yeniden kuyruga
  await state.mutate((d) => { d.jobs.x = { id: 'x', status: 'running', prompt: 'p', attempts: 1, maxAttempts: 2 }; d.jobOrder.push('x'); });
  const q2 = new JobQueue({ state, runner: async () => ({ result: 'r' }) });
  await q2.recover();
  assert.equal(q2.get('x').status, 'queued');
});

test('openrouter: istek govdesi, yanit, SSE stream ve hatalar', async () => {
  const calls = [];
  const fakeFetch = async (url, opts) => {
    calls.push({ url, opts });
    const body = JSON.parse(opts.body);
    if (body.stream) {
      const sse = [
        'data: {"id":"g1","model":"meta/muse-ember-1.1","choices":[{"delta":{"content":"Mer"}}]}',
        '',
        'data: {"id":"g1","model":"meta/muse-ember-1.1","choices":[{"delta":{"content":"haba"}}]}',
        '',
        'data: {"id":"g1","usage":{"prompt_tokens":1,"completion_tokens":2,"completion_tokens_details":{"reasoning_tokens":1}}}',
        '',
        'data: [DONE]',
        ''
      ].join('\n');
      return new Response(sse, { status: 200, headers: { 'content-type': 'text/event-stream' } });
    }
    return new Response(JSON.stringify({
      id: 'g0', model: 'meta/muse-ember-1.1',
      choices: [{ message: { role: 'assistant', content: 'OK' }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 5, completion_tokens: 7, completion_tokens_details: { reasoning_tokens: 4 } }
    }), { status: 200, headers: { 'content-type': 'application/json' } });
  };
  const c = createOpenRouterClient({ apiKey: 'sk-test', providerOnly: ['google-vertex/global'], allowFallbacks: false, maxTokens: 100, fetchImpl: fakeFetch });
  assert.equal(c.enabled, true); assert.equal(c.hasKey, true);
  assert.equal(c.status().model, 'meta/muse-ember-1.1'); assert.equal(c.status().keyPresent, true);
  const r = await c.chat({ system: 'sistem', user: 'merhaba' });
  assert.equal(r.text, 'OK');
  assert.equal(r.usage.completion_tokens_details.reasoning_tokens, 4);
  const b = JSON.parse(calls[0].opts.body);
  assert.equal(calls[0].url, 'https://openrouter.ai/api/v1/chat/completions');
  assert.equal(calls[0].opts.headers.authorization, 'Bearer sk-test');
  assert.equal(b.model, 'meta/muse-ember-1.1');
  assert.deepEqual(b.provider, { only: ['google-vertex/global'], allow_fallbacks: false });
  assert.deepEqual(b.reasoning, { effort: 'max' });
  assert.equal(c.status().reasoningEffort, 'max');
  assert.equal(b.max_completion_tokens, 2000); assert.equal(b.stream, false);
  assert.deepEqual(b.messages, [{ role: 'system', content: 'sistem' }, { role: 'user', content: 'merhaba' }]);

  let streamed = '';
  const r2 = await c.chatStream({ user: 'x', onDelta: (d) => { streamed += d; } });
  assert.equal(r2.text, 'Merhaba'); assert.equal(streamed, 'Merhaba');
  assert.equal(r2.usage.completion_tokens_details.reasoning_tokens, 1);
  assert.equal(JSON.parse(calls[1].opts.body).stream, true);

  const bad = createOpenRouterClient({ apiKey: 'k', fetchImpl: async () => new Response(JSON.stringify({ error: { message: 'rate limit' } }), { status: 429 }) });
  await assert.rejects(() => bad.chat({ user: 'x' }), /rate limit/);
  const noKey = createOpenRouterClient({ apiKey: '' });
  assert.equal(noKey.hasKey, false);
  await assert.rejects(() => noKey.chat({ user: 'x' }), /OPENROUTER_API_KEY/);
});

test('jobs: birincil basarisiz olunca yedek model devreye girer', async () => {
  const dir = await tmpDir();
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  const events = [];
  const q = new JobQueue({
    state, logger: nullLogger(), retries: 0,
    runner: async () => { throw new Error('OpenCode Go erisilemedi'); },
    fallbackRunner: async (job) => ({ result: 'yedek: ' + job.prompt, artifactId: 'fb-art', fallback: 'openrouter', model: 'meta/muse-ember-1.1' }),
    onEvent: async (e, p) => { events.push([e, p]); }
  });
  const a = await q.enqueue({ prompt: 'durumu ozetle' });
  await q.waitIdle(3000);
  const done = q.get(a.job.id);
  assert.equal(done.status, 'completed');
  assert.equal(done.fallback, 'openrouter');
  assert.equal(done.model, 'meta/muse-ember-1.1');
  assert.equal(done.artifactId, 'fb-art');
  assert.match(done.result, /^yedek: /);
  assert.match(done.primaryError, /OpenCode Go/);
  assert.equal(done.error, null);
  assert.ok(events.some(([e, p]) => e === 'job.completed' && p.fallback === true));

  const q2 = new JobQueue({
    state, logger: nullLogger(), retries: 0,
    runner: async () => { throw new Error('baglanti kurulamadi (ECONNREFUSED)'); },
    fallbackRunner: async () => { throw new Error('yedek yok'); }
  });
  const b = await q2.enqueue({ prompt: 'ikinci' });
  await q2.waitIdle(3000);
  const failed = q2.get(b.job.id);
  assert.equal(failed.status, 'failed');
  assert.match(failed.error, /ECONNREFUSED/);
  assert.match(failed.error, /yedek yok/);
});

test('scheduler: gunluk tetikleme bir kez', async () => {
  const dir = await tmpDir();
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  let now = new Date(2026, 11, 21, 8, 29, 0);
  const fired = [];
  const sch = new DailyScheduler({
    schedules: [{ id: 'sabah', at: '08:30', days: [now.getDay()], prompt: 'ozet' }],
    state, now: () => now, onDue: async (s) => fired.push(s.id)
  });
  assert.deepEqual(await sch.tick(), []);
  now = new Date(2026, 11, 21, 8, 31, 0);
  assert.deepEqual(await sch.tick(), ['sabah']);
  assert.deepEqual(await sch.tick(), []);
  now = new Date(2026, 11, 22, 8, 31, 0);
  assert.equal(now.getDay(), 2);
  assert.deepEqual(await sch.tick(), []);
});

test('skills: SKILL.md frontmatter listeleme', async () => {
  const dir = await tmpDir();
  await fs.mkdir(path.join(dir, 'whatsapp-kontrol'), { recursive: true });
  await fs.writeFile(path.join(dir, 'whatsapp-kontrol', 'SKILL.md'), '---\nname: WhatsApp Kontrol\ndescription: Mesaj okuma ve gonderme\n---\n\nGovde\n');
  const list = await listSkills(dir);
  assert.equal(list.length, 1);
  assert.equal(list[0].id, 'whatsapp-kontrol');
  assert.equal(list[0].name, 'WhatsApp Kontrol');
  assert.equal(list[0].description, 'Mesaj okuma ve gonderme');
  assert.deepEqual(await listSkills(path.join(dir, 'yok')), []);
});

test('profiles: work + personal dogrulanir ve render edilir', async () => {
  for (const name of ['work', 'personal']) {
    const p = await loadProfile(name);
    assert.equal(p.profile, name);
    assert.ok(['work', 'personal'].includes(p.machine.role));
  }
  const out = await tmpDir();
  const r = await renderProfile({ profileName: 'personal', overrides: { 'machine.label': 'EV', 'machine.displayName': 'Kisisel Bilgisayar', 'whatsapp.mode': 'draft' }, outRoot: out });
  assert.equal(r.label, 'EV');
  const files = await fs.readdir(path.join(out, 'personal', 'opencode'), { recursive: true });
  assert.ok(files.some((f) => String(f).endsWith('opencode.jsonc')));
  const cfgRaw = await fs.readFile(path.join(out, 'personal', 'opencode', 'opencode.jsonc'), 'utf8');
  const cfg = JSON.parse(cfgRaw.split('\n').filter((l) => !l.trim().startsWith('//')).join('\n'));
  assert.equal(cfg.permissions[0].effect, 'allow');
  assert.equal(cfg.model, 'opencode-go/muse-ember-1.1');
  assert.ok(!String(cfg.model).includes('#'));
  assert.ok(cfg.mcp.servers.windows);
  // M6: windows MCP timeout pinli; protocol/pool alansiz (auto probe + local varsayilan false) - docs/PROTOCOL-PIN.md
  assert.deepEqual(cfg.mcp.servers.windows.timeout, { startup: 45000, catalog: 30000, execution: 600000 });
  assert.equal('protocol' in cfg.mcp.servers.windows, false);
  assert.equal('pool' in cfg.mcp.servers.windows, false);
  assert.ok(cfg.providers.openrouter);
  assert.deepEqual(cfg.providers.openrouter.env, ['OPENROUTER_API_KEY']);
  assert.deepEqual(cfg.providers.openrouter.body.provider, { only: ['google-vertex/global'], allow_fallbacks: false });
  // D2: sir dosyalari icin hard-deny policies (tool.use; https://opencode.ai/docs/policies/)
  assert.ok(Array.isArray(cfg.policies) && cfg.policies.length > 0);
  assert.ok(cfg.policies.every((p) => p.action === 'tool.use' && p.effect === 'deny'));
  const polRes = cfg.policies.map((p) => p.resource);
  for (const tool of ['read', 'grep', 'glob']) {
    assert.ok(polRes.includes(`${tool}:*secrets*`), `${tool} secrets deny yok`);
    assert.ok(polRes.includes(`${tool}:*.env`), `${tool} .env deny yok`);
    assert.ok(polRes.includes(`${tool}:*control-token*`), `${tool} control-token deny yok`);
  }
  assert.ok(polRes.includes('shell:*secrets*'));
  assert.ok(polRes.includes('shell:*openrouter-key*'));
  assert.ok(polRes.includes('read:*opencode-password*'));
  const agents = await fs.readdir(path.join(out, 'personal', 'opencode', 'agents'));
  assert.deepEqual(agents.sort(), ['operator.md', 'researcher.md']);
  const op = await fs.readFile(path.join(out, 'personal', 'opencode', 'agents', 'operator.md'), 'utf8');
  assert.match(op, /^model: opencode-go\/muse-ember-1\.1#max$/m);
  const res = await fs.readFile(path.join(out, 'personal', 'opencode', 'agents', 'researcher.md'), 'utf8');
  assert.match(res, /^model: opencode-go\/muse-ember-1\.1#max$/m);
  const cmdWa = await fs.readFile(path.join(out, 'personal', 'opencode', 'commands', 'whatsapp.md'), 'utf8');
  assert.match(cmdWa, /^model: opencode-go\/muse-ember-1\.1#max$/m);
  assert.match(op, /`EV` \(Kisisel Bilgisayar\)/);
  assert.match(op, /taslağı kullanıcıya onaylat/);
  const settings = JSON.parse(await fs.readFile(path.join(out, 'personal', 'runtime', 'settings.json'), 'utf8'));
  assert.equal(settings.machine.label, 'EV');
  assert.equal(settings.whatsapp.mode, 'draft');
  // ince istemci kaynak ilkesi
  assert.equal(settings.resources.tier, 'thin');
  assert.equal(settings.resources.localLlm, false);
  assert.equal(settings.resources.controlPlaneNodeHeapMb, 160);
  const agentsMd = await fs.readFile(path.join(out, 'personal', 'opencode', 'AGENTS.md'), 'utf8');
  assert.match(agentsMd, /İnce istemci ilkesi/);
  assert.match(agentsMd, /headless Playwright kurulu değildir/);
  assert.match(op, /İnce istemci ilkesi/);
  // yedek zeka (OpenRouter) ayarlari: yalniz muse-ember-1.1 + max effort
  assert.equal(settings.fallback.model, 'meta/muse-ember-1.1');
  assert.deepEqual(settings.fallback.providerOnly, ['google-vertex/global']);
  assert.equal(settings.fallback.allowFallbacks, false);
  assert.equal(settings.fallback.reasoningEffort, 'max');
  assert.ok(settings.fallback.maxTokens >= 2000);
  assert.ok(settings.secretKeys.includes('OPENROUTER_API_KEY'));
  assert.match(agentsMd, /Yedek zekâ \(OpenRouter\)/);
  assert.match(agentsMd, /openrouter\/meta\/muse-ember-1\.1#max/);
  // birincil model politikasi (D1 kapatildi): her zaman Muse Ember 1.1 #max
  assert.equal(settings.opencode.defaultModel, 'opencode-go/muse-ember-1.1');
  assert.equal(settings.opencode.agentModel, 'opencode-go/muse-ember-1.1#max');
  assert.match(agentsMd, /Model politikası/);
  assert.match(agentsMd, /opencode-go\/muse-ember-1\.1#max/);
  const dr = await doctorKit();
  assert.equal(dr.ok, true, JSON.stringify(dr.problems));
});

test('jobs B1: hata siniflandirma, action blocked, text task_error fail', async () => {
  assert.equal(classifyJobError(new Error('opencode zaman asimi (600000 ms)')), 'timeout');
  assert.equal(classifyJobError(new Error('ETIMEDOUT')), 'timeout');
  assert.equal(classifyJobError(new Error('HTTP 401 unauthorized')), 'auth');
  assert.equal(classifyJobError(new Error('gecersiz api key')), 'auth');
  assert.equal(classifyJobError(new Error('connect ECONNREFUSED 127.0.0.1')), 'provider_unreachable');
  assert.equal(classifyJobError(new Error('getaddrinfo ENOTFOUND x')), 'provider_unreachable');
  assert.equal(classifyJobError(new Error('fetch failed')), 'provider_unreachable');
  assert.equal(classifyJobError(new Error('baska bir gorev hatasi')), 'task_error');

  const dir = await tmpDir();
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  const events = [];
  let fbCalls = 0;
  const q = new JobQueue({
    state, logger: nullLogger(), retries: 0,
    runner: async (job) => {
      if (job.prompt.includes('ACTIONFAIL')) throw new Error('connect ECONNREFUSED');
      if (job.prompt.includes('TIMEOUT')) throw new Error('zaman asimi oldu');
      throw new Error('gorev kendi hatasi');
    },
    fallbackRunner: async (job) => { fbCalls++; return { result: 'fb:' + job.prompt, fallback: 'openrouter', model: 'm' }; },
    onEvent: async (e, p) => { events.push([e, p.job.id]); }
  });
  const act = await q.enqueue({ prompt: 'ACTIONFAIL whatsapp gonder', kind: 'action' });
  await q.waitIdle(3000);
  const actJob = q.get(act.job.id);
  assert.equal(actJob.kind, 'action');
  assert.equal(actJob.status, 'blocked');
  assert.equal(actJob.errorCode, 'provider_unreachable');
  assert.equal(fbCalls, 0);
  assert.ok(events.some(([e, id]) => e === 'job.blocked' && id === act.job.id));

  const txt = await q.enqueue({ prompt: 'normal metin isi', kind: 'text' });
  await q.waitIdle(3000);
  const txtJob = q.get(txt.job.id);
  assert.equal(txtJob.status, 'failed');
  assert.equal(txtJob.errorCode, 'task_error');
  assert.equal(fbCalls, 0);

  const to = await q.enqueue({ prompt: 'TIMEOUT olan is', kind: 'text' });
  await q.waitIdle(3000);
  const toJob = q.get(to.job.id);
  assert.equal(toJob.status, 'completed');
  assert.equal(toJob.fallback, 'openrouter');
  assert.equal(toJob.errorCode, 'timeout');
  assert.equal(fbCalls, 1);
});

test('jobs B1: devre kesici 3 ardisik saglayici hatasindan sonra birincili atlar', async () => {
  const dir = await tmpDir();
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  let runnerCalls = 0; let fbCalls = 0;
  const q = new JobQueue({
    state, logger: nullLogger(), retries: 0,
    runner: async () => { runnerCalls++; throw new Error('connect ECONNREFUSED'); },
    fallbackRunner: async () => { fbCalls++; return { result: 'fb', fallback: 'openrouter', model: 'm' }; }
  });
  for (let i = 0; i < 4; i++) {
    const r = await q.enqueue({ prompt: 'is' + i, kind: 'text' });
    await q.waitIdle(3000);
    assert.equal(q.get(r.job.id).status, 'completed', 'is ' + i);
  }
  assert.equal(runnerCalls, 3);
  assert.equal(fbCalls, 4);
  assert.equal(q.circuitStatus().open, true);
});

test('jobs B5: cancel queued ve running (sonuc cancelled olur)', async () => {
  const dir = await tmpDir();
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  let release;
  const gate = new Promise((r) => { release = r; });
  const events = [];
  const q = new JobQueue({
    state, logger: nullLogger(), retries: 0,
    runner: async (job) => { await gate; return { result: 'ok:' + job.prompt }; },
    onEvent: async (e, p) => { events.push([e, p.job.id]); }
  });
  const first = await q.enqueue({ prompt: 'birinci' });
  const second = await q.enqueue({ prompt: 'ikinci' });
  // ikinci queued iken iptal
  const c2 = await q.cancel(second.job.id);
  assert.equal(c2.status, 'cancelled');
  // birinci running iken iptal iste
  for (let i = 0; i < 100 && q.get(first.job.id).status !== 'running'; i++) await new Promise((r) => setTimeout(r, 10));
  assert.equal(q.get(first.job.id).status, 'running');
  const c1 = await q.cancel(first.job.id);
  assert.equal(c1.status, 'running');
  assert.equal(c1.cancelRequested, true);
  release();
  await q.waitIdle(3000);
  assert.equal(q.get(first.job.id).status, 'cancelled');
  assert.equal(q.get(first.job.id).result, null);
  assert.equal(q.get(second.job.id).status, 'cancelled');
  assert.ok(events.some(([e, id]) => e === 'job.cancelled' && id === first.job.id));
  assert.ok(events.some(([e, id]) => e === 'job.cancelled' && id === second.job.id));
});

test('desktop-lock: acquire, heartbeat, release, TTL expiry', async () => {
  const dir = await tmpDir();
  const file = path.join(dir, 'state', 'desktop-lock.json');
  let t = 1000000;
  const lock = new DesktopLock(file, { now: () => t });
  assert.equal((await lock.status()).locked, false);
  const a = await lock.acquire('sahip-a', 10);
  assert.equal(a.acquired, true);
  const b = await lock.acquire('sahip-b', 10);
  assert.equal(b.acquired, false);
  assert.equal(b.owner, 'sahip-a');
  assert.equal((await lock.status()).owner, 'sahip-a');
  t += 5000;
  const hb = await lock.acquire('sahip-a', 10);
  assert.equal(hb.acquired, true);
  assert.equal((await lock.release('sahip-b')).released, false);
  assert.equal((await lock.release('sahip-a')).released, true);
  assert.equal((await lock.status()).locked, false);
  await lock.acquire('sahip-b', 10);
  t += 11000;
  assert.equal((await lock.status()).locked, false);
  const c = await lock.acquire('sahip-c', 10);
  assert.equal(c.acquired, true);
  assert.equal((await lock.status()).owner, 'sahip-c');
});

test('webhooks B7: HMAC imza, exponential backoff, kalici deliveries', async () => {
  const dir = await tmpDir();
  const file = path.join(dir, 'state.json');
  const state = new StateStore(file);
  await state.load();
  const delays = [];
  const seen = [];
  let attempts = 0;
  const fakeFetch = async (url, opts) => {
    attempts++;
    seen.push(opts);
    return { ok: attempts >= 3, status: attempts >= 3 ? 200 : 500 };
  };
  const secret = 'test-webhook-secret';
  const w = new WebhookDispatcher({
    targets: [{ url: 'http://x/hook', secret, events: ['job.completed'] }],
    fetchImpl: fakeFetch, retries: 2, retryDelayMs: 10, sleep: async (ms) => { delays.push(ms); }, state
  });
  const res = await w.deliver('job.completed', { job: { id: 'j9' } });
  assert.equal(res[0].ok, true);
  assert.equal(attempts, 3);
  assert.equal(delays.length, 2);
  assert.ok(delays[1] >= 20 && delays[0] >= 10 && delays[0] < 20, 'backoff artmali: ' + delays.join(','));
  const expected = 'sha256=' + crypto.createHmac('sha256', secret).update(String(seen[0].body), 'utf8').digest('hex');
  assert.equal(seen[0].headers['x-ajan-signature'], expected);
  assert.equal(seen[1].body, seen[0].body);
  assert.equal(state.data.deliveries.length, 1);
  assert.equal(state.data.deliveries[0].event, 'job.completed');
  // restart: yeni store + dispatcher gecmisi korur
  const state2 = new StateStore(file);
  await state2.load();
  const w2 = new WebhookDispatcher({ targets: [], state: state2 });
  assert.equal(w2.history.length, 1);
  assert.equal(w2.history[0].event, 'job.completed');
});

test('state B2: deliveries cap 200, idempotency 7 gun + silinmis budama', async () => {
  const dir = await tmpDir();
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  const nowIso = new Date().toISOString();
  const oldIso = new Date(Date.now() - 8 * 24 * 60 * 60 * 1000).toISOString();
  await state.mutate((d) => {
    d.deliveries = Array.from({ length: 250 }, (_, i) => ({ at: nowIso, event: 'e' + i, url: 'u', ok: true, status: 200 }));
    d.jobs.fresh = { id: 'fresh', status: 'completed', createdAt: nowIso };
    d.jobs.old = { id: 'old', status: 'completed', createdAt: oldIso };
    d.idempotency = { freshkey: 'fresh', oldkey: 'old', gonekey: 'yok-job' };
  });
  assert.equal(state.data.deliveries.length, 200);
  assert.equal(state.data.idempotency.freshkey, 'fresh');
  assert.equal(state.data.idempotency.oldkey, undefined);
  assert.equal(state.data.idempotency.gonekey, undefined);
});
