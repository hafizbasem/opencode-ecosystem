#!/usr/bin/env node
// B6 kabul paketi: kurulu agentd'ye karsi siraya bagli duman/kabul kontrolleri
// (/health -> /v1/status -> /openapi.json -> /metrics -> /v1/audit zinciri ->
// tek hizli job -> admin/kill smoke). Her adim PASS/FAIL/SKIP; ozet tek JSON
// olarak stdout'a yazilir, FAIL varsa cikis kodu 1'dir (agentd yoksa da oyle).
// Token cozumu ajanctl status deseniyle ayni: env > --*-token-file > secrets/
// altindaki varsayilan dosyalar; read token yoksa admin token okuma adimlarinda
// yedeklenir. Token degerleri ciktiya asla yazilmaz.
import fsp from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { KIT_ROOT } from '../lib/config.mjs';
import { readSecretFile } from '../lib/secrets.mjs';

export const ACCEPTANCE_STEP_IDS = ['health', 'status', 'openapi', 'metrics', 'audit', 'job', 'kill'];
const TERMINAL_JOB_STATUSES = new Set(['completed', 'failed', 'blocked', 'cancelled']);
const VALUE_FLAGS = new Set([
  'url', 'port', 'profile', 'settings', 'root',
  'token-file', 'admin-token-file', 'read-token-file', 'admin-token', 'read-token',
  'timeout-ms', 'job-timeout-ms', 'poll-ms'
]);
const BOOL_FLAGS = new Set(['skip-job', 'json', 'help', 'h']);

function parseIntFlag(flags, name, fallback, min, max) {
  const raw = flags[name];
  if (raw == null || raw === true) return fallback;
  const n = Number(raw);
  if (!Number.isFinite(n) || !Number.isInteger(n) || n < min || n > max) {
    throw new Error(`--${name} ${min}..${max} arasi tamsayi olmali`);
  }
  return n;
}

// acceptance arguman cozumleyici (ajanctl'in genel parser'iyla uyumlu anahtarlar).
export function parseAcceptanceArgs(argv = []) {
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const a = String(argv[i]);
    if (a === '-h') { flags.help = true; continue; }
    if (!a.startsWith('--')) throw new Error('konum argumani kabul edilmez: ' + a);
    const raw = a.slice(2);
    const eqIdx = raw.indexOf('=');
    const k = eqIdx >= 0 ? raw.slice(0, eqIdx) : raw;
    if (BOOL_FLAGS.has(k)) {
      // --skip-job=true/false bicimi de desteklenir.
      if (eqIdx >= 0) {
        const v = raw.slice(eqIdx + 1).trim().toLowerCase();
        flags[k] = !(v === 'false' || v === '0' || v === 'no' || v === '');
      } else {
        flags[k] = true;
      }
      continue;
    }
    if (!VALUE_FLAGS.has(k)) throw new Error('bilinmeyen secenek: --' + k);
    if (eqIdx >= 0) {
      const v = raw.slice(eqIdx + 1);
      if (!v) throw new Error('--' + k + ' icin deger gerekli');
      flags[k] = v;
      continue;
    }
    const next = argv[i + 1];
    if (next === undefined || String(next).startsWith('--')) throw new Error('--' + k + ' icin deger gerekli');
    flags[k] = String(next);
    i++;
  }
  return flags;
}

async function readTrimmed(readFn, file) {
  try {
    return await readSecretFile(file, { readFileFn: readFn });
  } catch { return ''; }
}

// Base URL + token cozumunu ajanctl status deseninden alir (bkz. cmdStatus).
export async function resolveAcceptanceConfig({ flags = {}, env = process.env, readFileFn = null } = {}) {
  const readFn = readFileFn || ((p, o) => fsp.readFile(p, o));
  const profile = (typeof flags.profile === 'string' && flags.profile) || env.AJAN_PROFILE || 'work';

  // Port/settings: --settings > rendered/<profil> > rendered/personal > kurulu settings.
  const localBase = env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local');
  const candidates = [];
  if (typeof flags.settings === 'string' && flags.settings) candidates.push(flags.settings);
  candidates.push(path.join(KIT_ROOT, 'rendered', profile, 'runtime', 'settings.json'));
  candidates.push(path.join(KIT_ROOT, 'rendered', 'personal', 'runtime', 'settings.json'));
  candidates.push(path.join(localBase, 'AjanInfra', 'settings.json'));
  let settings = null;
  for (const c of candidates) {
    try {
      settings = JSON.parse((await readFn(c, 'utf8')).replace(/^\uFEFF/, ''));
      break;
    } catch { /* devam */ }
  }

  const portRaw = flags.port != null && flags.port !== true ? Number(flags.port)
    : (settings && settings.controlPlane && settings.controlPlane.port) || 28900;
  if (!Number.isInteger(portRaw) || portRaw < 1 || portRaw > 65535) throw new Error('--port 1..65535 arasi olmali');
  const rawUrl = (typeof flags.url === 'string' && flags.url.trim())
    || env.AJAN_AGENTD_URL || `http://127.0.0.1:${portRaw}`;
  let parsedUrl;
  try { parsedUrl = new URL(rawUrl); } catch { throw new Error('gecersiz --url: ' + rawUrl); }
  if (parsedUrl.protocol !== 'http:' && parsedUrl.protocol !== 'https:') throw new Error('gecersiz --url protokolü: ' + rawUrl);
  const baseUrl = rawUrl.replace(/\/+$/, '');

  // Kuru kok: --root mutlak yol > AJAN_ROOT > %LOCALAPPDATA%\<root adi>.
  let rootDir;
  if (typeof flags.root === 'string' && flags.root && path.isAbsolute(flags.root)) rootDir = path.resolve(flags.root);
  else if (env.AJAN_ROOT) rootDir = path.resolve(String(env.AJAN_ROOT));
  else {
    const rootName = (typeof flags.root === 'string' && flags.root)
      || (settings && settings.agentRootName) || 'AjanInfra';
    rootDir = path.join(localBase, rootName);
  }

  const fromFile = async (flagName) => {
    const f = flags[flagName];
    return (typeof f === 'string' && f) ? readTrimmed(readFn, path.resolve(f)) : '';
  };
  const genericFileToken = await fromFile('token-file');

  const adminToken = String(
    env.AJAN_ADMIN_TOKEN || env.AJAN_TOKEN
    || (typeof flags['admin-token'] === 'string' ? flags['admin-token'] : '')
    || await fromFile('admin-token-file')
    || genericFileToken
    || await readTrimmed(readFn, path.join(rootDir, 'secrets', 'control-token.txt'))
    || ''
  ).trim();
  const readToken = String(
    env.AJAN_READ_TOKEN || env.AJAN_AGENT_TOKEN
    || (typeof flags['read-token'] === 'string' ? flags['read-token'] : '')
    || await fromFile('read-token-file')
    || genericFileToken
    || await readTrimmed(readFn, path.join(rootDir, 'secrets', 'agent-token.txt'))
    || adminToken
    || ''
  ).trim();

  return {
    baseUrl,
    readToken,
    adminToken,
    skipJob: Boolean(flags['skip-job'] || flags.skipJob),
    timeoutMs: parseIntFlag(flags, 'timeout-ms', 10000, 100, 120000),
    jobTimeoutMs: parseIntFlag(flags, 'job-timeout-ms', 30000, 1000, 3600000),
    pollMs: parseIntFlag(flags, 'poll-ms', 250, 10, 5000)
  };
}

function errText(err) {
  return err && err.message ? err.message : String(err);
}

// Kabul kosusu: fetchFn ile enjekte edilebilir (testler mock kullanir; canli
// agentd gerektirmez). Adimlar sirayla kosar; agentd erisilemezse kalanlar SKIP.
export async function runAcceptance({
  baseUrl = 'http://127.0.0.1:28900',
  readToken = '', adminToken = '', fetchFn = null,
  skipJob = false, timeoutMs = 10000, jobTimeoutMs = 30000, pollMs = 250,
  sleepFn = null, nowFn = null
} = {}) {
  const base = String(baseUrl || '').replace(/\/+$/, '');
  if (!base) throw new Error('baseUrl zorunlu');
  const doFetch = fetchFn || ((...args) => globalThis.fetch(...args));
  const sleep = sleepFn || ((ms) => new Promise((r) => setTimeout(r, ms)));
  const now = nowFn || (() => Date.now());
  const startedMs = now();

  const steps = [];
  const addStep = (id, name, status, detail, extra = {}) => {
    steps.push({ id, name, status, detail: String(detail || ''), ...extra });
  };
  const finish = () => {
    const counts = { pass: 0, fail: 0, skip: 0 };
    for (const s of steps) {
      if (s.status === 'PASS') counts.pass++;
      else if (s.status === 'FAIL') counts.fail++;
      else counts.skip++;
    }
    const finishedMs = now();
    return {
      ok: counts.fail === 0,
      baseUrl: base,
      startedAt: new Date(startedMs).toISOString(),
      finishedAt: new Date(finishedMs).toISOString(),
      durationMs: Math.max(0, finishedMs - startedMs),
      skipJob: Boolean(skipJob),
      steps,
      counts
    };
  };

  async function request(pathname, { method = 'GET', token = '', body } = {}) {
    const headers = { accept: 'application/json' };
    if (token) headers.authorization = `Bearer ${token}`;
    const opts = { method, headers, signal: AbortSignal.timeout(timeoutMs) };
    if (body !== undefined) {
      headers['content-type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    const res = await doFetch(base + pathname, opts);
    let text = '';
    if (res && typeof res.text === 'function') text = await res.text();
    else if (res && typeof res.json === 'function') text = JSON.stringify(await res.json());
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { data = null; }
    const status = res && typeof res.status === 'number' ? res.status : 0;
    const ok = res && typeof res.ok === 'boolean' ? res.ok : (status >= 200 && status < 300);
    return { status, ok, text, data };
  }

  // 1) /health (tokensiz)
  let health;
  try {
    health = await request('/health');
  } catch (err) {
    addStep('health', '/health', 'FAIL', 'agentd erisilemez: ' + errText(err));
    for (const [id, name] of [
      ['status', '/v1/status (read token)'],
      ['openapi', '/openapi.json'],
      ['metrics', '/metrics'],
      ['audit', '/v1/audit zincir dogrulama (admin token)'],
      ['job', 'hizli job'],
      ['kill', 'admin/kill smoke']
    ]) addStep(id, name, 'SKIP', 'agentd erisilemez; atlandi');
    return finish();
  }
  if (health.ok && health.data && health.data.ok === true) {
    addStep('health', '/health', 'PASS', `ok (HTTP ${health.status}, surum ${health.data.version || '?'})`, { statusCode: health.status });
  } else {
    addStep('health', '/health', 'FAIL', `beklenmeyen yanit (HTTP ${health.status})`, { statusCode: health.status });
  }

  const readTok = readToken || adminToken;

  // 2) /v1/status (read token)
  if (!readTok) {
    addStep('status', '/v1/status (read token)', 'FAIL', 'token bulunamadi (AJAN_TOKEN / AJAN_READ_TOKEN / --token-file)');
  } else {
    try {
      const r = await request('/v1/status', { token: readTok });
      if (r.ok && r.data && r.data.ok !== false) {
        const total = r.data.jobs && typeof r.data.jobs.total === 'number' ? r.data.jobs.total : '?';
        addStep('status', '/v1/status (read token)', 'PASS', `ok (HTTP ${r.status}, jobs.total=${total})`, { statusCode: r.status });
      } else {
        addStep('status', '/v1/status (read token)', 'FAIL', `beklenmeyen yanit (HTTP ${r.status})`, { statusCode: r.status });
      }
    } catch (err) {
      addStep('status', '/v1/status (read token)', 'FAIL', 'istek basarisiz: ' + errText(err));
    }
  }

  // 3) /openapi.json var mi?
  if (!readTok) {
    addStep('openapi', '/openapi.json', 'FAIL', 'token bulunamadi');
  } else {
    try {
      const r = await request('/openapi.json', { token: readTok });
      const docOk = r.ok && r.data && typeof r.data.openapi === 'string'
        && r.data.openapi.startsWith('3.1') && r.data.paths && typeof r.data.paths === 'object';
      if (docOk) {
        addStep('openapi', '/openapi.json', 'PASS', `OpenAPI ${r.data.openapi} var (paths=${Object.keys(r.data.paths).length})`, { statusCode: r.status });
      } else {
        addStep('openapi', '/openapi.json', 'FAIL', `sozlesme bulunamadi (HTTP ${r.status})`, { statusCode: r.status });
      }
    } catch (err) {
      addStep('openapi', '/openapi.json', 'FAIL', 'istek basarisiz: ' + errText(err));
    }
  }

  // 4) /metrics
  if (!readTok) {
    addStep('metrics', '/metrics', 'FAIL', 'token bulunamadi');
  } else {
    try {
      const r = await request('/metrics', { token: readTok });
      if (r.ok && typeof r.text === 'string' && r.text.includes('ajan_jobs_total')) {
        addStep('metrics', '/metrics', 'PASS', 'Prometheus formati ok (ajan_jobs_total bulundu)', { statusCode: r.status });
      } else {
        addStep('metrics', '/metrics', 'FAIL', `metrik formati beklenmedigi (HTTP ${r.status})`, { statusCode: r.status });
      }
    } catch (err) {
      addStep('metrics', '/metrics', 'FAIL', 'istek basarisiz: ' + errText(err));
    }
  }

  // 5) /v1/audit zinciri (admin token)
  if (!adminToken) {
    addStep('audit', '/v1/audit zincir dogrulama (admin token)', 'FAIL', 'admin token bulunamadi');
  } else {
    try {
      const r = await request('/v1/audit?tail=50', { token: adminToken });
      const chain = r.data && typeof r.data === 'object' ? r.data.chain : null;
      const chainOk = chain && typeof chain === 'object'
        ? (chain.ok !== undefined ? chain.ok === true : chain.valid === true)
        : (r.data && (r.data.verified === true || r.data.valid === true));
      if (r.ok && chainOk) {
        const count = (chain && typeof chain.count === 'number') ? chain.count
          : (r.data && typeof r.data.total === 'number' ? r.data.total : '?');
        addStep('audit', '/v1/audit zincir dogrulama (admin token)', 'PASS', `zincir gecerli (kayit=${count})`, { statusCode: r.status });
      } else {
        const reason = chain && chain.brokenAt ? (chain.brokenAt.reason || 'broken') : ('HTTP ' + r.status);
        addStep('audit', '/v1/audit zincir dogrulama (admin token)', 'FAIL', `zincir dogrulanamadi (${reason})`, { statusCode: r.status });
      }
    } catch (err) {
      addStep('audit', '/v1/audit zincir dogrulama (admin token)', 'FAIL', 'istek basarisiz: ' + errText(err));
    }
  }

  // 6) Tek hizli job (opsiyonel --skip-job)
  if (skipJob) {
    addStep('job', 'hizli job', 'SKIP', '--skip-job ile atlandi');
  } else if (!adminToken) {
    addStep('job', 'hizli job', 'FAIL', 'admin token bulunamadi');
  } else {
    try {
      const created = await request('/v1/jobs', {
        method: 'POST', token: adminToken,
        body: { prompt: 'acceptance smoke: ping', kind: 'text', source: 'acceptance', timeoutMs: jobTimeoutMs }
      });
      const jobId = created.data && created.data.job ? created.data.job.id : null;
      if (!created.ok || !jobId) {
        addStep('job', 'hizli job', 'FAIL', `job olusturulamadi (HTTP ${created.status})`, { statusCode: created.status });
      } else {
        const deadline = now() + jobTimeoutMs;
        let lastJob = created.data.job;
        let outcome = null;
        for (;;) {
          if (TERMINAL_JOB_STATUSES.has(lastJob.status || '')) { outcome = lastJob; break; }
          if (now() >= deadline) break;
          await sleep(Math.min(pollMs, Math.max(1, deadline - now())));
          const polled = await request('/v1/jobs/' + encodeURIComponent(jobId), { token: adminToken });
          if (!polled.ok || !polled.data || !polled.data.job) {
            outcome = { status: '__http_error__', httpStatus: polled.status };
            break;
          }
          lastJob = polled.data.job;
          if (TERMINAL_JOB_STATUSES.has(lastJob.status || '')) { outcome = lastJob; break; }
          if (now() >= deadline) break;
        }
        if (!outcome) {
          addStep('job', 'hizli job', 'FAIL', `zaman asimi (${jobTimeoutMs}ms, son durum: ${lastJob.status || '?'})`, { jobId });
        } else if (outcome.status === 'completed') {
          const dur = typeof outcome.durationMs === 'number' ? `, sure=${outcome.durationMs}ms` : '';
          addStep('job', 'hizli job', 'PASS', `job ${jobId} completed${dur}`, { jobId, statusCode: created.status });
        } else if (outcome.status === '__http_error__') {
          addStep('job', 'hizli job', 'FAIL', `job durumu alinamadi (HTTP ${outcome.httpStatus})`, { jobId });
        } else {
          addStep('job', 'hizli job', 'FAIL', `job ${outcome.status} oldu${outcome.errorCode ? ' (' + outcome.errorCode + ')' : ''}`, { jobId });
        }
      }
    } catch (err) {
      addStep('job', 'hizli job', 'FAIL', 'istek basarisiz: ' + errText(err));
    }
  }

  // 7) admin/kill smoke: iki kez cagrilir, ikinci cagri bos kuyrukta 0 donmeli (idempotent).
  if (!adminToken) {
    addStep('kill', 'admin/kill smoke', 'FAIL', 'admin token bulunamadi');
  } else {
    try {
      const first = await request('/v1/admin/kill', { method: 'POST', token: adminToken, body: {} });
      const second = first.ok
        ? await request('/v1/admin/kill', { method: 'POST', token: adminToken, body: {} })
        : null;
      const countsOf = (r) => (r && r.data)
        ? { cancelled: Number(r.data.cancelled) || 0, stopRequested: Number(r.data.stopRequested) || 0 }
        : null;
      const c1 = countsOf(first);
      const c2 = countsOf(second);
      if (first.ok && second && second.ok && c1 && c2 && c2.cancelled === 0 && c2.stopRequested === 0) {
        addStep('kill', 'admin/kill smoke', 'PASS',
          `idempotent ok (1.cagri cancelled=${c1.cancelled} stopRequested=${c1.stopRequested}; 2.cagri 0/0)`,
          { statusCode: second.status });
      } else {
        addStep('kill', 'admin/kill smoke', 'FAIL',
          `smoke basarisiz (HTTP ${first.status}/${second ? second.status : '-'})`,
          { statusCode: first.status });
      }
    } catch (err) {
      addStep('kill', 'admin/kill smoke', 'FAIL', 'istek basarisiz: ' + errText(err));
    }
  }

  return finish();
}

const USAGE = `Kullanim:
  node src/bin/acceptance.mjs [--url http://127.0.0.1:28900] [--port N] [--profile work]
    [--settings <settings.json>] [--token-file <dosya>] [--admin-token-file <dosya>]
    [--read-token-file <dosya>] [--skip-job] [--timeout-ms N] [--job-timeout-ms N] [--poll-ms N]
  node src/bin/ajanctl.mjs acceptance [ayni secenekler]

Sirayla: /health -> /v1/status (read) -> /openapi.json -> /metrics ->
/v1/audit zinciri (admin) -> hizli job ( --skip-job ile atlanir) -> admin/kill smoke.
Cikti JSON ozettir; FAIL varsa cikis kodu 1, agentd yoksa da 1'dir.`;

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  try {
    const flags = parseAcceptanceArgs(process.argv.slice(2));
    if (flags.help) {
      console.log(USAGE);
    } else {
      const config = await resolveAcceptanceConfig({ flags, env: process.env });
      const summary = await runAcceptance(config);
      console.log(JSON.stringify(summary, null, 2));
      process.exitCode = summary.ok ? 0 : 1;
    }
  } catch (err) {
    console.error('[acceptance] HATA: ' + errText(err));
    process.exitCode = 1;
  }
}
