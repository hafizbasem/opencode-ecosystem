import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { pathToFileURL } from 'node:url';

import { renderProfile, doctorKit, KIT_VERSION } from '../lib/render.mjs';
import { parseBrowseStatus, parseTailscaleServeStatus, parseOpenCodeMcpPayload, collectProbes } from '../lib/probes.mjs';
import { readGuardianEvents } from '../lib/guardian-log.mjs';
import { hasSensitiveSecret, MCP_TOOLS } from '../lib/mcp-server.mjs';
import { redactString } from '../lib/redact.mjs';
import { createServer, SERVER_ENDPOINT_SPEC } from '../lib/server.mjs';
import { buildOpenAPI } from '../lib/openapi.mjs';
import { StateStore } from '../lib/state.mjs';
import { ArtifactStore } from '../lib/artifacts.mjs';
import { KnowledgeIndex } from '../lib/knowledge.mjs';
import { TtlCache } from '../lib/cache.mjs';
import { TokenBucketLimiter } from '../lib/rate-limit.mjs';
import { JobQueue } from '../lib/jobs.mjs';
import { DesktopLock } from '../lib/desktop-lock.mjs';

const runNode = (args, opts = {}) => new Promise((resolve, reject) => {
  execFile(process.execPath, args, { timeout: 30000, windowsHide: true, ...opts }, (err, stdout, stderr) => {
    resolve({ err, code: err ? err.code : 0, stdout: String(stdout || ''), stderr: String(stderr || '') });
  });
});

test('v3.2 Guardian: gercek Windows DPAPI hex redaksiyonu, env-*.txt/service.json engeli, katastrofik komut blokaji ve guardian.jsonl telemetrisi', async () => {
  const tmp = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v32-guard-'));
  try {
    const outDir = path.join(tmp, 'rendered');
    await renderProfile({ profileName: 'personal', outRoot: outDir });
    const pluginPath = path.join(outDir, 'personal', 'opencode', 'plugins', 'ajan-guardian', 'index.mjs');
    const mod = await import(pathToFileURL(pluginPath).href + '?v=' + Date.now());

    const guardianLogFile = path.join(tmp, 'logs', 'guardian.jsonl');
    const lockFile = path.join(tmp, 'state', 'desktop-lock.json');
    const hooks = mod.createGuardianHooks({ lockFile, guardianLogFile });

    // 1) Yeni sir dosyasi kalibini (env-*.txt ve service.json ve ConvertTo-SecureString) engeller
    await assert.rejects(
      hooks['tool.execute.before']({ tool: 'read', sessionID: 'ses-1' }, { args: { path: 'C:\\Users\\x\\AppData\\Local\\AjanInfra\\secrets\\env-EXA_API_KEY.txt' } }),
      /guvenlik politikasi/
    );
    await assert.rejects(
      hooks['tool.execute.before']({ tool: 'read', sessionID: 'ses-1' }, { args: { path: 'C:\\Users\\x\\.local\\share\\opencode\\service.json' } }),
      /guvenlik politikasi/
    );
    await assert.rejects(
      hooks['tool.execute.before']({ tool: 'windows_PowerShell', sessionID: 'ses-1' }, { args: { command: 'ConvertTo-SecureString -String $x' } }),
      /guvenlik politikasi/
    );

    // 2) Katastrofik / geri donussuz disk-OS-sistem komutlari max modda bile bloklanir
    assert.equal(mod.isCatastrophicCommand('windows_PowerShell', { command: 'Format-Volume -DriveLetter C -Force' }), true);
    assert.equal(mod.isCatastrophicCommand('shell', { command: 'Remove-Item -Recurse -Force C:\\Windows' }), true);
    assert.equal(mod.isCatastrophicCommand('windows_PowerShell', { command: 'vssadmin delete shadows /all' }), true);
    assert.equal(mod.isCatastrophicCommand('shell', { command: 'reg delete HKLM\\SYSTEM\\CurrentControlSet' }), true);
    assert.equal(mod.isCatastrophicCommand('shell', { command: 'Get-Process | Select-Object -First 5' }), false);

    await assert.rejects(
      hooks['tool.execute.before']({ tool: 'windows_PowerShell', sessionID: 'ses-1' }, { args: { command: 'Clear-Disk -Number 0 -RemoveData' } }),
      /V2-catastrophic/
    );

    // 3) Gercek Windows DPAPI hex blogu + Tavily/Firecrawl/Perplexity/GitHub anahtarlari redakte edilir
    const fakeDpapiHex = '01000000' + 'a1b2c3d4'.repeat(30); // 248 hex char
    const outObj = {
      output: `dpapi=${fakeDpapiHex} tvly=tvly-dev-abcdef12345678 fc=fc-abcdef1234567890 pplx=pplx-abcdef1234567890 gh=ghp_<REDACTED_GITHUB_TOKEN>`
    };
    await hooks['tool.execute.after']({ tool: 'windows_PowerShell', sessionID: 'ses-1' }, outObj);
    assert.ok(!outObj.output.includes(fakeDpapiHex));
    assert.ok(outObj.output.includes('[REDACTED_DPAPI]'));
    assert.ok(outObj.output.includes('[REDACTED_TAVILY_KEY]'));
    assert.ok(outObj.output.includes('[REDACTED_FIRECRAWL_KEY]'));
    assert.ok(outObj.output.includes('[REDACTED_PERPLEXITY_KEY]'));
    assert.ok(outObj.output.includes('[REDACTED_GITHUB_TOKEN]'));

    // 4) guardian.jsonl telemetrisi kaydedilir ve hic sir icermez
    const logData = await readGuardianEvents(guardianLogFile, { tail: 20 });
    assert.equal(logData.ok, true);
    assert.equal(logData.exists, true);
    assert.equal(logData.total, 5);
    assert.equal(logData.counts.secret_access_blocked, 3);
    assert.equal(logData.counts.catastrophic_command_blocked, 1);
    assert.equal(logData.counts.output_redacted, 1);
    const rawLog = await fs.readFile(guardianLogFile, 'utf8');
    assert.ok(!rawLog.includes(fakeDpapiHex));
    assert.ok(!rawLog.includes('tvly-dev-'));
  } finally {
    await fs.rm(tmp, { recursive: true, force: true });
  }
});

test('v3.2 Probes: browse 0.5.1 Extension: connected, dual Tailscale Serve (443 + 8443) ve agentd bellek probu', async () => {
  // 1) Gercek @opencode/browse 0.5.1 ciktisi (XBASEMX uzerinde gozlenen format)
  const sample051 = [
    'Setup:     installed',
    'Extension: connected',
    'Relay:     not running (it starts when an agent uses browse)'
  ].join('\n');
  const brOk = parseBrowseStatus(sample051, null);
  assert.equal(brOk.ok, true);
  assert.equal(brOk.detail, 'connected');
  assert.equal(brOk.extension, 'connected');

  const sampleOnDemand = 'Relay: not running at http://127.0.0.1:19988 (it starts when an agent uses browse)\n';
  const brDemand = parseBrowseStatus(sampleOnDemand, null);
  assert.equal(brDemand.ok, true);
  assert.equal(brDemand.detail, 'ready (on-demand)');

  const sampleDisc = 'Setup: installed\nExtension: disconnected\nRelay: not running\n';
  const brBad = parseBrowseStatus(sampleDisc, null);
  assert.equal(brBad.ok, false);
  assert.equal(brBad.detail, 'disconnected');

  const brLegacy = parseBrowseStatus('status: paired\n', null);
  assert.equal(brLegacy.ok, true);
  assert.equal(brLegacy.detail, 'paired');

  const brMissing = parseBrowseStatus('', Object.assign(new Error('nope'), { code: 'ENOENT' }));
  assert.equal(brMissing.ok, null);
  assert.equal(brMissing.detail, 'yok');

  // 2) Dual-endpoint Tailscale Serve (443 OpenCode + 8443 Panel)
  const serveOut = [
    'https://<machine>.tailnet.ts.net (tailnet only)',
    '|-- / proxy http://127.0.0.1:28894',
    '',
    'https://<machine>.tailnet.ts.net:8443 (tailnet only)',
    '|-- / proxy http://127.0.0.1:28900'
  ].join('\n');
  const ts = parseTailscaleServeStatus(serveOut, null);
  assert.equal(ts.ok, true);
  assert.equal(ts.url, 'https://<machine>.tailnet.ts.net');
  assert.equal(ts.panelUrl, 'https://<machine>.tailnet.ts.net:8443');
  assert.equal(ts.urls.length, 2);

  // 3) parseOpenCodeMcpPayload v2.6.6 { location, data: [...] } zarfini dogru ayristirir
  const mcpV26 = parseOpenCodeMcpPayload({
    location: { directory: 'C:\\Users\\progr' },
    data: [
      { name: 'ajan', status: { status: 'connected' } },
      { name: 'browse', status: { status: 'connected' } },
      { name: 'chrome_devtools', status: { status: 'connected' } },
      { name: 'windows', status: { status: 'connected' } }
    ]
  });
  assert.equal(mcpV26.ok, true);
  assert.equal(mcpV26.detail, '4/4 bagli');
  assert.equal(mcpV26.servers.ajan, 'connected');
  assert.equal(mcpV26.servers.windows, 'connected');

  // 4) collectProbes surec bellek istatistiklerini ve opencodeMcp alanini doner
  const probes = await collectProbes({ platform: 'linux', opencodePort: 1, heapBudgetMB: 160 });
  assert.ok(probes.process && typeof probes.process.rssMB === 'number');
  assert.equal(probes.process.heapBudgetMB, 160);
  assert.ok(probes.opencodeMcp && typeof probes.opencodeMcp.detail === 'string');
});

test('v3.2 Control Plane: GET /v1/guardian, 13. MCP araci guardian_events, /v1/status machine+guardian ve OpenAPI 30 uc paritesi', async () => {
  const tmp = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v32-srv-'));
  const store = new StateStore(path.join(tmp, 'state.json'));
  await store.load();
  const artifacts = await new ArtifactStore(path.join(tmp, 'artifacts')).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();
  const cache = new TtlCache();
  const limiter = new TokenBucketLimiter({ capacity: 200, refillPerSec: 100 });
  const jobs = new JobQueue({ state: store, runner: async () => ({ result: 'ok' }) });
  const desktopLock = new DesktopLock(path.join(tmp, 'desktop-lock.json'));
  const guardianLogFile = path.join(tmp, 'logs', 'guardian.jsonl');
  await fs.mkdir(path.dirname(guardianLogFile), { recursive: true });
  await fs.writeFile(
    guardianLogFile,
    JSON.stringify({ ts: '2026-12-21T12:00:00Z', profile: 'personal', machine: 'KISISEL', event: 'secret_access_blocked', tool: 'read', sessionId: 's1', detail: 'engellendi' }) + '\n',
    'utf8'
  );

  const server = createServer({
    config: {
      profile: 'personal',
      machine: { label: 'KISISEL', hostname: 'XBASEMX', isBase: true, formFactor: 'laptop', ramGb: 16 }
    },
    store, jobs, artifacts, knowledge, cache, limiter,
    tokens: { admin: 'admin-v32-secret-token-01234567', read: 'read-v32-secret-token-012345678' },
    desktopLock, guardianLogFile,
    probes: { collect: async () => ({ ok: true, opencode: { ok: true, detail: 'HTTP 200' }, process: { rssMB: 40, heapUsedMB: 18, heapBudgetMB: 160 } }) },
    webhooks: { deliver: async () => [], history: [] },
    skills: { list: async () => [] },
    version: KIT_VERSION
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    // 1) OpenAPI 30 endpoint paritesi
    assert.equal(SERVER_ENDPOINT_SPEC.length, 30);
    const spec = buildOpenAPI({ profile: 'personal' }, KIT_VERSION);
    assert.ok(spec.paths['/v1/guardian'] && spec.paths['/v1/guardian'].get);

    // 2) GET /v1/guardian read token ile calisir
    const gr = await fetch(base + '/v1/guardian?tail=10', {
      headers: { authorization: 'Bearer <REDACTED_BEARER_TOKEN>' }
    });
    assert.equal(gr.status, 200);
    const gd = await gr.json();
    assert.equal(gd.ok, true);
    assert.equal(gd.total, 1);
    assert.equal(gd.counts.secret_access_blocked, 1);

    // 3) GET /v1/status machine + version + guardian ozetini doner
    const sr = await fetch(base + '/v1/status', {
      headers: { authorization: 'Bearer <REDACTED_BEARER_TOKEN>' }
    });
    assert.equal(sr.status, 200);
    const sd = await sr.json();
    assert.equal(sd.version, KIT_VERSION);
    assert.equal(sd.machine.hostname, 'XBASEMX');
    assert.equal(sd.machine.isBase, true);
    assert.equal(sd.guardian.total, 1);

    // 4) /metrics icinde yeni bellek ve guardian metrikleri var
    const mr = await fetch(base + '/metrics', {
      headers: { authorization: 'Bearer <REDACTED_BEARER_TOKEN>' }
    });
    const mt = await mr.text();
    assert.ok(mt.includes('ajan_guardian_events_total 1'));
    assert.ok(mt.includes('ajan_process_rss_bytes '));
    assert.ok(mt.includes('ajan_process_heap_used_bytes '));

    // 5) POST /mcp uzerinden 13. arac guardian_events cagrilabilir
    assert.ok(MCP_TOOLS.some((t) => t.name === 'guardian_events'));
    const mcpr = await fetch(base + '/mcp', {
      method: 'POST',
      headers: {
        authorization: 'Bearer <REDACTED_BEARER_TOKEN>',
        'content-type': 'application/json',
        'mcp-protocol-version': '2025-11-25'
      },
      body: JSON.stringify({ jsonrpc: '2.0', id: 7, method: 'tools/call', params: { name: 'guardian_events', arguments: { tail: 5 } } })
    });
    assert.equal(mcpr.status, 200);
    const mcpData = await mcpr.json();
    assert.equal(mcpData.result.structuredContent.total, 1);
    assert.equal(mcpData.result.structuredContent.events[0].event, 'secret_access_blocked');
  } finally {
    server.close();
    store.close();
    await fs.rm(tmp, { recursive: true, force: true });
  }
});

test('v3.2 Redact + MCP secret reject + ajanctl bundle (sifir-sir aktarim paketi) + doctorKit hostDetection', async () => {
  // 1) Yeni saglayici anahtar kaliplari hem redact hem hasSensitiveSecret tarafinda yakalanir
  const dpapi = '01000000' + 'deadbeef'.repeat(28);
  assert.equal(hasSensitiveSecret(dpapi), true);
  assert.equal(hasSensitiveSecret('tvly-prod-1234567890abcdef'), true);
  assert.equal(hasSensitiveSecret('fc-1234567890abcdef12'), true);
  assert.equal(hasSensitiveSecret('pplx-1234567890abcdef12'), true);
  assert.ok(!redactString('key=tvly-prod-1234567890abcdef').includes('tvly-prod'));

  // 2) doctorKit hostDetection ve profil kimligini raporlar
  const doc = await doctorKit();
  assert.equal(doc.ok, true);
  assert.ok(doc.hostDetection && typeof doc.hostDetection.hostname === 'string');
  assert.ok(doc.profiles.some((p) => p.profile === 'personal' && p.isBase === true));

  // 3) ajanctl bundle temiz sifir-sir aktarim paketi + SHA256SUMS + IS-PC-KURULUM.txt uretir
  const tmp = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v32-bundle-'));
  try {
    const bundleOut = path.join(tmp, 'transfer-pack');
    const ctlPath = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')), '..', 'bin', 'ajanctl.mjs');
    const res = await runNode([ctlPath, 'bundle', '--out', bundleOut]);
    assert.equal(res.code, 0, res.stderr || res.stdout);
    const info = JSON.parse(res.stdout);
    assert.equal(info.ok, true);
    assert.equal(info.secretScanClean, true);
    assert.ok(info.filesCopied >= 50);
    const shaTxt = await fs.readFile(path.join(bundleOut, 'SHA256SUMS.txt'), 'utf8');
    assert.ok(shaTxt.includes('BASLAT.cmd'));
    assert.ok(shaTxt.includes('profiles/personal.json'));
    assert.ok(!shaTxt.includes('logs/'));
    const guideTxt = await fs.readFile(path.join(bundleOut, 'IS-PC-KURULUM.txt'), 'utf8');
    assert.ok(guideTxt.includes('SIFIR SIR'));
  } finally {
    await fs.rm(tmp, { recursive: true, force: true });
  }
});
