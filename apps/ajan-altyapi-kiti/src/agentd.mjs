#!/usr/bin/env node
// Ajan Altyapi Kontrol Duzlemi (ajan-agentd) - sifir harici bagimlilik, Node 20+.
// Gorevleri: yerel HTTP API, is kuyrugu (opencode run), artifact deposu, bilgi indeksi,
// zamanlanmis gunluk gorevler, webhook bildirimleri, saglik probu, hash-chain audit ve JSONL log.
import fsp from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { Logger } from './lib/logger.mjs';
import { TtlCache } from './lib/cache.mjs';
import { TokenBucketLimiter } from './lib/rate-limit.mjs';
import { StateStore } from './lib/state.mjs';
import { ArtifactStore } from './lib/artifacts.mjs';
import { KnowledgeIndex } from './lib/knowledge.mjs';
import { WebhookDispatcher } from './lib/webhooks.mjs';
import { JobQueue } from './lib/jobs.mjs';
import { DailyScheduler } from './lib/scheduler.mjs';
import { collectProbes, httpPing } from './lib/probes.mjs';
import { createServer } from './lib/server.mjs';
import { listSkills } from './lib/skills.mjs';
import { createOpenRouterClient } from './lib/openrouter.mjs';
import { DesktopLock } from './lib/desktop-lock.mjs';
import { AuditStore } from './lib/audit.mjs';
import { KIT_VERSION } from './lib/version.mjs';
import { readSecretFile } from './lib/secrets.mjs';
import { redactString } from './lib/redact.mjs';
import { buildOpenCodeRunArgs, buildOpenCodeRunEnv, isAttachFallbackError, parseOpenCodeOutput } from './lib/opencode-runner.mjs';

const VERSION = KIT_VERSION;

function parseArgs(argv) {
  const a = {
    root: process.env.AJAN_ROOT || path.join(os.homedir(), 'AppData', 'Local', 'AjanInfra'),
    host: process.env.AJAN_HOST || '127.0.0.1',
    port: null,
    version: false
  };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--root') a.root = argv[++i];
    else if (k === '--host') a.host = argv[++i];
    else if (k === '--port') a.port = Number(argv[++i]);
    else if (k === '--version') a.version = true;
  }
  return a;
}

async function resolveCli(root) {
  if (process.env.OPENCODE_CLI) return process.env.OPENCODE_CLI;
  const candidates = [];
  try {
    const first = (await fsp.readFile(path.join(root, 'opencode-path.txt'), 'utf8')).split(/\r?\n/)[0].trim();
    if (first) candidates.push(first);
  } catch { /* yok */ }
  candidates.push(path.join(process.env.LOCALAPPDATA || '', 'Programs', 'ai.opencode.desktop', 'opencode-cli.exe'));
  candidates.push(path.join(process.env.LOCALAPPDATA || '', 'Programs', 'opencode', 'opencode.exe'));
  for (const c of candidates) {
    if (!c) continue;
    try { await fsp.access(c); return c; } catch { /* devam */ }
  }
  return 'opencode';
}

// Guvenlik: npm .cmd shim'lerini dogrudan node + JS giris noktasi olarak cozer;
// boylece cmd.exe (shell:true) uzerinden komut enjeksiyonu tamamen ortadan kalkar.
export async function resolveNpmCmdShim(cliPath) {
  if (!cliPath || !/\.(cmd|bat)$/i.test(cliPath)) return null;
  let text = '';
  try {
    text = await fsp.readFile(cliPath, 'utf8');
  } catch {
    return null;
  }
  const dir = path.dirname(path.resolve(cliPath));
  const patterns = [
    /"%dp0%\\([^"\r\n]+\.(?:c|m)?js)"/i,
    /"%~dp0([^"\r\n]+\.(?:c|m)?js)"/i
  ];
  for (const re of patterns) {
    const m = text.match(re);
    if (!m) continue;
    const rel = m[1].replace(/^\\+/, '');
    const target = path.resolve(dir, rel);
    try {
      await fsp.access(target);
      return { exec: process.execPath, prefixArgs: [target] };
    } catch { /* bulunamadi, siradaki */ }
  }
  return null;
}

function abortError() {
  const err = new Error('opencode iptal edildi (abort: job cancel/kill)');
  err.name = 'AbortError';
  err.code = 'ABORT_ERR';
  err.errorCode = 'ABORT_ERR';
  return err;
}

// V4: Windows'ta yalniz child.kill() alt surec agacini (MCP/CLI cocuklari) birakabilir;
// taskkill /PID /T /F ile tum surec agaci best-effort sonlandirilir.
function killProcessTree(child) {
  if (!child) return;
  try {
    if (process.platform === 'win32' && child.pid) {
      execFile('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true, timeout: 4000 }, () => {});
    }
  } catch { /* yok */ }
  try { child.kill(); } catch { /* cocuk zaten kapandi */ }
}

function escapeCmdArg(arg) {
  const s = String(arg ?? '').replace(/[\r\n\u0000]/g, ' ');
  return '"' + s.replace(/"/g, '""').replace(/%/g, '%%') + '"';
}

async function runCli(cli, args, { timeout = 600000, cwd = os.homedir(), signal = null, env = process.env } = {}) {
  if (signal && signal.aborted) throw abortError();
  let execTarget = cli;
  let finalArgs = args;
  let useShell = false;

  if (/\.(cmd|bat)$/i.test(cli)) {
    const resolved = await resolveNpmCmdShim(cli);
    if (resolved) {
      execTarget = resolved.exec;
      finalArgs = [...resolved.prefixArgs, ...args];
    } else {
      // npm disi .cmd/.bat: cmd.exe'yi zorunlu kullanirken argumanlari kacisli gecir.
      useShell = true;
      finalArgs = args.map(escapeCmdArg);
    }
  }

  return new Promise((resolve, reject) => {
    if (signal && signal.aborted) return reject(abortError());
    const opts = { timeout, cwd, windowsHide: true, maxBuffer: 16 * 1024 * 1024, env };
    if (useShell) opts.shell = true;
    let child = null;
    const onAbort = () => { killProcessTree(child); };
    if (signal) signal.addEventListener('abort', onAbort, { once: true });
    child = execFile(execTarget, finalArgs, opts, (err, stdout, stderr) => {
      if (signal) {
        try { signal.removeEventListener('abort', onAbort); } catch { /* yok */ }
      }
      if (err) {
        if (signal && signal.aborted) return reject(abortError());
        if (err.killed || err.code === 'ETIMEDOUT' || /timed out/i.test(String(err.message))) {
          killProcessTree(child);
          return reject(new Error(`opencode zaman asimi (${timeout} ms)`));
        }
        const detail = redactString(String(stderr || err.message || '').trim()).slice(0, 1200);
        return reject(new Error(`opencode hata (cikis ${err.code != null ? err.code : '?'}): ${detail}`));
      }
      resolve({ stdout: String(stdout || ''), stderr: String(stderr || '') });
    });
    if (child && child.stdin) {
      try { child.stdin.end(); } catch { /* yok */ }
    }
    if (signal && signal.aborted) onAbort();
  });
}

async function resolvePanelFile(root) {
  const selfDir = path.dirname(fileURLToPath(import.meta.url));
  const candidates = [
    path.join(root, 'control-plane', 'panel.html'),
    path.join(selfDir, 'ui', 'panel.html'),
    path.join(selfDir, 'panel.html')
  ];
  for (const c of candidates) {
    try { await fsp.access(c); return c; } catch { /* siradaki */ }
  }
  return null;
}

export async function main() {
  const args = parseArgs(process.argv);
  if (args.version) { console.log('ajan-agentd ' + VERSION); return; }

  const root = path.resolve(args.root);
  const settings = JSON.parse((await fsp.readFile(path.join(root, 'settings.json'), 'utf8')).replace(/^\uFEFF/, ''));
  const cp = settings.controlPlane || {};
  const port = args.port || Number(cp.port || 28900);
  const host = args.host;

  // B8 + E1: admin token = env AJAN_CONTROL_TOKEN || secrets/control-token.txt (DPAPI seffaf cozulur);
  // read token = env AJAN_AGENT_TOKEN || secrets/agent-token.txt (yoksa yalniz admin).
  let token = (process.env.AJAN_CONTROL_TOKEN || '').trim();
  if (!token) token = await readSecretFile(path.join(root, 'secrets', 'control-token.txt'));
  if (!token || token.length < 16) throw new Error('control-token.txt gecersiz (en az 16 karakter)');

  // L2: agent (read) token suresi - AJAN_AGENT_TOKEN_TTL_HOURS (varsayilan 0 = suresiz).
  // Launcher (Start-ControlPlane.ps1) agent-token.txt'yi DPAPI ile cozup env'e verdiginde
  // AJAN_AGENT_TOKEN_FILE ile kaynak dosya yolunu da gecirir; boylece mtime+TTL DPAPI'de de calisir.
  let agentTokenTtlHours = Number(process.env.AJAN_AGENT_TOKEN_TTL_HOURS || 0);
  if (!Number.isFinite(agentTokenTtlHours) || agentTokenTtlHours < 0) agentTokenTtlHours = 0;
  let readTokenExpiresAt = null;
  const agentTokenFile = (process.env.AJAN_AGENT_TOKEN_FILE || '').trim() || path.join(root, 'secrets', 'agent-token.txt');
  let readToken = (process.env.AJAN_AGENT_TOKEN || '').trim();
  let readTokenFromFile = Boolean(readToken && process.env.AJAN_AGENT_TOKEN_FILE);
  if (!readToken) {
    try {
      readToken = await readSecretFile(agentTokenFile);
      readTokenFromFile = Boolean(readToken);
    } catch { readToken = ''; readTokenFromFile = false; }
  }
  if (readToken && readToken.length < 16) { readToken = ''; readTokenFromFile = false; }
  if (readToken && readTokenFromFile && agentTokenTtlHours > 0) {
    try {
      const st = await fsp.stat(agentTokenFile);
      readTokenExpiresAt = new Date(st.mtimeMs + agentTokenTtlHours * 60 * 60 * 1000);
    } catch { readTokenExpiresAt = null; }
  }

  await fsp.mkdir(path.join(root, 'logs'), { recursive: true });
  await fsp.mkdir(path.join(root, 'audit'), { recursive: true });
  await fsp.mkdir(path.join(root, 'state'), { recursive: true });
  const logger = new Logger({ file: path.join(root, 'logs', 'agentd.jsonl') });
  // P3: hash-chain audit trail (root/audit/audit.jsonl). Best-effort: init hatasi agentd'yi durdurmaz.
  const audit = new AuditStore({ file: path.join(root, 'audit', 'audit.jsonl'), logger });
  try { await audit.init(); } catch (err) { logger.warn('audit baslatilamadi (best-effort devam)', { error: err && err.message ? err.message : String(err) }); }

  if (readToken && readTokenExpiresAt && Date.now() >= readTokenExpiresAt.getTime()) {
    logger.warn('agent token suresi dolmus: read token istegi 401 doner (admin token etkilenmez; token rotate gerekli)', {
      readTokenExpiresAt: readTokenExpiresAt.toISOString(), readTokenTtlHours: agentTokenTtlHours
    });
  }

  const stateBackend = process.env.AJAN_STATE_BACKEND || cp.stateBackend || 'auto';
  const store = new StateStore(path.join(root, 'state', 'state.json'), { logger, backend: stateBackend });
  await store.load();

  const artifacts = await new ArtifactStore(path.join(root, 'artifacts'), { logger }).init();
  const knowledge = new KnowledgeIndex(artifacts);
  await knowledge.rebuild();

  const cache = new TtlCache({ ttlMs: 4000, maxEntries: 300 });

  // Webhook hedefleri: ortam degiskeni (AJAN_WEBHOOK_URL) + settings.controlPlane.webhooks
  const targets = [];
  if (process.env.AJAN_WEBHOOK_URL) targets.push({ url: process.env.AJAN_WEBHOOK_URL, events: ['*'] });
  for (const t of (cp.webhooks || [])) if (t && t.url) targets.push(t);
  const webhooks = new WebhookDispatcher({ targets, logger, state: store });
  const desktopLock = new DesktopLock(path.join(root, 'state', 'desktop-lock.json'), { logger });

  const cliPath = await resolveCli(root);
  const defaultAgent = (settings.opencode && settings.opencode.agent) || 'operator';
  const agentDir = settings.agentRootName || 'AjanInfra';

  const indexArtifactIncremental = (meta, content) => {
    try {
      knowledge.addDoc(meta, content);
      cache.deleteByPrefix('search:');
    } catch { /* best-effort */ }
  };

  const opencodePort = Number((settings.opencode && settings.opencode.port) || 28894);
  const opencodeBaseUrl = `http://127.0.0.1:${opencodePort}`;

  const primaryRunner = async (job, { signal, jobOwner = '' } = {}) => {
    const agent = job.agent || defaultAgent;
    const timeout = Math.max(5000, Number(job.timeoutMs || cp.jobTimeoutMs || 600000));
    const useJson = cp.opencodeJsonFormat !== false;
    const format = useJson ? 'json' : 'text';
    let attached = false;
    let out;

    // v3.0: Paylasilan OpenCode servisi ayaktaysa --attach ile baglan (oturumlar Desktop + Mobile'da canli gorunur,
    // windows-mcp soguk baslamaz). Servis kapaliysa veya --attach hatasi gelirse bagimsiz kosuma guvenle duser.
    if (cp.attachToService !== false) {
      const ping = await httpPing(`${opencodeBaseUrl}/api/info`, 1500);
      if (ping.ok) {
        let ocPw = (process.env.OPENCODE_PASSWORD || process.env.OPENCODE_SERVER_PASSWORD || '').trim();
        if (!ocPw) {
          try { ocPw = await readSecretFile(path.join(root, 'secrets', 'opencode-password.txt')); } catch { ocPw = ''; }
        }
        const attachArgs = buildOpenCodeRunArgs({ agent, prompt: job.prompt, format, serverUrl: opencodeBaseUrl });
        const attachEnv = buildOpenCodeRunEnv(process.env, { password: ocPw, jobOwner });
        try {
          out = await runCli(cliPath, attachArgs, { timeout, cwd: os.homedir(), signal, env: attachEnv });
          attached = true;
        } catch (err) {
          if ((signal && signal.aborted) || !isAttachFallbackError(err)) throw err;
          logger.warn('opencode --server basarisiz; bagimsiz calistirmaya dusuluyor', { jobId: job.id, error: redactString(err.message).slice(0, 200) });
        }
      }
    }

    if (!out) {
      const cliArgs = buildOpenCodeRunArgs({ agent, prompt: job.prompt, format });
      const standaloneEnv = buildOpenCodeRunEnv(process.env, { jobOwner });
      out = await runCli(cliPath, cliArgs, { timeout, cwd: os.homedir(), signal, env: standaloneEnv });
    }

    const parsed = parseOpenCodeOutput(out.stdout);
    if (parsed.structured && parsed.error && !parsed.text) {
      throw new Error('opencode: ' + redactString(parsed.error).slice(0, 1200));
    }
    const text = parsed.text;
    const content = text || ('(bos cikti)\n\nstderr:\n' + (out.stderr || ''));
    const sourceMeta = { jobId: job.id, agent, structured: parsed.structured, attached };
    if (parsed.sessionId) sourceMeta.sessionId = parsed.sessionId;
    if (parsed.model) sourceMeta.model = parsed.model;
    if (parsed.usage) sourceMeta.usage = parsed.usage;
    if (parsed.toolCount > 0) {
      sourceMeta.toolCount = parsed.toolCount;
      sourceMeta.toolNames = parsed.toolNames;
    }
    const meta = await artifacts.save({
      title: job.title || job.prompt.slice(0, 60),
      content,
      tags: ['job', agent, 'source:' + job.source],
      kind: 'job-result',
      actor: 'agentd',
      source: sourceMeta
    });
    indexArtifactIncremental(meta, content);
    return {
      result: text.slice(0, 4000),
      artifactId: meta.id,
      model: parsed.model || null,
      sessionId: parsed.sessionId || null,
      usage: parsed.usage || null,
      toolCount: parsed.toolCount || 0
    };
  };

  // B5: eylem islerinde once masaustu kilidi (koordinator'dan bagimsiz); doluysa blocked + desktop_locked.
  const runner = async (job, opts = {}) => {
    if ((job.kind || 'text') !== 'action') return primaryRunner(job, opts);
    const owner = 'agentd:' + job.id;
    const acq = await desktopLock.acquire(owner);
    if (!acq.acquired) {
      const err = new Error('desktop_locked: masaustu kilidi dolu (sahip: ' + acq.owner + ')');
      err.code = 'desktop_locked';
      err.errorCode = 'desktop_locked';
      throw err;
    }
    const heartbeat = setInterval(() => { desktopLock.acquire(owner).catch(() => {}); }, 30000);
    if (typeof heartbeat.unref === 'function') heartbeat.unref();
    try {
      return await primaryRunner(job, { ...opts, jobOwner: owner });
    } finally {
      clearInterval(heartbeat);
      await desktopLock.release(owner).catch(() => {});
    }
  };

  // Yedek zeka: OpenRouter (oncelik OpenCode Go / uygulamanin kendi modeli; yalnizca erisilemezse devreye girer)
  const fbCfg = settings.fallback || {};
  let fbKey = (process.env.OPENROUTER_API_KEY || '').trim();
  if (!fbKey) {
    try { fbKey = await readSecretFile(path.join(root, 'secrets', 'openrouter-key.txt')); } catch { /* yok */ }
  }
  const fallback = createOpenRouterClient({
    apiKey: fbKey, baseUrl: fbCfg.baseUrl, model: fbCfg.model,
    providerOnly: fbCfg.providerOnly, allowFallbacks: fbCfg.allowFallbacks, reasoningEffort: fbCfg.reasoningEffort,
    maxTokens: fbCfg.maxTokens, temperature: fbCfg.temperature, timeoutMs: fbCfg.timeoutMs,
    enabled: fbCfg.enabled !== false && fbCfg.provider === 'openrouter',
    appTitle: 'Ajan Altyapi Kiti (' + ((settings.machine && settings.machine.label) || 'AJAN') + ')'
  });
  const fallbackSystem = `Sen ${(settings.machine && settings.machine.label) || 'AJAN'} bilgisayarinin yedek zekasisin. OpenCode (Go) modeline erisilemedigi icin devreye girdin. Masaustu araclarin yok; yalnizca metinle anlama, ozet, taslak, yanit ve adim plani uretebilirsin. Kullanicinin istegini kisa ve net Turkce yanitla; masaustu eylemi gerekiyorsa bunu su an yapamadigini ve izlenecek adimlari soyle.`;
  const fallbackRunner = async (job, { signal } = {}) => {
    const ans = await fallback.chat({ system: fallbackSystem, user: job.prompt, maxTokens: Math.min(Number(fbCfg.maxTokens || 8192), 16384), signal });
    const text = (ans.text || '').trim();
    const content = text || ('(bos cikti)\nmodel: ' + ans.model);
    const meta = await artifacts.save({
      title: job.title || job.prompt.slice(0, 60),
      content,
      tags: ['job', 'fallback', 'openrouter', 'source:' + job.source],
      kind: 'job-result-fallback',
      actor: 'agentd-fallback',
      source: { jobId: job.id, model: ans.model }
    });
    indexArtifactIncremental(meta, content);
    return { result: text.slice(0, 4000), artifactId: meta.id, fallback: 'openrouter', model: ans.model };
  };
  const fallbackReady = fallback.enabled && fallback.hasKey;

  const queue = new JobQueue({
    state: store, runner, logger,
    concurrency: Number(cp.concurrency || 1),
    retries: Number(cp.retries ?? 1),
    fallbackRunner: fallbackReady ? fallbackRunner : null,
    // P3: job.* olaylari createServer tarafindan audit'e de zincirlenir (asagida audit gonderilir); webhook korunur.
    onEvent: (event, payload) => webhooks.deliver(event, { profile: settings.profile, label: settings.machine && settings.machine.label, ...payload })
  });
  await queue.recover();

  const scheduler = new DailyScheduler({
    schedules: cp.schedules || [], state: store, logger,
    onDue: async (s, ctx) => {
      // B9: UTC tarihi degil, gorevin kendi tz gunu idempotency anahtarinda kullanilir.
      const today = (ctx && ctx.dateKey) || new Date().toISOString().slice(0, 10);
      await queue.enqueue({
        prompt: s.prompt, agent: s.agent || defaultAgent,
        title: 'Zamanlanmis: ' + s.id, source: 'schedule:' + s.id,
        idempotencyKey: 'schedule:' + s.id + ':' + today
      });
      await webhooks.deliver('schedule.triggered', { scheduleId: s.id, dateKey: today });
    }
  });

  const limiter = new TokenBucketLimiter({
    capacity: Number(cp.rateLimitBurst || 120),
    refillPerSec: Number(cp.rateLimitPerSec || 2)
  });
  const skillsDir = process.env.AJAN_SKILLS_DIR || path.join(os.homedir(), '.config', 'opencode', 'skills');
  const panelFile = await resolvePanelFile(root);

  const server = createServer({
    config: settings, store, jobs: queue, artifacts, knowledge, cache, limiter, logger, token,
    tokens: { admin: token, read: readToken || undefined },
    // L2: read token expiry (tarih) + TTL saati; token degerleri loglanmaz/dondurulmez.
    readTokenExpiresAt: readTokenExpiresAt || null,
    readTokenTtlHours: agentTokenTtlHours > 0 ? agentTokenTtlHours : null,
    // Guvenlik (B6): yalniz guvenli alt klasorler allowlist'te — ham root (secrets/, audit/) ASLA eklenmez.
    artifactRoots: [path.join(root, 'artifacts'), settings.paths && settings.paths.reportDir, skillsDir].filter(Boolean),
    audit,
    webhooks, desktopLock, panelFile,
    guardianLogFile: path.join(root, 'logs', 'guardian.jsonl'),
    probes: {
      collect: async () => {
        let ocPw = (process.env.OPENCODE_PASSWORD || process.env.OPENCODE_SERVER_PASSWORD || '').trim();
        if (!ocPw) {
          try { ocPw = await readSecretFile(path.join(root, 'secrets', 'opencode-password.txt')); } catch { ocPw = ''; }
        }
        return collectProbes({
          opencodePort: Number((settings.opencode && settings.opencode.port) || 28894),
          opencodePassword: ocPw,
          heapBudgetMB: Number((settings.resources && settings.resources.controlPlaneNodeHeapMb) || 160)
        });
      }
    },
    skills: { list: () => listSkills(skillsDir) },
    fallback,
    version: VERSION
  });

  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(port, host, resolve);
  });
  const pidFile = path.join(root, 'state', 'agentd.pid');
  await fsp.writeFile(pidFile, String(process.pid), 'utf8');
  logger.info('agentd basladi', {
    host, port, profile: settings.profile, label: settings.machine && settings.machine.label,
    version: VERSION, cliPath, root: agentDir, stateBackend: store.backend, panel: Boolean(panelFile),
    authScopes: readToken ? ['admin', 'read'] : ['admin'],
    readTokenExpiresAt: readTokenExpiresAt ? readTokenExpiresAt.toISOString() : null,
    readTokenTtlHours: agentTokenTtlHours > 0 ? agentTokenTtlHours : null,
    fallback: fallback.enabled ? (fallback.hasKey ? 'openrouter-hazir' : 'openrouter-anahtar-yok') : 'kapali'
  });

  // Onceki cokmeden kurtarilmis kuyruktaki isleri simdi baslat.
  queue.pump();
  scheduler.start(30000);
  scheduler.tick().catch(() => {});

  process.on('unhandledRejection', (reason) => {
    logger.error('unhandledRejection', { error: reason instanceof Error ? reason.message : String(reason) });
  });

  let stopping = false;
  const stop = async (sig) => {
    if (stopping) return;
    stopping = true;
    logger.info('kapaniyor', { sig });
    scheduler.stop();
    try { server.close(); server.closeAllConnections && server.closeAllConnections(); } catch { /* yok */ }
    // Calisan cocuk surecleri temiz durdur (masaüstü kilidi de birakilir).
    try {
      await queue.cancelActive({ scope: 'all' });
      await queue.waitIdle(3000);
    } catch { /* yok */ }
    try { await audit.flush(); } catch { /* yok */ }
    try { await store.flush(); } catch { /* yok */ }
    await logger.flush();
    try { store.close(); } catch { /* yok */ }
    try { await fsp.rm(pidFile, { force: true }); } catch { /* yok */ }
    process.exit(0);
  };
  process.on('SIGINT', () => { stop('SIGINT'); });
  process.on('SIGTERM', () => { stop('SIGTERM'); });
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  main().catch((err) => {
    console.error('[ajan-agentd] HATA:', err && err.stack ? redactString(err.stack) : redactString(String(err)));
    process.exit(1);
  });
}
