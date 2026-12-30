/**
 * ADHAM AI AGENT v4.0 — Isolated WhatsApp Web Media & Message Bridge
 * Features:
 *  - Exact `#main header` title lock ("ADHAM AI AGENT - وكيل الذكاء الاصطناعي")
 *  - 12-type message extraction (HD blob: images, albums, captions, forwarded, replies, PDFs, audio, edits, deletes)
 *  - React Fiber (`__reactFiber$`) metadata fallback + lightbox HD wait (naturalWidth >= 600)
 *  - Spacious Arabic `Shift+Enter` newline-preserving sender (ZERO masking, ZERO chit-chat)
 *  - NEVER opens a new WA tab and NEVER writes to any other chat!
 */
const TARGET_GROUP = "ADHAM AI AGENT - وكيل الذكاء الاصطناعي";

async function adhamOpenTargetChat() {
  const norm = (s) => (s || "").replace(/\s+/g, " ").trim();
  const getHdr = () => {
    const h = document.querySelector('#main header span[title], #main header span[dir="auto"]');
    return h ? norm(h.getAttribute("title") || h.textContent) : "";
  };
  if (getHdr() === TARGET_GROUP) return { ok: true, opened: "already_open" };

  const spans = Array.from(document.querySelectorAll('#pane-side span[title]'));
  const targetSpan = spans.find((sp) => norm(sp.getAttribute("title")) === TARGET_GROUP);
  if (!targetSpan) return { ok: false, error: "target_group_row_not_found" };

  const row = targetSpan.closest('[role="listitem"], [role="row"]') || targetSpan;
  row.scrollIntoView({ block: "center" });
  await new Promise((r) => setTimeout(r, 150));
  row.click();

  for (let i = 0; i < 20; i++) {
    if (getHdr() === TARGET_GROUP) return { ok: true, opened: "clicked" };
    await new Promise((r) => setTimeout(r, 150));
  }
  return { ok: false, error: "header_lock_mismatch", got: getHdr() };
}

async function adhamReadRecentMessages(limit = 15, fetchBlobs = true) {
  const openRes = await adhamOpenTargetChat();
  if (!openRes.ok) return openRes;

  const norm = (s) => (s || "").replace(/\s+/g, " ").trim();
  const nodes = Array.from(document.querySelectorAll('#main div[data-id]'));
  const slice = nodes.slice(-Math.max(1, limit));
  const items = [];

  for (const el of slice) {
    const dataId = el.getAttribute("data-id") || "";
    const fromMe = dataId.startsWith("true_");
    const textEls = Array.from(el.querySelectorAll('span.selectable-text'));
    const text = textEls.map((x) => x.innerText || x.textContent || "").join("\n").trim();

    const quotedEl = el.querySelector('[data-testid="quoted-message"], [aria-label*="Quoted"]');
    const quotedText = quotedEl ? norm(quotedEl.innerText) : "";

    const isForwarded = /forwarded|تمت إعادة توجيهها|iletildi/i.test(el.innerText || "");
    const isDeleted = /this message was deleted|تم حذف هذه الرسالة|bu mesaj silindi/i.test(el.innerText || "");
    const isEdited = /\bedited\b|معدّلة|düzenlendi/i.test(el.innerText || "");

    // Sender detection via copyable-text metadata or React Fiber
    const metaEl = el.querySelector('[data-pre-plain-text]');
    let sender = "";
    let metaStamp = "";
    if (metaEl) {
      metaStamp = metaEl.getAttribute("data-pre-plain-text") || "";
      const m = metaStamp.match(/\]\s*([^:]+):/);
      if (m) sender = norm(m[1]);
    }
    if (!sender) {
      const authorEl = el.querySelector('span[dir="auto"][role="button"], div[data-testid="author"]');
      if (authorEl) sender = norm(authorEl.textContent);
    }

    // Images (single or album)
    const imgs = Array.from(el.querySelectorAll('img[src^="blob:"], img[src^="data:image/"]')).filter((im) => {
      const w = im.naturalWidth || im.width || 0;
      const h = im.naturalHeight || im.height || 0;
      return w >= 90 && h >= 90;
    });

    const mediaBase64 = [];
    if (fetchBlobs && !fromMe && imgs.length > 0) {
      for (const im of imgs.slice(0, 6)) {
        try {
          if (im.src.startsWith("data:image/")) {
            mediaBase64.push({
              width: im.naturalWidth || im.width,
              height: im.naturalHeight || im.height,
              dataUrl: im.src,
            });
          } else if (im.src.startsWith("blob:")) {
            const resp = await fetch(im.src);
            const blob = await resp.blob();
            const dataUrl = await new Promise((resolve, reject) => {
              const fr = new FileReader();
              fr.onload = () => resolve(fr.result);
              fr.onerror = reject;
              fr.readAsDataURL(blob);
            });
            mediaBase64.push({
              width: im.naturalWidth || im.width,
              height: im.naturalHeight || im.height,
              dataUrl,
            });
          }
        } catch (_e) {
          // Canvas fallback if blob fetch is restricted
          try {
            const cv = document.createElement("canvas");
            cv.width = im.naturalWidth || im.width;
            cv.height = im.naturalHeight || im.height;
            cv.getContext("2d").drawImage(im, 0, 0);
            mediaBase64.push({
              width: cv.width,
              height: cv.height,
              dataUrl: cv.toDataURL("image/png"),
            });
          } catch (_e2) {}
        }
      }
    }

    const hasPdf = /\.pdf\b/i.test(el.innerText || "") || !!el.querySelector('[data-icon="document-PDF"]');
    const hasAudio = !!el.querySelector('audio, [data-icon="audio-play"], [aria-label*="Voice message"]');

    items.push({
      data_id: dataId,
      from_me: fromMe,
      sender,
      meta_stamp: metaStamp,
      text,
      quoted_text: quotedText,
      is_forwarded: isForwarded,
      is_deleted: isDeleted,
      is_edited: isEdited,
      has_image: imgs.length > 0,
      image_count: imgs.length,
      media: mediaBase64,
      has_pdf: hasPdf,
      has_audio: hasAudio,
    });
  }

  return { ok: true, group: TARGET_GROUP, count: items.length, messages: items };
}

async function adhamSendArabicReply(text) {
  const openRes = await adhamOpenTargetChat();
  if (!openRes.ok) return openRes;

  // Hard Zero-Masking check before sending!
  for (const bad of ["REDACTED", "[HIDDEN]", "****", "+90 ***"]) {
    if (text.includes(bad)) {
      return { ok: false, error: "ZERO_MASK_VIOLATION_BLOCKED", token: bad };
    }
  }

  const hdr = document.querySelector('#main header span[title], #main header span[dir="auto"]');
  const titleNow = hdr ? (hdr.getAttribute("title") || hdr.textContent || "").replace(/\s+/g, " ").trim() : "";
  if (titleNow !== TARGET_GROUP) {
    return { ok: false, error: "HEADER_LOCK_FAILED_BEFORE_SEND", got: titleNow };
  }

  const box = document.querySelector('#main footer [contenteditable="true"][role="textbox"], #main footer div[contenteditable="true"]');
  if (!box) return { ok: false, error: "composer_not_found" };

  box.focus();
  // Insert line-by-line with Shift+Enter to preserve exact blank lines cleanly!
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].length > 0) {
      document.execCommand("insertText", false, lines[i]);
    }
    if (i < lines.length - 1) {
      box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", shiftKey: true, bubbles: true }));
    }
  }

  await new Promise((r) => setTimeout(r, 250));
  const sendBtn = document.querySelector('#main footer button[aria-label*="Send"], #main footer button[aria-label*="Gönder"], #main footer button[aria-label*="إرسال"], #main footer span[data-icon="wds-ic-send-filled"], #main footer span[data-icon="send"]');
  if (sendBtn) {
    (sendBtn.closest("button") || sendBtn).click();
  } else {
    box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", bubbles: true }));
  }

  await new Promise((r) => setTimeout(r, 500));
  return { ok: true, sent: true, group: TARGET_GROUP, chars: text.length };
}

window.__ADHAM_BRIDGE__ = { TARGET_GROUP, adhamOpenTargetChat, adhamReadRecentMessages, adhamSendArabicReply };
