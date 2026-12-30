import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';

import { StateStore } from '../lib/state.mjs';
import { Logger } from '../lib/logger.mjs';

const execFileP = promisify(execFile);
const AJANCTL = fileURLToPath(new URL('../bin/ajanctl.mjs', import.meta.url));

async function tmpDir(prefix = 'ajan-b2-') {
  return fs.mkdtemp(path.join(os.tmpdir(), prefix));
}

test('state B2: sqlite roundtrip (kaydet -> yeni instance load -> esit)', async () => {
  const dir = await tmpDir();
  const file = path.join(dir, 'state', 'state.json');
  const s = new StateStore(file, { backend: 'sqlite' });
  await s.load();
  await s.mutate((d) => {
    d.counters.n = 42;
    d.counters.label = 'sqlite-test';
    d.jobs.j1 = { id: 'j1', status: 'completed', prompt: 'merhaba', createdAt: new Date().toISOString() };
    d.jobOrder.push('j1');
    d.deliveries.push({ at: new Date().toISOString(), event: 'job.completed', url: 'http://x/hook', ok: true, status: 200 });
  });
  const expected = s.snapshot();
  const backend = s.backend;
  s.close();

  const s2 = new StateStore(file, { backend: 'sqlite' });
  await s2.load();
  try {
    assert.deepEqual(s2.snapshot(), expected);
    assert.equal(s2.data.counters.n, 42);
    assert.equal(s2.data.jobs.j1.status, 'completed');
  } finally { s2.close(); }

  if (backend === 'sqlite') {
    // Ayni JSON semasi kv tablosunda; JSON dosyasi olusmamali, state.db olusmali.
    await fs.access(path.join(dir, 'state', 'state.db'));
    await assert.rejects(() => fs.access(file), (err) => err.code === 'ENOENT');
  } else {
    // node:sqlite yoksa graceful JSON fallback (roundtrip yine esit olmali).
    assert.equal(backend, 'json');
  }
});

test('state B2: AJAN_STATE_BACKEND=sqlite ortami backend olarak secilir', async () => {
  const dir = await tmpDir();
  const file = path.join(dir, 'state.json');
  const prev = process.env.AJAN_STATE_BACKEND;
  process.env.AJAN_STATE_BACKEND = 'sqlite';
  let s;
  try {
    s = new StateStore(file);
    await s.load();
    await s.mutate((d) => { d.counters.envTest = 7; });
    assert.ok(['sqlite', 'json'].includes(s.backend), 'backend: ' + s.backend);
    const expected = s.snapshot();
    s.close(); s = null;
    const s2 = new StateStore(file);
    await s2.load();
    try { assert.deepEqual(s2.snapshot(), expected); } finally { s2.close(); }
  } finally {
    if (s) s.close();
    if (prev === undefined) delete process.env.AJAN_STATE_BACKEND;
    else process.env.AJAN_STATE_BACKEND = prev;
  }
});

test('state B2: ajanctl state migrate JSON -> sqlite (oncesi yedek)', async () => {
  const dir = await tmpDir();
  const stateDir = path.join(dir, 'state');
  await fs.mkdir(stateDir, { recursive: true });
  const jsonFile = path.join(stateDir, 'state.json');
  const original = {
    version: 1,
    jobs: { a: { id: 'a', status: 'completed', prompt: 'is-a' } },
    jobOrder: ['a'],
    idempotency: {}, schedules: {}, counters: { x: 7 }, deliveries: []
  };
  await fs.writeFile(jsonFile, JSON.stringify(original, null, 2), 'utf8');

  let out;
  try {
    const res = await execFileP(process.execPath, [AJANCTL, 'state', 'migrate', '--state-file', jsonFile]);
    out = JSON.parse(res.stdout);
  } catch (err) {
    // node:sqlite'siz ortamda migrate hata vermeli ama JSON bozulmamali.
    assert.match(String(err.stdout || '') + String(err.stderr || '') + String(err.message || ''), /node:sqlite/);
    assert.deepEqual(JSON.parse(await fs.readFile(jsonFile, 'utf8')), original);
    return;
  }

  assert.equal(out.ok, true);
  assert.equal(out.jobs, 1);
  assert.equal(out.jobOrder, 1);
  assert.ok(out.backupJson && out.backupJson.startsWith(jsonFile), 'yedek dosyasi: ' + out.backupJson);
  assert.deepEqual(JSON.parse(await fs.readFile(out.backupJson, 'utf8')), original, 'yedek icerigi orijinal ile ayni olmali');
  assert.deepEqual(JSON.parse(await fs.readFile(jsonFile, 'utf8')), original, 'kaynak JSON korunmali');
  await fs.access(out.dbFile);

  const s = new StateStore(jsonFile, { backend: 'sqlite' });
  await s.load();
  try {
    assert.equal(s.backend, 'sqlite');
    assert.deepEqual(s.snapshot(), original);
  } finally { s.close(); }
});

test('logger B3: boyut rotasyonu .1-.3 zinciri, .4 yok, icerik korunur', async () => {
  const dir = await tmpDir('ajan-b3-');
  const file = path.join(dir, 'logs', 'agentd.jsonl');
  const logger = new Logger({ file, console: false, maxBytes: 200 });
  assert.equal(logger.maxBytes, 200);
  assert.equal(new Logger({ console: false }).maxBytes, 5 * 1024 * 1024);

  const total = 8;
  for (let i = 0; i < total; i++) logger.info('msg-' + i);
  await logger.flush();

  const names = await fs.readdir(path.dirname(file));
  assert.ok(names.includes('agentd.jsonl.1'), 'rotasyon dosyasi .1 olusmali: ' + names.join(','));
  assert.ok(!names.includes('agentd.jsonl.4'), '.4 olusmamali: ' + names.join(','));

  let combined = '';
  for (const n of names.filter((x) => x.startsWith('agentd.jsonl'))) {
    const full = path.join(path.dirname(file), n);
    const st = await fs.stat(full);
    assert.ok(st.size <= 200, `${n} boyutu esigi asmamali (${st.size})`);
    combined += await fs.readFile(full, 'utf8');
  }
  for (let i = 0; i < total; i++) {
    assert.ok(combined.includes(`"msg":"msg-${i}"`), `msg-${i} korunmaliydi`);
  }
});
