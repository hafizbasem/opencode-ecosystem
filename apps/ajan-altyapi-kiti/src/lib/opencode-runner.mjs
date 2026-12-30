// OpenCode CLI `opencode run --format json` (Aralik 2026 NDJSON) arguman uretici ve cikti cozumleyici.
// Yapisal NDJSON akisindan oturum kimligi (sessionId), model, token kullanimi ve arac cagri ozetini
// cikarir; NDJSON olmayan (duz metin / eski CLI / stub) ciktilarda guvenle ham metne duser.

export function buildOpenCodeRunArgs({ agent = 'operator', prompt, format = 'json', attachUrl = null, serverUrl = null, sessionId = null, files = [] } = {}) {
  const args = ['run'];
  if (format === 'json') args.push('--format', 'json');
  if (agent) args.push('--agent', String(agent));
  if (attachUrl) args.push('--attach', String(attachUrl));
  else if (serverUrl) args.push('--server', String(serverUrl));
  if (sessionId) args.push('--session', String(sessionId));
  if (Array.isArray(files)) {
    for (const f of files) {
      if (typeof f === 'string' && f.trim()) args.push('--file', f.trim());
    }
  }
  args.push(String(prompt ?? ''));
  return args;
}

// Sifre ASLA CLI argumanina (argv) yazilmaz; yalniz cocuk surec env'inde tasinir.
export function buildOpenCodeRunEnv(baseEnv = process.env, { password = '', jobOwner = '' } = {}) {
  const env = { ...baseEnv };
  const pw = typeof password === 'string' ? password.trim() : '';
  if (pw) {
    env.OPENCODE_PASSWORD = pw;
    env.OPENCODE_SERVER_PASSWORD = pw;
  }
  const owner = typeof jobOwner === 'string' ? jobOwner.trim() : '';
  if (owner) env.AJAN_JOB_OWNER = owner;
  return env;
}

export function isAttachFallbackError(err) {
  const msg = String(err && err.message ? err.message : err || '').toLowerCase();
  return /unknown (option|flag).*--(attach|server)|unrecognized.*--(attach|server)|showhelp|help requested|econnrefused|connection refused|failed to connect/.test(msg);
}

function pickString(...vals) {
  for (const v of vals) {
    if (typeof v === 'string' && v.trim()) return v.trim();
  }
  return null;
}

function addUsage(acc, raw) {
  if (!raw || typeof raw !== 'object') return acc;
  const input = Number(raw.input ?? raw.prompt_tokens ?? raw.input_tokens ?? 0);
  const output = Number(raw.output ?? raw.completion_tokens ?? raw.output_tokens ?? 0);
  const reasoning = Number(raw.reasoning ?? raw.reasoning_tokens ?? (raw.completion_tokens_details && raw.completion_tokens_details.reasoning_tokens) ?? 0);
  const cacheRead = Number((raw.cache && raw.cache.read) ?? raw.cache_read_input_tokens ?? 0);
  const cacheWrite = Number((raw.cache && raw.cache.write) ?? raw.cache_creation_input_tokens ?? 0);
  if (![input, output, reasoning, cacheRead, cacheWrite].some((n) => Number.isFinite(n) && n > 0)) return acc;
  const out = acc || { input: 0, output: 0, reasoning: 0, cacheRead: 0, cacheWrite: 0, total: 0 };
  if (Number.isFinite(input) && input > 0) out.input += input;
  if (Number.isFinite(output) && output > 0) out.output += output;
  if (Number.isFinite(reasoning) && reasoning > 0) out.reasoning += reasoning;
  if (Number.isFinite(cacheRead) && cacheRead > 0) out.cacheRead += cacheRead;
  if (Number.isFinite(cacheWrite) && cacheWrite > 0) out.cacheWrite += cacheWrite;
  out.total = out.input + out.output + out.reasoning;
  return out;
}

export function parseOpenCodeOutput(rawStdout) {
  const raw = String(rawStdout ?? '');
  const lines = raw.split(/\r?\n/);
  let jsonEvents = 0;
  let sessionId = null;
  let model = null;
  let usage = null;
  let toolCount = 0;
  const toolNames = [];
  const textParts = [];
  let explicitResultText = null;
  let errorMessage = null;

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || !trimmed.startsWith('{') || !trimmed.endsWith('}')) continue;
    let ev;
    try {
      ev = JSON.parse(trimmed);
    } catch {
      continue;
    }
    if (!ev || typeof ev !== 'object' || Array.isArray(ev)) continue;
    jsonEvents++;

    const part = (ev.part && typeof ev.part === 'object') ? ev.part : null;
    const props = (ev.properties && typeof ev.properties === 'object') ? ev.properties : null;
    const info = (props && props.info && typeof props.info === 'object') ? props.info : null;
    const type = String(ev.type || (part && part.type) || '').toLowerCase();

    if (!sessionId) {
      sessionId = pickString(
        ev.sessionID, ev.sessionId, ev.session_id,
        part && (part.sessionID || part.sessionId),
        props && (props.sessionID || props.sessionId),
        info && (info.sessionID || info.id),
        ev.session && ev.session.id
      );
    }
    const evModel = pickString(
      ev.model, ev.modelID, ev.modelId,
      part && (part.model || part.modelID),
      info && (info.modelID || info.model),
      ev.message && (ev.message.modelID || ev.message.model)
    );
    if (evModel) model = evModel;

    usage = addUsage(usage, ev.tokens || ev.usage || (part && (part.tokens || part.usage)) || (info && info.tokens));

    if (type === 'tool_use' || type === 'tool' || type === 'tool_call' || (part && part.type === 'tool')) {
      toolCount++;
      const tName = pickString(part && (part.tool || part.name), ev.tool, ev.name);
      if (tName && !toolNames.includes(tName)) toolNames.push(tName);
      continue;
    }

    if (type === 'error' || ev.error) {
      const eObj = ev.error;
      const msg = pickString(
        typeof eObj === 'string' ? eObj : null,
        eObj && eObj.message,
        eObj && eObj.data && eObj.data.message,
        ev.message
      );
      if (msg) errorMessage = msg;
      continue;
    }

    if (type === 'text' || type === 'text_delta' || (part && part.type === 'text')) {
      const txt = typeof (part && part.text) === 'string'
        ? part.text
        : (typeof ev.text === 'string' ? ev.text : (typeof ev.delta === 'string' ? ev.delta : ''));
      if (txt) textParts.push(txt);
      continue;
    }

    if (type === 'result' || type === 'final' || type === 'assistant') {
      const txt = pickString(
        typeof ev.result === 'string' ? ev.result : null,
        typeof ev.text === 'string' ? ev.text : null,
        typeof ev.content === 'string' ? ev.content : null
      );
      if (txt) explicitResultText = txt;
    }
  }

  if (jsonEvents === 0) {
    return {
      structured: false,
      text: raw.trim(),
      sessionId: null,
      model: null,
      usage: null,
      toolCount: 0,
      toolNames: [],
      error: null,
      events: 0
    };
  }

  const joined = textParts.join('').trim();
  const text = joined || explicitResultText || '';
  return {
    structured: true,
    text,
    sessionId,
    model,
    usage,
    toolCount,
    toolNames,
    error: errorMessage,
    events: jsonEvents
  };
}
