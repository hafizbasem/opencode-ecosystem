#!/usr/bin/env node
// Ajan Kontrol Duzlemi MCP (Model Context Protocol) stdio sunucusu - JSON-RPC 2.0, NDJSON.
// OpenCode Desktop/Mobile ve dis MCP istemcileri bu kopru uzerinden secrets/ dosyalarina hic
// dokunmadan agentd kontrol duzlemiyle konusur: status, ask, tasks_get, jobs_list, confirm_action,
// artifacts_search, artifact_save, artifact_get, memory_search (90 gun eskitme uyarili),
// memory_save (trust + sir koruma) ve desktop_lock (fare/klavye karsilikli dislama).
// Stdout yalniz protokol kanalidir; tum tanilar stderr'e yazilir.
import crypto from 'node:crypto';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline';
import { fileURLToPath } from 'node:url';
import { KIT_VERSION } from './version.mjs';
import { readSecretFile } from './secrets.mjs';

export const SUPPORTED_MCP_PROTOCOLS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05'];
export const MCP_PROTOCOL_VERSION = '2025-11-25';
export const MCP_SERVER_INFO = { name: 'ajan-agentd-mcp', title: 'Ajan Kontrol Duzlemi MCP', version: KIT_VERSION };
export const DEFAULT_AGENTD_URL = 'http://127.0.0.1:28900';
export const MEMORY_STALE_DAYS = 90;

export function negotiateProtocolVersion(requested) {
  const req = typeof requested === 'string' ? requested.trim() : '';
  if (req && SUPPORTED_MCP_PROTOCOLS.includes(req)) return req;
  return MCP_PROTOCOL_VERSION;
}

export const MCP_SERVER_INSTRUCTIONS = [
  'Bu MCP sunucusu yerel ajan-agentd kontrol duzlemine guvenli koprudur (DPAPI token arka planda cozulur; secrets/ dosyalarini asla okuma).',
  'Kalici gercek/tercih okuma ve kaydetme icin memory_search, memory_save ve artifact_get araclarini kullan; 90 gunu asan (stale90d=true) notlari dogrulatmadan kullanma.',
  'Cok adimli Windows-MCP fare/klavye otomasyonu baslatmadan once desktop_lock(action="acquire") al, bitince release et.'
].join(' ');

const SECRET_REJECT_PATTERNS = [
  /sk-or-v1-[A-Za-z0-9_-]{8,}/i,
  /\bsk-ant-[A-Za-z0-9_-]{8,}\b/,
  /\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b/,
  /\btvly-(?:dev-|prod-)?[A-Za-z0-9_-]{12,}\b/,
  /\bfc-[A-Za-z0-9_-]{16,}\b/,
  /\bpplx-[A-Za-z0-9_-]{16,}\b/,
  /\bxox[baprs]-[A-Za-z0-9-]{16,}\b/,
  /\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b/,
  /\bAKIA[0-9A-Z]{16}\b/,
  /\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{16,}\b/i,
  /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----/,
  /\b(?:OPENROUTER_API_KEY|EXA_API_KEY|TAVILY_API_KEY|FIRECRAWL_API_KEY|PERPLEXITY_API_KEY|AJAN_CONTROL_TOKEN|AJAN_AGENT_TOKEN|OPENCODE_PASSWORD)\s*[:=]\s*\S{8,}/i,
  /\b01000000[0-9a-fA-F]{192,}\b/,
  /\bAJAN-DPAPI-V1:[A-Za-z0-9+/=]{16,}/
];

export function hasSensitiveSecret(text) {
  const s = String(text ?? '');
  return SECRET_REJECT_PATTERNS.some((re) => re.test(s));
}

const READ_LOCAL_ANNOTATIONS = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const READ_NET_ANNOTATIONS = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true };
const WRITE_LOCAL_ANNOTATIONS = { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: false };
const LOCK_LOCAL_ANNOTATIONS = { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: false };

export const MCP_TOOLS = [
  {
    name: 'status',
    title: 'Kontrol Duzlemi Durumu',
    description: 'ajan-agentd durumunu dondurur (OpenCode, Chrome, Browse, Tailscale Serve, disk/RAM problari, is sayilari, artifact sayisi, auth kapsamlari; token degeri asla donmez).',
    annotations: READ_LOCAL_ANNOTATIONS,
    inputSchema: { type: 'object', properties: {}, additionalProperties: false },
    outputSchema: {
      type: 'object',
      properties: { ok: { type: 'boolean' }, profile: { type: ['string', 'null'] }, stateBackend: { type: ['string', 'null'] }, probes: { type: 'object' }, jobs: { type: 'object' } }
    }
  },
  {
    name: 'ask',
    title: 'Yedek Zekaya Sor (OpenRouter)',
    description: 'OpenCode erisilemezse devreye giren yedek zekaya (OpenRouter) soru sorar. Admin token gerekir. wait=false verilirse soru /v1/ask ile beklenmez; is agentd /v1/jobs kuyruguna arka planda verilir ve {taskId,status:\'running\'} doner (sonuc tasks_get ile alinir).',
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: false, openWorldHint: true },
    inputSchema: {
      type: 'object',
      properties: {
        prompt: { type: 'string', description: 'Sorulan soru/metin' },
        system: { type: 'string', description: 'Opsiyonel system promptu' },
        wait: { type: 'boolean', description: 'true (varsayilan): yaniti bekle. false: arka planda job olustur, taskId don.' },
        timeoutMs: { type: 'integer', description: 'wait=false iken job zaman asimi (1000..3600000)', minimum: 1000, maximum: 3600000 }
      },
      required: ['prompt'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { ok: { type: 'boolean' }, text: { type: 'string' }, taskId: { type: ['string', 'null'] }, status: { type: 'string' } }
    }
  },
  {
    name: 'artifacts_search',
    title: 'Artefakt Bilgi Indeksi Araması',
    description: 'Artifact bilgi indeksinde arama yapar (BM25/TF-IDF yerel indeks).',
    annotations: READ_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        query: { type: 'string', description: 'Aranacak metin' },
        limit: { type: 'integer', description: 'En fazla sonuc (varsayilan 5, en cok 20)', minimum: 1, maximum: 20 }
      },
      required: ['query'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { query: { type: 'string' }, results: { type: 'array' } }
    }
  },
  {
    name: 'jobs_list',
    title: 'Son Isleri Listele',
    description: 'Son isleri (job) listeler; en yeni en basta.',
    annotations: READ_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        limit: { type: 'integer', description: 'En fazla is (varsayilan 30)', minimum: 1 }
      },
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { jobs: { type: 'array' } }
    }
  },
  {
    name: 'tasks_get',
    title: 'Arka Plan Gorev Durumu',
    description: 'tasks_get: ask(wait=false) donusundeki taskIdnin (agentd job id) durumunu ve sonucunu poll eder. Terminal durumda (completed/failed/blocked/cancelled) result/error doner.',
    annotations: READ_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        taskId: { type: 'string', description: 'Takip edilecek gorev/job kimligi' },
        waitMs: { type: 'integer', description: 'Opsiyonel: terminal olana kadar en fazla bu kadar ms poll et (varsayilan 0, tek sorgu)', minimum: 0, maximum: 30000 }
      },
      required: ['taskId'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { taskId: { type: ['string', 'null'] }, status: { type: 'string' }, done: { type: 'boolean' }, result: {} }
    }
  },
  {
    name: 'confirm_action',
    title: 'Yapilandirilmis Onay Karti (V2)',
    description: 'MRTR onay karti: riskli bir eylem (send/destructive) icin yapilandirilmis onay ister. Ilk cagri resultType:\'input_required\' + inputRequests doner; ikinci cagrida inputResponses={approved:true} gonderilirse onay kaydini doner. Gercek dis aksiyon yapmaz, yalniz metin onayini kaydeder.',
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: false, openWorldHint: false },
    inputSchema: {
      type: 'object',
      properties: {
        action: { type: 'string', description: 'Onay istenen eylem (orn. mesaj-gonder, dosya-sil)' },
        target: { type: 'string', description: 'Eylemin hedefi (orn. kisi adi, dosya yolu)' },
        inputResponses: { description: 'Ikinci cagrida: ilk cagridaki inputRequests icin yanitlar; orn. {approved:true} veya {<requestId>:{approved:true}}' },
        approved: { type: 'boolean', description: 'Kolaylik alani: inputResponses yerine dogrudan onay (true/false)' },
        inputRequestId: { type: 'string', description: 'Ilk cagridaki inputRequests[0].id (opsiyonel)' }
      },
      required: ['action', 'target'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { resultType: { type: 'string' }, status: { type: 'string' }, approved: { type: 'boolean' } }
    }
  },
  {
    name: 'memory_search',
    title: 'Kalici Hafizada Ara (90 Gun Denetimli)',
    description: 'Kalici hafiza notlarinda (kind=memory) arama yapar veya son notlari listeler. Her sonuc icin trust etiketini, yasini (ageDays) ve 90 gun siniri asildiysa stale90d=true uyarisini otomatik hesaplar.',
    annotations: READ_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        query: { type: 'string', description: 'Aranacak konu/anahtar kelimeler (bos birakilirsa son memory notlari listelenir)' },
        limit: { type: 'integer', description: 'En fazla sonuc (varsayilan 5, en cok 20)', minimum: 1, maximum: 20 }
      },
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { query: { type: 'string' }, count: { type: 'integer' }, staleCount: { type: 'integer' }, notes: { type: 'array' } }
    }
  },
  {
    name: 'memory_save',
    title: 'Kalici Hafiza Notu Kaydet',
    description: 'Kalici hafiza notu (kind=memory) kaydeder. Zorunlu trust etiketi (user|agent|web) ve kaynak alir; sir/API anahtari/parola iceren icerigi reddeder.',
    annotations: WRITE_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        topic: { type: 'string', description: 'Tek satirlik konu basligi' },
        fact: { type: 'string', description: 'Kaydedilecek yapilandirilmis gercek/tercih (ham guvenilmez sayfa metni degil)' },
        trust: { type: 'string', enum: ['user', 'agent', 'web'], description: 'Kaynak guven duzeyi: user (en yuksek), agent, web' },
        source: { type: 'string', description: 'Kaynak bilgisi (kullanici sozu, gorev/artefakt id veya URL + tarih)' },
        tags: { type: 'array', items: { type: 'string' }, description: 'Opsiyonel ek etiketler' }
      },
      required: ['topic', 'fact', 'trust', 'source'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { artifact: { type: 'object' } }
    }
  },
  {
    name: 'artifact_save',
    title: 'Artefakt Kaydet',
    description: 'Kalici artefakt (rapor, ozet, kanit notu) arsivine kaydeder ve yerel bilgi indeksine ekler. Sirlari kaydetme.',
    annotations: WRITE_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        title: { type: 'string', description: 'Artefakt basligi' },
        content: { type: 'string', description: 'Markdown veya duz metin icerik' },
        kind: { type: 'string', description: 'Tur (varsayilan note; orn. report, note, evidence)' },
        tags: { type: 'array', items: { type: 'string' }, description: 'Etiket listesi' },
        actor: { type: 'string', description: 'Kaydeden aktor (varsayilan opencode-mcp)' }
      },
      required: ['title', 'content'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { artifact: { type: 'object' } }
    }
  },
  {
    name: 'artifact_get',
    title: 'Artefakt Oku',
    description: 'Belirli bir artefaktin veya memory notunun tam metnini ve meta bilgisini ID ile okur.',
    annotations: READ_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        id: { type: 'string', description: 'Artefakt kimligi' }
      },
      required: ['id'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { artifact: { type: 'object' } }
    }
  },
  {
    name: 'desktop_lock',
    title: 'Masaustu Kilidi (Hands-Off)',
    description: 'Windows-MCP fare/klavye otomasyonu icin karsilikli dislama (Hands-Off Policy) kilidini yonetir: status, acquire, heartbeat veya release. Baska is/oturum kilidi tutuyorsa acquired=false doner.',
    annotations: LOCK_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        action: { type: 'string', enum: ['status', 'acquire', 'heartbeat', 'release'], description: 'Kilit islemi' },
        owner: { type: 'string', description: 'Kilit sahibi etiketi (acquire/heartbeat/release icin; bos ise oturum kimliginden turetilir)' },
        ttlSec: { type: 'integer', description: 'Kilit suresi saniye (varsayilan 180, en fazla 1800)', minimum: 10, maximum: 1800 }
      },
      required: ['action'],
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { acquired: { type: 'boolean' }, released: { type: 'boolean' }, conflict: { type: 'boolean' }, lock: { type: 'object' } }
    }
  },
  {
    name: 'fleet_status',
    title: 'Cok Makineli Filo Durumu',
    description: 'Cok makineli filodaki diger PC\'lerin (orn. OFIS <-> KISISEL) canli saglik durumunu (/v1/fleet) paralel yoklar.',
    annotations: READ_NET_ANNOTATIONS,
    inputSchema: { type: 'object', properties: {}, additionalProperties: false },
    outputSchema: {
      type: 'object',
      properties: { ok: { type: 'boolean' }, total: { type: 'integer' }, online: { type: 'integer' }, offline: { type: 'integer' }, peers: { type: 'array' } }
    }
  },
  {
    name: 'guardian_events',
    title: 'Guardian Guvenlik Telemetrisi',
    description: 'ajan-guardian.mjs eklentisinin engelledigi sir erisimlerini, katastrofik komutlari, V4 dongu kesintilerini, kilit carpismalarini ve E6 cikti redaksiyonlarini (/v1/guardian) salt-okunur listeler.',
    annotations: READ_LOCAL_ANNOTATIONS,
    inputSchema: {
      type: 'object',
      properties: {
        tail: { type: 'integer', description: 'Son kac guvenlik olayi donsun (varsayilan 30, en cok 200)', minimum: 0, maximum: 200 }
      },
      additionalProperties: false
    },
    outputSchema: {
      type: 'object',
      properties: { ok: { type: 'boolean' }, exists: { type: 'boolean' }, total: { type: 'integer' }, counts: { type: 'object' }, events: { type: 'array' } }
    }
  }
];

export function resolveMcpBaseUrl(env = process.env) {
  const raw = (env && env.AJAN_AGENTD_URL && String(env.AJAN_AGENTD_URL).trim()) || DEFAULT_AGENTD_URL;
  return raw.replace(/\/+$/, '');
}

function resolveSecretsDir(env = process.env) {
  const rootName = (env && env.AJAN_AGENT_ROOT_NAME) || 'AjanInfra';
  const base = (env && env.LOCALAPPDATA) || path.join(os.homedir(), 'AppData', 'Local');
  const root = (env && env.AJAN_ROOT) || path.join(base, rootName);
  return path.join(root, 'secrets');
}

// Geriye uyumlu tek token cozucu: AJAN_AGENT_TOKEN -> agent-token.txt -> control-token.txt.
export async function resolveMcpToken({ env = process.env, readFileFn = null } = {}) {
  const fromEnv = env && env.AJAN_AGENT_TOKEN ? String(env.AJAN_AGENT_TOKEN).trim() : '';
  if (fromEnv) return fromEnv;
  const fromControl = env && env.AJAN_CONTROL_TOKEN ? String(env.AJAN_CONTROL_TOKEN).trim() : '';
  if (fromControl) return fromControl;
  const secretsDir = resolveSecretsDir(env);
  for (const name of ['agent-token.txt', 'control-token.txt']) {
    try {
      const t = await readSecretFile(path.join(secretsDir, name), { readFileFn });
      if (t) return t;
    } catch { /* yoksa siradakini dene */ }
  }
  return '';
}

// Cift kapsamli token cozucu: okuma araclari icin readToken, yazma araclari (memory_save,
// artifact_save, desktop_lock, ask) icin adminToken. Sadece AJAN_AGENT_TOKEN verilmisse ikisi de o olur.
export async function resolveMcpTokens({ env = process.env, readFileFn = null } = {}) {
  const envRead = env && env.AJAN_AGENT_TOKEN ? String(env.AJAN_AGENT_TOKEN).trim() : '';
  const envAdmin = env && (env.AJAN_CONTROL_TOKEN || env.AJAN_TOKEN)
    ? String(env.AJAN_CONTROL_TOKEN || env.AJAN_TOKEN).trim()
    : '';
  if (envRead && !envAdmin) return { readToken: envRead, adminToken: envRead };

  const secretsDir = resolveSecretsDir(env);
  const tryRead = async (name) => {
    try { return await readSecretFile(path.join(secretsDir, name), { readFileFn }); }
    catch { return ''; }
  };
  const adminToken = envAdmin || await tryRead('control-token.txt');
  const readToken = envRead || await tryRead('agent-token.txt') || adminToken;
  return {
    readToken: readToken || '',
    adminToken: adminToken || readToken || ''
  };
}

// M4: OpenCode tools/call params._meta["ai.opencode/sessionID"] -> agentd audit korelasyonu.
// Yalniz dolu/temiz string degeri kabul edilir; header'a CR/LF/kontrol karakteri girmez.
export function extractMcpSessionId(params) {
  const meta = params && typeof params === 'object' ? params._meta : null;
  if (!meta || typeof meta !== 'object') return '';
  const raw = meta['ai.opencode/sessionID'];
  if (typeof raw !== 'string' && typeof raw !== 'number') return '';
  const sid = String(raw).trim().slice(0, 512);
  if (!sid || /[\r\n\u0000-\u001f\u007f]/.test(sid)) return '';
  return sid;
}

function rpcError(id, code, message) {
  return { jsonrpc: '2.0', id: id === undefined ? null : id, error: { code, message } };
}
function rpcResult(id, result) {
  return { jsonrpc: '2.0', id, result };
}
function toolText(data, isError = false) {
  const out = { content: [{ type: 'text', text: typeof data === 'string' ? data : JSON.stringify(data, null, 2) }] };
  if (data && typeof data === 'object' && !Array.isArray(data)) {
    out.structuredContent = data;
  }
  if (isError) out.isError = true;
  return out;
}

function enrichMemoryItem(item, nowMs) {
  const tags = Array.isArray(item && item.tags) ? item.tags.map(String) : [];
  const trustTag = tags.find((t) => /^trust:(user|agent|web)$/i.test(t));
  const trust = trustTag ? trustTag.slice(6).toLowerCase() : 'unknown';
  const createdMs = Date.parse((item && item.createdAt) || '');
  const ageDays = Number.isFinite(createdMs) ? Math.max(0, Math.floor((nowMs - createdMs) / (24 * 60 * 60 * 1000))) : null;
  const stale90d = ageDays != null && ageDays > MEMORY_STALE_DAYS;
  const out = { ...item, trust, ageDays, stale90d };
  if (stale90d) {
    out.stalenessWarning = `Bu hafiza notu ${ageDays} gunluk (> ${MEMORY_STALE_DAYS} gun); kullanmadan once kullaniciya veya guncel kaynaga dogrulat.`;
  }
  return out;
}

// JSON-RPC mesajlarini isleyen handler fabrikasi. Donus: cevap nesnesi veya null (bildirimler).
export function createMcpHandler({
  baseUrl = DEFAULT_AGENTD_URL, token = '', readToken = '', adminToken = '',
  fetchFn = null, now = () => Date.now()
} = {}) {
  const base = String(baseUrl || DEFAULT_AGENTD_URL).replace(/\/+$/, '');
  const doFetch = fetchFn || ((...args) => globalThis.fetch(...args));
  const tokRead = String(readToken || token || adminToken || '');
  const tokWrite = String(adminToken || token || readToken || '');

  async function callApi(method, pathname, body, sessionId = '', timeoutMs = 30000, scope = null) {
    const isWrite = scope ? scope === 'admin' : (method !== 'GET' && method !== 'HEAD');
    const chosenToken = isWrite ? tokWrite : tokRead;
    const headers = { accept: 'application/json' };
    if (chosenToken) headers.authorization = `Bearer ${chosenToken}`;
    // M4: bu tools/call'in oturum kimligi tum agentd cagrilarina tasinir.
    const sid = typeof sessionId === 'string' ? sessionId.trim() : '';
    if (sid) headers['x-session-id'] = sid;
    const opts = { method, headers, signal: AbortSignal.timeout(timeoutMs) };
    if (body !== undefined) {
      headers['content-type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    const res = await doFetch(base + pathname, opts);
    const text = await res.text();
    let data = text;
    try { data = JSON.parse(text); } catch { /* metin olarak kalir */ }
    const ok = typeof res.ok === 'boolean' ? res.ok : (res.status >= 200 && res.status < 300);
    return { status: res.status, ok, data };
  }

  const TERMINAL_TASK_STATUSES = new Set(['completed', 'failed', 'blocked', 'cancelled']);
  const pendingConfirmations = new Map();

  function taskPayloadFromJob(job, taskIdHint) {
    const j = (job && typeof job === 'object') ? job : {};
    const taskId = j.id || j.taskId || taskIdHint || null;
    const rawStatus = j.status || j.taskStatus || 'unknown';
    return {
      taskId,
      id: taskId,
      jobId: taskId,
      status: rawStatus,
      taskStatus: rawStatus,
      createdAt: j.createdAt || null,
      updatedAt: j.updatedAt || null,
      startedAt: j.startedAt || null,
      finishedAt: j.finishedAt || null,
      result: j.result !== undefined ? j.result : (j.text !== undefined ? j.text : null),
      error: j.error !== undefined ? j.error : null,
      errorCode: j.errorCode || null,
      artifactId: j.artifactId || null,
      done: TERMINAL_TASK_STATUSES.has(rawStatus),
      job: j
    };
  }

  function taskResult(payload) {
    return {
      content: [{ type: 'text', text: JSON.stringify(payload, null, 2) }],
      taskId: payload.taskId,
      id: payload.taskId,
      jobId: payload.taskId,
      status: payload.status,
      taskStatus: payload.status,
      structuredContent: payload
    };
  }

  async function createTaskFromAsk(args, sessionId = '') {
    const promptText = (typeof args.system === 'string' && args.system.trim())
      ? args.system.trim() + '\n\n' + args.prompt
      : args.prompt;
    const body = { prompt: promptText, source: 'mcp:ask', kind: 'text' };
    if (args.timeoutMs != null) body.timeoutMs = args.timeoutMs;
    const r = await callApi('POST', '/v1/jobs', body, sessionId);
    if (!r.ok) return { errorResult: toolText({ status: r.status, error: r.data }, true) };
    const job = (r.data && typeof r.data === 'object' && r.data.job) || r.data || {};
    const rawStatus = job.status || 'queued';
    const status = (rawStatus === 'queued' || rawStatus === 'running') ? 'running' : rawStatus;
    const payload = {
      taskId: job.id || job.taskId || null,
      id: job.id || job.taskId || null,
      jobId: job.id || job.taskId || null,
      status,
      taskStatus: status,
      jobStatus: rawStatus,
      wait: false,
      job
    };
    return { payload };
  }

  function taskCreatedResult(payload, extra = {}) {
    const p = { ...payload, ...extra };
    return {
      content: [{ type: 'text', text: JSON.stringify(p, null, 2) }],
      taskId: p.taskId,
      id: p.taskId,
      jobId: p.taskId,
      status: p.status,
      taskStatus: p.status,
      structuredContent: p
    };
  }

  function coerceApproved(value) {
    if (typeof value === 'boolean') return value;
    if (typeof value === 'number') return value === 1 ? true : (value === 0 ? false : undefined);
    if (typeof value !== 'string') return undefined;
    const v = value.trim().toLowerCase();
    if (['true', 'yes', 'y', '1', 'approved', 'approve', 'confirm', 'confirmed', 'ok', 'evet', 'onay', 'onayliyorum', 'onayliyor'].includes(v)) return true;
    if (['false', 'no', 'n', '0', 'rejected', 'reject', 'cancel', 'cancelled', 'hayir', 'hayır', 'red', 'reddediyorum', 'iptal'].includes(v)) return false;
    if (/(^|\W)(evet|approve|approved|onayliyorum)(\W|$)/.test(v)) return true;
    if (/(^|\W)(hayir|hayır|reddediyorum|iptal)(\W|$)/.test(v)) return false;
    return undefined;
  }

  function findApproved(node, depth = 0) {
    if (depth > 6 || node == null) return undefined;
    const direct = coerceApproved(node);
    if (typeof node === 'boolean' || typeof node === 'number' || typeof node === 'string') return direct;
    if (Array.isArray(node)) {
      for (const item of node) {
        const found = findApproved(item, depth + 1);
        if (found !== undefined) return found;
      }
      return undefined;
    }
    if (typeof node === 'object') {
      for (const key of ['approved', 'approve', 'confirmed', 'confirm', 'answer']) {
        if (key in node) {
          const coerced = coerceApproved(node[key]);
          if (coerced !== undefined) return coerced;
        }
      }
      for (const value of Object.values(node)) {
        const found = findApproved(value, depth + 1);
        if (found !== undefined) return found;
      }
    }
    return undefined;
  }

  function findRequestId(node, depth = 0) {
    if (depth > 4 || node == null || typeof node !== 'object') return null;
    if (!Array.isArray(node)) {
      for (const key of ['inputRequestId', 'requestId', 'confirmationId']) {
        if (typeof node[key] === 'string' && node[key]) return node[key];
      }
      if (typeof node.id === 'string' && node.id && 'approved' in node) return node.id;
      for (const [key, value] of Object.entries(node)) {
        if (value && typeof value === 'object' && findApproved(value) !== undefined) return key;
      }
    }
    const values = Array.isArray(node) ? node : Object.values(node);
    for (const value of values) {
      const found = findRequestId(value, depth + 1);
      if (found) return found;
    }
    return null;
  }

  function extractConfirmation(params, args) {
    const candidates = [];
    if (params && 'inputResponses' in params) candidates.push(params.inputResponses);
    if (args && 'inputResponses' in args) candidates.push(args.inputResponses);
    if (args && 'inputResponse' in args) candidates.push(args.inputResponse);
    if (params && params._meta && 'inputResponses' in params._meta) candidates.push(params._meta.inputResponses);
    if (args && 'approved' in args) candidates.push({ approved: args.approved });
    if (params && 'approved' in params) candidates.push({ approved: params.approved });
    let requestId = null;
    const idSources = [args && args.inputRequestId, args && args.requestId, args && args.confirmationId, params && params.inputRequestId, params && params.requestId];
    for (const s of idSources) if (typeof s === 'string' && s) { requestId = s; break; }
    if (!requestId) for (const c of candidates) { requestId = findRequestId(c); if (requestId) break; }
    let approved;
    for (const c of candidates) {
      approved = findApproved(c);
      if (approved !== undefined) break;
    }
    return { present: candidates.length > 0, approved, requestId };
  }

  async function callTool(name, args, params = {}) {
    const sessionId = extractMcpSessionId(params);
    let r;
    if (name === 'status') {
      r = await callApi('GET', '/v1/status', undefined, sessionId);
    } else if (name === 'ask') {
      if (!args || typeof args.prompt !== 'string' || !args.prompt.trim()) {
        throw Object.assign(new Error("ask araci icin 'prompt' (string) zorunlu"), { rpcCode: -32602 });
      }
      if (args.timeoutMs != null && (!Number.isInteger(args.timeoutMs) || args.timeoutMs < 1000 || args.timeoutMs > 3600000)) {
        throw Object.assign(new Error("ask araci icin 'timeoutMs' 1000..3600000 arasi tamsayi olmali"), { rpcCode: -32602 });
      }
      const waitFalse = args.wait === false || args.wait === 'false' || args.wait === 0;
      if (waitFalse) {
        const created = await createTaskFromAsk(args, sessionId);
        if (created.errorResult) return created.errorResult;
        return taskCreatedResult(created.payload);
      }
      const body = { prompt: args.prompt };
      if (typeof args.system === 'string' && args.system) body.system = args.system;
      try {
        r = await callApi('POST', '/v1/ask', body, sessionId, 95000);
      } catch (askErr) {
        let created = null;
        try { created = await createTaskFromAsk(args, sessionId); } catch { created = null; }
        if (created && created.errorResult) return created.errorResult;
        if (created && created.payload) {
          return taskCreatedResult(created.payload, { fallbackFromAsk: true, fallbackReason: 'ask_inconclusive' });
        }
        throw askErr;
      }
    } else if (name === 'tasks_get') {
      const taskId = String((args && (args.taskId || args.id || args.jobId)) || '').trim();
      if (!taskId) {
        throw Object.assign(new Error("tasks_get araci icin 'taskId' (string) zorunlu"), { rpcCode: -32602 });
      }
      let waitMs = Number((args && (args.waitMs ?? args.pollMs ?? args.timeoutMs)) ?? 0) || 0;
      waitMs = Math.min(30000, Math.max(0, Math.floor(waitMs)));
      const deadline = Date.now() + waitMs;
      for (;;) {
        r = await callApi('GET', '/v1/jobs/' + encodeURIComponent(taskId), undefined, sessionId);
        if (!r.ok) return toolText({ status: r.status, error: r.data, taskId }, true);
        const job = (r.data && typeof r.data === 'object' && (r.data.job || r.data.task)) || r.data || {};
        const payload = taskPayloadFromJob(job, taskId);
        if (TERMINAL_TASK_STATUSES.has(payload.status) || Date.now() >= deadline) return taskResult(payload);
        await new Promise((resolve) => setTimeout(resolve, Math.min(250, Math.max(1, deadline - Date.now()))));
      }
    } else if (name === 'confirm_action') {
      const confirmation = extractConfirmation(params || {}, args || {});
      let action = (args && typeof args.action === 'string') ? args.action.trim() : '';
      let target = (args && typeof args.target === 'string') ? args.target.trim() : '';
      if (!confirmation.present) {
        if (!action || !target) {
          throw Object.assign(new Error("confirm_action araci icin 'action' ve 'target' (string) zorunlu"), { rpcCode: -32602 });
        }
        const requestId = 'confirm_' + crypto.randomBytes(6).toString('hex');
        const createdAt = new Date(now()).toISOString();
        if (pendingConfirmations.size >= 100) {
          const oldest = pendingConfirmations.keys().next().value;
          if (oldest) pendingConfirmations.delete(oldest);
        }
        pendingConfirmations.set(requestId, { action, target, createdAt });
        const message = `Onay gerekli: '${action}' islemi '${target}' hedefi icin yapilmali. Onaylamak icin inputResponses={approved:true} ile tekrar cagirin.`;
        const requestedSchema = {
          type: 'object',
          properties: { approved: { type: 'boolean', description: 'Islem onaylaniyor mu?' } },
          required: ['approved']
        };
        const request = {
          id: requestId, requestId, name: 'confirm_action', tool: 'confirm_action',
          method: 'elicitation/create', message, question: message, prompt: message,
          action, target, params: { message, requestedSchema }, requestedSchema, schema: requestedSchema
        };
        const payload = {
          resultType: 'input_required', status: 'input_required', action, target, message,
          inputRequests: [request], inputRequest: request
        };
        return {
          content: [{ type: 'text', text: JSON.stringify(payload, null, 2) }],
          resultType: 'input_required', status: 'input_required', action, target, message,
          inputRequests: [request], inputRequest: request, structuredContent: payload
        };
      }
      let pendingId = confirmation.requestId;
      let pending = pendingId ? pendingConfirmations.get(pendingId) : null;
      if (!pending && (!action || !target) && pendingConfirmations.size >= 1) {
        const lastId = [...pendingConfirmations.keys()].pop();
        if (lastId) { pendingId = lastId; pending = pendingConfirmations.get(lastId); }
      }
      if (pending) {
        if (!action) action = pending.action;
        if (!target) target = pending.target;
      }
      if (confirmation.approved === undefined) {
        throw Object.assign(new Error("confirm_action ikinci cagrisinda inputResponses icinde 'approved' (boolean) bulunamadi"), { rpcCode: -32602 });
      }
      if (pendingId) pendingConfirmations.delete(pendingId);
      const ts = new Date(now()).toISOString();
      const confirmationId = confirmation.requestId || pendingId || ('confirm_' + crypto.randomBytes(6).toString('hex'));
      if (confirmation.approved) {
        const payload = {
          resultType: 'completed', status: 'completed', ok: true, approved: true,
          action: action || null, target: target || null, confirmationId, recordedAt: ts,
          confirmation: { action: action || null, target: target || null, approved: true, approvedAt: ts, requestId: confirmationId },
          message: 'Onay kaydedildi; gercek dis aksiyon yapilmadi (demo).'
        };
        return {
          content: [{ type: 'text', text: JSON.stringify(payload, null, 2) }],
          resultType: 'completed', status: 'completed', approved: true,
          action: payload.action, target: payload.target, confirmationId,
          confirmation: payload.confirmation, structuredContent: payload
        };
      }
      const payload = {
        resultType: 'completed', status: 'rejected', ok: false, approved: false,
        action: action || null, target: target || null, confirmationId, recordedAt: ts,
        confirmation: { action: action || null, target: target || null, approved: false, approvedAt: ts, requestId: confirmationId },
        message: 'Onay reddedildi; islem yapilmadi.'
      };
      return {
        content: [{ type: 'text', text: JSON.stringify(payload, null, 2) }],
        resultType: 'completed', status: 'rejected', approved: false,
        action: payload.action, target: payload.target, confirmationId,
        confirmation: payload.confirmation, structuredContent: payload
      };
    } else if (name === 'artifacts_search') {
      const q = (args && (args.query ?? args.q)) || '';
      if (typeof q !== 'string' || !q.trim()) {
        throw Object.assign(new Error("artifacts_search araci icin 'query' (string) zorunlu"), { rpcCode: -32602 });
      }
      const limit = Math.min(20, Math.max(1, Number(args.limit || 5) || 5));
      r = await callApi('GET', `/v1/search?q=${encodeURIComponent(q)}&limit=${limit}`, undefined, sessionId);
    } else if (name === 'jobs_list') {
      const limit = Math.max(1, Number((args && args.limit) || 30) || 30);
      r = await callApi('GET', `/v1/jobs?limit=${limit}`, undefined, sessionId);
    } else if (name === 'memory_search') {
      const q = (args && typeof args.query === 'string') ? args.query.trim() : '';
      const limit = Math.min(20, Math.max(1, Number((args && args.limit) || 5) || 5));
      const nowMs = now();
      if (q) {
        const sr = await callApi('GET', `/v1/search?q=${encodeURIComponent(q)}&limit=20`, undefined, sessionId);
        if (!sr.ok) return toolText({ status: sr.status, error: sr.data }, true);
        const rawResults = Array.isArray(sr.data && sr.data.results) ? sr.data.results : [];
        const memOnly = rawResults
          .filter((item) => item && (item.kind === 'memory' || (Array.isArray(item.tags) && item.tags.includes('memory'))))
          .slice(0, limit)
          .map((item) => enrichMemoryItem(item, nowMs));
        return toolText({
          query: q,
          count: memOnly.length,
          staleCount: memOnly.filter((x) => x.stale90d).length,
          notes: memOnly
        });
      }
      const lr = await callApi('GET', `/v1/artifacts?kind=memory&limit=${limit}`, undefined, sessionId);
      if (!lr.ok) return toolText({ status: lr.status, error: lr.data }, true);
      const rawList = Array.isArray(lr.data && lr.data.artifacts) ? lr.data.artifacts : [];
      const notes = rawList.slice(0, limit).map((item) => enrichMemoryItem(item, nowMs));
      return toolText({
        query: '',
        count: notes.length,
        staleCount: notes.filter((x) => x.stale90d).length,
        notes
      });
    } else if (name === 'memory_save') {
      const topic = (args && typeof args.topic === 'string') ? args.topic.trim() : '';
      const fact = (args && typeof args.fact === 'string') ? args.fact.trim() : '';
      const trust = (args && typeof args.trust === 'string') ? args.trust.trim().toLowerCase() : '';
      const source = (args && typeof args.source === 'string') ? args.source.trim() : '';
      if (!topic || !fact || !source) {
        throw Object.assign(new Error("memory_save icin 'topic', 'fact' ve 'source' (string) zorunlu"), { rpcCode: -32602 });
      }
      if (!['user', 'agent', 'web'].includes(trust)) {
        throw Object.assign(new Error("memory_save 'trust' alani user|agent|web olmali"), { rpcCode: -32602 });
      }
      if (hasSensitiveSecret(topic) || hasSensitiveSecret(fact) || hasSensitiveSecret(source)) {
        throw Object.assign(new Error('memory_save reddedildi: sir/API anahtari/Bearer token hafiza notuna yazilamaz'), { rpcCode: -32602 });
      }
      const dateStr = new Date(now()).toISOString().slice(0, 10);
      const extraTags = Array.isArray(args.tags) ? args.tags.map((t) => String(t).trim()).filter(Boolean) : [];
      const tags = [...new Set(['memory', `trust:${trust}`, ...extraTags])];
      const content = [
        `trust: ${trust}`,
        `kaynak: ${source}`,
        `tarih: ${dateStr}`,
        `konu: ${topic}`,
        '---',
        fact
      ].join('\n');
      r = await callApi('POST', '/v1/artifacts', {
        title: `Memory: ${topic}`,
        kind: 'memory',
        tags,
        actor: 'opencode-mcp',
        source: { trust, source, topic, date: dateStr },
        content
      }, sessionId);
    } else if (name === 'artifact_save') {
      const title = (args && typeof args.title === 'string') ? args.title.trim() : '';
      const content = (args && typeof args.content === 'string') ? args.content : '';
      if (!title || !content.trim()) {
        throw Object.assign(new Error("artifact_save icin 'title' ve 'content' (string) zorunlu"), { rpcCode: -32602 });
      }
      if (hasSensitiveSecret(content)) {
        throw Object.assign(new Error('artifact_save reddedildi: sir/API anahtari/Bearer token artefakta yazilamaz'), { rpcCode: -32602 });
      }
      const tags = Array.isArray(args.tags) ? args.tags.map((t) => String(t).trim()).filter(Boolean) : [];
      const kind = (args && typeof args.kind === 'string' && args.kind.trim()) ? args.kind.trim() : 'note';
      const actor = (args && typeof args.actor === 'string' && args.actor.trim()) ? args.actor.trim() : 'opencode-mcp';
      r = await callApi('POST', '/v1/artifacts', { title, content, kind, tags, actor }, sessionId);
    } else if (name === 'artifact_get') {
      const id = (args && typeof args.id === 'string') ? args.id.trim() : '';
      if (!id) {
        throw Object.assign(new Error("artifact_get icin 'id' (string) zorunlu"), { rpcCode: -32602 });
      }
      r = await callApi('GET', '/v1/artifacts/' + encodeURIComponent(id), undefined, sessionId);
    } else if (name === 'desktop_lock') {
      const action = (args && typeof args.action === 'string') ? args.action.trim().toLowerCase() : '';
      if (!['status', 'acquire', 'heartbeat', 'release'].includes(action)) {
        throw Object.assign(new Error("desktop_lock 'action' alani status|acquire|heartbeat|release olmali"), { rpcCode: -32602 });
      }
      if (action === 'status') {
        r = await callApi('GET', '/v1/desktop-lock', undefined, sessionId);
      } else {
        const owner = (args && typeof args.owner === 'string' && args.owner.trim())
          ? args.owner.trim()
          : (sessionId ? `opencode:${sessionId}` : 'opencode:session');
        if (action === 'acquire' || action === 'heartbeat') {
          const ttlSec = (args && Number.isInteger(args.ttlSec)) ? Math.min(1800, Math.max(10, args.ttlSec)) : 180;
          r = await callApi('POST', '/v1/desktop-lock', { owner, ttlSec }, sessionId);
          if (r.status === 409) {
            return toolText({ acquired: false, conflict: true, ownerRequested: owner, ...(typeof r.data === 'object' ? r.data : { detail: r.data }) });
          }
          if (r.ok) {
            return toolText({ acquired: true, action, owner, ...(typeof r.data === 'object' ? r.data : {}) });
          }
        } else {
          r = await callApi('DELETE', '/v1/desktop-lock', { owner }, sessionId);
          if (r.status === 409) {
            return toolText({ released: false, conflict: true, ownerRequested: owner, ...(typeof r.data === 'object' ? r.data : { detail: r.data }) });
          }
        }
      }
    } else if (name === 'fleet_status') {
      r = await callApi('GET', '/v1/fleet', undefined, sessionId);
    } else if (name === 'guardian_events') {
      const tail = args && args.tail != null ? Math.min(200, Math.max(0, Math.floor(Number(args.tail) || 0))) : 30;
      r = await callApi('GET', `/v1/guardian?tail=${tail}`, undefined, sessionId);
    } else {
      throw Object.assign(new Error('bilinmeyen arac: ' + name), { rpcCode: -32602 });
    }
    if (!r.ok) return toolText({ status: r.status, error: r.data }, true);
    return toolText(r.data);
  }

  async function handle(msg) {
    const isNotification = !msg || typeof msg !== 'object' || msg.id === undefined || msg.id === null;
    const id = msg && typeof msg === 'object' ? msg.id : null;
    const method = msg && typeof msg === 'object' ? msg.method : undefined;
    if (typeof method !== 'string') {
      return isNotification ? null : rpcError(id, -32600, 'gecersiz JSON-RPC istegi: method yok');
    }
    if (isNotification || method.startsWith('notifications/')) return null;

    try {
      if (method === 'initialize') {
        const requested = msg.params && typeof msg.params === 'object' ? msg.params.protocolVersion : '';
        return rpcResult(id, {
          protocolVersion: negotiateProtocolVersion(requested),
          capabilities: { tools: { listChanged: false }, tasks: {} },
          serverInfo: MCP_SERVER_INFO,
          instructions: MCP_SERVER_INSTRUCTIONS
        });
      }
      if (method === 'ping') return rpcResult(id, {});
      if (method === 'tools/list') return rpcResult(id, { tools: MCP_TOOLS });
      if (method === 'tools/call') {
        const params = (msg.params && typeof msg.params === 'object') ? msg.params : {};
        const result = await callTool(params.name, params.arguments || {}, params);
        return rpcResult(id, result);
      }
      return rpcError(id, -32601, 'yontem bulunamadi: ' + method);
    } catch (err) {
      if (err && err.rpcCode) return rpcError(id, err.rpcCode, err.message);
      if (method === 'tools/call') {
        return rpcResult(id, toolText('agentd erisilemedi: ' + (err && err.message ? err.message : String(err)), true));
      }
      return rpcError(id, -32603, 'dahili hata: ' + (err && err.message ? err.message : String(err)));
    }
  }

  return handle;
}

export async function startStdioServer({
  baseUrl = DEFAULT_AGENTD_URL, token = '', readToken = '', adminToken = '',
  input = process.stdin, output = process.stdout, fetchFn = null, log = null, now = () => Date.now()
} = {}) {
  const handle = createMcpHandler({ baseUrl, token, readToken, adminToken, fetchFn, now });
  let outputBroken = false;
  if (output && typeof output.on === 'function') {
    output.on('error', () => { outputBroken = true; });
  }
  const write = (obj) => {
    if (outputBroken) return;
    try { output.write(JSON.stringify(obj) + '\n'); } catch { outputBroken = true; }
  };
  const rl = readline.createInterface({ input, terminal: false });
  let chain = Promise.resolve();
  rl.on('line', (line) => {
    const raw = String(line || '').trim();
    if (!raw) return;
    chain = chain.then(async () => {
      let msg;
      try {
        msg = JSON.parse(raw);
      } catch {
        write(rpcError(null, -32700, 'parse error: gecersiz JSON'));
        return;
      }
      try {
        const res = await handle(msg);
        if (res) write(res);
      } catch (err) {
        if (log) log('[ajan-mcp] hata: ' + (err && err.message ? err.message : String(err)));
        if (msg && typeof msg === 'object' && msg.id !== undefined && msg.id !== null) {
          write(rpcError(msg.id, -32603, 'dahili hata'));
        }
      }
    });
  });
  await new Promise((resolve) => { rl.on('close', resolve); });
  await chain;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const baseUrl = resolveMcpBaseUrl(process.env);
  const { readToken, adminToken } = await resolveMcpTokens();
  const mode = adminToken ? (readToken && readToken !== adminToken ? 'admin+read' : 'admin') : (readToken ? 'read' : 'yok');
  console.error(`[ajan-mcp] stdio sunucusu basladi v${KIT_VERSION} (agentd: ${baseUrl}, token: ${mode})`);
  await startStdioServer({ baseUrl, readToken, adminToken });
}
