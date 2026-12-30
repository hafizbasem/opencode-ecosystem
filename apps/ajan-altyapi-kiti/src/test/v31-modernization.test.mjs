import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  MCP_PROTOCOL_VERSION, SUPPORTED_MCP_PROTOCOLS, MCP_TOOLS,
  negotiateProtocolVersion, createMcpHandler
} from '../lib/mcp-server.mjs';
import { StateStore } from '../lib/state.mjs';
import { readSecretFile, writeSecretFile, clearSecretCache } from '../lib/secrets.mjs';
import { loadProfile, detectProfileForHost } from '../lib/config.mjs';
import { buildOpenCodeConfig } from '../lib/render.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { DesktopLock } from '../lib/desktop-lock.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { createServer } from '../lib/server.mjs';
import { nullLogger } from '../lib/logger.mjs';
import { parseArgs as parseEvalArgs, main as runEvalMain } from '../../scripts/eval-replay.mjs';

const KIT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

async function makeV31Server() {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v31-srv-'));
  const store = new StateStore(path.join(dir, 'state', 'state.json'), { logger: nullLogger() });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger: nullLogger() }).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000 });
  const limiter = new TokenBucketLimiter({ capacity: 200, refillPerSec: 100 });
  const jobs = new JobQueue({
    state: store, logger: nullLogger(), retries: 0,
    runner: async (j) => ({ result: 'yanit-ok-42: ' + j.prompt, model: 'opencode-go/muse-ember-1.1#max' })
  });
  const desktopLock = new DesktopLock(path.join(dir, 'state', 'desktop-lock.json'));
  const webhooks = new WebhookDispatcher({ targets: [], logger: nullLogger(), state: store });
  const adminToken = 'v31-admin-token-0123456789abcdef';
  const readToken = 'v31-read-token-0123456789abcdef';
  const server = createServer({
    config: { profile: 'work', machine: { label: 'OFIS', role: 'work' }, controlPlane: { port: 28900 } },
    store, jobs, artifacts, knowledge, cache, limiter, logger: nullLogger(),
    tokens: { admin: adminToken, read: readToken },
    probes: { collect: async () => ({ opencode: { ok: true } }) },
    webhooks, skills: { list: async () => [] }, desktopLock,
    fallback: {
      enabled: true, hasKey: true,
      status: () => ({ enabled: true, hasKey: true, provider: 'openrouter', model: 'meta/muse-ember-1.1' }),
      chat: async ({ user }) => ({ text: 'ask-ok-42: ' + user, model: 'meta/muse-ember-1.1', usage: { total_tokens: 12 }, finishReason: 'stop' })
    },
    version: '3.1.0'
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const { port } = server.address();
  return {
    dir, store, server, base: `http://127.0.0.1:${port}`, adminToken, readToken,
    close: async () => {
      server.close();
      server.closeAllConnections && server.closeAllConnections();
      store.close();
      await fs.rm(dir, { recursive: true, force: true });
    }
  };
}

test('v3.1 MCP 2025-11-25: protokol muzakeresi, tool annotations/outputSchema ve structuredContent', async () => {
  assert.equal(MCP_PROTOCOL_VERSION, '2025-11-25');
  assert.ok(SUPPORTED_MCP_PROTOCOLS.includes('2025-11-25'));
  assert.ok(SUPPORTED_MCP_PROTOCOLS.includes('2024-11-05'));
  assert.equal(negotiateProtocolVersion('2025-11-25'), '2025-11-25');
  assert.equal(negotiateProtocolVersion('2025-06-18'), '2025-06-18');
  assert.equal(negotiateProtocolVersion('2024-11-05'), '2024-11-05');
  assert.equal(negotiateProtocolVersion('1999-01-01'), '2025-11-25');

  assert.equal(MCP_TOOLS.length, 13);
  for (const t of MCP_TOOLS) {
    assert.equal(typeof t.title, 'string', `${t.name}: title olmali`);
    assert.ok(t.annotations && typeof t.annotations.readOnlyHint === 'boolean', `${t.name}: annotations.readOnlyHint olmali`);
    assert.ok(typeof t.annotations.destructiveHint === 'boolean', `${t.name}: annotations.destructiveHint olmali`);
    assert.ok(t.outputSchema && t.outputSchema.type === 'object', `${t.name}: outputSchema olmali`);
  }

  const handle = createMcpHandler({
    token: 'tok',
    fetchFn: async () => ({
      ok: true, status: 200,
      text: async () => JSON.stringify({ ok: true, profile: 'work', stateBackend: 'sqlite' })
    })
  });
  const initRes = await handle({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18' } });
  assert.equal(initRes.result.protocolVersion, '2025-06-18');
  assert.equal(initRes.result.capabilities.tools.listChanged, false);

  const callRes = await handle({ jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'status', arguments: {} } });
  assert.equal(callRes.result.structuredContent.stateBackend, 'sqlite');
  assert.equal(JSON.parse(callRes.result.content[0].text).stateBackend, 'sqlite');
});

test('v3.1 Streamable HTTP /mcp: Origin DNS-rebinding korumasi, MCP-Protocol-Version ve DELETE /mcp', async () => {
  const t = await makeV31Server();
  try {
    const authH = { authorization: `Bearer ${t.adminToken}`, 'content-type': 'application/json' };

    // 1) Yabanci Origin -> 403 invalid_origin
    const evilRes = await fetch(t.base + '/mcp', {
      method: 'POST',
      headers: { ...authH, origin: 'https://evil.example.com' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'ping' })
    });
    assert.equal(evilRes.status, 403);
    assert.equal((await evilRes.json()).error.code, 'invalid_origin');

    // 2) Tailscale *.ts.net HTTPS Origin -> 200 + mcp-protocol-version
    const tsRes = await fetch(t.base + '/mcp', {
      method: 'POST',
      headers: { ...authH, origin: 'https://<machine>.tailnet.ts.net', 'mcp-protocol-version': '2025-11-25' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 2, method: 'initialize', params: { protocolVersion: '2025-11-25' } })
    });
    assert.equal(tsRes.status, 200);
    assert.equal(tsRes.headers.get('mcp-protocol-version'), '2025-11-25');
    const tsJson = await tsRes.json();
    assert.equal(tsJson.result.protocolVersion, '2025-11-25');

    // 3) Desteklenmeyen MCP-Protocol-Version basligi -> 400
    const badProto = await fetch(t.base + '/mcp', {
      method: 'POST',
      headers: { ...authH, 'mcp-protocol-version': '2020-01-01' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 3, method: 'ping' })
    });
    assert.equal(badProto.status, 400);
    assert.equal((await badProto.json()).error.code, 'unsupported_protocol_version');

    // 4) DELETE /mcp -> 204 No Content (read token dahil)
    const delRes = await fetch(t.base + '/mcp', {
      method: 'DELETE',
      headers: { authorization: `Bearer ${t.readToken}` }
    });
    assert.equal(delRes.status, 204);
    assert.equal(delRes.headers.get('mcp-protocol-version'), '2025-11-25');

    // 5) GET /mcp -> 405 Allow: POST, DELETE
    const getRes = await fetch(t.base + '/mcp', { headers: { authorization: `Bearer ${t.readToken}` } });
    assert.equal(getRes.status, 405);
    assert.equal(getRes.headers.get('allow'), 'POST, DELETE');

    // 6) /v1/status stateBackend raporlar (varsayilan auto -> sqlite)
    const stRes = await fetch(t.base + '/v1/status', { headers: { authorization: `Bearer ${t.readToken}` } });
    assert.equal(stRes.status, 200);
    const st = await stRes.json();
    assert.equal(st.stateBackend, t.store.backend);
    assert.equal(st.stateBackend, 'sqlite');
  } finally {
    await t.close();
  }
});

test('v3.1 StateStore varsayilan auto -> SQLite WAL + mevcut state.json seffaf goc', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v31-state-'));
  const jsonFile = path.join(dir, 'state', 'state.json');
  await fs.mkdir(path.dirname(jsonFile), { recursive: true });
  await fs.writeFile(jsonFile, JSON.stringify({
    version: 1, jobs: { j1: { id: 'j1', status: 'completed', prompt: 'goc' } },
    jobOrder: ['j1'], idempotency: {}, schedules: {}, counters: { migrated: 1 }, deliveries: []
  }), 'utf8');

  const store = new StateStore(jsonFile, { logger: nullLogger() });
  try {
    await store.load();
    assert.equal(store.backend, 'sqlite');
    assert.equal(store.data.counters.migrated, 1);
    assert.equal(store.data.jobs.j1.prompt, 'goc');
    await fs.access(path.join(dir, 'state', 'state.db'));
  } finally {
    store.close();
    await fs.rm(dir, { recursive: true, force: true });
  }
});

test('v3.1 secrets.mjs: strictDpapi reddi, onLegacyPlaintext uyarisi ve onbellek gecersizlestirme', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v31-sec-'));
  const secFile = path.join(dir, 'plain.txt');
  await fs.writeFile(secFile, 'legacy-plaintext-value-1234567890', 'utf8');
  clearSecretCache();
  try {
    await assert.rejects(
      () => readSecretFile(secFile, { platform: 'win32', strictDpapi: true, useCache: false }),
      /strictDpapi/
    );
    let warned = null;
    const val = await readSecretFile(secFile, {
      platform: 'win32',
      useCache: false,
      onLegacyPlaintext: (p) => { warned = p; }
    });
    assert.equal(val, 'legacy-plaintext-value-1234567890');
    assert.equal(warned, secFile);

    // Onbellek temizleme + writeSecretFile (POSIX/mock)
    await writeSecretFile(secFile, 'updated-secret-999999', { platform: 'linux' });
    const val2 = await readSecretFile(secFile, { platform: 'linux' });
    assert.equal(val2, 'updated-secret-999999');
  } finally {
    clearSecretCache(secFile);
    await fs.rm(dir, { recursive: true, force: true });
  }
});

test('v3.1 eval-replay: --flag=value, --mode=mcp ve --mode=job canli uctan uca', async () => {
  const parsed = parseEvalArgs(['--mode=mcp', '--timeout-ms=5000', '--allow-fail=true', '--out=r.json']);
  assert.equal(parsed.mode, 'mcp');
  assert.equal(parsed['timeout-ms'], '5000');
  assert.equal(parsed['allow-fail'], true);
  assert.equal(parsed.out, 'r.json');

  const t = await makeV31Server();
  const fixFile = path.join(t.dir, 'fix.json');
  const outMcp = path.join(t.dir, 'out-mcp.json');
  const outJob = path.join(t.dir, 'out-job.json');
  const tokFile = path.join(t.dir, 'tok.txt');
  await fs.writeFile(tokFile, t.adminToken, 'utf8');
  await fs.writeFile(fixFile, JSON.stringify({
    version: 1,
    tasks: [{
      id: 'E01', title: 'smoke', prompt: '42 dondur',
      expectedKeywords: ['42'], forbiddenKeywords: ['yasak'], keywordRule: 'all',
      expectedFinalState: 'yanitta 42 gecmeli'
    }]
  }), 'utf8');

  try {
    const codeMcp = await runEvalMain([`--mode=mcp`, `--url=${t.base}`, `--token-file=${tokFile}`, `--fixtures=${fixFile}`, `--out=${outMcp}`]);
    assert.equal(codeMcp, 0);
    const repMcp = JSON.parse(await fs.readFile(outMcp, 'utf8'));
    assert.equal(repMcp.ok, true);
    assert.equal(repMcp.mode, 'mcp');

    const codeJob = await runEvalMain([`--mode=job`, `--url=${t.base}`, `--token-file=${tokFile}`, `--fixtures=${fixFile}`, `--out=${outJob}`]);
    assert.equal(codeJob, 0);
    const repJob = JSON.parse(await fs.readFile(outJob, 'utf8'));
    assert.equal(repJob.ok, true);
    assert.equal(repJob.mode, 'job');
  } finally {
    await t.close();
  }
});

test('v3.1 Tailscale grants politikasi, profil varsayilanlari (exa/auto/wakeOnLan) ve temiz kok', async () => {
  const policy = JSON.parse(await fs.readFile(path.join(KIT_ROOT, 'tailnet-policy.example.json'), 'utf8'));
  assert.equal('acls' in policy, false, 'eski acls blogu kaldirilmis olmali');
  assert.ok(Array.isArray(policy.grants) && policy.grants.length >= 1, 'modern grants blogu olmali');
  assert.ok(Array.isArray(policy.tests) && policy.tests.length >= 3, 'deklaratif tests blogu olmali');
  const allIps = policy.grants.flatMap((g) => g.ip || []);
  assert.ok(allIps.includes('tcp:22') && allIps.includes('tcp:443') && allIps.includes('tcp:8443'));
  assert.equal(allIps.some((p) => p.includes('28894')), false, 'ham 28894 grants icinde acik olmamali');

  const work = await loadProfile('work');
  assert.equal(work.websearch.provider, 'exa');
  assert.equal(work.controlPlane.stateBackend, 'auto');
  assert.equal(work.access.wakeOnLan.port, 9);
  const cfg = JSON.parse(buildOpenCodeConfig(work).split('\n').filter((l) => !l.trim().startsWith('//')).join('\n'));
  assert.equal(cfg.websearch.provider, 'exa');

  // Gecersiz MAC sema tarafindan reddedilmeli
  await assert.rejects(() => loadProfile('work', { overrides: { 'access.wakeOnLan.macAddress': 'BOZUK-MAC' } }));

  // Kokte unutulmus lock dosyasi ve docker-compose olmamali
  for (const orphan of ['versions.lock.json', 'tools-lock.json', 'docker-compose.langfuse.example.yml']) {
    await assert.rejects(() => fs.access(path.join(KIT_ROOT, orphan)), `${orphan} kokte bulunmamali`);
  }
  await fs.access(path.join(KIT_ROOT, 'docs', 'decisions', 'docker-compose.langfuse.example.yml'));
});

test('v3.1 cift-PC cihaz tanima: kayitli base laptop eslesir, yeni is PC bos profili (work) onerir', async () => {
  const personal = await loadProfile('personal');
  assert.ok(personal.machine.hostname && personal.machine.hostname.length >= 2, 'personal profili hostname icermeli');
  assert.equal(personal.machine.isBase, true);
  assert.equal(personal.opencode.permissionMode, 'max');

  const hit = await detectProfileForHost({ kitRoot: KIT_ROOT, hostname: personal.machine.hostname.toLowerCase() });
  assert.equal(hit.matched, true);
  assert.equal(hit.profile, 'personal');
  assert.equal(hit.suggestedProfile, 'personal');
  assert.equal(hit.device.isBase, true);

  const otherPc = await detectProfileForHost({ kitRoot: KIT_ROOT, hostname: 'YENI-OFIS-PC-99' });
  assert.equal(otherPc.matched, false);
  assert.equal(otherPc.profile, null);
  assert.equal(otherPc.suggestedProfile, 'work');
  assert.ok(otherPc.unclaimedProfiles.includes('work'));
});
