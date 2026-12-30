// E6 / T11: Log, audit, hata mesaji ve webhook gecmisi icin sifir bagimlilikli sir maskeleme.
// Bilerek hafif ve hassastir: gercek operasyonel hata metinlerini (ECONNREFUSED, 401 unauthorized vb.)
// bozmadan yalnizca token/anahtar/DPAPI/URL kimlik bilgilerini [REDACTED] ile maskeler.

const REDACTED = '[REDACTED]';

const SENSITIVE_QUERY_KEYS = new Set([
  'token', 'access_token', 'auth', 'authorization', 'api_key', 'apikey',
  'key', 'secret', 'password', 'passwd', 'pwd', 'sig', 'signature', 'webhook_secret'
]);

const SENSITIVE_OBJECT_KEYS = /^(authorization|api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|passwd|control[_-]?token|agent[_-]?token|openrouter[_-]?key|x-api-key|x-ajan-signature)$/i;

export function redactString(input) {
  if (typeof input !== 'string' || !input) return input;
  let out = input;
  // Authorization: Bearer <token> veya Basic <b64>
  out = out.replace(/\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}/gi, '$1 ' + REDACTED);
  // Yaygin saglayici API anahtari onekleri (OpenRouter, OpenAI, Anthropic, Tavily, Firecrawl, Perplexity, Slack, GitHub, AWS)
  out = out.replace(/\b(?:sk-or-v1-[A-Za-z0-9_-]{8,}|sk-ant-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{16,}|tvly-(?:dev-|prod-)?[A-Za-z0-9_-]{12,}|fc-[A-Za-z0-9_-]{16,}|pplx-[A-Za-z0-9_-]{16,}|xox[baprs]-[A-Za-z0-9-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})\b/g, REDACTED);
  // DPAPI hex blogu (200+ karakterlik 01000000... dizisi)
  out = out.replace(/\b01000000[0-9a-fA-F]{192,}\b/g, '[REDACTED_DPAPI]');
  // Telegram bot URL yolu (/bot123456:ABC.../)
  out = out.replace(/(\/bot)\d{5,}:[A-Za-z0-9_-]{16,}/gi, '$1' + REDACTED);
  // URL icindeki user:pass@ bilgisi
  out = out.replace(/(https?:\/\/)([^/\s:@]+):([^/\s@]+)@/gi, '$1$2:' + REDACTED + '@');
  // key=value veya "api_key": "..." biciminde acik sir atamalari
  out = out.replace(/\b((?:openrouter|exa|tavily|firecrawl|perplexity|parallel|tinyfish|ajan|opencode)_[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)|(?:api[_-]?key|access[_-]?token|webhook[_-]?secret|password))\s*([:=])\s*(["']?)[^\s"',;}{]{8,}\3/gi, '$1$2$3' + REDACTED + '$3');
  return out;
}

export function redactUrl(rawUrl) {
  if (typeof rawUrl !== 'string' || !rawUrl) return rawUrl;
  try {
    const u = new URL(rawUrl);
    if (u.password) u.password = REDACTED;
    if (u.username && !u.password && u.username.length >= 16) u.username = REDACTED;
    if (/\/bot\d{5,}:[A-Za-z0-9_-]{16,}/i.test(u.pathname)) {
      u.pathname = u.pathname.replace(/(\/bot)\d{5,}:[A-Za-z0-9_-]{16,}/gi, '$1' + REDACTED);
    }
    for (const k of [...u.searchParams.keys()]) {
      if (SENSITIVE_QUERY_KEYS.has(k.toLowerCase())) {
        u.searchParams.set(k, REDACTED);
      }
    }
    return u.toString();
  } catch {
    return redactString(rawUrl);
  }
}

export function redactValue(value, { maxDepth = 8 } = {}) {
  const seen = new WeakSet();
  function walk(node, depth) {
    if (node == null) return node;
    const t = typeof node;
    if (t === 'string') return redactString(node);
    if (t !== 'object') return node;
    if (node instanceof Date) return node.toISOString();
    if (node instanceof Error) return { name: node.name, message: redactString(node.message) };
    if (depth >= maxDepth) return '[Truncated]';
    if (seen.has(node)) return '[Circular]';
    seen.add(node);
    if (Array.isArray(node)) return node.map((item) => walk(item, depth + 1));
    const out = {};
    for (const [k, v] of Object.entries(node)) {
      if (SENSITIVE_OBJECT_KEYS.test(k) && typeof v === 'string' && v.trim()) {
        out[k] = REDACTED;
      } else if (k === 'url' && typeof v === 'string') {
        out[k] = redactUrl(v);
      } else {
        out[k] = walk(v, depth + 1);
      }
    }
    return out;
  }
  return walk(value, 0);
}
