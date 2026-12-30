// HajjBot Round-20 (v2.31.0) — Ileri Seviye 4x WhatsApp / Gruplar / Link-Tiklama / Arama DOM Motoru (wa_fast_ops.js v2)
// - D3 (WhatsApp Use): InputEvent('beforeinput') -> DOM -> InputEvent('input') -> ClipboardEvent('paste'),
//   TR/EN/AR cok-dilli yapisal seciciler, tek-gecisli classifyWaPageState(), dismissBenignModal(), verifyMessageSentInMain()
// - D4 (Groups Use): scanVirtualizedChatList() kademeli sanal-liste tarayicisi
// - D5 (Link Clicks): clickInviteInStaging() + TR/EN/AR 6-durumlu classifyInviteModal() (FALLBACK_DIRECT=false!)
// - D6 (WhatsApp Search): fastGlobalSearch(), extractInvitesAndContext(), scanChatSharedLinks()
// - KALICI KURAL: 0 yeni WA sekmesi, 0 wa-join yenileme!

(function initHajjBotWaFastOps(globalObj) {
  const WA_FAST_VERSION = "2.31.0";
  const INVITE_RE = /chat\.whatsapp\.com(?:%2F|\\\/|\/)([A-Za-z0-9]{15,24})/gi;

  // D3-G2: TR / EN / AR cok-dilli yapisal secici haritasi
  const WA_SELECTORS = {
    paneSide: "#pane-side",
    main: "#main",
    mainHeaderTitle: "#main header span[title]",
    searchBox: 'div[contenteditable="true"][data-tab="3"], [role="textbox"][data-tab="3"]',
    composer: '#main footer div[contenteditable="true"], #main footer [role="textbox"]',
    sendButton: '#main footer button[aria-label*="Send"], #main footer button[aria-label*="Gönder"], #main footer button[aria-label*="إرسال"], #main footer span[data-icon="send"], #main footer span[data-icon="wds-ic-send-filled"]',
    dialog: '[role="dialog"], [data-animate-modal-popup="true"]',
    chatRows: '#pane-side [role="listitem"], #pane-side [role="row"]',
    qrCanvas: 'canvas[aria-label*="QR"], [data-ref], [data-testid="qrcode"]',
  };

  function waitForDom(rootSelector, predicateFn, timeoutMs = 4500) {
    return new Promise((resolve) => {
      const t0 = performance.now();
      const first = (() => { try { return predicateFn(); } catch (_) { return null; } })();
      if (first) return resolve({ ok: true, value: first, ms: Math.round(performance.now() - t0), via: "immediate" });
      const root = (typeof rootSelector === "string" ? document.querySelector(rootSelector) : rootSelector) || document.body;
      let done = false;
      let timer = null;
      const finish = (val, via) => {
        if (done) return;
        done = true;
        try { obs.disconnect(); } catch (_) {}
        if (timer && typeof clearTimeout === "function") clearTimeout(timer);
        resolve({ ok: !!val, value: val || null, ms: Math.round(performance.now() - t0), via });
      };
      const obs = new MutationObserver(() => {
        try {
          const hit = predicateFn();
          if (hit) finish(hit, "mutation_observer");
        } catch (_) {}
      });
      obs.observe(root, { childList: true, subtree: true, attributes: false });
      if (typeof setTimeout === "function") {
        timer = setTimeout(() => {
          try { finish(predicateFn(), "timeout"); } catch (_) { finish(null, "timeout"); }
        }, timeoutMs);
      } else {
        finish(predicateFn(), "no_timer_fallback");
      }
    });
  }

  function simulateFullClick(el) {
    if (!el) return false;
    const r = typeof el.getBoundingClientRect === "function" ? el.getBoundingClientRect() : { left: 0, top: 0, width: 10, height: 10 };
    const cx = Math.round(r.left + r.width / 2);
    const cy = Math.round(r.top + r.height / 2);
    for (const evType of ["mouseover", "mousedown", "mouseup", "click"]) {
      const EvCtor = typeof MouseEvent === "function" ? MouseEvent : Event;
      el.dispatchEvent(new EvCtor(evType, { view: typeof window !== "undefined" ? window : undefined, bubbles: true, cancelable: true, clientX: cx, clientY: cy }));
    }
    return true;
  }

  // D3-G1: Modern React/Redux beforeinput -> DOM -> input (+ ClipboardEvent paste destegi)
  function setReactInput(el, text, usePasteEvent = false) {
    if (!el) return false;
    if (typeof el.focus === "function") el.focus();
    const str = String(text || "");

    if (usePasteEvent && typeof ClipboardEvent === "function" && typeof DataTransfer === "function") {
      try {
        const dt = new DataTransfer();
        dt.setData("text/plain", str);
        const pasteEv = new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt });
        el.dispatchEvent(pasteEv);
        if ((el.textContent || "").includes(str.slice(0, 12))) return true;
      } catch (_) {}
    }

    try {
      if (typeof document.execCommand === "function") {
        document.execCommand("selectAll", false, null);
        document.execCommand("delete", false, null);
        if (document.execCommand("insertText", false, str)) {
          el.dispatchEvent(new Event("input", { bubbles: true }));
          return true;
        }
      }
    } catch (_) {}

    try {
      const InputEv = typeof InputEvent === "function" ? InputEvent : Event;
      el.dispatchEvent(new InputEv("beforeinput", { bubbles: true, cancelable: true, inputType: "insertText", data: str }));
      if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") {
        const desc = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value");
        if (desc && desc.set) desc.set.call(el, str);
        else el.value = str;
      } else {
        const p = typeof el.querySelector === "function" ? (el.querySelector("p.selectable-text") || el) : el;
        p.textContent = str;
      }
      el.dispatchEvent(new InputEv("input", { bubbles: true, inputType: "insertText", data: str }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    } catch (_) {
      return false;
    }
  }

  // D3-G3: Tek-gecisli WhatsApp Web sayfa saglik siniflandiricisi (0 yenileme!)
  function classifyWaPageState(docObj) {
    const doc = docObj || document;
    const bodyText = ((doc.body && doc.body.innerText) || "").toLowerCase();
    const hasPane = !!(doc.querySelector && doc.querySelector(WA_SELECTORS.paneSide));
    const hasQr = !!(doc.querySelector && doc.querySelector(WA_SELECTORS.qrCanvas)) ||
      /link with phone number|telefon numarasiyla bagla|log in to whatsapp|scan the qr/i.test(bodyText);
    if (hasQr && !hasPane) return { state: "qr_wall", ready: false, safe_to_act: false };
    if (/use here|burada kullan|استخدم هنا|whatsapp is open in another window/i.test(bodyText)) {
      return { state: "use_here_conflict", ready: false, safe_to_act: false };
    }
    if (/computer not connected|bilgisayar bagli degil|phone not connected/i.test(bodyText)) {
      return { state: "disconnected_banner", ready: hasPane, safe_to_act: false };
    }
    const dlg = doc.querySelector && doc.querySelector(WA_SELECTORS.dialog);
    if (dlg) {
      const dt = (dlg.innerText || "").toLowerCase();
      if (/what'?s new|yenilikler|continue|devam et|tamam|got it|ok\b/i.test(dt) && !/log out|çıkış|delete|sil/i.test(dt)) {
        return { state: "benign_whats_new_modal", ready: hasPane, safe_to_act: true, modal_text: dt.slice(0, 120) };
      }
    }
    if (hasPane) return { state: "ready_pane", ready: true, safe_to_act: true };
    return { state: "loading_sync", ready: false, safe_to_act: false };
  }

  // D3-E1: Zararsiz WhatsApp modalini DOM kapanis kanitiyla kapatir (kritik QR/cikis modallarina ASLA dokunmaz!)
  async function dismissBenignModal(timeoutMs = 1500) {
    const st = classifyWaPageState();
    if (st.state !== "benign_whats_new_modal") return { dismissed: false, state: st.state };
    const dlg = document.querySelector(WA_SELECTORS.dialog);
    if (!dlg) return { dismissed: false, state: "no_dialog" };
    const btns = Array.from(dlg.querySelectorAll("button"));
    const safeBtn = btns.find((b) => /^(continue|devam|tamam|ok|got it|anladım|close|kapat)$/i.test((b.innerText || b.getAttribute("aria-label") || "").trim()));
    if (!safeBtn) return { dismissed: false, state: "no_safe_button" };
    simulateFullClick(safeBtn);
    const closed = await waitForDom(document.body, () => !document.querySelector(WA_SELECTORS.dialog), timeoutMs);
    return { dismissed: !!closed.ok, ms: closed.ms };
  }

  // D3-E2: Gonderilen mesajin #main son balonunda DOM teslimini dogrular
  async function verifyMessageSentInMain(expectedSubstr, timeoutMs = 2000) {
    const needle = String(expectedSubstr || "").trim().slice(0, 48);
    if (!needle) return { ok: false, reason: "empty_needle" };
    const res = await waitForDom(WA_SELECTORS.main, () => {
      const main = document.querySelector(WA_SELECTORS.main);
      if (!main) return null;
      const tx = main.innerText || "";
      return tx.includes(needle) ? needle : null;
    }, timeoutMs);
    return { ok: !!res.ok, ms: res.ms, via: res.via };
  }

  function findExactChatSpan(exactTitle) {
    const wanted = String(exactTitle || "").trim();
    if (!wanted) return null;
    for (const sp of document.querySelectorAll('#pane-side span[title]')) {
      if ((sp.getAttribute("title") || "").trim() === wanted) return sp;
    }
    return null;
  }

  async function fastOpenChat(exactTitle, maxScrolls = 8) {
    const t0 = performance.now();
    const wanted = String(exactTitle || "").trim();
    let sp = findExactChatSpan(wanted);
    if (!sp) {
      const searchBox = document.querySelector(WA_SELECTORS.searchBox);
      if (searchBox) {
        setReactInput(searchBox, wanted);
        const w = await waitForDom(WA_SELECTORS.paneSide, () => findExactChatSpan(wanted), 2500);
        sp = w.value;
      }
    }
    if (!sp) {
      const pane = document.querySelector(WA_SELECTORS.paneSide);
      if (pane) {
        for (let i = 0; i < maxScrolls && !sp; i++) {
          pane.scrollTop += 340;
          const w = await waitForDom(WA_SELECTORS.paneSide, () => findExactChatSpan(wanted), 220);
          sp = w.value;
        }
      }
    }
    if (!sp) return { ok: false, reason: "chat_not_found", title: wanted, ms: Math.round(performance.now() - t0) };
    const row = sp.closest('[role="listitem"], [role="row"]') || sp;
    simulateFullClick(row);
    const hdr = await waitForDom(WA_SELECTORS.main, () => {
      const h = document.querySelector(WA_SELECTORS.mainHeaderTitle);
      if (!h) return null;
      const cur = (h.getAttribute("title") || h.textContent || "").trim();
      return cur === wanted ? cur : null;
    }, 2500);
    return { ok: !!hdr.ok, header: hdr.value, via: hdr.via, ms: Math.round(performance.now() - t0) };
  }

  // D4-G1: Sanal-liste kademeli grup tarayicisi (#pane-side scroll + MutationObserver + tekillestirme)
  async function scanVirtualizedChatList(maxSteps = 12, stepPx = 420) {
    const pane = document.querySelector(WA_SELECTORS.paneSide);
    if (!pane) return { ok: false, chats: [], reason: "pane_missing" };
    const seen = new Map();
    const collect = () => {
      for (const row of pane.querySelectorAll('[role="listitem"], [role="row"]')) {
        const sp = row.querySelector("span[title]");
        if (!sp) continue;
        const title = (sp.getAttribute("title") || "").trim();
        if (!title || seen.has(title)) continue;
        const badge = row.querySelector('span[aria-label*="unread"], span[aria-label*="okunmamış"]');
        const unread = badge ? parseInt((badge.textContent || "0").replace(/\D/g, ""), 10) || 0 : 0;
        seen.set(title, { title, unread });
      }
    };
    collect();
    for (let i = 0; i < maxSteps; i++) {
      const prevTop = pane.scrollTop;
      pane.scrollTop = prevTop + stepPx;
      await waitForDom(pane, () => pane.scrollTop !== prevTop, 160);
      collect();
      if (pane.scrollTop === prevTop) break;
    }
    return { ok: true, count: seen.size, chats: Array.from(seen.values()) };
  }

  // D5-E2: TR/EN/AR 6-durumlu davet modali siniflandiricisi
  function classifyInviteModal(textInput) {
    const raw = typeof textInput === "string" ? textInput : ((textInput && textInput.innerText) || "");
    const low = raw.toLowerCase();
    if (/already in this group|zaten bu grubun|أنت عضو بالفعل|view group|grubu görüntüle/i.test(low)) {
      return { kind: "already_member", can_join: false };
    }
    if (/invite link was reset|davet bağlantısı sıfırlandı|couldn'?t join|link is invalid|bağlantı geçersiz|تمت إعادة تعيين/i.test(low)) {
      return { kind: "expired_reset", can_join: false };
    }
    if (/group is full|grup dolu|المجموعة ممتلئة/i.test(low)) {
      return { kind: "full_group", can_join: false };
    }
    if (/join community|topluluğa katıl|community|topluluk|انضم إلى المجتمع/i.test(low) && !/join group|gruba katıl/i.test(low)) {
      return { kind: "community_skip", can_join: false };
    }
    if (/request to join|katılma isteği|katılmak için istek|طلب الانضمام/i.test(low)) {
      return { kind: "request_to_join", can_join: true };
    }
    if (/join group|join chat|gruba katıl|sohbete katıl|انضم إلى المجموعة/i.test(low)) {
      return { kind: "join_chat", can_join: true };
    }
    return { kind: "unknown", can_join: false };
  }

  // D5-G2: LINK staging sohbetinden davet linkini yakalayip tam fare olayiyla tiklar (FALLBACK_DIRECT=false!)
  async function clickInviteInStaging(code, timeoutMs = 3000) {
    const c = String(code || "").trim();
    if (!c) return { ok: false, reason: "empty_code" };
    const linkRes = await waitForDom(WA_SELECTORS.main, () => {
      const links = Array.from(document.querySelectorAll('#main a[href*="chat.whatsapp.com"]'));
      for (let i = links.length - 1; i >= 0; i--) {
        if ((links[i].href || "").includes(c)) return links[i];
      }
      return null;
    }, timeoutMs);
    if (!linkRes.ok || !linkRes.value) return { ok: false, reason: "staging_link_not_found", code: c };
    simulateFullClick(linkRes.value);
    const dlg = await waitForDom(document.body, () => document.querySelector(WA_SELECTORS.dialog), timeoutMs);
    if (!dlg.ok || !dlg.value) return { ok: false, reason: "invite_modal_timeout", code: c };
    return { ok: true, code: c, modal: classifyInviteModal(dlg.value), ms: dlg.ms };
  }

  // D6-G1: Hizli WA genel arama akisi
  async function fastGlobalSearch(query, timeoutMs = 2000) {
    const t0 = performance.now();
    const box = document.querySelector(WA_SELECTORS.searchBox);
    if (!box) return { ok: false, reason: "search_box_missing", results: [] };
    setReactInput(box, query);
    await waitForDom(WA_SELECTORS.paneSide, () => document.querySelectorAll('#pane-side span[title]').length > 0, timeoutMs);
    const titles = [];
    for (const sp of document.querySelectorAll('#pane-side span[title]')) {
      const t = (sp.getAttribute("title") || "").trim();
      if (t && !titles.includes(t)) titles.push(t);
    }
    return { ok: true, query, count: titles.length, results: titles.slice(0, 30), ms: Math.round(performance.now() - t0) };
  }

  // D6-G2: Cok-bicimli davet linki + cevreleyen grup baglami cikarici
  function extractInvitesAndContext(textOrNode) {
    let text = "";
    if (typeof textOrNode === "string") text = textOrNode;
    else {
      const root = textOrNode || document.querySelector(WA_SELECTORS.main) || document.body;
      text = ((root && root.innerText) || "") + "\n" +
        Array.from((root && root.querySelectorAll ? root.querySelectorAll("a[href]") : [])).map((a) => a.href).join("\n");
    }
    const byCode = new Map();
    const lines = text.split(/\r?\n/);
    for (const line of lines) {
      INVITE_RE.lastIndex = 0;
      let m;
      while ((m = INVITE_RE.exec(line)) !== null) {
        const code = m[1];
        if (!byCode.has(code)) {
          byCode.set(code, { code, url: `https://chat.whatsapp.com/${code}`, context: line.trim().slice(0, 140) });
        }
      }
    }
    return Array.from(byCode.values());
  }

  // D6-E1: Paylasilan linkler tarayicisi + bilinen kod on-elemesi
  function scanChatSharedLinks(knownCodes = [], rootNode = null) {
    const known = new Set(Array.isArray(knownCodes) ? knownCodes : []);
    const all = extractInvitesAndContext(rootNode);
    const fresh = all.filter((x) => !known.has(x.code));
    return { ok: true, total: all.length, fresh_count: fresh.length, known_count: all.length - fresh.length, fresh };
  }

  function extractInvitesFromMain() {
    return extractInvitesAndContext().map((x) => x.code);
  }

  const api = {
    version: WA_FAST_VERSION,
    WA_SELECTORS,
    waitForDom,
    simulateFullClick,
    setReactInput,
    classifyWaPageState,
    dismissBenignModal,
    verifyMessageSentInMain,
    findExactChatSpan,
    fastOpenChat,
    scanVirtualizedChatList,
    classifyInviteModal,
    clickInviteInStaging,
    fastGlobalSearch,
    extractInvitesAndContext,
    scanChatSharedLinks,
    extractInvitesFromMain,
  };

  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else globalObj.HajjBotWaFastOps = api;
})(typeof window !== "undefined" ? window : globalThis);
