// HajjBot Round-20 (v2.31.0) — Ileri Seviye 4-Motorlu Chrome Web Arastirma Motoru (research_google.js v3 — D8)
// - D8-G1: Zengin sonuc cikarici (title + url + snippet + canonicalUrl + inviteCodes -> FTS5 beslemesi!)
// - D8-G2: Motor-ozgu akilli DOM hazirlik bekleyicisi (waitReadySmart: DDG / Brave / Bing / Google)
// - D8-G3: 429/CAPTCHA yakalandiginda ayni sorguyu aninda sonraki saglikli motora otomatik devretme (failover!)
// - D8-E2: try/finally ile yalniz arastirma sekmesi kapanis garantisi (WA sekmesine ASLA dokunulmaz!)
// Kullanim: QUERIES dizisini [{id, query, engine?, url?}] ile doldurun.
const TAB = "research"; // browser/tabs.md -> group: wa-research, keepOpen:false
const ENGINE_ORDER = ["duckduckgo", "brave", "bing", "google"];
const QUERIES = [
  // { id: "tr-hac-00", query: "turkiye hac umre whatsapp grubu 2027" },
];

function buildEngineUrl(engine, query, lang = "tr") {
  const q = encodeURIComponent(String(query || "").trim());
  if (engine === "duckduckgo") return `https://html.duckduckgo.com/html/?q=${q}`;
  if (engine === "brave") return `https://search.brave.com/search?q=${q}&source=web`;
  if (engine === "bing") return `https://www.bing.com/search?q=${q}&setlang=${lang}`;
  return `https://www.google.com/search?q=${q}&num=30&hl=${lang}`;
}

async function waitReadySmart(engine, timeoutMs = 450) {
  const selMap = {
    duckduckgo: "a.result__a",
    brave: ".snippet",
    bing: "li.b_algo",
    google: "#search",
  };
  try {
    await tools.browse.wait_for({ tab: TAB, selector: selMap[engine] || "a[href]", timeout: timeoutMs });
  } catch (_) {}
}

const EXPR = `(() => {
  const html = document.documentElement.innerHTML || "";
  const codes = new Set();
  const results = [];
  const seenUrl = new Set();
  const cleanUrl = (raw) => {
    try {
      const u = new URL(raw);
      for (const k of ["utm_source","utm_medium","utm_campaign","utm_term","utm_content","fbclid","gclid","ref","si"]) u.searchParams.delete(k);
      return u.toString().split("#")[0];
    } catch (_) { return raw.split("#")[0]; }
  };
  for (const a of document.querySelectorAll("a[href]")) {
    let h = a.href || "";
    const m0 = h.match(/[?&](?:u|uddg)=([^&]+)/);
    if (m0) { try { h = decodeURIComponent(m0[1]); } catch (_) {} }
    const m = h.match(/chat\\.whatsapp\\.com\\/([A-Za-z0-9]{15,24})/);
    if (m) codes.add(m[1]);
    if (h.startsWith("http") && !/(google\\.com\\/search|duckduckgo\\.com\\/y\\.js|bing\\.com\\/ck)/i.test(h)) {
      const cu = cleanUrl(h);
      const title = (a.innerText || a.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 140);
      if (title.length >= 6 && !seenUrl.has(cu) && results.length < 20) {
        seenUrl.add(cu);
        const parent = a.closest("article, li, .result, .snippet, div") || a.parentElement;
        const snippet = ((parent && parent.innerText) || "").replace(/\\s+/g, " ").trim().slice(0, 220);
        results.push({ title, url: cu, snippet });
      }
    }
  }
  for (const m of html.matchAll(/chat\\.whatsapp\\.com(?:%2F|\\\\\\/|\\/)([A-Za-z0-9]{15,24})/g)) codes.add(m[1]);
  const t = document.body.innerText || "";
  const low = t.toLowerCase();
  const captcha = /unusual traffic|not a robot|verify you are human|captcha|sorry\\/index/i.test(low) || location.href.includes("/sorry/");
  const rate429 = low.includes("too many requests") || low.includes("429");
  return JSON.stringify({ codes: [...codes], results, captcha, rate429, len: t.length, host: location.hostname });
})()`;

const out = [];
const blockedEngines = new Set();
try {
  for (const q of QUERIES) {
    const startEng = (q.engine || "duckduckgo").toLowerCase();
    const chain = [startEng, ...ENGINE_ORDER.filter((e) => e !== startEng)];
    let settled = false;
    for (const eng of chain) {
      if (blockedEngines.has(eng)) continue;
      const targetUrl = (eng === startEng && q.url) ? q.url : buildEngineUrl(eng, q.query || q.id);
      const t0 = Date.now();
      try {
        await tools.browse.navigate({ tab: TAB, url: targetUrl, waitUntil: "domcontentloaded", timeout: 22000 });
      } catch (_) {
        out.push({ id: q.id, engine: eng, err: "NAV", codes: [], results: [], ms: Date.now() - t0 });
        continue;
      }
      await waitReadySmart(eng, 450);
      let o = {};
      try {
        const r = await tools.browse.eval({ tab: TAB, expression: EXPR });
        o = JSON.parse(r.value || "{}");
      } catch (_) {}
      if (o.captcha || o.rate429) {
        blockedEngines.add(eng);
        continue; // D8-G3: Otomatik sonraki saglikli motora devret!
      }
      out.push({
        id: q.id,
        engine: eng,
        host: o.host || "",
        codes: (o.codes || []).slice(0, 25),
        results: (o.results || []).slice(0, 15),
        captcha: false,
        rate429: false,
        len: o.len || 0,
        ms: Date.now() - t0,
      });
      settled = true;
      break;
    }
    if (!settled) {
      out.push({ id: q.id, engine: "exhausted", skipped: "all_engines_cooling", codes: [], results: [] });
    }
  }
} finally {
  // D8-E2: Arastirma sekmesini kapatma garantisi (wa-join sekmesine dokunulmaz!)
  try {
    if (tools && tools.browse && typeof tools.browse.close === "function") {
      await tools.browse.close({ tab: TAB });
    }
  } catch (_) {}
}
return out;
