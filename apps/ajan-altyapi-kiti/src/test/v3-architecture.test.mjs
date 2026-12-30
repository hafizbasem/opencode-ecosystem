import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';

import { renderProfile, buildOpenCodeConfig } from '../lib/render.mjs';
import { loadProfile } from '../lib/config.mjs';
import { buildOpenCodeRunArgs, buildOpenCodeRunEnv, isAttachFallbackError } from '../lib/opencode-runner.mjs';
import { probeFleet } from '../lib/fleet.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { DesktopLock } from '../lib/desktop-lock.mjs';
import { WebhookDispatcher } from '../lib/webhooks.mjs';
import { createServer } from '../lib/server.mjs';
import { nullLogger } from '../lib/logger.mjs';

const PANEL_PATH = fileURLToPath(new URL('../ui/panel.html', import.meta.url));

async function makeTempServer(extra = {}) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v3-srv-'));
  const store = new StateStore(path.join(dir, 'state', 'state.json'), { logger: nullLogger() });
  await store.load();
  const artifacts = await new ArtifactStore(path.join(dir, 'artifacts'), { logger: nullLogger() }).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();
  const cache = new TtlCache({ ttlMs: 4000 });
  const limiter = new TokenBucketLimiter({ capacity: 200, refillPerSec: 100 });
  const jobs = new JobQueue({ state: store, logger: nullLogger(), retries: 0, runner: async (j) => ({ result: 'ok:' + j.prompt }) });
  const desktopLock = new DesktopLock(path.join(dir, 'state', 'desktop-lock.json'));
  const webhooks = new WebhookDispatcher({ targets: [], logger: nullLogger(), state: store });
  const adminToken = 'v3-admin-token-0123456789abcdef';
  const readToken = 'v3-read-token-0123456789abcdef';
  const server = createServer({
    config: {
      profile: 'work',
      machine: { label: 'OFIS', role: 'work' },
      controlPlane: { port: 28900 },
      fleet: {
        peers: [
          { id: 'personal', label: 'KISISEL', role: 'personal', controlPlaneUrl: 'http://personal.ts.net:28900', opencodeUrl: 'https://personal.ts.net' }
        ]
      }
    },
    store, jobs, artifacts, knowledge, cache, limiter, logger: nullLogger(),
    tokens: { admin: adminToken, read: readToken },
    probes: { collect: async () => ({ opencode: { ok: true }, tailscaleServe: { ok: true, url: 'https://ofis.tail.ts.net' } }) },
    webhooks, skills: { list: async () => [] }, desktopLock,
    panelFile: PANEL_PATH,
    version: '3.0.0',
    ...extra
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const { port } = server.address();
  return {
    dir, server, base: `http://127.0.0.1:${port}`, adminToken, readToken, desktopLock,
    close: async () => {
      server.close();
      server.closeAllConnections && server.closeAllConnections();
      store.close();
      await fs.rm(dir, { recursive: true, force: true });
    }
  };
}

test('v3.0 Guardian eklentisi: canli render + sir/DPAPI engeli (Windows-MCP dahil) + V4 dongu + Hands-Off kilit + E6 redaksiyon + V1 karantina', async () => {
  const outDir = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v3-guard-'));
  try {
    await renderProfile({ profileName: 'work', outRoot: outDir });
    const pluginPath = path.join(outDir, 'work', 'opencode', 'plugins', 'ajan-guardian', 'index.mjs');
    const mod = await import(pathToFileURL(pluginPath).href);
    assert.equal(typeof mod.default, 'object');
    assert.equal(mod.default.id, 'ajan-guardian');
    assert.equal(typeof mod.default.setup, 'function');
    assert.equal(typeof mod.createGuardianHooks, 'function');

    const lockFile = path.join(outDir, 'desktop-lock.json');
    const guardianLogFile = path.join(outDir, 'guardian.jsonl');
    let nowMs = Date.parse('2026-12-21T12:00:00Z');
    const hooks = mod.createGuardianHooks({
      lockFile,
      guardianLogFile,
      now: () => nowMs,
      maxConsecutiveSameTool: 3,
      maxSessionToolCalls: 6
    });
    const before = hooks['tool.execute.before'];
    const after = hooks['tool.execute.after'];

    // 1) Windows-MCP + read/shell sir/DPAPI bypass engeli
    await assert.rejects(
      () => before({ tool: 'windows_PowerShell', sessionID: 's1' }, { args: { command: 'Get-Content C:\\Users\\x\\AppData\\Local\\AjanInfra\\secrets\\control-token.txt' } }),
      /guvenlik politikasi/
    );
    await assert.rejects(
      () => before({ tool: 'windows_PowerShell', sessionID: 's1' }, { args: { command: '[Security.Cryptography.ProtectedData]::Unprotect($b,$null,0)' } }),
      /guvenlik politikasi/
    );
    await assert.rejects(
      () => before({ tool: 'windows_FileSystem', sessionID: 's1' }, { args: { path: 'C:\\proj\\.env.local' } }),
      /guvenlik politikasi/
    );
    await assert.rejects(
      () => before({ tool: 'read', sessionID: 's1' }, { args: { filePath: 'C:\\x\\opencode-password.txt' } }),
      /guvenlik politikasi/
    );
    // Mesru cagrilari engellememeli
    await assert.doesNotReject(() => before({ tool: 'windows_PowerShell', sessionID: 's1' }, { args: { command: 'winget list' } }));

    // 2) Hands-Off Policy: arka plan agentd kilidi aktifken fiziksel fare/klavye engellenir
    await fs.writeFile(lockFile, JSON.stringify({ owner: 'agentd:job_77', expiresAt: new Date(nowMs + 60000).toISOString() }), 'utf8');
    await assert.rejects(
      () => before({ tool: 'windows_Click', sessionID: 's2' }, { args: { x: 100, y: 200 } }),
      /desktop_locked/
    );
    // Ayni isin kendi oturumu (currentOwner eslesirse) izinli
    const ownHooks = mod.createGuardianHooks({ lockFile, guardianLogFile, now: () => nowMs, currentOwner: 'agentd:job_77' });
    await assert.doesNotReject(() => ownHooks['tool.execute.before']({ tool: 'windows_Click', sessionID: 's_own' }, { args: { x: 100, y: 200 } }));
    // Kilit suresi dolunca serbest
    nowMs += 120000;
    await assert.doesNotReject(() => before({ tool: 'windows_Click', sessionID: 's3' }, { args: { x: 100, y: 200 } }));

    // 3) V4 dongu korumasi: ardisik 4. ayni arac cagrisinda durdurur (tavan 3)
    const loopHooks = mod.createGuardianHooks({ lockFile, guardianLogFile, now: () => nowMs, maxConsecutiveSameTool: 3, maxSessionToolCalls: 10 });
    await loopHooks['tool.execute.before']({ tool: 'windows_Screenshot', sessionID: 's_loop' }, { args: {} });
    await loopHooks['tool.execute.before']({ tool: 'windows_Screenshot', sessionID: 's_loop' }, { args: {} });
    await loopHooks['tool.execute.before']({ tool: 'windows_Screenshot', sessionID: 's_loop' }, { args: {} });
    await assert.rejects(
      () => loopHooks['tool.execute.before']({ tool: 'windows_Screenshot', sessionID: 's_loop' }, { args: {} }),
      /V4 dongu korumasi/
    );

    // 4) E6 cikti redaksiyonu + V1 karantina etiketi
    const out1 = { output: 'Sonuc: sk-or-v1-secretkey99999 ve Bearer <REDACTED_BEARER_TOKEN> ile AJAN-DPAPI-V1:AQAAANCMnd8BFdERjHoAwE' };
    await after({ tool: 'browse_snapshot' }, out1);
    assert.ok(out1.output.startsWith('[V1-KARANTINA:'));
    assert.ok(!out1.output.includes('secretkey99999'));
    assert.ok(!out1.output.includes('abcdefghijklmnopqrstuvwx'));
    assert.ok(!out1.output.includes('AQAAANCMnd8BFdERjHoAwE'));
    assert.match(out1.output, /\[REDACTED_OPENROUTER_KEY\]/);
    assert.match(out1.output, /\[REDACTED_TOKEN\]/);
    assert.match(out1.output, /\[REDACTED_DPAPI\]/);
  } finally {
    await fs.rm(outDir, { recursive: true, force: true });
  }
});

test('v3.0 Streamable HTTP POST /mcp + GET /v1/fleet + /metrics + src/ui/panel.html', async () => {
  const fakeFleetFetch = async (url) => {
    if (String(url).includes('/health')) {
      return { status: 200, text: async () => JSON.stringify({ ok: true, version: '3.0.0', label: 'KISISEL' }) };
    }
    return { status: 401, text: async () => '{}' }; // 401 opencode /api/info -> servis ayakta
  };
  const t = await makeTempServer({ fleetFetchFn: fakeFleetFetch });
  try {
    const readH = { authorization: `Bearer ${t.readToken}`, 'content-type': 'application/json' };
    const adminH = { authorization: `Bearer ${t.adminToken}`, 'content-type': 'application/json' };

    // 1) GET /v1/fleet (read token ile)
    const fleetRes = await fetch(t.base + '/v1/fleet', { headers: { authorization: `Bearer ${t.readToken}` } });
    assert.equal(fleetRes.status, 200);
    const fleet = await fleetRes.json();
    assert.equal(fleet.ok, true);
    assert.equal(fleet.self.label, 'OFIS');
    assert.equal(fleet.total, 1);
    assert.equal(fleet.online, 1);
    assert.equal(fleet.peers[0].id, 'personal');
    assert.equal(fleet.peers[0].controlPlane.version, '3.0.0');

    // 2) GET /mcp -> 405 Method Not Allowed (v3.1: POST + DELETE)
    const badMethod = await fetch(t.base + '/mcp', { headers: { authorization: `Bearer ${t.adminToken}` } });
    assert.equal(badMethod.status, 405);
    assert.equal(badMethod.headers.get('allow'), 'POST, DELETE');

    // 3) POST /mcp notification -> 202 Accepted
    const notif = await fetch(t.base + '/mcp', {
      method: 'POST', headers: readH,
      body: JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' })
    });
    assert.equal(notif.status, 202);

    // 4) POST /mcp batch + read token ile fleet_status ve tools/list calisir
    const batchRes = await fetch(t.base + '/mcp', {
      method: 'POST', headers: readH,
      body: JSON.stringify([
        { jsonrpc: '2.0', id: 1, method: 'tools/list', params: {} },
        { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'fleet_status', arguments: {} } }
      ])
    });
    assert.equal(batchRes.status, 200);
    const batch = await batchRes.json();
    assert.equal(batch.length, 2);
    assert.equal(batch[0].result.tools.length, 13);
    assert.ok(batch[0].result.tools.some((x) => x.name === 'fleet_status'));
    assert.ok(batch[0].result.tools.some((x) => x.name === 'guardian_events'));
    const fleetToolData = JSON.parse(batch[1].result.content[0].text);
    assert.equal(fleetToolData.online, 1);

    // 5) Read token ile POST /mcp uzerinden mutasyon (memory_save) 403 doner; admin token ile 201 kaydeder
    const deniedMem = await fetch(t.base + '/mcp', {
      method: 'POST', headers: readH,
      body: JSON.stringify({
        jsonrpc: '2.0', id: 3, method: 'tools/call',
        params: { name: 'memory_save', arguments: { topic: 'T', fact: 'F', trust: 'user', source: 'S' } }
      })
    });
    const deniedData = await deniedMem.json();
    assert.equal(deniedData.result.isError, true);
    assert.equal(JSON.parse(deniedData.result.content[0].text).status, 403);

    const okMem = await fetch(t.base + '/mcp', {
      method: 'POST', headers: adminH,
      body: JSON.stringify({
        jsonrpc: '2.0', id: 4, method: 'tools/call',
        params: { name: 'memory_save', arguments: { topic: 'T', fact: 'F', trust: 'user', source: 'S' } }
      })
    });
    const okData = await okMem.json();
    assert.equal(okData.result.isError, undefined);
    assert.equal(JSON.parse(okData.result.content[0].text).artifact.kind, 'memory');

    // 6) /metrics ajan_mcp_requests_total + ajan_desktop_locked raporlar
    await t.desktopLock.acquire('agentd:m_test', 60);
    const met = await (await fetch(t.base + '/metrics', { headers: { authorization: `Bearer ${t.readToken}` } })).text();
    assert.match(met, /ajan_mcp_requests_total [5-9]/);
    assert.match(met, /ajan_desktop_locked 1/);

    // 7) GET /panel -> src/ui/panel.html (siki CSP, sifir innerHTML, v3 filo+kilit+kill)
    const pRes = await fetch(t.base + '/panel');
    assert.equal(pRes.status, 200);
    assert.match(pRes.headers.get('content-security-policy') || '', /default-src 'none'/);
    const html = await pRes.text();
    assert.match(html, /Ajan Komuta Merkezi v3/);
    assert.match(html, /\/v1\/fleet/);
    assert.equal(/\.innerHTML\s*=/.test(html), false, 'panel.html innerHTML kullanmamali (XSS korumasi)');
  } finally {
    await t.close();
  }
});

test('v3.0 opencode.jsonc: Guardian plugin, Windows-MCP policies, Streamable HTTP mcpTransport ve attachToService runner', async () => {
  const work = await loadProfile('work');
  const cfg = JSON.parse(buildOpenCodeConfig(work).split('\n').filter((l) => !l.trim().startsWith('//')).join('\n'));
  assert.deepEqual(cfg.plugins, ['./plugins/ajan-guardian']);
  const pol = cfg.policies.map((p) => p.resource);
  assert.ok(pol.includes('windows_PowerShell:*secrets*'));
  assert.ok(pol.includes('windows_FileSystem:*control-token*'));
  assert.ok(pol.includes('windows_Registry:*openrouter-key*'));

  // mcpTransport='http' -> Streamable HTTP remote kaydi
  const httpProfile = await loadProfile('work', { overrides: { 'controlPlane.mcpTransport': 'http', 'guardian.enabled': false } });
  const httpCfg = JSON.parse(buildOpenCodeConfig(httpProfile).split('\n').filter((l) => !l.trim().startsWith('//')).join('\n'));
  assert.equal(httpCfg.mcp.servers.ajan.type, 'remote');
  assert.equal(httpCfg.mcp.servers.ajan.url, 'http://127.0.0.1:28900/mcp');
  assert.equal(httpCfg.mcp.servers.ajan.oauth, false);
  assert.equal(httpCfg.mcp.servers.ajan.headers.Authorization, 'Bearer {env:AJAN_CONTROL_TOKEN}');
  assert.equal('plugins' in httpCfg, false);

  // opencode-runner: --attach argumani sifreyi argv'ye koymaz, yalniz child env'e koyar
  const args = buildOpenCodeRunArgs({ agent: 'operator', prompt: 'selam', attachUrl: 'http://127.0.0.1:28894' });
  assert.deepEqual(args, ['run', '--format', 'json', '--agent', 'operator', '--attach', 'http://127.0.0.1:28894', 'selam']);
  const childEnv = buildOpenCodeRunEnv({ PATH: 'x' }, { password: 'secret-pw-value', jobOwner: 'agentd:j1' });
  assert.equal(childEnv.OPENCODE_PASSWORD, 'secret-pw-value');
  assert.equal(childEnv.OPENCODE_SERVER_PASSWORD, 'secret-pw-value');
  assert.equal(childEnv.AJAN_JOB_OWNER, 'agentd:j1');
  assert.equal(isAttachFallbackError(new Error('unknown option --attach')), true);
  assert.equal(isAttachFallbackError(new Error('connect ECONNREFUSED 127.0.0.1:28894')), true);
  assert.equal(isAttachFallbackError(new Error('gorev icinde hata')), false);

  // probeFleet: bos peer listesi hatasiz doner
  const empty = await probeFleet([]);
  assert.equal(empty.total, 0);
  assert.equal(empty.online, 0);
});
