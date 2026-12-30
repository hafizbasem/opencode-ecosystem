// OpenRouter yedek zekâ istemcisi - sıfır bağımlılık (Node 20+ fetch + SSE).
// Öncelik: OpenCode Go / uygulamanın kendi modeli. Bu istemci yalnızca OpenCode erişilemediğinde
// (iş yedeği, /v1/ask, ajanctl ask) devreye girer. Model: meta/muse-ember-1.1 (reasoning effort: max).
import { redactString } from './redact.mjs';

export function createOpenRouterClient(options = {}) {
  const cfg = {
    apiKey: options.apiKey || '',
    baseUrl: (options.baseUrl || 'https://openrouter.ai/api/v1').replace(/\/+$/, ''),
    model: options.model || 'meta/muse-ember-1.1',
    providerOnly: Array.isArray(options.providerOnly) ? options.providerOnly.filter(Boolean) : ['google-vertex/global'],
    allowFallbacks: options.allowFallbacks === true,
    reasoningEffort: options.reasoningEffort || 'max',
    defaultMaxTokens: Number(options.maxTokens || 8192),
    defaultTemperature: options.temperature != null ? Number(options.temperature) : 0.2,
    timeoutMs: Number(options.timeoutMs || 90000),
    appTitle: options.appTitle || 'Ajan Altyapi Kiti',
    fetchImpl: options.fetchImpl || globalThis.fetch,
    enabled: options.enabled !== false
  };

  function providerRouting() {
    const p = {};
    if (cfg.providerOnly.length) p.only = [...cfg.providerOnly];
    p.allow_fallbacks = cfg.allowFallbacks;
    return p;
  }

  function buildBody({ messages, stream, maxTokens, temperature, model, reasoningEffort, extra }) {
    // Reasoning cevap butcesini paylasir; gorunur metin icin en az ~2000 token ayir.
    const budget = Math.max(2000, Number(maxTokens || cfg.defaultMaxTokens));
    const body = {
      model: model || cfg.model,
      messages,
      stream: !!stream,
      max_completion_tokens: budget,
      temperature: temperature != null ? Number(temperature) : cfg.defaultTemperature,
      provider: providerRouting()
    };
    const effort = reasoningEffort || cfg.reasoningEffort;
    if (effort) body.reasoning = { effort };
    if (extra && typeof extra === 'object') Object.assign(body, extra);
    return body;
  }

  function headers(stream) {
    return {
      authorization: 'Bearer ' + cfg.apiKey,
      'content-type': 'application/json',
      accept: stream ? 'text/event-stream' : 'application/json',
      'x-title': cfg.appTitle
    };
  }

  async function request(body, signal, stream = false) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), cfg.timeoutMs);
    if (typeof timer.unref === 'function') timer.unref();
    const onAbort = () => ctrl.abort();
    if (signal) {
      if (signal.aborted) ctrl.abort();
      else signal.addEventListener('abort', onAbort, { once: true });
    }
    try {
      return await cfg.fetchImpl(cfg.baseUrl + '/chat/completions', {
        method: 'POST',
        headers: headers(stream),
        body: JSON.stringify(body),
        signal: ctrl.signal
      });
    } finally {
      clearTimeout(timer);
      if (signal) {
        try { signal.removeEventListener('abort', onAbort); } catch { /* yok */ }
      }
    }
  }

  async function readError(res) {
    let msg = 'HTTP ' + res.status;
    try {
      const raw = await res.text();
      if (raw && raw.trim()) {
        try {
          const j = JSON.parse(raw);
          if (j && j.error && j.error.message) msg += ': ' + redactString(String(j.error.message));
          else msg += ': ' + redactString(raw.trim().slice(0, 240));
        } catch {
          msg += ': ' + redactString(raw.trim().slice(0, 240));
        }
      }
    } catch { /* govde okunamadi */ }
    return msg;
  }

  // C4: reasoning modeli bazen finish_reason='length' ile bos icerik doner
  // (butce yalnizca reasoning'e harcanmis). Bu ayri 'truncated' kodu ile firlatilir;
  // otomatik token artirma/retry YAPILMAZ (kullanim artiracak davranis yok).
  function truncatedError(modelName) {
    const err = new Error('OpenRouter truncated: finish_reason=length ve bos icerik (yanit kesildi; maxTokens butcesini kontrol edin)' + (modelName ? ' model=' + modelName : ''));
    err.code = 'truncated';
    err.errorCode = 'truncated';
    err.finishReason = 'length';
    return err;
  }

  function messagesFor({ system, user, messages }) {
    if (Array.isArray(messages) && messages.length) return messages;
    const out = [];
    if (system) out.push({ role: 'system', content: String(system) });
    out.push({ role: 'user', content: String(user ?? '') });
    return out;
  }

  async function chat({ system, user, messages, maxTokens, temperature, model, reasoningEffort, signal } = {}) {
    if (!cfg.enabled) throw new Error('OpenRouter yedegi kapali');
    if (!cfg.apiKey) throw new Error('OPENROUTER_API_KEY tanimli degil');
    const res = await request(buildBody({ messages: messagesFor({ system, user, messages }), stream: false, maxTokens, temperature, model, reasoningEffort }), signal, false);
    if (!res.ok) throw new Error('OpenRouter ' + (await readError(res)));
    const data = await res.json();
    const choice = data && data.choices && data.choices[0];
    const text = (choice && choice.message && choice.message.content) || '';
    const finishReason = choice ? choice.finish_reason || null : null;
    const usedModel = (data && data.model) || model || cfg.model;
    if (finishReason === 'length' && !String(text).trim()) throw truncatedError(usedModel);
    return {
      text,
      model: usedModel,
      usage: (data && data.usage) || null,
      id: (data && data.id) || null,
      finishReason
    };
  }

  async function chatStream({ system, user, messages, maxTokens, temperature, model, reasoningEffort, onDelta, signal } = {}) {
    if (!cfg.enabled) throw new Error('OpenRouter yedegi kapali');
    if (!cfg.apiKey) throw new Error('OPENROUTER_API_KEY tanimli degil');
    const res = await request(buildBody({ messages: messagesFor({ system, user, messages }), stream: true, maxTokens, temperature, model, reasoningEffort }), signal, true);
    if (!res.ok) throw new Error('OpenRouter ' + (await readError(res)));
    let text = '';
    let usage = null;
    let usedModel = model || cfg.model;
    let id = null;
    let finishReason = null;
    const handleLine = (line) => {
      const t = String(line).trim();
      if (!t.startsWith('data:')) return;
      const payload = t.slice(5).trim();
      if (!payload || payload === '[DONE]') return;
      let j;
      try { j = JSON.parse(payload); } catch { return; }
      if (j.model) usedModel = j.model;
      if (j.id) id = j.id;
      const firstChoice = j.choices && j.choices[0];
      if (firstChoice && firstChoice.finish_reason) finishReason = firstChoice.finish_reason;
      const delta = firstChoice && firstChoice.delta && firstChoice.delta.content;
      if (delta) {
        text += delta;
        if (typeof onDelta === 'function') onDelta(delta);
      }
      if (j.usage) usage = j.usage;
    };
    if (res.body && typeof res.body.getReader === 'function') {
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      try {
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let idx;
          while ((idx = buf.indexOf('\n')) >= 0) {
            const line = buf.slice(0, idx);
            buf = buf.slice(idx + 1);
            handleLine(line);
          }
        }
        buf += dec.decode();
        if (buf.trim()) handleLine(buf);
      } finally {
        await reader.cancel().catch(() => {});
      }
    } else {
      const raw = await res.text();
      for (const line of raw.split(/\r?\n/)) handleLine(line);
    }
    if (finishReason === 'length' && !String(text).trim()) throw truncatedError(usedModel);
    return { text, usage, model: usedModel, id, finishReason };
  }

  function status() {
    return {
      enabled: cfg.enabled,
      provider: 'openrouter',
      model: cfg.model,
      baseUrl: cfg.baseUrl,
      providerOnly: cfg.providerOnly,
      allowFallbacks: cfg.allowFallbacks,
      reasoningEffort: cfg.reasoningEffort,
      keyPresent: !!cfg.apiKey,
      maxTokens: cfg.defaultMaxTokens
    };
  }

  return { chat, chatStream, status, hasKey: !!cfg.apiKey, enabled: cfg.enabled, model: cfg.model, reasoningEffort: cfg.reasoningEffort };
}
