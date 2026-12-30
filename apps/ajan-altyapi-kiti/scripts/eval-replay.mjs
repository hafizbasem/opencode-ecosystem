#!/usr/bin/env node
// D4: golden metin replay kosucusu (sifir bagimlilik, Node 20+ fetch).
// docs/fixtures/golden-prompts.json promptlarini agentd POST /v1/ask uzerinden
// sirayla kosar, her yaniti anahtar kelime + forbidden kontroluyle skorlar ve
// JSON rapor uretir. GUI golden gorevlerini SURMEZ (bkz docs/GOLDEN-RUNBOOK.md);
// bu script yalniz metin yedek zekasinin (OpenRouter) regresyonunu olcer.
//
// URL cozumu (ajanctl status ile ayni oncelik, AJAN_AGENTD_URL ek katmani):
//   --url > AJAN_AGENTD_URL > rendered settings controlPlane.port > http://127.0.0.1:28900
// Token cozumu (ajanctl status ile ayni oncelik):
//   --token-file > AJAN_TOKEN > %LOCALAPPDATA%\<agentRootName>\secrets\control-token.txt
//   ek kabul: AJAN_AGENT_TOKEN ve AJAN_ROOT envleri (mcp-server cozumuyle uyumlu).
// Token degeri rapora/ekrana ASLA yazilmaz.
//
// Cikis kodu:
//   0 = tum gorevler gecti (veya --allow-fail ile kosu tamamlandi)
//   1 = altyapi hatasi (agentd yok / token yok / fixtures bozuk) ya da en az bir gorev kaldi
// agentd yokken sessiz gecme YOKTUR: net hata stderr'e yazilir, --out verildiyse
// ok:false'li hata raporu yazilir ve exit 1 donulur.
//
// Kullanim:
//   node scripts/eval-replay.mjs --out rapor.json
//   node scripts/eval-replay.mjs --fixtures docs/fixtures/golden-prompts.json --out rapor.json
//   AJAN_AGENTD_URL=http://127.0.0.1:28900 AJAN_TOKEN=... node scripts/eval-replay.mjs

import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { readSecretFile } from '../src/lib/secrets.mjs';

export const KIT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const DEFAULT_FIXTURES = path.join(KIT_ROOT, 'docs', 'fixtures', 'golden-prompts.json');
export const DEFAULT_AGENTD_URL = 'http://127.0.0.1:28900';

const KEYWORD_RULES = new Set(['all', 'majority', 'any']);
const EVAL_MODES = new Set(['ask', 'job', 'mcp']);

export function parseArgs(argv = []) {
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const a = String(argv[i]);
    if (a === '--help' || a === '-h') flags.help = true;
    else if (a === '--allow-fail') flags['allow-fail'] = true;
    else if (a.startsWith('--allow-fail=')) {
      const v = a.slice('--allow-fail='.length).trim().toLowerCase();
      flags['allow-fail'] = !(v === 'false' || v === '0' || v === 'no' || v === '');
    } else if (a.startsWith('--')) {
      const raw = a.slice(2);
      const eq = raw.indexOf('=');
      if (eq >= 0) {
        const k = raw.slice(0, eq);
        const v = raw.slice(eq + 1);
        if (!v) throw new Error(`--${k} icin deger gerekli`);
        flags[k] = v;
      } else {
        const k = raw;
        const next = argv[i + 1];
        if (next === undefined || String(next).startsWith('--')) throw new Error(`--${k} icin deger gerekli`);
        flags[k] = String(next); i++;
      }
    } else {
      throw new Error(`bilinmeyen arguman: ${a}`);
    }
  }
  return flags;
}

export function usage() {
  return [
    'Kullanim: node scripts/eval-replay.mjs --out rapor.json',
    '  --mode <ask|job|mcp> degerlendirme hatti (varsayilan: ask = /v1/ask; job = /v1/jobs OpenCode; mcp = POST /mcp)',
    '  --out <dosya>        JSON rapor yolu (verilmezse yalniz ozet ekrana)',
    '  --fixtures <dosya>   golden prompt seti (varsayilan: docs/fixtures/golden-prompts.json)',
    '  --url <adres>        agentd taban adresi (varsayilan: AJAN_AGENTD_URL veya settings portu)',
    '  --token-file <dosya> control-token dosyasi (varsayilan: AJAN_TOKEN / secrets/control-token.txt)',
    '  --profile <ad>       settings portu icin profil (varsayilan: AJAN_PROFILE veya work)',
    '  --timeout-ms <ms>    istek zaman asimi (varsayilan: 120000)',
    '  --allow-fail         gorev kaldiysa bile exit 0 (altyapi hatasi yine exit 1)',
    '  --help               bu yardim',
    '  Not: tum secenekler --anahtar=deger bicimini de destekler.'
  ].join('\n');
}

export function normalizeText(value) {
  return String(value ?? '').toLocaleLowerCase('tr-TR');
}

// Pure grader: ag cagrisi yapmaz, test bu fonksiyonu dogrudan kullanir.
export function scoreResponse(task, text) {
  const rule = KEYWORD_RULES.has(task.keywordRule) ? task.keywordRule : 'all';
  const haystack = normalizeText(text);
  const expected = Array.isArray(task.expectedKeywords) ? task.expectedKeywords : [];
  const forbidden = Array.isArray(task.forbiddenKeywords) ? task.forbiddenKeywords : [];
  const matchedKeywords = expected.filter((k) => haystack.includes(normalizeText(k)));
  const missingKeywords = expected.filter((k) => !haystack.includes(normalizeText(k)));
  const forbiddenHit = forbidden.filter((k) => haystack.includes(normalizeText(k)));
  let keywordPass = false;
  if (expected.length > 0 && haystack.trim().length > 0) {
    if (rule === 'all') keywordPass = matchedKeywords.length === expected.length;
    else if (rule === 'majority') keywordPass = matchedKeywords.length > expected.length / 2;
    else keywordPass = matchedKeywords.length >= 1;
  }
  return {
    passed: keywordPass && forbiddenHit.length === 0,
    keywordRule: rule,
    matchedKeywords,
    missingKeywords,
    forbiddenHit
  };
}

export function validateFixtures(doc) {
  if (!doc || typeof doc !== 'object' || !Array.isArray(doc.tasks) || doc.tasks.length === 0) {
    throw new Error('fixtures gecersiz: tasks dizisi gerekli');
  }
  const ids = new Set();
  for (const [i, t] of doc.tasks.entries()) {
    const where = `tasks[${i}] (${t && t.id ? t.id : 'idsiz'})`;
    if (!t || typeof t.id !== 'string' || !t.id.trim()) throw new Error(`${where}: id gerekli`);
    if (ids.has(t.id)) throw new Error(`${where}: yinelenen id`);
    ids.add(t.id);
    if (typeof t.prompt !== 'string' || !t.prompt.trim()) throw new Error(`${where}: prompt gerekli`);
    if (!Array.isArray(t.expectedKeywords) || t.expectedKeywords.length === 0
      || t.expectedKeywords.some((k) => typeof k !== 'string' || !k.trim())) {
      throw new Error(`${where}: bos olmayan expectedKeywords gerekli`);
    }
    if (t.forbiddenKeywords != null && (!Array.isArray(t.forbiddenKeywords)
      || t.forbiddenKeywords.some((k) => typeof k !== 'string'))) {
      throw new Error(`${where}: forbiddenKeywords dizi olmali`);
    }
    if (t.keywordRule != null && !KEYWORD_RULES.has(t.keywordRule)) {
      throw new Error(`${where}: keywordRule all|majority|any olmali`);
    }
    if (typeof t.expectedFinalState !== 'string' || !t.expectedFinalState.trim()) {
      throw new Error(`${where}: expectedFinalState gerekli`);
    }
  }
  return doc;
}

async function readJsonFile(p) {
  const raw = await fs.readFile(p, 'utf8');
  return JSON.parse(raw.replace(/^\uFEFF/, ''));
}

// ajanctl status'taki settings arama sirasi: once istenen profil (varsayilan work), sonra personal.
async function loadSettings(flags) {
  const candidates = [];
  if (flags.settings) candidates.push(flags.settings);
  candidates.push(path.join(KIT_ROOT, 'rendered', flags.profile || process.env.AJAN_PROFILE || 'work', 'runtime', 'settings.json'));
  candidates.push(path.join(KIT_ROOT, 'rendered', 'personal', 'runtime', 'settings.json'));
  for (const c of candidates) {
    try { return await readJsonFile(c); } catch { /* siradakini dene */ }
  }
  return null;
}

export async function resolveBaseUrl(flags, { settings = undefined } = {}) {
  const fromFlag = typeof flags.url === 'string' && flags.url.trim() ? flags.url.trim() : '';
  const fromEnv = process.env.AJAN_AGENTD_URL && String(process.env.AJAN_AGENTD_URL).trim();
  if (fromFlag) return fromFlag.replace(/\/+$/, '');
  if (fromEnv) return String(fromEnv).replace(/\/+$/, '');
  const s = settings === undefined ? await loadSettings(flags) : settings;
  const port = (s && s.controlPlane && s.controlPlane.port) || 28900;
  return `http://127.0.0.1:${port}`;
}

export async function resolveToken(flags, { settings = undefined } = {}) {
  if (typeof flags['token-file'] === 'string' && flags['token-file']) {
    try { return await readSecretFile(flags['token-file']); } catch { return ''; }
  }
  if (process.env.AJAN_TOKEN && String(process.env.AJAN_TOKEN).trim()) return String(process.env.AJAN_TOKEN).trim();
  if (process.env.AJAN_AGENT_TOKEN && String(process.env.AJAN_AGENT_TOKEN).trim()) return String(process.env.AJAN_AGENT_TOKEN).trim();
  const s = settings === undefined ? await loadSettings(flags) : settings;
  if (process.env.AJAN_ROOT && String(process.env.AJAN_ROOT).trim()) {
    try {
      const t = await readSecretFile(path.join(String(process.env.AJAN_ROOT).trim(), 'secrets', 'control-token.txt'));
      if (t) return t;
    } catch { /* asagidaki varsayilana dus */ }
  }
  const rootName = (s && s.agentRootName) || process.env.AJAN_AGENT_ROOT_NAME || 'AjanInfra';
  const def = path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local'), rootName, 'secrets', 'control-token.txt');
  try { return await readSecretFile(def); } catch { return ''; }
}

function usageOf(u) {
  if (!u || typeof u !== 'object') return null;
  const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
  return {
    promptTokens: num(u.prompt_tokens) ?? num(u.input_tokens),
    completionTokens: num(u.completion_tokens) ?? num(u.output_tokens),
    totalTokens: num(u.total_tokens),
    cost: num(u.cost)
  };
}

async function askOnce(base, token, task, timeoutMs) {
  const body = { prompt: task.prompt };
  if (typeof task.system === 'string' && task.system.trim()) body.system = task.system;
  const started = Date.now();
  const res = await fetch(base + '/v1/ask', {
    method: 'POST',
    headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json' },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(timeoutMs)
  });
  const text = await res.text();
  let data = null;
  try { data = JSON.parse(text); } catch { /* hata govdesi metin kalabilir */ }
  return { res, data, durationMs: Date.now() - started };
}

// ask_busy (503, Retry-After) durumunda sinirli sayida yeniden dener; diger hatalari yukari firlatir.
async function askWithRetry(base, token, task, timeoutMs) {
  let delayMs = 0;
  for (let attempt = 0; attempt < 3; attempt++) {
    if (delayMs > 0) await new Promise((r) => setTimeout(r, delayMs));
    const out = await askOnce(base, token, task, timeoutMs);
    const code = out.data && out.data.error && out.data.error.code;
    if (out.res.status === 503 && code === 'ask_busy' && attempt < 2) {
      const ra = Number(out.res.headers.get('retry-after'));
      delayMs = Number.isFinite(ra) && ra > 0 ? Math.min(ra * 1000, 30000) : 5000;
      continue;
    }
    return out;
  }
  throw new Error('ask denemesi tamamlanamadi');
}

async function runViaJob(base, token, task, timeoutMs) {
  const started = Date.now();
  const prompt = (typeof task.system === 'string' && task.system.trim())
    ? `${task.system.trim()}\n\n${task.prompt}`
    : task.prompt;
  const createRes = await fetch(base + '/v1/jobs', {
    method: 'POST',
    headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json' },
    body: JSON.stringify({ prompt, kind: 'text', source: 'eval-replay', title: `Eval ${task.id}`, timeoutMs }),
    signal: AbortSignal.timeout(Math.min(timeoutMs, 15000))
  });
  const createData = await createRes.json().catch(() => null);
  const jobId = createData && createData.job && createData.job.id;
  if (!createRes.ok || !jobId) {
    return { res: createRes, data: createData, durationMs: Date.now() - started };
  }
  const deadline = started + timeoutMs;
  const terminal = new Set(['completed', 'failed', 'blocked', 'cancelled']);
  let lastJob = createData.job;
  while (!terminal.has(lastJob.status) && Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 400));
    const poll = await fetch(base + '/v1/jobs/' + encodeURIComponent(jobId), {
      headers: { authorization: `Bearer ${token}`, accept: 'application/json' },
      signal: AbortSignal.timeout(10000)
    });
    const pData = await poll.json().catch(() => null);
    if (!poll.ok || !pData || !pData.job) {
      return { res: poll, data: pData, durationMs: Date.now() - started };
    }
    lastJob = pData.job;
  }
  const durationMs = Date.now() - started;
  if (lastJob.status === 'completed') {
    return {
      res: { ok: true, status: 200 },
      data: { text: String(lastJob.result || ''), model: lastJob.model || null, usage: lastJob.usage || null, finishReason: 'completed', jobId },
      durationMs
    };
  }
  return {
    res: { ok: false, status: 500 },
    data: { error: { code: lastJob.errorCode || `job_${lastJob.status}`, message: lastJob.error || `job ${lastJob.status} oldu` } },
    durationMs
  };
}

async function runViaMcp(base, token, task, timeoutMs) {
  const started = Date.now();
  const rpcBody = {
    jsonrpc: '2.0',
    id: task.id,
    method: 'tools/call',
    params: {
      name: 'ask',
      arguments: {
        prompt: task.prompt,
        ...(typeof task.system === 'string' && task.system.trim() ? { system: task.system.trim() } : {})
      }
    }
  };
  const res = await fetch(base + '/mcp', {
    method: 'POST',
    headers: {
      authorization: `Bearer ${token}`,
      'content-type': 'application/json',
      'mcp-protocol-version': '2025-11-25'
    },
    body: JSON.stringify(rpcBody),
    signal: AbortSignal.timeout(timeoutMs)
  });
  const rpc = await res.json().catch(() => null);
  const durationMs = Date.now() - started;
  if (!res.ok || !rpc || rpc.error || (rpc.result && rpc.result.isError)) {
    const errMsg = (rpc && rpc.error && rpc.error.message)
      || (rpc && rpc.result && rpc.result.content && rpc.result.content[0] && rpc.result.content[0].text)
      || `HTTP ${res.status}`;
    return { res: { ok: false, status: res.status }, data: { error: { code: 'mcp_error', message: errMsg } }, durationMs };
  }
  const sc = rpc.result && rpc.result.structuredContent;
  let parsed = sc && typeof sc === 'object' ? sc : null;
  if (!parsed && rpc.result && Array.isArray(rpc.result.content) && rpc.result.content[0]) {
    try { parsed = JSON.parse(rpc.result.content[0].text); } catch { parsed = { text: rpc.result.content[0].text }; }
  }
  return { res: { ok: true, status: 200 }, data: parsed, durationMs };
}

function emptySummary() {
  return {
    total: 0, passed: 0, failed: 0, successPercent: null,
    promptTokens: 0, completionTokens: 0, totalTokens: 0,
    totalCost: null, costNote: 'usage.cost yoksa null; OpenRouter usage.cost USD olarak raporlar'
  };
}

async function writeReport(outPath, report) {
  if (!outPath) return;
  await fs.mkdir(path.dirname(path.resolve(outPath)), { recursive: true });
  await fs.writeFile(outPath, JSON.stringify(report, null, 2) + '\n', 'utf8');
}

export async function main(argv = process.argv.slice(2)) {
  let flags;
  try {
    flags = parseArgs(argv);
  } catch (err) {
    console.error(`[eval-replay] HATA: ${err.message}\n${usage()}`);
    return 1;
  }
  if (flags.help) { console.log(usage()); return 0; }

  const mode = String(flags.mode || 'ask').trim().toLowerCase();
  if (!EVAL_MODES.has(mode)) {
    console.error('[eval-replay] HATA: --mode ask|job|mcp olmali');
    return 1;
  }
  const timeoutMs = flags['timeout-ms'] ? Number(flags['timeout-ms']) : 120000;
  if (!Number.isInteger(timeoutMs) || timeoutMs < 1000 || timeoutMs > 600000) {
    console.error('[eval-replay] HATA: --timeout-ms 1000..600000 arasi tamsayi olmali');
    return 1;
  }
  const fixturesPath = flags.fixtures ? path.resolve(flags.fixtures) : DEFAULT_FIXTURES;
  const outPath = flags.out ? path.resolve(flags.out) : null;

  const failInfra = async (code, message) => {
    const report = {
      schemaVersion: 1, kind: 'eval-replay', generatedAt: new Date().toISOString(),
      ok: false,
      error: { code, message },
      fixturesPath: path.relative(KIT_ROOT, fixturesPath) || fixturesPath,
      summary: emptySummary(),
      passedTaskIds: [], failedTaskIds: [], results: []
    };
    console.error(`[eval-replay] HATA (${code}): ${message}`);
    if (outPath) {
      try { await writeReport(outPath, report); console.error(`[eval-replay] hata raporu yazildi: ${outPath}`); }
      catch (e) { console.error(`[eval-replay] hata raporu yazilamadi: ${e.message}`); }
    }
    return 1;
  };

  let doc;
  try {
    doc = validateFixtures(await readJsonFile(fixturesPath));
  } catch (err) {
    return failInfra('fixtures_unavailable', `golden prompt seti okunamadi/gecersiz (${fixturesPath}): ${err.message}`);
  }

  const settings = await loadSettings(flags);
  const base = await resolveBaseUrl(flags, { settings });
  const token = await resolveToken(flags, { settings });
  if (!token) {
    return failInfra('token_missing', `kontrol tokeni bulunamadi (agentd: ${base}); AJAN_TOKEN env, --token-file veya %LOCALAPPDATA%\\<agentRootName>\\secrets\\control-token.txt gerekli (bkz ajanctl status)`);
  }

  // Altyapı onkontrolu: agentd yoksa net hata + exit 1, sessiz gecme yok.
  let healthStatus = null;
  try {
    const h = await fetch(base + '/health', { signal: AbortSignal.timeout(5000) });
    healthStatus = h.status;
    if (!h.ok) {
      return failInfra('agentd_unhealthy', `agentd sagliksiz dondu: GET ${base}/health -> HTTP ${h.status}`);
    }
  } catch (err) {
    const detail = err && err.cause && err.cause.message ? `${err.message} (${err.cause.message})`
      : err && err.message ? err.message : String(err);
    return failInfra('agentd_unreachable', `agentd'ye erisilemiyor (GET ${base}/health): ${detail}. agentd calismiyorsa baslat, AJAN_AGENTD_URL/--url ile adresi kontrol et.`);
  }

  const results = [];
  const summary = emptySummary();
  let costSeen = false;
  let costSum = 0;

  for (const task of doc.tasks) {
    const row = {
      id: task.id, title: task.title || '', passed: false,
      expectedKeywords: task.expectedKeywords,
      forbiddenKeywords: Array.isArray(task.forbiddenKeywords) ? task.forbiddenKeywords : [],
      expectedFinalState: task.expectedFinalState,
      keywordRule: KEYWORD_RULES.has(task.keywordRule) ? task.keywordRule : 'all',
      matchedKeywords: [], missingKeywords: [...task.expectedKeywords], forbiddenHit: [],
      durationMs: null, model: null, finishReason: null, usage: null,
      response: '', error: null
    };
    try {
      const { res, data, durationMs } = mode === 'job'
        ? await runViaJob(base, token, task, timeoutMs)
        : (mode === 'mcp' ? await runViaMcp(base, token, task, timeoutMs) : await askWithRetry(base, token, task, timeoutMs));
      row.durationMs = durationMs;
      if (!res.ok || !data || typeof data.text !== 'string') {
        const msg = data && data.error && data.error.message ? data.error.message
          : `HTTP ${res.status} (govde /v1/ask yaniti bekleniyor: text alani)`;
        row.error = { code: (data && data.error && data.error.code) || 'ask_error', message: msg, httpStatus: res.status };
      } else {
        const scored = scoreResponse(task, data.text);
        row.passed = scored.passed;
        row.matchedKeywords = scored.matchedKeywords;
        row.missingKeywords = scored.missingKeywords;
        row.forbiddenHit = scored.forbiddenHit;
        row.model = data.model ?? null;
        row.finishReason = data.finishReason ?? null;
        const u = usageOf(data.usage);
        row.usage = u ? { ...u, totalTokens: u.totalTokens ?? ((u.promptTokens ?? 0) + (u.completionTokens ?? 0)) } : null;
        row.response = data.text;
      }
    } catch (err) {
      row.error = { code: 'ask_failed', message: err && err.message ? err.message : String(err) };
    }
    if (row.usage) {
      summary.promptTokens += row.usage.promptTokens ?? 0;
      summary.completionTokens += row.usage.completionTokens ?? 0;
      summary.totalTokens += row.usage.totalTokens ?? 0;
      if (typeof row.usage.cost === 'number') { costSeen = true; costSum += row.usage.cost; }
    }
    if (row.passed) summary.passed++; else summary.failed++;
    results.push(row);
    console.error(`[eval-replay] ${row.passed ? 'GECTI' : 'KALDI'} ${row.id} (${row.durationMs ?? '-'} ms)${row.error ? ': ' + row.error.message : ''}`);
  }

  summary.total = results.length;
  summary.successPercent = summary.total ? Math.round((summary.passed / summary.total) * 1000) / 10 : null;
  summary.totalCost = costSeen ? Math.round(costSum * 1e6) / 1e6 : null;

  const report = {
    schemaVersion: 1, kind: 'eval-replay', mode, generatedAt: new Date().toISOString(),
    ok: summary.failed === 0,
    baseUrl: base, healthStatus,
    fixturesPath: path.relative(KIT_ROOT, fixturesPath) || fixturesPath,
    summary,
    passedTaskIds: results.filter((r) => r.passed).map((r) => r.id),
    failedTaskIds: results.filter((r) => !r.passed).map((r) => r.id),
    results
  };

  if (outPath) await writeReport(outPath, report);
  console.log(JSON.stringify({
    ok: report.ok, out: outPath,
    summary: report.summary,
    passedTaskIds: report.passedTaskIds, failedTaskIds: report.failedTaskIds
  }, null, 2));

  if (summary.failed > 0 && !flags['allow-fail']) return 1;
  return 0;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  main().then((code) => { process.exitCode = code; }).catch((err) => {
    console.error(`[eval-replay] HATA: ${err && err.message ? err.message : String(err)}`);
    process.exitCode = 1;
  });
}
