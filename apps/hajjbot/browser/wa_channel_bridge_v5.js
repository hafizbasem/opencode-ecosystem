// HajjBot v6.0 — Tooltip-Immune & DOM-Direct Zero-Shift WhatsApp Bridge (browser/wa_channel_bridge_v5.js)
// Solves K-30 (verified formally in blood/hajjbot-bridge-fsm):
//   1. Buttonless hover tooltips (<420x160, 0 buttons) are ignored (NEVER `skip: wa_state`!).
//   2. DOM-Direct click on exact matched `#pane-side` row (eliminates virtual-list coordinate shift `wrong_chat_opened`!).
//   3. Search box is cleared ONLY AFTER `#main header` lock is verified!
//   4. Periodic `auto_periodic` status coalescing + PERMANENT WA TAB LAW (0 new tabs, 0 reload).
const ROOT = "C:\\COMPUTERUSEAGENT\\whatsapp-groups";
const CFG = ROOT + "\\config.json";
const OUT = ROOT + "\\logs\\comptia_outbox.json";
const IN = ROOT + "\\logs\\comptia_inbox.json";
const BST = ROOT + "\\logs\\comptia_bridge_state.json";
const LAST = ROOT + "\\logs\\comptia_bridge_last.json";
const T0 = Date.now();
const BUDGET_MS = 28000;
const LEASE_SEC = 45;
const st = { v: "v5", at: new Date().toISOString(), sent: 0, new_inbox: 0, steps: [], errors: [], missing_chats: [], tooltips_ignored: 0 };
let TAB = null;
let LEASE = null;
let EVAL_OK = true;

function pJson(s) {
  const str = String(s || "");
  const i = str.indexOf("{");
  const j = str.lastIndexOf("}");
  if (i < 0 || j < i) return null;
  try { return JSON.parse(str.slice(i, j + 1)); } catch (e) { return null; }
}
function norm(s) { return String(s || "").replace(/\s+/g, " ").trim(); }
function fold(s) {
  return String(s || "")
    .replace(/\u0130/g, "i").replace(/I/g, "i").replace(/\u0131/g, "i")
    .toLowerCase()
    .replace(/[\u{1F000}-\u{1FAFF}\u2600-\u27BF\uFE0F]/gu, " ")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9 &|:/\-\u00b7]/g, " ")
    .replace(/[\u00b7\-|:]+/g, " ")
    .replace(/\s+/g, " ").trim();
}
function matchesAny(raw, prefs) {
  const f = fold(raw);
  if (!f) return false;
  return prefs.some(function (p) {
    const fp = fold(p);
    if (!fp) return false;
    return f === fp || f.indexOf(fp + " ") === 0 || (fp.length >= 6 && f.indexOf(fp) === 0);
  });
}
async function readJ(path, def) {
  try { const r = await tools.read({ path: path }); return JSON.parse((r && r.content) || ""); } catch (e) { return def; }
}
async function writeJ(path, obj) {
  try { await tools.write({ path: path, content: JSON.stringify(obj, null, 2) }); return true; } catch (e) { st.errors.push("w:" + String(e).slice(0, 60)); return false; }
}
async function nap(ms) {
  try { await tools.browse.wait_for({ tab: TAB, text: "__b5_" + Math.random(), timeout: ms }); } catch (e) {}
}
async function ev(expr) {
  if (!EVAL_OK) return "ERR:eval_unavailable";
  try {
    const r = await tools.browse.eval({ tab: TAB, expression: expr });
    return (r && r.value !== undefined) ? r.value : r;
  } catch (e) {
    const es = String(e).slice(0, 100);
    if (/Unknown identifier.*eval|eval is not a function/i.test(es)) EVAL_OK = false;
    st.errors.push("ev:" + es);
    return "ERR:" + es;
  }
}
async function observe(state, url) {
  try {
    await tools.hajjbot.hajjbot_tab_lease({
      action: "observe", owner: "bridge",
      state: (state === "blank_or_wrong_url" || state === "eval_error") ? "wa_not_ready" : state,
      tab_id: TAB, url: String(url || "").slice(0, 120), purpose: "bridge_v5_safe_exit"
    });
  } catch (e) {}
}
async function finish() {
  if (LEASE) {
    try { await tools.hajjbot.hajjbot_tab_lease({ action: "release", owner: "bridge", token: LEASE }); } catch (e) {}
    LEASE = null;
  }
  st.elapsed_ms = Date.now() - T0;
  try { await writeJ(LAST, st); } catch (e) {}
  return {
    state: {
      v: "v5",
      at: st.at,
      sent: st.sent || 0,
      new_inbox: st.new_inbox || 0,
      outbox_before: st.outbox_before || 0,
      outbox_after: st.outbox_after !== undefined ? st.outbox_after : (st.outbox_before || 0),
      skip: st.skip || null,
      tooltips_ignored: st.tooltips_ignored || 0,
      errors: (st.errors || []).slice(0, 3),
      missing: (st.missing_chats || []).length,
      ms: st.elapsed_ms
    }
  };
}

// 1) Fast 0-LLM pre-check + comptia sync
const zRaw = await tools.hajjbot.hajjbot_cli({ args: ["zero-llm", "bridge"] });
const zTxt = typeof zRaw === "string" ? zRaw : JSON.stringify(zRaw || {});
if (zTxt.includes("skip_stop_coordinator") || zTxt.includes("skip_paused")) {
  st.skip = "paused_or_stop";
  return await finish();
}
try {
  const sRaw = await tools.hajjbot.hajjbot_cli({ args: ["comptia", "sync"] });
  const sObj = typeof sRaw === "object" && sRaw ? sRaw : pJson(sRaw);
  if (sObj && sObj.lock_active) { st.skip = "join_lock"; return await finish(); }
} catch (e) { st.errors.push("sync:" + String(e).slice(0, 60)); }

let outbox = await readJ(OUT, []);
if (!Array.isArray(outbox)) outbox = [];
st.outbox_before = outbox.length;
const bPre = await readJ(BST, { initialized: false, seen: [] });
const lastPoll = bPre && bPre.last_inbox_poll_at ? Date.parse(bPre.last_inbox_poll_at) : 0;
const pollDue = !lastPoll || isNaN(lastPoll) || (Date.now() - lastPoll) >= 90000;
if (outbox.length === 0 && !pollDue) {
  st.skip = "idle_no_lease";
  return await finish();
}

const cfg = await readJ(CFG, {});
const chGroups = (cfg.channels && cfg.channels.groups) || {};
function prefsFor(chKey, fallbackChat) {
  const g = chGroups[chKey];
  if (g) {
    const a = Array.isArray(g.match_prefixes) && g.match_prefixes.length ? g.match_prefixes.slice() : [g.chat_name];
    if (g.chat_name && a.indexOf(g.chat_name) < 0) a.unshift(g.chat_name);
    return a.filter(Boolean);
  }
  return fallbackChat ? [fallbackChat] : [];
}

// 2) Locate existing WA tab (ZERO new WA tabs, ZERO reloads)
async function getWaTab() {
  let tr = null;
  try { tr = await tools.browse.tabs({ action: "list" }); } catch (e) { st.errors.push("tabs:" + String(e).slice(0, 60)); }
  const arr = Array.isArray(tr) ? tr : (tr && tr.tabs ? tr.tabs : []);
  return arr.find(function (x) { return x && x.id === "wa-join" && String(x.url || "").includes("web.whatsapp.com"); })
    || arr.find(function (x) { return x && x.group === "wa-join"; })
    || arr.find(function (x) { return x && String(x.url || "").includes("web.whatsapp.com"); })
    || null;
}
let wt = await getWaTab();
if (!wt) {
  let conn = false;
  try { const bs = await tools.browse.status(); conn = !!(bs && bs.connected); } catch (e) {}
  if (!conn) { st.skip = "browser_disconnected"; return await finish(); }
  await observe("missing", "");
  st.skip = "no_wa_tab";
  return await finish();
}
if (wt.busy) { st.skip = "wa_busy"; return await finish(); }
TAB = wt.tab;
if (!String(wt.url || "").includes("web.whatsapp.com")) {
  await observe("blank_or_wrong_url", wt.url);
  st.skip = "wa_wrong_url";
  return await finish();
}

// 3) Blood-governed TabLease <= 45s (fail-fast, yield to join/recovery)
try {
  const lst = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
  const qb = lst && Array.isArray(lst.queue) ? lst.queue.find(function (q) { return q && (q.owner === "join" || q.owner === "recovery" || Number(q.priority || 0) >= 95); }) : null;
  if (qb) { st.skip = "queue_yield:" + qb.owner; return await finish(); }
  let acq = null;
  try {
    acq = await tools.hajjbot.hajjbot_tab_lease({ action: "try_acquire", owner: "bridge", lease_seconds: LEASE_SEC, purpose: "bridge_v5", tab_id: TAB, fail_fast: true });
  } catch (e) {
    if (lst && lst.locked && lst.owner !== "bridge") { st.skip = "lease_busy:" + lst.owner; return await finish(); }
    acq = await tools.hajjbot.hajjbot_tab_lease({ action: "acquire", owner: "bridge", lease_seconds: LEASE_SEC, purpose: "bridge_v5", tab_id: TAB });
  }
  if (!acq || !acq.acquired || !acq.token) { st.skip = "lease_denied"; return await finish(); }
  LEASE = acq.token;
} catch (e) {
  st.skip = "lease_err";
  st.errors.push("lease:" + String(e).slice(0, 60));
  return await finish();
}

// 4) Inspect WA DOM state with K-30 Tooltip-Immune Dialog Filter (mirrors blood/hajjbot-bridge-fsm!)
const pageExpr = "(() => { const cl=s=>(s||'').replace(/\\s+/g,' ').trim(); const pane=!!document.querySelector('#pane-side'); const dialogs=[...document.querySelectorAll('[data-testid=\"confirm-popup\"],[role=dialog]')].filter(e=>{const r=e.getBoundingClientRect();return r.width>10&&r.height>10;}); let popEl=null; let tooltips=0; for(const d of dialogs){ const r=d.getBoundingClientRect(); const btns=[...d.querySelectorAll('button,[role=button]')].filter(b=>{const br=b.getBoundingClientRect();return br.width>4&&br.height>4;}); const txt=cl(d.innerText||'').slice(0,200); const isCrit=/join group|join chat|view group|request to join|join community|log out|delete|sil|scan this qr|link with phone|use here|open in another|rate limit|banned|invite link/i.test(txt); if(btns.length===0 && !isCrit && r.width<420 && r.height<160){ tooltips++; continue; } popEl=d; break; } const pop=!!popEl; const pop_text=popEl?cl(popEl.innerText||'').slice(0,200):''; const pop_btns=popEl?[...popEl.querySelectorAll('button,[role=button]')].filter(b=>{const r=b.getBoundingClientRect();return r.width>4&&r.height>4;}).map(b=>cl(b.innerText||b.getAttribute('aria-label')||'')).filter(Boolean).slice(0,6):[]; const load=!!document.querySelector('[data-testid=\"wa-web-loading-screen\"]'); const hdr=cl((document.querySelector('#main header')||{}).innerText||''); const bdy=(!pane||load)?cl((document.querySelector('#main')||document.body).innerText||'').slice(0,260):''; const qr=/Scan this QR|Log in with phone|Link with phone/i.test(bdy); const other=/open in another window/i.test(bdy); return JSON.stringify({pane,pop,tooltips,pop_text,pop_btns,load,hdr,qr,other,u:location.href}); })()";
let ps0 = pJson(await ev(pageExpr)) || {};
st.tooltips_ignored += Number(ps0.tooltips || 0);
if (!ps0.pane && !ps0.load && !ps0.qr && !ps0.other) {
  await ev("(() => { window.dispatchEvent(new Event('focus')); const p=document.querySelector('#pane-side'); if(p){p.scrollTop+=1;p.scrollTop-=1;} return 'W'; })()");
  await nap(1500);
  ps0 = pJson(await ev(pageExpr)) || {};
}
const CRIT_RE = /join group|join chat|view group|request to join|join community|log out|delete|sil|scan this qr|link with phone|use here|open in another|rate limit|banned|invite link/i;
const SAFE_BTNS = ["continue", "ok", "got it", "close", "not now", "dismiss", "tamam", "devam", "kapat"];
if (ps0.pane && ps0.pop && !CRIT_RE.test(ps0.pop_text + " " + (ps0.pop_btns || []).join(" ")) && (ps0.pop_btns || []).some(function (b) { return SAFE_BTNS.includes(b.toLowerCase()); })) {
  try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {}
  await nap(500);
  ps0 = pJson(await ev(pageExpr)) || {};
}
if (ps0.qr) { await observe("qr", ps0.u); st.skip = "wa_qr"; return await finish(); }
if (!ps0.pane || ps0.load || ps0.pop || ps0.other) { await observe("wa_not_ready", ps0.u); st.skip = "wa_state"; return await finish(); }
try { await tools.hajjbot.hajjbot_tab_lease({ action: "heartbeat", owner: "bridge", token: LEASE, lease_seconds: LEASE_SEC, tab_id: TAB, state: "ok" }); } catch (e) {}

// 5) K-30 Zero-Shift DOM-Direct Row Opener: matches exact title & dispatches DOM click directly on row!
function findAndClickRowExpr(wantsJson, doDomClick) {
  return "(() => { const fold=s=>String(s||'').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().replace(/[\\u{1F000}-\\u{1FAFF}\\u2600-\\u27BF\\uFE0F]/gu,' ').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[^a-z0-9 &|:/\\-\\u00b7]/g,' ').replace(/[\\u00b7\\-|:]+/g,' ').replace(/\\s+/g,' ').trim(); const wants=" + wantsJson + ".map(fold).filter(Boolean); const m=raw=>{const f=fold(raw);return f&&wants.some(w=>f===w||f.indexOf(w+' ')===0||(w.length>=6&&f.indexOf(w)===0));}; const cells=[...document.querySelectorAll('#pane-side [data-testid=\"cell-frame-container\"],#pane-side [role=listitem],#pane-side [role=row]')]; for(const e of cells){ const te=e.querySelector('[data-testid=\"cell-frame-title\"]')||[...e.querySelectorAll('span[title]')].find(s=>s.getAttribute('title')); const raw=(te&&(te.getAttribute('title')||te.innerText))||''; if(m(raw)){ e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect(); if(b.width>10&&b.height>10){ const target=e.querySelector('[role=gridcell],[data-testid=\"cell-frame-container\"]')||e; if(" + (doDomClick ? "true" : "false") + "){ const opts={bubbles:true,cancelable:true,view:window,clientX:Math.round(b.left+b.width/2),clientY:Math.round(b.top+b.height/2)}; target.dispatchEvent(new MouseEvent('mousedown',opts)); target.dispatchEvent(new MouseEvent('mouseup',opts)); target.dispatchEvent(new MouseEvent('click',opts)); } return JSON.stringify({found:true,title:raw,x:Math.round(b.left+b.width/2),y:Math.round(b.top+b.height/2),dom_clicked:" + (doDomClick ? "true" : "false") + "}); } } } return JSON.stringify({found:false,n:cells.length}); })()";
}

async function clearSearch() {
  const cl = pJson(await ev("(() => { const b=document.querySelector('#side [aria-label=\"Cancel search\"],#side [aria-label=\"Aramayı iptal et\"],#side [data-testid=\"icon-search-back\"],#side button[aria-label*=\"Cancel\" i]'); if(b) b.click(); const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input[type=\"text\"]','#side input']; let t=null; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10&&(e.tagName==='INPUT'||e.getAttribute('contenteditable')==='true')){t=e;break;} } if(t) break; } if(!t) return JSON.stringify({ok:true,empty:true}); t.focus(); if(t.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(t,''); else t.value=''; t.dispatchEvent(new Event('input',{bubbles:true})); } else { try{document.execCommand('selectAll',false,null);document.execCommand('delete',false,null);}catch(e){} } return JSON.stringify({ok:true,empty:String(t.value!==undefined?t.value:t.textContent||'').trim().length===0}); })()")) || {};
  await nap(250);
  if (!cl.empty) {
    try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {}
    await nap(250);
  }
}

async function openChat(prefs) {
  const cur = pJson(await ev(pageExpr)) || {};
  if (matchesAny(cur.hdr, prefs)) return { ok: true, hdr: cur.hdr, stage: "open" };
  const wJson = JSON.stringify(prefs);
  // Stage A: visible #pane-side (DOM-Direct zero-shift click!)
  await ev("(() => { const p=document.querySelector('#pane-side'); if(p) p.scrollTop=0; return 'OK'; })()");
  await nap(180);
  let hit = pJson(await ev(findAndClickRowExpr(wJson, true))) || {};
  let stage = "visible_dom";
  let usedSearch = false;

  // Stage B: side search box -> DOM-Direct click (NO coordinate shift!)
  if (!hit.found) {
    const qs = [];
    prefs.forEach(function (p) {
      const f = fold(p);
      if (f && f.length >= 4 && qs.indexOf(f) < 0) qs.push(f);
      const short2 = f.split(" ").slice(0, 2).join(" ");
      if (short2 && short2.length >= 5 && qs.indexOf(short2) < 0) qs.push(short2);
    });
    for (let qi = 0; qi < Math.min(3, qs.length) && !hit.found; qi++) {
      const q = qs[qi];
      const sr = pJson(await ev("(() => { const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input[type=\"text\"]','#side input']; let t=null; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10&&(e.tagName==='INPUT'||e.getAttribute('contenteditable')==='true')){t=e;break;} } if(t) break; } if(!t) return JSON.stringify({ok:false}); t.focus(); const q=" + JSON.stringify(q) + "; if(t.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(t,q); else t.value=q; t.dispatchEvent(new Event('input',{bubbles:true})); } else { try{document.execCommand('selectAll',false,null);}catch(e){} if(!document.execCommand('insertText',false,q)){t.textContent=q;t.dispatchEvent(new InputEvent('input',{bubbles:true,data:q,inputType:'insertText'}));} } return JSON.stringify({ok:true}); })()")) || {};
      if (!sr.ok) continue;
      usedSearch = true;
      for (let pi = 0; pi < 4 && !hit.found; pi++) {
        await nap(600);
        hit = pJson(await ev(findAndClickRowExpr(wJson, true))) || {};
      }
      if (hit.found) { stage = "search_dom:" + qi; break; }
      await clearSearch();
      usedSearch = false;
    }
  }

  // Stage C: bounded #pane-side virtual scroll (<= 14 steps) -> DOM-Direct click
  if (!hit.found && (Date.now() - T0) < BUDGET_MS) {
    await ev("(() => { const p=document.querySelector('#pane-side'); if(p) p.scrollTop=0; return 'OK'; })()");
    for (let si = 0; si < 14 && !hit.found && (Date.now() - T0) < BUDGET_MS; si++) {
      await nap(180);
      hit = pJson(await ev(findAndClickRowExpr(wJson, true))) || {};
      if (hit.found) { stage = "scroll_dom:" + si; break; }
      const mv = pJson(await ev("(() => { const p=document.querySelector('#pane-side'); if(!p) return '{\"end\":true}'; const b=p.scrollTop; p.scrollTop=Math.min(p.scrollHeight,b+440); return JSON.stringify({end:p.scrollTop===b||p.scrollTop+p.clientHeight>=p.scrollHeight-4}); })()")) || {};
      if (mv.end) break;
    }
  }

  if (!hit.found) { if (usedSearch) await clearSearch(); return { ok: false, reason: "row_not_found" }; }
  await nap(850);
  // Verify #main header BEFORE clearing search! If DOM-click didn't open yet, re-locate freshly & browse.click once
  let after = pJson(await ev(pageExpr)) || {};
  if (!matchesAny(after.hdr, prefs)) {
    const fresh = pJson(await ev(findAndClickRowExpr(wJson, false))) || {};
    if (fresh.found) {
      await tools.browse.click({ tab: TAB, x: fresh.x, y: fresh.y });
      await nap(950);
      after = pJson(await ev(pageExpr)) || {};
    }
  }
  if (!matchesAny(after.hdr, prefs)) {
    if (usedSearch) await clearSearch();
    return { ok: false, reason: "wrong_chat_opened:" + String(after.hdr || "").slice(0, 40) };
  }
  // Formal blood/hajjbot-bridge-fsm invariant: clearSearch ONLY AFTER #main header lock verified!
  if (usedSearch) await clearSearch();
  return { ok: true, hdr: after.hdr, stage: stage };
}

// 6) Fast insertText + Shift+Enter sender with #main header lock
async function sendFast(text, prefs, allowClearDraft) {
  const ps = pJson(await ev(pageExpr)) || {};
  if (!matchesAny(ps.hdr, prefs)) return { ok: false, reason: "header_mismatch" };
  const lines = String(text || "").replace(/\r\n/g, "\n").split("\n");
  let focusRes = pJson(await ev("(() => { const box=document.querySelector('#main footer [contenteditable=\"true\"][role=\"textbox\"],#main footer div[contenteditable=\"true\"]'); if(!box) return JSON.stringify({ok:false}); const r=box.getBoundingClientRect(); box.focus(); return JSON.stringify({ok:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2),tx:(box.innerText||'').trim()}); })()")) || {};
  if (!focusRes.ok) return { ok: false, reason: "no_composer" };
  if (focusRes.tx && focusRes.tx.length > 0) {
    if (!allowClearDraft) return { ok: false, reason: "composer_not_empty_foreign" };
    await tools.browse.click({ tab: TAB, x: focusRes.x, y: focusRes.y });
    await nap(120);
    await ev("(() => { const box=document.querySelector('#main footer [contenteditable=\"true\"]'); if(!box) return 'NO'; box.focus(); try{document.execCommand('selectAll',false,null);document.execCommand('delete',false,null);}catch(e){} return 'CLR'; })()");
    try { await tools.browse.press({ tab: TAB, key: "Control+a" }); await tools.browse.press({ tab: TAB, key: "Backspace" }); } catch (e) {}
    await nap(180);
    focusRes = pJson(await ev("(() => { const box=document.querySelector('#main footer [contenteditable=\"true\"]'); if(!box) return JSON.stringify({ok:false}); const r=box.getBoundingClientRect(); return JSON.stringify({ok:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2),tx:(box.innerText||'').trim()}); })()")) || {};
    if (focusRes.tx && focusRes.tx.length > 0) return { ok: false, reason: "composer_clear_failed" };
  }
  await tools.browse.click({ tab: TAB, x: focusRes.x, y: focusRes.y });
  await nap(150);
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].length > 0) {
      await ev("(() => { const box=document.querySelector('#main footer [contenteditable=\"true\"]'); if(!box) return 'NO'; box.focus(); document.execCommand('insertText',false," + JSON.stringify(lines[i]) + "); return 'OK'; })()");
    }
    if (i < lines.length - 1) {
      await tools.browse.press({ tab: TAB, key: "Shift+Enter" });
    }
  }
  await nap(220);
  const ps2 = pJson(await ev(pageExpr)) || {};
  if (!matchesAny(ps2.hdr, prefs)) return { ok: false, reason: "header_drifted_before_send" };
  await tools.browse.press({ tab: TAB, key: "Enter" });
  await nap(550);
  const chk = pJson(await ev("(() => { const box=document.querySelector('#main footer [contenteditable=\"true\"]'); return JSON.stringify({rem:((box&&box.innerText)||'').trim().length}); })()")) || {};
  if (chk.rem > 0) {
    await ev("(() => { const b=document.querySelector('#main footer button[aria-label*=\"Send\" i],#main footer button[aria-label*=\"Gönder\" i],#main footer [data-testid=\"send\"]'); if(b) b.click(); return 'C'; })()");
    await nap(450);
  }
  return { ok: true };
}

// 7) Poll `command` channel inbox (if due)
const cmdPrefs = prefsFor("command", "HajjBot · Komut");
if (pollDue && cmdPrefs.length) {
  const oc = await openChat(cmdPrefs);
  if (oc.ok) {
    const rowsRaw = await ev("(() => { const cl=s=>(s||'').replace(/\\s+/g,' ').trim(); return JSON.stringify([...document.querySelectorAll('#main [role=row]')].slice(-14).map(e=>{const id=(e.querySelector('[data-id]')||{}).getAttribute?e.querySelector('[data-id]').getAttribute('data-id'):''; const pre=(e.querySelector('[data-pre-plain-text]')||{}).getAttribute?e.querySelector('[data-pre-plain-text]').getAttribute('data-pre-plain-text'):''; return {id,pre,tx:cl(e.innerText||'').slice(0,400)};}).filter(r=>r.id&&r.tx)); })()");
    let rows = [];
    try { rows = JSON.parse(rowsRaw || "[]"); } catch (e) {}
    const bs = await readJ(BST, { initialized: false, seen: [] });
    const seen = new Set(Array.isArray(bs.seen) ? bs.seen : []);
    const inbox = await readJ(IN, []);
    const pending = [];
    if (!bs.initialized) {
      rows.forEach(function (r) { seen.add(r.id); });
      bs.initialized = true;
    } else {
      rows.forEach(function (r) {
        if (seen.has(r.id)) return;
        const m = String(r.pre || "").match(/^\[([^\]]+)\]\s*(.*?):\s*$/);
        const sender = m ? norm(m[2]) : "";
        const ts = m ? norm(m[1]) : "";
        if (!sender || /^(B|You|Ben)$/i.test(sender)) { seen.add(r.id); return; }
        if (!inbox.some(function (x) { return x.id === r.id; })) {
          pending.push({ id: r.id, channel: "command", sender: sender, ts: ts, text: r.tx, received_at: new Date().toISOString() });
        } else { seen.add(r.id); }
      });
      if (pending.length > 0 && await writeJ(IN, inbox.concat(pending).slice(-100))) {
        pending.forEach(function (x) { seen.add(x.id); });
        st.new_inbox = pending.length;
      }
    }
    bs.last_inbox_poll_at = new Date().toISOString();
    bs.seen = [...seen].slice(-500);
    await writeJ(BST, bs);
  }
}

// 8) Drain outbox by channel priority + coalesce duplicate stale auto_periodic status messages
const PRIO = { alerts: 100, command: 90, celebrations: 80, status: 70, research: 60, opencode: 50, agents_chat: 20 };
function chOf(m) {
  return (m && m.channel) || (m && m.kind === "alert" ? "alerts" : (m && m.kind === "celebration" ? "celebrations" : (m && m.kind === "status" ? "status" : "command")));
}
// Coalesce multiple queued `auto_periodic` messages per channel: ack older duplicates, send only newest!
const periodicByCh = {};
for (const m of outbox) {
  if (m && m.kind === "status" && String(m.text || "").includes("Otomatik")) {
    const ch = chOf(m);
    if (!periodicByCh[ch]) periodicByCh[ch] = [];
    periodicByCh[ch].push(m);
  }
}
const staleDupIds = new Set();
for (const ch in periodicByCh) {
  const arr = periodicByCh[ch];
  if (arr.length > 1) {
    for (let i = 0; i < arr.length - 1; i++) {
      staleDupIds.add(arr[i].id);
      try { await tools.hajjbot.hajjbot_channels({ action: "ack_outbox", ids: [arr[i].id] }); } catch (e) {}
    }
  }
}
const ordered = outbox.filter(function (m) { return !staleDupIds.has(m.id); }).sort(function (a, b) {
  const d = (PRIO[chOf(b)] || 40) - (PRIO[chOf(a)] || 40);
  return d !== 0 ? d : (Number(a.attempts || 0) - Number(b.attempts || 0));
});

const maxTurn = ordered.length >= 10 ? 6 : 4;
for (const msg of ordered) {
  if (st.sent >= maxTurn || (Date.now() - T0) >= BUDGET_MS) break;
  if (st.sent >= 1) {
    try {
      const hb = await tools.hajjbot.hajjbot_tab_lease({ action: "heartbeat", owner: "bridge", token: LEASE, lease_seconds: LEASE_SEC, tab_id: TAB, state: "ok" });
      if (hb && hb.should_yield) break;
    } catch (e) {}
  }
  const ch = chOf(msg);
  const prefs = prefsFor(ch, msg.target_chat);
  if (!prefs.length || !msg.text) continue;
  let op = await openChat(prefs);
  if (!op.ok) {
    await nap(350);
    op = await openChat(prefs);
  }
  if (!op.ok) {
    st.missing_chats.push({ ch: ch, reason: op.reason });
    try { await tools.hajjbot.hajjbot_cli({ args: ["comptia", "fail-outbox", String(msg.id), "--reason", String(op.reason)] }); } catch (e) {}
    continue;
  }
  const sr = await sendFast(msg.text, prefs, ch !== "command");
  if (!sr.ok) {
    st.errors.push("send:" + ch + ":" + sr.reason);
    try { await tools.hajjbot.hajjbot_cli({ args: ["comptia", "fail-outbox", String(msg.id), "--reason", String(sr.reason)] }); } catch (e) {}
    if (String(sr.reason).startsWith("composer_not_empty")) continue;
    break;
  }
  let acked = false;
  try {
    const ar = await tools.hajjbot.hajjbot_channels({ action: "ack_outbox", ids: [msg.id] });
    acked = !!(ar && ar.ok);
  } catch (e) {}
  if (!acked) {
    try {
      const ar2 = await tools.hajjbot.hajjbot_cli({ args: ["comptia", "ack-outbox", String(msg.id)] });
      acked = String(ar2 || "").includes('"ok": true') || String(ar2 || "").includes('"ok":true');
    } catch (e) {}
  }
  st.sent++;
  st.steps.push({ ch: ch, id: msg.id, ack: acked, stage: op.stage });
}
const afterOut = await readJ(OUT, []);
st.outbox_after = Array.isArray(afterOut) ? afterOut.length : st.outbox_before;
return await finish();
