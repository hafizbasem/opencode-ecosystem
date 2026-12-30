/**
 * ADHAM AI AGENT v4.0 — Layer 1 & Layer 2 WhatsApp Web Perception Sentinel
 * Runs passively inside the EXISTING `wa-join` tab via `browse.exe eval`.
 * ZERO new tabs, ZERO reloads, ZERO clicks when idle (<8ms sidebar check!).
 * STRICTLY locked to EXACT group title: "ADHAM AI AGENT - وكيل الذكاء الاصطناعي".
 */
(() => {
  const TARGET_GROUP = "ADHAM AI AGENT - وكيل الذكاء الاصطناعي";

  function norm(s) {
    return (s || "").replace(/\s+/g, " ").trim();
  }

  function findGroupRow() {
    const spans = Array.from(document.querySelectorAll('#pane-side span[title]'));
    for (const sp of spans) {
      if (norm(sp.getAttribute("title")) === TARGET_GROUP) {
        return sp.closest('[role="listitem"], [role="row"]') || sp.parentElement;
      }
    }
    return null;
  }

  function headerTitle() {
    const h = document.querySelector('#main header span[title], #main header span[dir="auto"]');
    return h ? norm(h.getAttribute("title") || h.textContent) : "";
  }

  const paneReady = !!document.querySelector('#pane-side');
  if (!paneReady) {
    return { ok: false, state: "wa_not_ready", target: TARGET_GROUP };
  }

  const activeHeader = headerTitle();
  const alreadyOpen = activeHeader === TARGET_GROUP;
  const row = findGroupRow();
  let unreadCount = 0;
  let preview = "";
  let timeLabel = "";
  let isTyping = false;

  if (row) {
    const unreadEl = row.querySelector('[aria-label*="unread"], [aria-label*="okunmamış"], [aria-label*="غير مقروء"]');
    if (unreadEl) {
      const m = (unreadEl.getAttribute("aria-label") || unreadEl.textContent || "").match(/\d+/);
      unreadCount = m ? parseInt(m[0], 10) : 1;
    }
    const rowTxt = norm(row.innerText || "");
    preview = rowTxt.slice(0, 220);
    isTyping = /typing|yazıyor|يكتب/i.test(rowTxt);
    const timeEl = row.querySelector('div[role="gridcell"] > div > div:last-child, span[dir="auto"]');
    if (timeEl) timeLabel = norm(timeEl.textContent).slice(0, 32);
  }

  let tailDataId = "";
  let tailFromMe = false;
  let headerTyping = false;
  if (alreadyOpen) {
    const msgs = Array.from(document.querySelectorAll('#main div[data-id]'));
    if (msgs.length > 0) {
      const last = msgs[msgs.length - 1];
      tailDataId = last.getAttribute("data-id") || "";
      tailFromMe = tailDataId.startsWith("true_");
    }
    const hdr = document.querySelector('#main header');
    if (hdr) headerTyping = /typing|yazıyor|يكتب/i.test(hdr.innerText || "");
  }

  return {
    ok: true,
    state: "ready",
    target: TARGET_GROUP,
    rowFound: !!row,
    alreadyOpen,
    unreadCount,
    preview,
    timeLabel,
    isTyping: isTyping || headerTyping,
    tailDataId,
    tailFromMe,
    needsInspect: unreadCount > 0 || (alreadyOpen && !!tailDataId && !tailFromMe),
  };
})()
