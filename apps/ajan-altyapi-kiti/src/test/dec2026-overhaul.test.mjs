import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';

import { buildOpenCodeRunArgs, parseOpenCodeOutput } from '../lib/opencode-runner.mjs';
import { createMcpHandler, hasSensitiveSecret, MCP_SERVER_INSTRUCTIONS } from '../lib/mcp-server.mjs';
import { renderProfile, buildOpenCodeConfig } from '../lib/render.mjs';
import { loadProfile } from '../lib/config.mjs';
import { parseTailscaleServeStatus } from '../lib/probes.mjs';
import { KIT_VERSION } from '../lib/version.mjs';

const AJANCTL = fileURLToPath(new URL('../bin/ajanctl.mjs', import.meta.url));

function runNode(script, args, opts = {}) {
  return new Promise((resolve) => {
    execFile(process.execPath, [script, ...args], { timeout: 15000, windowsHide: true, ...opts }, (err, stdout, stderr) => {
      resolve({ code: err ? (typeof err.code === 'number' ? err.code : 1) : 0, stdout: String(stdout || ''), stderr: String(stderr || '') });
    });
  });
}

test('opencode-runner: buildOpenCodeRunArgs ve NDJSON cikti cozumleme + duz metin yedegi', () => {
  assert.deepEqual(
    buildOpenCodeRunArgs({ agent: 'operator', prompt: 'durumu ozetle' }),
    ['run', '--format', 'json', '--agent', 'operator', 'durumu ozetle']
  );
  assert.deepEqual(
    buildOpenCodeRunArgs({ agent: 'researcher', prompt: 'ara', format: 'text', serverUrl: 'https://pc.tail.ts.net', files: ['a.md'] }),
    ['run', '--agent', 'researcher', '--server', 'https://pc.tail.ts.net', '--file', 'a.md', 'ara']
  );

  // Aralik 2026 OpenCode --format json NDJSON akisi (gurultu satirlariyla birlikte)
  const ndjson = [
    'some startup log noise',
    JSON.stringify({ type: 'step_start', sessionID: 'ses_dec2026_01', part: { model: 'opencode-go/muse-ember-1.1' } }),
    JSON.stringify({ type: 'tool_use', sessionID: 'ses_dec2026_01', part: { type: 'tool', tool: 'ajan_status' } }),
    JSON.stringify({ type: 'tool_use', sessionID: 'ses_dec2026_01', part: { type: 'tool', tool: 'browse_snapshot' } }),
    JSON.stringify({ type: 'tool_use', sessionID: 'ses_dec2026_01', part: { type: 'tool', tool: 'ajan_status' } }),
    JSON.stringify({ type: 'text', sessionID: 'ses_dec2026_01', part: { type: 'text', text: 'Merhaba ' } }),
    JSON.stringify({ type: 'text', sessionID: 'ses_dec2026_01', part: { type: 'text', text: 'dunya!' } }),
    JSON.stringify({ type: 'step_finish', sessionID: 'ses_dec2026_01', part: { tokens: { input: 1200, output: 300, reasoning: 500, cache: { read: 400, write: 100 } } } })
  ].join('\n');

  const parsed = parseOpenCodeOutput(ndjson);
  assert.equal(parsed.structured, true);
  assert.equal(parsed.text, 'Merhaba dunya!');
  assert.equal(parsed.sessionId, 'ses_dec2026_01');
  assert.equal(parsed.model, 'opencode-go/muse-ember-1.1');
  assert.equal(parsed.toolCount, 3);
  assert.deepEqual(parsed.toolNames, ['ajan_status', 'browse_snapshot']);
  assert.deepEqual(parsed.usage, { input: 1200, output: 300, reasoning: 500, cacheRead: 400, cacheWrite: 100, total: 2000 });
  assert.equal(parsed.error, null);

  // Hata olayi
  const errOut = parseOpenCodeOutput(JSON.stringify({ type: 'error', error: { message: 'provider timeout' } }));
  assert.equal(errOut.structured, true);
  assert.equal(errOut.error, 'provider timeout');
  assert.equal(errOut.text, '');

  // Duz metin (stub / eski CLI) -> guvenli geri donus
  const plain = parseOpenCodeOutput('  Sadece duz cikti\n');
  assert.equal(plain.structured, false);
  assert.equal(plain.text, 'Sadece duz cikti');
  assert.equal(plain.sessionId, null);
});

test('MCP v2.1: initialize instructions, cift kapsamli token, memory_save/search (90g uyari + sir reddi), artifact_save/get ve desktop_lock', async () => {
  const fixedNow = Date.parse('2026-12-21T12:00:00Z');
  const calls = [];
  let lockOwner = null;
  const stored = [
    {
      id: 'mem_old',
      title: 'Memory: Eski yazici',
      kind: 'memory',
      tags: ['memory', 'trust:agent'],
      createdAt: '2026-08-01T10:00:00Z', // >140 gun -> stale90d=true
      content: 'trust: agent\nkaynak: eski\ntarih: 2026-08-01\nkonu: Eski yazici\n---\nHP'
    },
    {
      id: 'mem_fresh',
      title: 'Memory: Yeni yazici',
      kind: 'memory',
      tags: ['memory', 'trust:user'],
      createdAt: '2026-12-16T10:00:00Z', // 5 gun -> stale90d=false
      content: 'trust: user\nkaynak: kullanici\ntarih: 2026-12-16\nkonu: Yeni yazici\n---\nBrother'
    },
    {
      id: 'note_other',
      title: 'Genel rapor',
      kind: 'job-result',
      tags: ['job'],
      createdAt: '2026-12-20T10:00:00Z',
      content: 'yazici raporu'
    }
  ];

  const fetchFn = async (url, opts = {}) => {
    const u = new URL(url);
    const method = (opts.method || 'GET').toUpperCase();
    const body = opts.body ? JSON.parse(opts.body) : null;
    calls.push({ method, path: u.pathname + u.search, auth: opts.headers && opts.headers.authorization, sid: opts.headers && opts.headers['x-session-id'], body });
    const respond = (status, data) => ({ status, ok: status >= 200 && status < 300, text: async () => JSON.stringify(data) });

    if (u.pathname === '/v1/search' && method === 'GET') {
      return respond(200, { query: u.searchParams.get('q'), results: stored.map(({ content, ...m }) => m) });
    }
    if (u.pathname === '/v1/artifacts' && method === 'GET') {
      const kind = u.searchParams.get('kind');
      const items = kind ? stored.filter((x) => x.kind === kind) : stored;
      return respond(200, { artifacts: items.map(({ content, ...m }) => m) });
    }
    if (u.pathname === '/v1/artifacts' && method === 'POST') {
      const created = { id: 'art_new_' + (stored.length + 1), createdAt: new Date(fixedNow).toISOString(), ...body };
      stored.push(created);
      return respond(201, { artifact: created });
    }
    const artMatch = /^\/v1\/artifacts\/([^/]+)$/.exec(u.pathname);
    if (artMatch && method === 'GET') {
      const item = stored.find((x) => x.id === decodeURIComponent(artMatch[1]));
      if (!item) return respond(404, { error: { code: 'not_found', message: 'yok' } });
      return respond(200, { artifact: item });
    }
    if (u.pathname === '/v1/desktop-lock' && method === 'GET') {
      return respond(200, { lock: { locked: Boolean(lockOwner), owner: lockOwner } });
    }
    if (u.pathname === '/v1/desktop-lock' && method === 'POST') {
      if (lockOwner && lockOwner !== body.owner) {
        return respond(409, { error: { code: 'desktop_locked', message: 'dolu' }, lock: { locked: true, owner: lockOwner } });
      }
      lockOwner = body.owner;
      return respond(200, { lock: { locked: true, owner: lockOwner } });
    }
    if (u.pathname === '/v1/desktop-lock' && method === 'DELETE') {
      if (lockOwner && lockOwner !== body.owner) {
        return respond(409, { error: { code: 'desktop_locked', message: 'baska sahip' }, lock: { locked: true, owner: lockOwner } });
      }
      const released = Boolean(lockOwner);
      lockOwner = null;
      return respond(200, { released, lock: { locked: false, owner: null } });
    }
    return respond(404, { error: { code: 'not_found', message: '404' } });
  };

  const handle = createMcpHandler({
    baseUrl: 'http://agentd.local',
    readToken: 'read-tok-0123456789abcdef',
    adminToken: 'admin-tok-0123456789abcdef',
    fetchFn,
    now: () => fixedNow
  });

  // 1) initialize: instructions + version
  const init = await handle({ jsonrpc: '2.0', id: 1, method: 'initialize', params: {} });
  assert.equal(init.result.serverInfo.version, KIT_VERSION);
  assert.equal(init.result.instructions, MCP_SERVER_INSTRUCTIONS);
  assert.match(init.result.instructions, /desktop_lock/);

  // 2) memory_search: readToken kullanir, yalniz kind=memory dondurur, >90g stale90d isaretler
  const ms = await handle({ jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'memory_search', arguments: { query: 'yazici' } } });
  const msData = JSON.parse(ms.result.content[0].text);
  assert.equal(msData.count, 2);
  assert.equal(msData.staleCount, 1);
  const oldNote = msData.notes.find((n) => n.id === 'mem_old');
  const freshNote = msData.notes.find((n) => n.id === 'mem_fresh');
  assert.equal(oldNote.stale90d, true);
  assert.equal(oldNote.trust, 'agent');
  assert.ok(oldNote.ageDays > 90 && oldNote.stalenessWarning);
  assert.equal(freshNote.stale90d, false);
  assert.equal(freshNote.trust, 'user');
  assert.equal(calls.at(-1).auth, 'Bearer <REDACTED_BEARER_TOKEN>');

  // 3) memory_save: sir reddi (hasSensitiveSecret)
  assert.equal(hasSensitiveSecret('sk-or-v1-abc1234567890'), true);
  assert.equal(hasSensitiveSecret('Bearer abcdefghijklmnop1234'), true);
  assert.equal(hasSensitiveSecret('AJAN-DPAPI-V1:AQAAANCMnd8BFdERjHoAwE'), true);
  assert.equal(hasSensitiveSecret('Kullanici cift tarafli yazdirma ister'), false);
  const badMem = await handle({
    jsonrpc: '2.0', id: 3, method: 'tools/call',
    params: { name: 'memory_save', arguments: { topic: 'Anahtar', fact: 'sk-or-v1-secretkey999999', trust: 'user', source: 'sohbet' } }
  });
  assert.equal(badMem.error.code, -32602);
  assert.match(badMem.error.message, /sir|anahtar/i);

  // 4) memory_save: gecerli kayit -> adminToken + yapisal icerik
  const okMem = await handle({
    jsonrpc: '2.0', id: 4, method: 'tools/call',
    params: {
      name: 'memory_save',
      arguments: { topic: 'Toplantilar', fact: 'Sabah 09:00 oncesi toplanti alinmaz', trust: 'user', source: 'Kullanici (2026-12-21)', tags: ['takvim'] },
      _meta: { 'ai.opencode/sessionID': 'ses_mem_01' }
    }
  });
  const savedArt = JSON.parse(okMem.result.content[0].text).artifact;
  assert.equal(savedArt.kind, 'memory');
  assert.deepEqual(savedArt.tags, ['memory', 'trust:user', 'takvim']);
  assert.match(savedArt.content, /^trust: user\nkaynak: Kullanici \(2026-12-21\)\ntarih: 2026-12-21\nkonu: Toplantilar\n---\nSabah 09:00/);
  assert.equal(calls.at(-1).auth, 'Bearer <REDACTED_BEARER_TOKEN>');
  assert.equal(calls.at(-1).sid, 'ses_mem_01');

  // 5) artifact_get: readToken ile tam icerik okur
  const got = await handle({ jsonrpc: '2.0', id: 5, method: 'tools/call', params: { name: 'artifact_get', arguments: { id: savedArt.id } } });
  assert.equal(JSON.parse(got.result.content[0].text).artifact.id, savedArt.id);
  assert.equal(calls.at(-1).auth, 'Bearer <REDACTED_BEARER_TOKEN>');

  // 6) artifact_save: adminToken ile kaydeder
  const aSave = await handle({ jsonrpc: '2.0', id: 6, method: 'tools/call', params: { name: 'artifact_save', arguments: { title: 'Gunluk Rapor', content: 'Her sey yolunda', kind: 'report', tags: ['gunluk'] } } });
  assert.equal(JSON.parse(aSave.result.content[0].text).artifact.title, 'Gunluk Rapor');
  assert.equal(calls.at(-1).auth, 'Bearer <REDACTED_BEARER_TOKEN>');

  // 7) desktop_lock: acquire (sessionID'den owner turetimi), conflict (409 -> crash yok), release
  const acq1 = await handle({
    jsonrpc: '2.0', id: 7, method: 'tools/call',
    params: { name: 'desktop_lock', arguments: { action: 'acquire', ttlSec: 120 }, _meta: { 'ai.opencode/sessionID': 'ses_ui_9' } }
  });
  const acq1Data = JSON.parse(acq1.result.content[0].text);
  assert.equal(acq1Data.acquired, true);
  assert.equal(acq1Data.owner, 'opencode:ses_ui_9');

  const conflict = await handle({
    jsonrpc: '2.0', id: 8, method: 'tools/call',
    params: { name: 'desktop_lock', arguments: { action: 'acquire', owner: 'baska-oturum' } }
  });
  const conflictData = JSON.parse(conflict.result.content[0].text);
  assert.equal(conflictData.acquired, false);
  assert.equal(conflictData.conflict, true);

  const rel = await handle({
    jsonrpc: '2.0', id: 9, method: 'tools/call',
    params: { name: 'desktop_lock', arguments: { action: 'release' }, _meta: { 'ai.opencode/sessionID': 'ses_ui_9' } }
  });
  assert.equal(JSON.parse(rel.result.content[0].text).released, true);
});

test('render v2.1: mcp.servers.ajan, desktop.excludeTools, browser.fallback (chrome-devtools / playwright) ve researcher izolasyonu', async () => {
  const work = await loadProfile('work');
  const rawCfg = buildOpenCodeConfig(work);
  const cfg = JSON.parse(rawCfg.split('\n').filter((l) => !l.trim().startsWith('//')).join('\n'));
  assert.ok(cfg.mcp.servers.ajan, 'mcp.servers.ajan kaydi uretilmeli');
  assert.deepEqual(cfg.mcp.servers.ajan.command, ['ajan-mcp']);
  assert.equal(cfg.mcp.servers.ajan.environment.AJAN_AGENTD_URL, 'http://127.0.0.1:28900');
  assert.equal(cfg.mcp.servers.ajan.environment.AJAN_AGENT_ROOT_NAME, 'AjanInfra');
  assert.equal('chrome_devtools' in cfg.mcp.servers, false, 'fallback=none iken chrome_devtools olmamali');
  assert.equal('playwright' in cfg.mcp.servers, false, 'fallback=none iken playwright olmamali');
  assert.equal(cfg.policies.some((p) => p.resource === 'read:*agent-token*'), true);

  // desktop.excludeTools + browser.fallback='chrome-devtools-autoconnect'
  const withDevtools = await loadProfile('personal', {
    overrides: {
      'desktop.excludeTools': ['PowerShell', 'Registry'],
      'desktop.screenshotScale': 0.5,
      'browser.fallback': 'chrome-devtools-autoconnect'
    }
  });
  const dtCfg = JSON.parse(buildOpenCodeConfig(withDevtools).split('\n').filter((l) => !l.trim().startsWith('//')).join('\n'));
  assert.deepEqual(dtCfg.mcp.servers.windows.command, ['uvx', '--python', '3.14', 'windows-mcp@0.9.1', 'serve', '--exclude-tools', 'PowerShell,Registry']);
  assert.equal(dtCfg.mcp.servers.windows.environment.WINDOWS_MCP_SCREENSHOT_SCALE, '0.5');
  assert.deepEqual(dtCfg.mcp.servers.chrome_devtools.command, ['npx', '-y', 'chrome-devtools-mcp@latest', '--autoConnect']);

  // browser.fallback='playwright-bridge'
  const withPw = await loadProfile('work', { overrides: { 'browser.fallback': 'playwright-bridge' } });
  const pwCfg = JSON.parse(buildOpenCodeConfig(withPw).split('\n').filter((l) => !l.trim().startsWith('//')).join('\n'));
  assert.deepEqual(pwCfg.mcp.servers.playwright.command, ['npx', '-y', '@playwright/mcp@latest', '--extension']);

  // Tum 6 skill + 6 komut + researcher deny kurallari
  const out = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-v21-render-'));
  try {
    const r = await renderProfile({ profileName: 'work', outRoot: out });
    const skills = (await fs.readdir(path.join(out, 'work', 'opencode', 'skills'))).sort();
    assert.deepEqual(skills, [
      'derin-arastirma', 'hafiza-yonetimi', 'masaustu-otomasyon',
      'tarayici-kontrol', 'uygulama-kur', 'whatsapp-kontrol'
    ]);
    const cmds = (await fs.readdir(path.join(out, 'work', 'opencode', 'commands'))).sort();
    assert.deepEqual(cmds, ['arastir.md', 'durum.md', 'kur.md', 'ozet.md', 'tarayici.md', 'whatsapp.md']);

    const researcher = await fs.readFile(path.join(out, 'work', 'opencode', 'agents', 'researcher.md'), 'utf8');
    for (const tool of ['ajan_memory_save', 'ajan_artifact_save', 'ajan_desktop_lock', 'ajan_confirm_action', 'ajan_ask']) {
      assert.ok(researcher.includes(`action: ${tool}`), `researcher ${tool} aracini deny etmeli`);
    }
    const operator = await fs.readFile(path.join(out, 'work', 'opencode', 'agents', 'operator.md'), 'utf8');
    assert.match(operator, /ajan_memory_search/);
    assert.match(operator, /ajan_desktop_lock/);
    assert.match(operator, /windows_Snapshot/);
    assert.ok(r.outputs.includes('opencode/skills/tarayici-kontrol/SKILL.md'));
  } finally {
    await fs.rm(out, { recursive: true, force: true });
  }
});

test('probes: parseTailscaleServeStatus aktif URL, kapali durum ve ENOENT ayirir', () => {
  const active = parseTailscaleServeStatus('https://<machine>.tailnet.ts.net (tailnet only)\n|-- / proxy http://127.0.0.1:28894\n');
  assert.equal(active.ok, true);
  assert.equal(active.url, 'https://<machine>.tailnet.ts.net');

  const off = parseTailscaleServeStatus('No serve config\n');
  assert.equal(off.ok, false);
  assert.equal(off.url, null);

  const missing = parseTailscaleServeStatus('', Object.assign(new Error('missing'), { code: 'ENOENT' }));
  assert.equal(missing.ok, null);
  assert.equal(missing.url, null);
});

test('CLI ajanctl render --all: tum profilleri tek komutta uretir', async () => {
  const out = await fs.mkdtemp(path.join(os.tmpdir(), 'ajan-render-all-'));
  try {
    const res = await runNode(AJANCTL, ['render', '--all', '--out', out]);
    assert.equal(res.code, 0, res.stderr);
    const parsed = JSON.parse(res.stdout);
    assert.equal(parsed.ok, true);
    assert.ok(parsed.count >= 2);
    const names = parsed.profiles.map((p) => p.profile).sort();
    assert.ok(names.includes('work') && names.includes('personal'));
  } finally {
    await fs.rm(out, { recursive: true, force: true });
  }
});
