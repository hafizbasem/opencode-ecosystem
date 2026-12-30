// HajjBot 3.1 — KANONIK KATILIM AKISI (Staging-Only + Eval-Free Snapshot Fallback)
// KALICI KULLANICI KURALI: Hicbir ajan yeni WA sekmesi ACMAZ, mevcut WA sekmesini YENILEMEZ ve accept?code= ile URL navigasyonu YAPMAZ.
// Tum davet linkleri kurulu LINK grubuna yazilip sohbet uzerinden tiklanir; sekme yoksa Koordinator bilgilendirilir.
// Kullanim (Code Mode execute):
//   1. CODES[0] = claim ciktisindaki next_codes[0].code
//   2. RUN_ID   = claim ciktisindaki run_id (opsiyonel; staging mesaji icin)
//   3. HINT     = claim ciktisindaki next_codes[0].name veya hint (opsiyonel)
//   4. MODE     = "staging" (tek izinli yol: LINK sohbeti, ~21sn)
// Cikti: [{code, name, status|action, ms, mode, fallback_used, eval_ok, res, errors, ...}]
//   status: joined | joined_readonly | joined_unknown | requested | skipped_community | expired | rate_limited | already_member
//   action: retry (apply ETME; release --defer <kod> --defer-seconds 900) | login_required
const CODES = ["__CODE_1__"];
const RUN_ID = "__RUN_ID__";
const TOKEN = "__TOKEN__";
const HINT = "__HINT__";
const MODE = "staging"; // KALICI KURAL: yalniz "staging" (LINK sohbeti uzerinden tiklama)
const STAGING_CHAT = "LINK";
const FALLBACK_DIRECT = false; // KALICI KURAL: direct accept?code= navigasyonu YASAK
const STAGING_WAIT_MS = 35000;
const LOAD_WAIT_MS = 160000;
const LEASE_SEC = 420;
const PANEL_CLI_URL = "http://127.0.0.1:8765/api/cli";
const TOK_FILE = "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\data\\web.token";
let TAB = null;
let EVAL_OK = (typeof tools !== "undefined" && tools && tools.browse && typeof tools.browse.eval === "function");
const ERRORS = [];
let LAST_HB_MS = Date.now();

async function panelCliCallJson(argsArr) {
  if (typeof tools === "undefined" || !tools || typeof tools.shell !== "function") return null;
  try {
    const body = JSON.stringify({ args: argsArr });
    const shRes = await tools.shell({
      command: 'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "try { $h=@{}; if (Test-Path \'' + TOK_FILE + '\') { $t=(Get-Content -Raw \'' + TOK_FILE + '\').Trim(); if ($t) { $h[\'X-HajjBot-Token\']=$t } }; $r = Invoke-RestMethod -Method Post -Uri \'' + PANEL_CLI_URL + '\' -Headers $h -ContentType \'application/json\' -TimeoutSec 3 -Body \'' + body.replace(/'/g, "''") + '\'; $r | ConvertTo-Json -Compress -Depth 6 } catch {}"',
      timeout: 5000
    });
    const out = String((shRes && shRes.output) || "");
    const i = out.indexOf("{");
    const j = out.lastIndexOf("}");
    if (i >= 0 && j > i) return JSON.parse(out.slice(i, j + 1));
  } catch (e) {
    logErr("panelCliJson", e);
  }
  return null;
}

async function panelCliCall(argsArr) {
  await panelCliCallJson(argsArr);
}

async function maybeHeartbeat(stage) {
  // A5 + 5c + Round 3 Madde 2: Uzun suren turlarda (60 sn+) hem join ajani hem wa-join tab-lease + sekme sagligini tazele
  const now = Date.now();
  if (now - LAST_HB_MS < 60000) return;
  LAST_HB_MS = now;
  const hbArgs = ["agent", "hb", "join", "--task", "join:" + String(stage || "wait"), "--lease", String(LEASE_SEC)];
  if (TOKEN && TOKEN.indexOf("__") !== 0) { hbArgs.push("--token", TOKEN); }
  await panelCliCall(hbArgs);
  if (TOKEN && TOKEN.indexOf("__") !== 0) {
    const tlArgs = ["tab-lease", "hb", "join", "--token", TOKEN, "--lease", String(LEASE_SEC), "--state", "ok"];
    if (TAB) { tlArgs.push("--tab-id", String(TAB)); }
    await panelCliCall(tlArgs);
  }
}

function logErr(stage, err) {
  const msg = stage + ": " + String(err || "").slice(0, 140);
  if (ERRORS.length < 15) ERRORS.push(msg);
  return msg;
}
function norm(s) { return String(s || "").replace(/\s+/g, " ").trim(); }
function isEvalBroken(err) {
  return /Unknown identifier.*eval|eval is not a function|TypeError.*eval|ReferenceError.*eval/i.test(String(err || ""));
}
async function nap(ms) {
  try { await tools.browse.wait_for({ tab: TAB, text: "__nap_" + Math.random(), timeout: ms }); } catch (e) {}
}

const EVAL_TIMEOUT_MS = 15000; // Round 6 K3: 40sn eval donmasini 15sn ust sinir + navigasyonsuz wake darbesiyle engelle

async function wakeWaTabNoReload() {
  if (!EVAL_OK) return false;
  let timer = null;
  try {
    const p = tools.browse.eval({ tab: TAB, expression: "(() => { try{ window.dispatchEvent(new Event('focus')); const p=document.querySelector('#pane-side'); if(p){ const y=p.scrollTop; p.scrollTop=y+1; p.scrollTop=y; } }catch(e){} return 'W'; })()" });
    if (typeof setTimeout === "function") {
      await Promise.race([
        p,
        new Promise(function (_, rej) { timer = setTimeout(function () { rej(new Error("wake_timeout")); }, 4000); })
      ]);
    } else {
      await p;
    }
    return true;
  } catch (e) { return false; } finally {
    if (timer && typeof clearTimeout === "function") clearTimeout(timer);
  }
}

async function safeEval(expr, stage) {
  if (!EVAL_OK) return { ok: false, evalBroken: true, error: "eval_unavailable" };
  let timer = null;
  try {
    const p = tools.browse.eval({ tab: TAB, expression: expr });
    let r = null;
    if (typeof setTimeout === "function") {
      r = await Promise.race([
        p,
        new Promise(function (_, rej) { timer = setTimeout(function () { rej(new Error("eval_timeout_" + EVAL_TIMEOUT_MS + "ms")); }, EVAL_TIMEOUT_MS); })
      ]);
    } else {
      // Round-21 E1: OpenCode Code-Mode QuickJS sandbox has no global setTimeout/clearTimeout
      r = await p;
    }
    const val = (r && r.value !== undefined) ? r.value : r;
    return { ok: true, value: val };
  } catch (e) {
    if (isEvalBroken(e)) EVAL_OK = false;
    const es = String(e || "");
    if (/eval_timeout_/i.test(es)) {
      await wakeWaTabNoReload();
    }
    logErr(stage || "eval", e);
    return { ok: false, evalBroken: !EVAL_OK, timeout: /eval_timeout_/i.test(es), error: es.slice(0, 140) };
  } finally {
    if (timer && typeof clearTimeout === "function") clearTimeout(timer);
  }
}

async function resolveTab() {
  // KALICI KULLANICI KURALI: Yeni WA sekmesi ASLA acma ve mevcut WA sekmesini ASLA yenileme!
  // Sekme yoksa veya sagliksizsa (blank/newtab) Koordinatoru tab-lease observe ile bilgilendir ve false don.
  try {
    const tl = await tools.browse.tabs({ action: "list" });
    const arr = Array.isArray(tl) ? tl : (tl && tl.tabs ? tl.tabs : []);
    // Round 8: OpenCode Browse 0.5.1 named id='wa-join' oncelikli, sonra group='wa-join', sonra lent/WA URL
    const wt = arr.find(function (x) { return x && x.id === "wa-join" && typeof x.url === "string" && x.url.indexOf("web.whatsapp.com") >= 0; })
            || arr.find(function (x) { return x && typeof x.url === "string" && x.url.indexOf("web.whatsapp.com") >= 0 && x.group === "wa-join"; })
            || arr.find(function (x) { return x && typeof x.url === "string" && x.url.indexOf("web.whatsapp.com") >= 0; });
    if (wt && wt.tab) { TAB = wt.tab; return true; }
    const blankWa = arr.find(function (x) { return x && (x.id === "wa-join" || x.group === "wa-join") && x.tab; });
    if (blankWa) {
      logErr("resolveTab.unhealthy_no_reload", blankWa.url || "empty");
      await panelCliCall(["tab-lease", "observe", "--tab-id", String(blankWa.tab), "--url", String(blankWa.url || "blank"), "--state", "blank_or_wrong_url", "--observer", "join"]);
      return false;
    }
    let connected = false;
    try { const bs = await tools.browse.status(); connected = !!(bs && bs.connected); } catch (e) {}
    if (!connected) {
      logErr("resolveTab.browser_disconnected", "relay_not_connected");
      return false;
    }
    logErr("resolveTab.no_wa_tab_notify_coordinator", "missing");
    await panelCliCall(["tab-lease", "observe", "--state", "missing", "--observer", "join"]);
  } catch (e) { logErr("tabs.list", e); }
  return false;
}

// Eval-free snapshot durum okuyucu (G9 + Round 8: Browse 0.5.1 yerel compact/interactive snapshot ile -%80 token!)
async function readStateSnapshot() {
  try {
    let snap = null;
    try {
      snap = await tools.browse.snapshot({ tab: TAB, compact: true, maxItems: 70 });
    } catch (eOpt) {
      snap = await tools.browse.snapshot({ tab: TAB });
    }
    const text = typeof snap === "string" ? snap : (snap && typeof snap.snapshot === "string" ? snap.snapshot : JSON.stringify(snap || ""));
    const lines = text.split(/\r?\n/);
    const buttons = [];
    const nonBtnRe = /\b(textbox|searchbox|combobox|input)\b/i;
    for (const ln of lines) {
      if (nonBtnRe.test(ln) && !/\bbutton\s+"/i.test(ln)) continue;
      let m = ln.match(/\bbutton\s+"([^"]+)"[^\[]*\[ref=([^\]]+)\]/i);
      if (m) { buttons.push({ label: norm(m[1]), ref: m[2].trim(), role: "button" }); continue; }
      m = ln.match(/\[ref=([^\]]+)\][^\n]*\bbutton\s+"([^"]+)"/i);
      if (m) { buttons.push({ label: norm(m[2]), ref: m[1].trim(), role: "button" }); }
    }
    const pane = /Chat list|Search or start a new chat|Type a message/i.test(text);
    const load = /Your messages are downloading|Loading your chats|End-to-end encrypted/i.test(text) && !pane;
    const login = !pane && !load && /Scan this QR|Log in with phone number|Link with phone number/i.test(text);
    const checking = /Checking invite link/i.test(text);
    const hasDialog = /\bdialog\b/i.test(text) || buttons.some(function (b) { return /^(Join group|Join chat|View group|Request to join|Join community|View community)$/i.test(b.label); }) || /Request sent|invite link was reset/i.test(text);
    const ce = /textbox\s+"Type a message"|Message input/i.test(text) ? 1 : 0;
    const ro = /Only admins can send messages/i.test(text);
    return {
      source: "snapshot",
      u: "https://web.whatsapp.com/",
      load: load,
      pane: pane,
      login: login,
      checking: checking,
      ce: ce,
      header: "",
      footer: ro ? "Only admins can send messages" : "",
      pop: hasDialog ? { text: norm(text).slice(0, 900), name: "", buttons: buttons.map(function (b) { return b.label; }), buttonRefs: buttons } : null,
      allButtonRefs: buttons,
      body: norm(text).slice(0, 450),
    };
  } catch (e) {
    return { err: logErr("snapshot", e) };
  }
}

async function readState() {
  if (!EVAL_OK) return await readStateSnapshot();
  await maybeHeartbeat("readState");
  // C2: Erken cikis + minimum DOM okumasi (yalniz gerektiginde innerText cek)
  const expr = "(() => {" +
    "const tS=performance.now();" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();};" +
    "const pane=!!document.querySelector('#pane-side');" +
    "const popEl=document.querySelector('[data-testid=\"confirm-popup\"]') || document.querySelector('[role=dialog]');" +
    "const loadEl=document.querySelector('[data-testid=\"wa-web-loading-screen\"]');" +
    "const hdrEl=document.querySelector('#main header');" +
    "const header=hdrEl?clean(hdrEl.innerText||''):'';" +
    "let pop=null;" +
    "if(popEl){const nameEl=popEl.querySelector('[data-testid=\"group-join-modal-group-name\"]') || document.querySelector('[data-testid=\"group-join-modal-group-name\"]');" +
    "const btns=[...popEl.querySelectorAll('button,[role=button]')].map(function(b){const t=clean(b.innerText||''); const a=clean(b.getAttribute('aria-label')||''); return t||a;}).filter(Boolean);" +
    "pop={text:clean(popEl.innerText||'').slice(0,700), name:nameEl?clean(nameEl.innerText||''):'', buttons:btns.slice(0,12)};}" +
    "const footEl=document.querySelector('#main footer') || document.querySelector('footer');" +
    "const footer=footEl?clean(footEl.innerText||'').slice(0,260):'';" +
    "const ce=[...document.querySelectorAll('#main [contenteditable=\"true\"], footer [contenteditable=\"true\"], footer [role=textbox]')].filter(function(e){return e.getClientRects().length>0 || e.offsetParent!==null;}).length;" +
    "let body=''; let load=!!loadEl; let login=false; let checking=false;" +
    "if(!pane || load || popEl){" +
    "  const scope=popEl || document.querySelector('#main') || document.body;" +
    "  body=clean((scope&&scope.innerText)||'').slice(0,400);" +
    "  load=load || /Your messages are downloading/i.test(body) || (!pane && /End-to-end encrypted/i.test(body));" +
    "  login=!pane && !load && /scan this qr|log in with phone number|use whatsapp on your phone|link with phone number/i.test(body);" +
    "  checking=/checking invite link/i.test(body);" +
    "}" +
    "return JSON.stringify({source:'dom',scan_ms:Math.round(performance.now()-tS),u:location.href,title:document.title,load:load,pane:pane,header:header,pop:pop,footer:footer,ce:ce,login:login,checking:checking,body:body});" +
    "})()";
  const r = await safeEval(expr, "readState");
  if (!r.ok) {
    if (r.evalBroken) return await readStateSnapshot();
    return { err: r.error };
  }
  try { return JSON.parse(r.value || "{}"); } catch (e) { return { err: logErr("readState.parse", e) }; }
}

async function clickBySnapshotRef(labels) {
  const st = await readStateSnapshot();
  const refs = ((st && st.pop && st.pop.buttonRefs) || []).concat((st && st.allButtonRefs) || []);
  const wants = labels.map(function (l) { return norm(l).toLowerCase(); });
  for (const w of wants) {
    const hit = refs.find(function (b) { return b.label.toLowerCase() === w; });
    if (hit && hit.ref) {
      try {
        await tools.browse.click({ tab: TAB, ref: hit.ref });
        return "ok:ref:" + hit.label;
      } catch (e) { logErr("clickRef", e); }
    }
  }
  return "none:ref";
}

// Kesin eslesmeli (substring tuzagi yok) gercek fare tiklamasi -> DOM click -> snapshot ref
async function realClick(labels) {
  if (!EVAL_OK) return await clickBySnapshotRef(labels);
  const expr = "(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();};" +
    "const labels=" + JSON.stringify(labels.map(function (x) { return norm(x).toLowerCase(); })) + ";" +
    "const scope=document.querySelector('[data-testid=\"confirm-popup\"]') || document.querySelector('[role=dialog]') || document;" +
    "const els=[...scope.querySelectorAll('button,[role=button]')].filter(function(b){return b.getClientRects().length>0;});" +
    "for(const want of labels){" +
    "  for(const b of els){" +
    "    const t=clean(b.innerText||'').toLowerCase(); const a=clean(b.getAttribute('aria-label')||'').toLowerCase();" +
    "    if(t===want || a===want){b.scrollIntoView({block:'center'}); const r=b.getBoundingClientRect(); return JSON.stringify({x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2),label:clean(b.innerText||b.getAttribute('aria-label')||'')});}" +
    "  }" +
    "}" +
    "return 'none';" +
    "})()";
  const r = await safeEval(expr, "realClick.pos");
  if (!r.ok) return await clickBySnapshotRef(labels);
  const raw = String(r.value || "");
  if (raw.indexOf("none") === 0 || raw.indexOf("{") !== 0) return await clickBySnapshotRef(labels);
  try {
    const p = JSON.parse(raw);
    await tools.browse.click({ tab: TAB, x: p.x, y: p.y });
    return "ok:real:" + p.label;
  } catch (e) {
    logErr("realClick.click", e);
    return await clickBySnapshotRef(labels);
  }
}

// Popup kapatma + gercekten kapandigini dogrulama (Finding #12)
async function dismissPopup(labels) {
  const c1 = await realClick(labels || ["Cancel", "Close", "OK"]);
  await nap(450);
  let st = await readState();
  if (!st || !st.pop) return c1 + " (closed)";
  try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) { logErr("esc", e); }
  await nap(450);
  st = await readState();
  if (!st || !st.pop) return c1 + " + Esc (closed)";
  const c2 = await clickBySnapshotRef(labels || ["Cancel", "Close", "OK"]);
  await nap(450);
  st = await readState();
  return c1 + " / " + c2 + (st && st.pop ? " (STILL_OPEN)" : " (closed)");
}

// Hizli mesaj gonderimi: tek seferlik insertText (G5: gonderim oncesi hedef sohbet basligi dogrulamasi)
async function fastSendChatMessage(text, expectedChat) {
  const txt = String(text || "").trim();
  if (!txt || !EVAL_OK) return { ok: false, reason: "no_text_or_eval" };
  if (expectedChat) {
    const stNow = await readState();
    const expRe = new RegExp("^" + expectedChat.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(\\b|\\s|\\||$)", "i");
    if (!stNow || !expRe.test(stNow.header || "")) {
      return { ok: false, reason: "header_drift_before_send:" + String((stNow && stNow.header) || "").slice(0, 40) };
    }
  }
  const ins = await safeEval(
    "(() => { const el=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"], #main footer [contenteditable=\"true\"]'); if(!el) return 'NO_CE'; el.focus(); const ok=document.execCommand('insertText', false, " + JSON.stringify(txt) + "); return ok ? ('OK:' + (el.textContent||'').trim().length) : 'FAIL'; })()",
    "fastSend.insert"
  );
  if (!ins.ok || String(ins.value || "").indexOf("OK:") !== 0) {
    return { ok: false, reason: "insert_fail:" + (ins.value || ins.error || "") };
  }
  await nap(350);
  try { await tools.browse.press({ tab: TAB, key: "Enter" }); } catch (e) { return { ok: false, reason: logErr("fastSend.enter", e) }; }
  await nap(700);
  return { ok: true };
}

// Staging sohbetini 3 asamali virtual-list bulucuyla ac (gorunur DOM -> #pane-side scroll -> arama kutusu)
async function openStagingChat(chatName) {
  if (!EVAL_OK) return { ok: false, reason: "eval_unavailable" };
  const st0 = await readState();
  if (!st0 || !st0.pane || st0.load || st0.login) return { ok: false, reason: "wa_not_ready" };
  if (st0.pop) {
    const popTxt = (st0.pop.text || "") + " " + ((st0.pop.buttons || []).join(" "));
    if (!/log out|çıkış yap|delete|sil/i.test(popTxt)) {
      await dismissPopup(["Continue", "Got it", "OK", "Close", "Not now", "Cancel", "Tamam", "Devam", "Kapat"]);
    }
  }
  const wantRe = new RegExp("^" + chatName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(\\b|\\s|\\||$)", "i");
  if (wantRe.test(st0.header || "")) return { ok: true, already: true };

  const findExpr = "(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();};" +
    "const want=" + JSON.stringify(chatName.toLowerCase()) + ";" +
    "const cells=[...document.querySelectorAll('#pane-side [data-testid=\"cell-frame-container\"], #pane-side [role=listitem], #pane-side [role=row]')];" +
    "for(const c of cells){" +
    "  const titleEl=c.querySelector('span[title], [data-testid=\"cell-frame-title\"]');" +
    "  const title=clean((titleEl&&(titleEl.getAttribute('title')||titleEl.innerText))||'').toLowerCase();" +
    "  if(title===want || title.indexOf(want+' ')===0 || title.indexOf(want+' |')===0 || title.indexOf(want+'|')===0){" +
    "    c.scrollIntoView({block:'center'}); const r=c.getBoundingClientRect();" +
    "    if(r.width>10 && r.height>10) return JSON.stringify({found:true,title:title,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)});" +
    "  }" +
    "}" +
    "return JSON.stringify({found:false});" +
    "})()";

  let posRes = await safeEval(findExpr, "openStaging.find");
  if (!posRes.ok) return { ok: false, reason: posRes.error };
  let pos = {};
  try { pos = JSON.parse(posRes.value || "{}"); } catch (e) {}

  // Asama 2: Virtual-list #pane-side scroll taramasi
  if (!pos.found) {
    const sc = await safeEval("(() => { const p=document.querySelector('#pane-side'); if(!p) return '{}'; p.scrollTop=0; return JSON.stringify({ok:true,h:p.clientHeight||520}); })()", "openStaging.scrollInit");
    if (sc.ok) {
      let scObj = {}; try { scObj = JSON.parse(sc.value || "{}"); } catch (e) {}
      const step = Math.max(360, Math.round((scObj.h || 520) * 0.78));
      for (let si = 0; si < 8; si++) {
        await nap(220);
        const f2 = await safeEval(findExpr, "openStaging.scrollFind");
        try { pos = JSON.parse((f2 && f2.value) || "{}"); } catch (e) { pos = {}; }
        if (pos.found) break;
        const mv = await safeEval("(() => { const p=document.querySelector('#pane-side'); if(!p) return 'END'; const b=p.scrollTop; p.scrollTop=Math.min(p.scrollHeight,b+" + step + "); return (p.scrollTop===b||p.scrollTop+p.clientHeight>=p.scrollHeight-4)?'END':'MORE'; })()", "openStaging.scrollMove");
        if (!mv.ok || mv.value === "END") break;
      }
      if (!pos.found) await safeEval("(() => { const p=document.querySelector('#pane-side'); if(p) p.scrollTop=0; return 'OK'; })()", "openStaging.scrollReset");
    }
  }

  // Asama 3: Arama kutusu yedegi
  let usedSearch = false;
  if (!pos.found) {
    const sr = await safeEval("(() => { const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input']; let t=null; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10&&(e.tagName==='INPUT'||e.getAttribute('contenteditable')==='true')){ t=e; break; } } if(t) break; } if(!t) return 'NO'; t.focus(); const q=" + JSON.stringify(chatName) + "; if(t.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(t,q); else t.value=q; t.dispatchEvent(new Event('input',{bubbles:true})); } else { try{document.execCommand('selectAll',false,null);}catch(e){} document.execCommand('insertText',false,q); } return 'OK'; })()", "openStaging.search");
    if (sr.ok && sr.value === "OK") {
      usedSearch = true;
      await nap(800);
      const f3 = await safeEval(findExpr, "openStaging.searchFind");
      try { pos = JSON.parse((f3 && f3.value) || "{}"); } catch (e) { pos = {}; }
    }
  }

  if (!pos.found) {
    if (usedSearch) { try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {} }
    return { ok: false, reason: "staging_chat_not_found:" + chatName };
  }
  // G5: Tiklamadan hemen once elementFromPoint ile listenin kaymadigini dogrula
  const vpRes = await safeEval(
    "(() => { const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim().toLowerCase();}; const want=" + JSON.stringify(chatName.toLowerCase()) + "; const el=document.elementFromPoint(" + Math.round(pos.x) + "," + Math.round(pos.y) + "); const row=el&&el.closest?el.closest('#pane-side [data-testid=\"cell-frame-container\"],#pane-side [role=listitem],#pane-side [role=row]'):null; if(!row) return 'MISS'; const te=row.querySelector('span[title],[data-testid=\"cell-frame-title\"]'); const t=clean((te&&(te.getAttribute('title')||te.innerText))||''); return (t===want||t.indexOf(want+' ')===0||t.indexOf(want+' |')===0||t.indexOf(want+'|')===0)?'OK':'SHIFT:'+t; })()",
    "openStaging.verifyPoint"
  );
  if (vpRes.ok && vpRes.value !== "OK") {
    const refind = await safeEval(findExpr, "openStaging.refindAfterShift");
    try { pos = JSON.parse((refind && refind.value) || "{}"); } catch (e) { pos = {}; }
    if (!pos.found) {
      if (usedSearch) { try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {} }
      return { ok: false, reason: "list_shifted_before_click" };
    }
  }
  try { await tools.browse.click({ tab: TAB, x: pos.x, y: pos.y }); } catch (e) { return { ok: false, reason: logErr("openStaging.click", e) }; }
  // Round-21 E13: ASLA sohbet acildiktan sonra Escape basma (WhatsApp Web'de Escape #main sohbetini kapatip welcome ekranina doner!).
  // Arama kutusu yalniz #side DOM deger temizligi veya 'Cancel search' dugmesiyle kapatilir.
  if (usedSearch) {
    await nap(350);
    await safeEval(
      "(() => { const btn=document.querySelector('#side [aria-label=\"Cancel search\"], #side [aria-label=\"Aramayı iptal et\"], #side [data-testid=\"icon-search-back\"], #side button[aria-label*=\"Cancel\"]'); if(btn){ const r=btn.getBoundingClientRect(); if(r.width>4&&r.height>4){ btn.click(); return 'BTN'; } } const sels=['#side [data-testid=\"chat-list-search\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input']; for(const s of sels){ const e=document.querySelector(s); if(e){ if(e.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(e,''); else e.value=''; e.dispatchEvent(new Event('input',{bubbles:true})); } else { e.textContent=''; e.dispatchEvent(new Event('input',{bubbles:true})); } return 'DOM'; } } return 'NONE'; })()",
      "openStaging.clearSearchSafe"
    );
  }
  for (let i = 0; i < 5; i++) {
    await nap(600);
    const st1 = await readState();
    if (st1 && wantRe.test(st1.header || "")) return { ok: true, opened: st1.header };
  }
  return { ok: false, reason: "staging_header_mismatch" };
}

async function clickLinkInChat(code) {
  const posRes = await safeEval(
    "(() => {" +
    "const code=" + JSON.stringify(code) + ";" +
    "const links=[...document.querySelectorAll('#main a[href*=\"chat.whatsapp.com\"]')].filter(function(a){return (a.href||'').indexOf(code)>=0 && a.getClientRects().length>0;});" +
    "const a=links.length ? links[links.length-1] : null;" +
    "if(!a) return JSON.stringify({found:false});" +
    "a.scrollIntoView({block:'center'}); const r=a.getBoundingClientRect();" +
    "return JSON.stringify({found:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)});" +
    "})()",
    "clickLink.find"
  );
  if (!posRes.ok) return { ok: false, reason: posRes.error };
  let p = {};
  try { p = JSON.parse(posRes.value || "{}"); } catch (e) {}
  if (!p.found) return { ok: false, reason: "link_not_rendered" };
  try { await tools.browse.click({ tab: TAB, x: p.x, y: p.y }); return { ok: true }; } catch (e) { return { ok: false, reason: logErr("clickLink.click", e) }; }
}

const ERR_RE = /was reset|link (?:is |was )?(?:invalid|expired|revoked|reset)|invite link (?:is |was )?(?:invalid|expired|revoked|reset)|Invalid|revoked|Couldn't join|No longer|can't join|cannot join|was removed|too many|try again later|banned|not available|expired/i;
const RATE_RE = /too many|try again later|banned|rate limit/i;

function popupName(st) {
  if (st.pop && st.pop.name) return st.pop.name.slice(0, 80);
  const txt = (st.pop && st.pop.text) || "";
  return txt.split(/Created on|Cancel|Join group|Request to join/i)[0].trim().slice(0, 80);
}
function popupButtons(st) { return (st.pop && st.pop.buttons) ? st.pop.buttons : []; }
function hasBtn(st, re) { return popupButtons(st).some(function (b) { return re.test(b); }); }

async function processPopupAndOutcome(code, t0, waitMs, isStaging) {
  let st = null, lastStage = "start", popupSince = 0, paneSince = 0;
  while (Date.now() - t0 < waitMs) {
    await nap(isStaging ? 750 : 1200);
    st = await readState();
    if (!st || st.err) {
      if (st && st.err && /eval_unavailable/.test(st.err) && !EVAL_OK) {
        st = await readStateSnapshot();
      } else { continue; }
    }
    const el = Date.now() - t0;
    if (st.login) {
      await panelCliCall(["tab-lease", "observe", "--tab-id", String(TAB || ""), "--state", "qr", "--observer", "join"]);
      return { code: code, action: "login_required", res: "QR/LOGIN gerekli", ms: el };
    }
    if (st.load) { lastStage = "loading"; popupSince = 0; paneSince = 0; continue; }
    if (st.checking) { lastStage = "checking"; popupSince = 0; paneSince = 0; continue; }
    if (st.pop) {
      paneSince = 0;
      if (!popupSince) popupSince = Date.now();
      const txt = st.pop.text || "";
      const name = popupName(st);
      if (ERR_RE.test(txt)) {
        const rate = RATE_RE.test(txt);
        const cl = await dismissPopup(["OK", "Close", "Cancel"]);
        return { code: code, name: name, ms: Date.now() - t0, status: rate ? "rate_limited" : "expired", res: (rate ? "RATE_LIMIT: " : "EXPIRED: ") + txt.slice(0, 120) + " [" + cl + "]" };
      }
      if (hasBtn(st, /^Join community$/i) || hasBtn(st, /^View community$/i) || /Join community/i.test(txt)) {
        const cl = await dismissPopup(["Cancel", "Close"]);
        return { code: code, name: name, ms: Date.now() - t0, status: "skipped_community", res: "SKIPPED community [" + cl + "]" };
      }
      if (hasBtn(st, /^Join group$/i)) {
        const cl = await realClick(["Join group"]);
        if (cl.indexOf("ok:") !== 0) return { code: code, name: name, ms: el, action: "retry", res: "JOIN_CLICK_FAIL " + cl.slice(0, 80) };
        let joined = false, ro = false, verified = null;
        for (let i = 0; i < 11; i++) {
          await nap(1000);
          const v = await readState();
          verified = v;
          const foot = ((v.footer || "") + " " + ((v.pop && v.pop.text) || "") + " " + (v.body || ""));
          if (/only admins can send messages/i.test(foot)) { ro = true; break; }
          if (v.ce > 0 && !v.pop) { joined = true; break; }
          if (v.pane && !v.pop && i >= 5) break;
          if (v.pop && ERR_RE.test(v.pop.text || "")) break;
        }
        const status = joined ? "joined" : (ro ? "joined_readonly" : "joined_unknown");
        return { code: code, name: name, ms: Date.now() - t0, status: status, res: joined ? "JOINED (composer ok)" : (ro ? "JOINED readonly (only admins)" : "JOINED (composer dogrulanamadi)"), foot: (verified && verified.footer || "").slice(0, 120) };
      }
      if (hasBtn(st, /^Request to join$/i)) {
        const cl = await realClick(["Request to join"]);
        if (cl.indexOf("ok:") !== 0) return { code: code, name: name, ms: el, action: "retry", res: "REQUEST_CLICK_FAIL " + cl.slice(0, 80) };
        let confirmed = false, verified = null;
        for (let i = 0; i < 9; i++) {
          await nap(1000);
          const v = await readState();
          verified = v;
          const txt2 = ((v.pop && v.pop.text) || "") + " " + (v.body || "");
          if (/request sent/i.test(txt2) || !v.pop) { confirmed = true; break; }
          if (!hasBtn(v, /^Request to join$/i)) { confirmed = true; break; }
        }
        if (!confirmed) return { code: code, name: name, ms: Date.now() - t0, action: "retry", res: "REQUEST_NOT_CONFIRMED " + (((verified && verified.pop && verified.pop.text) || "").slice(0, 100)) };
        const cl2 = await dismissPopup(["Close", "OK"]);
        return { code: code, name: name, ms: Date.now() - t0, status: "requested", res: "REQUEST_SENT [" + cl2 + "]" };
      }
      if (Date.now() - popupSince > 22000) return { code: code, name: name, ms: el, action: "retry", res: "POPUP_UNKNOWN " + txt.slice(0, 140) };
      lastStage = "popup_wait";
      continue;
    }
    if (st.pane && !isStaging) {
      popupSince = 0;
      if (!paneSince) paneSince = Date.now();
      if (Date.now() - paneSince >= 3500) {
        const path = String(st.u || "").replace(/^https?:\/\/[^/]+/, "");
        if (!/^\/accept/.test(path)) {
          return { code: code, name: "", ms: Date.now() - t0, status: "already_member", res: "NO DIALOG: ana ekran tam yuklendi -> already_member", head: String(st.body || "").slice(0, 160) };
        }
      }
      lastStage = "pane_wait";
      continue;
    }
    if (st.pane && isStaging) {
      // Staging tiklamasindan sonra baska sohbete (gruba) gectiyse already_member olabilir
      const hdr = st.header || "";
      const isStillStaging = new RegExp("^" + STAGING_CHAT + "(\\b|\\s|\\||$)", "i").test(hdr);
      if (hdr && !isStillStaging && (Date.now() - t0 > 3000)) {
        return { code: code, name: hdr.slice(0, 80), ms: Date.now() - t0, status: "already_member", res: "STAGING_REDIRECT: mevcut grup sohbeti acildi -> already_member" };
      }
    }
    lastStage = "other";
  }
  const s = st || {};
  return { code: code, action: "retry", ms: Date.now() - t0, res: (isStaging ? "STAGING_TIMEOUT " : "SYNC_TIMEOUT ") + waitMs + "ms stage=" + lastStage + " load=" + (s.load ? 1 : 0) + " pane=" + (s.pane ? 1 : 0) + " pop=" + (s.pop ? 1 : 0) };
}

async function acquireTabLease() {
  // Round 3 Madde 2 & 3: fail-fast try_acquire (v2.15 MCP); eski semali uzun-omurlu oturumda status+acquire yedegi!
  const tokArg = (TOKEN && TOKEN.indexOf("__") !== 0) ? TOKEN : null;
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      try {
        return await tools.hajjbot.hajjbot_tab_lease({
          action: "try_acquire",
          owner: "join",
          token: tokArg || undefined,
          lease_seconds: LEASE_SEC,
          purpose: "join:" + String(CODES[0] || "").slice(-6),
          tab_id: TAB,
          fail_fast: true
        });
      } catch (schemaErr) {
        const lst = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
        if (lst && lst.locked && lst.owner !== "join") {
          return { ok: true, acquired: false, queued: false, holder: lst.owner, reason: "tab_busy" };
        }
        return await tools.hajjbot.hajjbot_tab_lease({
          action: "acquire",
          owner: "join",
          token: tokArg || undefined,
          lease_seconds: LEASE_SEC,
          purpose: "join:" + String(CODES[0] || "").slice(-6),
          tab_id: TAB
        });
      }
    }
  } catch (e) { logErr("tabLease.tryAcquire.mcp", e); }
  const args = ["tab-lease", "try-acquire", "join", "--lease", String(LEASE_SEC), "--purpose", "join"];
  if (tokArg) args.push("--token", tokArg);
  if (TAB) args.push("--tab-id", String(TAB));
  const j = await panelCliCallJson(args);
  if (j && typeof j.acquired === "boolean") return j;
  return { ok: false, acquired: false, reason: "lease_api_unavailable" };
}

async function releaseTabLease(leaseTok) {
  const tokArg = leaseTok || ((TOKEN && TOKEN.indexOf("__") !== 0) ? TOKEN : null);
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      await tools.hajjbot.hajjbot_tab_lease({ action: "release", owner: "join", token: tokArg || undefined });
      return;
    }
  } catch (e) { logErr("tabLease.release.mcp", e); }
  const args = ["tab-lease", "release", "join"];
  if (tokArg) args.push("--token", tokArg);
  await panelCliCall(args);
}

async function handle(code) {
  const t0 = Date.now();
  if (!TAB) await resolveTab();
  if (!TAB) return { code: code, action: "retry", res: "NO_WA_TAB_NO_RECREATE", ms: 0, mode: MODE, eval_ok: EVAL_OK, errors: ERRORS };

  // Round 3 Madde 2: fail-fast try_acquire + strict acquired===true zorunlulugu + finally release
  let leaseTok = null;
  const leaseRes = await acquireTabLease();
  if (!leaseRes || leaseRes.acquired !== true) {
    return { code: code, action: "retry", res: "TAB_LEASE_BUSY:" + String((leaseRes && (leaseRes.holder || leaseRes.reason)) || "not_acquired"), ms: Date.now() - t0, mode: MODE, eval_ok: EVAL_OK, errors: ERRORS };
  }
  leaseTok = leaseRes.token || null;

  try {
  // 1) STAGING YOLU (KALICI KURAL: tek izinli yol — LINK sohbetine yapistir + sohbetten tikla, ~21 sn, reload/yeni sekme YOK)
  if (MODE === "staging" && EVAL_OK) {
    const timings = {};
    const tOpen = Date.now();
    const opened = await openStagingChat(STAGING_CHAT);
    timings.open_ms = Date.now() - tOpen;
    if (opened.ok) {
      const runTag = (RUN_ID && RUN_ID.indexOf("__") !== 0) ? ("TUR#" + RUN_ID) : "TUR";
      const hintTag = (HINT && HINT.indexOf("__") !== 0) ? HINT.slice(0, 50) : "aday";
      const tSend = Date.now();
      const sent = await fastSendChatMessage(runTag + " | " + hintTag + " | https://chat.whatsapp.com/" + code, STAGING_CHAT);
      timings.send_ms = Date.now() - tSend;
      if (sent.ok) {
        const tClick = Date.now();
        let clicked = { ok: false };
        for (let i = 0; i < 4; i++) {
          clicked = await clickLinkInChat(code);
          if (clicked.ok) break;
          await nap(600);
        }
        timings.click_ms = Date.now() - tClick;
        if (clicked.ok) {
          const tOut = Date.now();
          const res = await processPopupAndOutcome(code, t0, STAGING_WAIT_MS, true);
          timings.outcome_ms = Date.now() - tOut;
          timings.total_ms = Date.now() - t0;
          res.mode = "staging";
          res.mode_used = "staging";
          res.timings = timings;
          res.fallback_used = false;
          res.eval_ok = EVAL_OK;
          res.errors = ERRORS.slice();
          // Sonucu staging sohbetine kisa not olarak yaz (grup acildiysa geri LINK'e don)
          if (res.status) {
            const back = await openStagingChat(STAGING_CHAT);
            if (back.ok) {
              await fastSendChatMessage("SONUC " + runTag + " | " + String(res.status).toUpperCase() + " | " + (res.name || "-") + " | ..." + code.slice(-6) + " | " + String(res.res || "").slice(0, 80), STAGING_CHAT);
            }
          }
          return res;
        }
        logErr("staging.clickLink", clicked.reason);
      } else {
        logErr("staging.send", sent.reason);
      }
    } else {
      logErr("staging.open", opened.reason);
    }
    return { code: code, action: "retry", res: "STAGING_FAIL_NO_DIRECT_NAV", ms: Date.now() - t0, mode: "staging", mode_used: "staging_failed", timings: timings, fallback_used: false, eval_ok: EVAL_OK, errors: ERRORS.slice() };
  }

  // KALICI KULLANICI KURALI: Direct accept?code= navigasyonu (yeni sekme / sekme yenileme) tamamen yasaktir.
  return { code: code, action: "retry", res: "DIRECT_NAV_FORBIDDEN_BY_USER_RULE", ms: Date.now() - t0, mode: MODE, mode_used: "blocked_direct", fallback_used: false, eval_ok: EVAL_OK, errors: ERRORS.slice() };
  } finally {
    await releaseTabLease(leaseTok);
  }
}

const out = [];
if (CODES.length && CODES[0] && CODES[0].indexOf("__") !== 0) {
  try {
    out.push(await handle(CODES[0]));
  } catch (e) {
    out.push({ code: CODES[0], action: "retry", error_kind: "unhandled_exception", res: String(e).slice(0, 180), mode: MODE, eval_ok: EVAL_OK, errors: ERRORS.slice() });
  }
}
return out;
