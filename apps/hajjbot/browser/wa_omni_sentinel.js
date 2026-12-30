(() => {
  const t0 = performance.now();
  const TARGETS = [
    { key: "adham", match: "ADHAM AI AGENT", prio: 0, domain: "adham_commercial" },
    { key: "command", match: "HajjBot · Komut", prio: 1, domain: "hajjbot_public" },
    { key: "staging", match: "LINK", prio: 2, domain: "hajjbot_public" },
    { key: "celebrations", match: "HajjBot · Katılımlar", prio: 1, domain: "hajjbot_public" },
    { key: "status", match: "HajjBot · Durum", prio: 1, domain: "hajjbot_public" },
    { key: "alerts", match: "HajjBot · Uyarı", prio: 1, domain: "hajjbot_public" },
    { key: "research", match: "HajjBot · Araştırma", prio: 1, domain: "hajjbot_public" },
    { key: "agents_chat", match: "Ajanlar Konuşuyor", prio: 1, domain: "hajjbot_public" }
  ];

  const qrCanvas = document.querySelector('canvas[aria-label*="Scan"], canvas[aria-label*="QR"], div[data-ref]');
  const bodyText = (document.body && document.body.innerText) ? document.body.innerText.slice(0, 1200) : "";
  const isQr = Boolean(qrCanvas) || /Link with phone number|Log in with phone number|Telefon numarası ile bağla|Scan this QR/i.test(bodyText);
  const useHereBtn = Array.from(document.querySelectorAll('button, [role="button"]')).find(b => /Use Here|Burada Kullan/i.test((b.innerText || "").trim()));
  const pane = document.querySelector('#pane-side');

  if (isQr && !pane) {
    return {
      ok: false,
      state: "qr_logged_out",
      qrDown: true,
      useHereDetected: Boolean(useHereBtn),
      elapsedMs: Math.round((performance.now() - t0) * 100) / 100
    };
  }
  if (!pane) {
    return {
      ok: false,
      state: useHereBtn ? "use_here_conflict" : "loading_or_detached",
      qrDown: false,
      useHereDetected: Boolean(useHereBtn),
      elapsedMs: Math.round((performance.now() - t0) * 100) / 100
    };
  }

  // Detect benign "What's new" / modal popup without mutating DOM unless explicitly asked
  const modal = document.querySelector('[role="dialog"]');
  const modalText = modal ? (modal.innerText || "").slice(0, 180) : "";
  const benignModal = Boolean(modal && /What.?s new|Yenilikler|Continue|Devam|Got it|Anladım/i.test(modalText));

  const mainHeader = document.querySelector('#main header span[title]');
  const activeChatTitle = mainHeader ? (mainHeader.getAttribute('title') || mainHeader.innerText || "").trim() : "";

  // Read all visible rows in ONE single pass (<12ms!)
  const rows = Array.from(pane.querySelectorAll('[role="listitem"], [role="row"]'));
  const parsedRows = [];
  for (const row of rows) {
    const titleEl = row.querySelector('span[title]');
    const title = titleEl ? (titleEl.getAttribute('title') || titleEl.innerText || "").trim() : "";
    if (!title) continue;
    let unread = 0;
    const badge = row.querySelector('span[aria-label*="unread"], span[aria-label*="okunmamış"], span[data-testid="icon-unread-count"]');
    if (badge) {
      const m = ((badge.innerText || "") + " " + (badge.getAttribute('aria-label') || "")).match(/\d+/);
      unread = m ? parseInt(m[0], 10) : 1;
    }
    const rowText = (row.innerText || "").replace(/\s+/g, " ").trim();
    const isTyping = /typing|yazıyor|يكتب/i.test(rowText);
    parsedRows.push({
      title,
      unread,
      isTyping,
      preview: rowText.slice(0, 180)
    });
  }

  const groups = {};
  for (const t of TARGETS) {
    const hit = parsedRows.find(r =>
      t.key === "staging"
        ? (r.title === "LINK" || r.title.startsWith("LINK |") || r.title.startsWith("LINK "))
        : r.title.toLowerCase().includes(t.match.toLowerCase())
    );
    const alreadyOpen = activeChatTitle
      ? (t.key === "staging"
          ? (activeChatTitle === "LINK" || activeChatTitle.startsWith("LINK"))
          : activeChatTitle.toLowerCase().includes(t.match.toLowerCase()))
      : false;
    groups[t.key] = {
      key: t.key,
      prio: t.prio,
      domain: t.domain,
      rowFound: Boolean(hit),
      alreadyOpen,
      title: hit ? hit.title : (alreadyOpen ? activeChatTitle : ""),
      unreadCount: hit ? hit.unread : 0,
      isTyping: hit ? hit.isTyping : false,
      preview: hit ? hit.preview : "",
      needsInspect: Boolean(hit && hit.unread > 0)
    };
  }

  // Also capture tail message ID if active chat is one of our tracked groups
  let tailDataId = "";
  let tailFromMe = false;
  if (activeChatTitle) {
    const msgs = document.querySelectorAll('#main [data-id]');
    if (msgs.length > 0) {
      const last = msgs[msgs.length - 1];
      tailDataId = last.getAttribute('data-id') || "";
      tailFromMe = tailDataId.startsWith("true_");
    }
  }

  return {
    ok: true,
    state: "logged_in",
    qrDown: false,
    useHereDetected: Boolean(useHereBtn),
    benignModal,
    activeChatTitle,
    tailDataId,
    tailFromMe,
    totalVisibleRows: parsedRows.length,
    groups,
    elapsedMs: Math.round((performance.now() - t0) * 100) / 100
  };
})()
