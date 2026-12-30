// HajjBot v8.0 APEX-OMNI-15X — Tier-4 0-LLM Next.js `/git/<slug>` & Deep Social Forum Resolver (Solves K-58!)
// - PERMANENT WA TAB LAW: NEVER touches, opens, reloads, or navigates `web.whatsapp.com` or `chat.whatsapp.com`!
// - Reads `data/wpg_git_queue.json` (populated by Rust `hajjbot-nextjs-dir` from `whatsappgruplari.com/kategori/din`)
// - Opens up to 6 Next.js `/git/` pages in `omniscout-research` tab group, waits for client JS hydration to reveal the
//   `a[href*="chat.whatsapp.com"]` link (WITHOUT clicking/navigating to WhatsApp!), extracts codes, closes tab!
// - Also mines live Turkish Facebook/Forum search pages for `chat.whatsapp.com/` invite codes!
const ROOT = "C:\\COMPUTERUSEAGENT\\whatsapp-groups";
const QUEUE_PATH = ROOT + "\\data\\wpg_git_queue.json";
const DONE_PATH = ROOT + "\\data\\wpg_git_done.json";
const HJ_EXE = ROOT + "\\rust\\target\\release\\hj.exe";
const T0 = Date.now();
const st = { v: "v11", at: new Date().toISOString(), pages_resolved: 0, git_resolved: 0, tabs_opened: 0, tabs_closed: 0, raw_codes: 0, new_codes: 0, accepted_tr: 0, errors: [] };

async function readJ(p, def) {
  try { const r = await tools.read({ path: p }); return JSON.parse((r && r.content) || ""); } catch (e) { return def; }
}
async function writeJ(p, obj) {
  try { await tools.write({ path: p, content: JSON.stringify(obj, null, 2) }); return true; } catch (e) { return false; }
}
function extractTabId(res) {
  if (!res) return null;
  if (typeof res === "number" || typeof res === "string") return res;
  return res.tab || res.id || (res.data && (res.data.tab || res.data.id)) || null;
}

const qObj = await readJ(QUEUE_PATH, { urls: [] });
const rawDone = await readJ(DONE_PATH, {});
const TTL_MS = 7 * 86400 * 1000;
const nowMs = Date.now();
const doneMap = {};
if (Array.isArray(rawDone)) {
  for (const u of rawDone) { if (u) doneMap[u] = new Date(nowMs).toISOString(); }
} else if (rawDone && typeof rawDone === "object") {
  for (const k of Object.keys(rawDone)) {
    const ts = Date.parse(rawDone[k] || "");
    if (!isNaN(ts) && (nowMs - ts) < TTL_MS) doneMap[k] = rawDone[k];
  }
}
const doneSet = new Set(Object.keys(doneMap));
// K-92 & K-96 v10.0: Score Islamic /git/ slugs FIRST (drop gaming/spam), resolve up to 6 /git/ pages + 2 Open-Chat SERPs per run!
function gitSlugScore(u) {
  const s = String(u || "").toLowerCase();
  if (/league-of-legends|wild-rift|valorant|pubg|fitness|bahis|kripto|yks|tyt|ayt|oyun|anime|anksiyete|ticaret|inferno|edebiyat|yorumlar|ask-i-dildade|esma-ve-chat|\/git\/grup-\d+$/.test(s)) return -100;
  let sc = 0;
  if (/umre|hac|kuran|kur-an|hatim|mukabele|hadis|tefsir|fikih|fetva|siyer|ilmihal|ilahiyat|dhbt|mbsts|dkab|diyanet|din-gorevli|imam|hafiz|muhammed|ehli-sunnet|ehlibeyt|dua|zikir|salavat|namaz|tasavvuf|risale|ali-erbas|kudus|filistin|cami|cenette|cennet|kelam|munadi|islam|dini/.test(s)) sc += 100;
  if (sc > 0 && /sohbet|yardimlasma|istisare|paylasim|soru|hatim|okuma|calisma/.test(s)) sc += 25;
  return sc;
}
const queueUrls = (Array.isArray(qObj.urls) ? qObj.urls : [])
  .filter(function (u) { return u && !doneSet.has(u) && !/whatsapp\.com/i.test(u) && gitSlugScore(u) > 0; })
  .sort(function (a, b) { return gitSlugScore(b) - gitSlugScore(a); });

// K-103 v11.0 PHOENIX: 100% Freshness-Filtered (`within=77`/`within=1`/`ez2`/`telegra.ph`/`notion.site`) Open-Chat SERPs!
const SOCIAL_FALLBACKS = [
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22hatim+grubu%22+OR+%22c%C3%BCz+payla%C5%9F%C4%B1m%22+OR+%22mukabele%22&lr=11508&within=1",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22dini+sohbet%22+OR+%22islami+sohbet%22+grubu+kat%C4%B1l&lr=11508&within=1",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22umre+yard%C4%B1mla%C5%9Fma%22+OR+%22bireysel+umre%22+OR+%22umre+arkada%C5%9F%22&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22dhbt+%C3%A7al%C4%B1%C5%9Fma%22+OR+%22a%C3%B6f+ilahiyat%22+OR+%22ilitam%22&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=site:telegra.ph+%22chat.whatsapp.com%22+hatim+OR+kuran+OR+umre+OR+ilahiyat&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=site:notion.site+%22chat.whatsapp.com%22+kuran+OR+hatim+OR+umre+OR+ilahiyat&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=site:facebook.com/groups+%22chat.whatsapp.com%22+kuran+OR+hatim+OR+umre+OR+ilahiyat&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22zikir+halkas%C4%B1%22+OR+%22salavat+zinciri%22+OR+%22dua+karde%C5%9Fli%C4%9Fi%22&lr=11508&within=77",
  "https://www.bing.com/search?q=%22chat.whatsapp.com%22+hatim+grubu+cuz+paylasim+dini+sohbet+turkiye&setlang=tr&filters=ex1%3a%22ez2%22",
  "https://www.bing.com/search?q=%22chat.whatsapp.com%22+bireysel+umre+dhbt+calisma+aof+ilahiyat+ilitam+turkiye&setlang=tr&filters=ex1%3a%22ez2%22"
];
const rot = Math.floor(Date.now() / 480000) % SOCIAL_FALLBACKS.length;
const fallbackPick = [];
const wantGit = Math.min(6, queueUrls.length);
const wantSocial = wantGit === 0 ? 4 : (wantGit >= 5 ? 1 : 2);
for (let fi = 0; fi < wantSocial; fi++) {
  fallbackPick.push(SOCIAL_FALLBACKS[(rot + fi) % SOCIAL_FALLBACKS.length]);
}
const batch = queueUrls.slice(0, wantGit).concat(fallbackPick);

const harvested = [];
const seenC = {};

for (const u of batch) {
  let tabId = null;
  try {
    const opened = await tools.browse.tabs({ action: "new", url: u, group: "omniscout-research" });
    tabId = extractTabId(opened);
    if (!tabId) continue;
    st.tabs_opened++;
    // Wait for Next.js client JS / countdown hydration (6.5s for /git/, 3.2s for SERP)
    const waitMs = u.includes("/git/") ? 6500 : 3200;
    try { await tools.browse.wait_for({ tab: tabId, text: "chat.whatsapp.com", timeout: waitMs }); } catch (e) {}
    const evRes = await tools.browse.eval({
      tab: tabId,
      expression: "(() => { const re=/chat\\.whatsapp\\.com\\/(?:invite\\/)?([A-Za-z0-9]{22})(?![A-Za-z0-9])/gi; const out=[]; const seen={}; function scan(s){ let m; re.lastIndex=0; while((m=re.exec(s||''))!==null){ if(!seen[m[1]]){seen[m[1]]=1;out.push(m[1]);} } } scan(location.href); for(const a of document.querySelectorAll('a[href]')){ let h=a.getAttribute('href')||''; const bm=h.match(/[?&]u=a1([A-Za-z0-9_-]+)/); if(bm){ try{ const b=bm[1].replace(/-/g,'+').replace(/_/g,'/'); h=atob(b+'='.repeat((4-b.length%4)%4)); }catch(e){} } try{h=decodeURIComponent(h);}catch(e){} scan(h); } scan(document.body?document.body.innerText.slice(0,120000):''); return JSON.stringify({codes:out}); })()"
    });
    const rawVal = (evRes && evRes.value !== undefined) ? evRes.value : evRes;
    let parsed = {};
    try { parsed = JSON.parse(String(rawVal || "{}")); } catch (e) {}
    for (const c of (parsed.codes || [])) {
      if (!seenC[c]) { seenC[c] = 1; harvested.push(c); }
    }
    st.pages_resolved++;
    if (u.includes("/git/")) { doneSet.add(u); doneMap[u] = new Date().toISOString(); st.git_resolved++; }
  } catch (e) {
    // Live catch: Next.js /git/<slug> often auto-redirects directly to chat.whatsapp.com/<CODE> mid-eval!
    const errStr = String(e || "");
    const reNav = /chat\.whatsapp\.com\/(?:invite\/)?([A-Za-z0-9]{22})(?![A-Za-z0-9])/gi;
    let m;
    let gotFromRedirect = false;
    while ((m = reNav.exec(errStr)) !== null) {
      if (!seenC[m[1]]) { seenC[m[1]] = 1; harvested.push(m[1]); }
      gotFromRedirect = true;
    }
    const isChannelOrTg = /whatsapp\.com\/channel\/|t\.me\//i.test(errStr);
    if (u.includes("/git/")) { doneSet.add(u); doneMap[u] = new Date().toISOString(); }
    if (gotFromRedirect || isChannelOrTg) {
      st.pages_resolved++;
    } else {
      st.errors.push(errStr.slice(0, 70));
    }
  } finally {
    if (tabId) {
      // Also check final tab URL before closing in case redirect landed on chat.whatsapp.com/!
      try {
        const tl = await tools.browse.tabs({ action: "list" });
        const arr = Array.isArray(tl) ? tl : (tl && (tl.tabs || tl.data) || []);
        const me = arr.find(function (x) { return String(x.id || x.tab) === String(tabId); });
        if (me && me.url) {
          const reUrl = /chat\.whatsapp\.com\/(?:invite\/)?([A-Za-z0-9]{22})(?![A-Za-z0-9])/gi;
          let m2;
          while ((m2 = reUrl.exec(String(me.url))) !== null) {
            if (!seenC[m2[1]]) { seenC[m2[1]] = 1; harvested.push(m2[1]); }
          }
        }
      } catch (e) {}
      try { await tools.browse.tabs({ action: "close", tab: tabId }); st.tabs_closed++; } catch (e) {}
    }
  }
}

const doneKeys = Object.keys(doneMap).slice(-1000);
const trimmedDone = {};
for (const k of doneKeys) trimmedDone[k] = doneMap[k];
await writeJ(DONE_PATH, trimmedDone);

st.raw_codes = harvested.length;
if (harvested.length > 0) {
  const chk = await tools.hajjbot.hajjbot_check_codes({ codes: harvested });
  const fresh = (chk && Array.isArray(chk.new_codes)) ? chk.new_codes : [];
  st.new_codes = fresh.length;
  if (fresh.length > 0) {
    const outPath = ROOT + "\\logs\\outbox\\social_derin_batch.txt";
    await tools.write({ path: outPath, content: fresh.map(function (c) { return "https://chat.whatsapp.com/" + c; }).join("\n") + "\n" });
    const cmd = '& "' + HJ_EXE + '" --compact ingest-smart --file "' + outPath + '" --source "social-derin-v10" --hint "v10 Tier0-Git+OpenChat" --apply';
    const ig = await tools.shell({ command: cmd, timeout: 60000 });
    const igTxt = String((ig && ig.output) || "");
    try {
      const i = igTxt.indexOf("{"); const j = igTxt.lastIndexOf("}");
      if (i >= 0 && j > i) st.accepted_tr = Number(JSON.parse(igTxt.slice(i, j + 1)).accepted_tr || 0);
    } catch (e) {}
  }
}

st.ms = Date.now() - T0;
return { state: st };
