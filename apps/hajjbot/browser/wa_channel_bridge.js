// HajjBot APEX-FLEET v3.0 — Canonical 0-LLM Multi-Channel WhatsApp Bridge (browser/wa_channel_bridge.js)
// Replaces legacy scripts/comptia_bridge_code.js path; zero-LLM type:'code' compatible.
// HajjBot v3.2 — Cok-Kanalli WhatsApp Koprusu (CompTIA emekli; islem bazli ayri gruplar)
// - KALICI KULLANICI KURALI: Yeni WhatsApp sekmesi ASLA acma, mevcut WhatsApp sekmesini ASLA yenileme!
//   Sekme yoksa veya sagliksizsa tab-lease observe ile Koordinatoru bilgilendir ve temiz cik.
// - Benign WhatsApp "What's new / yenilik" modalini guvenle kapatir (gorunur rect + deny-list + cift kacisli \\s+)
// - config.json -> channels.groups dinamik okunur (Komut, Katilimlar, Durum & Rapor, Uyari & Watchdog, Arastirma, OpenCode)
// - 3 asamali virtual-list guvenli sohbet bulucu (gorunur DOM -> arama kutusu -> #pane-side derin scroll)
// - Shift+Enter satir-satir guvenli mesaj gonderimi (canli dogrulanmis)
// - Fail-closed Panel X-HajjBot-Token + Idempotency-Key + -ExecutionPolicy Bypass + sessiz sync yutma YOK
const ROOT = "C:\\COMPUTERUSEAGENT\\whatsapp-groups";
const WA = ROOT + "\\scripts\\wa.ps1";
const CFG = ROOT + "\\config.json";
const TOK_FILE = ROOT + "\\data\\web.token";
const OUT = ROOT + "\\logs\\comptia_outbox.json";
const IN = ROOT + "\\logs\\comptia_inbox.json";
const BST = ROOT + "\\logs\\comptia_bridge_state.json";
const LAST = ROOT + "\\logs\\comptia_bridge_last.json";
const st = { at: (typeof input !== "undefined" && input && input.now) || new Date().toISOString(), steps: [], errors: [], missing_chats: [] };
let EVAL_OK = (typeof tools !== "undefined" && tools && tools.browse && typeof tools.browse.eval === "function");

function parseJson(s) { const str = String(s || ""); const i = str.indexOf("{"); const j = str.lastIndexOf("}"); if (i < 0 || j < i) return null; try { return JSON.parse(str.slice(i, j + 1)); } catch (e) { return null; } }
function norm(s) { return String(s || "").replace(/\s+/g, " ").trim(); }
function sigOf(s) { return norm(s).replace(/[^0-9A-Za-zÇĞİÖŞÜçğıöşü ]/g, " ").replace(/\s+/g, " ").trim().toLowerCase(); }
// Emoji + TR katlama: 🤖/�� gibi emoji ve bozuk ?? onekleri atilir, Turkce imlaller ASCII'ye katlanir (kesin eslesme sinifi korunur)
function foldNorm(s) { return norm(s).toLowerCase().replace(/[\u{1F000}-\u{1FAFF}\u2600-\u27BF\uFE0F]/gu, " ").replace(/[^\p{L}\p{N} \/\u00B7&|:\-]/gu, " ").replace(/\s+/g, " ").trim().replace(/ş/g, "s").replace(/ğ/g, "g").replace(/ü/g, "u").replace(/ö/g, "o").replace(/ç/g, "c").replace(/ı/g, "i").replace(/i̇/g, "i"); }
async function sh(cmd, timeout) { try { const r = await tools.shell({ command: cmd, timeout: timeout || 15000 }); return String((r && r.output) || ""); } catch (e) { st.errors.push("sh:" + String(e).slice(0, 120)); return "ERR:" + String(e).slice(0, 150); } }
async function readJson(path, def) { try { const r = await tools.read({ path: path }); const c = (r && r.content) || ""; return JSON.parse(c); } catch (e) { return def; } }
async function writeJson(path, obj) { try { await tools.write({ path: path, content: JSON.stringify(obj, null, 2) }); return true; } catch (e) { st.errors.push("write:" + String(e).slice(0, 100)); return false; } }
async function finish() {
  st.eval_ok = EVAL_OK;
  if (LEASE_TOKEN) { try { await tools.hajjbot.hajjbot_tab_lease({ action: "release", owner: "bridge", token: LEASE_TOKEN }); } catch (e) {} LEASE_TOKEN = null; }
  try { await writeJson(LAST, st); } catch (e) {}
  // Round 5 EK: Tam teshis logs/comptia_bridge_last.json'da saklanir; LLM baglamina yalniz <300 B kompakt ozet doner!
  const compact = {
    at: st.at,
    sent: st.sent || 0,
    new_inbox: st.new_inbox || 0,
    outbox_before: st.outbox_before || 0,
    outbox_after: st.outbox_after !== undefined ? st.outbox_after : (st.outbox_before || 0),
    skip: st.skip || null,
    eval_ok: st.eval_ok,
    errors: (st.errors || []).slice(0, 3),
    missing_chats: (st.missing_chats || []).length,
    steps: (st.steps || []).slice(0, 3).map(function (s) { return { ch: s.channel, id: s.id, ack: s.ack_via }; }),
  };
  if (st.tab_lease_busy) compact.tab_lease_busy = st.tab_lease_busy;
  return { state: compact };
}

let LEASE_TOKEN = null;
async function leaseObserve(state, tabId) {
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      await tools.hajjbot.hajjbot_tab_lease({ action: "observe", owner: "bridge", state: (state === "blank_or_wrong_url" || state === "eval_error") ? "wa_not_ready" : state, tab_id: (tabId === undefined ? null : tabId), purpose: "bridge turu guvenli cikis" });
    }
  } catch (e) {}
}
let TAB = null;
async function nap(ms) { try { await tools.browse.wait_for({ tab: TAB, text: "__n_" + Math.random(), timeout: ms }); } catch (e) {} }
async function ev(expr, timeoutMs) {
  if (!EVAL_OK) return "ERR:eval_unavailable";
  const lim = Math.max(2000, Number(timeoutMs || 12000));
  let timer = null;
  try {
    const evalPromise = Promise.resolve().then(function () { return tools.browse.eval({ tab: TAB, expression: expr }); });
    let r = null;
    if (typeof setTimeout === "function") {
      r = await Promise.race([
        evalPromise,
        new Promise(function (_, rej) { timer = setTimeout(function () { rej(new Error("eval_timeout_" + lim + "ms")); }, lim); })
      ]);
    } else {
      // Round-21 E1: OpenCode Code-Mode QuickJS sandbox has no global setTimeout/clearTimeout
      r = await evalPromise;
    }
    return (r && r.value !== undefined) ? r.value : r;
  } catch (e) {
    const es = String(e).slice(0, 120);
    if (/Unknown identifier.*eval|eval is not a function/i.test(es)) EVAL_OK = false;
    st.errors.push("ev:" + es);
    return "ERR:" + es;
  } finally {
    if (timer && typeof clearTimeout === "function") clearTimeout(timer);
  }
}

const pageExpr = "(() => { const tS=performance.now(); const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();}; const pane=!!document.querySelector('#pane-side'); const popEl=[...document.querySelectorAll('[data-testid=\"confirm-popup\"], [role=dialog]')].find(function(e){const r=e.getBoundingClientRect(); return r.width>10&&r.height>10;}) || null; const pop=!!popEl; const pop_text=popEl?clean(popEl.innerText||'').slice(0,240):''; const pop_buttons=popEl?[...popEl.querySelectorAll('button,[role=button]')].filter(function(b){const r=b.getBoundingClientRect();return r.width>4&&r.height>4;}).map(function(b){return clean(b.innerText||b.getAttribute('aria-label')||'');}).filter(Boolean).slice(0,8):[]; const loadEl=!!document.querySelector('[data-testid=\"wa-web-loading-screen\"]'); const hdrEl=document.querySelector('#main header'); const header=hdrEl?clean(hdrEl.innerText||''):''; let load=loadEl; let other=false; let qr=false; let login=false; if(!pane || loadEl){ const body=clean((document.querySelector('#main')||document.body).innerText||'').slice(0,300); load=load || /Your messages are downloading/i.test(body); other=/open in another window/i.test(body); login=!pane && !load && /scan this qr|log in with phone number|link with phone number/i.test(body); qr=/Scan this QR|Log in with phone number|Link with phone number/i.test(body); } return JSON.stringify({scan_ms:Math.round(performance.now()-tS),u:location.href,load:load,pane:pane,pop:pop,pop_text:pop_text,pop_buttons:pop_buttons,other:other,login:login,qr:qr,header:header}); })()";

const CRITICAL_DIALOG_RE = /join group|join chat|view group|request to join|join community|view community|checking invite link|log out|çıkış yap|delete|sil|remove|kaldır|scan this qr|link with phone|use here|burada kullan|open in another window|too many|rate limit|banned|invite link|davet bağlantısı|security code/i;
const SAFE_DISMISS_LABELS = ["continue", "ok", "got it", "close", "not now", "dismiss", "skip", "tamam", "devam", "devam et", "anladım", "kapat", "şimdi değil", "atla"];

function isBenignDialog(popText, popButtons) {
  const txt = norm(popText || "");
  const btns = Array.isArray(popButtons) ? popButtons.map(function (b) { return norm(b); }).filter(Boolean) : [];
  if (CRITICAL_DIALOG_RE.test(txt + " " + btns.join(" "))) return false;
  return btns.some(function (b) { return SAFE_DISMISS_LABELS.indexOf(b.toLowerCase()) >= 0; });
}

async function dismissBenignDialog(ps) {
  const posRes = parseJson(await ev("(() => { const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();}; const wants=" + JSON.stringify(SAFE_DISMISS_LABELS) + "; const pop=[...document.querySelectorAll('[data-testid=\"confirm-popup\"], [role=dialog]')].find(function(e){const r=e.getBoundingClientRect();return r.width>10&&r.height>10;}); if(!pop) return JSON.stringify({ok:false}); const btns=[...pop.querySelectorAll('button,[role=button]')].filter(function(b){const r=b.getBoundingClientRect();return r.width>8&&r.height>8;}); for(const w of wants){ for(const b of btns){ const t=clean(b.innerText||'').toLowerCase(); const a=clean(b.getAttribute('aria-label')||'').toLowerCase(); if(t===w||a===w){ b.scrollIntoView({block:'center'}); const r=b.getBoundingClientRect(); return JSON.stringify({ok:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2),label:clean(b.innerText||b.getAttribute('aria-label')||'')}); } } } return JSON.stringify({ok:false}); })()")) || {};
  let clicked = "";
  if (posRes.ok) {
    try { await tools.browse.click({ tab: TAB, x: posRes.x, y: posRes.y }); clicked = posRes.label || "button"; } catch (e) { st.errors.push("benign_click:" + String(e).slice(0, 80)); }
    await nap(700);
  }
  let after = parseJson(await ev(pageExpr)) || {};
  if (after.pop && isBenignDialog(after.pop_text, after.pop_buttons)) {
    try { await tools.browse.press({ tab: TAB, key: "Escape" }); clicked = (clicked ? clicked + "+Esc" : "Escape"); } catch (e) {}
    await nap(500);
    after = parseJson(await ev(pageExpr)) || {};
  }
  st.dismissed_benign_dialog = { before_text: norm(ps.pop_text || "").slice(0, 120), button: clicked || "none", closed: !after.pop };
  return after;
}

function foldTr(s) {
  return String(s || "").replace(/\u0130/g, "i").replace(/I/g, "i").replace(/\u0131/g, "i").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[\u00b7\u2022\-|:]+/g, " ").replace(/\s+/g, " ").trim();
}
const TURN_START_MS = Date.now();
const TURN_BUDGET_MS = 28000;
const BRIDGE_LEASE_SEC = 45; // Round-22 F6: bridge max-hold adalet tavani (<=45sn, JOIN penceresini bloklamaz!)
st.phase_ms = { start_ms: TURN_START_MS };

async function notifyTabObserve(tabId, url, stateHint) {
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      await tools.hajjbot.hajjbot_tab_lease({
        action: "observe",
        owner: "bridge",
        state: String(stateHint || "missing"),
        tab_id: (tabId === null || tabId === undefined || String(tabId) === "") ? null : tabId,
        url: String(url || "").slice(0, 140),
        purpose: "bridge turu guvenli cikis"
      });
      return;
    }
  } catch (e) {}
  const parts = ['powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + WA + '" tab-lease observe --observer bridge --state ' + JSON.stringify(String(stateHint || "missing"))];
  if (tabId !== null && tabId !== undefined && String(tabId) !== "") {
    parts.push("--tab-id " + JSON.stringify(String(tabId)));
  }
  if (url) {
    parts.push("--url " + JSON.stringify(String(url).slice(0, 140)));
  }
  await sh(parts.join(" "), 10000);
}

function headerMatches(header, prefixes) {
  const h = foldNorm(header);
  if (!h) return false;
  return prefixes.some(function (p) {
    const lp = foldNorm(p);
    if (!lp) return false;
    return h === lp || h.indexOf(lp + " ") === 0 || h.indexOf(lp + "|") === 0 || h.indexOf(lp + "·") === 0 || h.indexOf(lp + "\n") === 0 || (lp.length >= 6 && h.indexOf(lp) === 0);
  });
}
function buildFindVisibleExpr(wantsJson) {
  return "(() => {" +
    "const clean=function(s){return (s||'').toLowerCase().replace(/[\u{1F000}-\u{1FAFF}\u2600-\u27BF\uFE0F]/gu,' ').replace(/[^\\p{L}\\p{N} \/\u00B7&|:\-]/gu,' ').replace(/\s+/g,' ').trim().replace(/ş/g,'s').replace(/ğ/g,'g').replace(/ü/g,'u').replace(/ö/g,'o').replace(/ç/g,'c').replace(/ı/g,'i');};" +
    "const fold=function(s){return String(s||'').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[\\u00b7\\u2022\\-|:]+/g,' ').replace(/\\s+/g,' ').trim();};" +
    "const wants=" + wantsJson + ";" +
    "const wantsF=wants.map(fold).filter(Boolean);" +
    "const match=function(raw){const t=clean(raw);const tf=fold(raw);if(!t&&!tf)return false;if(wants.some(function(w){return t===w||t.indexOf(w+' ')===0||t.indexOf(w+'|')===0||t.indexOf(w+'·')===0||t.indexOf(w+'-')===0||t.indexOf(w+':')===0||(w.length>=6&&t.indexOf(w)===0);}))return true;return wantsF.some(function(w){return tf===w||tf.indexOf(w+' ')===0||(w.length>=8&&tf.indexOf(w)===0);});};" +
    "const cells=[...document.querySelectorAll('#pane-side [data-testid=\"cell-frame-container\"], #pane-side [role=listitem], #pane-side [role=row]')];" +
    "for(const e of cells){" +
    "  const te=e.querySelector('[data-testid=\"cell-frame-title\"]') || [...e.querySelectorAll('span[title]')].find(function(s){return s.getAttribute('title');}) || null;" +
    "  const raw=(te&&(te.getAttribute('title')||te.innerText))||'';" +
    "  if(match(raw)){" +
    "    e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect();" +
    "    if(b.width>10 && b.height>10){" +
    "      const cx=Math.round(b.left+b.width/2), cy=Math.round(b.top+b.height/2);" +
    "      const topEl=document.elementFromPoint(cx, cy);" +
    "      const pv=!!(topEl && (e.contains(topEl) || topEl.contains(e)));" +
    "      return JSON.stringify({found:true,title:raw,x:cx,y:cy,point_verified:pv});" +
    "    }" +
    "  }" +
    "}" +
    "return JSON.stringify({found:false,visible:cells.length});" +
    "})()";
}

// G5: Tiklamadan hemen once (x,y) altindaki satirin liste kaymasiyla degismedigini dogrular
function buildVerifyPointExpr(x, y, wantsJson) {
  return "(() => {" +
    "const clean=function(s){return (s||'').toLowerCase().replace(/[\u{1F000}-\u{1FAFF}\u2600-\u27BF\uFE0F]/gu,' ').replace(/[^\\p{L}\\p{N} \/\u00B7&|:\-]/gu,' ').replace(/\s+/g,' ').trim().replace(/ş/g,'s').replace(/ğ/g,'g').replace(/ü/g,'u').replace(/ö/g,'o').replace(/ç/g,'c').replace(/ı/g,'i');};" +
    "const fold=function(s){return String(s||'').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[\\u00b7\\u2022\\-|:]+/g,' ').replace(/\\s+/g,' ').trim();};" +
    "const wants=" + wantsJson + ";" +
    "const wantsF=wants.map(fold).filter(Boolean);" +
    "const match=function(raw){const t=clean(raw);const tf=fold(raw);if(!t&&!tf)return false;if(wants.some(function(w){return t===w||t.indexOf(w+' ')===0||t.indexOf(w+'|')===0||t.indexOf(w+'·')===0||t.indexOf(w+'-')===0||t.indexOf(w+':')===0||(w.length>=6&&t.indexOf(w)===0);}))return true;return wantsF.some(function(w){return tf===w||tf.indexOf(w+' ')===0||(w.length>=8&&tf.indexOf(w)===0);});};" +
    "const el=document.elementFromPoint(" + Math.round(x) + "," + Math.round(y) + ");" +
    "const row=el && el.closest ? el.closest('#pane-side [data-testid=\"cell-frame-container\"], #pane-side [role=listitem], #pane-side [role=row]') : null;" +
    "if(!row) return JSON.stringify({ok:false,title:''});" +
    "const te=row.querySelector('[data-testid=\"cell-frame-title\"]') || [...row.querySelectorAll('span[title]')].find(function(s){return s.getAttribute('title');}) || null;" +
    "const raw=(te&&(te.getAttribute('title')||te.innerText))||'';" +
    "return JSON.stringify({ok:match(raw),title:raw});" +
    "})()";
}

async function clearSideSearch() {
  try {
    // Once deger-temizleme (paneli KAPATMA; sonraki sorgu ayni kutuya yazilabilsin - cancel/back paneli kapatir ve sonraki sorgulari kor eder)
    const cleared = parseJson(await ev("(() => { const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input[type=\"text\"]','#side input']; let target=null; for(const s of sels){ const list=[...document.querySelectorAll(s)]; for(const e of list){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10&&(e.tagName==='INPUT'||e.getAttribute('contenteditable')==='true')){ target=e; break; } } if(target) break; } if(!target) return JSON.stringify({ok:false}); target.focus(); if(target.tagName==='INPUT'){ const proto=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(proto&&proto.set) proto.set.call(target,''); else target.value=''; target.dispatchEvent(new Event('input',{bubbles:true})); } else { try{ document.execCommand('selectAll',false,null); document.execCommand('delete',false,null); }catch(e){} } const v=String(target.value!==undefined?target.value:target.textContent||''); return JSON.stringify({ok:true,empty:v.trim().length===0}); })()")) || {};
    if (cleared.ok && cleared.empty) { await nap(300); return; }
    const btnPos = parseJson(await ev("(() => { const el=document.querySelector('#side [aria-label=\"Cancel search\"], #side [aria-label=\"Aramayı iptal et\"], #side [data-testid=\"icon-search-back\"], #side button[aria-label*=\"Cancel\"], #side button[aria-label*=\"Back\"]'); if(!el) return '{}'; const r=el.getBoundingClientRect(); if(r.width<4||r.height<4) return '{}'; return JSON.stringify({ok:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}); })()")) || {};
    if (btnPos.ok) { await tools.browse.click({ tab: TAB, x: btnPos.x, y: btnPos.y }); await nap(300); return; }
    try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {}
    await nap(250);
  } catch (e) {}
}
// 3 asamali virtual-list guvenli sohbet acici:
//   1) Gorunur #pane-side satirlari
//   2) #pane-side kademeli scroll taramasi (virtualizer ek satirlari DOM'a basar)
//   3) WhatsApp Web sol arama kutusu (insertText -> kesin eslesme tik -> arama temizle)
async function openChatByPrefixes(prefixes) {
  if (LEASE_TOKEN) { try { await tools.hajjbot.hajjbot_tab_lease({ action: "heartbeat", owner: "bridge", token: LEASE_TOKEN }); } catch (e) {} }
  const ps0 = parseJson(await ev(pageExpr)) || {};
  if (headerMatches(ps0.header, prefixes)) return { ok: true, header: ps0.header, stage: "already_open" };
  const wantsArr = prefixes.map(function (p) { return foldNorm(p); }).filter(Boolean);
  if (!wantsArr.length) return { ok: false, reason: "no_prefixes" };
  const wantsJson = JSON.stringify(wantsArr);
  const findExpr = buildFindVisibleExpr(wantsJson);

  // Asama 1: Gorunur DOM (liste once en uste alinir; onceki tur filtresinden kalan konum gorunur satiri kacirmasin)
  await ev("(() => { const p=document.querySelector('#pane-side'); if(p) p.scrollTop=0; return 'OK'; })()");
  await nap(150);
  let pos = parseJson(await ev(findExpr)) || {};
  let stage = "visible";

  // Asama 2a: Sol arama kutusu - tam ad once, sonra ozgun on ekler; her sorguda coklu yoklama.
  // KESIN satir basligi eslesmesi + tiklama oncesi G5 dogrulamasi korunur; ASLA substring tiklamasi yok.
  let usedSearch = false;
  if (!pos.found) {
    // Komple Paket #4 (celebrations row_not_found 199 tekrar cozumu): '·' ortanokta WA aramasini bozabildigi icin noktasiz sorgu varyantini one al
    const queries = [];
    prefixes.forEach(function (p) { const q = foldNorm(p); if (q && q.length >= 4 && queries.indexOf(q) < 0) queries.push(q); });
    queries.sort(function (a, b) { return b.length - a.length; });
    for (let qi = 0; qi < Math.min(4, queries.length) && !pos.found; qi++) {
      const query = queries[qi];
      const srchRes = parseJson(await ev("(() => {" +
        "const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input[type=\"text\"]','#side input'];" +
        "let target=null;" +
        "for(const s of sels){ const list=[...document.querySelectorAll(s)]; for(const e of list){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10){ if(e.tagName==='INPUT'||e.getAttribute('contenteditable')==='true'){ target=e; break; } } } if(target) break; }" +
        "if(!target) return JSON.stringify({ok:false,reason:'search_box_not_found'});" +
        "target.focus();" +
        "const q=" + JSON.stringify(query) + ";" +
        "if(target.tagName==='INPUT'){ const proto=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(proto&&proto.set) proto.set.call(target,q); else target.value=q; target.dispatchEvent(new Event('input',{bubbles:true})); }" +
        "else { try{ document.execCommand('selectAll',false,null); }catch(e){} const ok=document.execCommand('insertText',false,q); if(!ok){ target.textContent=q; target.dispatchEvent(new InputEvent('input',{bubbles:true,data:q,inputType:'insertText'})); } }" +
        "return JSON.stringify({ok:true});" +
        "})()")) || {};
      if (!srchRes.ok) continue;
      usedSearch = true;
      for (let poll = 0; poll < 5 && !pos.found; poll++) {
        await nap(700);
        pos = parseJson(await ev(findExpr)) || {};
      }
      if (pos.found) { stage = "search:" + qi; break; }
      await clearSideSearch();
      usedSearch = false;
    }
  }

  // Asama 2b: Sinirli scroll taramasi (Komple Paket #3 hiz butcesi: maks 30 adim / <=8 sn, 1 dk bridge turunu asmaz)
  if (!pos.found && (Date.now() - TURN_START_MS) < TURN_BUDGET_MS) {
    const scInfo = parseJson(await ev("(() => { const p=document.querySelector('#pane-side'); if(!p) return '{}'; p.scrollTop=0; return JSON.stringify({ok:true,h:p.clientHeight||520,sh:p.scrollHeight||0}); })()")) || {};
    if (scInfo.ok) {
      const stepPx = Math.max(360, Math.round((scInfo.h || 520) * 0.78));
      const maxSteps = Math.min(30, Math.max(10, Math.ceil(Math.max(0, (scInfo.sh || 0) - (scInfo.h || 520)) / stepPx) + 2));
      let stuck = 0; let lastSt = -1;
      for (let si = 0; si < maxSteps; si++) {
        if ((Date.now() - TURN_START_MS) >= TURN_BUDGET_MS) break;
        await nap(200);
        pos = parseJson(await ev(findExpr)) || {};
        if (pos.found) { stage = "scroll:" + si; break; }
        const moved = parseJson(await ev("(() => { const p=document.querySelector('#pane-side'); if(!p) return '{}'; const before=p.scrollTop; const next=Math.min(p.scrollHeight, before+" + stepPx + "); p.scrollTop=next; return JSON.stringify({st:p.scrollTop, atEnd:(next===before || p.scrollTop+p.clientHeight>=p.scrollHeight-4)}); })()")) || {};
        if (moved.atEnd) break;
        if (moved.st === lastSt) { stuck++; if (stuck >= 2) break; } else { stuck = 0; }
        lastSt = moved.st;
      }
      if (!pos.found) { await ev("(() => { const p=document.querySelector('#pane-side'); if(p) p.scrollTop=0; return 'OK'; })()"); }
    }
  }

  if (!pos.found) {
    if (usedSearch) await clearSideSearch();
    return { ok: false, reason: "row_not_found" };
  }

let vp = parseJson(await ev(buildVerifyPointExpr(pos.x, pos.y, wantsJson))) || {};
  // Round 6 O5: liste kaymasinda 2 kez sakinlesme+yeniden bulma dene (300ms arayla)
  for (let shTry = 0; shTry < 2 && !vp.ok; shTry++) {
    await nap(300);
    const refind = parseJson(await ev(findExpr)) || {};
    if (refind.found) {
      pos = refind;
      vp = parseJson(await ev(buildVerifyPointExpr(pos.x, pos.y, wantsJson))) || {};
    }
  }
  if (!vp.ok) {
    if (usedSearch) await clearSideSearch();
    return { ok: false, reason: "list_shifted_before_click", seen: vp.title || "" };
  }

  try { await tools.browse.click({ tab: TAB, x: pos.x, y: pos.y }); } catch (e) { st.errors.push("click:" + String(e).slice(0, 80)); }
  await nap(1300);
  if (usedSearch) await clearSideSearch();
  let ps = parseJson(await ev(pageExpr)) || {};
  if (!headerMatches(ps.header, prefixes)) { await nap(1000); ps = parseJson(await ev(pageExpr)) || {}; }
  if (!headerMatches(ps.header, prefixes)) return { ok: false, reason: "wrong_chat_opened", header: ps.header, stage: stage };
  st.nav_stages = st.nav_stages || {};
  const stgKey = String(stage || "unknown").split(":")[0];
  st.nav_stages[stgKey] = (st.nav_stages[stgKey] || 0) + 1;
  return { ok: true, header: ps.header, stage: stage };
}

async function sendTextFast(txt, expectedPrefixes) {
  // G5: Yazmadan hemen once aktif sohbet basliginin hedef grupla ayni oldugunu tekrar dogrula!
  if (Array.isArray(expectedPrefixes) && expectedPrefixes.length) {
    const pre = parseJson(await ev(pageExpr)) || {};
    if (!headerMatches(pre.header, expectedPrefixes)) {
      return { ok: false, reason: "header_drift_before_send:" + String(pre.header || "").slice(0, 50) };
    }
  }
  async function composerText() {
    return parseJson(await ev("(() => { const el=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"]'); if(!el) return JSON.stringify({has:false,len:-1,tx:''}); return JSON.stringify({has:true,len:((el.textContent||'').trim().length),tx:((el.textContent||'').slice(0,8000))}); })()")) || {};
  }
  async function clearComposer() {
    const pos = parseJson(await ev("(() => { const el=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"]'); if(!el) return '{}'; el.focus(); const r=el.getBoundingClientRect(); return JSON.stringify({ok:true,x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)}); })()")) || {};
    if (pos.ok) { try { await tools.browse.click({ tab: TAB, x: pos.x, y: pos.y }); } catch (e) {} }
    await nap(250);
    try { await tools.browse.press({ tab: TAB, key: "Control+A" }); } catch (e) {}
    try { await tools.browse.press({ tab: TAB, key: "Backspace" }); } catch (e) {}
    await nap(300);
    let chk = await composerText();
    if (chk.len > 0) {
      try { await tools.browse.press({ tab: TAB, key: "Control+A" }); } catch (e) {}
      try { await tools.browse.press({ tab: TAB, key: "Delete" }); } catch (e) {}
      await nap(300);
      chk = await composerText();
    }
    return { res: "keyboard_clear", len: chk.len };
  }
  function stripWs(s) { return String(s || "").replace(/\s+/g, ""); }
  function isOwnBotDraft(tx) {
    const s = String(tx || "").trim();
    if (!s) return false;
    return /^(?:📊\s*HajjBot|🚨\s*HajjBot|🎉\s*Yeni|✅\s*Antigravity|🧭\s*HajjBot|OpenCode\s*[·:]|HajjBot\s*(?:Durum|Uyarı|Rapor|Katılım))/i.test(s);
  }
  function isPartialOfTarget(tx) {
    // Composer textContent satir sonlarini (<br>) bosluk olarak vermez; karsilastirmayi tum bosluklardan arindirarak yap
    const a = stripWs(tx || ""); const b = stripWs(txt);
    if (!a) return true;
    return b.indexOf(a) === 0 || a.indexOf(b) === 0 || isOwnBotDraft(tx);
  }
  let cstate = await composerText();
  if (!cstate.has) return { ok: false, reason: "no_composer" };
  if (cstate.len > 0) {
    // Onceki yarim kalmis kendi taslagimiz ise temizle; ilgisiz metinse DOKUNMA (fail-closed)
    if (!isPartialOfTarget(cstate.tx)) return { ok: false, reason: "composer_not_empty_foreign" };
    const cleared0 = await clearComposer();
    if (cleared0.len > 0) return { ok: false, reason: "composer_clear_failed len=" + cleared0.len };
  }
  async function insertWhole() {
    const insLines2 = txt.split("\n");
    let ok2 = true;
    for (let li = 0; li < insLines2.length; li++) {
      const ln = insLines2[li];
      if (ln) {
        const r1 = await ev("(() => { const el=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"]'); if(!el) return 'NO_CE'; el.focus(); const ok=document.execCommand('insertText', false, " + JSON.stringify(ln) + "); return ok ? 'OK' : 'FAIL'; })()");
        if (String(r1).indexOf("OK") !== 0) { ok2 = false; break; }
      }
      if (li < insLines2.length - 1) { try { await tools.browse.press({ tab: TAB, key: "Shift+Enter" }); } catch (e) { ok2 = false; break; } await nap(120); }
    }
    return ok2;
  }
  let insOk = await insertWhole();
  await nap(650);
  let cur = await composerText();
  const fullMatch = function (c) { return !!(c && c.has && stripWs(c.tx || "") === stripWs(txt)); };
  if (!insOk || !fullMatch(cur)) {
    // Kismi yazim suphesi: yarim taslagi temizle, TEK retry; birebir eslesme olmadan ASLA Enter yok (fail-closed)
    const partial = cur && cur.has ? (cur.tx || "") : "";
    if (partial && isPartialOfTarget(partial)) await clearComposer();
    else if (norm(partial)) return { ok: false, reason: "insert_verify_foreign_after_insert len=" + (cur ? cur.len : -1) };
    insOk = await insertWhole();
    await nap(650);
    cur = await composerText();
    if (!insOk || !fullMatch(cur)) {
      if (cur && cur.has && isPartialOfTarget(cur.tx || "")) await clearComposer();
      return { ok: false, reason: "insert_verify_retry_failed len=" + (cur ? cur.len : -1) + " want=" + norm(txt).length };
    }
    st.insert_retry_used = true;
  }
  try { await tools.browse.press({ tab: TAB, key: "Enter" }); } catch (e) { return { ok: false, reason: "enter " + String(e).slice(0, 80) }; }
  const sig0 = sigOf(txt).slice(0, 20);
  for (let t = 0; t < 5; t++) {
    await nap(750);
    const after = parseJson(await ev("(() => { const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();}; const rows=[...document.querySelectorAll('#main [role=row]')].slice(-8).map(function(e){return clean(e.innerText||'');}); const ce=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"]'); return JSON.stringify({last:rows.slice(-8), ce:ce?((ce.textContent||'').trim().length):-1}); })()")) || {};
    const lastRows = after.last || [];
    if (lastRows.some(function (x) { return sigOf(x).indexOf(sig0) >= 0; })) return { ok: true };
    if (after.ce === 0 && t >= 1) return { ok: true };
  }
  return { ok: false, reason: "verify_fail sig=" + sig0 };
}

// 1) Sync: Panel RPC once, olmazsa wa.ps1. Token yalniz gecici .ps1 icinde okunur;
//    dis kabukta $t genislemesi YOK (eski tek-satirlik -Command cagrisi her turda "if ()" hatasi veriyordu)
const SYNCPS1 = ROOT + "\\logs\\bridge-sync.ps1";
const syncPs1Body = [
  "$ErrorActionPreference = 'Continue'",
  "try {",
  "  $h = @{'Idempotency-Key' = [Guid]::NewGuid().ToString('N')}",
  "  $tokFile = '" + TOK_FILE.replace(/'/g, "''") + "'",
  "  if (Test-Path -LiteralPath $tokFile) { $t = (Get-Content -Raw -LiteralPath $tokFile).Trim(); if ($t) { $h['X-HajjBot-Token'] = $t } }",
  "  $r = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/cli' -Headers $h -ContentType 'application/json' -TimeoutSec 10 -Body '{\"args\":[\"comptia\",\"sync\"]}'",
  "  if ($null -ne $r -and $null -ne $r.error) { throw 'rpc-unsupported' }",
  "  $r | ConvertTo-Json -Compress -Depth 6",
  "} catch {",
  "  & '" + WA.replace(/'/g, "''") + "' comptia sync",
  "}",
  ""
].join("\r\n");
let syncRaw = "";
try { await tools.write({ path: SYNCPS1, content: syncPs1Body }); syncRaw = await sh('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + SYNCPS1 + '"', 25000); } catch (e) { st.errors.push("sync_write:" + String(e).slice(0, 100)); }
if (!syncRaw || String(syncRaw).indexOf("ERR:") === 0) { syncRaw = await sh('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + WA + '" comptia sync', 25000); }
const syncParsed = parseJson(syncRaw);
if (!syncParsed || String(syncRaw || "").indexOf("ERR:") === 0 || syncParsed.ok === false || syncParsed.error) {
  st.sync_ok = false;
  st.errors.push("sync_fail:" + String(syncRaw || "empty").slice(0, 180));
} else {
  st.sync_ok = true;
}
const sync = syncParsed || {};
st.sync = sync;
if (sync.lock_active) { st.skip = "join_lock"; return await finish(); }
// Round 10 Bulgu R10-B1 (O6): Outbox bos olsa bile son komut inbox taramasindan >=90sn gectiyse komutu kacirmamak icin kontrol et!
let bstatePre = await readJson(BST, { initialized: false, seen: [] });
const lastPollMs = bstatePre && bstatePre.last_inbox_poll_at ? Date.parse(bstatePre.last_inbox_poll_at) : 0;
const inboxPollDue = (!lastPollMs || isNaN(lastPollMs) || (Date.now() - lastPollMs) >= 90000);
if (sync && sync.outbox_pending === 0 && !inboxPollDue) { st.skip = "idle_skip_no_lease"; return await finish(); } // Kuyruk bos + inbox taze: lease alma/takma

const cfg = await readJson(CFG, {});
const chCfg = cfg.channels || {};
const chGroups = chCfg.groups || {};
const retired = chCfg.comptia_retired !== false;
const allowLegacy = !!chCfg.allow_legacy_fallback;
const legacyChat = chCfg.legacy_chat || "CompTIA";

function prefixesForChannel(chKey, fallbackChat) {
  const g = chGroups[chKey];
  if (g) {
    const arr = Array.isArray(g.match_prefixes) && g.match_prefixes.length ? g.match_prefixes.slice() : [g.chat_name];
    if (g.chat_name && arr.indexOf(g.chat_name) < 0) arr.unshift(g.chat_name);
    return arr.filter(Boolean);
  }
  if (fallbackChat) return [fallbackChat];
  return allowLegacy || !retired ? [legacyChat] : [];
}

// 2) wa-web sekmesini bul (KALICI KULLANICI KURALI: Yeni WA sekmesi ACMA ve WA sekmesini YENILEME!
//    Relay kopuksa browser_disconnected don; gercekten eksik/sagliksizsa tab-lease observe ile Koordinatoru bilgilendir ve cik.)
async function listWaTab() {
  let tabsRes = null; try { tabsRes = await tools.browse.tabs({ action: "list" }); } catch (e) { st.tabsErr = String(e).slice(0, 120); }
  const tArr = Array.isArray(tabsRes) ? tabsRes : (tabsRes && tabsRes.tabs ? tabsRes.tabs : []);
  // Round 8: OpenCode Browse 0.5.1 named id='wa-join' oncelikli, sonra group='wa-join'
  const hit = tArr.find(function (x) { return x && x.id === "wa-join" && typeof x.url === "string" && x.url.indexOf("web.whatsapp.com") >= 0; })
    || tArr.find(function (x) { return x && x.group === "wa-join"; })
    || tArr.find(function (x) { return x && typeof x.url === "string" && x.url.indexOf("web.whatsapp.com") >= 0; })
    || null;
  if (hit) {
    st.wa_named_id = hit.id || null;
    st.wa_keep_open = Boolean(hit.keepOpen);
  }
  return hit;
}
let wt = await listWaTab();
for (let bi = 0; bi < 4 && wt && wt.busy; bi++) {
  try { await tools.browse.wait_for({ tab: wt.tab, ms: 4000 }); } catch (e) {}
  wt = await listWaTab();
}
if (!wt) {
  let browseConnected = false;
  try { const bs = await tools.browse.status(); browseConnected = !!(bs && bs.connected); } catch (e) {}
  if (!browseConnected) { st.skip = "browser_disconnected"; return await finish(); }
  await sh("Start-Sleep -Seconds 2", 8000);
  wt = await listWaTab();
}
if (!wt) {
  await notifyTabObserve(null, "", "missing");
  st.skip = "no_wa_tab_notify_coordinator";
  st.wa_tab_missing = true;
  return await finish();
}
if (wt.busy) { st.skip = "wa_busy"; return await finish(); }
TAB = wt.tab;

if (typeof wt.url !== "string" || wt.url.indexOf("web.whatsapp.com") < 0) {
  await notifyTabObserve(TAB, String(wt.url || "blank"), "blank_or_wrong_url");
  st.skip = "wa_tab_unhealthy_no_reload";
  st.wa = { u: String(wt.url || ""), pane: false, load: false, pop: false, other: false, header: "", reason: "wa_tab_not_on_whatsapp" };
  return await finish();
}

// Lease (Round 3 Madde 2 & 3): once atomik fail-fast try_acquire (v2.15 MCP);
// eski onbellekli MCP semali uzun-omurlu oturumlarda semadan donerse otomatik status + acquire fail-closed yedegine duser!
try {
  if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
    const lst0 = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
    const qBlocked = lst0 && Array.isArray(lst0.queue) ? lst0.queue.find(function (q) { return q && (q.owner === "join" || q.owner === "recovery" || (typeof q.priority === "number" && q.priority >= 95)); }) : null;
    if (qBlocked) {
      st.skip = "wa_state"; st.tab_lease = "queue_blocked"; st.tab_lease_busy = String(qBlocked.owner || "queue");
      st.errors.push("tab_lease_queue_blocked:" + String(qBlocked.owner || ""));
      return await finish();
    }
    let acq = null;
    try {
      acq = await tools.hajjbot.hajjbot_tab_lease({ action: "try_acquire", owner: "bridge", lease_seconds: BRIDGE_LEASE_SEC, purpose: "bridge turu", tab_id: TAB, fail_fast: true });
    } catch (schemaErr) {
      // Uzun-omurlu oturum eski MCP tools/list semasindaysa: once status ile kontrol (kuyruga girme), sonra acquire
      const lst = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
      if (lst && lst.locked && lst.owner !== "bridge") {
        st.skip = "wa_state"; st.tab_lease = "busy_status"; st.tab_lease_busy = String(lst.owner || "busy");
        st.errors.push("tab_lease_busy_owner=" + String(lst.owner || ""));
        return await finish();
      }
      const qBlocked2 = lst && Array.isArray(lst.queue) ? lst.queue.find(function (q) { return q && (q.owner === "join" || q.owner === "recovery" || (typeof q.priority === "number" && q.priority >= 95)); }) : null;
      if (qBlocked2) {
        st.skip = "wa_state"; st.tab_lease = "queue_blocked"; st.tab_lease_busy = String(qBlocked2.owner || "queue");
        st.errors.push("tab_lease_queue_blocked:" + String(qBlocked2.owner || ""));
        return await finish();
      }
      acq = await tools.hajjbot.hajjbot_tab_lease({ action: "acquire", owner: "bridge", lease_seconds: BRIDGE_LEASE_SEC, purpose: "bridge turu", tab_id: TAB });
    }
    if (acq && acq.acquired === true && acq.token) {
      LEASE_TOKEN = acq.token;
      st.tab_lease = "acquired_fail_fast";
    } else {
      const holder = (acq && (acq.holder || acq.owner)) ? String(acq.holder || acq.owner) : "busy";
      st.skip = "wa_state";
      st.tab_lease = "busy_fail_fast";
      st.tab_lease_busy = holder;
      st.errors.push("tab_lease_not_acquired:" + holder);
      return await finish();
    }
  }
} catch (e) {
  st.skip = "tab_lease_err_fail_closed";
  st.errors.push("tab_lease_err:" + String(e).slice(0, 100));
  return await finish();
}
let psRaw = await ev(pageExpr, 10000);
if (String(psRaw || "").indexOf("ERR:eval_timeout") === 0) {
  // Round 10 K4: Ilk eval zaman asiminda navigasyonsuz focus+mikro-scroll uyandirma darbesi + tek tekrar
  st.wake_pulse_used = true;
  await ev("(() => { try{ window.dispatchEvent(new Event('focus')); document.dispatchEvent(new Event('visibilitychange')); const p=document.querySelector('#pane-side'); if(p){ const y=p.scrollTop; p.scrollTop=y+1; p.scrollTop=y; } }catch(e){} return 'W'; })()", 8000);
  await nap(1200);
  psRaw = await ev(pageExpr, 12000);
}
if (String(psRaw || "").indexOf("ERR:") === 0) {
  await notifyTabObserve(TAB, String(wt.url || ""), "eval_error");
  st.skip = "eval_error_no_reload";
  st.eval_err = String(psRaw);
  return await finish();
}
let ps0 = parseJson(psRaw) || {};
if (ps0.pane && LEASE_TOKEN) {
  // Sekme saglik heartbeat'i: basarili DOM gozlemiyle eski eval_error baseline'ini temizle
  try { await tools.hajjbot.hajjbot_tab_lease({ action: "heartbeat", owner: "bridge", token: LEASE_TOKEN, lease_seconds: 90, tab_id: TAB, state: "ok", url: String(wt.url || "") }); } catch (e) {}
}
if (!ps0.pane && !ps0.load && !ps0.other && !ps0.login && String(ps0.u || "").indexOf("web.whatsapp.com") >= 0) {
  // Round 6 K3 + Round 10 K4: WA URL'inde ama arka plan sekmesi uyuyorsa navigasyonsuz focus+mikro-scroll uyandirma darbesi (reload YOK!)
  st.wake_pulse_used = true;
  await ev("(() => { try{ window.dispatchEvent(new Event('focus')); document.dispatchEvent(new Event('visibilitychange')); const p=document.querySelector('#pane-side'); if(p){ const y=p.scrollTop; p.scrollTop=y+1; p.scrollTop=y; } }catch(e){} return 'W'; })()", 8000);
  await nap(2200);
  ps0 = parseJson(await ev(pageExpr, 10000)) || {};
}
if (ps0.pane && ps0.pop && !ps0.load && !ps0.other && isBenignDialog(ps0.pop_text, ps0.pop_buttons)) {
  // Canli teshis (2026-12-22): gorunur WhatsApp "What's new / yenilik" penceresini guvenle kapat (kritik dialoglara ASLA dokunma)
  ps0 = await dismissBenignDialog(ps0);
}
if (ps0.login) {
  await notifyTabObserve(TAB, String(ps0.u || ""), "qr");
  st.skip = "wa_qr_required";
  st.wa = ps0;
  return await finish();
}
if (ps0.load || !ps0.pane || ps0.pop || ps0.other) { if (ps0.qr || ps0.login) await leaseObserve("qr", TAB); else if (!ps0.pane && !ps0.load) await leaseObserve("blank_or_wrong_url", TAB); st.skip = "wa_state"; st.wa = ps0; return await finish(); }

// 3) Gelen kullanici mesajlarini 'command' kanalindan oku (CompTIA emekli ise CompTIA'yi okuma!)
const cmdPrefixes = prefixesForChannel("command", null);
st.command_targets = cmdPrefixes;
if (cmdPrefixes.length) {
  const openedCmd = await openChatByPrefixes(cmdPrefixes);
  if (openedCmd.ok) {
    st.command_header = openedCmd.header;
    st.command_stage = openedCmd.stage;
    const rowsExpr = "(() => { const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();}; const all=[...document.querySelectorAll('#main [role=row]')].slice(-18); const rows=all.map(function(e){ const idEl=e.querySelector('[data-id]'); const pre=e.querySelector('[data-pre-plain-text]'); return {id:(idEl&&idEl.getAttribute('data-id'))||'', pre:(pre&&pre.getAttribute('data-pre-plain-text'))||'', tx:clean(e.innerText||'').slice(0,500)}; }).filter(function(r){return r.id && r.tx;}); return JSON.stringify(rows); })()";
    let rows = []; try { rows = JSON.parse((await ev(rowsExpr)) || "[]"); } catch (e) { rows = []; }
    let bstate = await readJson(BST, { initialized: false, seen: [] });
    if (!Array.isArray(bstate.seen)) bstate.seen = [];
    const seenSet = new Set(bstate.seen);
    let inbox = await readJson(IN, []); if (!Array.isArray(inbox)) inbox = [];
    function parsePre(pre) { const m = String(pre || "").match(/^\[([^\]]+)\]\s*(.*?):\s*$/); if (!m) return { ts: "", sender: "" }; const parts = m[1].split(","); return { ts: (parts[0] || "").trim(), sender: (m[2] || "").trim() }; }
    let newMsgs = 0;
    // Round 10 K6 (Persist-Before-Mark-Seen): Once yeni komut mesajlarini OS-kilitli inbox'a guvenle yaz,
    // YALNIZ yazim dogrulandiktan sonra bstate.seen'i isaretle (sessiz inbox kaybi sifir!).
    let inboxPersistOk = true;
    const newlyPersistedIds = [];
    if (!bstate.initialized) {
      rows.forEach(function (r) { seenSet.add(r.id); });
      bstate.initialized = true;
      bstate.initialized_at = new Date().toISOString();
      st.init_seen = rows.length;
    } else {
      const pendingNew = [];
      rows.forEach(function (r) {
        if (seenSet.has(r.id)) return;
        const pp = parsePre(r.pre);
        const isSelf = !pp.sender || /^(B|You|Ben)$/i.test(pp.sender);
        if (isSelf || !r.tx || r.tx.length === 0) {
          seenSet.add(r.id);
          return;
        }
        if (!inbox.some(function (m) { return m.id === r.id; })) {
          pendingNew.push({ id: r.id, channel: "command", sender: pp.sender, ts: pp.ts, text: r.tx.slice(0, 1000), received_at: new Date().toISOString() });
        } else {
          seenSet.add(r.id);
        }
      });
      if (pendingNew.length > 0) {
        const mergedInbox = inbox.concat(pendingNew).slice(-100);
        inboxPersistOk = await writeJson(IN, mergedInbox);
        if (inboxPersistOk) {
          pendingNew.forEach(function (m) { seenSet.add(m.id); newlyPersistedIds.push(m.id); });
          newMsgs = pendingNew.length;
        } else {
          st.errors.push("inbox_persist_failed_kept_unseen:" + pendingNew.length);
        }
      }
    }
    bstate.last_inbox_poll_at = new Date().toISOString();
    bstate.seen = [...seenSet].slice(-500);
    await writeJson(BST, bstate);
    st.new_inbox = newMsgs;
    st.inbox_persist_ok = inboxPersistOk;
    st.rows_seen = rows.length;
  } else {
    st.missing_chats.push({ channel: "command", expected: cmdPrefixes[0], reason: openedCmd.reason });
  }
}

// 4) Outbox mesajlarini kendi hedef gruplarina gonder (tur basina en fazla 3 mesaj)
// Round 4 A1 (Ack-After-Send): Her mesaj YALNIZ basarili gonderim dogrulandiktan HEMEN SONRA OS-kilitli ack-outbox ile dusulur;
// yari yolda kopma/hata olursa gonderilmemis mesajlar ASLA silinmez, basarisiz deneme sayaci kaydedilir (5 hata -> deadletter).
async function ackOutboxSingle(msgId) {
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_channels === "function") {
      const r = await tools.hajjbot.hajjbot_channels({ action: "ack_outbox", ids: [msgId] });
      if (r && r.ok) return true;
    }
  } catch (e) {}
  try {
    const out = await sh('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + WA + '" comptia ack-outbox ' + JSON.stringify(String(msgId)), 10000);
    const j = parseJson(out);
    if (j && j.ok) return true;
  } catch (e) {}
  return false;
}
async function failOutboxSingle(msgId, reason) {
  try {
    await sh('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + WA + '" comptia fail-outbox ' + JSON.stringify(String(msgId)) + ' --reason ' + JSON.stringify(String(reason || "send_failed").slice(0, 120)), 8000);
  } catch (e) {}
}

let outbox = await readJson(OUT, []); if (!Array.isArray(outbox)) outbox = [];
st.outbox_before = outbox.length;
// Round 6 A3: Kanal oncelik siralamasi (takilan agents_chat asla alerts/command'i ac birakmaz!)
const CH_PRIORITY = { alerts: 100, command: 90, celebrations: 80, status: 70, research: 60, opencode: 50, agents_chat: 20 };
function resolveOutboxChannel(m) {
  return (m && m.channel) || (m && m.kind === "celebration" ? "celebrations" : (m && m.kind === "status" ? "status" : (m && m.kind === "alert" ? "alerts" : (m && (m.kind === "research" || m.kind === "research_digest") ? "research" : "command"))));
}
const orderedOutbox = outbox.slice().sort(function (a, b) {
  const pa = CH_PRIORITY[resolveOutboxChannel(a)] || 40;
  const pb = CH_PRIORITY[resolveOutboxChannel(b)] || 40;
  if (pb !== pa) return pb - pa;
  return Number((a && a.attempts) || 0) - Number((b && b.attempts) || 0);
});
const unackedSentFallback = new Set();
const missingSet = new Set();
let sent = 0;

const channelsInOutbox = new Set();
orderedOutbox.forEach(function (m) { if (m && m.text) channelsInOutbox.add(resolveOutboxChannel(m)); });
const attemptedChannels = new Set();
const MAX_PER_TURN = orderedOutbox.length >= 10 ? 6 : 3;
for (const msg of orderedOutbox) {
  if (sent >= MAX_PER_TURN) break;
  // Round 6 K4 + Round 22 F6: En az 1 mesaj gonderildikten sonra yuksek oncelikli join(100) bekliyorsa/hazirsa hemen yol ver!
  if (sent >= 1 && LEASE_TOKEN && typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
    try {
      const hb = await tools.hajjbot.hajjbot_tab_lease({ action: "heartbeat", owner: "bridge", token: LEASE_TOKEN, lease_seconds: BRIDGE_LEASE_SEC, tab_id: TAB, state: "ok" });
      if (hb && hb.should_yield) { st.yielded_to = hb.yield_to || "join"; break; }
    } catch (e) {}
  }
  if ((Date.now() - TURN_START_MS) >= TURN_BUDGET_MS && attemptedChannels.size >= channelsInOutbox.size) { st.budget_capped = true; break; }
  if (!msg || !msg.text) {
    if (msg && msg.id) { const a0 = await ackOutboxSingle(msg.id); if (!a0) unackedSentFallback.add(msg.id); }
    continue;
  }
  const chKey = resolveOutboxChannel(msg);
  const prefs = prefixesForChannel(chKey, msg.target_chat);
  if (!prefs.length) continue;
  const chatKey = prefs[0];
  if (missingSet.has(chatKey)) continue;
  attemptedChannels.add(chKey);

  const opened = await openChatByPrefixes(prefs);
  if (!opened.ok) {
    missingSet.add(chatKey);
    if (!st.missing_chats.some(function (m) { return m.expected === chatKey; })) {
      st.missing_chats.push({ channel: chKey, expected: chatKey, reason: opened.reason });
    }
    // Round 6 A3: Bulunamayan kanal icin de deneme sayacini kaydet (5 ardarda hata -> deadletter, sonsuz 0-attempt kilidi YOK!)
    if (msg.id) await failOutboxSingle(msg.id, "open:" + String(opened.reason || "row_not_found"));
    continue;
  }
  const sres = await sendTextFast(String(msg.text), prefs);
  if (!sres.ok) {
    st.errors.push("send:" + chKey + ":" + sres.reason);
    await failOutboxSingle(msg.id, sres.reason);
    if (String(sres.reason || "").indexOf("composer_not_empty_foreign") === 0) continue; // Yabanci taslak: o mesaji atla, kuyrugu kilitleme
    break;
  }
  // Yalniz dogrulanmis gonderim SONRASINDA aninda tekil ack!
  const acked = await ackOutboxSingle(msg.id);
  if (!acked) unackedSentFallback.add(msg.id);
  sent++;
  st.steps.push({ channel: chKey, chat: opened.header, stage: opened.stage, kind: msg.kind, id: msg.id, chars: String(msg.text).length, ack_via: acked ? "ledger_rpc" : "ack_failed_kept" });
}

if (unackedSentFallback.size > 0) {
  // Ack RPC/CLI dusmediyse mesajlar kuyrukta KALIR (ledger'siz dosya yazma YOK; sessiz kayip yerine sonraki turda tekrar denenir)
  st.errors.push("ack_failed_kept_queued:" + [...unackedSentFallback].join(","));
}
const latest = await readJson(OUT, []);
st.outbox_after = Array.isArray(latest) ? latest.length : outbox.length;
st.sent = sent;
st.turn_elapsed_ms = Date.now() - TURN_START_MS;
return await finish();
