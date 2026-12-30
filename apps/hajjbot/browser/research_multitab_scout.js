// HajjBot v7.0 HYDRA-10X OMNISCOUT — 15-Category × 81-Province Freshness-Filtered Chrome Scout + Bio-Hopper Feeder!
// - PERMANENT WA TAB LAW: NEVER touches, opens, reloads, or navigates `web.whatsapp.com` or `chat.whatsapp.com`!
// - Solves K-47:
//     1) Uses 15-category × 81-province freshness-filtered queries (`tbs=qdr:m` / `ez3` / `within=77`) — NEVER wraps out!
//     2) Extracts BOTH direct `chat.whatsapp.com/` codes AND promising SERP target URLs -> appends to `hop_url_queue.jsonl`
//        so Rust `BIO-HOPPER` deep-crawls every Linktree/Beacons/Directory/Forum/Facebook page in BoringSSL!
//     3) Pipes fresh codes through `hj.exe ingest-smart --apply` v7 (full HTML entity decode + 15-cat lexicon + retry queue!)
const ROOT = "C:\\COMPUTERUSEAGENT\\whatsapp-groups";
const CURSOR_PATH = ROOT + "\\data\\omniscout_cursor.json";
const CUSTOM_PATH = ROOT + "\\data\\omniscout_custom_queries.json";
const HOP_PATH = ROOT + "\\data\\hop_url_queue.jsonl";
const HJ_EXE = ROOT + "\\rust\\target\\release\\hj.exe";
const T0 = Date.now();
const st = { v: "v7", at: new Date().toISOString(), tabs_opened: 0, tabs_closed: 0, raw_codes: 0, new_codes: 0, accepted_tr: 0, rejected_garbage: 0, hop_urls_queued: 0, queries_run: [], errors: [], skip: null, google_cooldown: false };

const BASE_QUERIES = [
  { tag: "v7-g-umre-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22umre%22+OR+%22bireysel+umre%22+OR+%22hac%22)+t%C3%BCrkiye&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-g-hatim-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22hatim%22+OR+%22mukabele%22+OR+%22kur%27an%22+OR+%22c%C3%BCz%22)&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-g-hadis-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22hadis%22+OR+%22tefsir%22+OR+%22f%C4%B1k%C4%B1h%22+OR+%22ilmihal%22+OR+%22siyer%22)&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-g-dhbt-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22dhbt%22+OR+%22mbsts%22+OR+%22ilahiyat%22+OR+%22diyanet%22+OR+%22imam+hatip%22)&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-g-dua-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22dua+grubu%22+OR+%22salavat%22+OR+%22zikir%22+OR+%22esma%22)&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-g-sohbet-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22islami+sohbet%22+OR+%22dini+sohbet%22+OR+%22risale%22+OR+%22tasavvuf%22)&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-g-hafiz-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22haf%C4%B1zl%C4%B1k%22+OR+%22tecvid%22+OR+%22whatshaf%C4%B1z%22+OR+%22kur%27an+kursu%22)&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-g-kudus-m", engine: "google", url: "https://www.google.com/search?q=%22chat.whatsapp.com%22+(%22kud%C3%BCs%22+OR+%22filistin%22+OR+%22gazze%22+OR+%22vak%C4%B1f%22+OR+%22dernek%22)&hl=tr&lr=lang_tr&cr=countryTR&tbs=qdr:m" },
  { tag: "v7-b-hatim-m", engine: "bing", url: "https://www.bing.com/search?q=%22chat.whatsapp.com%22+hatim+mukabele+kuran+hadis&setlang=tr&filters=ex1%3a%22ez3%22" },
  { tag: "v7-b-umre-m", engine: "bing", url: "https://www.bing.com/search?q=%22chat.whatsapp.com%22+umre+hac+mekke+medine+turkiye&setlang=tr&filters=ex1%3a%22ez3%22" },
  { tag: "v7-b-dhbt-m", engine: "bing", url: "https://www.bing.com/search?q=%22chat.whatsapp.com%22+dhbt+mbsts+ilahiyat+diyanet&setlang=tr&filters=ex1%3a%22ez3%22" },
  { tag: "v7-b-sohbet-m", engine: "bing", url: "https://www.bing.com/search?q=%22chat.whatsapp.com%22+islami+sohbet+dua+zikir+salavat&setlang=tr&filters=ex1%3a%22ez3%22" },
  { tag: "v7-y-umre-w", engine: "yandex", url: "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+umre+hac+grubu+t%C3%BCrkiye&lr=11508&within=77" },
  { tag: "v7-y-kuran-w", engine: "yandex", url: "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+kuran+hatim+hadis+sohbet+grubu&lr=11508&within=77" },
  { tag: "v7-y-dhbt-w", engine: "yandex", url: "https://yandex.com.tr/search/?text=%22chat.whatsapp.com%22+dhbt+ilahiyat+diyanet+grubu&lr=11508&within=77" },
  { tag: "v7-d-islami", engine: "ddg", url: "https://duckduckgo.com/?q=%22chat.whatsapp.com%22+islami+kuran+hadis+umre+grubu&kl=tr-tr" }
];

async function readJ(path, def) {
  try { const r = await tools.read({ path: path }); return JSON.parse((r && r.content) || ""); } catch (e) { return def; }
}
async function writeJ(path, obj) {
  try { await tools.write({ path: path, content: JSON.stringify(obj, null, 2) }); return true; } catch (e) { return false; }
}
function extractTabId(res) {
  if (!res) return null;
  if (typeof res === "number" || typeof res === "string") return res;
  return res.tab || res.id || (res.data && (res.data.tab || res.data.id)) || null;
}

const zRaw = await tools.hajjbot.hajjbot_cli({ args: ["zero-llm", "tr-research"] });
const zTxt = typeof zRaw === "string" ? zRaw : JSON.stringify(zRaw || {});
if (zTxt.includes("skip_stop_coordinator") || zTxt.includes("skip_paused")) {
  st.skip = "paused_or_stop";
  st.ms = Date.now() - T0;
  return { state: st };
}
const fRaw = await tools.hajjbot.hajjbot_cli({ args: ["funnel"] });
const fTxt = typeof fRaw === "string" ? fRaw : JSON.stringify(fRaw || {});
const em = fTxt.match(/"eligible_tr"\s*:\s*(\d+)/);
const elig = em ? Number(em[1]) : 0;
if (elig >= 200) {
  st.skip = "eligible_tr_full:" + elig;
  st.ms = Date.now() - T0;
  return { state: st };
}

const customQ = await readJ(CUSTOM_PATH, []);
const ALL_QUERIES = BASE_QUERIES.concat(Array.isArray(customQ) ? customQ.filter(function (x) { return x && x.tag && x.url; }) : []);
const cur = await readJ(CURSOR_PATH, { offset: 0, runs: 0, google_cooldown_until: 0 });
let googleCooled = Number(cur.google_cooldown_until || 0) > Date.now();
st.google_cooldown = googleCooled;

const BATCH = 6;
const selected = [];
let scanIdx = Number(cur.offset || 0) % ALL_QUERIES.length;
for (let tries = 0; tries < ALL_QUERIES.length && selected.length < BATCH; tries++) {
  const item = ALL_QUERIES[scanIdx];
  scanIdx = (scanIdx + 1) % ALL_QUERIES.length;
  if (/^https?:\/\/[^/]*(web|chat)\.whatsapp\.com/i.test(item.url)) continue;
  const isG = item.engine === "google" || /google\.com\/search/i.test(item.url);
  if (googleCooled && isG) continue;
  selected.push(item);
}

const harvestMap = {};
const harvested = [];
const hopUrls = [];
const seenHop = {};

for (const item of selected) {
  st.queries_run.push(item.tag);
  let tabId = null;
  try {
    const opened = await tools.browse.tabs({ action: "new", url: item.url, group: "omniscout-research" });
    tabId = extractTabId(opened);
    if (!tabId) { st.errors.push("open_fail:" + item.tag); continue; }
    st.tabs_opened++;
    try { await tools.browse.wait_for({ tab: tabId, text: "___wait_load___", timeout: 3000 }); } catch (e) {}
    const evRes = await tools.browse.eval({
      tab: tabId,
      expression: "(() => { const re=/chat\\.whatsapp\\.com\\/(?:invite\\/)?([A-Za-z0-9]{20,24})(?![A-Za-z0-9])/gi; const seen={}; const out=[]; const hops=[]; const seenH={}; function scan(s){ let m; re.lastIndex=0; while((m=re.exec(s||''))!==null){ if(!seen[m[1]]){seen[m[1]]=1;out.push(m[1]);} } } for(const a of document.querySelectorAll('a[href]')){ let h=a.getAttribute('href')||''; try{h=decodeURIComponent(h);}catch(e){} scan(h); const bm=h.match(/[?&]u=a1([A-Za-z0-9_-]+)/); if(bm){ try{ const b64=bm[1].replace(/-/g,'+').replace(/_/g,'/'); h=atob(b64); scan(h); }catch(e){} } if(/^https?:\\/\\//i.test(h) && !/google\\.|bing\\.|yandex\\.|duckduckgo\\.|whatsapp\\.com|gstatic|w3\\.org|schema\\.org/i.test(h) && !seenH[h] && hops.length<10){ seenH[h]=1; hops.push(h.slice(0,200)); } } scan(document.body?document.body.innerText:''); return JSON.stringify({codes:out,hops:hops,captcha:/unusual traffic|sorry\\/index|recaptcha|showcaptcha/i.test(location.href+' '+(document.body?document.body.innerText.slice(0,500):''))}); })()"
    });
    const rawVal = (evRes && evRes.value !== undefined) ? evRes.value : evRes;
    let parsed = {};
    try { parsed = JSON.parse(String(rawVal || "{}")); } catch (e) {}
    if (parsed.captcha) {
      st.errors.push("captcha:" + item.tag);
      if (/google\.com\/search/i.test(item.url)) {
        cur.google_cooldown_until = Date.now() + 1800000;
        googleCooled = true;
        st.google_cooldown = true;
      }
    }
    for (const c of (parsed.codes || [])) {
      if (!harvestMap[c]) { harvestMap[c] = item.tag; harvested.push(c); }
    }
    for (const u of (parsed.hops || [])) {
      if (!seenHop[u]) { seenHop[u] = 1; hopUrls.push(u); }
    }
  } catch (e) {
    st.errors.push(item.tag + ":" + String(e).slice(0, 80));
  } finally {
    if (tabId) {
      try { await tools.browse.tabs({ action: "close", tab: tabId }); st.tabs_closed++; } catch (e) {}
    }
  }
}

cur.offset = scanIdx;
cur.runs = Number(cur.runs || 0) + 1;
cur.last_at = st.at;
await writeJ(CURSOR_PATH, cur);

// Feed discovered SERP destination URLs to Rust BIO-HOPPER queue (Solves K-47, K-57 & K-68 Bio-Hub/WhatsApp-only filter!)
function isTrBioHopUrl(u) {
  const low = String(u || "").toLowerCase();
  if (/wikipedia\.org|tripadvisor|booking\.com|trendyol|hepsiburada|hacettepe\.edu\.tr|reddit\.com\/r\/android|microsoft\.com|apple\.com|support\.google|benimduamvar|namazzamani/i.test(low)) return false;
  return /linktr\.ee|beacons\.ai|bio\.link|lnk\.bio|carrd\.co|taplink|bento\.me|t\.me\/|whatsappgruplari\.|wpgruplari\.|gruplinkleri\.|grupbul\.|whatsappgrup\.|sefernur\.com|whatshafiz\.org|facebook\.com|whatsapp|grup|davet|hatim/i.test(low);
}
const cleanHopUrls = hopUrls.filter(isTrBioHopUrl);
if (cleanHopUrls.length > 0) {
  try {
    let existing = "";
    try { const r = await tools.read({ path: HOP_PATH }); existing = (r && r.content) || ""; } catch (e) {}
    const addLines = cleanHopUrls.slice(0, 30).map(function (u) {
      return JSON.stringify({ url: u, source: "omniscout-v8", queued_at: st.at });
    }).join("\n") + "\n";
    await tools.write({ path: HOP_PATH, content: existing + addLines });
    st.hop_urls_queued = Math.min(cleanHopUrls.length, 30);
  } catch (e) {}
}

st.raw_codes = harvested.length;
if (harvested.length > 0) {
  const chk = await tools.hajjbot.hajjbot_check_codes({ codes: harvested });
  const fresh = (chk && Array.isArray(chk.new_codes)) ? chk.new_codes : [];
  st.new_codes = fresh.length;
  if (fresh.length > 0) {
    const outPath = ROOT + "\\logs\\outbox\\omniscout_batch.txt";
    const lines = fresh.slice(0, 60).map(function (c) { return "https://chat.whatsapp.com/" + c; });
    await tools.write({ path: outPath, content: lines.join("\n") + "\n" });
    const srcTag = "omniscout-v7:" + (st.queries_run[0] || "batch").replace(/[^A-Za-z0-9_-]/g, "");
    const cmd = '& "' + HJ_EXE + '" --compact ingest-smart --file "' + outPath + '" --source "' + srcTag + '" --hint "OMNISCOUT-v7" --apply';
    const ig = await tools.shell({ command: cmd, timeout: 60000 });
    const igTxt = String((ig && ig.output) || "");
    let igObj = null;
    try { const i = igTxt.indexOf("{"); const j = igTxt.lastIndexOf("}"); if (i >= 0 && j > i) igObj = JSON.parse(igTxt.slice(i, j + 1)); } catch (e) {}
    if (igObj) {
      st.accepted_tr = Number(igObj.accepted_tr || 0);
      st.rejected_garbage = Number(igObj.routed_irrelevant || 0) + Number(igObj.routed_expired || 0) + Number(igObj.routed_already_member || 0);
    }
  }
}

if (st.accepted_tr > 0 || (cur.runs % 6 === 0 && (st.new_codes > 0 || st.hop_urls_queued > 0))) {
  try {
    let rqCount = 0;
    try {
      const rqRes = await tools.read({ path: ROOT + "\\data\\transient_retry_queue.json" });
      const rqArr = JSON.parse((rqRes && rqRes.content) || "[]");
      if (Array.isArray(rqArr)) rqCount = rqArr.length;
    } catch (e) {}
    const msg = st.accepted_tr > 0
      ? ("🔎 [OMNISCOUT v9.5 Tur #" + cur.runs + "] +" + st.accepted_tr + " SAF TR kabul · yeni_kod:+" + st.new_codes + " · hop:+" + st.hop_urls_queued + " · modal_kuyruk:" + rqCount)
      : ("🔎 [OMNISCOUT v9.5 Tur #" + cur.runs + "] 6 sorgu tarandi · yeni_kod:+" + st.new_codes + " · hop:+" + st.hop_urls_queued + " · WA-DOGRULA kuyruğu:" + rqCount + " · hazır_TR:" + elig);
    await tools.hajjbot.hajjbot_channels({ action: "send", channel: "research", kind: "research", text: msg });
  } catch (e) {}
}

st.ms = Date.now() - T0;
return { state: st };
