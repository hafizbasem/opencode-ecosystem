#!/usr/bin/env node
// ajanctl - Ajan Altyapi Kiti komut satiri: render, doctor, status, ask, backup, jobs, logs, audit, revoke, restore, acceptance, mcp-serve, token, state
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { renderProfile, doctorKit, KIT_VERSION } from '../lib/render.mjs';
import { KIT_ROOT, detectProfileForHost } from '../lib/config.mjs';
import { createOpenRouterClient } from '../lib/openrouter.mjs';
import { StateStore } from '../lib/state.mjs';
import { AuditStore } from '../lib/audit.mjs';
import { startStdioServer, resolveMcpBaseUrl, resolveMcpTokens } from '../lib/mcp-server.mjs';
import { probeFleet } from '../lib/fleet.mjs';
import { readGuardianEvents } from '../lib/guardian-log.mjs';
import { readSecretFile, writeSecretFile } from '../lib/secrets.mjs';
import { loadFirstSettings, resolveAgentRootDir, tryReadSecret, localAppDataBase } from '../lib/resolve.mjs';
import { resolveAcceptanceConfig, runAcceptance } from './acceptance.mjs';

function parse(argv) {
  const out = { _: [], flags: {}, sets: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const raw = a.slice(2);
      const eqIdx = raw.indexOf('=');
      if (eqIdx >= 1) {
        const k = raw.slice(0, eqIdx);
        const v = raw.slice(eqIdx + 1);
        if (k === 'set') out.sets.push(v);
        else out.flags[k] = v;
        continue;
      }
      const k = raw;
      const next = argv[i + 1];
      if (k === 'set') {
        if (next === undefined) throw new Error('--set icin k=v degeri gerekli');
        out.sets.push(next); i++;
      } else if (next === undefined || next.startsWith('--')) {
        out.flags[k] = true;
      } else {
        out.flags[k] = next; i++;
      }
    } else out._.push(a);
  }
  return out;
}

function overridesFromSets(sets) {
  const o = {};
  for (const s of sets) {
    const idx = s.indexOf('=');
    if (idx < 1) throw new Error(`--set bicimi k=v olmali: ${s}`);
    o[s.slice(0, idx).trim()] = s.slice(idx + 1);
  }
  return o;
}

async function listProfileNames(kitRoot = KIT_ROOT) {
  const entries = await fs.readdir(path.join(kitRoot, 'profiles'));
  return entries
    .filter((f) => f.endsWith('.json') && !f.startsWith('_') && f !== 'profile.schema.json')
    .map((f) => f.replace(/\.json$/, ''))
    .sort();
}

async function cmdRender(flags, sets) {
  const overrides = overridesFromSets(sets);
  if (flags.all) {
    const names = await listProfileNames();
    const results = [];
    for (const profileName of names) {
      const res = await renderProfile({ profileName, overrides, outRoot: flags.out || undefined });
      results.push({ ...res, outputs: undefined, files: res.outputs });
    }
    console.log(JSON.stringify({ ok: true, count: results.length, profiles: results }, null, 2));
    return;
  }
  const profileName = flags.profile || process.env.AJAN_PROFILE || 'work';
  const res = await renderProfile({ profileName, overrides, outRoot: flags.out || undefined });
  console.log(JSON.stringify({ ok: true, ...res, outputs: undefined, files: res.outputs }, null, 2));
}

// B11: tools-lock yapisal kontrolu (JS tarafi). Tam rug-pull (canli MCP sunucularla
// karsilastirma) scripts/tools-lock.ps1 -Check isidir; burada dosya varligi + JSON +
// servers/name yapisi dogrulanir ve sonuc rapora islenir (agir PS/MCP sondajı kosulmaz).
async function checkToolsLock(flags, kitRoot) {
  const file = (typeof flags['tools-lock'] === 'string' && flags['tools-lock'])
    ? path.resolve(flags['tools-lock'])
    : path.join(kitRoot, 'tools-lock.json');
  const fullCheckCommand = 'powershell -NoProfile -File scripts/tools-lock.ps1 -Check';
  let raw;
  try {
    raw = await fs.readFile(file, 'utf8');
  } catch {
    return {
      present: false, checked: false, ok: null, file, servers: null, problems: [],
      detail: 'tools-lock.json bulunamadi; check atlandi (otomatik uretilmez: scripts/tools-lock.ps1 -Generate)',
      fullCheckCommand
    };
  }
  const problems = [];
  let data = null;
  try { data = JSON.parse(raw.replace(/^\uFEFF/, '')); }
  catch (err) { problems.push('JSON cozumlenemedi: ' + err.message); }
  let serverCount = null;
  if (data) {
    if (!Array.isArray(data.servers)) {
      problems.push('servers dizisi yok');
    } else {
      serverCount = data.servers.length;
      data.servers.forEach((s, i) => {
        if (!s || typeof s.name !== 'string' || !s.name) problems.push(`servers[${i}] name yok`);
      });
    }
  }
  return {
    present: true,
    checked: true,
    ok: problems.length === 0,
    file,
    servers: serverCount,
    problems,
    detail: problems.length ? 'tools-lock check basarisiz: ' + problems.join('; ') : 'tools-lock yapisal check gecti',
    fullCheckCommand
  };
}

async function cmdDoctor(flags) {
  // --fixsiz: mevcut davranis aynen korunur (doctorKit raporu, ok degilse exit 1).
  if (!flags.fix) {
    const rep = await doctorKit();
    console.log(JSON.stringify(rep, null, 2));
    if (!rep.ok) process.exitCode = 1;
    return;
  }
  // B11: doctor --fix - yalniz guvenli otomatik duzeltmeler; kalanlar `unfixable` listesinde.
  const kitRoot = (typeof flags['kit-root'] === 'string' && flags['kit-root']) ? path.resolve(flags['kit-root']) : KIT_ROOT;
  const fixes = [];
  const unfixable = [];
  const seenProblems = new Set();
  const addUnfixable = (entry) => {
    const key = entry.action + '|' + (entry.profile || entry.path || '') + '|' + entry.problem;
    if (seenProblems.has(key)) return;
    seenProblems.add(key);
    unfixable.push(entry);
  };

  const before = await doctorKit({ kitRoot });

  // 1) Eksik log/state/artifacts klasorlerini olustur (agent koku: --root > settings > AjanInfra).
  const agentRoot = await resolveAgentRootDir({ flags, kitRoot });
  for (const name of ['logs', 'state', 'artifacts']) {
    const dir = path.join(agentRoot, name);
    let st = null;
    try { st = await fs.stat(dir); } catch { st = null; }
    if (st && st.isDirectory()) {
      fixes.push({ action: 'mkdir', path: dir, created: false, ok: true });
    } else if (st) {
      addUnfixable({ action: 'mkdir', path: dir, ok: false, problem: 'klasor yerine dosya var: ' + dir });
    } else {
      try {
        await fs.mkdir(dir, { recursive: true });
        fixes.push({ action: 'mkdir', path: dir, created: true, ok: true });
      } catch (err) {
        addUnfixable({ action: 'mkdir', path: dir, ok: false, problem: err.message });
      }
    }
  }

  // 2) Rendered profilleri yeniden render et (varsa).
  const profileNames = [];
  if (typeof flags.profile === 'string' && flags.profile) {
    profileNames.push(flags.profile);
  } else {
    try {
      const entries = await fs.readdir(path.join(kitRoot, 'rendered'), { withFileTypes: true });
      for (const e of entries.filter((x) => x.isDirectory()).sort((a, b) => a.name.localeCompare(b.name))) profileNames.push(e.name);
    } catch { /* rendered yoksa yeniden render edilecek profil de yok */ }
  }
  const reRendered = [];
  for (const profileName of profileNames) {
    try {
      const r = await renderProfile({
        profileName, kitRoot,
        outRoot: (typeof flags.out === 'string' && flags.out) ? path.resolve(flags.out) : undefined
      });
      fixes.push({ action: 'render', profile: profileName, ok: true, outDir: r.outDir, files: r.files });
      reRendered.push(profileName);
    } catch (err) {
      addUnfixable({ action: 'render', profile: profileName, ok: false, problem: err.message });
    }
  }

  // 3) tools-lock varsa check kos ve raporla (yapisal JS kontrolu; tam kontrol PS scriptinde).
  const toolsLock = await checkToolsLock(flags, kitRoot);
  if (!toolsLock.present) {
    addUnfixable({ action: 'tools-lock-check', path: toolsLock.file, ok: false, problem: toolsLock.detail });
  } else if (!toolsLock.ok) {
    addUnfixable({ action: 'tools-lock-check', path: toolsLock.file, ok: false, problem: 'tools-lock check basarisiz: ' + toolsLock.problems.join('; ') });
  }

  // 4) Doctor'in bulup otomatik duzeltemedigi sorunlar fixsiz kalir.
  for (const p of (before.problems || [])) {
    addUnfixable({ action: 'doctor', ok: false, problem: p });
  }

  const rep = await doctorKit({ kitRoot });
  const problems = [...(rep.problems || [])];
  if (toolsLock.present && !toolsLock.ok) problems.push('tools-lock check basarisiz: ' + toolsLock.problems.join('; '));
  const ok = Boolean(rep.ok) && !(toolsLock.present && !toolsLock.ok);
  console.log(JSON.stringify({
    ...rep,
    ok,
    problems,
    fix: true,
    agentRoot,
    fixes,
    unfixable,
    toolsLock,
    reRendered,
    renderedProfiles: reRendered
  }, null, 2));
  if (!ok) process.exitCode = 1;
}

async function fetchJsonSafe(url, opts = {}) {
  const signal = AbortSignal.timeout(10000);
  const res = await fetch(url, { ...opts, signal });
  const text = await res.text();
  let data = text;
  try { data = JSON.parse(text); } catch { /* ham metin kalir */ }
  return { status: res.status, ok: res.ok, data };
}

async function cmdFleet(flags) {
  const settings = await loadFirstSettings({ flags });
  const peers = (settings && settings.fleet && Array.isArray(settings.fleet.peers)) ? settings.fleet.peers : [];
  const res = await probeFleet(peers);
  console.log(JSON.stringify({
    ok: true,
    self: settings ? { profile: settings.profile, label: settings.machine && settings.machine.label, role: settings.machine && settings.machine.role } : null,
    ...res
  }, null, 2));
}

async function cmdStatus(flags) {
  const settings = await loadFirstSettings({ flags });
  const port = flags.port || (settings && settings.controlPlane && settings.controlPlane.port) || 28900;
  const base = String(flags.url || process.env.AJAN_AGENTD_URL || `http://127.0.0.1:${port}`).replace(/\/+$/, '');
  let token = (process.env.AJAN_TOKEN || process.env.AJAN_CONTROL_TOKEN || '').trim();
  if (!token && typeof flags['token-file'] === 'string' && flags['token-file']) {
    token = await tryReadSecret(path.resolve(flags['token-file']));
  }
  if (!token) {
    const rootDir = await resolveAgentRootDir({ flags, settings });
    token = await tryReadSecret(path.join(rootDir, 'secrets', 'control-token.txt'));
    if (!token) token = await tryReadSecret(path.join(rootDir, 'secrets', 'agent-token.txt'));
  }
  const h = await fetchJsonSafe(`${base}/health`);
  if (!token) {
    console.log(JSON.stringify({ health: h.data, note: 'token bulunamadi; /v1/status atlandi (--token-file veya AJAN_TOKEN)' }, null, 2));
    return;
  }
  const s = await fetchJsonSafe(`${base}/v1/status`, { headers: { authorization: `Bearer ${token}` } });
  console.log(JSON.stringify({ health: h.data, status: s.data, httpStatus: s.status }, null, 2));
  if (!s.ok) process.exitCode = 1;
}

async function copyIfExists(src, dest) {
  try { await fs.access(src); } catch { return false; }
  await fs.cp(src, dest, { recursive: true, force: true });
  return true;
}

async function cmdBackup(flags) {
  const rootDir = await resolveAgentRootDir({ flags });
  const settingsFile = (typeof flags.settings === 'string' && flags.settings)
    ? path.resolve(flags.settings)
    : path.join(rootDir, 'settings.json');
  const settings = JSON.parse((await fs.readFile(settingsFile, 'utf8')).replace(/^\uFEFF/, ''));
  const root = (typeof flags.root === 'string' && path.isAbsolute(flags.root))
    ? path.resolve(flags.root)
    : path.join(localAppDataBase(), settings.agentRootName || 'AjanInfra');
  const label = (settings.machine && settings.machine.label) || 'MAKINE';
  const stamp = new Date().toISOString().replace(/[:T]/g, '-').slice(0, 19);
  const outBase = flags.out || path.join(os.homedir(), 'AjanYedek');
  const dest = path.join(outBase, `${label}-${stamp}`);
  await fs.mkdir(dest, { recursive: true });
  const copied = [];
  // opencode yapilandirmasi + ajan runtime (sirlar ve uygulama loglari haric; audit zinciri dahil)
  if (await copyIfExists(path.join(os.homedir(), '.config', 'opencode'), path.join(dest, 'opencode-config'))) copied.push('opencode-config');
  if (await copyIfExists(path.join(root, 'settings.json'), path.join(dest, 'settings.json'))) copied.push('settings.json');
  if (await copyIfExists(path.join(root, 'state'), path.join(dest, 'state'))) copied.push('state');
  if (await copyIfExists(path.join(root, 'artifacts'), path.join(dest, 'artifacts'))) copied.push('artifacts');
  if (await copyIfExists(path.join(root, 'audit'), path.join(dest, 'audit'))) copied.push('audit');
  console.log(JSON.stringify({ ok: true, dest, copied, note: 'secrets ve logs kopyalanmaz; anahtarlar/parolalar icin ayri guvenli yedek tutun.' }, null, 2));
}

// Yedek zekâ: OpenRouter (OpenCode Go erisilemediginde). Anahtar: OPENROUTER_API_KEY veya secrets\openrouter-key.txt (DPAPI destekli)
async function cmdAsk(flags, positionals) {
  const promptText = [...positionals, ...(flags.prompt && flags.prompt !== true ? [flags.prompt] : [])].join(' ').trim();
  if (!promptText) throw new Error('Kullanim: ajanctl ask "soru" [--system "..."] [--max-tokens N] [--json] [--effort max] [--model ...]');
  const settings = await loadFirstSettings({ flags });
  const fb = (settings && settings.fallback) || {};
  let key = (process.env.OPENROUTER_API_KEY || '').trim();
  if (!key) {
    const rootDir = await resolveAgentRootDir({ flags, settings });
    key = await tryReadSecret(path.join(rootDir, 'secrets', 'openrouter-key.txt'));
  }
  if (!key) throw new Error('OPENROUTER_API_KEY bulunamadi (ortam degiskeni veya %LOCALAPPDATA%\\<agentRootName>\\secrets\\openrouter-key.txt)');
  const maxTokens = flags['max-tokens'] ? Number(flags['max-tokens']) : undefined;
  if (maxTokens != null && (!Number.isInteger(maxTokens) || maxTokens < 16 || maxTokens > 32000)) throw new Error('--max-tokens 16..32000 arasi tamsayi olmali');
  const effort = (typeof flags.effort === 'string' && flags.effort) || fb.reasoningEffort || 'max';
  if (effort !== 'max') throw new Error('Yedek modelde yalnizca reasoning effort "max" desteklenir (--effort max kullan)');
  const client = createOpenRouterClient({
    apiKey: key, baseUrl: fb.baseUrl, model: flags.model || fb.model,
    providerOnly: fb.providerOnly, allowFallbacks: fb.allowFallbacks, reasoningEffort: effort,
    maxTokens: fb.maxTokens, temperature: fb.temperature, timeoutMs: fb.timeoutMs,
    enabled: fb.enabled !== false && (fb.provider || 'openrouter') === 'openrouter',
    appTitle: 'Ajan Altyapi Kiti CLI (' + ((settings && settings.machine && settings.machine.label) || 'AJAN') + ')'
  });
  const ans = await client.chat({ system: typeof flags.system === 'string' ? flags.system : undefined, user: promptText, maxTokens, reasoningEffort: effort });
  if (flags.json) console.log(JSON.stringify({ ok: true, ...ans }, null, 2));
  else console.log(ans.text || '(bos yanit)');
}

// B8 + E1: token rotate — yeni 48 karakterlik token uret, Windows'ta DPAPI + dar ACL (POSIX'te 0600) ile yaz.
async function cmdTokenRotate(flags) {
  const agent = !!flags['agent-token'];
  let secretsDir = null;
  if (typeof flags['secrets-dir'] === 'string' && flags['secrets-dir']) {
    secretsDir = path.resolve(flags['secrets-dir']);
  } else {
    const rootDir = await resolveAgentRootDir({ flags });
    secretsDir = path.basename(rootDir) === 'secrets' ? rootDir : path.join(rootDir, 'secrets');
  }
  const token = crypto.randomBytes(36).toString('base64url'); // tam 48 karakter
  const file = path.join(secretsDir, agent ? 'agent-token.txt' : 'control-token.txt');
  const written = await writeSecretFile(file, token);
  console.log(JSON.stringify({
    ok: true,
    kind: agent ? 'agent' : 'admin',
    file: written.file,
    encrypted: written.encrypted,
    length: token.length,
    rotatedAt: new Date().toISOString(),
    note: 'Token degeri ciktiya yazilmaz (Windows DPAPI sifreli); degisikligin etkili olmasi icin agentd yeniden baslatilmali.'
  }, null, 2));
}

// B2: JSON veya SQLite state yolunu coz.
async function resolveStateJsonFile(flags) {
  const exists = async (p) => { try { await fs.access(p); return true; } catch { return false; } };
  if (typeof flags['state-file'] === 'string' && flags['state-file']) return path.resolve(flags['state-file']);
  if (typeof flags.state === 'string' && flags.state) {
    const s = path.resolve(flags.state);
    return /\.(json|db)$/i.test(s) ? s : path.join(s, 'state.json');
  }
  if (typeof flags.root === 'string' && flags.root && path.isAbsolute(flags.root)) {
    const r = path.resolve(flags.root);
    if (/\.(json|db)$/i.test(r)) return r;
    if (path.basename(r) === 'state') return path.join(r, 'state.json');
    const nested = path.join(r, 'state', 'state.json');
    if (await exists(nested)) return nested;
    const nestedDb = path.join(r, 'state', 'state.db');
    if (await exists(nestedDb)) return nestedDb;
    const flat = path.join(r, 'state.json');
    if (await exists(flat)) return flat;
    const flatDb = path.join(r, 'state.db');
    if (await exists(flatDb)) return flatDb;
    return nested;
  }
  const rootDir = await resolveAgentRootDir({ flags });
  return path.join(rootDir, 'state', 'state.json');
}

async function cmdStateMigrate(flags) {
  const jsonFile = await resolveStateJsonFile(flags);
  const dbFile = /\.json$/i.test(jsonFile) ? jsonFile.slice(0, -5) + '.db' : path.join(path.dirname(jsonFile), 'state.db');
  let raw;
  try {
    raw = await fs.readFile(jsonFile, 'utf8');
  } catch {
    throw new Error(`JSON state bulunamadi: ${jsonFile} (--state-file/--state/--root ile yol verin)`);
  }
  let parsed;
  try { parsed = JSON.parse(raw.replace(/^\uFEFF/, '')); }
  catch { throw new Error(`JSON state cozumlenemedi: ${jsonFile}`); }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error(`JSON state bir nesne olmali: ${jsonFile}`);

  // 1) Yedek (kopya oncesi): JSON + varsa mevcut DB (+WAL/SHM yan dosyalari).
  const stamp = new Date().toISOString().replace(/[:.]/g, '-');
  const backupJson = `${jsonFile}.bak-${stamp}`;
  await fs.copyFile(jsonFile, backupJson);
  let backupDb = null;
  for (const suffix of ['', '-wal', '-shm']) {
    const src = dbFile + suffix;
    try {
      await fs.access(src);
      await fs.copyFile(src, `${dbFile}.bak-${stamp}${suffix}`);
      if (!suffix) backupDb = `${dbFile}.bak-${stamp}`;
    } catch { /* yan dosya yoksa atla */ }
  }

  // 2) SQLite'a yaz ve dogrula (yeni instance load).
  const data = {
    version: 1, jobs: {}, jobOrder: [], idempotency: {}, schedules: {}, counters: {}, deliveries: [],
    ...parsed
  };
  if (!data.jobs || typeof data.jobs !== 'object') data.jobs = {};
  if (!Array.isArray(data.jobOrder)) data.jobOrder = [];
  if (!data.idempotency || typeof data.idempotency !== 'object') data.idempotency = {};
  if (!data.counters || typeof data.counters !== 'object') data.counters = {};
  if (!data.schedules || typeof data.schedules !== 'object') data.schedules = {};
  if (!Array.isArray(data.deliveries)) data.deliveries = [];

  const store = new StateStore(jsonFile, { backend: 'sqlite', dbFile });
  try {
    store.data = data;
    await store.save();
    if (store.backend !== 'sqlite') {
      throw new Error('node:sqlite kullanilamiyor (bu Node surumunde yok); JSON state korundu, migrate yapilmadi');
    }
  } finally {
    store.close();
  }
  const verify = new StateStore(jsonFile, { backend: 'sqlite', dbFile });
  try {
    await verify.load();
    console.log(JSON.stringify({
      ok: true,
      jsonFile,
      dbFile,
      backupJson,
      backupDb,
      jobs: Object.keys(verify.data.jobs || {}).length,
      jobOrder: (verify.data.jobOrder || []).length,
      deliveries: (verify.data.deliveries || []).length,
      migratedAt: new Date().toISOString(),
      note: 'Kaynak JSON dosyasi korundu; v3.1+ agentd varsayilan olarak (auto/sqlite) node:sqlite WAL backendini kullanir.'
    }, null, 2));
  } finally {
    verify.close();
  }
}

// B11b: son isleri state.json VEYA state.db (SQLite) uzerinden listele.
async function cmdJobs(flags) {
  const statePath = await resolveStateJsonFile(flags);
  const exists = async (p) => { try { await fs.access(p); return true; } catch { return false; } };
  const explicitBackend = String(flags.backend || process.env.AJAN_STATE_BACKEND || 'auto').toLowerCase();
  const wantsJsonOnly = explicitBackend === 'json';
  const dbPath = /\.db$/i.test(statePath) ? statePath : statePath.replace(/\.json$/i, '.db');
  const preferSqlite = !wantsJsonOnly && (explicitBackend === 'sqlite' || explicitBackend === 'auto' || /\.db$/i.test(statePath));

  let data = null;
  let usedFile = statePath;
  let backend = 'json';

  if (preferSqlite && (await exists(dbPath))) {
    const store = new StateStore(statePath, { backend: 'sqlite', dbFile: dbPath });
    try {
      await store.load();
      data = store.data;
      backend = store.backend;
      usedFile = backend === 'sqlite' ? dbPath : statePath;
    } finally {
      store.close();
    }
  } else if (await exists(statePath)) {
    const raw = await fs.readFile(statePath, 'utf8');
    try { data = JSON.parse(raw.replace(/^\uFEFF/, '')); } catch { throw new Error(`state cozumlenemedi: ${statePath}`); }
  } else if (await exists(dbPath)) {
    const store = new StateStore(statePath, { backend: 'sqlite', dbFile: dbPath });
    try {
      await store.load();
      data = store.data;
      backend = store.backend;
      usedFile = backend === 'sqlite' ? dbPath : statePath;
    } finally {
      store.close();
    }
  } else {
    throw new Error(`state dosyasi bulunamadi: ${statePath} (--state-file/--state/--root veya --settings ile yol verin)`);
  }

  const limitRaw = flags.limit != null && flags.limit !== true ? Number(flags.limit) : 10;
  if (!Number.isFinite(limitRaw) || limitRaw < 1) throw new Error('--limit pozitif tamsayi olmali');
  const limit = Math.floor(limitRaw);
  const statusFilter = typeof flags.status === 'string' && flags.status ? flags.status.trim().toLowerCase() : null;
  const jobsMap = (data && data.jobs && typeof data.jobs === 'object') ? data.jobs : {};
  const order = Array.isArray(data.jobOrder) ? data.jobOrder : Object.keys(jobsMap);
  let jobs = [...order].reverse().map((id) => jobsMap[id]).filter(Boolean);
  if (statusFilter) jobs = jobs.filter((j) => String(j.status || '').toLowerCase() === statusFilter);
  jobs = jobs.slice(0, limit);
  console.log(JSON.stringify({ ok: true, backend, stateFile: usedFile, total: Object.keys(jobsMap).length, count: jobs.length, jobs }, null, 2));
}

// B11b: agentd.jsonl son N satir (varsayilan 50); buyuk loglarda yalniz son parca okunur.
async function readTailText(filePath, maxBytes = 512 * 1024) {
  const st = await fs.stat(filePath);
  if (st.size <= maxBytes) return fs.readFile(filePath, 'utf8');
  const fh = await fs.open(filePath, 'r');
  try {
    const buf = Buffer.allocUnsafe(maxBytes);
    const { bytesRead } = await fh.read(buf, 0, maxBytes, st.size - maxBytes);
    const chunk = buf.subarray(0, bytesRead).toString('utf8');
    // Ilk yarim kalmis satiri atla.
    const nl = chunk.indexOf('\n');
    return nl >= 0 ? chunk.slice(nl + 1) : chunk;
  } finally {
    await fh.close();
  }
}

async function cmdLogs(flags) {
  let logFile;
  if (typeof flags['log-file'] === 'string' && flags['log-file']) {
    logFile = path.resolve(flags['log-file']);
  } else {
    const rootDir = await resolveAgentRootDir({ flags });
    logFile = path.basename(rootDir) === 'logs' ? path.join(rootDir, 'agentd.jsonl') : path.join(rootDir, 'logs', 'agentd.jsonl');
  }
  const tailRaw = flags.tail != null && flags.tail !== true ? Number(flags.tail) : 50;
  if (!Number.isInteger(tailRaw) || tailRaw < 1 || tailRaw > 10000) throw new Error('--tail 1..10000 arasi tamsayi olmali');
  let raw;
  try {
    raw = await readTailText(logFile);
  } catch {
    throw new Error(`log dosyasi bulunamadi: ${logFile} (--log-file/--root veya --settings ile yol verin)`);
  }
  const levelFilter = typeof flags.level === 'string' && flags.level ? flags.level.trim().toLowerCase() : null;
  let lines = raw.split(/\r?\n/).filter((l) => l.length > 0);
  if (levelFilter) {
    lines = lines.filter((l) => {
      try { return String(JSON.parse(l).level || '').toLowerCase() === levelFilter; } catch { return false; }
    });
  }
  for (const line of lines.slice(-tailRaw)) console.log(line);
}

// P3 cevrimdisi adli dogrulama: audit.jsonl hash-chain'ini agentd calismadan dogrular ve son kayitlari gosterir.
async function cmdAudit(flags) {
  let auditFile;
  if (typeof flags['audit-file'] === 'string' && flags['audit-file']) {
    auditFile = path.resolve(flags['audit-file']);
  } else {
    const rootDir = await resolveAgentRootDir({ flags });
    auditFile = path.basename(rootDir) === 'audit' ? path.join(rootDir, 'audit.jsonl') : path.join(rootDir, 'audit', 'audit.jsonl');
  }
  const tailRaw = flags.tail != null && flags.tail !== true ? Number(flags.tail) : 20;
  if (!Number.isInteger(tailRaw) || tailRaw < 0 || tailRaw > 500) throw new Error('--tail 0..500 arasi tamsayi olmali');
  const store = new AuditStore({ file: auditFile });
  const { records, chain } = await store.readAndVerify();
  const out = {
    ok: Boolean(chain.ok),
    auditFile,
    total: records.length,
    chain,
    records: flags.verify ? undefined : (tailRaw === 0 ? [] : records.slice(-tailRaw))
  };
  console.log(JSON.stringify(out, null, 2));
  if (!chain.ok) process.exitCode = 1;
}

// B11b: agent tokeni iptal et - yalniz agent-token.txt silinir; admin (control) tokenina ASLA dokunulmaz.
async function cmdRevoke(flags) {
  if (flags.admin || flags['control-token']) {
    throw new Error('revoke yalniz agent tokeni iptal eder; admin (control) tokeni bu komut silmez. Admin token degistirmek icin: ajanctl token rotate');
  }
  let secretsDir;
  if (typeof flags['secrets-dir'] === 'string' && flags['secrets-dir']) {
    secretsDir = path.resolve(flags['secrets-dir']);
  } else {
    const rootDir = await resolveAgentRootDir({ flags });
    secretsDir = path.basename(rootDir) === 'secrets' ? rootDir : path.join(rootDir, 'secrets');
  }
  const file = path.join(secretsDir, 'agent-token.txt');
  const adminFile = path.join(secretsDir, 'control-token.txt');
  let existed = false;
  try { await fs.access(file); existed = true; } catch { /* yok */ }
  if (existed) await fs.rm(file, { force: true });
  const steps = [
    `Agent token dosyasi silindi: ${file} (admin/control tokenina dokunulmadi: ${adminFile}).`,
    'Etkinin tam olmasi icin agentd yeniden baslatilmali; agentd artik read token yukleyemez, yalniz admin token kalir.',
    'Dosya otomatik yeniden uretilmez (agentd token dosyasi olusturmaz); yeni agent token yalniz acik komutla cikarilir: ajanctl token rotate --agent-token',
    'Eski agent tokeni kullanan istemci/telefon varsa once guvenli kanaldan yeni tokeni paylasip sonra agentd yeniden baslatin; token degerini ciktiya/loglara yazmayin.',
    'Admin tokeni degistirmek gerekiyorsa bu komutu kullanmayin: ajanctl token rotate (admin tokeni bu komut silmez).'
  ];
  console.log(JSON.stringify({ ok: true, revoked: 'agent', file, existed, deleted: existed, adminTokenFile: adminFile, adminTokenUntouched: true, steps }, null, 2));
}

// B11b: restore komutunu URETIR/yazdirir; gercek restore CALISTIRMAZ (script interactive EVET onayi ister).
function psQuote(v) {
  return '"' + String(v).replace(/"/g, '`"') + '"';
}

async function cmdRestore(flags) {
  const script = path.join(KIT_ROOT, 'scripts', 'backup-restic.ps1');
  let scriptExists = false;
  try { await fs.access(script); scriptExists = true; } catch { /* yok */ }
  const snapshotId = (typeof flags.snapshot === 'string' && flags.snapshot) || 'latest';
  const base = localAppDataBase();
  const target = (typeof flags.target === 'string' && flags.target) || path.join(base, 'restore-ajan');
  const command = [
    'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', psQuote(script),
    '-Restore', '-SnapshotId', psQuote(snapshotId), '-RestoreTarget', psQuote(target)
  ].join(' ');
  const steps = [
    'RESTIC_REPOSITORY ve RESTIC_PASSWORD_FILE ortam degiskenlerinin tanimli oldugunu dogrulayin (Get-ChildItem Env:RESTIC_*).',
    'Once dogrulama: restic snapshots (repo ve parola dogru mu?).',
    'Restore komutunu inceleyip kendiniz calistirin; script interactive modda EVET onayi ister, otomasyon icin -Force eklenebilir.',
    'Restore sonrasi dosyalari yerine koyun (%LOCALAPPDATA%\\<agentRootName>\\{settings.json,state,artifacts} ve ~\\.config\\opencode); varsa stale state\\*.pid silin.',
    'Kontrol duzlemini yeniden baslatin ve ajanctl doctor ile dogrulayin.'
  ];
  console.log(JSON.stringify({
    ok: true, dryRun: true, command, script, scriptExists, snapshotId,
    restoreTarget: path.resolve(target), steps,
    note: 'Gercek restore calistirilmadi; yalniz komut uretildi.'
  }, null, 2));
}

// v3.2: ajan-guardian.mjs guvenlik olaylarini (logs/guardian.jsonl) cevrimdisi/yerel oku.
async function cmdGuardian(flags) {
  let file;
  if (typeof flags.file === 'string' && flags.file) {
    file = path.resolve(flags.file);
  } else {
    const rootDir = await resolveAgentRootDir({ flags });
    file = path.basename(rootDir) === 'logs'
      ? path.join(rootDir, 'guardian.jsonl')
      : path.join(rootDir, 'logs', 'guardian.jsonl');
  }
  const tailRaw = flags.tail != null && flags.tail !== true ? Number(flags.tail) : 30;
  if (!Number.isInteger(tailRaw) || tailRaw < 0 || tailRaw > 500) throw new Error('--tail 0..500 arasi tamsayi olmali');
  const data = await readGuardianEvents(file, { tail: tailRaw });
  console.log(JSON.stringify(data, null, 2));
  if (!data.ok) process.exitCode = 1;
}

// v3.2: Sifir-sir tasinabilir kurulum paketi (baska PC'ye aktarma icin, SHA256SUMS + IS-PC-KURULUM.txt).
const BUNDLE_SKIP_DIRS = new Set(['.git', 'logs', 'backups', 'secrets', 'node_modules', 'AjanYedek', 'dist', 'transfer']);
const BUNDLE_SKIP_FILES = new Set(['versions.lock.json', 'tools-lock.json', '.env', '.env.local', 'desktop.ini', 'Thumbs.db']);
const BUNDLE_TEXT_EXT = new Set(['.mjs', '.js', '.json', '.jsonc', '.ps1', '.cmd', '.md', '.txt', '.tpl', '.yml', '.yaml', '.html', '.css']);
const BUNDLE_SECRET_PATTERNS = [
  /sk-or-v1-[A-Za-z0-9_-]{16,}/i,
  /\bsk-ant-[A-Za-z0-9_-]{16,}\b/,
  /\bsk-(?:proj-|live-|test-)[A-Za-z0-9_-]{20,}\b/,
  /\btvly-(?:dev-|prod-)[A-Za-z0-9_-]{16,}\b/,
  /\bfc-[A-Za-z0-9_-]{20,}\b/,
  /\bpplx-[A-Za-z0-9_-]{20,}\b/,
  /\bxox[baprs]-[A-Za-z0-9-]{20,}\b/,
  /\b(?:gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{24,})\b/,
  /\bAKIA[0-9A-Z]{16}\b/,
  /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\r\n]+[A-Za-z0-9+/=]{24,}/,
  /\b01000000[0-9a-fA-F]{192,}\b/
];

function hasLiteralBundleSecret(text) {
  return BUNDLE_SECRET_PATTERNS.some((re) => re.test(text));
}

async function collectBundleFiles(rootDir, relDir = '', out = []) {
  const entries = await fs.readdir(path.join(rootDir, relDir), { withFileTypes: true });
  for (const e of entries) {
    if (e.isDirectory()) {
      if (BUNDLE_SKIP_DIRS.has(e.name)) continue;
      await collectBundleFiles(rootDir, relDir ? path.join(relDir, e.name) : e.name, out);
    } else if (e.isFile()) {
      if (BUNDLE_SKIP_FILES.has(e.name)) continue;
      if (/\.bak-|\.zip$|\.log$|\.pid$|\.db(?:-wal|-shm)?$/i.test(e.name)) continue;
      out.push(relDir ? path.join(relDir, e.name) : e.name);
    }
  }
  return out;
}

async function cmdBundle(flags) {
  const kitRoot = (typeof flags['kit-root'] === 'string' && flags['kit-root']) ? path.resolve(flags['kit-root']) : KIT_ROOT;
  const stamp = new Date().toISOString().replace(/[:T]/g, '-').slice(0, 19);
  const outDir = (typeof flags.out === 'string' && flags.out)
    ? path.resolve(flags.out)
    : path.join(os.homedir(), 'AjanTransfer', `AJAN-ALTYAPI-KITI-v${KIT_VERSION}-${stamp}`);
  // Hedef klasor kitin icindeyse sonsuz donguyu engelle (yalniz BUNDLE_SKIP_DIRS icindeki 'transfer/' altina izin verilir)
  const relCheck = path.relative(kitRoot, outDir);
  const firstSeg = relCheck ? relCheck.split(/[\\/]/)[0] : '';
  if (relCheck && !relCheck.startsWith('..') && !path.isAbsolute(relCheck) && firstSeg !== 'transfer') {
    throw new Error('Hedef bundle klasoru kit klasorunun icinde olamaz (--out ile dis yol veya transfer/ altini verin)');
  }
  await fs.mkdir(outDir, { recursive: true });
  const relFiles = (await collectBundleFiles(kitRoot)).sort();
  const shaLines = [];
  const secretFindings = [];
  for (const rel of relFiles) {
    const src = path.join(kitRoot, rel);
    const dst = path.join(outDir, rel);
    await fs.mkdir(path.dirname(dst), { recursive: true });
    const buf = await fs.readFile(src);
    const ext = path.extname(rel).toLowerCase();
    // Test fixtures disinda gercek sir sizintisi olup olmadigini denetle
    const normRel = rel.replace(/\\/g, '/');
    if (BUNDLE_TEXT_EXT.has(ext) && !normRel.startsWith('src/test/') && !normRel.startsWith('tests/')) {
      const txt = buf.toString('utf8');
      if (hasLiteralBundleSecret(txt)) {
        secretFindings.push(normRel);
        continue;
      }
    }
    await fs.writeFile(dst, buf);
    const hash = crypto.createHash('sha256').update(buf).digest('hex');
    shaLines.push(`${hash}  ${normRel}`);
  }
  if (secretFindings.length > 0) {
    await fs.rm(outDir, { recursive: true, force: true });
    throw new Error(`Sir taramasi basarisiz - paket iptal edildi: ${secretFindings.join(', ')}`);
  }
  await fs.writeFile(path.join(outDir, 'SHA256SUMS.txt'), shaLines.join('\n') + '\n', 'utf8');
  const guide = [
    `AJAN ALTYAPI KITI v${KIT_VERSION} - YENI PC (IS PC) KURULUM REHBERI`,
    '====================================================================',
    '',
    'Bu paket SIFIR SIR icerir (DPAPI tokenlar, parolalar ve loglar dahil degildir).',
    'Sahsi base makineniz (XBASEMX / <machine>.tailnet.ts.net) zaten profiles/personal.json',
    've profiles/work.json (fleet.peers) icinde hazir kayitlidir.',
    '',
    'IS PC\'DE YAPILACAKLAR (TEK TIK + 2 KISA ADIM):',
    '  1. Bu ZIP\'i is PC\'de OneDrive disi bir klasore cikarin (orn. D:\\COMPUTERUSEAGENT veya C:\\AjanKit).',
    '  2. BASLAT.cmd dosyasina cift tiklayin ve [7] secin (Tek tikla Yeni IS PC tam kurulumu):',
    '     - Is PC donanim/OS/MAC bilgilerini profiles/work.json icine yazar (max erisim + XBASEMX filo bagi),',
    '     - Tailscale, RustDesk (imzali MSI), OpenSSH, OpenCode, uv/windows-mcp, browse,',
    '       ajan-agentd (SQLite + DPAPI) ve tum zamanlanmis gorevleri otomatik kurar (UAC EVET),',
    '     - Kurulum sonunda tam dogrulama (verify) calistirir.',
    '     (Isterseniz adim adim [5] Tani -> [1] Tam kurulum seklinde de yapabilirsiniz.)',
    '  3. Tailscale\'de ayni hesapla giris yapin + Settings > Run unattended acin.',
    '     Sonra BASLAT.cmd -> [3] secin (pair.ps1 -Tailscale -ConfigureServe -IncludePanel -QrImage).',
    '     Hem 443 OpenCode hem 8443 /panel acilir, ekranda net siyah-beyaz QR gorseli cikar.',
    '  4. Istege bagli: OpenRouter / Exa API anahtarlarini DPAPI kasasina kaydetmek icin:',
    '     .\\scripts\\04-research.ps1   (RustDesk icin kalici sifre + Unattended access acin).',
    '',
    'NOT: Kurulum bitince is PC\'deki profiles\\work.json dosyasini (sifir sir icerir)',
    'XBASEMX\'teki kitin profiles\\ klasorune kopyalayip `ajanctl render --all` yaparsaniz',
    'XBASEMX\'ten de is PC\'nin canli sagligini (ajanctl fleet / /panel) gorebilirsiniz.',
    ''
  ].join('\r\n');
  await fs.writeFile(path.join(outDir, 'IS-PC-KURULUM.txt'), guide, 'utf8');
  console.log(JSON.stringify({
    ok: true,
    version: KIT_VERSION,
    outDir,
    filesCopied: shaLines.length,
    secretScanClean: true,
    manifest: path.join(outDir, 'SHA256SUMS.txt'),
    guide: path.join(outDir, 'IS-PC-KURULUM.txt')
  }, null, 2));
}

// B6: kabul paketi (bkz. bin/acceptance.mjs).
async function cmdAcceptance(flags) {
  const config = await resolveAcceptanceConfig({ flags, env: process.env });
  const summary = await runAcceptance(config);
  console.log(JSON.stringify(summary, null, 2));
  if (!summary.ok) process.exitCode = 1;
}

// M1: MCP stdio sunucusu (stdout = protokol kanali; baska hicbir sey yazilmaz).
async function cmdMcpServe(flags) {
  const baseUrl = (typeof flags.url === 'string' && flags.url) || resolveMcpBaseUrl(process.env);
  if (typeof flags['token-file'] === 'string' && flags['token-file']) {
    const token = await readSecretFile(path.resolve(flags['token-file']));
    console.error(`[ajanctl mcp-serve] agentd: ${baseUrl}, token: ${token ? 'file' : 'yok'}`);
    await startStdioServer({ baseUrl, token });
    return;
  }
  const { readToken, adminToken } = await resolveMcpTokens();
  const mode = adminToken ? (readToken && readToken !== adminToken ? 'admin+read' : 'admin') : (readToken ? 'read' : 'yok');
  console.error(`[ajanctl mcp-serve] agentd: ${baseUrl}, token: ${mode}`);
  await startStdioServer({ baseUrl, readToken, adminToken });
}

function usage() {
  console.log(`ajanctl v${KIT_VERSION} - Ajan Altyapi Kiti CLI

Kullanim:
  node src/bin/ajanctl.mjs detect [--host <ad>]     (bu PC'yi profil hostname'leriyle otomatik eslestirir)
  node src/bin/ajanctl.mjs render --profile <ad> [--set yol=deger ...] [--out <klasor>]
  node src/bin/ajanctl.mjs render --all [--out <klasor>]
  node src/bin/ajanctl.mjs doctor [--fix] [--root <kok>] [--profile <ad>] [--out <rendered-ust-klasor>] [--tools-lock <dosya>]
  node src/bin/ajanctl.mjs status [--url http://127.0.0.1:28900] [--token-file <dosya>]
  node src/bin/ajanctl.mjs fleet [--profile <ad>|--settings <settings.json>]
  node src/bin/ajanctl.mjs ask "soru" [--system "..."] [--max-tokens N] [--json] [--effort max] [--model meta/muse-ember-1.1]
  node src/bin/ajanctl.mjs backup [--settings <settings.json>] [--root <kok>] [--out <klasor>]
  node src/bin/ajanctl.mjs jobs [--limit N] [--status <durum>] [--backend json|sqlite] [--state-file <state.json|state.db>|--root <kok>]
  node src/bin/ajanctl.mjs logs [--tail N] [--level <info|warn|error>] [--log-file <agentd.jsonl>|--root <kok>]
  node src/bin/ajanctl.mjs guardian [--tail N] [--file <guardian.jsonl>|--root <kok>]
  node src/bin/ajanctl.mjs audit [--tail N] [--verify] [--audit-file <audit.jsonl>|--root <kok>]
  node src/bin/ajanctl.mjs bundle [--out <klasor>]   (sifir-sir tasinabilir aktarim paketi + SHA256SUMS)
  node src/bin/ajanctl.mjs revoke [--agent-token] [--secrets-dir <klasor>|--root <kok>]   (yalniz agent token)
  node src/bin/ajanctl.mjs restore [--snapshot latest] [--target <klasor>]   (komutu yazdirir, kosmaz)
  node src/bin/ajanctl.mjs acceptance [--url http://127.0.0.1:28900] [--skip-job] [--token-file <dosya>] [--timeout-ms N] [--job-timeout-ms N]
  node src/bin/ajanctl.mjs mcp-serve [--url http://127.0.0.1:28900]   (MCP stdio sunucusu)
  node src/bin/ajanctl.mjs token rotate [--agent-token] [--root <klasor|kok-yolu>]
  node src/bin/ajanctl.mjs state migrate [--state-file <state.json>|--state <klasor>|--root <kok>]
  node src/bin/ajanctl.mjs version

Ornek:
  node src/bin/ajanctl.mjs render --profile personal --set machine.label=EV --set whatsapp.mode=draft
  node src/bin/ajanctl.mjs audit --verify
  node src/bin/ajanctl.mjs ask "Bu raporu 3 maddede ozetle"   (yedek zeka: OpenRouter / OPENROUTER_API_KEY)
`);
}

async function main() {
  const { _, flags, sets } = parse(process.argv.slice(2));
  const cmd = _[0] || 'help';
  if (cmd === 'version' || flags.version) { console.log('ajanctl ' + KIT_VERSION); return; }
  if (cmd === 'detect') {
    const res = await detectProfileForHost({
      kitRoot: KIT_ROOT,
      hostname: typeof flags.host === 'string' && flags.host ? flags.host : undefined
    });
    console.log(JSON.stringify(res, null, 2));
    return;
  }
  if (cmd === 'render') return cmdRender(flags, sets);
  if (cmd === 'doctor') return cmdDoctor(flags);
  if (cmd === 'status') return cmdStatus(flags);
  if (cmd === 'fleet') return cmdFleet(flags);
  if (cmd === 'ask') return cmdAsk(flags, _.slice(1));
  if (cmd === 'backup') return cmdBackup(flags);
  if (cmd === 'jobs') return cmdJobs(flags);
  if (cmd === 'logs') return cmdLogs(flags);
  if (cmd === 'guardian') return cmdGuardian(flags);
  if (cmd === 'audit') return cmdAudit(flags);
  if (cmd === 'bundle') return cmdBundle(flags);
  if (cmd === 'revoke') return cmdRevoke(flags);
  if (cmd === 'restore') return cmdRestore(flags);
  if (cmd === 'acceptance') return cmdAcceptance(flags);
  if (cmd === 'mcp-serve') return cmdMcpServe(flags);
  if (cmd === 'token') {
    if ((_[1] || '') === 'rotate') return cmdTokenRotate(flags);
    console.log('Kullanim: ajanctl token rotate [--agent-token] [--root <klasor|kok-yolu>]');
    return;
  }
  if (cmd === 'state') {
    if ((_[1] || '') === 'migrate') return cmdStateMigrate(flags);
    console.log('Kullanim: ajanctl state migrate [--state-file <state.json>|--state <klasor>|--root <kok>]');
    return;
  }
  usage();
}

main().catch((err) => {
  console.error('[ajanctl] HATA: ' + (err && err.message ? err.message : err));
  process.exit(1);
});
