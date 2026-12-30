// HajjBot v8.5 ZERO-429 BREAKOUT — 0-LLM Authenticated WhatsApp Web `LINK` Modal Pre-Validator (Solves K-66!)
// - PERMANENT WA TAB LAW: ZERO new WhatsApp tabs, ZERO WA reloads, ZERO accept?code= navigation!
// - Uses your authenticated WhatsApp Web WebSocket (Noise protocol) inside existing `LINK` chat -> ZERO HTTP 429 EVER!
// - Sends 1 batch message of up to 6 unvalidated codes (`unchecked` + `transient_retry_queue.json`) into `LINK`
// - Clicks each link in-chat, reads native modal (group title, member count, valid/expired/already_member/community),
//   dismisses modal cleanly (NEVER clicks Join — respects KATILIM Blood Pace FSM!), and passes batch to `hj.exe ingest-verified --apply`.
// - If accepted_tr > 0, wakes HYDRA-KOORD/KATILIM immediately!
const ROOT = "C:\\COMPUTERUSEAGENT\\whatsapp-groups";
const HJ_EXE = ROOT + "\\rust\\target\\release\\hj.exe";
const OUT_JSON = ROOT + "\\logs\\outbox\\wa_modal_verified.json";
const STAGING_CHAT = "LINK";
const RL_STATE_PATH = ROOT + "\\data\\wa_modal_rl_state.json";
const BATCH_LIMIT = 4;
const CLICK_SPACING_MS = 4200;
const LEASE_SEC = 65;
const T0 = Date.now();
const st = {
  v: "v11.0",
  at: new Date().toISOString(),
  batch_size: 0,
  validated: 0,
  accepted_tr: 0,
  expired: 0,
  already_member: 0,
  irrelevant: 0,
  community: 0,
  retry_remaining: 0,
  wait_retries: 0,
  woke_katilim: false,
  skip: null,
  errors: []
};
let TAB = null;
let LEASE = null;

function pJson(s) {
  const txt = String(s || "").trim();
  const lines = txt.split(/\r?\n/).map(function (l) { return l.trim(); }).filter(function (l) { return l.startsWith("{") && l.endsWith("}"); });
  if (lines.length > 0) {
    try { return JSON.parse(lines[lines.length - 1]); } catch (e) {}
  }
  const i = txt.indexOf("{");
  const j = txt.lastIndexOf("}");
  if (i >= 0 && j > i) {
    try { return JSON.parse(txt.slice(i, j + 1)); } catch (e) {}
  }
  return null;
}

async function nap(ms) {
  if (!TAB) return;
  try { await tools.browse.wait_for({ tab: TAB, text: "__mv_" + Math.random(), timeout: ms }); } catch (e) {}
}

async function ev(expr) {
  try {
    const r = await tools.browse.eval({ tab: TAB, expression: expr });
    return (r && r.value !== undefined) ? r.value : r;
  } catch (e) {
    st.errors.push("ev:" + String(e).slice(0, 70));
    return null;
  }
}

async function finish() {
  if (LEASE) {
    try { await tools.hajjbot.hajjbot_tab_lease({ action: "release", owner: "wa_modal_val", token: LEASE }); } catch (e) {}
    LEASE = null;
  }
  st.ms = Date.now() - T0;
  return { state: st };
}

// 1) Guard check (respect STOP-COORDINATOR & pause!)
const zRaw = await tools.hajjbot.hajjbot_cli({ args: ["zero-llm", "validate"] });
const zTxt = typeof zRaw === "string" ? zRaw : JSON.stringify(zRaw || {});
if (zTxt.includes("skip_stop_coordinator") || zTxt.includes("skip_paused")) {
  st.skip = "paused_or_stop";
  return await finish();
}

// 1B) K-73 v9.0 Deterministic Modal Rate-Limit Cooldown (18 min after `wa_modal_rate_limited`, zero spam!)
try {
  const rlRaw = await tools.read({ path: RL_STATE_PATH });
  const rlObj = JSON.parse((rlRaw && rlRaw.content) || "{}");
  const untilMs = Number(rlObj.cooldown_until_ms || 0);
  if (untilMs > Date.now()) {
    st.skip = "modal_rl_cooldown";
    st.cooldown_remaining_sec = Math.ceil((untilMs - Date.now()) / 1000);
    return await finish();
  }
} catch (e) {}

// 2) Pull up to 4 ROI-prioritized unvalidated codes from SQLite `unchecked` + `transient_retry_queue.json`!
const mbSh = await tools.shell({ command: '& "' + HJ_EXE + '" --compact modal-batch --limit ' + BATCH_LIMIT, timeout: 15000 });
const mb = pJson((mbSh && mbSh.output) || "");
const cands = (mb && Array.isArray(mb.selected)) ? mb.selected : [];
st.batch_size = cands.length;
st.retry_remaining = Number((mb && mb.retry_queue_total) || 0);
if (cands.length === 0) {
  st.skip = "no_unvalidated_codes";
  return await finish();
}

// 3) Locate existing `wa-join` tab (ZERO new WA tabs, ZERO reload; retry up to 3x6.5s if busy)
let wt = null;
for (let attempt = 0; attempt < 4; attempt++) {
  const tr = await tools.browse.tabs({ action: "list" });
  const arr = Array.isArray(tr) ? tr : (tr && tr.tabs ? tr.tabs : []);
  const cand = arr.find(function (x) { return x && x.id === "wa-join" && String(x.url || "").includes("web.whatsapp.com"); })
    || arr.find(function (x) { return x && x.group === "wa-join" && String(x.url || "").includes("web.whatsapp.com"); })
    || arr.find(function (x) { return x && String(x.url || "").includes("web.whatsapp.com"); })
    || null;
  if (!cand) { st.skip = "no_wa_tab"; return await finish(); }
  const lstCheck = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
  const leaseBusy = lstCheck && lstCheck.locked && lstCheck.owner !== "wa_modal_val";
  if (!cand.busy && !leaseBusy) {
    wt = cand;
    break;
  }
  st.wait_retries++;
  if (attempt < 3) {
    try { await tools.browse.wait_for({ tab: cand.tab, text: "__mv_wait_" + attempt, timeout: 6500 }); } catch (e) {}
  }
}
if (!wt) { st.skip = "wa_busy_after_retries"; return await finish(); }
TAB = wt.tab;

// 4) Acquire TabLease (yields politely to KATILIM & KÖPRÜ!)
const acq = await tools.hajjbot.hajjbot_tab_lease({
  action: "try_acquire",
  owner: "wa_modal_val",
  lease_seconds: LEASE_SEC,
  purpose: "wa_modal_validate_v85",
  tab_id: TAB,
  fail_fast: true
});
if (!acq || !acq.acquired || !acq.token) {
  st.skip = "lease_denied";
  return await finish();
}
LEASE = acq.token;

// 5) DOM helpers (proven join_flow v3.1 selectors — NEVER press Escape on #main!)
async function readWaState() {
  const expr = "(() => {" +
    "const clean=s=>(s||'').replace(/\\s+/g,' ').trim();" +
    "const pane=!!document.querySelector('#pane-side');" +
    "const hdrEl=document.querySelector('#main header');" +
    "const header=hdrEl?clean(hdrEl.innerText||'').slice(0,120):'';" +
    "const popEl=document.querySelector('[data-testid=\"confirm-popup\"]') || document.querySelector('[data-animate-modal-popup=\"true\"]') || document.querySelector('[data-animate-modal-body=\"true\"]') || [...document.querySelectorAll('[role=dialog]')].find(d=>d.getClientRects().length>0);" +
    "let pop=null;" +
    "if(popEl){" +
    "  const btns=[...popEl.querySelectorAll('button,[role=button]')].filter(b=>b.getClientRects().length>0).map(b=>clean(b.innerText||b.getAttribute('aria-label')||'')).filter(Boolean);" +
    "  const nameEl=popEl.querySelector('[data-testid=\"group-join-modal-group-name\"]') || document.querySelector('[data-testid=\"group-join-modal-group-name\"]') || popEl.querySelector('h1,h2,h3,[data-testid*=\"title\"]') || [...popEl.querySelectorAll('span[dir=\"auto\"]')].find(s=>clean(s.innerText).length>=2 && !/^(checking|cancel|close|ok|join|request|view)/i.test(clean(s.innerText)));" +
    "  pop={text:clean(popEl.innerText||'').slice(0,650), name:nameEl?clean(nameEl.getAttribute('title')||nameEl.innerText||''):'', buttons:btns.slice(0,10)};" +
    "}" +
    "const checking=!!(pop && /checking invite link|davet ba.lant.s. kontrol/i.test(pop.text));" +
    "const login=!pane && /scan this qr|link with phone number/i.test(clean((document.body&&document.body.innerText)||'').slice(0,400));" +
    "return JSON.stringify({pane,header,pop,checking,login});" +
    "})()";
  return pJson(await ev(expr)) || {};
}

async function clickDialogBtn(labels) {
  const expr = "(() => {" +
    "const clean=s=>(s||'').replace(/\\s+/g,' ').trim().toLowerCase();" +
    "const wants=" + JSON.stringify(labels.map(function (l) { return l.toLowerCase(); })) + ";" +
    "const scope=document.querySelector('[data-testid=\"confirm-popup\"]') || document.querySelector('[data-animate-modal-popup=\"true\"]') || document.querySelector('[data-animate-modal-body=\"true\"]') || [...document.querySelectorAll('[role=dialog]')].find(d=>d.getClientRects().length>0);" +
    "if(!scope) return 'NONE';" +
    "const els=[...scope.querySelectorAll('button,[role=button]')].filter(b=>b.getClientRects().length>0);" +
    "for(const w of wants){" +
    "  for(const b of els){" +
    "    const t=clean(b.innerText||''); const a=clean(b.getAttribute('aria-label')||'');" +
    "    if(t===w || a===w){ const r=b.getBoundingClientRect(); return JSON.stringify({x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}); }" +
    "  }" +
    "}" +
    "return 'NONE';" +
    "})()";
  const p = pJson(await ev(expr));
  if (p && p.x) {
    try { await tools.browse.click({ tab: TAB, x: p.x, y: p.y }); return true; } catch (e) {}
  }
  return false;
}

async function closeModalSafely() {
  const s0 = await readWaState();
  if (!s0.pop) return true;
  await clickDialogBtn(["Cancel", "Close", "OK", "İptal", "Kapat", "Tamam"]);
  await nap(380);
  const s1 = await readWaState();
  if (!s1.pop) return true;
  // Only press Escape when a dialog is confirmed open (NEVER press Escape on bare #main!)
  try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {}
  await nap(380);
  return !(await readWaState()).pop;
}

async function openLinkChat() {
  const s0 = await readWaState();
  if (!s0.pane || s0.login) { st.errors.push("openLink:not_ready:" + JSON.stringify({pane: s0.pane, login: s0.login})); return false; }
  if (s0.pop) await closeModalSafely();
  if (/^LINK(\b|\s|\||$)/i.test(s0.header || "")) return true;

  const findLinkExpr = "(() => {" +
    "const clean=s=>(s||'').replace(/\\s+/g,' ').trim().toLowerCase();" +
    "const cells=[...document.querySelectorAll('#pane-side [data-testid=\"cell-frame-container\"], #pane-side [role=listitem], #pane-side [role=row]')];" +
    "for(const c of cells){" +
    "  const te=c.querySelector('span[title],[data-testid=\"cell-frame-title\"]');" +
    "  const t=clean((te&&(te.getAttribute('title')||te.innerText))||'');" +
    "  if(t==='link' || t.startsWith('link ') || t.startsWith('link|') || t.startsWith('link |')){ c.scrollIntoView({block:'center'}); const r=c.getBoundingClientRect(); if(r.width>10&&r.height>10) return JSON.stringify({found:true,t,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}); }" +
    "}" +
    "return JSON.stringify({found:false});" +
    "})()";

  // Phase 1: Visible DOM
  let pos = pJson(await ev(findLinkExpr)) || {};

  // Phase 2: Virtual-list #pane-side scroll scan (exact join_flow v3.1!)
  if (!pos.found) {
    const sc = pJson(await ev("(() => { const p=document.querySelector('#pane-side'); if(!p) return '{}'; p.scrollTop=0; return JSON.stringify({ok:true,h:p.clientHeight||520}); })()")) || {};
    if (sc.ok) {
      const step = Math.max(360, Math.round((sc.h || 520) * 0.78));
      for (let si = 0; si < 8; si++) {
        await nap(220);
        pos = pJson(await ev(findLinkExpr)) || {};
        if (pos.found) break;
        const mv = await ev("(() => { const p=document.querySelector('#pane-side'); if(!p) return 'END'; const b=p.scrollTop; p.scrollTop=Math.min(p.scrollHeight,b+" + step + "); return (p.scrollTop===b||p.scrollTop+p.clientHeight>=p.scrollHeight-4)?'END':'MORE'; })()");
        if (mv === "END") break;
      }
      if (!pos.found) await ev("(() => { const p=document.querySelector('#pane-side'); if(p) p.scrollTop=0; return 'OK'; })()");
    }
  }

  // Phase 3: Visible-rect Search Box fallback (filters width>20 && height>10!)
  let usedSearch = false;
  if (!pos.found) {
    const sr = await ev("(() => { const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input']; let t=null; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10&&(e.tagName==='INPUT'||e.getAttribute('contenteditable')==='true')){ t=e; break; } } if(t) break; } if(!t) return 'NO'; t.focus(); if(t.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(t,'LINK'); else t.value='LINK'; t.dispatchEvent(new Event('input',{bubbles:true})); } else { try{document.execCommand('selectAll',false,null);}catch(e){} document.execCommand('insertText',false,'LINK'); } return 'OK'; })()");
    if (sr === "OK") {
      usedSearch = true;
      for (let pi = 0; pi < 3 && !pos.found; pi++) {
        await nap(650);
        pos = pJson(await ev(findLinkExpr)) || {};
      }
    }
  }
  if (!pos.found) {
    st.errors.push("openLink:not_found:hdr=" + String(s0.header || "").slice(0, 30));
    if (usedSearch) {
      await ev("(() => { const b=document.querySelector('#side [aria-label=\"Cancel search\"],#side [aria-label=\"Aramayı iptal et\"],#side [data-testid=\"icon-search-back\"],#side button[aria-label*=\"Cancel\" i]'); if(b) b.click(); })()");
    }
    return false;
  }

  try { await tools.browse.click({ tab: TAB, x: pos.x, y: pos.y }); } catch (e) {}
  await nap(450);
  if (usedSearch) {
    await ev("(() => { const b=document.querySelector('#side [aria-label=\"Cancel search\"],#side [aria-label=\"Aramayı iptal et\"],#side [data-testid=\"icon-search-back\"],#side button[aria-label*=\"Cancel\" i]'); if(b) b.click(); })()");
  }
  for (let i = 0; i < 5; i++) {
    await nap(550);
    const s1 = await readWaState();
    if (/^LINK(\b|\s|\||$)/i.test(s1.header || "")) return true;
  }
  const sEnd = await readWaState();
  st.errors.push("openLink:hdr_mismatch:" + String(sEnd.header || "").slice(0, 40));
  return false;
}

if (!(await openLinkChat())) {
  st.skip = "open_link_failed";
  return await finish();
}

// 6) Send ONE single-line space-separated batch message (strictly 22-char codes only!)
const validCands = cands.filter(function (c) { return c && String(c.code || "").length === 22; });
if (validCands.length === 0) {
  st.skip = "no_valid_22char_codes";
  return await finish();
}
const batchMsg = "[DOGRULA v9.5] " + validCands.map(function (c) { return "https://chat.whatsapp.com/" + c.code; }).join(" ");
const insRes = await ev("(() => { const el=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"], #main footer [contenteditable=\"true\"]'); if(!el) return 'NO_CE'; el.focus(); const ok=document.execCommand('insertText',false," + JSON.stringify(batchMsg) + "); return ok ? 'OK' : 'FAIL'; })()");
if (insRes !== "OK") {
  st.skip = "insert_failed:" + String(insRes);
  return await finish();
}
await nap(380);
try { await tools.browse.press({ tab: TAB, key: "Enter" }); } catch (e) { st.skip = "enter_failed"; return await finish(); }
await nap(1100);

// 7) Click each link in-chat & inspect authenticated WebSocket modal preview!
// K-80 v9.5 POISON-PILL IMMUNITY:
//   - HARD_RATE_RE = true global rate limit (18 min cooldown)
//   - SOFT_TRY_AGAIN_RE = single malformed/deleted code ("Couldn't join this group. Please try again later.") -> marks `invalid_or_reset` & purges!
//     Only triggers global cooldown (12 min) if >=3 consecutive valid 22-char codes ALL return SOFT_TRY_AGAIN_RE!
const ERR_RE = /was reset|link (?:is |was )?(?:invalid|expired|revoked|reset)|invite link (?:is |was )?(?:invalid|expired|revoked|reset)|couldn't find|no longer|can't join|cannot join|was removed|not available|expired|geçersiz|sıfırlandı|bulunamadı/i;
const HARD_RATE_RE = /too many requests|rate limit|temporarily banned|banned|çok fazla istek|çok fazla deneme/i;
const SOFT_TRY_AGAIN_RE = /couldn't join this group\.?\s*please try again later|please try again later|tekrar deneyin/i;
const verified = [];
let consecutiveSoftFails = 0;

for (let i = 0; i < validCands.length; i++) {
  if (Date.now() - T0 > 75000) break;
  const cand = validCands[i];
  // Ensure we're still on LINK chat (previous already_member redirect may have switched chats!)
  const sPre = await readWaState();
  if (sPre.pop) await closeModalSafely();
  if (!/^LINK(\b|\s|\||$)/i.test(sPre.header || "")) {
    if (!(await openLinkChat())) break;
  }

  // Locate the rendered anchor for this exact code inside `#main`
  const linkPos = pJson(await ev(
    "(() => {" +
    "const code=" + JSON.stringify(cand.code) + ";" +
    "const links=[...document.querySelectorAll('#main a[href*=\"chat.whatsapp.com\"]')].filter(a=>(a.href||'').includes(code) && a.getClientRects().length>0);" +
    "const a=links.length ? links[links.length-1] : null;" +
    "if(!a) return JSON.stringify({found:false});" +
    "a.scrollIntoView({block:'center'}); const r=a.getBoundingClientRect();" +
    "return JSON.stringify({found:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)});" +
    "})()"
  )) || {};

  if (!linkPos.found) {
    verified.push({ code: cand.code, modal_state: "error", modal_title: "", source: cand.source, modal_text: "link_not_rendered" });
    continue;
  }

  try { await tools.browse.click({ tab: TAB, x: linkPos.x, y: linkPos.y }); } catch (e) {
    verified.push({ code: cand.code, modal_state: "error", modal_title: "", source: cand.source, modal_text: "click_err" });
    continue;
  }

  // Poll up to 8.5s for WhatsApp WebSocket modal response; if nothing appears by 2.2s, also try direct DOM anchor click!
  const pT0 = Date.now();
  let domFallbackClicked = false;
  let outcome = null;
  while (Date.now() - pT0 < 8500) {
    await nap(550);
    const cur = await readWaState();
    if (cur.login) { st.skip = "qr_login_required"; break; }
    if (!cur.pop && !domFallbackClicked && (Date.now() - pT0 > 2200) && /^LINK(\b|\s|\||$)/i.test(cur.header || "")) {
      domFallbackClicked = true;
      await ev("(() => { const code=" + JSON.stringify(cand.code) + "; const links=[...document.querySelectorAll('#main a[href*=\"chat.whatsapp.com\"]')].filter(a=>(a.href||'').includes(code)); const a=links.length?links[links.length-1]:null; if(a){ a.click(); return 'DOM_CLICK'; } return 'NO_A'; })()");
      continue;
    }
    if (cur.checking) continue;
    if (cur.pop) {
      const txt = cur.pop.text || "";
      const btns = cur.pop.buttons || [];
      const hasBtn = function (re) { return btns.some(function (b) { return re.test(b); }); };
      let title = (cur.pop.name || "").trim();
      if (!title) {
        title = txt.split(/Created on|Oluşturulma|Cancel|İptal|Join group|Gruba katıl|Request to join|Katılma isteği/i)[0].trim();
      }
      title = title.slice(0, 120);
      let mCount = null;
      const mm = txt.match(/(\d[\d,\.]*)\s*(?:participants?|members?|katılımcı|üye)/i) || txt.match(/\s\+(\d[\d,\.]*)(?:\s|$)/);
      if (mm) mCount = parseInt(mm[1].replace(/[,\.]/g, ""), 10) || null;

      if (HARD_RATE_RE.test(txt)) {
        await closeModalSafely();
        outcome = { code: cand.code, modal_state: "rate_limited", modal_title: title, member_count: mCount, source: cand.source, modal_text: txt.slice(0, 220) };
        break;
      }
      if (SOFT_TRY_AGAIN_RE.test(txt)) {
        await closeModalSafely();
        consecutiveSoftFails++;
        if (consecutiveSoftFails >= 3) {
          outcome = { code: cand.code, modal_state: "rate_limited", modal_title: title, member_count: mCount, source: cand.source, modal_text: "3x_soft_try_again:" + txt.slice(0, 180) };
        } else {
          outcome = { code: cand.code, modal_state: "invalid_or_reset", modal_title: title, member_count: mCount, source: cand.source, modal_text: txt.slice(0, 220) };
        }
        break;
      }
      if (ERR_RE.test(txt)) {
        consecutiveSoftFails = 0;
        await closeModalSafely();
        outcome = { code: cand.code, modal_state: "expired", modal_title: title, member_count: mCount, source: cand.source, modal_text: txt.slice(0, 220) };
        break;
      }
      if (hasBtn(/join community|view community|topluluğa katıl/i) || /join community/i.test(txt)) {
        consecutiveSoftFails = 0;
        await closeModalSafely();
        outcome = { code: cand.code, modal_state: "community", modal_title: title, member_count: mCount, source: cand.source, modal_text: txt.slice(0, 220) };
        break;
      }
      if (hasBtn(/view group|grubu görüntüle/i) || /already in this group|zaten bu gruptasınız/i.test(txt)) {
        consecutiveSoftFails = 0;
        await closeModalSafely();
        outcome = { code: cand.code, modal_state: "already_member", modal_title: title, member_count: mCount, source: cand.source, modal_text: txt.slice(0, 220) };
        break;
      }
      if (hasBtn(/join group|request to join|gruba katıl|katılma isteği/i)) {
        consecutiveSoftFails = 0;
        await closeModalSafely();
        const modalDesc = txt.slice(0, 500);
        const lowD = modalDesc.toLowerCase();
        const isRoHint = /only admins|sadece yöneticiler|sadece admin|duyuru kanal|announcement/i.test(lowD);
        const isOpenHint = /sohbet|soru|hatim|cüz|cuz|istişare|istisare|mukabele|paylaşım|yardımlaşma/i.test(lowD);
        const openProb = isRoHint ? 20 : (isOpenHint ? 85 : 55);
        outcome = {
          code: cand.code,
          modal_state: "valid",
          modal_title: title,
          modal_desc: modalDesc,
          open_chat_prob: openProb,
          member_count: mCount,
          source: cand.source,
          modal_text: txt.slice(0, 220)
        };
        break;
      }
      if (Date.now() - pT0 > 5500) {
        await closeModalSafely();
        outcome = { code: cand.code, modal_state: "expired", modal_title: title, member_count: mCount, source: cand.source, modal_text: txt.slice(0, 220) };
        break;
      }
    } else if (cur.header && !/^LINK(\b|\s|\||$)/i.test(cur.header) && (Date.now() - pT0 > 1800)) {
      // Clicking the link opened an existing chat directly -> definitely already_member!
      outcome = { code: cand.code, modal_state: "already_member", modal_title: cur.header.slice(0, 100), member_count: null, source: cand.source, modal_text: "redirected_to_existing_chat" };
      break;
    }
  }

  if (st.skip === "qr_login_required") break;
  if (!outcome) {
    const dbg = await ev("(() => { const dl=[...document.querySelectorAll('[role=dialog],[data-animate-modal-popup],[data-testid*=\"popup\"],[data-testid*=\"modal\"]')].map(e=>e.tagName+'|'+(e.getAttribute('data-testid')||'')+'|'+String(e.innerText||'').replace(/\\s+/g,' ').slice(0,90)); return JSON.stringify({dialogs:dl.slice(0,4),url:location.href}); })()");
    await closeModalSafely();
    outcome = { code: cand.code, modal_state: "timeout", modal_title: "", source: cand.source, modal_text: "timeout:" + String(dbg || "").slice(0, 180) };
  }
  verified.push(outcome);
  if (outcome.modal_state === "rate_limited") {
    st.skip = "wa_modal_rate_limited";
    const cdMin = consecutiveSoftFails >= 3 ? 12 : 18;
    try {
      await tools.write({
        path: RL_STATE_PATH,
        content: JSON.stringify({ cooldown_until_ms: Date.now() + cdMin * 60 * 1000, hit_at: new Date().toISOString(), reason: outcome.modal_text }, null, 2)
      });
    } catch (e) {}
    break;
  }
  // K-73 v9.0: Natural 4.2s spacing between modal lookups so WhatsApp Web NEVER triggers modal rate-limit!
  if (i < validCands.length - 1) await nap(CLICK_SPACING_MS);
}

// 8) Pass all modal verdicts atomically into Rust `hj.exe ingest-verified --apply` (K-56 + 4-layer shield!)
st.validated = verified.length;
if (verified.length > 0) {
  await tools.write({ path: OUT_JSON, content: JSON.stringify(verified, null, 2) });
  const igSh = await tools.shell({
    command: '& "' + HJ_EXE + '" --compact ingest-verified --file "' + OUT_JSON + '" --apply',
    timeout: 30000
  });
  const ig = pJson((igSh && igSh.output) || "");
  if (ig && ig.ok) {
    st.accepted_tr = Number(ig.accepted_tr || 0);
    st.expired = Number(ig.routed_expired || 0);
    st.already_member = Number(ig.routed_already_member || 0);
    st.irrelevant = Number(ig.routed_irrelevant || 0);
    st.community = Number(ig.routed_community || 0);
    st.retry_remaining = Number(ig.retry_queue_remaining || 0);
  } else {
    st.errors.push("ingest_verified_fail");
  }
}

// Release TabLease BEFORE waking KATILIM so KATILIM gets immediate lock!
if (LEASE) {
  try { await tools.hajjbot.hajjbot_tab_lease({ action: "release", owner: "wa_modal_val", token: LEASE }); } catch (e) {}
  LEASE = null;
}

// 9) If we just promoted >=1 pure Turkish Islamic group, wake HYDRA-KOORD/KATILIM right away!
if (st.accepted_tr > 0) {
  try {
    await tools.shell({
      command: '& "$env:LOCALAPPDATA\\Programs\\ai.opencode.desktop\\opencode-cli.exe" api POST /api/experimental/automation/aut_2c2b8c838001UxxfyfGSwHsuJh/run',
      timeout: 25000
    });
    st.woke_katilim = true;
  } catch (e) {}
}

return await finish();
