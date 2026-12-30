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
const st = { v: "v9", at: new Date().toISOString(), pages_resolved: 0, tabs_opened: 0, tabs_closed: 0, raw_codes: 0, new_codes: 0, accepted_tr: 0, errors: [] };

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
const doneArr = await readJ(DONE_PATH, []);
const doneSet = new Set(Array.isArray(doneArr) ? doneArr : []);
const queueUrls = (Array.isArray(qObj.urls) ? qObj.urls : []).filter(function (u) { return u && !doneSet.has(u) && !/whatsapp\.com/i.test(u); });

// K-77 v9.0: Fast non-login-wall SERP & Link-Hub queries (replaces slow 63s 0-code login walls; <=28s total!)
const SOCIAL_FALLBACKS = [
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22umre%22+OR+%22mekke%22+%22medine%22+grubu&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22hatim%22+OR+%22mukabele%22+OR+%22kur%27an%22+grubu&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22hadis%22+OR+%22tefsir%22+OR+%22islami+sohbet%22+grubu&lr=11508&within=77",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22dhbt%22+OR+%22mbsts%22+OR+%22ilahiyat%22+OR+%22diyanet%22&lr=11508&within=77",
  "https://www.bing.com/search?q=%22chat.whatsapp.com%22+umre+hatim+kuran+islami+sohbet+turkiye&setlang=tr&filters=ex1%3a%22ez3%22",
  "https://www.bing.com/search?q=%22chat.whatsapp.com%22+facebook+umre+OR+hatim+OR+dua+OR+zikir+grubu&setlang=tr",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+%22dua+grubu%22+OR+%22salavat%22+OR+%22zikir%22+OR+%22haf%C4%B1zl%C4%B1k%22&lr=11508",
  "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+t.me+OR+linktr.ee+kuran+OR+umre+OR+islami+sohbet&lr=11508"
];
const rot = Math.floor(Date.now() / 480000) % SOCIAL_FALLBACKS.length;
const fallbackPick = [];
const wantSocial = queueUrls.length >= 3 ? 2 : 3;
for (let fi = 0; fi < wantSocial; fi++) {
  fallbackPick.push(SOCIAL_FALLBACKS[(rot + fi) % SOCIAL_FALLBACKS.length]);
}
const batch = queueUrls.slice(0, 3).concat(fallbackPick);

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
      expression: "(() => { const re=/chat\\.whatsapp\\.com\\/(?:invite\\/)?([A-Za-z0-9]{20,24})(?![A-Za-z0-9])/gi; const out=[]; const seen={}; function scan(s){ let m; re.lastIndex=0; while((m=re.exec(s||''))!==null){ if(!seen[m[1]]){seen[m[1]]=1;out.push(m[1]);} } } scan(location.href); for(const a of document.querySelectorAll('a[href]')){ let h=a.getAttribute('href')||''; const bm=h.match(/[?&]u=a1([A-Za-z0-9_-]+)/); if(bm){ try{ const b=bm[1].replace(/-/g,'+').replace(/_/g,'/'); h=atob(b+'='.repeat((4-b.length%4)%4)); }catch(e){} } try{h=decodeURIComponent(h);}catch(e){} scan(h); } scan(document.body?document.body.innerText.slice(0,120000):''); return JSON.stringify({codes:out}); })()"
    });
    const rawVal = (evRes && evRes.value !== undefined) ? evRes.value : evRes;
    let parsed = {};
    try { parsed = JSON.parse(String(rawVal || "{}")); } catch (e) {}
    for (const c of (parsed.codes || [])) {
      if (!seenC[c]) { seenC[c] = 1; harvested.push(c); }
    }
    st.pages_resolved++;
    if (u.includes("/git/")) doneSet.add(u);
  } catch (e) {
    // Live catch: Next.js /git/<slug> often auto-redirects directly to chat.whatsapp.com/<CODE> mid-eval!
    const errStr = String(e || "");
    const reNav = /chat\.whatsapp\.com\/(?:invite\/)?([A-Za-z0-9]{20,24})(?![A-Za-z0-9])/gi;
    let m;
    let gotFromRedirect = false;
    while ((m = reNav.exec(errStr)) !== null) {
      if (!seenC[m[1]]) { seenC[m[1]] = 1; harvested.push(m[1]); }
      gotFromRedirect = true;
    }
    const isChannelOrTg = /whatsapp\.com\/channel\/|t\.me\//i.test(errStr);
    if (u.includes("/git/")) doneSet.add(u);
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
          const reUrl = /chat\.whatsapp\.com\/(?:invite\/)?([A-Za-z0-9]{20,24})(?![A-Za-z0-9])/gi;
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

await writeJ(DONE_PATH, Array.from(doneSet).slice(-1000));

st.raw_codes = harvested.length;
if (harvested.length > 0) {
  const chk = await tools.hajjbot.hajjbot_check_codes({ codes: harvested });
  const fresh = (chk && Array.isArray(chk.new_codes)) ? chk.new_codes : [];
  st.new_codes = fresh.length;
  if (fresh.length > 0) {
    const outPath = ROOT + "\\logs\\outbox\\social_derin_batch.txt";
    await tools.write({ path: outPath, content: fresh.map(function (c) { return "https://chat.whatsapp.com/" + c; }).join("\n") + "\n" });
    const cmd = '& "' + HJ_EXE + '" --compact ingest-smart --file "' + outPath + '" --source "social-derin-v8" --hint "v8 NextJs-Git+SocialDerin" --apply';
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
