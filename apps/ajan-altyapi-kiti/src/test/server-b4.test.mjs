import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

import { createServer } from '../lib/server.mjs';
import { AuditStore, verifyChain, computeAuditHash, AUDIT_GENESIS_HASH } from '../lib/audit.mjs';
import { createMcpHandler, MCP_TOOLS } from '../lib/mcp-server.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { nullLogger } from '../lib/logger.mjs';

// ---------- P3 audit birim testleri ----------

test('audit P3: hash-chain yazilir, seq/prevHash baglari ve hash dogrulanir; restart sonrasi devam eder', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b4-audit-'));
  const file = path.join(dir, 'audit', 'audit.jsonl');
  const logger = nullLogger();
  const store = new AuditStore({ file, logger });
  await store.init();

  const r1 = await store.append('job.completed', 'agentd', { jobId: 'j1', status: 'completed' });
  const r2 = await store.append('admin.kill', 'admin', { scope: 'all', cancelled: 2 });
  await store.flush();

  assert.equal(r1.seq, 1);
  assert.equal(r1.prevHash, AUDIT_GENESIS_HASH);
  assert.equal(r2.seq, 2);
  assert.equal(r2.prevHash, r1.hash);
  assert.match(r1.hash, /^[0-9a-f]{64}$/);

  // hash formulu elle dogrulanir: sha256(prevHash + JSON govde)
  const body1 = { ts: r1.ts, seq: r1.seq, prevHash: r1.prevHash, event: r1.event, actor: r1.actor, detail: r1.detail };
  assert.equal(computeAuditHash(body1), r1.hash);

  const records = await store.readAll();
  assert.equal(records.length, 2);
  assert.deepEqual(Object.keys(records[0]), ['ts', 'seq', 'prevHash', 'hash', 'event', 'actor', 'detail']);
  const v = verifyChain(records);
  assert.equal(v.ok, true);
  assert.equal(v.valid, true);
  assert.equal(v.count, 2);

  // Yeni instance ayni dosyadan devam etmeli (seq zinciri kopmaz)
  const store2 = new AuditStore({ file, logger });
  await store2.init();
  const r3 = await store2.append('auth.rejected', 'anonymous', { method: 'GET', path: '/v1/status', reason: 'invalid_token' });
  assert.equal(r3.seq, 3);
  assert.equal(r3.prevHash, r2.hash);
  assert.equal((await store2.verify()).ok, true);
  assert.equal(verifyChain(file).ok, true, 'verifyChain dosya yolu ile de calismali');

  const tail = await store2.tail(2);
  assert.deepEqual(tail.map((r) => r.seq), [2, 3]);
});

test('audit P3: kurcalama (detail degistirme, kayit silme, bozuk satir) zinciri bozar ve yakalanir', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b4-tamper-'));
  const file = path.join(dir, 'audit.jsonl');
  const store = new AuditStore({ file, logger: nullLogger() });
  await store.append('job.completed', 'agentd', { jobId: 'j1' });
  await store.append('artifact.deleted', 'admin', { id: 'a1' });
  await store.append('admin.kill', 'admin', { cancelled: 0 });
  const records = await store.readAll();
  assert.equal(verifyChain(records).ok, true);

  // icerik kurcalama -> hash_mismatch
  const tampered = JSON.parse(JSON.stringify(records));
  tampered[1].detail = { id: 'degisti' };
  const v1 = verifyChain(tampered);
  assert.equal(v1.ok, false);
  assert.equal(v1.brokenAt.index, 1);
  assert.equal(v1.brokenAt.reason, 'hash_mismatch');

  // orta kaydi silme -> seq/prevHash kopar
  const deleted = [records[0], records[2]];
  const v2 = verifyChain(deleted);
  assert.equal(v2.ok, false);
  assert.equal(v2.brokenAt.index, 1);

  // dosyada satir kurcalama + bozuk JSON
  const badFile = path.join(dir, 'bozuk.jsonl');
  const lines = (await fs.readFile(file, 'utf8')).trim().split('\n');
  const forged = JSON.parse(lines[0]);
  forged.detail = { jobId: 'sahte' };
  lines[0] = JSON.stringify(forged);
  await fs.writeFile(badFile, lines.join('\n') + '\n', 'utf8');
  assert.equal(verifyChain(badFile).ok, false);
  assert.equal((await new AuditStore({ file: badFile }).verify()).ok, false);

  const corruptFile = path.join(dir, 'corrupt.jsonl');
  await fs.writeFile(corruptFile, lines[0] + '\n{bozuk-json\n', 'utf8');
  const v3 = verifyChain(corruptFile);
  assert.equal(v3.ok, false);
  assert.equal(v3.brokenAt.reason, 'invalid_json');
});

test('audit P3: appendSafe best-effort - yazilamayan dosyada hata firlatmaz, null doner', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b4-safe-'));
  const blocker = path.join(dir, 'blocker');
  await fs.writeFile(blocker, 'dosya', 'utf8');
  const store = new AuditStore({ file: path.join(blocker, 'audit.jsonl'), logger: nullLogger() });
  assert.equal(await store.appendSafe('job.completed', 'agentd', { jobId: 'j1' }), null);
  await assert.rejects(store.append('job.completed', 'agentd', { jobId: 'j1' }));
});

// ---------- P3 sunucu entegrasyonu ----------

async function startServer(opts = {}) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-b4-server-'));
  const logger = nullLogger();
  let releaseGateFn = null;
  const gate = new Promise((resolve) => { releaseGateFn = resolve; });
  const store = new StateStore(path.join(dir, 'state.json'), { logger });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 100 });
  const limiter = new TokenBucketLimiter({ capacity: 1000, refillPerSec: 100 });
  const webhooks = new WebhookDispatcher({ targets: [], logger, state: store });
  const runner = async (job) => {
    if (job.prompt.includes('yavas-is')) await gate;
    if (job.prompt.includes('fail')) throw new Error('bilerek hata');
    return { result: 'tamam: ' + job.prompt };
  };
  const jobs = new JobQueue({ state: store, runner, logger, retries: 0, onEvent: (e, p) => webhooks.deliver(e, p) });
  const adminTok = 'admin-token-b4-0123456789abcdef';
  const readTok = 'read-token-b4-fedcba9876543210';
  const auditStore = opts.audit === false ? null : new AuditStore({ file: path.join(dir, 'audit', 'audit.jsonl'), logger });
  if (auditStore) await auditStore.init();
  const server = createServer({
    config: { profile: 'test', machine: { label: 'TEST' }, opencode: { agent: 'operator' }, controlPlane: { schedules: [] } },
    store, jobs, artifacts, knowledge, cache, limiter, logger, token: adminTok,
    tokens: { admin: adminTok, read: readTok },
    audit: auditStore || undefined,
    probes: { collect: async () => ({ ok: true }) },
    webhooks, skills: { list: async () => [] },
    fallback: null,
    version: '2.0.0'
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  return {
    base: `http://127.0.0.1:${port}`, dir, jobs, store, auditStore,
    auditFile: path.join(dir, 'audit', 'audit.jsonl'),
    adminTok, readTok,
    auth: { authorization: `Bearer ${adminTok}`, 'content-type': 'application/json' },
    readAuth: { authorization: `Bearer ${readTok}`, 'content-type': 'application/json' },
    releaseGate: () => { if (releaseGateFn) releaseGateFn(); },
    stop: async () => {
      if (releaseGateFn) releaseGateFn();
      await jobs.waitIdle(3000);
      server.close();
      server.closeAllConnections && server.closeAllConnections();
    }
  };
}

async function waitForStatus(jobs, id, wanted, timeoutMs = 3000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const j = jobs.get(id);
    if (j && wanted.includes(j.status)) return j;
    await new Promise((r) => setTimeout(r, 10));
  }
  throw new Error('job durumu zaman asimi: ' + id + ' beklenen ' + wanted.join(','));
}

test('audit P3: job.completed/failed/blocked/cancelled, admin.kill, 401 ve artifact DELETE audit\'e yazilir; GET /v1/audit admin-only', async () => {
  const t = await startServer({});
  try {
    // 401 -> auth.rejected yazilmali
    const noAuth = await fetch(t.base + '/v1/audit');
    assert.equal(noAuth.status, 401);
    const badTok = await fetch(t.base + '/v1/status', { headers: { authorization: 'Bearer yanlis-token-1234567890' } });
    assert.equal(badTok.status, 401);

    // read token audit'i okuyamaz (403), admin okur
    const readRes = await fetch(t.base + '/v1/audit', { headers: t.readAuth });
    assert.equal(readRes.status, 403);

    const first = await (await fetch(t.base + '/v1/audit', { headers: t.auth })).json();
    assert.equal(first.chain.ok, true);
    assert.ok(first.records.length >= 2, '401 kayitlari olmali: ' + JSON.stringify(first.records));
    assert.ok(first.records.every((r) => r.event === 'auth.rejected'));
    assert.ok(first.records.every((r) => r.actor === 'anonymous'));

    // artifact DELETE
    const created = await fetch(t.base + '/v1/artifacts', {
      method: 'POST', headers: t.auth,
      body: JSON.stringify({ title: 'Audit Notu', content: 'audit silme icerigi' })
    });
    assert.equal(created.status, 201);
    const artId = (await created.json()).artifact.id;
    const del = await fetch(t.base + '/v1/artifacts/' + artId, { method: 'DELETE', headers: t.auth });
    assert.equal(del.status, 200);

    // yavas is + kuyruktaki is: DELETE ile cancelled
    const slowRes = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'yavas-is audit' }) });
    assert.equal(slowRes.status, 202);
    const slowJob = (await slowRes.json()).job;
    await waitForStatus(t.jobs, slowJob.id, ['running']);
    const queuedRes = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'iptal-edilecek-is' }) });
    const queuedJob = (await queuedRes.json()).job;
    const cancelRes = await fetch(t.base + '/v1/jobs/' + queuedJob.id, { method: 'DELETE', headers: t.auth });
    assert.equal(cancelRes.status, 200);
    assert.equal((await cancelRes.json()).job.status, 'cancelled');
    t.releaseGate();
    await t.jobs.waitIdle(5000);
    assert.equal(t.jobs.get(slowJob.id).status, 'completed');
    assert.equal(t.jobs.get(queuedJob.id).status, 'cancelled');

    // basari / basarisiz metin / bloklu eylem isi
    for (const [prompt, kind, expected] of [
      ['audit basari isi', 'text', 'completed'],
      ['audit fail isi', 'text', 'failed'],
      ['audit fail eylemi', 'action', 'blocked']
    ]) {
      const r = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt, kind }) });
      assert.equal(r.status, 202);
      const job = (await r.json()).job;
      await t.jobs.waitIdle(5000);
      assert.equal(t.jobs.get(job.id).status, expected, prompt);
    }

    // kill switch
    const kill = await fetch(t.base + '/v1/admin/kill', { method: 'POST', headers: t.auth, body: JSON.stringify({ scope: 'all' }) });
    assert.equal(kill.status, 200);

    const auditRes = await fetch(t.base + '/v1/audit?tail=100', { headers: t.auth });
    assert.equal(auditRes.status, 200);
    const body = await auditRes.json();
    assert.equal(body.chain.ok, true, 'zincir saglam olmali: ' + JSON.stringify(body.chain));
    assert.equal(body.verified, true);
    const events = body.records.map((r) => r.event);
    for (const expected of ['auth.rejected', 'artifact.deleted', 'job.cancelled', 'job.completed', 'job.failed', 'job.blocked', 'admin.kill']) {
      assert.ok(events.includes(expected), 'eksik audit olayi: ' + expected + ' (var olanlar: ' + events.join(',') + ')');
    }
    const delRec = body.records.find((r) => r.event === 'artifact.deleted');
    assert.equal(delRec.detail.id, artId);
    assert.equal(delRec.actor, 'admin');
    const cancelRec = body.records.find((r) => r.event === 'job.cancelled');
    assert.equal(cancelRec.detail.jobId, queuedJob.id);
    const killRec = body.records.find((r) => r.event === 'admin.kill');
    assert.equal(killRec.actor, 'admin');
    assert.equal(killRec.detail.scope, 'all');
    // seq'ler 1'den kesintisiz artar
    body.records.forEach((r, i) => assert.equal(r.seq, i + 1));

    // tail=N son kayitlari doner, zincir durumu tam dosyaya gore dogrulanir
    const tailRes = await (await fetch(t.base + '/v1/audit?tail=2', { headers: t.auth })).json();
    assert.equal(tailRes.records.length, 2);
    assert.equal(tailRes.records[1].event, 'admin.kill');
    assert.equal(tailRes.chain.ok, true);
    assert.equal(tailRes.chain.count, body.total);

    // dosyada token degeri gecmemeli; diskten dogrulama da gecer
    const fileText = await fs.readFile(t.auditFile, 'utf8');
    assert.ok(!fileText.includes(t.adminTok) && !fileText.includes(t.readTok), 'audit dosyasina token yazilmamali');
    assert.equal(verifyChain(t.auditFile).ok, true);
    assert.equal(verifyChain(body.records).ok, true);
  } finally {
    await t.stop();
  }
});

test('audit P3: audit tanimsiz sunucuda GET /v1/audit 503, job akisi yine calisir', async () => {
  const t = await startServer({ audit: false });
  try {
    const res = await fetch(t.base + '/v1/audit', { headers: t.auth });
    assert.equal(res.status, 503);
    assert.equal((await res.json()).error.code, 'audit_unavailable');

    const created = await fetch(t.base + '/v1/jobs', { method: 'POST', headers: t.auth, body: JSON.stringify({ prompt: 'auditsiz basari isi' }) });
    assert.equal(created.status, 202);
    const job = (await created.json()).job;
    await t.jobs.waitIdle(5000);
    assert.equal(t.jobs.get(job.id).status, 'completed');
  } finally {
    await t.stop();
  }
});

// ---------- B4 MCP Tasks + MRTR ----------

function makeMcp() {
  const calls = [];
  const jobs = new Map();
  let askMode = 'ok';
  const fetchFn = async (url, opts = {}) => {
    const u = new URL(url);
    const method = opts.method || 'GET';
    let body = null;
    if (opts.body) { try { body = JSON.parse(opts.body); } catch { body = null; } }
    calls.push({ method, path: u.pathname, auth: (opts.headers && opts.headers.authorization) || '', body });
    const respond = (status, obj) => ({ status, ok: status >= 200 && status < 300, text: async () => JSON.stringify(obj) });
    if (u.pathname === '/v1/ask') {
      if (askMode === 'timeout') {
        const err = new Error('timed out');
        err.name = 'TimeoutError';
        throw err;
      }
      return respond(200, { ok: true, text: 'stub-cevap: ' + (body && body.prompt), model: 'stub-model' });
    }
    if (u.pathname === '/v1/jobs' && method === 'POST') {
      const id = 'job_mcp_' + (jobs.size + 1);
      const job = { id, status: 'queued', prompt: body && body.prompt, result: null, error: null, createdAt: new Date().toISOString(), updatedAt: new Date().toISOString() };
      jobs.set(id, job);
      return respond(202, { job: { ...job }, duplicate: false });
    }
    const jobMatch = /^\/v1\/jobs\/([^/]+)$/.exec(u.pathname);
    if (jobMatch && method === 'GET') {
      const job = jobs.get(decodeURIComponent(jobMatch[1]));
      if (!job) return respond(404, { error: { code: 'not_found', message: 'job bulunamadi' } });
      return respond(200, { job: { ...job } });
    }
    return respond(404, { error: { code: 'not_found', message: 'stub 404' } });
  };
  const handle = createMcpHandler({ baseUrl: 'http://agentd.test', token: 'mcp-token-b4-0123456789', fetchFn });
  return {
    calls, jobs, handle,
    setAskMode: (m) => { askMode = m; },
    call: (id, name, args, extraParams = {}) => handle({ jsonrpc: '2.0', id, method: 'tools/call', params: { name, arguments: args, ...extraParams } }),
    textOf: (result) => JSON.parse(result.content[0].text)
  };
}

test('MCP B4: tools/list tasks_get + confirm_action icerir; ask varsayilan davranisi korunur', async () => {
  const m = makeMcp();
  const list = await m.handle({ jsonrpc: '2.0', id: 1, method: 'tools/list', params: {} });
  // v3.2: 6 cekirdek arac + 7 OpenCode kopru araci (memory_search/save, artifact_save/get, desktop_lock, fleet_status, guardian_events)
  assert.deepEqual(list.result.tools.map((t) => t.name), [
    'status', 'ask', 'artifacts_search', 'jobs_list', 'tasks_get', 'confirm_action',
    'memory_search', 'memory_save', 'artifact_save', 'artifact_get', 'desktop_lock', 'fleet_status', 'guardian_events'
  ]);
  assert.ok(MCP_TOOLS.find((t) => t.name === 'tasks_get').inputSchema.required.includes('taskId'));
  const confirm = MCP_TOOLS.find((t) => t.name === 'confirm_action');
  assert.ok(confirm.inputSchema.required.includes('action') && confirm.inputSchema.required.includes('target'));

  const call = await m.call(2, 'ask', { prompt: 'merhaba' });
  assert.equal(m.textOf(call.result).text, 'stub-cevap: merhaba');
  const askSeen = m.calls.find((c) => c.path === '/v1/ask');
  assert.ok(askSeen && askSeen.auth === 'Bearer mcp-token-b4-0123456789');
  assert.equal(m.calls.filter((c) => c.path === '/v1/jobs').length, 0, 'varsayilan ask job acmamali');
});

test('MCP M2a Tasks: ask wait=false arka planda job acar {taskId,status:running}; tasks_get terminalde sonucu doner', async () => {
  const m = makeMcp();
  const started = await m.call(1, 'ask', { prompt: 'uzun is promptu', wait: false });
  const startedPayload = m.textOf(started.result);
  assert.equal(started.result.taskId, startedPayload.taskId);
  assert.ok(startedPayload.taskId, 'taskId donmeli');
  assert.equal(startedPayload.status, 'running');
  assert.equal(started.result.status, 'running');
  assert.equal(m.calls.filter((c) => c.path === '/v1/ask').length, 0, 'wait=false /v1/ask cagirmamali');
  const postJob = m.calls.find((c) => c.method === 'POST' && c.path === '/v1/jobs');
  assert.ok(postJob && postJob.body.prompt === 'uzun is promptu');

  // henuz bitmedi: running durumu, sonuc yok
  m.jobs.get(startedPayload.taskId).status = 'running';
  const running = await m.call(2, 'tasks_get', { taskId: startedPayload.taskId });
  const runningPayload = m.textOf(running.result);
  assert.equal(runningPayload.status, 'running');
  assert.equal(runningPayload.result, null);
  assert.equal(runningPayload.done, false);

  // terminal: completed + result
  const job = m.jobs.get(startedPayload.taskId);
  job.status = 'completed';
  job.result = 'is-sonucu-42';
  job.finishedAt = new Date().toISOString();
  const done = await m.call(3, 'tasks_get', { taskId: startedPayload.taskId });
  const donePayload = m.textOf(done.result);
  assert.equal(donePayload.status, 'completed');
  assert.equal(donePayload.result, 'is-sonucu-42');
  assert.equal(donePayload.done, true);

  // waitMs ile poll: is bir sure sonra bitsin, tasks_get terminali beklesin
  const started2 = m.textOf((await m.call(4, 'ask', { prompt: 'poll isi', wait: false })).result);
  const pollPromise = m.call(5, 'tasks_get', { taskId: started2.taskId, waitMs: 3000 });
  setTimeout(() => {
    const j2 = m.jobs.get(started2.taskId);
    j2.status = 'completed';
    j2.result = 'poll-sonucu';
  }, 400);
  const polled = m.textOf((await pollPromise).result);
  assert.equal(polled.status, 'completed');
  assert.equal(polled.result, 'poll-sonucu');

  // hatalar: taskId yok -> -32602; bilinmeyen job -> arac hatasi 404
  const missing = await m.call(6, 'tasks_get', {});
  assert.equal(missing.error.code, -32602);
  const notFound = await m.call(7, 'tasks_get', { taskId: 'yok-boyle-job' });
  assert.equal(notFound.result.isError, true);
  assert.equal(m.textOf(notFound.result).status, 404);
});

test('MCP M2a Tasks: ask sonuclanmazsa (timeout) is arka planda job olarak baslatilir', async () => {
  const m = makeMcp();
  m.setAskMode('timeout');
  const res = await m.call(1, 'ask', { prompt: 'takilan soru' });
  const payload = m.textOf(res.result);
  assert.equal(payload.status, 'running');
  assert.ok(payload.taskId);
  assert.equal(payload.fallbackFromAsk, true);
  assert.equal(m.calls.filter((c) => c.method === 'POST' && c.path === '/v1/jobs').length, 1);
});

test('MCP M2b MRTR: confirm_action ilk cagrida input_required doner, inputResponses approved:true ikinci cagrida onay kaydi doner', async () => {
  const m = makeMcp();
  const first = await m.call(1, 'confirm_action', { action: 'mesaj-gonder', target: 'ahmet' });
  assert.equal(first.result.resultType, 'input_required');
  assert.equal(first.result.status, 'input_required');
  assert.ok(Array.isArray(first.result.inputRequests) && first.result.inputRequests.length >= 1);
  const req = first.result.inputRequests[0];
  assert.ok(req.id, 'inputRequests[0].id olmali');
  assert.match(req.message, /mesaj-gonder/);
  assert.match(req.message, /ahmet/);
  assert.match(req.question, /Onay/);
  const firstText = m.textOf(first.result);
  assert.equal(firstText.resultType, 'input_required');
  assert.equal(firstText.inputRequests[0].id, req.id);
  assert.equal(m.calls.length, 0, 'confirm_action agentd cagrisi yapmamali (demo)');

  // ikinci cagri: params seviyesinde inputResponses (MRTR bicimi)
  const second = await m.call(2, 'confirm_action', { action: 'mesaj-gonder', target: 'ahmet' }, { inputResponses: { approved: true } });
  assert.equal(second.result.approved, true);
  assert.equal(second.result.status, 'completed');
  assert.equal(second.result.resultType, 'completed');
  const secondText = m.textOf(second.result);
  assert.equal(secondText.approved, true);
  assert.equal(secondText.confirmation.action, 'mesaj-gonder');
  assert.equal(secondText.confirmation.target, 'ahmet');
  assert.equal(secondText.confirmation.approved, true);
  assert.ok(secondText.recordedAt);
  assert.match(secondText.message, /dis aksiyon yapilmadi/);
});

test('MCP M2b MRTR: inputResponses requestId ile eslenir; action/target ikinci cagrida olmasa da ilk cagridan alinir; red ve eksik arguman', async () => {
  const m = makeMcp();
  const first = await m.call(1, 'confirm_action', { action: 'dosya-sil', target: '/tmp/ornek.txt' });
  const reqId = first.result.inputRequests[0].id;

  const second = await m.call(2, 'confirm_action', { inputResponses: { [reqId]: { approved: true } } });
  const payload = m.textOf(second.result);
  assert.equal(payload.approved, true);
  assert.equal(payload.action, 'dosya-sil');
  assert.equal(payload.target, '/tmp/ornek.txt');
  assert.equal(payload.confirmationId, reqId);

  // red
  await m.call(3, 'confirm_action', { action: 'mesaj-gonder', target: 'veli' });
  const rejected = await m.call(4, 'confirm_action', { action: 'mesaj-gonder', target: 'veli', inputResponses: { approved: false } });
  const rejectedPayload = m.textOf(rejected.result);
  assert.equal(rejectedPayload.approved, false);
  assert.equal(rejectedPayload.status, 'rejected');

  // eksik action/target (ilk cagri) -> -32602
  const missing = await m.call(5, 'confirm_action', { action: 'sadece-action' });
  assert.equal(missing.error.code, -32602);
});
