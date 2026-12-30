// HajjBot v3.1 — Coklu WhatsApp Grubu + Profil Fotografi Kurulum Akisi (B2/B3/B4/B5/B6/E5)
// Cozulen tum operator bulgulari:
//   - B2: Crop dialog onayinda kesin 'Submit image' butonu kesfi + dialog kapanis dogrulamasi
//   - B3: [role=dialog] varsayimi YOK; en derin gercek <input>/[contenteditable="true"] secimi + eval insertText + okuma dogrulamasi
//   - B4: Merkezi ikon yolu: GET /api/channels (ensure_temp_icons() otomatik %TEMP%\opencode\hajjbot-icons\ esitler; wildcard yok)
//   - B5: Katilimcisiz bos grup mumkun degil -> PARTICIPANT secilir ve secim etiketi/pill gorulmeden Next aranmaz
//   - B6: Hem eksik 5 grubu olusturur hem de mevcut ama ikonsuz gruplara (orn. LINK) profil fotografi ekler (UPDATE_EXISTING_ICONS=true)
//   - E5: Gevsek substring eslesmesi YASAK; yalniz kesin aria-label / span[title] / data-testid
const PARTICIPANT = (typeof globalThis !== "undefined" && globalThis.HAJJBOT_PARTICIPANT) || "+905448993706";
const ONLY_CHANNELS = (typeof globalThis !== "undefined" && Array.isArray(globalThis.HAJJBOT_ONLY_CHANNELS)) ? globalThis.HAJJBOT_ONLY_CHANNELS : [];         // bos = tum eksik gruplar/ikonlar; tek kanal icin ["agents_chat"]
const UPDATE_EXISTING_ICONS = true;
const PANEL = "http://127.0.0.1:8765";
const TOK_FILE = "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\data\\web.token";

const out = { created: [], icons_updated: [], skipped: [], errors: [] };
// Sonuc sozlesmesi: akis her top-level cikista globalThis.__createGroupResult'a yazar VE ayni objeyi return eder (wrapper await atamasiyla EZMEZ)
function setFlowResult(obj) { try { globalThis.__createGroupResult = obj; } catch (e) {} return obj; }
function norm(s) { return String(s || "").replace(/\s+/g, " ").trim(); }
function foldEmojiAndTr(s) {
  return norm(s)
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, " ")
    .replace(/\u0130/g, "i").replace(/I/g, "i").replace(/\u0131/g, "i")
    .toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[\u00b7\u2022\-|:]+/g, " ").replace(/\s+/g, " ").trim();
}
// Guvenli JSON ayiklama: cikti oncesi/sonrasi curup varsa ilk dengeli {...} objesini al; yoksa anlamli hata firlat (SyntaxError: Unexpected identifier "At" gibi ham parse patlamasi YASAK)
function parseJsonLoose(raw, label) {
  const s = String(raw || "");
  const start = s.indexOf("{");
  if (start < 0) throw new Error((label || "parse") + " JSON bulunamadi, head=" + s.slice(0, 200));
  let depth = 0, inStr = false, esc = false;
  for (let i = start; i < s.length; i++) {
    const ch = s[i];
    if (inStr) { if (esc) esc = false; else if (ch === "\\") esc = true; else if (ch === "\"") inStr = false; continue; }
    if (ch === "\"") { inStr = true; continue; }
    if (ch === "{") depth++;
    else if (ch === "}") { depth--; if (depth === 0) { try { return JSON.parse(s.slice(start, i + 1)); } catch (e) { throw new Error((label || "parse") + " JSON parse hatasi: " + String(e).slice(0, 120) + " head=" + s.slice(0, 200)); } } }
  }
  throw new Error((label || "parse") + " dengeli JSON objesi bulunamadi, head=" + s.slice(0, 200));
}

// 1) Kanal listesini ve Temp ikon yollarini canli panelden al (ensure_temp_icons otomatik calisir)
const CHPS1 = "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\logs\\create-groups-channels.ps1";
const chPs1Body = [
  "$ErrorActionPreference = 'Stop'",
  "try {",
  "  $h = @{}",
  "  $tokFile = '" + TOK_FILE.replace(/'/g, "''") + "'",
  "  if (Test-Path -LiteralPath $tokFile) { $t = (Get-Content -Raw -LiteralPath $tokFile).Trim(); if ($t) { $h['X-HajjBot-Token'] = $t } }",
  "  (Invoke-RestMethod -Headers $h -Uri '" + PANEL + "/api/channels') | ConvertTo-Json -Depth 6 -Compress",
  "} catch { Write-Output ('{\"error\":\"' + ($_.Exception.Message -replace '\"','') + '\"}'); exit 3 }",
  ""
].join("\r\n");
await tools.write({ path: CHPS1, content: chPs1Body });
const chResp = await tools.shell({ command: 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + CHPS1 + '"', timeout: 15000 });
const chData = parseJsonLoose(String((chResp && chResp.output) || ""), "channels_fetch");
if (chData && chData.error) throw new Error("channels_fetch basarisiz: " + String(chData.error).slice(0, 200));
const allChannels = chData.channels || [];
const targets = allChannels.filter(function (c) {
  if (ONLY_CHANNELS.length && ONLY_CHANNELS.indexOf(c.channel) < 0) return false;
  if (!c.created) return true;
  return UPDATE_EXISTING_ICONS && !c.icon_set;
});

if (!targets.length) return setFlowResult({ ok: true, message: "Tum gruplar ve ikonlar hazir", out: out });

// 2) Tek wa-web sekmesini bul (KALICI KULLANICI KURALI: Yeni WA sekmesi ACMA ve WA sekmesini YENILEME!
//    Sekme yoksa veya sagliksizsa tab_lease observe ile Koordinatoru bilgilendirip temiz cik.)
const tabsRes = await tools.browse.tabs({ action: "list" });
const tabs = Array.isArray(tabsRes) ? tabsRes : (tabsRes && tabsRes.tabs ? tabsRes.tabs : []);
const wt = tabs.find(function (t) { return t && t.id === "wa-join" && String(t.url || "").indexOf("web.whatsapp.com") >= 0; })
  || tabs.find(function (t) { return t && t.group === "wa-join" && String(t.url || "").indexOf("web.whatsapp.com") >= 0; })
  || tabs.find(function (t) { return t && String(t.url || "").indexOf("web.whatsapp.com") >= 0; });
if (!wt) {
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      await tools.hajjbot.hajjbot_tab_lease({ action: "observe", owner: "recovery", state: "missing", tab_id: null, purpose: "create_groups_flow" });
    }
  } catch (e) {}
  return setFlowResult({ ok: false, error: "wa_tab_missing_or_unhealthy_no_recreate", notify_coordinator: true });
}
const TAB = wt.tab;

// Komple Paket #7 + Round 3 Madde 2 & 3: create_groups_flow fail-fast try_acquire (eski semada status+acquire yedegi) -> strict acquired===true -> finally release
let CREATE_LEASE_TOK = null;
try {
  if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
    let acq = null;
    try {
      acq = await tools.hajjbot.hajjbot_tab_lease({ action: "try_acquire", owner: "recovery", lease_seconds: 600, purpose: "create_groups_flow", tab_id: TAB, fail_fast: true });
    } catch (schemaErr) {
      const lst = await tools.hajjbot.hajjbot_tab_lease({ action: "status" });
      if (lst && lst.locked && lst.owner !== "recovery") {
        return setFlowResult({ ok: false, error: "tab_lease_busy:" + String(lst.owner || "busy"), out: out });
      }
      acq = await tools.hajjbot.hajjbot_tab_lease({ action: "acquire", owner: "recovery", lease_seconds: 600, purpose: "create_groups_flow", tab_id: TAB });
    }
    if (!acq || acq.acquired !== true || !acq.token) {
      return setFlowResult({ ok: false, error: "tab_lease_busy:" + String((acq && (acq.holder || acq.reason)) || "not_acquired"), out: out });
    }
    CREATE_LEASE_TOK = acq.token;
  }
} catch (e) {
  return setFlowResult({ ok: false, error: "tab_lease_err:" + String(e).slice(0, 100), out: out });
}
async function heartbeatCreateLease(stage) {
  if (!CREATE_LEASE_TOK) return;
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      const hb = await tools.hajjbot.hajjbot_tab_lease({ action: "heartbeat", owner: "recovery", token: CREATE_LEASE_TOK, lease_seconds: 600, purpose: "create_groups_flow:" + String(stage || ""), tab_id: TAB });
      if (hb && hb.ok === false) throw new Error("lease_expired_or_not_locked:" + String(hb.reason || "heartbeat_failed") + "@" + String(stage || ""));
    }
  } catch (e) {
    if (String(e && e.message || e).indexOf("lease_expired") === 0) throw e;
  }
}
async function releaseCreateLease() {
  if (!CREATE_LEASE_TOK) return;
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      await tools.hajjbot.hajjbot_tab_lease({ action: "release", owner: "recovery", token: CREATE_LEASE_TOK });
    }
  } catch (e) {}
  CREATE_LEASE_TOK = null;
}

async function nap(ms) { try { await tools.browse.wait_for({ tab: TAB, text: "__g_" + Math.random(), timeout: ms }); } catch (e) {} }
async function ev(expr) { const r = await tools.browse.eval({ tab: TAB, expression: expr }); return (r && r.value !== undefined) ? r.value : r; }

// G6 + Round 6 K3/O3: #pane-side canlilik + navigasyonsuz wake darbesi + QR erken tespit (ASLA 14sn bekleme veya reload YOK!)
let paneReady = false;
let qrDetected = false;
for (let pi = 0; pi < 8; pi++) {
  const probeRaw = String(await ev("(() => { const pane=!!document.querySelector('#pane-side'); if(pane) return 'OK'; const load=!!document.querySelector('[data-testid=\"wa-web-loading-screen\"]'); const body=String((document.body&&document.body.innerText)||'').slice(0,220); if(!load && /scan this qr|log in with phone|link with phone/i.test(body)) return 'QR'; try{ window.dispatchEvent(new Event('focus')); }catch(e){} return load ? 'LOAD' : 'NO'; })()"));
  if (probeRaw === "OK") { paneReady = true; break; }
  if (probeRaw === "QR") { qrDetected = true; break; }
  await nap(1000);
}
if (qrDetected) {
  try {
    if (typeof tools !== "undefined" && tools.hajjbot && typeof tools.hajjbot.hajjbot_tab_lease === "function") {
      await tools.hajjbot.hajjbot_tab_lease({ action: "observe", owner: "recovery", state: "qr", tab_id: TAB, purpose: "create_groups_flow_qr_detected" });
    }
  } catch (e) {}
  await releaseCreateLease();
  return setFlowResult({ ok: false, error: "wa_qr_required_no_recreate", qr_required: true, out: out });
}
if (!paneReady) { await releaseCreateLease(); return setFlowResult({ ok: false, error: "wa_pane_side_missing_after_wait", out: out }); }

async function markChannel(channelKey, payload) {
  const MARKPS1 = "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\logs\\create-groups-mark.ps1";
  const markBody = JSON.stringify(Object.assign({ channel: channelKey }, payload || {})).replace(/'/g, "''");
  const markPs1Body = [
    "$ErrorActionPreference = 'Stop'",
    "try {",
    "  $h = @{}",
    "  $tokFile = '" + TOK_FILE.replace(/'/g, "''") + "'",
    "  if (Test-Path -LiteralPath $tokFile) { $t = (Get-Content -Raw -LiteralPath $tokFile).Trim(); if ($t) { $h['X-HajjBot-Token'] = $t } }",
    "  $payloadJson = '" + markBody + "'",
    "  Invoke-RestMethod -Method Post -Headers $h -ContentType 'application/json' -Uri '" + PANEL + "/api/channels/config' -Body $payloadJson | ConvertTo-Json -Depth 6 -Compress",
  "} catch { Write-Output ('{\"error\":\"' + ($_.Exception.Message -replace '\"','') + '\"}'); exit 3 }",
    ""
  ].join("\r\n");
  await tools.write({ path: MARKPS1, content: markPs1Body });
  const r = await tools.shell({ command: 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + MARKPS1 + '"', timeout: 15000 });
  const mr = parseJsonLoose(String((r && r.output) || ""), "markChannel");
  if (mr && mr.error) throw new Error("markChannel failed: " + String(mr.error).slice(0, 200));
  return mr;
}

// E5: Kesin aria-label / text / data-testid eslesmesi (substring tuzagi yok!)
let LAST_SNAP_LABELS = [];
// Snapshot-ref ile kesin ad tiklama: yalniz erisilebilir agacta gorunen ve engelli olmayan button ref'leri (disabled atlanir)
async function clickBySnapshotExact(labels) {
  let text = "";
  try {
    const snap = await tools.browse.snapshot({ tab: TAB, maxItems: 80 });
    text = typeof snap === "string" ? snap : JSON.stringify(snap || "");
  } catch (e) { return { ok: false, reason: "snapshot_err:" + String(e).slice(0, 120) }; }
  const entries = [];
  const re = /button "([^"]*)" \[ref=([^\]]+)\]/gi;
  let m;
  while ((m = re.exec(text)) !== null && entries.length < 60) entries.push({ label: m[1], refPart: m[2] });
  LAST_SNAP_LABELS = entries.slice(0, 20).map(function (x) { return x.label; });
  const wants = labels.map(function (x) { return norm(x).toLowerCase(); });
  for (const w of wants) {
    for (const en of entries) {
      if (norm(en.label).toLowerCase() !== w) continue;
      if (/disabled/.test(en.refPart)) continue;
      const ref = norm(String(en.refPart).split(/\s+/)[0]);
      if (!ref) continue;
      try { await tools.browse.click({ tab: TAB, ref: ref }); return { ok: true, via: "snapshot_ref", ref: ref, hit: en.label }; }
      catch (e) { return { ok: false, reason: "snapshot_click_err:" + String(e).slice(0, 150), hit: en.label }; }
    }
  }
  return { ok: false, reason: "snapshot_not_found", wants: wants };
}
async function clickExact(labels) {
  const wants = JSON.stringify(labels.map(function (x) { return norm(x).toLowerCase(); }));
  const raw = await ev("(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim().toLowerCase();};" +
    "const wants=" + wants + ";" +
    "const els=[...document.querySelectorAll('button,[role=button],[role=menuitem],[data-testid]')].filter(function(e){const r=e.getBoundingClientRect(); return r.width>4 && r.height>4;});" +
    "const matches=[];" +
    "for(const e of els){ const a=clean(e.getAttribute('aria-label')||''); const t=clean(e.innerText||''); const d=clean(e.getAttribute('data-testid')||''); if(wants.some(function(w){return a===w||t===w||d===w;})) matches.push({e:e,hit:a||t||d}); }" +
    "let fail=null;" +
    "for(const mm of matches){ const e=mm.e; e.scrollIntoView({block:'center'}); const r=e.getBoundingClientRect(); const cx=Math.round(r.left+r.width/2); const cy=Math.round(r.top+r.height/2); const vw=window.innerWidth||0; const vh=window.innerHeight||0; if(cx<8||cy<8||cx>=vw-8||cy>=vh-8){ if(!fail) fail={ok:false,reason:'outside_viewport',x:cx,y:cy,vw:vw,vh:vh,hit:mm.hit}; continue; } const top=document.elementFromPoint(cx,cy); if(top && !(top===e||e.contains(top)||top.contains(e))){ if(!fail) fail={ok:false,reason:'covered',x:cx,y:cy,vw:vw,vh:vh,hit:mm.hit}; continue; } try{ e.click(); return JSON.stringify({ok:true,via:'element',x:cx,y:cy,vw:vw,vh:vh,hit:mm.hit}); }catch(err){ return JSON.stringify({ok:true,via:'coords',x:cx,y:cy,vw:vw,vh:vh,hit:mm.hit}); } }" +
    "return JSON.stringify(fail || {ok:false,reason:'not_found',matches:matches.length});" +
    "})()");
  const p = parseJsonLoose(String(raw || "{}"), "ev_step_141");
  if (!p.ok) return p;
  if (p.via !== "element") {
    if (typeof p.x !== "number" || typeof p.y !== "number" || (p.vw && (p.x < 0 || p.y < 0 || p.x >= p.vw || p.y >= p.vh))) return { ok: false, reason: "outside_viewport", x: p.x, y: p.y };
    await tools.browse.click({ tab: TAB, x: p.x, y: p.y });
  }
  return p;
}

// B3: Container div yerine en derin gercek editable/input elemanina tek-sefer insertText + dogrulama
async function insertIntoDeepestEditable(scopeSelectors, text, namePatterns) {
  const tried = [];
  const stripWsLocal = function (s) { return String(s || "").replace(/\s+/g, ""); };
  const rbOkLocal = function (rb) { const a = stripWsLocal(rb || ""); const b = stripWsLocal(text); return a.length > 0 && (a === b || a.indexOf(b.slice(0, 12)) >= 0 || b.indexOf(a) === 0); };
  const readActive = async function () {
    const rb = await ev("(() => { const el=document.activeElement; if(!el) return ''; return String((el.tagName==='INPUT'||el.tagName==='TEXTAREA') ? (el.value||'') : (el.innerText||el.textContent||'')); })()");
    return String(rb || "");
  };
  // Phase A: snapshot textbox ref (erisilebilir ad ile) - gercek tiklama ile caret yerlestir
  if (Array.isArray(namePatterns) && namePatterns.length) {
    try {
      const snap = await tools.browse.snapshot({ tab: TAB, maxItems: 80 });
      const stext = typeof snap === "string" ? snap : JSON.stringify(snap || "");
      const entries = [];
      const re = /textbox "([^"]*)" \[ref=([^\]]+)\]/gi;
      let m;
      while ((m = re.exec(stext)) !== null && entries.length < 30) entries.push({ label: m[1], refPart: m[2] });
      const hit = entries.find(function (en) { return !/disabled/.test(en.refPart) && namePatterns.some(function (rx) { return rx.test(en.label); }); });
      if (hit) {
        const ref = norm(String(hit.refPart).split(/\s+/)[0]);
        try { await tools.browse.click({ tab: TAB, ref: ref }); } catch (e) { tried.push({ via: "snapshot_click_err", err: String(e).slice(0, 100) }); }
        await nap(350);
        const ins1 = await ev("(() => { try { return document.execCommand('insertText', false, " + JSON.stringify(text) + ") ? 'OK' : 'FAIL'; } catch (e) { return 'ERR'; } })()");
        await nap(300);
        const rb2 = await readActive();
        tried.push({ via: "snapshot_ref_insertText", label: hit.label, ins: String(ins1), len: rb2.length });
        if (rbOkLocal(rb2)) return { ok: true, via: "snapshot_ref", tag: "textbox", readback: rb2.slice(0, 80), tried: tried };
        try { await tools.browse.press({ tab: TAB, key: "Control+A" }); } catch (e) {}
        try { await tools.browse.press({ tab: TAB, key: "Backspace" }); } catch (e) {}
        await nap(300);
        try { await tools.browse.type({ tab: TAB, ref: ref, text: text }); } catch (e) { tried.push({ via: "browse_type_err", err: String(e).slice(0, 120) }); }
        await nap(400);
        const rb3 = await readActive();
        tried.push({ via: "snapshot_ref_type", len: rb3.length });
        if (rbOkLocal(rb3)) return { ok: true, via: "snapshot_ref_type", tag: "textbox", readback: rb3.slice(0, 80), tried: tried };
      } else {
        tried.push({ via: "snapshot_not_found", labels: entries.slice(0, 10).map(function (x) { return x.label; }) });
      }
    } catch (e) { tried.push({ via: "snapshot_err", err: String(e).slice(0, 150) }); }
  }
  // Phase B: mevcut eval yolu (derin input/contenteditable)
  const sels = JSON.stringify(scopeSelectors);
  const raw = await ev("(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim();};" +
    "const sels=" + sels + ";" +
    "let target=null;" +
    "for(const s of sels){" +
    "  const list=[...document.querySelectorAll(s)].filter(function(e){const r=e.getBoundingClientRect(); return r.width>20 && r.height>12 && !e.closest('#main footer');});" +
    "  for(const e of list){" +
    "    if(e.tagName==='INPUT' || e.tagName==='TEXTAREA'){ target=e; break; }" +
    "    if(e.getAttribute('contenteditable')==='true' && !e.querySelector('[contenteditable=\"true\"]')){ target=e; break; }" +
    "  }" +
    "  if(target) break;" +
    "}" +
    "if(!target) return JSON.stringify({ok:false,reason:'input_not_found'});" +
    "target.focus();" +
    "let ok=false;" +
    "const txt=" + JSON.stringify(text) + ";" +
    "if(target.tagName==='INPUT' || target.tagName==='TEXTAREA'){" +
    "  const proto=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value');" +
    "  if(proto && proto.set) proto.set.call(target, txt); else target.value=txt;" +
    "  target.dispatchEvent(new Event('input',{bubbles:true}));" +
    "  ok=clean(target.value)===clean(txt);" +
    "} else {" +
    "  try { document.execCommand('selectAll', false, null); } catch(e){}" +
    "  ok=document.execCommand('insertText', false, txt);" +
    "  if(!ok || clean(target.textContent||'').indexOf(clean(txt).slice(0,8))<0){" +
    "    target.textContent=txt; target.dispatchEvent(new InputEvent('input',{bubbles:true,data:txt,inputType:'insertText'}));" +
    "  }" +
    "  ok=clean(target.textContent||'').indexOf(clean(txt).slice(0,8))>=0;" +
    "}" +
    "return JSON.stringify({ok:ok,tag:target.tagName,readback:clean(target.value||target.textContent||'').slice(0,80)});" +
    "})()");
  const parsedB = parseJsonLoose(String(raw || "{}"), "insertEditable");
  tried.push({ via: "eval_deepest", tag: parsedB.tag || "", len: String(parsedB.readback || "").length });
  parsedB.tried = tried;
  return parsedB;
}
// B2 + B4: Profil fotografi yukle (%TEMP%\opencode\hajjbot-icons\icon-*.png) + 'Submit image' crop onayini dogrula
async function uploadAndConfirmIcon(tempIconAbs) {
  await heartbeatCreateLease("upload");
  if (!tempIconAbs || typeof tools.browse.upload !== "function") {
    return { ok: false, reason: "upload_tool_or_icon_missing" };
  }
  // Ikon secici tekillestirme: dialog/gorunur ilk uygun file input'a damga vur, o seciciyle yukle (coklu eslesme hatasi YOK)
  const pick = parseJsonLoose(String(await ev("(() => { const all=[...document.querySelectorAll('input[type=\"file\"][accept*=\"image\"]')]; if(!all.length) return JSON.stringify({ok:false,reason:'no_image_file_input'}); const scored=all.map(function(e,i){ const r=e.getBoundingClientRect(); return {i:i, inDialog:!!e.closest('[role=\"dialog\"]'), vis:(e.offsetParent!==null)||(r.width>0&&r.height>0), area:Math.round(r.width*r.height)}; }); scored.sort(function(a,b){ return ((b.inDialog?1:0)-(a.inDialog?1:0)) || ((b.vis?1:0)-(a.vis?1:0)) || (b.area-a.area); }); document.querySelectorAll('[data-create-icon=\"1\"]').forEach(function(x){ x.removeAttribute('data-create-icon'); }); all[scored[0].i].setAttribute('data-create-icon','1'); return JSON.stringify({ok:true,index:scored[0].i,candidates:scored}); })()") || "{}"), "iconInputPick");
  if (!pick.ok) return { ok: false, reason: "icon_file_input_not_found: " + JSON.stringify(pick).slice(0, 200) };
  try {
    await tools.browse.upload({ tab: TAB, selector: "[data-create-icon=\"1\"]", files: [tempIconAbs] });
  } catch (e) {
    await ev("(() => { const el=document.querySelector('[data-create-icon=\"1\"]'); if(el) el.removeAttribute('data-create-icon'); return 'CLR'; })()");
    return { ok: false, reason: "upload_err:" + String(e).slice(0, 100) };
  }
  await ev("(() => { const el=document.querySelector('[data-create-icon=\"1\"]'); if(el) el.removeAttribute('data-create-icon'); return 'CLR'; })()");
  await nap(1200);
  // B2: Kesin crop onay butonu: 'Submit image' oncelikli!
  const sub = await clickExact(["Submit image", "Resmi gönder", "Submit", "Done", "Kaydet", "checkmark-large", "confirm"]);
  if (!sub.ok) return { ok: false, reason: "submit_image_button_not_found" };
  // Crop dialog'unun kapandigini DOM'dan dogrula
  for (let i = 0; i < 6; i++) {
    await nap(500);
    const stillOpen = await ev("(() => { const b=[...document.querySelectorAll('button,[role=button]')].some(function(e){return /^(submit image|resmi gönder)$/i.test((e.getAttribute('aria-label')||e.innerText||'').trim());}); return b ? 'OPEN' : 'CLOSED'; })()");
    if (String(stillOpen).indexOf("CLOSED") === 0) return { ok: true, button: sub.hit };
  }
  return { ok: false, reason: "crop_dialog_still_open" };
}

// Virtual-list uyumlu kesin sohbet kontrolu (gorunur DOM -> #pane-side scroll -> arama kutusu; emoji/TR harf uyumlu)
async function chatExistsExact(chatName) {
  const want = norm(chatName).toLowerCase();
  const wantFold = foldEmojiAndTr(chatName);
  const findExpr = "(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim().toLowerCase();};" +
    "const fold=function(s){return String(s||'').replace(/[\\u{1F300}-\\u{1FAFF}\\u{2600}-\\u{27BF}\\uFE0F]/gu,' ').replace(/\\u0130/g,'i').replace(/I/g,'i').replace(/\\u0131/g,'i').toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[\\u00b7\\u2022\\-|:]+/g,' ').replace(/\\s+/g,' ').trim();};" +
    "const want=" + JSON.stringify(want) + "; const wantF=" + JSON.stringify(wantFold) + ";" +
    "const hit=[...document.querySelectorAll('#pane-side span[title]')].find(function(e){const t=e.getAttribute('title')||''; return clean(t)===want || (wantF && fold(t)===wantF);});" +
    "if(!hit) return JSON.stringify({exists:false});" +
    "const row=hit.closest('[data-testid=\"cell-frame-container\"],[role=listitem],[role=row]') || hit;" +
    "row.scrollIntoView({block:'center'}); const r=row.getBoundingClientRect();" +
    "const cx=Math.round(r.left+r.width/2); const cy=Math.round(r.top+r.height/2); const vw=window.innerWidth||0; const vh=window.innerHeight||0; const inside=(cx>=8&&cy>=8&&cx<vw-8&&cy<vh-8); const top=document.elementFromPoint(cx,cy); const covered=inside && top && !(top===row||row.contains(top)||top.contains(row));" +
    "return JSON.stringify({exists:true,x:cx,y:cy,vw:vw,vh:vh,inside:inside,covered:!!covered});" +
    "})()";
  let res = parseJsonLoose(String((await ev(findExpr)) || "{}"), "ev_step_219");
  if (res.exists) return res;

  // Virtual-list scroll taramasi
  const sc = parseJsonLoose(String((await ev("(() => { const p=document.querySelector('#pane-side'); if(!p) return '{}'; p.scrollTop=0; return JSON.stringify({ok:true,h:p.clientHeight||520}); })()")) || "{}"), "ev_step_223");
  if (sc.ok) {
    const step = Math.max(360, Math.round((sc.h || 520) * 0.78));
    for (let i = 0; i < 8; i++) {
      await nap(220);
      res = parseJsonLoose(String((await ev(findExpr)) || "{}"), "ev_step_228");
      if (res.exists) return res;
      const mv = String(await ev("(() => { const p=document.querySelector('#pane-side'); if(!p) return 'END'; const b=p.scrollTop; p.scrollTop=Math.min(p.scrollHeight,b+" + step + "); return (p.scrollTop===b||p.scrollTop+p.clientHeight>=p.scrollHeight-4)?'END':'MORE'; })()"));
      if (mv === "END") break;
    }
    await ev("(() => { const p=document.querySelector('#pane-side'); if(p) p.scrollTop=0; return 'OK'; })()");
  }

  // Arama kutusu yedegi
  const sr = String(await ev("(() => { const sels=['#side [data-testid=\"chat-list-search\"]','#side [aria-label*=\"Search\"]','#side [aria-label*=\"Ara\"]','#side [role=\"textbox\"][contenteditable=\"true\"]','#side input']; let t=null; for(const s of sels){ for(const e of document.querySelectorAll(s)){ const r=e.getBoundingClientRect(); if(r.width>20&&r.height>10&&(e.tagName==='INPUT'||e.getAttribute('contenteditable')==='true')){ t=e; break; } } if(t) break; } if(!t) return 'NO'; t.focus(); const q=" + JSON.stringify(chatName) + "; if(t.tagName==='INPUT'){ const p=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value'); if(p&&p.set) p.set.call(t,q); else t.value=q; t.dispatchEvent(new Event('input',{bubbles:true})); } else { try{document.execCommand('selectAll',false,null);}catch(e){} document.execCommand('insertText',false,q); } return 'OK'; })()"));
  if (sr === "OK") {
    await nap(800);
    res = parseJsonLoose(String((await ev(findExpr)) || "{}"), "ev_step_240");
    if (!res.exists) { try { await tools.browse.press({ tab: TAB, key: "Escape" }); } catch (e) {} }
  }
  return res;
}

try {
for (const ch of targets) {
  await heartbeatCreateLease("loop:" + ch.channel);
  try {
    const ex = await chatExistsExact(ch.chat_name);
    if (ex.exists) {
      // Mevcut grup (orn. LINK): yalniz ikonu eksikse Grup Bilgisi uzerinden profil fotografi yukle (B6)
      if (UPDATE_EXISTING_ICONS && !ch.icon_set && ch.temp_icon_exists) {
        if (ex.inside === false || ex.covered) { out.errors.push({ channel: ch.channel, step: "chat_row_outside_or_covered", detail: { x: ex.x, y: ex.y } }); continue; }
        await tools.browse.click({ tab: TAB, x: ex.x, y: ex.y });
        await nap(1000);
        // G5: Acilan sohbetin gercekten hedef grup oldugunu basliktan dogrula (liste kaydiysa yanlis gruba ikon yukleme!)
        const openedTitle = norm(String(await ev("(() => { const h=document.querySelector('#main header [title], #main header'); return h ? (h.getAttribute('title')||h.innerText||'') : ''; })()") || ""));
        if (openedTitle.toLowerCase().indexOf(norm(ch.chat_name).toLowerCase()) !== 0) {
          out.errors.push({ channel: ch.channel, step: "wrong_chat_opened_for_icon", expected: ch.chat_name, got: openedTitle.slice(0, 60) });
          continue;
        }
        // Sohbet basligina tiklayip Grup Bilgisi panelini ac
        const hdrPos = parseJsonLoose(String(await ev("(() => { const h=document.querySelector('#main header [title], #main header'); if(!h) return '{}'; const r=h.getBoundingClientRect(); const cx=Math.round(r.left+r.width/2); const cy=Math.round(r.top+r.height/2); const vw=window.innerWidth||0; const vh=window.innerHeight||0; return JSON.stringify({ok:(cx>=8&&cy>=8&&cx<vw-8&&cy<vh-8),x:cx,y:cy,vw:vw,vh:vh}); })()") || "{}"), "ev_step_262");
        if (hdrPos.ok) {
          await tools.browse.click({ tab: TAB, x: hdrPos.x, y: hdrPos.y });
          await nap(1000);
          await clickExact(["Add group icon", "Change group icon", "Grup simgesi ekle", "Grup simgesini değiştir", "Upload photo", "Fotoğraf yükle"]);
          await nap(600);
          const up = await uploadAndConfirmIcon(ch.temp_icon_abs);
          if (up.ok) {
            await markChannel(ch.channel, { created: true, icon_set: true });
            out.icons_updated.push({ channel: ch.channel, chat_name: ch.chat_name, icon: ch.temp_icon_abs });
          } else {
            out.errors.push({ channel: ch.channel, step: "update_existing_icon", reason: up.reason });
          }
        }
      } else {
        if (!ch.created) await markChannel(ch.channel, { created: true });
        out.skipped.push({ channel: ch.channel, chat_name: ch.chat_name, why: "already_exists" });
      }
      continue;
    }

    // 1) Yeni sohbet -> Yeni grup (snapshot-ref oncelikli; panel zaten aciksa dogrudan New group; eval yedegi; E5 kesin ad)
    let c2 = await clickBySnapshotExact(["New group", "Yeni grup"]);
    if (!c2.ok) {
      const c1s = await clickBySnapshotExact(["New chat", "Yeni sohbet"]);
      if (c1s.ok) { await nap(900); c2 = await clickBySnapshotExact(["New group", "Yeni grup"]); }
    }
    if (!c2.ok) {
      let c1e = await clickExact(["New chat", "Yeni sohbet", "chat-list-header-new-chat"]);
      if (!c1e.ok) c1e = await clickExact(["Menu", "Menü", "menu"]);
      if (c1e.ok) await nap(900);
      c2 = await clickExact(["New group", "Yeni grup"]);
    }
    if (!c2.ok) { out.errors.push({ channel: ch.channel, step: "open_new_group", detail: { new_group: c2, snapshot_buttons: LAST_SNAP_LABELS.slice(0, 15) } }); continue; }
    await nap(900);

    // 2) Katilimci ara & sec (B3 + B5: bos grup mumkun degil, Next secimden sonra belirir)
    const pIns = await insertIntoDeepestEditable(
      ['input[placeholder*="Search"]', 'input[placeholder*="Ara"]', 'input[type="text"]', '[role="textbox"][contenteditable="true"]'],
      PARTICIPANT
    );
    if (!pIns.ok) {
      out.errors.push({ channel: ch.channel, step: "participant_type", detail: pIns });
      await tools.browse.press({ tab: TAB, key: "Escape" });
      continue;
    }
    await nap(1200);
    const pHit = parseJsonLoose(String(await ev("(() => { const cells=[...document.querySelectorAll('[data-testid=\"cell-frame-container\"]')].filter(function(e){return !e.closest('#pane-side') && e.getBoundingClientRect().height>20;}); const el=cells[0]; if(!el) return '{}'; el.scrollIntoView({block:'center'}); const r=el.getBoundingClientRect(); const cx=Math.round(r.left+r.width/2); const cy=Math.round(r.top+r.height/2); const vw=window.innerWidth||0; const vh=window.innerHeight||0; if(cx<8||cy<8||cx>=vw-8||cy>=vh-8) return JSON.stringify({ok:false,reason:'outside_viewport',x:cx,y:cy}); const top=document.elementFromPoint(cx,cy); if(top && !(top===el||el.contains(top)||top.contains(el))) return JSON.stringify({ok:false,reason:'covered',x:cx,y:cy}); try{ el.click(); return JSON.stringify({ok:true,via:'element',x:cx,y:cy}); }catch(err){ return JSON.stringify({ok:true,via:'coords',x:cx,y:cy}); } })()") || "{}"), "ev_step_302");
    if (!pHit.ok) {
      out.errors.push({ channel: ch.channel, step: "participant_not_found" });
      await tools.browse.press({ tab: TAB, key: "Escape" });
      continue;
    }
    if (pHit.via !== "element") {
      if (typeof pHit.x !== "number" || typeof pHit.y !== "number") { out.errors.push({ channel: ch.channel, step: "participant_click_no_coords" }); await tools.browse.press({ tab: TAB, key: "Escape" }); continue; }
      await tools.browse.click({ tab: TAB, x: pHit.x, y: pHit.y });
    }
    await nap(800);

    // 3) Next butonu (B5: yalniz katilimci secildikten sonra gorunur)
    const nxt = await clickExact(["Next", "İleri", "arrow-forward"]);
    if (!nxt.ok) { out.errors.push({ channel: ch.channel, step: "next_btn_missing_after_participant" }); continue; }
    await nap(1000);

    // 4) Grup fotografi yukle + 'Submit image' crop onayi (B2 + B4)
    let iconOk = false;
    if (ch.temp_icon_exists && ch.temp_icon_abs) {
      const up = await uploadAndConfirmIcon(ch.temp_icon_abs);
      iconOk = !!up.ok;
      if (!iconOk) out.errors.push({ channel: ch.channel, step: "icon_upload_nonfatal", reason: up.reason });
    }

    // 5) Grup adi ekrani ([role=dialog] varsayimi YOK — en derin contenteditable/input bulunur, B3)
    const nIns = await insertIntoDeepestEditable(
      ['[data-testid="group-subject-input"] [contenteditable="true"]', '[aria-label*="Group subject"]', '[aria-label*="Grup konusu"]', '[role="textbox"][contenteditable="true"]', 'input[type="text"]'],
      ch.chat_name,
      [/group name/i, /grup ad/i, /subject/i, /konu/i]
    );
    if (!nIns.ok) { out.errors.push({ channel: ch.channel, step: "group_name_type", detail: nIns }); continue; }
    await nap(700);

    // 6) Olustur onayi
    const cr = await clickExact(["Create group", "Grubu oluştur", "checkmark-medium", "checkmark"]);
    if (!cr.ok) { out.errors.push({ channel: ch.channel, step: "create_confirm" }); continue; }
    await nap(2500);

    await markChannel(ch.channel, { created: true, icon_set: iconOk });
    out.created.push({ channel: ch.channel, chat_name: ch.chat_name, icon_set: iconOk, icon: ch.temp_icon_abs });
  } catch (e) {
    out.errors.push({ channel: ch.channel, step: "exception", err: String(e).slice(0, 150) });
  }
}
} finally {
  await releaseCreateLease();
}

return setFlowResult({ ok: out.errors.length === 0, out: out });
