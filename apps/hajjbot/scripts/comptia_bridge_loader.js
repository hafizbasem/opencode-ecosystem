// HajjBot v3.6 — Hash'li Kosullu Bridge Yukleyici (Round 5 EK Token Ekonomisi)
// Amac: 41.5 KB comptia_bridge_code.js dosyasinin her 2dk turda LLM sohbet baglamina
// okunup tekrar yazilmasini (%99.8 cache_read, 696.8M tok/gun!) TAMAMEN ORTADAN KALDIRIR.
// - Dosya YALNIZ execute icinde okunur (LLM baglamina 0 bayt kaynak kodu girer!).
// - SHA-256 degismedikce globalThis.__HAJJBOT_BRIDGE_CACHE uzerinden derlenmis fonksiyon tekrar kullanilir.
// - Kalici WA sekme kurali (%100): 0 browse.navigate, 0 yenileme.

const BRIDGE_JS_PATH = "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\scripts\\comptia_bridge_code.js";
const WA_PS1_PATH = "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\scripts\\wa.ps1";

function djb2Hash(s) {
  let h1 = 0xdeadbeef ^ s.length, h2 = 0x41c6ce57 ^ s.length;
  for (let i = 0; i < s.length; i++) {
    const ch = s.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return ((h2 >>> 0).toString(16).padStart(8, "0") + (h1 >>> 0).toString(16).padStart(8, "0"));
}

async function runBridgeCached(tools, input, opts) {
  const o = opts || {};
  const path = o.bridgePath || BRIDGE_JS_PATH;
  const cache = globalThis.__HAJJBOT_BRIDGE_CACHE || (globalThis.__HAJJBOT_BRIDGE_CACHE = {});
  let metaSha = null;

  // 1) Hizli 180 B hash kontrolu (opsiyonel; varsa dosya okumasini bile atlar!)
  if (o.meta && o.meta.sha256) {
    metaSha = String(o.meta.sha256);
  } else if (tools && tools.hajjbot && typeof tools.hajjbot.hajjbot_cli === "function") {
    try {
      const m = await tools.hajjbot.hajjbot_cli({ args: ["comptia", "bridge-meta"] });
      if (m && m.sha256) metaSha = String(m.sha256);
    } catch (e) {}
  }

  let cacheHit = false;
  let fn = null;
  if (metaSha && cache.sha === metaSha && typeof cache.fn === "function") {
    fn = cache.fn;
    cacheHit = true;
  } else {
    const rd = await tools.read({ path: path });
    const src = typeof rd === "string" ? rd : ((rd && (rd.content || rd.text)) || "");
    if (!src) return { ok: false, error: "bridge_source_empty", path: path };
    const localHash = metaSha || djb2Hash(src);
    if (cache.sha === localHash && typeof cache.fn === "function") {
      fn = cache.fn;
      cacheHit = true;
    } else {
      fn = new Function("tools", "input", "return (async () => {\n" + src + "\n})();");
      cache.sha = localHash;
      cache.bytes = src.length;
      cache.fn = fn;
    }
  }

  const res = await fn(tools, input || { now: new Date().toISOString() });
  const st = (res && res.state) || res || {};
  return {
    ok: !(st.errors && st.errors.length),
    cache_hit: cacheHit,
    sha: cache.sha,
    bytes: cache.bytes || 0,
    sent: st.sent || 0,
    new_inbox: st.new_inbox || 0,
    outbox_after: st.outbox_after !== undefined ? st.outbox_after : null,
    skip: st.skip || null,
    errors: Array.isArray(st.errors) ? st.errors.slice(0, 3) : [],
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { BRIDGE_JS_PATH, WA_PS1_PATH, djb2Hash, runBridgeCached };
}
