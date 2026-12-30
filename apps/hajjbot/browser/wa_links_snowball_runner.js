// HajjBot v6.0 — 0-LLM TR-Only Cursor'd `Media -> Links` Snowball Runner v5 (Solves K-33!)
// - PERMANENT WA TAB LAW: ZERO new WA tabs, ZERO WA reloads/navigates.
// - ZERO self-invite: NEVER clicks `Invite via link` / `Bağlantı ile davet`. Only reads `#main` messages + `Media -> Links`.
// - TR-ONLY filter: skips Indonesian/Arabic/Malay chats (PASAR/TOSERBA/UMROH/KAJIAN) — scans ONLY TR Islamic/Umre/Hac chats!
// - Robust `clearSearch()` (`Cancel search` + `Escape` + empty check) + DOM-Direct zero-shift row click.
const ROOT = "C:\\COMPUTERUSEAGENT\\whatsapp-groups";
const CSV_PATH = ROOT + "\\lists\\kullanici-gruplari.csv";
const CURSOR_PATH = ROOT + "\\data\\snowball_cursor.json";
const GRAPH_PATH = ROOT + "\\data\\snowball_pagerank.json";
const OUT_FILE = ROOT + "\\logs\\outbox\\wa_snowball_codes.json";
const T0 = Date.now();
const BUDGET_MS = 72000;
const LEASE_SEC = 90;
const BATCH_SIZE = 10;
const HJ_EXE = ROOT + "\\rust\\target\\release\\hj.exe";
const st = { v: "v8", at: new Date().toISOString(), chats_scanned: 0, raw_codes: 0, new_codes: 0, accepted_tr: 0, wait_retries: 0, errors: [], skip: null };
let TAB = null;
let LEASE = null;

function pJson(s) {
  const str = String(s || "");
  const i = str.indexOf("{");
  const j = str.lastIndexOf("}");
  if (i < 0 || j < i) return null;
  try { return JSON.parse(str.slice(i, j + 1)); } catch (e) { return null; }
}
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
function matchesTitle(hdr, target) {
  const fh = fold(hdr);
  const ft = fold(target);
  if (!fh || !ft) return false;
  return fh === ft || fh.indexOf(ft) === 0 || (ft.length >= 8 && fh.indexOf(ft.slice(0, 12)) === 0);
}
async function readJ(path, def) {
  try { const r = await tools.read({ path: path }); return JSON.parse((r && r.content) || ""); } catch (e) { return def; }
}
async function writeJ(path, obj) {
  try { await tools.write({ path: path, content: JSON.stringify(obj, null, 2) }); return true; } catch (e) { st.errors.push("w:" + String(e).slice(0, 60)); return false; }
}
async function nap(ms) {
  try { await tools.browse.wait_for({ tab: TAB, text: "__sb_" + Math.random(), timeout: ms }); } catch (e) {}
}
async function ev(expr) {
  try {
    const r = await tools.browse.eval({ tab: TAB, expression: expr });
    return (r && r.value !== undefined) ? r.value : r;
  } catch (e) {
    st.errors.push("ev:" + String(e).slice(0, 80));
    return "ERR";
  }
}
async function finish() {
  if (LEASE) {
    try { await tools.hajjbot.hajjbot_tab_lease({ action: "release", owner: "wa_scan", token: LEASE }); } catch (e) {}
    LEASE = null;
  }
  st.ms = Date.now() - T0;
  return { state: st };
}

// 1) Guard check
const zRaw = await tools.hajjbot.hajjbot_cli({ args: ["zero-llm", "wa-scan"] });
const zTxt = typeof zRaw === "string" ? zRaw : JSON.stringify(zRaw || {});
if (zTxt.includes("skip_stop_coordinator") || zTxt.includes("skip_paused")) {
  st.skip = "paused_or_stop";
  return await finish();
}

// 2) Load joined TR chats from kullanici-gruplari.csv (skip own HajjBot/LINK channels)
const csvRes = await tools.read({ path: CSV_PATH });
const csvText = (csvRes && csvRes.content) || "";
const allChats = [];
const seenChat = new Set();
const TR_HINT_RE = /umre|hac|kabe|mekke|medine|kuran|hatim|hadis|dua|islam|sohbet|din|camii?|ravza|ihram|tavaf|kafile|diyanet|mukabele|tecvid|zikir|salavat|huzur|turkiye|secde|namaz|ilahiyat|imam|tasavvuf|risale|filistin|kudus|dhbt|mbsts|dkab|whatshafiz|hafiz|tefsir|fikih|ilmihal|siyer|esma|ayet|sure|peygamber|sahabe|vakif|dernek|ihh|tugva|agd|ensar|semerkand|ismailaga|menzil|ramazan|kandil|mevlid/i;
const FOREIGN_CHAT_RE = /pasar|toserba|umroh|jakarta|bandung|surabaya|kajian|jamaah|jemaah|malaysia|manasik|kbih|ustadz|berkah|raudhah|investasi|[\u0600-\u06FF\u0400-\u04FF]{3,}/i;
for (const line of csvText.split(/\r?\n/)) {
  const first = line.split(",")[0].replace(/^"|"$/g, "").trim();
  if (!first || first.length < 4) continue;
  if (FOREIGN_CHAT_RE.test(first)) continue;
  const fl = fold(first);
  if (fl === "grup adi" || fl === "name" || fl.startsWith("hajjbot") || fl === "link" || fl.startsWith("opencode") || fl.startsWith("ajanlar") || fl.startsWith("comptia")) continue;
  if (!TR_HINT_RE.test(fl)) continue;
  if (!seenChat.has(fl)) {
    seenChat.add(fl);
    allChats.push({ name: first, tr_prio: 2 });
  }
}
// Prioritize TR Islamic/Umre/Hac chats + previously high-yield PageRank chats
const graph = await readJ(GRAPH_PATH, { chats: {} });
allChats.sort(function (a, b) {
  const ya = (graph.chats && graph.chats[fold(a.name)] && graph.chats[fold(a.name)].new_codes) || 0;
  const yb = (graph.chats && graph.chats[fold(b.name)] && graph.chats[fold(b.name)].new_codes) || 0;
  if (yb !== ya) return yb - ya;
  return b.tr_prio - a.tr_prio;
});
if (!allChats.length) { st.skip = "no_member_chats_csv"; return await finish(); }

// 3) Find existing WA tab (ZERO new WA tabs, ZERO reload) — K-59 FIX: retry up to 4x10s if `wa_busy` instead of giving up in 88ms!
let wt = null;
for (let attempt = 0; attempt < 5; attempt++) {
  const tr = await tools.browse.tabs({ action: "list" });
  const arr = Array.isArray(tr) ? tr : (tr && tr.tabs ? tr.tabs : []);
  const cand = arr.find(function (x) { return x && x.id === "wa-join" && String(x.url || "").includes("web.whatsapp.com"); })
    || arr.find(function (x) { return x && x.group === "wa-join"; })
    || arr.find(function (x) { return x && String(x.url || "").includes("web.whatsapp.com"); })
    || null;
  if (!cand) { st.skip = "no_wa_tab"; return await finish(); }
  const lstCheck = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
  const leaseBusy = lstCheck && lstCheck.locked && lstCheck.owner !== "wa_scan";
  if (!cand.busy && !leaseBusy) {
    wt = cand;
    break;
  }
  st.wait_retries++;
  if (attempt < 4) {
    try { await tools.browse.wait_for({ tab: cand.tab, text: "__wa_idle_wait_" + attempt, timeout: 9500 }); } catch (e) {}
  }
}
if (!wt) { st.skip = "wa_busy_after_retries"; return await finish(); }
TAB = wt.tab;

// 4) Acquire TabLease (lowest priority — immediately yields to KATILIM or KÖPRÜ!)
const lst = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
if (lst && lst.locked && lst.owner !== "wa_scan") { st.skip = "lease_busy:" + lst.owner; return await finish(); }
const acq = await tools.hajjbot.hajjbot_tab_lease({ action: "try_acquire", owner: "wa_scan", lease_seconds: LEASE_SEC, purpose: "snowball_v4", tab_id: TAB, fail_fast: true });
if (!acq || !acq.acquired || !acq.token) { st.skip = "lease_denied"; return await finish(); }
LEASE = acq.token;

// 5) Helper: robust clearSearch (Cancel search + input clear + Escape) + DOM-Direct zero-shift row opener
async function clearSearch() {
  const cl = pJson(await ev("(() => { const b=document.querySelector('#side [aria-label=\"Cancel search\"],#side [aria-label=\"Aramayı iptal et\"],#side [data-testid=\"icon-search-back\"],#side button[aria-label*=\"Cancel\" i]'); if(b) b.click(); const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side input[type=\"text\"]','#side input','#side [role=\"textbox\"][contenteditable=\"true\"]']; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10){ e.focus(); if(e.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(e,''); else e.value=''; e.dispatchEvent(new Event('input',{bubbles:true})); } else { try{document.execCommand('selectAll',false,null);document.execCommand('delete',false,null);}catch(err){} } return JSON.stringify({ok:true,empty:String(e.value!==undefined?e.value:e.textContent||'').trim().length===0}); } } } return JSON.stringify({ok:true,empty:true}); })()")) || {};
  await nap(260);
  if (!cl.empty) {
    try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {}
    await nap(260);
  }
}
async function openMemberChat(name) {
  await clearSearch();
  const q = fold(name).split(" ").slice(0, 3).join(" ");
  if (q.length < 4) return false;
  await ev("(() => { const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side input[type=\"text\"]','#side input','#side [role=\"textbox\"][contenteditable=\"true\"]']; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10){ e.focus(); const q=" + JSON.stringify(q) + "; if(e.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(e,q); else e.value=q; e.dispatchEvent(new Event('input',{bubbles:true})); } else { document.execCommand('selectAll',false,null); document.execCommand('insertText',false,q); } return 'OK'; } } } return 'NO'; })()");
  let hit = null;
  for (let pi = 0; pi < 3 && !hit; pi++) {
    await nap(600);
    const res = pJson(await ev("(() => { const fold=s=>String(s||'').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().replace(/[\\u{1F000}-\\u{1FAFF}\\u2600-\\u27BF\\uFE0F]/gu,' ').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[^a-z0-9 &|:/\\-\\u00b7]/g,' ').replace(/[\\u00b7\\-|:]+/g,' ').replace(/\\s+/g,' ').trim(); const want=fold(" + JSON.stringify(name) + "); const cells=[...document.querySelectorAll('#pane-side [data-testid=\"cell-frame-container\"],#pane-side [role=listitem],#pane-side [role=row]')]; for(const e of cells){ const te=e.querySelector('[data-testid=\"cell-frame-title\"]')||[...e.querySelectorAll('span[title]')].find(s=>s.getAttribute('title')); const raw=(te&&(te.getAttribute('title')||te.innerText))||''; const f=fold(raw); if(f && (f===want || f.indexOf(want.slice(0,12))===0 || want.indexOf(f.slice(0,12))===0)){ e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect(); if(b.width>10&&b.height>10){ const tgt=e.querySelector('[role=gridcell],[data-testid=\"cell-frame-container\"]')||e; const opts={bubbles:true,cancelable:true,view:window,clientX:Math.round(b.left+b.width/2),clientY:Math.round(b.top+b.height/2)}; tgt.dispatchEvent(new MouseEvent('mousedown',opts)); tgt.dispatchEvent(new MouseEvent('mouseup',opts)); tgt.dispatchEvent(new MouseEvent('click',opts)); return JSON.stringify({found:true,x:Math.round(b.left+b.width/2),y:Math.round(b.top+b.height/2),raw}); } } } return '{}'; })()")) || {};
    if (res.found) hit = res;
  }
  if (!hit) { await clearSearch(); return false; }
  await nap(850);
  let hdr = String(await ev("(() => ((document.querySelector('#main header')||{}).innerText||'').slice(0,120))()") || "");
  if (!matchesTitle(hdr, name)) {
    await tools.browse.click({ tab: TAB, x: hit.x, y: hit.y });
    await nap(900);
    hdr = String(await ev("(() => ((document.querySelector('#main header')||{}).innerText||'').slice(0,120))()") || "");
  }
  await clearSearch();
  return matchesTitle(hdr, name);
}
async function harvestCurrentChat() {
  // Scan #main messages first, then open right info drawer -> Media, links and docs -> Links tab (NEVER Invite via link!)
  const extractExpr = "(() => { const re=/chat\\.whatsapp\\.com\\/(?:invite\\/)?([A-Za-z0-9]{14,24})/gi; const seen={}; const out=[]; function scan(root){ if(!root) return; for(const a of root.querySelectorAll('a[href*=\"chat.whatsapp.com\"]')){ let m; re.lastIndex=0; while((m=re.exec(a.getAttribute('href')||''))!==null){ if(!seen[m[1]]){seen[m[1]]=1;out.push(m[1]);} } } let m; re.lastIndex=0; while((m=re.exec(root.innerText||''))!==null){ if(!seen[m[1]]){seen[m[1]]=1;out.push(m[1]);} } } scan(document.querySelector('#main')); scan(document.querySelector('[data-testid=\"drawer-right\"]')||document.querySelector('section[aria-label*=\"Media\" i]')||document.querySelector('section[aria-label*=\"Medya\" i]')); return JSON.stringify({codes:out}); })()";
  let codes = (pJson(await ev(extractExpr)) || {}).codes || [];
  // Click #main header to open group info drawer, then ONLY click Media/Links button (NEVER Invite!)
  await ev("(() => { const h=document.querySelector('#main header [role=\"button\"],#main header span[title]'); if(h) h.click(); return 'H'; })()");
  await nap(650);
  const clickedMedia = String(await ev("(() => { const els=[...document.querySelectorAll('button,[role=\"button\"],div[tabindex]')]; for(const e of els){ const t=((e.innerText||'')+' '+(e.getAttribute('aria-label')||'')).toLowerCase(); if(/invite|davet/.test(t)) continue; if(/media, links|medya, ba[gğ]lant|links and docs|ba[gğ]lant[iı]lar ve belge/.test(t)){ e.click(); return 'M'; } } return 'NO'; })()") || "");
  if (clickedMedia === "M") {
    await nap(600);
    await ev("(() => { const tabs=[...document.querySelectorAll('button,[role=\"tab\"]')]; for(const b of tabs){ const t=((b.innerText||'')+' '+(b.getAttribute('aria-label')||'')).trim().toLowerCase(); if(t==='links'||t==='bağlantılar'||t==='baglantilar'){ b.click(); return 'L'; } } return 'NO'; })()");
    await nap(700);
    // v7 Virtual Scroll: scroll the Links drawer 6 steps to harvest full shared link history!
    for (let si = 0; si < 6; si++) {
      const more = (pJson(await ev(extractExpr)) || {}).codes || [];
      for (const c of more) { if (codes.indexOf(c) < 0) codes.push(c); }
      const atEnd = String(await ev("(() => { const d=document.querySelector('[data-testid=\"drawer-right\"]')||document.querySelector('section[aria-label*=\"Media\" i]')||document.querySelector('section[aria-label*=\"Medya\" i]'); if(!d) return 'END'; const sc=[...d.querySelectorAll('div')].find(x=>x.scrollHeight>x.clientHeight+40); if(!sc) return 'END'; const b=sc.scrollTop; sc.scrollTop=Math.min(sc.scrollHeight,b+520); return (sc.scrollTop===b)?'END':'MORE'; })()") || "END");
      if (atEnd === "END") break;
      await nap(320);
    }
    try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {}
    await nap(250);
  }
  try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {}
  return codes;
}

// 6) STAGE 0 — Global WhatsApp Message Search for "chat.whatsapp.com" across ALL 289+ joined chats in ~10s!
//    (ZERO new WA tabs, ZERO reload, ZERO Group info clicks; skips LINK/HajjBot channels!)
const harvested = [];
const harvestMap = {};
st.global_search_codes = 0;
try {
  await clearSearch();
  const sOk = String(await ev("(() => { const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side input[type=\"text\"]','#side input','#side [role=\"textbox\"][contenteditable=\"true\"]']; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10){ e.focus(); const q='chat.whatsapp.com'; if(e.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(e,q); else e.value=q; e.dispatchEvent(new Event('input',{bubbles:true})); } else { document.execCommand('selectAll',false,null); document.execCommand('insertText',false,q); } return 'OK'; } } } return 'NO'; })()") || "");
  if (sOk === "OK") {
    await nap(1600);
    for (let gi = 0; gi < 16 && (Date.now() - T0) < (BUDGET_MS - 18000); gi++) {
      const batch = pJson(await ev("(() => { const re=/chat\\.whatsapp\\.com\\/(?:invite\\/)?([A-Za-z0-9]{14,24})/gi; const out=[]; const cells=[...document.querySelectorAll('#pane-side [data-testid=\"cell-frame-container\"],#pane-side [role=listitem],#pane-side [role=row]')]; for(const c of cells){ const txt=c.innerText||''; const te=c.querySelector('[data-testid=\"cell-frame-title\"]')||c.querySelector('span[title]'); const chat=((te&&(te.getAttribute('title')||te.innerText))||'').trim(); if(/^(link|hajjbot|opencode|ajanlar|comptia)/i.test(chat)) continue; let m; re.lastIndex=0; while((m=re.exec(txt))!==null){ out.push({code:m[1],chat:chat.slice(0,80)}); } } const p=document.querySelector('#pane-side'); let end=true; if(p){ const b=p.scrollTop; p.scrollTop=Math.min(p.scrollHeight,b+420); end=(p.scrollTop===b||p.scrollTop+p.clientHeight>=p.scrollHeight-4); } return JSON.stringify({items:out,end}); })()")) || { items: [], end: true };
      for (const it of (batch.items || [])) {
        if (it.code && !harvestMap[it.code]) {
          harvestMap[it.code] = it.chat || "wa-global-search";
          harvested.push(it.code);
          st.global_search_codes++;
        }
      }
      if (batch.end) break;
      await nap(320);
    }
    await clearSearch();
  }
} catch (e) { st.errors.push("gsearch:" + String(e).slice(0, 60)); }

// 6B) Walk next cursor slice for deep Media -> Links inspection
const cursor = await readJ(CURSOR_PATH, { offset: 0, total_runs: 0 });
let offset = Number(cursor.offset || 0) % allChats.length;
for (let i = 0; i < BATCH_SIZE && (Date.now() - T0) < BUDGET_MS; i++) {
  try {
    const hb = await tools.hajjbot.hajjbot_tab_lease({ action: "heartbeat", owner: "wa_scan", token: LEASE, lease_seconds: LEASE_SEC, tab_id: TAB, state: "ok" });
    if (hb && hb.should_yield) { st.skip = "yielded_to:" + (hb.yield_to || "join"); break; }
  } catch (e) {}
  const chat = allChats[(offset + i) % allChats.length];
  const ok = await openMemberChat(chat.name);
  if (!ok) continue;
  st.chats_scanned++;
  const found = await harvestCurrentChat();
  const fk = fold(chat.name);
  graph.chats = graph.chats || {};
  graph.chats[fk] = graph.chats[fk] || { name: chat.name, scans: 0, raw_codes: 0, new_codes: 0 };
  graph.chats[fk].scans++;
  graph.chats[fk].raw_codes += found.length;
  for (const c of found) {
    if (!harvestMap[c]) {
      harvestMap[c] = chat.name;
      harvested.push(c);
    }
  }
}
st.raw_codes = harvested.length;
cursor.offset = (offset + BATCH_SIZE) % allChats.length;
cursor.total_runs = Number(cursor.total_runs || 0) + 1;
cursor.last_run_at = st.at;
await writeJ(CURSOR_PATH, cursor);

// 7) Pre-dedupe against SQLite and persist genuinely fresh codes for DOĞRULAMA + KATILIM!
if (harvested.length > 0) {
  const chk = await tools.hajjbot.hajjbot_check_codes({ codes: harvested });
  const fresh = (chk && Array.isArray(chk.new_codes)) ? chk.new_codes : [];
  st.new_codes = fresh.length;
  if (fresh.length > 0) {
    const payload = fresh.map(function (c) {
      const originChat = harvestMap[c] || "";
      const fk = fold(originChat);
      if (graph.chats && graph.chats[fk]) graph.chats[fk].new_codes++;
      return {
        code: c,
        url: "https://chat.whatsapp.com/" + c,
        source: "wa-chat-links-snowball",
        hint: "Snowball from " + originChat,
        found_at: st.at
      };
    });
    await writeJ(OUT_FILE, payload);
    // v7: Pipe fresh codes IMMEDIATELY into Rust smart-ingest v7 so eligible_tr jumps in <3s!
    try {
      const batchTxtPath = ROOT + "\\logs\\outbox\\wa_snowball_batch.txt";
      await tools.write({ path: batchTxtPath, content: fresh.map(function (c) { return "https://chat.whatsapp.com/" + c; }).join("\n") + "\n" });
      const ig = await tools.shell({ command: '& "' + HJ_EXE + '" --compact ingest-smart --file "' + batchTxtPath + '" --source "wa-chat-links-snowball" --hint "WA-Snowball-v7" --apply', timeout: 45000 });
      const igObj = pJson((ig && ig.output) || "");
      if (igObj) st.accepted_tr = Number(igObj.accepted_tr || 0);
    } catch (e) {}
    // Ingest+validate fresh snowball codes cleanly into SQLite via canonical `ingest --raw`!
    const outTxt = ROOT + "\\logs\\outbox\\wa_snowball_batch.txt";
    await tools.write({ path: outTxt, content: payload.slice(0, 30).map(function (x) { return x.url; }).join("\n") + "\n" });
    try {
      await tools.shell({ command: 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + ROOT + '\\scripts\\wa.ps1" ingest "' + outTxt + '" --raw --lang tr --region Turkiye --source wa-chat-links-snowball --hint "WA Snowball Media->Links" --json', timeout: 45000 });
    } catch (e) {}
  }
}
await writeJ(GRAPH_PATH, graph);
return await finish();
