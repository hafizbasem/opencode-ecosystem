import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { spawn, execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';

import { createServer } from '../lib/server.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { nullLogger } from '../lib/logger.mjs';
import { DailyScheduler, zonedParts } from '../lib/scheduler.mjs';

const AJANCTL = fileURLToPath(new URL('../bin/ajanctl.mjs', import.meta.url));
const MCP_SERVER = fileURLToPath(new URL('../lib/mcp-server.mjs', import.meta.url));

async function startTestServer(opts = {}) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b3-'));
  const token = (opts.tokens && opts.tokens.admin) || 'test-token-0123456789abcdef';
  const logger = nullLogger();
  const store = new StateStore(path.join(dir, 'state.json'), { logger });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts); await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 100 });
  const limiter = new TokenBucketLimiter({ capacity: 1000, refillPerSec: 100 });
  const webhooks = new WebhookDispatcher({ targets: [], logger, state: store });
  const jobs = new JobQueue({ state: store, runner: async () => ({ result: 'ok' }), logger, onEvent: () => {} });
  const server = createServer({
    config: { profile: 'test', machine: { label: 'TEST' }, opencode: { agent: 'operator' }, controlPlane: { schedules: [] } },
    store, jobs, artifacts, knowledge, cache, limiter, logger, token,
    tokens: opts.tokens || undefined,
    readTokenExpiresAt: opts.readTokenExpiresAt || null,
    readTokenTtlHours: opts.readTokenTtlHours || null,
    probes: { collect: async () => ({ ok: true }) },
    webhooks, skills: { list: async () => [] },
    fallback: null,
    version: '2.0.0'
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  return {
    base: `http://127.0.0.1:${port}`, dir, store, artifacts, knowledge,
    auth: { authorization: `Bearer ${token}`, 'content-type': 'application/json' },
    stop: async () => { server.close(); server.closeAllConnections && server.closeAllConnections(); }
  };
}

function runAjanctl(args) {
  return new Promise((resolve, reject) => {
    execFile(process.execPath, [AJANCTL, ...args], { encoding: 'utf8' }, (err, stdout, stderr) => {
      if (err && typeof err.code !== 'number') return reject(err);
      resolve({ code: err ? err.code : 0, stdout: String(stdout || ''), stderr: String(stderr || '') });
    });
  });
}

// B11a
test('B11a: DELETE /v1/artifacts/:id siler, knowledge rebuild + search cache temizlenir; read token 403, yoksa 404', async () => {
  const adminTok = 'admin-token-0123456789abcdef';
  const readTok = 'read-token-fedcba9876543210';
  const t = await startTestServer({ tokens: { admin: adminTok, read: readTok } });
  try {
    const readAuth = { authorization: `Bearer ${readTok}`, 'content-type': 'application/json' };
    const created = await fetch(t.base + '/v1/artifacts', {
      method: 'POST', headers: t.auth,
      body: JSON.stringify({ title: 'Zebra Bakim Notu', content: 'zebrabakim icerigi burada', tags: ['b3'] })
    });
    assert.equal(created.status, 201);
    const art = (await created.json()).artifact;

    const before = await (await fetch(t.base + '/v1/search?q=zebrabakim', { headers: t.auth })).json();
    assert.ok(before.results.length >= 1, 'silme oncesi arama bulmali');

    const delRead = await fetch(t.base + '/v1/artifacts/' + art.id, { method: 'DELETE', headers: readAuth });
    assert.equal(delRead.status, 403);

    const del = await fetch(t.base + '/v1/artifacts/' + art.id, { method: 'DELETE', headers: t.auth });
    assert.equal(del.status, 200);
    const dj = await del.json();
    assert.equal(dj.ok, true);
    assert.equal(dj.deleted, art.id);

    const gone = await fetch(t.base + '/v1/artifacts/' + art.id, { headers: t.auth });
    assert.equal(gone.status, 404);
    const list = await (await fetch(t.base + '/v1/artifacts', { headers: t.auth })).json();
    assert.equal(list.artifacts.length, 0);

    // Rebuild + cache temizligi: ayni sorgu artik sonuc donmemeli
    const after = await (await fetch(t.base + '/v1/search?q=zebrabakim', { headers: t.auth })).json();
    assert.equal(after.results.length, 0);

    const delAgain = await fetch(t.base + '/v1/artifacts/' + art.id, { method: 'DELETE', headers: t.auth });
    assert.equal(delAgain.status, 404);
  } finally { await t.stop(); }
});

// L2
test('L2: suresi dolmus read token 401, admin 200; status auth expiry bilgisi token sizdirmadan doner', async () => {
  const adminTok = 'admin-token-0123456789abcdef';
  const readTok = 'read-token-fedcba9876543210';
  const pastIso = new Date(Date.now() - 60 * 1000).toISOString();
  const t = await startTestServer({ tokens: { admin: adminTok, read: readTok }, readTokenExpiresAt: pastIso, readTokenTtlHours: 24 });
  try {
    const readRes = await fetch(t.base + '/v1/status', { headers: { authorization: `Bearer ${readTok}` } });
    assert.equal(readRes.status, 401);
    assert.equal((await readRes.json()).error.code, 'unauthorized');

    const st = await fetch(t.base + '/v1/status', { headers: t.auth });
    assert.equal(st.status, 200);
    const sj = await st.json();
    assert.equal(sj.auth.scope, 'admin');
    assert.deepEqual(sj.auth.scopes, ['admin', 'read']);
    assert.equal(sj.auth.readTokenExpiresAt, pastIso);
    assert.equal(sj.auth.readTokenExpired, true);
    assert.equal(sj.auth.readTokenTtlHours, 24);
    assert.ok(!JSON.stringify(sj).includes(adminTok));
    assert.ok(!JSON.stringify(sj).includes(readTok));
  } finally { await t.stop(); }
});

test('L2: gelecege expiry read tokeni calistirir; expiry yoksa alanlar null (geriye uyum)', async () => {
  const adminTok = 'admin-token-0123456789abcdef';
  const readTok = 'read-token-fedcba9876543210';
  const future = new Date(Date.now() + 3600 * 1000);
  const t = await startTestServer({ tokens: { admin: adminTok, read: readTok }, readTokenExpiresAt: future, readTokenTtlHours: 720 });
  try {
    const readRes = await fetch(t.base + '/v1/status', { headers: { authorization: `Bearer ${readTok}` } });
    assert.equal(readRes.status, 200);
    const sj = await readRes.json();
    assert.equal(sj.auth.scope, 'read');
    assert.equal(sj.auth.readTokenExpiresAt, future.toISOString());
    assert.equal(sj.auth.readTokenExpired, false);
  } finally { await t.stop(); }

  const t2 = await startTestServer({ tokens: { admin: adminTok, read: readTok } });
  try {
    const sj = await (await fetch(t2.base + '/v1/status', { headers: { authorization: `Bearer ${readTok}` } })).json();
    assert.equal(sj.auth.readTokenExpiresAt, null);
    assert.equal(sj.auth.readTokenExpired, false);
    assert.equal(sj.auth.readTokenTtlHours, null);
  } finally { await t2.stop(); }
});

// B9 - scheduler tz
test('B9: zonedParts Europe/Istanbul 08:30 = 05:30 UTC karsiligi', () => {
  const p = zonedParts(new Date('2026-12-21T05:30:00Z'), 'Europe/Istanbul');
  assert.equal(p.time, '08:30');
  assert.equal(p.dateKey, '2026-12-21');
  assert.equal(p.weekday, 1); // 21 Ara 2026 Pazartesi
  const before = zonedParts(new Date('2026-12-21T05:29:00Z'), 'Europe/Istanbul');
  assert.equal(before.time, '08:29');
});

test('B9: scheduler tz ile 08:30 Istanbulda tetiklenir, bir kez; enabled=false ve gecersiz tz atlanir', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b3-sch-'));
  const state = new StateStore(path.join(dir, 'state.json'));
  await state.load();
  let now = new Date('2026-12-21T05:29:00Z'); // 08:29 Istanbul
  const fired = [];
  const sch = new DailyScheduler({
    schedules: [
      { id: 'istanbul-sabah', at: '08:30', tz: 'Europe/Istanbul', prompt: 'gunaydin' },
      { id: 'kapali', at: '08:30', tz: 'Europe/Istanbul', prompt: 'calisma', enabled: false },
      { id: 'bozuk-tz', at: '00:00', tz: 'Mars/Olympus_Mons', prompt: 'asla' }
    ],
    state, now: () => now, onDue: async (s) => fired.push(s.id)
  });
  assert.deepEqual(await sch.tick(), []);
  now = new Date('2026-12-21T05:30:00Z'); // 08:30 Istanbul = 05:30 UTC
  assert.deepEqual(await sch.tick(), ['istanbul-sabah']);
  assert.deepEqual(await sch.tick(), [], 'ayni gun ikinci kez tetiklenmemeli');
  assert.deepEqual(fired, ['istanbul-sabah']);
  assert.equal(state.data.schedules['istanbul-sabah'], '2026-12-21');
  assert.equal(state.data.schedules['kapali'], undefined);
});

// B11b CLI
test('B11b: ajanctl jobs (--state-file ve --root), logs --tail', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b3-cli-'));
  const stateDir = path.join(dir, 'state');
  await fs.mkdir(stateDir, { recursive: true });
  const stateFile = path.join(stateDir, 'state.json');
  await fs.writeFile(stateFile, JSON.stringify({
    version: 1,
    jobs: {
      a: { id: 'a', status: 'completed', prompt: 'birinci' },
      b: { id: 'b', status: 'failed', prompt: 'ikinci' }
    },
    jobOrder: ['a', 'b'], idempotency: {}, schedules: {}
  }), 'utf8');

  const r1 = await runAjanctl(['jobs', '--state-file', stateFile]);
  assert.equal(r1.code, 0, r1.stderr);
  const j1 = JSON.parse(r1.stdout);
  assert.equal(j1.total, 2);
  assert.deepEqual(j1.jobs.map((j) => j.id), ['b', 'a']);

  const r2 = await runAjanctl(['jobs', '--root', dir, '--limit', '1']);
  assert.equal(r2.code, 0, r2.stderr);
  assert.deepEqual(JSON.parse(r2.stdout).jobs.map((j) => j.id), ['b']);

  const logFile = path.join(dir, 'agentd.jsonl');
  await fs.writeFile(logFile, 'L1\nL2\nL3\nL4\nL5\n', 'utf8');
  const r3 = await runAjanctl(['logs', '--log-file', logFile, '--tail', '2']);
  assert.equal(r3.code, 0, r3.stderr);
  assert.deepEqual(r3.stdout.trim().split(/\r?\n/), ['L4', 'L5']);
});

test('B11b: ajanctl revoke yalniz agent tokeni siler, admin dosyasina dokunmaz ve token sizdirmaz', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b3-revoke-'));
  const agentFile = path.join(dir, 'agent-token.txt');
  const adminFile = path.join(dir, 'control-token.txt');
  const agentVal = 'agent-secret-value-1234567890';
  const adminVal = 'admin-secret-value-1234567890';
  await fs.writeFile(agentFile, agentVal + '\n', 'utf8');
  await fs.writeFile(adminFile, adminVal + '\n', 'utf8');

  const r = await runAjanctl(['revoke', '--agent-token', '--secrets-dir', dir]);
  assert.equal(r.code, 0, r.stderr);
  const out = JSON.parse(r.stdout);
  assert.equal(out.ok, true);
  assert.equal(out.revoked, 'agent');
  assert.equal(out.deleted, true);
  assert.equal(out.adminTokenUntouched, true);
  assert.ok(Array.isArray(out.steps) && out.steps.length >= 3);
  assert.ok(!r.stdout.includes(agentVal) && !r.stdout.includes(adminVal), 'token degeri ciktiya yazilmamali');
  await assert.rejects(fs.access(agentFile));
  assert.equal((await fs.readFile(adminFile, 'utf8')).trim(), adminVal, 'admin token dosyasi ayni kalmali');

  // --admin bayragi reddedilir ve hicbir sey silinmez
  await fs.writeFile(agentFile, agentVal + '\n', 'utf8');
  const bad = await runAjanctl(['revoke', '--admin', '--secrets-dir', dir]);
  assert.notEqual(bad.code, 0);
  await fs.access(agentFile);
});

test('B11b: ajanctl restore komutu uretir ama gercek restore kosmaz (hedef olusmaz)', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b3-restore-'));
  const target = path.join(dir, 'restore-hedefi');
  const r = await runAjanctl(['restore', '--target', target, '--snapshot', 'latest']);
  assert.equal(r.code, 0, r.stderr);
  const out = JSON.parse(r.stdout);
  assert.equal(out.ok, true);
  assert.equal(out.dryRun, true);
  assert.equal(out.scriptExists, true);
  assert.match(out.command, /backup-restic\.ps1/);
  assert.match(out.command, /-Restore/);
  assert.ok(out.command.includes(target));
  assert.match(out.note, /calistirilmadi/);
  await assert.rejects(fs.access(target), 'restore gercekten kosmamali; hedef klasor olusmamali');
});

// M1 MCP e2e
test('M1: MCP stdio e2e initialize + notifications + tools/list + tools/call ask (spawn)', async () => {
  const seen = [];
  const stub = http.createServer((req, res) => {
    const u = new URL(req.url || '/', 'http://127.0.0.1');
    seen.push({ method: req.method, path: u.pathname, auth: req.headers.authorization || '' });
    const send = (code, obj) => {
      const body = JSON.stringify(obj);
      res.writeHead(code, { 'content-type': 'application/json' });
      res.end(body);
    };
    if (u.pathname === '/v1/status') return send(200, { ok: true, stub: 'status' });
    if (u.pathname === '/v1/ask') {
      let raw = '';
      req.on('data', (c) => { raw += c; });
      req.on('end', () => {
        let prompt = '';
        try { prompt = JSON.parse(raw).prompt || ''; } catch { /* yok */ }
        send(200, { ok: true, text: 'stub-cevap: ' + prompt, model: 'stub-model' });
      });
      return;
    }
    return send(404, { error: { code: 'not_found', message: 'stub 404' } });
  });
  await new Promise((resolve) => stub.listen(0, '127.0.0.1', resolve));
  const { port } = stub.address();

  const child = spawn(process.execPath, [MCP_SERVER], {
    env: { ...process.env, AJAN_AGENTD_URL: `http://127.0.0.1:${port}`, AJAN_AGENT_TOKEN: 'mcp-test-token-0123456789' },
    stdio: ['pipe', 'pipe', 'pipe']
  });
  let buf = '';
  const lines = [];
  const waiters = [];
  child.stdout.setEncoding('utf8');
  child.stdout.on('data', (chunk) => {
    buf += chunk;
    let idx;
    while ((idx = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, idx).trim();
      buf = buf.slice(idx + 1);
      if (!line) continue;
      if (waiters.length) waiters.shift()(line);
      else lines.push(line);
    }
  });
  const nextLine = () => new Promise((resolve, reject) => {
    if (lines.length) return resolve(lines.shift());
    const timer = setTimeout(() => reject(new Error('MCP satiri zaman asimi (5sn)')), 5000);
    waiters.push((l) => { clearTimeout(timer); resolve(l); });
  });
  const send = (obj) => child.stdin.write(JSON.stringify(obj) + '\n');

  try {
    send({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'b3-test', version: '0' } } });
    const init = JSON.parse(await nextLine());
    assert.equal(init.jsonrpc, '2.0');
    assert.equal(init.id, 1);
    assert.equal(typeof init.result.protocolVersion, 'string');
    assert.ok(init.result.capabilities && typeof init.result.capabilities.tools === 'object');
    assert.equal(init.result.serverInfo.name, 'ajan-agentd-mcp');

    // Bildirim yanit uretmemeli: siradaki satir tools/list cevabi olmali
    send({ jsonrpc: '2.0', method: 'notifications/initialized' });
    send({ jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} });
    const list = JSON.parse(await nextLine());
    assert.equal(list.id, 2);
    // v3.2: 6 cekirdek arac + 7 OpenCode kopru araci (memory_search/save, artifact_save/get, desktop_lock, fleet_status, guardian_events)
    assert.deepEqual(list.result.tools.map((t) => t.name), [
      'status', 'ask', 'artifacts_search', 'jobs_list', 'tasks_get', 'confirm_action',
      'memory_search', 'memory_save', 'artifact_save', 'artifact_get', 'desktop_lock', 'fleet_status', 'guardian_events'
    ]);
    for (const t of list.result.tools) assert.ok(t.inputSchema && t.inputSchema.type === 'object', t.name);

    send({ jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'ask', arguments: { prompt: 'merhaba' } } });
    const call = JSON.parse(await nextLine());
    assert.equal(call.id, 3);
    const text = call.result.content[0].text;
    assert.equal(JSON.parse(text).text, 'stub-cevap: merhaba');
    const askSeen = seen.find((s) => s.path === '/v1/ask');
    assert.ok(askSeen && askSeen.auth === 'Bearer <REDACTED_BEARER_TOKEN>', 'MCP agentd cagrisina token tasimali');

    send({ jsonrpc: '2.0', id: 4, method: 'tools/call', params: { name: 'yok-boyle-arac', arguments: {} } });
    const bad = JSON.parse(await nextLine());
    assert.equal(bad.id, 4);
    assert.equal(bad.error.code, -32602);
  } finally {
    child.kill();
    stub.close();
    stub.closeAllConnections && stub.closeAllConnections();
  }
});
