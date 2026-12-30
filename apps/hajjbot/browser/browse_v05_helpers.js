// HajjBot v3.6 — OpenCode Browse 0.5.1 Yerel Yetenek Entegrasyon Kutuphanesi (Round 8 Gorev 3)
// Resmi OpenCode Browse 0.5.1 (opencode.ai/browse, browse.exe CLI/MCP) yeteneklerini HajjBot
// akislarina (join, bridge, create_groups, wa_lists, screenshot) standart olarak baglar:
//   1) Named Persistent Tab ID ('wa-join', keepOpen:true, keepVisible:true, allowedOrigins)
//   2) Native Compact / Scoped / Delta Snapshot ({ within, interactive, delta, find, maxItems }) -> -%80-95 token
//   3) CDP Trusted Fill (browse.fill: React/Lexical placeholder cakismasini ve kapali-alan hatasini cozer)
//   4) Native Human Handoff (browse.handoff: QR/2FA/telefon-kodu girisinde temiz duraklatma + sistem bildirimi)
//   5) WebMCP Kesif & Cagri (browse.webmcp: navigator.modelContext sunan sitelerde sifir-tiklama arac cagrisi)
//   6) Gorsel Fark Dogrulamasi (browse.screenshot_diff: aksiyonun sayfayi degistirdigini piksel duzeyinde kanitlar)
//   7) Browse Ayar Uyumu (window=current, grouping=shared, groupCollapse=off, idleMinutes=10, muteTabs=on, handoffNotifications=always)
// KALICI KULLANICI KURALI: Bu modulde ASLA URL navigasyonu veya WA sekmesi yenileme/acma bulunmaz!

const BROWSE_RECOMMENDED_SETTINGS = Object.freeze({
  window: "current",
  grouping: "shared",
  groupCollapse: "off",
  idleMinutes: 10,
  muteTabs: "on",
  handoffNotifications: "always",
});

const WA_JOIN_TAB_CONTRACT = Object.freeze({
  id: "wa-join",
  group: "wa-join",
  keepOpen: true,
  keepVisible: true,
  allowedOrigins: ["https://web.whatsapp.com", "https://chat.whatsapp.com"],
  url: "https://web.whatsapp.com/",
});

function resolveWaJoinTab(tabsPayload) {
  const arr = Array.isArray(tabsPayload)
    ? tabsPayload
    : (tabsPayload && Array.isArray(tabsPayload.tabs) ? tabsPayload.tabs : []);
  const waTabs = arr.filter(function (t) {
    return t && String(t.url || "").indexOf("web.whatsapp.com") >= 0;
  });
  // Oncelik: (1) Browse 0.5.1 named id='wa-join', (2) group='wa-join', (3) kullanicinin odunc verdigi (lent=true), (4) herhangi WA sekmesi
  const hit =
    waTabs.find(function (t) { return t.id === "wa-join"; }) ||
    waTabs.find(function (t) { return t.group === "wa-join"; }) ||
    waTabs.find(function (t) { return t.lent === true; }) ||
    waTabs[0] ||
    null;
  if (!hit) {
    return {
      found: false,
      tab: null,
      handle: null,
      duplicate_wa_tabs_count: 0,
      reason: "wa_join_tab_missing",
    };
  }
  return {
    found: true,
    tab: hit.tab,
    handle: hit.id || hit.tab,
    named_id: hit.id || null,
    group: hit.group || null,
    window: hit.window || null,
    lent: Boolean(hit.lent),
    busy: Boolean(hit.busy),
    keepOpen: Boolean(hit.keepOpen),
    handoff: hit.handoff || null,
    url: String(hit.url || ""),
    title: String(hit.title || ""),
    duplicate_wa_tabs_count: Math.max(0, waTabs.length - 1),
  };
}

function buildCompactSnapshotArgs(tab, opts) {
  const o = opts || {};
  const args = {
    tab: tab,
    compact: o.compact !== false,
    maxItems: Math.max(10, Math.min(200, Number(o.maxItems || 60))),
  };
  if (o.within) args.within = String(o.within);
  if (o.interactive) args.interactive = true;
  if (o.delta) args.delta = true;
  if (o.diff) args.diff = true;
  if (o.find) args.find = String(o.find);
  if (o.mode) args.mode = String(o.mode);
  if (o.timeout) args.timeout = Number(o.timeout);
  return args;
}

async function compactSnapshot(tools, tab, opts) {
  if (!tools || !tools.browse || typeof tools.browse.snapshot !== "function") {
    return { ok: false, error: "browse_snapshot_unavailable", text: "" };
  }
  const args = buildCompactSnapshotArgs(tab, opts);
  try {
    const res = await tools.browse.snapshot(args);
    const txt = typeof res === "string" ? res : JSON.stringify(res || {});
    return { ok: true, args: args, text: txt, chars: txt.length, raw: res };
  } catch (e) {
    return { ok: false, args: args, error: String(e).slice(0, 160), text: "" };
  }
}

async function safeTrustedFill(tools, tab, opts) {
  // CDP trusted input (browse.fill): React/Lexical contenteditable placeholder cakismasini ve kapali-alan hatasini cozer
  const o = opts || {};
  if (tools && tools.browse && typeof tools.browse.fill === "function") {
    const fillArgs = { tab: tab, value: String(o.value || "") };
    if (o.ref) fillArgs.ref = String(o.ref);
    else if (o.selector) fillArgs.selector = String(o.selector);
    if (o.submit) fillArgs.submit = true;
    if (o.force) fillArgs.force = true;
    try {
      const r = await tools.browse.fill(fillArgs);
      return { ok: true, method: "browse_fill_trusted", result: r };
    } catch (e) {
      if (o.noFallback) {
        return { ok: false, method: "browse_fill_trusted", error: String(e).slice(0, 160) };
      }
    }
  }
  // Yedek: tek-sefer insertText (asla browse.type karakter-karakter degil!)
  if (tools && tools.browse && typeof tools.browse.eval === "function" && o.selector) {
    const expr =
      "(() => { const el=document.querySelector(" + JSON.stringify(String(o.selector)) + ");" +
      " if(!el) return JSON.stringify({ok:false,reason:'not_found'});" +
      " el.focus(); document.execCommand('selectAll', false, null); document.execCommand('insertText', false, " +
      JSON.stringify(String(o.value || "")) + ");" +
      " el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText'}));" +
      " return JSON.stringify({ok:true,len:(el.innerText||el.value||'').length}); })()";
    try {
      const r2 = await tools.browse.eval({ tab: tab, expression: expr });
      return { ok: true, method: "eval_insertText_fallback", result: r2 };
    } catch (e2) {
      return { ok: false, method: "eval_insertText_fallback", error: String(e2).slice(0, 160) };
    }
  }
  return { ok: false, method: "none", error: "fill_and_eval_unavailable" };
}

async function requestHumanHandoff(tools, tab, message, opts) {
  const o = opts || {};
  if (!tools || !tools.browse || typeof tools.browse.handoff !== "function") {
    return { ok: false, supported: false, reason: "browse_handoff_unavailable" };
  }
  try {
    const res = await tools.browse.handoff({
      tab: tab,
      message: String(message || "WhatsApp oturum girisini (telefon kodu veya QR) tamamlayip Continue tusuna basin."),
      timeoutSeconds: Number(o.timeoutSeconds || 600),
      wait: o.wait !== false,
    });
    return { ok: true, supported: true, outcome: (res && res.outcome) || "started", result: res };
  } catch (e) {
    return { ok: false, supported: true, error: String(e).slice(0, 160) };
  }
}

async function probeWebMcpTools(tools, tab) {
  if (!tools || !tools.browse || typeof tools.browse.webmcp !== "function") {
    return { ok: false, available: false, tools: [], reason: "browse_webmcp_unavailable" };
  }
  try {
    const res = await tools.browse.webmcp({ tab: tab, action: "list", timeout: 4000 });
    return {
      ok: true,
      available: Boolean(res && res.available),
      tools: (res && Array.isArray(res.tools)) ? res.tools : [],
    };
  } catch (e) {
    return { ok: false, available: false, tools: [], error: String(e).slice(0, 140) };
  }
}

async function checkVisualDiff(tools, tab, baselinePath, opts) {
  const o = opts || {};
  if (!tools || !tools.browse || typeof tools.browse.screenshot_diff !== "function") {
    return { ok: false, supported: false, reason: "browse_screenshot_diff_unavailable" };
  }
  const args = {
    tab: tab,
    baseline: String(baselinePath),
    threshold: typeof o.threshold === "number" ? o.threshold : 0.1,
  };
  if (o.diffPath) args.diffPath = String(o.diffPath);
  if (o.currentPath) args.currentPath = String(o.currentPath);
  if (o.selector) args.selector = String(o.selector);
  try {
    const res = await tools.browse.screenshot_diff(args);
    return { ok: true, supported: true, result: res };
  } catch (e) {
    return { ok: false, supported: true, error: String(e).slice(0, 160) };
  }
}

function checkBrowseSettingsCompliance(settingsPayload) {
  const raw = (settingsPayload && settingsPayload.settings) || settingsPayload || {};
  const drifts = [];
  for (const key of Object.keys(BROWSE_RECOMMENDED_SETTINGS)) {
    const expected = BROWSE_RECOMMENDED_SETTINGS[key];
    const node = raw[key];
    const actual = (node && typeof node === "object") ? (node.effective !== undefined ? node.effective : node.value) : node;
    if (actual !== expected) {
      drifts.push({ key: key, expected: expected, actual: actual });
    }
  }
  return {
    ok: drifts.length === 0,
    recommended: BROWSE_RECOMMENDED_SETTINGS,
    drifts: drifts,
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    BROWSE_RECOMMENDED_SETTINGS,
    WA_JOIN_TAB_CONTRACT,
    resolveWaJoinTab,
    buildCompactSnapshotArgs,
    compactSnapshot,
    safeTrustedFill,
    requestHumanHandoff,
    probeWebMcpTools,
    checkVisualDiff,
    checkBrowseSettingsCompliance,
  };
}
