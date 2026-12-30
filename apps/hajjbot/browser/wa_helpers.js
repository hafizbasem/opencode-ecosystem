// HajjBot v3.3 — Ortak WhatsApp Web Tarayici Yardimcilari (G5 / G6 / G9 + Kalici WA Sekme Kurali)
// Cozulen sorunlar:
//   - Eval kirilganligi: typeof tools.browse.eval kontrolu + snapshot-ref tabanli yedek okuma/tiklama
//   - Yazma hizi: uzun metinlerde 127ms/kar browse.type yerine tek seferlik insertText (1.1sn) + dogrulama
//   - Popup kapanmama: realClick (koordinat) -> Escape -> snapshot ref tiklama + kapanma dogrulamasi
//   - G5 Liste kaymasi: tiklamadan hemen once elementFromPoint + kesin span[title] + gonderim oncesi header kilidi
//   - G6 Kalici WA Sekme Kurali: yeni WA sekmesi ACMA, mevcut WA sekmesini YENILEME; eksik/sagliksizsa koordinatoru bilgilendir
//   - Benign WA Dialog: "What's new / yenilik" bilgilendirme penceresini guvenle ayirt et (join/logout/delete'e ASLA dokunma)
//   - G9 Ref gecersizlesmesi: yalniz kesin button rolleri (textbox/searchbox haric) + adim basi taze snapshot
//   - Virtual-list (#pane-side): 3 asamali bulucu (gorunur DOM -> scroll -> arama kutusu + temizle)

function normalizeText(s) {
  return String(s || "").replace(/\s+/g, " ").trim();
}

function normalizeSig(s) {
  return normalizeText(s)
    .replace(/[^0-9A-Za-zÇĞİÖŞÜçğıöşü ]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function isEvalUnavailableError(err) {
  const s = String(err || "");
  return /Unknown identifier.*eval|eval is not a function|not supported|TypeError.*eval|ReferenceError.*eval/i.test(s);
}

// Turkce/Unicode noktalama-bagimsiz katlama ("HajjBot · Katılımlar" == "HajjBot Katilimlar"; substring tuzagi YOK!).
function foldTurkish(s) {
  return String(s || "")
    .replace(/\u0130/g, "i")
    .replace(/I/g, "i")
    .replace(/\u0131/g, "i")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[\u00b7\u2022\-|:]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

// Kesin / sinir-duyarli sohbet basligi eslesmesi ("LINK" -> "LinkedIn" tuzagini onler; "·" ve Turkce harf varyantlarini kapsar).
function matchChatTitle(title, prefixes) {
  const t = normalizeText(title).toLowerCase();
  const tf = foldTurkish(title);
  if ((!t && !tf) || !Array.isArray(prefixes)) return false;
  for (const rawP of prefixes) {
    const w = normalizeText(rawP).toLowerCase();
    const wf = foldTurkish(rawP);
    if (!w && !wf) continue;
    if (w && (t === w || t.indexOf(w + " ") === 0 || t.indexOf(w + "|") === 0 || t.indexOf(w + "·") === 0 || t.indexOf(w + "-") === 0 || t.indexOf(w + ":") === 0 || t.indexOf(w + "\n") === 0 || (w.length >= 8 && t.indexOf(w) === 0))) {
      return true;
    }
    if (wf && (tf === wf || tf.indexOf(wf + " ") === 0 || (wf.length >= 8 && tf.indexOf(wf) === 0))) {
      return true;
    }
  }
  return false;
}

// G6 + Kalici Kullanici Kurali: bos/yeni sekme veya eksik #pane-side durumunu siniflandirir.
// Hicbir ajan yeni WA sekmesi ACMAZ ve WA sekmesini YENILEMEZ -> yalniz koordinatoru bilgilendirir.
function classifyWaTabHealth(url, state) {
  const u = String(url || (state && state.u) || "").toLowerCase();
  const s = state || {};
  if (!u || u === "about:blank" || u.indexOf("chrome://newtab") === 0 || u.indexOf("edge://newtab") === 0 || u.indexOf("web.whatsapp.com") < 0) {
    return { healthy: false, action: "notify_coordinator_no_open", reason: "blank_or_newtab" };
  }
  if (s.other) {
    return { healthy: false, action: "use_here_or_wait", reason: "wa_other_window" };
  }
  if (s.login) {
    return { healthy: false, action: "login_required", reason: "qr_login" };
  }
  if (s.load) {
    return { healthy: false, action: "wait_load", reason: "wa_loading" };
  }
  if (!s.pane) {
    return { healthy: false, action: "notify_coordinator_no_reload", reason: "pane_side_missing" };
  }
  return { healthy: true, action: "proceed", reason: "ok" };
}

// Zararsiz WhatsApp "What's new / yenilik" bilgilendirme penceresini kritik (join/logout/delete/QR) pencerelerden ayirir.
const CRITICAL_DIALOG_RE = /join group|join chat|view group|request to join|join community|view community|checking invite link|log out|çıkış yap|delete|sil|remove|kaldır|scan this qr|link with phone|use here|burada kullan|open in another window|too many|rate limit|banned|invite link|davet bağlantısı|security code/i;
const SAFE_DISMISS_LABELS = [
  "continue", "ok", "got it", "close", "not now", "dismiss", "skip",
  "tamam", "devam", "devam et", "anladım", "kapat", "şimdi değil", "atla"
];

function isBenignWaDialog(popText, popButtons) {
  const txt = normalizeText(popText || "");
  const btns = Array.isArray(popButtons)
    ? popButtons.map(function (b) { return normalizeText(b); }).filter(Boolean)
    : [];
  const combined = txt + " " + btns.join(" ");
  if (CRITICAL_DIALOG_RE.test(combined)) return false;
  return btns.some(function (b) {
    return SAFE_DISMISS_LABELS.indexOf(b.toLowerCase()) >= 0;
  });
}

// G5: #pane-side icindeki gorunur satirlardan kesin/sinir-duyarli hedefi bulan ve
// elementFromPoint ile tiklanacak noktanin ayni satira dustugunu dogrulayan DOM ifadesi.
function buildVisibleChatFindExpr(prefixes) {
  const wants = (prefixes || []).map(function (p) { return normalizeText(p).toLowerCase(); }).filter(Boolean);
  return "(() => {" +
    "const clean=function(s){return (s||'').replace(/\\s+/g,' ').trim().toLowerCase();};" +
    "const wants=" + JSON.stringify(wants) + ";" +
    "const match=function(t){if(!t)return false;return wants.some(function(w){return t===w||t.indexOf(w+' ')===0||t.indexOf(w+'|')===0||t.indexOf(w+'·')===0||t.indexOf(w+'-')===0||t.indexOf(w+':')===0||(w.length>=8&&t.indexOf(w)===0);});};" +
    "const cells=[...document.querySelectorAll('#pane-side [data-testid=\"cell-frame-container\"], #pane-side [role=listitem], #pane-side [role=row]')];" +
    "for(const e of cells){" +
    "  const te=e.querySelector('[data-testid=\"cell-frame-title\"]') || [...e.querySelectorAll('span[title]')].find(function(s){return s.getAttribute('title');}) || null;" +
    "  const raw=(te&&(te.getAttribute('title')||te.innerText))||'';" +
    "  const t=clean(raw);" +
    "  if(match(t)){" +
    "    e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect();" +
    "    if(b.width>10 && b.height>10){" +
    "      const cx=Math.round(b.left+b.width/2), cy=Math.round(b.top+b.height/2);" +
    "      const topEl=document.elementFromPoint(cx, cy);" +
    "      const verified=!!(topEl && (e.contains(topEl) || topEl.contains(e)));" +
    "      return JSON.stringify({found:true,title:raw,x:cx,y:cy,point_verified:verified});" +
    "    }" +
    "  }" +
    "}" +
    "return JSON.stringify({found:false,visible:cells.length});" +
    "})()";
}

// G9: Accessibility snapshot metninden yalniz kesin BUTTON ref'lerini cikar (textbox/searchbox haric!).
function parseSnapshotState(rawSnap) {
  const text = typeof rawSnap === "string"
    ? rawSnap
    : JSON.stringify(rawSnap || "");
  const lines = text.split(/\r?\n/);
  const buttons = [];
  const nonButtonRoleRe = /\b(textbox|searchbox|combobox|input|menuitemcheckbox)\b/i;
  const btnRe = /\bbutton\s+"([^"]+)"[^\[]*\[ref=([^\]]+)\]/i;
  const altBtnRe = /\[ref=([^\]]+)\][^\n]*\bbutton\s+"([^"]+)"/i;
  for (const ln of lines) {
    if (nonButtonRoleRe.test(ln) && !/\bbutton\s+"/i.test(ln)) continue;
    let m = ln.match(btnRe);
    if (m) {
      buttons.push({ label: normalizeText(m[1]), ref: m[2].trim(), role: "button" });
      continue;
    }
    m = ln.match(altBtnRe);
    if (m) {
      buttons.push({ label: normalizeText(m[2]), ref: m[1].trim(), role: "button" });
    }
  }
  const hasDialog = /\bdialog\b/i.test(text) || /Join group|Join chat|View group|Request to join|Join community|View community|Request sent|invite link was reset/i.test(text);
  const pane = /Chat list|Search or start a new chat|Type a message/i.test(text);
  const load = /Your messages are downloading|Loading your chats|End-to-end encrypted/i.test(text) && !pane;
  const login = !pane && !load && /Scan this QR|Log in with phone number|Link with phone number/i.test(text);
  const checking = /Checking invite link/i.test(text);
  const ce = /textbox\s+"Type a message"|contenteditable|Message input/i.test(text) ? 1 : 0;
  const ro = /Only admins can send messages/i.test(text);
  return {
    source: "snapshot",
    snapshotAt: Date.now(),
    u: "https://web.whatsapp.com/",
    pane: pane,
    load: load,
    login: login,
    checking: checking,
    ce: ce,
    footer: ro ? "Only admins can send messages" : "",
    pop: hasDialog
      ? {
          text: normalizeText(text).slice(0, 900),
          name: "",
          buttons: buttons.map(function (b) { return b.label; }),
          buttonRefs: buttons,
        }
      : null,
    allButtonRefs: buttons,
    body: normalizeText(text).slice(0, 500),
  };
}

// G9: Kesin etiket eslesmesi (asla substring yok, yalniz button rolu).
function findExactButtonRef(snapState, labels) {
  const refs = ((snapState && snapState.pop && snapState.pop.buttonRefs) || [])
    .concat((snapState && snapState.allButtonRefs) || []);
  const lowerLabels = labels.map(function (l) { return normalizeText(l).toLowerCase(); });
  for (const l of lowerLabels) {
    const hit = refs.find(function (b) { return (!b.role || b.role === "button") && b.label.toLowerCase() === l; });
    if (hit) return hit;
  }
  return null;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    normalizeText,
    normalizeSig,
    foldTurkish,
    isEvalUnavailableError,
    matchChatTitle,
    classifyWaTabHealth,
    isBenignWaDialog,
    buildVisibleChatFindExpr,
    parseSnapshotState,
    findExactButtonRef,
  };
}
