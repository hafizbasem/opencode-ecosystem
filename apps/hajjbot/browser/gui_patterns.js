// HajjBot v3.4 — Standart GUI / WhatsApp Web Otomasyon Desen Kutuphanesi (Round 4 B4)
// Tum kanitlanmis canli desenleri tek kaynakta toplar:
//   1) Yeni WA arayuzu sohbet acma: bare span yerine hucre/satir konteyneri + elementFromPoint + baslik/composer kilidi
//   2) Hizli & fail-closed mesaj yazma: execCommand('insertText') + Shift+Enter + yabanci taslak korumasi + tam okuma dogrulamasi
//   3) Snapshot-ref guvenli tiklama (G9): adim basi taze snapshot, yalniz kesin button rolu (textbox/searchbox haric)
//   4) Zararsiz WA modal ("What's new") guvenli kapatma + DOM kapanis dogrulamasi
//   5) Kalici WA sekme kurali: yeni WA sekmesi ACMA, mevcut WA sekmesini YENILEME

const waHelpers = (typeof require === "function") ? require("./wa_helpers.js") : null;

function norm(s) {
  return waHelpers ? waHelpers.normalizeText(s) : String(s || "").replace(/\s+/g, " ").trim();
}

function foldTr(s) {
  if (waHelpers && typeof waHelpers.foldTurkish === "function") return waHelpers.foldTurkish(s);
  return String(s || "")
    .replace(/\u0130/g, "i").replace(/I/g, "i").replace(/\u0131/g, "i")
    .toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[\u00b7\u2022\-|:]+/g, " ").replace(/\s+/g, " ").trim();
}

function matchChat(title, prefixes) {
  if (waHelpers && typeof waHelpers.matchChatTitle === "function") return waHelpers.matchChatTitle(title, prefixes);
  const tf = foldTr(title);
  return (prefixes || []).some(function (p) {
    const pf = foldTr(p);
    return !!(pf && (tf === pf || tf.indexOf(pf + " ") === 0));
  });
}

// 1) Yeni WA arayuzunde bare <span> tiklamasi yerine gercek tiklanabilir satir/hucre konteynerini bulur
//    ve #main header yoksa bile composer/active-chat baslik ipucuyla dogrulama ifadesi uretir.
function buildRowClickTargetExpr(prefixes) {
  const wants = (prefixes || []).map(function (p) { return norm(p); }).filter(Boolean);
  return "(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();};" +
    "const fold=function(s){return String(s||'').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[\\u00b7\\u2022\\-|:]+/g,' ').replace(/\\s+/g,' ').trim();};" +
    "const wants=" + JSON.stringify(wants) + ";" +
    "const match=function(raw){const t=clean(raw).toLowerCase(),tf=fold(raw);return wants.some(function(w){const wl=w.toLowerCase(),wf=fold(w);return (wl&&(t===wl||t.indexOf(wl+' ')===0||t.indexOf(wl+'·')===0||t.indexOf(wl+'-')===0))||(wf&&(tf===wf||tf.indexOf(wf+' ')===0));});};" +
    "const rows=[...document.querySelectorAll('#pane-side [role=row], #pane-side [role=listitem], #pane-side [data-testid=\"cell-frame-container\"]')];" +
    "for(const row of rows){" +
    "  const te=row.querySelector('[data-testid=\"cell-frame-title\"]')||[...row.querySelectorAll('span[title]')].find(function(x){return x.getAttribute('title');});" +
    "  const raw=(te&&(te.getAttribute('title')||te.innerText))||'';" +
    "  if(!match(raw)) continue;" +
    "  const clickBox=row.querySelector('[data-testid=\"cell-frame-container\"]')||row.querySelector('[role=gridcell]')||row;" +
    "  clickBox.scrollIntoView({block:'center'});" +
    "  const r=clickBox.getBoundingClientRect();" +
    "  if(r.width<20||r.height<20) continue;" +
    "  const cx=Math.round(r.left+Math.min(r.width*0.45,160)), cy=Math.round(r.top+r.height/2);" +
    "  const hit=document.elementFromPoint(cx,cy);" +
    "  const ok=!!(hit&&(row.contains(hit)||hit.contains(row)));" +
    "  return JSON.stringify({found:true,title:raw,x:cx,y:cy,point_verified:ok,used_container:true});" +
    "}" +
    "return JSON.stringify({found:false,visible_rows:rows.length});" +
    "})()";
}

// 2) #main header yoksa (yeni WA DOM varyasyonu) active chat basligini coklu secici ile okur
function buildActiveChatVerifyExpr() {
  return "(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();};" +
    "const main=document.querySelector('#main');" +
    "if(!main) return JSON.stringify({has_main:false,header:'',has_composer:false});" +
    "const hdr=main.querySelector('header')||main.querySelector('[data-testid=\"conversation-info-header\"]')||main.querySelector('[role=banner]');" +
    "const titleEl=hdr&&(hdr.querySelector('[data-testid=\"conversation-info-header-chat-title\"]')||hdr.querySelector('span[title]')||hdr);" +
    "const ce=main.querySelector('footer [data-testid=\"conversation-compose-box-input\"]')||main.querySelector('footer [contenteditable=\"true\"][role=\"textbox\"]');" +
    "return JSON.stringify({has_main:true,header:clean((titleEl&&(titleEl.getAttribute&&titleEl.getAttribute('title')||titleEl.innerText))||''),has_composer:!!ce,composer_len:ce?((ce.textContent||'').trim().length):0});" +
    "})()";
}

// 3) Fail-closed, hizli (insertText + Shift+Enter) mesaj gonderim deseni
async function sendVerifiedMessage(ctx, text, expectedPrefixes) {
  const txt = String(text || "").trim();
  if (!txt) return { ok: false, reason: "empty_text" };
  const active = JSON.parse((await ctx.evalExpr(buildActiveChatVerifyExpr())) || "{}");
  if (!active.has_main || !active.has_composer) return { ok: false, reason: "no_active_composer" };
  if (expectedPrefixes && expectedPrefixes.length && !matchChat(active.header, expectedPrefixes)) {
    return { ok: false, reason: "header_mismatch:" + String(active.header || "").slice(0, 60) };
  }
  if (active.composer_len > 0) {
    return { ok: false, reason: "composer_not_empty_foreign" };
  }
  const lines = txt.split("\n");
  for (let i = 0; i < lines.length; i++) {
    if (lines[i]) {
      const r = await ctx.evalExpr(
        "(() => { const el=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"]')||document.querySelector('#main footer [contenteditable=\"true\"][role=\"textbox\"]'); if(!el) return 'NO_CE'; el.focus(); return document.execCommand('insertText',false," + JSON.stringify(lines[i]) + ")?'OK':'FAIL'; })()"
      );
      if (String(r) !== "OK") return { ok: false, reason: "insert_failed:" + String(r) };
    }
    if (i < lines.length - 1) {
      await ctx.pressKey("Shift+Enter");
    }
  }
  const afterIns = JSON.parse((await ctx.evalExpr(
    "(() => { const el=document.querySelector('#main footer [data-testid=\"conversation-compose-box-input\"]')||document.querySelector('#main footer [contenteditable=\"true\"][role=\"textbox\"]'); return JSON.stringify({tx:el?(el.innerText||el.textContent||''):''}); })()"
  )) || "{}");
  if (norm(afterIns.tx) !== norm(txt)) {
    return { ok: false, reason: "insert_verify_mismatch" };
  }
  await ctx.pressKey("Enter");
  return { ok: true, header: active.header, chars: txt.length };
}

// 4) G9: Taze snapshot alip yalniz kesin button rolundeki ref'i tikla (eval bozulsa bile calisir!)
async function clickExactButtonFromSnapshot(browseTools, tabId, labels) {
  if (!browseTools || typeof browseTools.snapshot !== "function") {
    return { ok: false, reason: "snapshot_unavailable" };
  }
  const snap = await browseTools.snapshot({ tab: tabId });
  const raw = typeof snap === "string" ? snap : (snap && snap.snapshot) || JSON.stringify(snap || "");
  const parsed = waHelpers ? waHelpers.parseSnapshotState(raw) : { allButtonRefs: [] };
  const hit = waHelpers ? waHelpers.findExactButtonRef(parsed, labels) : null;
  if (!hit || !hit.ref) return { ok: false, reason: "button_ref_not_found", wanted: labels };
  await browseTools.click({ tab: tabId, ref: hit.ref });
  return { ok: true, clicked_label: hit.label, ref: hit.ref };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    norm,
    foldTr,
    matchChat,
    buildRowClickTargetExpr,
    buildActiveChatVerifyExpr,
    sendVerifiedMessage,
    clickExactButtonFromSnapshot,
  };
}
